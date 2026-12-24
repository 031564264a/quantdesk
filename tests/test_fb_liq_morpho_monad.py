"""bots/fb_liq_morpho_monad のテスト（ネットワークなし。rpc を手元のにせの答えに差し替える）。
写し元は tests/test_fb_liq_euler_monad.py。この単位は数えるだけなので、契約・EVM のテストは無い。"""
import importlib.util
import sys
import time
from pathlib import Path

import requests
from eth_abi import decode, encode

UNIT = "fb_liq_morpho_monad"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")
E18 = 10 ** 18


def A(n):
    return "0x%040x" % n


def T(a):
    return "0x" + a[2:].lower().rjust(64, "0")


M1, M2 = "0x" + "11" * 32, "0x" + "22" * 32
COLL, ORACLE, OTHER = A(0x201), A(0x202), A(0x203)
BOB, CAROL, DAVE, LIQ = A(0xb0b), A(0xca401), A(0xda7e), A(0x11c)
PRICE = 10 ** 36 * 10 ** 6 // E18          # 担保 1 枚（18 桁）= 1 USDC


class Chain:
    """にせの Monad：Morpho・オラクル・Multicall3 と、100 ブロックまでのログ。"""

    def __init__(self):
        self.head = 50_000
        self.age = 0
        self.logs = []
        self.params = {M1: (u.USDC, COLL, ORACLE, 86 * 10 ** 16), M2: (OTHER, COLL, ORACLE, 77 * 10 ** 16)}
        # (borrowShares, collateral)。市場は 借金 1,000 USDC・株 1,000e12（1 株 = 1e-12 USDC）
        self.pos = {(M1, BOB): (100 * 10 ** 12, 200 * E18), (M1, CAROL): (100 * 10 ** 12, 110 * E18), (M2, DAVE): (5 * 10 ** 12, 100 * E18)}
        self.calls = []
        self.blocks = []

    def one(self, to, data):
        to, s, arg = to.lower(), bytes(data[:4]), bytes(data[4:])
        if to == ORACLE and s == u.S_PRICE:
            return True, encode(["uint256"], [PRICE])
        if to == OTHER and s == u.S_DECIMALS:
            return True, encode(["uint256"], [6])
        if to == u.MORPHO:
            mid = "0x" + arg[:32].hex()
            if s == u.S_PARAMS:
                p = self.params.get(mid, (u.ZERO if hasattr(u, "ZERO") else A(0), A(0), A(0), 0))
                return True, encode(["address", "address", "address", "address", "uint256"], [p[0], p[1], p[2], A(0x999), p[3]])
            if s == u.S_MARKET:
                return True, encode(["uint128"] * 6, [2000 * 10 ** 6, 2000 * 10 ** 12, 1000 * 10 ** 6, 1000 * 10 ** 12, 1, 0])
            if s == u.S_POSITION:
                user = "0x" + arg[44:64].hex()
                sh, c = self.pos.get((mid, user), (0, 0))
                return True, encode(["uint256", "uint128", "uint128"], [0, sh, c])
        return False, b""

    def rpc(self, method, params, timeout=20):
        self.calls.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_getBlockByNumber":
            return {"timestamp": hex(int(time.time()) - self.age)}
        if method == "eth_call":
            self.blocks.append(params[1])
            assert params[0]["to"].lower() == u.MULTICALL3.lower()
            _, calls = decode(["bool", "(address,bytes)[]"], bytes.fromhex(params[0]["data"][2:])[4:])
            return "0x" + encode(["(bool,bytes)[]"], [[self.one(t, d) for t, d in calls]]).hex()
        if method == "eth_getLogs":
            frm, to = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
            assert params[0]["address"] == u.MORPHO
            if to - frm + 1 > 100:
                raise u.RpcError({"code": -32602, "message": "block range too large"})
            return [lg for lg in self.logs if frm <= int(lg["blockNumber"], 16) <= to]
        raise AssertionError(method)


def borrow_log(mid, user, blk):
    return {"address": u.MORPHO, "topics": [u.T_BORROW, mid, T(user), T(user)],
            "data": "0x" + encode(["address", "uint256", "uint256"], [user, 1, 1]).hex(), "blockNumber": hex(blk), "transactionHash": "0xb0"}


def liq_log(mid, liquidator, user, blk, repay=6316600000, tx="0xaa"):
    return {"address": u.MORPHO, "topics": [u.T_LIQ, mid, T(liquidator), T(user)],
            "data": "0x" + encode(["uint256"] * 5, [repay, repay * 10 ** 6, 7 * E18, 0, 0]).hex(), "blockNumber": hex(blk), "transactionHash": tx}


def chain(monkeypatch):
    c = Chain()
    monkeypatch.setattr(u, "rpc", c.rpc)
    monkeypatch.setattr(u, "SEED_MARKETS", ())
    monkeypatch.setattr(u, "SEED_POSITIONS", ())
    monkeypatch.setattr(u.time, "sleep", lambda s: None)
    return c


def test_gate_and_manifest():
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text()
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and u.CHAIN == "monad"
    assert not (UNITDIR / "live").exists()            # 本番用の契約は付けない（純益は未確認）
    man = (UNITDIR / "manifest.yaml").read_text()
    for key in ("name: " + UNIT, "type:", "earner_evidence:", "chain: monad", "exploration_only: true"):
        assert key in man
    note = "".join(p.read_text() for p in (ROOT / "notes" / "fb").glob("*" + UNIT + ".md"))
    for text in (src[:2600], man, note):
        for must in (u.EARNER, u.MORPHO, u.EVIDENCE_TX, u.USDC):
            assert must in text
    assert "純益は未確認" in src[:400]
    # 印は Morpho Blue のもの（12-05 のブロック 127,986,596 の受領書の topic0 と同じ）
    assert u.T_LIQ == "0xa4946ede45d0c6f06a0f5ce92c9ad3b4751452d2fe0e25010783bcab57a67e41"
    assert u.T_BORROW == "0x570954540bed6b1304a87dfe815a5eda4a648f7097a16240dcd85c9b5fd42a43"


def test_step_returns_required_keys_when_rpc_is_down(monkeypatch):
    def boom(*a, **k):
        raise requests.exceptions.ConnectionError("connection refused")
    monkeypatch.setattr(u.SESSION, "post", boom)
    monkeypatch.setattr(u.requests, "post", boom)
    monkeypatch.setattr(u.time, "sleep", lambda s: None)
    r = u.step({})
    for k in REQUIRED:
        assert k in r
    assert r["errors"] == 1 and r["positive"] == 0 and r["fail_kind"].get("rpc_denied") == 1


def test_rpc_retries_once_on_connection_reset(monkeypatch):
    n = {"a": 0, "b": 0}

    class Resp:
        def json(self):
            return {"result": "0x10"}

    def first(*a, **k):
        n["a"] += 1
        raise requests.exceptions.ConnectionError("reset")

    def second(url, **k):
        n["b"] += 1
        assert url == u.RELAY and k["headers"]["X-QD-Caller"] == UNIT
        return Resp()
    monkeypatch.setattr(u.SESSION, "post", first)
    monkeypatch.setattr(u.requests, "post", second)
    monkeypatch.setattr(u.time, "sleep", lambda s: None)
    assert u.rpc("eth_blockNumber", []) == "0x10" and n == {"a": 1, "b": 1}


def test_parse_logs_reads_the_real_shape():
    b, liqs, created = u.parse_logs([borrow_log(M1, BOB, 10), liq_log(M1, LIQ, CAROL, 11),
                                    {"address": A(0x5), "topics": [u.T_LIQ, M1, T(LIQ), T(BOB)], "data": "0x", "blockNumber": "0x1"}])
    assert b == [(M1, BOB, 10)] and created == []
    assert len(liqs) == 1 and liqs[0]["user"] == CAROL and liqs[0]["liquidator"] == LIQ and liqs[0]["repay"] == 6316600000
    assert u.debt_of(100 * 10 ** 12, 1000 * 10 ** 6, 1000 * 10 ** 12) in (100 * 10 ** 6, 100 * 10 ** 6 + 1)
    assert abs(u.hf_of(200 * E18, PRICE, 86 * 10 ** 16, 100 * 10 ** 6) - 1.72) < 1e-9


def test_step_counts_borrowers_debt_and_nearest(monkeypatch):
    c = chain(monkeypatch)
    c.logs = [borrow_log(M1, BOB, c.head - 50), borrow_log(M1, CAROL, c.head - 40), borrow_log(M2, DAVE, c.head - 30)]
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    assert r["markets"] == 2 and r["positions"] == 3
    assert r["borrowers"] == 2 and r["unpriced_borrowers"] == 1      # M2 は USDC でないのでドルに数えない
    assert abs(r["debt_usd_seen"] - 200.0) < 0.01
    assert r["nearest"][0]["user"] == CAROL and abs(r["nearest"][0]["hf"] - 0.946) < 1e-3 and abs(r["nearest"][0]["debt_usd"] - 100) < 0.01
    assert r["market_debt_usd"] == 1000.0
    assert set(c.blocks) == {hex(c.head - 1)}                        # 状態は確かめた先頭の 1 つ前を名指し
    # 割れている借り手は 1 回だけ数え、利益には数えない
    assert r["opportunities"] == 1 and r["positive"] == 0 and r["est_net_usd"] == 0.0 and r["candidates"][0]["result"] == "open_unpriced"
    c.head += 200
    r2 = u.step(st)
    assert r2["opportunities"] == 0 and r2["open_episodes"] == 1
    # 相手が後のブロックで清算 → 先に見ていた
    c.logs.append(liq_log(M1, LIQ, CAROL, c.head + 50))
    c.logs.append(liq_log(M1, LIQ, BOB, c.head + 51, tx="0xbb"))
    c.logs.append(liq_log(M1, LIQ, A(0x777), c.head + 52, tx="0xcc"))
    c.head += 200
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and r3["race_cum"]["won_race"] == 1
    assert r3["third_party_liqs"] == 3 and r3["positive"] == 0


def test_stale_head_is_replaced_by_a_probed_block(monkeypatch):
    """eth_blockNumber が遅れた値を返し続けるときは、番号を名指ししたブロックの時刻で本当の先頭へ寄せて、その回を捨てない。"""
    c = chain(monkeypatch)
    now, old, lagged = time.time(), c.rpc, 1_000_000
    real = lagged + int(1_775_563 / 0.302)                                 # 本当の 1 ブロックの秒数は見積もり（0.30）と少し違う
    c.head = real

    def rpc(method, params, timeout=20):
        if method == "eth_blockNumber":
            c.calls.append(method)
            return hex(lagged)
        if method == "eth_getBlockByNumber":
            c.calls.append(method)
            n = lagged if params[0] == "latest" else int(params[0], 16)
            return None if n > real else {"number": hex(n), "timestamp": hex(int(now - (real - n) * 0.302))}
        return old(method, params, timeout)
    monkeypatch.setattr(u, "rpc", rpc)
    head, age = u.fresh_head(now)
    assert real - 250 <= head <= real and age <= u.SEEK_OK_SEC + 2
    r = u.step({})
    assert "rpc_lag" not in r["fail_kind"] and int(u.PIN["block"], 16) >= real - 250          # 捨てずに、確かめた新しいブロックで読みに進む
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(lagged) if m == "eth_blockNumber" else
                        ({"timestamp": hex(int(now - 1_775_563))} if int(p[0], 16) == lagged else None))
    assert u.fresh_head(now)[1] > u.HEAD_MAX_AGE_SEC                         # 新しいブロックがどこにも無ければ、今までどおり遅れと数える


def test_lagging_node_is_not_read(monkeypatch):
    c = chain(monkeypatch)
    c.age = 1_776_185
    r = u.step({})
    assert r["fail_kind"].get("rpc_lag") == 1 and "eth_call" not in c.calls and "eth_getLogs" not in c.calls


def test_old_logs_are_retried_then_rest_without_counting_errors(monkeypatch):
    c = chain(monkeypatch)
    monkeypatch.setattr(u, "SEED_MARKETS", (M1,))
    real = c.rpc
    n = {"old": 0}

    def flaky(method, params, timeout=20):
        if method == "eth_getLogs" and int(params[0]["toBlock"], 16) < c.head - u.FWD_START - u.LOG_LAG:
            n["old"] += 1
            raise u.RpcError({"message": "error getting block header from triedb and archive"})
        return real(method, params, timeout)
    monkeypatch.setattr(u, "rpc", flaky)
    st = {}
    r = u.step(st)
    assert n["old"] == u.BACK_TRIES and r["errors"] == 0 and r["fail_kind"].get("back_refused") == 1
    u.step(st)
    assert n["old"] == u.BACK_TRIES                    # 休んでいる間は聞かない


def test_forward_jumps_when_far_behind(monkeypatch):
    c = chain(monkeypatch)
    monkeypatch.setattr(u, "SEED_MARKETS", (M1,))
    st = {}
    u.step(st)
    c.head += u.FWD_MAX_LAG + 5000
    r = u.step(st)
    assert r["scan"]["jumped"] == 1 and r["fwd_lag"] == 0

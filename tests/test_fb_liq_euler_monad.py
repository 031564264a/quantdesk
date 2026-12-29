"""bots/fb_liq_euler_monad のテスト（ネットワークなし。rpc を手元のにせの答えに差し替える）。
写し元は tests/test_fb_liq_euler_hyperevm_f9bb.py の前半。この単位は数えるだけなので、契約・EVM のテストは無い。"""
import importlib.util
import sys
import time
from pathlib import Path

import requests
from eth_abi import decode, encode

UNIT = "fb_liq_euler_monad"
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


V_USD, V_AUSD, V_EMPTY, COLL = A(0x101), A(0x102), A(0x103), A(0x201)
USDC, AUSD = A(0x301), A(0x302)
BOB, CAROL, DAVE, LIQ = A(0xb0b), A(0xca401), A(0xda7e), A(0x11c)


class Chain:
    """にせの Monad：工場・金庫・EVC・Multicall3 と、100 ブロックまでのログ。"""

    def __init__(self):
        self.head = 50_000
        self.age = 0
        self.logs = []
        self.liq = {BOB: (V_USD, 150 * E18, 100 * E18), CAROL: (V_USD, 99 * E18, 100 * E18), DAVE: (V_AUSD, 105 * 10 ** 6, 100 * 10 ** 6)}
        self.check = {CAROL: (40 * 10 ** 6, 7 * E18)}
        self.calls = []
        self.blocks = []

    def one(self, to, data):
        to, s, arg = to.lower(), bytes(data[:4]), bytes(data[4:])
        if to == u.FACTORY:
            if s == u.S_LISTLEN:
                return True, encode(["uint256"], [3])
            return True, encode(["address[]"], [[V_USD, V_AUSD, V_EMPTY]])
        if to == u.EVC and s == u.S_COLLS:
            return True, encode(["address[]"], [[COLL]])
        if to in (USDC, AUSD) and s == u.S_DECIMALS:
            return True, encode(["uint256"], [6])
        if to in (V_USD, V_AUSD, V_EMPTY):
            if s == u.S_BORROWS:
                return True, encode(["uint256"], [{V_USD: 5000 * 10 ** 6, V_AUSD: 700 * 10 ** 6, V_EMPTY: 0}[to]])
            if s == u.S_RATE:
                return True, encode(["uint256"], [2 * 10 ** 18])
            if s == u.S_ASSET:
                return True, encode(["address"], [AUSD if to == V_AUSD else USDC])
            if s == u.S_DECIMALS:
                return True, encode(["uint256"], [6])
            if s == u.S_UOA:
                return True, encode(["address"], [AUSD if to == V_AUSD else u.USD_UNIT])
            if s == u.S_LIQUIDITY:
                acct = decode(["address", "bool"], arg)[0].lower()
                v, c, l = self.liq.get(acct, (None, 0, 0))
                return (True, encode(["uint256", "uint256"], [c, l])) if v == to else (False, b"")
            if s == u.S_CHECK:
                _, acct, _c = decode(["address", "address", "address"], arg)
                r, y = self.check.get(acct.lower(), (0, 0))
                return True, encode(["uint256", "uint256"], [r, y])
        return False, b""

    def rpc(self, method, params, timeout=20):
        self.calls.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_getBlockByNumber":
            return {"timestamp": hex(int(time.time()) - self.age)}
        if method == "eth_call":
            self.blocks.append(params[1])
            assert params[0]["to"].lower() == u.MULTICALL3.lower() or params[0]["to"].lower() == u.EVC
            data = bytes.fromhex(params[0]["data"][2:])
            if params[0]["to"].lower() == u.EVC:
                return "0x" + self.one(u.EVC, data)[1].hex()
            _, calls = decode(["bool", "(address,bytes)[]"], data[4:])
            return "0x" + encode(["(bool,bytes)[]"], [[self.one(t, d) for t, d in calls]]).hex()
        if method == "eth_getLogs":
            frm, to = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
            if to - frm + 1 > 100:
                raise u.RpcError({"code": -32602, "message": "block range too large"})
            return [lg for lg in self.logs if frm <= int(lg["blockNumber"], 16) <= to]
        raise AssertionError(method)


def ctrl_log(acct, vault, blk, on=True):
    return {"address": u.EVC, "topics": [u.T_CONTROLLER, T(acct), T(vault)], "data": "0x" + encode(["bool"], [on]).hex(),
            "blockNumber": hex(blk), "transactionHash": "0xc0"}


def liq_log(vault, liquidator, user, blk, repay=15606428, yld=5 * E18, tx="0xaa"):
    return {"address": vault, "topics": [u.T_LIQUIDATE, T(liquidator), T(user)],
            "data": "0x" + encode(["address", "uint256", "uint256"], [COLL, repay, yld]).hex(), "blockNumber": hex(blk), "transactionHash": tx}


def chain(monkeypatch):
    c = Chain()
    monkeypatch.setattr(u, "rpc", c.rpc)
    monkeypatch.setattr(u, "SEED_BORROWERS", {})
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
        for must in (u.EARNER, u.VAULT, u.EVIDENCE_TX, u.EVIDENCE_TX_SMALL, "0x51972d96"):
            assert must in text
    assert "純益は未確認" in src[:400]
    # 印の形は Euler V2 のもの（12-05 のブロック 127,991,405 の実際のログの topic0 と同じ）
    assert u.T_LIQUIDATE == "0x8246cc71ab01533b5bebc672a636df812f10637ad720797319d5741d5ebb3962"
    assert u.T_CONTROLLER == "0x9919d437ee612d4ec7bba88a7d9bc4fc36a0a23608ad6259252711a46b708af9"


def test_step_returns_required_keys_when_rpc_is_down(monkeypatch):
    def down(*a, **k):
        raise requests.exceptions.ConnectionError("Connection refused")
    monkeypatch.setattr(u.SESSION, "post", down)
    monkeypatch.setattr(u.requests, "post", down)
    monkeypatch.setattr(u.time, "sleep", lambda s: None)
    r = u.step({})
    assert all(k in r for k in REQUIRED)
    assert r["errors"] == 1 and r["positive"] == 0 and r["fail_kind"] == {"rpc_denied": 1}


def test_rpc_retries_once_on_connection_reset(monkeypatch):
    n = {"a": 0, "b": 0}

    class R:
        def json(self):
            return {"result": "0x10"}

    def reset(*a, **k):
        n["a"] += 1
        raise requests.exceptions.ConnectionError("Connection reset by peer")

    def ok(url, json=None, headers=None, timeout=None):
        n["b"] += 1
        assert url == u.RELAY and headers == {"X-QD-Caller": UNIT}
        return R()
    monkeypatch.setattr(u.SESSION, "post", reset)
    monkeypatch.setattr(u.requests, "post", ok)
    monkeypatch.setattr(u.time, "sleep", lambda s: None)
    assert u.rpc("eth_blockNumber", []) == "0x10" and n == {"a": 1, "b": 1}


def test_parse_logs_reads_the_real_shape():
    moves, liqs = u.parse_logs([ctrl_log(BOB, V_USD, 7), liq_log(V_USD, LIQ, BOB, 9),
                                {"address": A(0x999), "topics": [u.T_CONTROLLER, T(BOB), T(V_USD)], "data": "0x" + "00" * 32, "blockNumber": "0x1"}])
    assert moves == [(BOB, V_USD, True, 7)]           # EVC 以外が出した ControllerStatus は捨てる
    assert liqs[0]["user"] == BOB and liqs[0]["liquidator"] == LIQ and liqs[0]["coll"] == COLL
    assert liqs[0]["repay"] == 15606428 and liqs[0]["yield"] == 5 * E18 and liqs[0]["vault"] == V_USD


def test_step_counts_borrowers_debt_and_nearest(monkeypatch):
    c = chain(monkeypatch)
    c.logs = [ctrl_log(BOB, V_USD, c.head - 50), ctrl_log(DAVE, V_AUSD, c.head - 500), ctrl_log(A(0x77), V_EMPTY, c.head - 60)]
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["factory_vaults"] == 3 and r["debt_vault_count"] == 2
    assert r["accounts"] == 3 and r["watched_accounts"] == 2 and r["borrowers"] == 2
    # eAUSD 型の金庫は値打ちの単位が 6 桁：100 AUSD と読む（18 桁で割ると 0 になる）。12-27：ドルの合計には足さず、単位ごとに出す
    assert r["debt_usd_seen"] == 100.0 and r["debt_other_seen"] == {AUSD: 100.0}
    assert [(n["user"], n["hf"], n.get("debt") or n["debt_usd"]) for n in r["nearest"]] == [(DAVE, 1.05, 100.0), (BOB, 1.5, 100.0)]
    assert r["near_count"] == 1 and r["near_debt_usd"] == 0.0
    assert r["positive"] == 0 and r["est_net_usd"] == 0.0 and r["sim_positive_step"] == 0 and "intents" not in r
    assert r["race_cum"] == {"won_race": 0, "lost_race": 0, "unknown": 0} and r["fail_kind"] == {"no_opportunity": 1}
    # 状態は「確かめた先頭の 1 つ前」で読む（latest では聞かない）
    assert set(c.blocks) == {hex(c.head - 1)}
    # ログは 1 回 100 ブロックまで。古い側は 40 区間進む
    assert r["scan"]["refused"] == 0 and r["back_done"] >= u.BACK_CHUNKS * 100
    assert c.calls.count("eth_getLogs") <= u.BACK_CHUNKS + u.FWD_CHUNKS


def test_open_borrower_is_counted_once_without_profit(monkeypatch):
    c = chain(monkeypatch)
    c.logs = [ctrl_log(CAROL, V_USD, c.head - 20)]
    st = {}
    r = u.step(st)
    assert r["unhealthy_accounts"] == 1 and r["open_now"] == 1 and r["opportunities"] == 1
    cand = r["candidates"][0]
    assert cand["result"] == "open_unpriced" and cand["max_repay"] == str(40 * 10 ** 6) and cand["coll_vault"] == COLL and cand["hf"] == 0.99
    assert r["positive"] == 0 and r["est_net_usd"] == 0.0 and "intents" not in r      # 他人の利益も自分の見込みも数えない
    c.head += 200
    r = u.step(st)
    assert r["opportunities"] == 0 and r["open_now"] == 1 and r["open_episodes"] == 1   # 同じ機会は 2 回数えない
    # 相手が後のブロックで清算 → 先に見つけていた（won_race）。開いていない借り手の清算は lost_race、知らない借り手は unknown
    c.liq[BOB] = (V_USD, 150 * E18, 100 * E18)
    c.head += 50
    c.logs += [ctrl_log(BOB, V_USD, c.head - 10)]
    u.step(st)
    c.head += 100
    c.logs += [liq_log(V_USD, LIQ, CAROL, c.head - 5, tx="0x01"), liq_log(V_USD, LIQ, BOB, c.head - 4, tx="0x02"),
               liq_log(V_USD, u.EARNER, A(0xeee), c.head - 3, tx="0x03"), liq_log(A(0x999), LIQ, BOB, c.head - 3, tx="0x04")]
    r = u.step(st)
    assert r["third_party_liqs"] == 3                 # 工場の一覧に無い金庫の印は数えない
    assert r["race"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and r["race_cum"] == r["race"]
    assert r["earner_seen"] == 1 and r["won_examples"][0]["their_tx"] == "0x01" and r["fail_kind"].get("race_lost") == 1
    assert r["positive"] == 0 and r["est_net_usd"] == 0.0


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
    assert "rpc_lag" not in r["fail_kind"] and "eth_call" in c.calls and int(u.PIN["block"], 16) >= real - 250
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(lagged) if m == "eth_blockNumber" else
                        ({"timestamp": hex(int(now - 1_775_563))} if int(p[0], 16) == lagged else None))
    assert u.fresh_head(now)[1] > u.HEAD_MAX_AGE_SEC                         # 新しいブロックがどこにも無ければ、今までどおり遅れと数える


def test_lagging_node_is_not_read(monkeypatch):
    c = chain(monkeypatch)
    c.age = 1_775_563                                 # 中継の先の遅れたノード（先頭が 20 日前）
    st = {}
    r = u.step(st)
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_lag": 1} and "eth_call" not in c.calls and "eth_getLogs" not in c.calls
    assert c.calls.count("eth_blockNumber") == 4      # 4 回まで聞き直す
    c.age = 0
    assert u.step(st)["errors"] == 0
    c.head -= 5000                                    # 時刻は新しいが先頭が戻った
    assert u.step(st)["fail_kind"] == {"rpc_lag": 1}


def test_old_logs_are_retried_then_rest_without_counting_errors(monkeypatch):
    c = chain(monkeypatch)
    real, n = c.rpc, {"old": 0}

    def flaky(method, params, timeout=20):
        if method == "eth_getLogs" and int(params[0]["toBlock"], 16) < c.head - u.FWD_START - 250:
            n["old"] += 1
            raise u.RpcError({"code": -32603, "message": "Internal error: error getting block header from triedb and archive"})
        return real(method, params, timeout)
    monkeypatch.setattr(u, "rpc", flaky)
    st = {}
    r = u.step(st)
    assert n["old"] == u.BACK_TRIES and r["errors"] == 0 and r["fail_kind"].get("back_refused") == 1
    assert r["scan"]["refused"] == 1 and st["scan"]["rest"] > time.time() + 500
    u.step(st)
    assert n["old"] == u.BACK_TRIES                   # 休んでいる間は古い側を聞かない


def test_forward_jumps_when_far_behind(monkeypatch):
    c = chain(monkeypatch)
    st = {}
    u.step(st)
    c.head += u.FWD_MAX_LAG + 5000
    r = u.step(st)
    assert r["scan"]["jumped"] == 1 and r["fwd_lag"] == 0

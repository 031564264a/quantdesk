"""bots/fb_liq_morpho_monad のテスト（ネットワークなし。rpc を手元のにせの答えに差し替える）。
写し元は tests/test_fb_liq_euler_monad.py。後半（12-24 builder-fable-pc）は anvil に Morpho・オラクル・Uniswap v3 型のプールのまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだコードの試算と、デプロイした契約への本物の送信の両方で、利益・返済・取り消しを確かめる。"""
import importlib.util
import json
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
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
    from live import ai_live
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == ["monad"] and cfg["args_monad"] == [u.MORPHO]
    assert ai_live.static_check(sol, cfg["entry"]) == [] and ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_RUN.hex()
    assert ai_live.CASH["monad"][u.USDC] == "usd" and ai_live.CASH["monad"][u.WMON] == "price" and ai_live.NATIVE_CG["monad"] == "monad"
    assert "8545/live" not in src and all(bad not in src.lower() for bad in ("private" + "_key", "secret", "mnemonic"))
    assert all(h[2] == u.USDC and h[1] == 0 and len(h[0]) == 42 for r in u.ROUTES.values() for h in r) and set(u.ROUTES) == {u.WMON, u.WETH, u.WBTC}
    assert "fb_liq_morpho_monad" not in (ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8")   # 作った役は自分の単位を載せない
    man = (UNITDIR / "manifest.yaml").read_text()
    for key in ("name: " + UNIT, "type:", "earner_evidence:", "chain: monad", "exploration_only: false"):
        assert key in man
    note = "".join(p.read_text() for p in (ROOT / "notes" / "fb").glob("*" + UNIT + ".md"))
    for text in (src[:3000], man, note):
        for must in (u.EARNER, u.MORPHO, u.EVIDENCE_TX, u.USDC):
            assert must in text
    assert "純益は未確認" in src[:600]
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


# ---------- 試算（ネットワークなし） ----------

def test_min_profit_and_size_search(monkeypatch):
    assert u.min_profit_for(1000, 10) == 500 and u.min_profit_for(1000, 600) == 900 and u.min_profit_for(1000, 5000) == 1000 and u.min_profit_for(0, 0) == 1
    mp = (u.USDC, u.WMON, A(1), A(2), 77 * 10 ** 16)
    seen = []

    def sim(table):
        def f(mp_, user, seized, shares, route, kinds):
            seen.append((seized, shares))
            return table(seized, shares)
        return f
    monkeypatch.setattr(u, "try_sim", sim(lambda sz, sh: sh // 10))                   # 全部返して通る → 1 回で決まる
    assert u.best_size(mp, BOB, 1000, 5, u.ROUTES[u.WMON], {}) == (100, 0, 1000, 1)
    monkeypatch.setattr(u, "try_sim", sim(lambda sz, sh: None if sh > 300 else sh))  # 浅いプール：1/4 で通り、1/10 は残りが減るので止める
    assert u.best_size(mp, BOB, 1000, 5, u.ROUTES[u.WMON], {}) == (250, 0, 250, 4)
    monkeypatch.setattr(u, "try_sim", sim(lambda sz, sh: 7 if sz else None))          # 借金を返す形が全部だめ → 担保を全部取る形
    assert u.best_size(mp, BOB, 1000, 5, u.ROUTES[u.WMON], {}) == (7, 5, 0, 7)
    monkeypatch.setattr(u, "try_sim", sim(lambda sz, sh: None))
    assert u.best_size(mp, BOB, 1000, 5, u.ROUTES[u.WMON], {}) is None


def test_market_without_route_is_counted_only(monkeypatch):
    c = chain(monkeypatch)
    c.pos[(M1, CAROL)] = (100 * 10 ** 12, 100 * E18)                                # 上限 86 < 借金 100：割れている。担保 COLL には道が無い
    c.logs = [borrow_log(M1, CAROL, c.head - 50)]
    r = u.step({})
    assert r["opportunities"] == 1 and r["positive"] == 0 and r["est_net_usd"] == 0 and "intents" not in r, r
    assert r["candidates"][0]["result"] == "open_unpriced" and r["fail_kind"].get("no_route") == 1 and r["errors"] == 0


# ---------- anvil（にせの Morpho・プール。スキップで通さない：anvil・solc が無ければ失敗にする） ----------

def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        for n in (name, name + ".exe"):
            if (d / n).exists():
                return str(d / n)
    return shutil.which(name)


def solc_json(path):
    out = subprocess.run([tool("solc"), "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["Bot"] = solc_json(UNITDIR / "live" / "Contract.sol")["MorphoLiquidator"]
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]

    def wait(self, h):
        for _ in range(300):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.02)
        raise TimeoutError

    def deploy(self, name, types=(), args=()):
        r = self.wait(_rpc(self.url, "eth_sendTransaction", [{"from": self.admin, "data": "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex(), "gas": hex(6_000_000)}]))
        assert r["status"] == "0x1"
        return r["contractAddress"].lower()

    def send(self, to, data, frm=None):
        return self.wait(_rpc(self.url, "eth_sendTransaction", [{"from": frm or self.admin, "to": to, "data": "0x" + data.hex(), "gas": hex(3_000_000)}]))

    def tx(self, to, sig, types=(), args=()):
        assert self.send(to, u.sel(sig) + encode(list(types), list(args)))["status"] == "0x1"

    def view(self, to, sig, types=(), args=()):
        return bytes.fromhex(_rpc(self.url, "eth_call", [{"to": to, "data": "0x" + (u.sel(sig) + encode(list(types), list(args))).hex()}, "latest"])[2:])

    def bal(self, tok, who):
        return u.word_int(self.view(tok, "balanceOf(address)", ["address"], [who]))


@pytest.fixture(scope="module")
def anvil():
    assert tool("anvil") and tool("solc"), "anvil・solc が要る（スキップで通さない）"
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([tool("anvil"), "--port", str(port), "--silent"])
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                _rpc(url, "eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        yield Env(url)
    finally:
        p.terminate()


USER = "0x" + "77" * 20
LIF = 1 / (1 - 0.3 * 0.23)


@pytest.fixture
def world(anvil, monkeypatch):
    """担保 C（WMON のまね。1 C = 0.01 ドル、プールも 0.01）・USDC のまね。売り場は C/USDC の 1 つ（相手と同じ 1 段）。LLTV 77%（本物の WMON の市場と同じ）。"""
    e = anvil
    co, us = sorted(e.deploy("Token") for _ in range(2))                              # 本物と同じく WMON < USDC（プールの token0 = WMON）
    morpho, ora, irm = e.deploy("MockMorpho"), e.deploy("Oracle"), e.deploy("Irm")
    pool = e.deploy("MockPool", ["address", "address", "uint256", "uint256"], [co, us, 10 ** 4, E18])
    for t in (co, us):
        e.tx(t, "mint(address,uint256)", ["address", "uint256"], [pool, 10 ** 30])
    e.tx(pool, "setSqrt(uint160)", ["uint160"], [2 ** 96 // 10 ** 7])                 # (1e-7)^2 = 1e-14 USDC の最小単位 / wei → 1 C = 0.01 ドル
    e.tx(ora, "set(uint256)", ["uint256"], [10 ** 22])                                # 1 C = 0.01 USDC
    e.tx(co, "mint(address,uint256)", ["address", "uint256"], [morpho, 10 ** 30])
    mp = (us, co, ora, irm, 77 * 10 ** 16)
    from Crypto.Hash import keccak
    mid = "0x" + keccak.new(digest_bits=256, data=encode([u.MP], [mp])).hexdigest()
    e.tx(morpho, "create((address,address,address,address,uint256))", [u.MP], [mp])
    for k, x in {"RELAY": e.url, "MORPHO": morpho, "USDC": us, "WMON": co, "MON_POOL": pool, "ROUTES": {co: [(pool, 0, us)]}, "STABLE_DEC": {us: 6},
                 "MULTICALL3": e.deploy("Multicall"), "SEED_MARKETS": (mid,), "SEED_POSITIONS": ((mid, USER),)}.items():
        monkeypatch.setattr(u, k, x)
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(10 ** 11) if m == "eth_gasPrice" else real(m, p, timeout))   # 100 gwei（Monad の基本の手数料）

    def put(debt, coll, who=USER):
        e.tx(morpho, "put(bytes32,address,uint128,uint128)", ["bytes32", "address", "uint128", "uint128"], [bytes.fromhex(mid[2:]), who, debt, coll])

    def step(st):
        _rpc(e.url, "anvil_mine", [hex(4)])                                           # 単位は先頭の 1 つ前のブロックの状態を読む
        return u.step(st)
    return {"e": e, "co": co, "us": us, "morpho": morpho, "ora": ora, "irm": irm, "pool": pool, "put": put, "mid": mid, "mp": mp, "step": step,
            "bot": e.deploy("Bot", ["address", "address"], [e.admin, morpho])}


def test_embedded_code_matches_source_and_contract_is_the_live_one():
    assert tool("solc"), "solc が要る"
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731
    assert cut(u.RUNTIME[2:]) == cut(solc_json(UNITDIR / "live" / "Contract.sol")["MorphoLiquidator"]["bin-runtime"])
    base = (ROOT / "live/bots/liq_morpho_base/contracts/src/MorphoLiquidator.sol").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8").replace("\r\n", "\n") == base


def test_full_repay_sim_then_real_send(world):
    m, e = world, world["e"]
    m["put"](1000 * 10 ** 6, 131_000 * E18)                                         # 上限 1,008.7：健全
    st = {}
    r = m["step"](st)
    assert r["markets"] == 1 and r["borrowers"] == 1 and r["unhealthy"] == 0 and r["errors"] == 0 and "intents" not in r and r["positive"] == 0, r
    e.tx(m["ora"], "set(uint256)", ["uint256"], [98 * 10 ** 20])                      # 値下がり 0.0098：上限 988.5
    r = m["step"](st)
    c = r["candidates"][0]
    # 1,000 を返す → 担保 1,000 × 1.0741 ÷ 0.0098 枚を、プールで 0.01 で売る
    assert c["result"] == "sim_ok" and c["part"] == 1.0 and c["sims"] == 1 and c["profit"] / 1e6 == pytest.approx(1000 * LIF * 100 / 98 - 1000, rel=1e-3), r
    assert 0 < c["gas_usd"] < 0.01 and c["net_usd"] == pytest.approx(c["profit"] / 1e6 - c["gas_usd"], abs=1e-4)                # ガス代は MON の値段（0.01 ドル）で数える
    assert r["opportunities"] == r["positive"] == r["sim_positive_step"] == 1 and len(r["intents"]) == 1 and r["est_net_usd"] == pytest.approx(c["net_usd"], abs=1e-4)
    r2 = m["step"](st)
    assert r2["opportunities"] == 0 and r2["positive"] == 0 and r2["sim_positive_now"] == 1 and "intents" not in r2      # 同じ機会は 1 回だけ数え、同じ状況の依頼は出し直さない
    data, before = bytes.fromhex(r["intents"][0]["data"][2:]), e.bal(m["us"], e.admin)
    assert data[:4] == u.S_RUN and r["intents"][0]["chain"] == "monad"
    assert e.send(m["bot"], data, frm=e.other)["status"] == "0x0"                       # owner 以外は呼べない
    assert e.send(m["bot"], data)["status"] == "0x1"
    assert e.bal(m["us"], e.admin) - before == c["profit"]                             # 利益は USDC で owner へ（試算と同じ額）
    assert e.bal(m["us"], m["bot"]) == e.bal(m["co"], m["bot"]) == 0                    # 契約には何も残らない
    assert e.bal(m["us"], m["morpho"]) == pytest.approx(1000 * 10 ** 6, abs=2)        # Morpho に返済が入った
    assert e.send(m["bot"], data)["status"] == "0x0"                                    # 2 回目は借金が無いので取り消し
    r = m["step"](st)
    assert r["unhealthy"] == 0 and r["race_cum"]["won_race"] == 1 and "intents" not in r, r   # ログから清算を読んで見比べる


def test_thin_pool_sizes_down_and_min_profit_reverts(world, monkeypatch):
    m, e = world, world["e"]
    m["put"](1000 * 10 ** 6, 131_000 * E18)
    e.tx(m["ora"], "set(uint256)", ["uint256"], [98 * 10 ** 20])
    e.tx(m["pool"], "cap(uint256)", ["uint256"], [30_000 * E18])                       # 30,000 C（300 ドル）までしか売れない：全部（109,600 C）・半分は SwapShort
    st = {}
    r = m["step"](st)
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["part"] == 0.25 and c["sims"] == 4 and c["profit"] / 1e6 == pytest.approx(250 * LIF * 100 / 98 - 250, rel=1e-3), r
    before, coll = e.bal(m["us"], e.admin), e.bal(m["co"], m["morpho"])
    shares = u.word_int(e.view(m["morpho"], "position(bytes32,address)", ["bytes32", "address"], [bytes.fromhex(m["mid"][2:]), USER]), 1)
    route = [(m["pool"], 0, m["us"])]
    assert e.send(m["bot"], u.liq_data(m["mp"], USER, 0, shares // 4, route, c["profit"] + 1))["status"] == "0x0"   # 最低利益に 1 でも届かなければ全部取り消し
    assert e.send(m["bot"], u.liq_data(m["mp"], USER, 0, shares, route, 1))["status"] == "0x0"                       # 売り切れない大きさも取り消し
    assert e.bal(m["us"], e.admin) == before and e.bal(m["co"], m["morpho"]) == coll and e.bal(m["co"], m["bot"]) == 0
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1" and e.bal(m["us"], e.admin) - before == c["profit"]
    r = m["step"](st)                                                                 # 1/4 を返すと健全に戻る（上限 781.8 > 借金 750）：依頼は出さない
    assert r["unhealthy"] == 0 and r["candidates"] == [] and "intents" not in r and r["positive"] == 0, r
    m["put"](300 * 10 ** 6, 0)                                                       # 借金を足してもう一度割る（1,050 > 781.8）
    e.tx(m["pool"], "cap(uint256)", ["uint256"], [100 * E18])                          # ほぼ売れない：どの大きさも取り消し
    r = m["step"]({})
    assert r["candidates"][0]["result"] == "sim_swap_short" and r["positive"] == 0 and "intents" not in r, r
    e.tx(m["pool"], "cap(uint256)", ["uint256"], [2 ** 255])
    monkeypatch.setattr(u, "MIN_NET_USD", 10 ** 6)                                    # ガスの後で足りなければ依頼を出さない
    r = m["step"]({})
    assert r["candidates"][0]["result"] == "sim_ok" and "intents" not in r and r["positive"] == 0 and r["fail_kind"].get("dust_skipped") == 1, r
    e.tx(m["ora"], "set(uint256)", ["uint256"], [10 ** 22])


def test_callbacks_cannot_be_called_by_others(world):
    m, e = world, world["e"]
    e.tx(m["us"], "mint(address,uint256)", ["address", "uint256"], [m["bot"], 10 ** 9])
    a = e.deploy("Attacker")
    assert decode(["bool", "bool", "bool"], e.view(a, "hit(address)", ["address"], [m["bot"]])) == (False, False, False)
    # 清算の最中（active = 1・いまのプール = pool）に、別の番地が呼び返しを叩いても通らない。清算そのものは成功する
    e.tx(m["pool"], "setSpy(address)", ["address"], [a])
    m["put"](1000 * 10 ** 6, 131_000 * E18)
    e.tx(m["ora"], "set(uint256)", ["uint256"], [98 * 10 ** 20])
    r = m["step"]({})
    before = e.bal(m["us"], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    assert u.word_int(e.view(m["pool"], "leaked()")) == 0 and u.word_int(e.view(m["pool"], "spy()")) == int(a, 16)
    assert e.bal(m["us"], e.admin) - before == r["candidates"][0]["profit"] + 10 ** 9   # 置いてあった分も owner に戻る。ほかへは出ない
    assert e.bal(m["us"], a) == e.bal(m["co"], a) == 0
    e.tx(m["pool"], "setSpy(address)", ["address"], ["0x" + "00" * 20])
    e.tx(m["ora"], "set(uint256)", ["uint256"], [10 ** 22])

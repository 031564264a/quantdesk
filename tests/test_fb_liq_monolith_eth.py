"""bots/fb_liq_monolith_eth のテスト。前半はネットワークなし、後半は anvil に Monolith・Morpho・プールのまねを置いて、契約と step() を動かす。"""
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

UNIT = "fb_liq_monolith_eth"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin", Path.home() / ".local" / "bin"):
        for n in (name, name + ".exe"):
            if (d / n).exists():
                return str(d / n)
    return shutil.which(name)


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()
ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")
SRC = (UNITDIR / "unit.py").read_text(encoding="utf-8")
SOL = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
W = 10 ** 18
LEND = next(iter(u.SEED_USERS))


def A(n):
    return "0x%040x" % n


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True, encoding="utf-8").stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def new_res(**kw):
    return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, **kw}


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    assert check_code(SRC) == []
    assert u.INTERVAL_SEC == 30 and u.ENABLED is True and u.NAME == UNIT and u.RELAY == "http://127.0.0.1:8545/paper/ethereum"
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: ethereum", "exploration_only: false", *u.EARNERS, *u.EVIDENCE_TXS):
        assert key in man
    assert all(x in SRC.split('"""')[1] for x in (*u.EARNERS, *u.EVIDENCE_TXS))
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "liquidate" and cfg["chains"] == ["ethereum"]
    assert [a.lower() for a in cfg["args_ethereum"]] == [u.MORPHO, u.PSM, u.USDC, u.USDS, u.WETH, u.USDC_POOL]
    assert ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_LIQUIDATE.hex()
    assert ai_live.static_check(SOL, cfg["entry"]) == []
    assert u.USDC in ai_live.CASH["ethereum"] and u.WETH in ai_live.CASH["ethereum"]      # 利益の通貨は換金の表にある
    assert "GAS_ALLOW = 1_150_000;" in SOL and "GAS_MORE = 150_000;" in SOL and (u.GAS_FIRST, u.GAS_NEXT) == (1_150_000, 150_000)
    assert "import quantdesk" not in SRC and "from bots" not in SRC and "from quantdesk" not in SRC
    assert u.S_DEBT.hex() == "a5537620" and u.T_LIQ.startswith("0x1f0c6615429d1cda") and u.T_ADJ.startswith("0x2621f237099759c6")      # 本物の契約・ログで見た値


def test_step_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("Connection refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert r["errors"] == 1 and r["positive"] == 0 and r["est_net_usd"] == 0 and r["fail_kind"] == {"rpc_denied": 1}


def test_connection_drop_is_retried_once(monkeypatch):
    class Ok:
        def json(self):
            return {"result": "0x10"}

    def drop(*a, **k):
        raise requests.exceptions.ConnectionError("reset")
    seen = []
    monkeypatch.setattr(u.SESSION, "post", drop)
    monkeypatch.setattr(u.requests, "post", lambda url, **k: seen.append((url, k["headers"])) or Ok())
    assert u.rpc("eth_blockNumber", []) == "0x10" and seen == [(u.RELAY, {"X-QD-Caller": UNIT})]


def test_chunk_and_rounds():
    m = 10_000 * W
    assert u.chunk_of(1_500 * W, m) == 1_500 * W                         # 小さい人は全部
    assert u.chunk_of(12_000 * W, m) == m and u.chunk_of(161_776 * W, m) == 40_444 * W
    assert [r // W for _, r in u.rounds(A(1), 25_000 * W, m, 9)] == [10_000, 10_000, 5_000]


def test_plans_never_ask_for_more_than_debt():
    rows = [(A(1), 161_778 * W + 7), (A(2), 1_500 * W + 9 * 10 ** 11), (A(3), 5)]
    ps = u.plans(rows, 10_000 * W)
    assert len({(tuple(a), tuple(b)) for a, b, _ in ps}) == len(ps) >= 6
    for us, rs, borrow in ps:
        assert len(us) == len(rs) and 0 < borrow * 10 ** 12 <= sum(rs) < borrow * 10 ** 12 + 10 ** 12
        for who, d in rows:
            assert sum(r for x, r in zip(us, rs) if x == who) <= d


def test_floor_and_split_match_the_contract_rule():
    gp = 10 ** 9
    need = gp * u.GAS_FIRST * 3 // 2
    assert u.split_profit(100 * need, 1, gp) == (30 * need, 70 * need)
    assert u.split_profit(need + 5, 1, gp) == (5, need) and u.split_profit(need - 1, 1, gp) == (0, need - 1)
    cost = gp * 1_000_000
    assert u.min_profit_floor(10 * cost, cost) == 5 * cost and u.min_profit_floor(2 * cost, cost) == int(1.5 * cost) + 1


def test_broken_uses_price_and_skips_no_collateral():
    st = {"lenders": {LEND: {"cf": 8500, "asset": u.USDS}}, "users": {LEND: {A(1): [851 * W, W], A(2): [850 * W, W], A(3): [5 * W, 0], A(4): None, A(5): [900 * W, W]}}}
    assert u.broken(st, {LEND: (1000 * W, True)}) == {LEND: [(A(5), 900 * W), (A(1), 851 * W)]}
    assert u.broken(st, {LEND: (1000 * W, False)}) == {}                  # 清算を止めている市場


def test_race_is_judged_by_block():
    x = lambda b: [{"block": b, "tx": "0x%064x" % b, "by": A(9), "lender": LEND, "user": A(7), "repaid": 1.0}]  # noqa: E731
    for block, want in ((102, "won_race"), (101, "lost_race"), (100, "lost_race")):
        st = {"seen": {LEND + A(7): {"block": 100, "net": 1, "race": "unknown"}}}
        u.judge_race(st, x(block))
        assert [s["race"] for s in st["seen"].values()] == [want] and LEND + A(7) not in st["seen"]
    st = {}
    u.judge_race(st, x(5))                                                # 見ていない間に取られたものは負け
    assert [s["race"] for s in st["seen"].values()] == ["lost_race"]


def test_old_logs_that_cannot_be_read_become_holes(monkeypatch):
    up = [False]
    log = {"address": LEND, "blockNumber": hex(100), "transactionHash": "0x1", "data": "0x", "topics": [u.T_ADJ, "0x" + A(7)[2:].rjust(64, "0")]}

    def logs(state, lo, hi):
        if hi < 1_000 and not up[0]:
            raise u.RpcError({"code": -32602, "message": "Archive requests require a personal token"})
        return [log] if lo <= 100 <= hi else []
    monkeypatch.setattr(u, "get_logs", logs)
    st = {"fwd": 1_000, "back": 1_000, "back_floor": 0, "chunk": 1_000}
    for _ in range(u.HOLE_AFTER):
        res = new_res()
        u.scan(st, 1_000, res)
        assert res["errors"] == 0 and "back_error" in res
    assert st["back"] == 0 and st["holes"] == [[0, 999]] and A(7) not in st["users"][LEND]
    up[0] = True
    u.scan(st, 1_000, new_res())
    assert st["holes"] == [] and A(7) in st["users"][LEND]


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=20).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["MonolithLiquidator"] = solc_json(UNITDIR / "live" / "Contract.sol")["MonolithLiquidator"]
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]

    def send(self, tx):
        h = _rpc(self.url, "eth_sendTransaction", [{"from": self.admin, "gas": hex(12_000_000), **tx}])
        for _ in range(200):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.02)
        raise TimeoutError

    def d(self, name, types=(), args=()):
        r = self.send({"data": "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex()})
        assert r["status"] == "0x1"
        return r["contractAddress"].lower()

    def t(self, to, sig, *args):
        types = [x for x in sig[sig.index("(") + 1:-1].split(",") if x]
        r = self.send({"to": to, "data": "0x" + (u.sel(sig) + encode(types, list(args))).hex()})
        assert r["status"] == "0x1"
        return r

    def get(self, to, sig, *args):
        types = [x for x in sig[sig.index("(") + 1:-1].split(",") if x]
        return int(_rpc(self.url, "eth_call", [{"to": to, "data": "0x" + (u.sel(sig) + encode(types, list(args))).hex()}, "latest"])[:66], 16)

    def bal(self, tok, who):
        return self.get(tok, "balanceOf(address)", who)

    def eth(self, who):
        return int(_rpc(self.url, "eth_getBalance", [who, "latest"]), 16)


COINBASE = A(0xC01BA5E)
PRICE = 1_900                    # 担保 1 枚 = 1,900 ドル（Lender の見る値段も売り場も同じ）。1 ETH = 1,500 ドル
ALICE, BOB, HUGE, SAFE = A(0xA11CE), A(0xB0B), A(0xB16), A(0x5AFE)
LTV = {ALICE: 0.87, BOB: 0.88, HUGE: 0.94, SAFE: 0.60}
DEBT = {ALICE: 1_500 * W + 123_456_789_012_345, BOB: 3_000 * W + 777, HUGE: 100_000 * W, SAFE: 5_000 * W}
CF = 8_500


@pytest.fixture(scope="module")
def anvil():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent", "--chain-id", "1", "--gas-limit", "100000000"])
    try:
        for _ in range(100):
            try:
                _rpc(f"http://127.0.0.1:{port}", "eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        e = Env(f"http://127.0.0.1:{port}")
        e.usdc, e.usds, e.coin, e.coll, e.usdt, e.wbtc = (e.d("Token") for _ in range(6))
        e.weth, e.morpho, e.mc, e.uni = e.d("MockWETH"), e.d("MockMorpho"), e.d("MockMulticall"), e.d("MockUniFactory")
        e.psm = e.d("MockPsm", ["address"] * 2, [e.usdc, e.usds])
        e.feed, e.ethfeed = e.d("FeedStub"), e.d("FeedStub")
        e.t(e.feed, "set(int256)", PRICE * W)
        e.t(e.ethfeed, "set(int256)", 1_500 * 10 ** 8)
        e.lender = e.d("MockLender", ["address"] * 4, [e.coin, e.coll, e.usds, e.feed])
        e.direct = e.d("MockLender", ["address"] * 4, [e.coin, e.coll, e.usdc, e.feed])          # 買い口が USDC そのもの（桁は合わせていない。道が通るかだけ）
        e.odd = e.d("MockLender", ["address"] * 4, [e.coin, e.coll, e.usdt, e.feed])             # 買い口が対象外
        e.fac = e.d("MockFactory")
        e.t(e.fac, "add(address)", e.lender)
        e.t(e.fac, "add(address)", e.odd)
        ty = ["address", "address", "uint256", "uint256", "uint256"]
        e.pool = e.d("MockPool", ty, [e.coll, e.weth, PRICE, 1_500, 2 ** 200])
        e.short_pool = e.d("MockPool", ty, [e.coll, e.weth, PRICE, 1_500, W // 10])
        e.usdc_pool = e.d("MockPool", ty, [e.weth, e.usdc, 1_500, 10 ** 12, 2 ** 200])
        e.short_usdc = e.d("MockPool", ty, [e.weth, e.usdc, 1_500, 10 ** 12, W // 10])
        e.t(e.uni, "set(address,address,uint24,address)", e.coll, e.weth, 100, e.pool)
        assert e.send({"to": e.weth, "value": hex(3000 * W), "data": "0x" + u.sel("deposit()").hex()})["status"] == "0x1"
        for x in (e.pool, e.short_pool):
            e.t(e.weth, "transfer(address,uint256)", x, 1000 * W)
        for x in (e.morpho, e.usdc_pool, e.short_usdc):
            e.t(e.usdc, "mint(address,uint256)", x, 10 ** 13)
        for x in (e.lender, e.direct):
            e.t(e.coll, "mint(address,uint256)", x, 10 ** 6 * W)
            for who, n in DEBT.items():
                e.t(x, "set(address,uint256,uint256)", who, n, int(n / LTV[who] / PRICE))
        yield e
    finally:
        p.terminate()
        p.wait(10)


@pytest.fixture
def env(anvil, monkeypatch):
    snap = _rpc(anvil.url, "evm_snapshot", [])
    for k, v in {"RELAY": anvil.url, "MORPHO": anvil.morpho, "PSM": anvil.psm, "USDC": anvil.usdc, "USDS": anvil.usds, "WETH": anvil.weth, "USDT": anvil.usdt,
                 "WBTC": anvil.wbtc, "USDC_POOL": anvil.usdc_pool, "UNI_FACTORY": anvil.uni, "ETH_FEED": anvil.ethfeed, "MULTICALL3": anvil.mc,
                 "FACTORIES": (anvil.fac,), "SEED_USERS": {}, "MID_MIN": {anvil.weth: 20 * W, anvil.usdc: 1, anvil.usdt: 1, anvil.wbtc: 1}}.items():
        monkeypatch.setattr(u, k, v)
    yield anvil
    _rpc(anvil.url, "evm_revert", [snap])
    _rpc(anvil.url, "anvil_setCoinbase", [COINBASE])                       # 作り手の番地は evm_revert では戻らない


def route(env):
    return [[env.pool, env.weth]]


def gain(env, pairs, borrow, cf=CF):
    """まねの式をもう一度 Python で計算した、作り手に払う前の利益（WETH）。最後の 1 件は残ったステーブルの分だけ。"""
    have, coll = borrow * 10 ** 12, 0
    pos = {}
    for who, rep in pairs:
        d, k = pos.get(who) or (DEBT[who], int(DEBT[who] / LTV[who] / PRICE))
        rep = min(rep, have, max(d // 4, 10_000 * W), d)
        bonus = min(1000, (d * 10_000 // (k * PRICE) - cf) * 2)
        out = min(k, rep * (10_000 + bonus) // 10_000 * W // (PRICE * W))
        pos[who] = (d - rep, k - out)
        have, coll = have - rep, coll + out
    assert have == 0
    sold = coll * 9995 * PRICE // 1_500 // 10_000
    num, den = 1_500, 10 ** 12
    return sold - (borrow * den * 10_000 + num * 9995 - 1) // (num * 9995)


def sim(env, pairs, borrow, min_profit=0, frm=None, rt=None, lender=None, override=None):
    data = u.liq_data(lender or env.lender, [x for x, _ in pairs], [r for _, r in pairs], borrow, route(env) if rt is None else rt, min_profit)
    return decode(["uint256"], u.call(u.DRY_ADDR, data, frm=frm or u.DRY_OWNER, override=override or u.dry_override(), gas=u.SIM_GAS))[0]


def full(*who):
    pairs = [(x, DEBT[x]) for x in who]
    return pairs, sum(r for _, r in pairs) // 10 ** 12


def kind(fn):
    with pytest.raises(u.RpcError) as e:
        fn()
    return u.classify_revert(e.value)[1]


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["MonolithLiquidator"]["bin-runtime"]
    assert len(now) > 2000 and u.RUNTIME[2:-106] == now[:-106]
    stub = solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")["FeedStub"]["bin-runtime"]
    assert u.STUB[2:-106] == stub[:-106]


@need_evm
def test_evm_exact_profit(env):
    for who in ((ALICE,), (BOB,), (ALICE, BOB)):
        pairs, borrow = full(*who)
        assert sim(env, pairs, borrow) == gain(env, pairs, borrow) > 0
    pairs = u.rounds(HUGE, DEBT[HUGE], 10_000 * W, 2)                       # 大きい人は 1/4 ずつ。同じ人を 2 回並べてもよい
    borrow = sum(r for _, r in pairs) // 10 ** 12
    assert [r // W for _, r in pairs] == [25_000, 18_750] and sim(env, pairs[:1], 25_000 * 10 ** 6) == gain(env, pairs[:1], 25_000 * 10 ** 6) > 0
    assert sim(env, pairs, borrow) == gain(env, pairs, borrow) > 0


@need_evm
def test_evm_reverts(env):
    pairs, borrow = full(ALICE)
    ok = gain(env, pairs, borrow)
    assert sim(env, pairs, borrow, ok) == ok
    assert kind(lambda: sim(env, pairs, borrow, ok + 1)) == "NotEnoughProfit"
    assert kind(lambda: sim(env, *full(SAFE))) == "insufficient_liquidatable_debt"
    assert kind(lambda: sim(env, *full(ALICE, SAFE))) == "insufficient_liquidatable_debt"      # 1 人でも断られたら全体が取り消し
    assert kind(lambda: sim(env, [(ALICE, 10 ** 30)], borrow + 1)) == "Leftover"               # 借金より多く持って行くと余る → 取り消し
    assert kind(lambda: sim(env, pairs, borrow, rt=[[env.short_pool, env.weth]])) == "SwapShort"      # 担保の売り残し
    assert kind(lambda: sim(env, pairs, borrow, rt=[])) == "BadRoute"
    assert kind(lambda: sim(env, pairs, borrow, rt=[[env.pool, env.usdc]])) == "BadRoute"
    assert kind(lambda: sim(env, pairs, 0)) == "BadInput"
    assert kind(lambda: sim(env, pairs, borrow, lender=env.odd)) == "BadInput"                 # 買い口が USDC でも USDS でもない
    assert kind(lambda: sim(env, pairs, borrow, frm=A(0xBAD))) == "0x" + u.sel("NotOwner()").hex()


@need_evm
def test_evm_repayment_shortfall_reverts(env, monkeypatch):
    """要る分の USDC を買いきれないとき・値段が下がって赤字のときは、全部取り消し。"""
    pairs, borrow = full(ALICE)
    monkeypatch.setattr(u, "USDC_POOL", env.short_usdc)
    assert kind(lambda: sim(env, pairs, borrow)) == "SwapShort"
    monkeypatch.setattr(u, "USDC_POOL", env.usdc_pool)
    bad = env.d("MockPool", ["address", "address", "uint256", "uint256", "uint256"], [env.coll, env.weth, PRICE * 9 // 10, 1_500, 2 ** 200])
    env.t(env.weth, "transfer(address,uint256)", bad, 100 * W)
    assert kind(lambda: sim(env, pairs, borrow, rt=[[bad, env.weth]])) == "SwapShort"          # 売った WETH では返す USDC に足りない


@need_evm
def test_evm_buy_fee_only_reduces_the_last_repayment(env):
    env.t(env.lender, "setFee(uint256)", 10)
    pairs, borrow = full(ALICE)
    x = sim(env, pairs, borrow)
    assert 0 < x < gain(env, pairs, borrow)


@need_evm
def test_evm_callbacks_are_closed(env):
    c = deploy(env)
    for sig, types, args in (("onMorphoFlashLoan(uint256,bytes)", ["uint256", "bytes"], [1, b""]),
                             ("uniswapV3SwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 1, b""])):
        for frm in (env.morpho, env.pool, env.admin, env.other):
            assert kind(lambda: u.call(c, u.sel(sig) + encode(types, args), frm=frm)) == "0x" + u.sel("BadCallback()").hex()
    # 他人が Morpho からこの契約あてに貸し出させることはできない（貸し出しは呼んだ本人に返る）。取り出しは owner だけ、行き先も owner だけ
    env.t(env.usdc, "mint(address,uint256)", c, 7)
    assert kind(lambda: u.call(c, u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [env.usdc, 7]), frm=env.other)) == "0x" + u.sel("NotOwner()").hex()
    env.t(c, "rescue(address,uint256)", env.usdc, 7)
    assert env.bal(env.usdc, env.admin) == 7 and env.bal(env.usdc, c) == 0


def deploy(env):
    return env.d("MonolithLiquidator", ["address"] * 7, [env.admin, env.morpho, env.psm, env.usdc, env.usds, env.weth, env.usdc_pool])


def fire(env, c, who, min_profit, bid=3_000, price=None, coinbase=COINBASE, frm=None):
    """本物の取引を 1 本（優先手数料 0）。→ (受領書, 作り手の増えた ETH)"""
    _rpc(env.url, "anvil_setCoinbase", [coinbase])
    price = price or int(_rpc(env.url, "eth_getBlockByNumber", ["latest", False])["baseFeePerGas"], 16)
    _rpc(env.url, "anvil_setNextBlockBaseFeePerGas", [hex(price)])
    before = env.eth(coinbase)
    pairs, borrow = full(*who)
    data = "0x" + u.liq_data(env.lender, [x for x, _ in pairs], [r for _, r in pairs], borrow, route(env), min_profit, bid).hex()
    rec = env.send({"from": frm or env.admin, "to": c, "data": data, "gas": hex(6_000_000), "maxFeePerGas": hex(price), "maxPriorityFeePerGas": "0x0"})
    return rec, env.eth(coinbase) - before


def nothing_left(env, c):
    return [env.bal(t, c) for t in (env.usdc, env.usds, env.coin, env.coll, env.weth)] + [env.eth(c)] == [0] * 6


@need_evm
def test_evm_real_tx_pays_owner_builder_and_lender(env):
    c, lent, want = deploy(env), env.bal(env.usdc, env.morpho), gain(env, *full(ALICE, BOB))
    w0, u0 = env.bal(env.weth, env.admin), env.bal(env.usdc, env.admin)
    rec, got = fire(env, c, (ALICE, BOB), want + 1, price=10 ** 8)
    assert rec["status"] == "0x0" and got == 0 and env.bal(env.weth, env.admin) == w0            # 最低利益に 1 足りない → 全部取り消し、作り手にも払わない
    assert env.get(env.lender, "getDebtOf(address)", ALICE) == DEBT[ALICE] and nothing_left(env, c)
    rec, got = fire(env, c, (ALICE, BOB), 1, price=10 ** 8, frm=env.other)
    assert rec["status"] == "0x0" and got == 0                                                   # owner 以外は断る
    rec, got = fire(env, c, (ALICE, BOB), want, price=10 ** 8)
    assert rec["status"] == "0x1" and got == want * 3_000 // 10_000 > 0
    assert env.bal(env.weth, env.admin) - w0 == want - got and env.bal(env.usdc, env.admin) == u0      # 残りは全部 owner へ
    assert env.bal(env.usdc, env.morpho) == lent and nothing_left(env, c)                        # 借りた分はちょうど返っている
    assert env.get(env.lender, "getDebtOf(address)", ALICE) == 0 and env.get(env.lender, "getDebtOf(address)", BOB) < 2 * 10 ** 12
    assert want - got >= 1.5 * int(rec["gasUsed"], 16) * int(rec["effectiveGasPrice"], 16)


@need_evm
def test_evm_payment_shrinks_when_gas_is_high(env):
    c, want = deploy(env), gain(env, *full(ALICE, BOB))
    allow = (u.GAS_FIRST + u.GAS_NEXT) * 3 // 2
    seen = []
    for price in (want * 85 // 100 // allow, want // allow + 10 ** 6, want // allow // 10):      # 少しだけ払える・払えない・満額
        snap = _rpc(env.url, "evm_snapshot", [])
        w0 = env.bal(env.weth, env.admin)
        rec, got = fire(env, c, (ALICE, BOB), want, price=price)
        assert rec["status"] == "0x1" and (got, want - got) == u.split_profit(want, 2, price) and env.bal(env.weth, env.admin) - w0 == want - got
        if got:
            assert want - got >= 1.5 * int(rec["gasUsed"], 16) * price
        seen.append(got)
        _rpc(env.url, "evm_revert", [snap])
    full_pay = want * 3_000 // 10_000
    assert 0 < seen[0] < full_pay and seen[1] == 0 and seen[2] == full_pay


@need_evm
def test_evm_builder_that_refuses_or_reenters(env):
    c = deploy(env)
    rec, _ = fire(env, c, (ALICE, BOB), 1, price=10 ** 8, coinbase=env.d("NoEth"))
    assert rec["status"] == "0x0" and nothing_left(env, c)
    evil = env.d("EvilBuilder")
    rec, got = fire(env, c, (ALICE, BOB), 1, price=10 ** 8, coinbase=evil)
    assert rec["status"] == "0x1" and got > 0 and nothing_left(env, c)
    assert env.get(evil, "tried()") == 1 and env.get(evil, "broke()") == 0


@need_evm
def test_step_end_to_end(env):
    """step() が、工場 → 借り手（ログ）→ 割れた人 → 試算 → 依頼 まで動き、その依頼の中身がデプロイした契約で本当に通る。"""
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and "last_error" not in r, r
    assert set(st["lenders"]) == {env.lender, env.odd} and set(st["users"][env.lender]) == set(DEBT)
    assert r["positive"] == r["sim_positive_step"] == 1 and r["est_net_usd"] > 0 and r["sim_positive_now"] == 1 and len(r["intents"]) == 1
    row = r["watch_last"][-1]
    assert row["gas_src"] == "estimate" and row["net_usd"] == pytest.approx(row["gross_usd"] - row["pay_usd"] - row["gas_usd"], abs=1e-3)
    r2 = u.step(st)
    assert r2["errors"] == 0 and r2["positive"] == 0 and "intents" not in r2 and r2["est_net_usd"] == 0      # 状況が変わるまで出し直さない・2 回数えない
    c, w0 = deploy(env), env.bal(env.weth, env.admin)
    rec = env.send({"to": c, "data": r["intents"][0]["data"], "gas": hex(8_000_000)})
    assert rec["status"] == "0x1" and env.bal(env.weth, env.admin) > w0 and nothing_left(env, c)
    r3 = u.step(st)                                                                             # 清算のログを読む。見つけた直後に取られた → 判定が付く
    assert r3["third_party_liqs"] >= 1 and r3["won_race"] + r3["lost_race"] >= 1 and r3["errors"] == 0


@need_evm
def test_step_quiet_market_runs_the_rehearsal(env):
    env.t(env.feed, "set(int256)", 4_000 * W)                              # 値段が上がり、だれも割れていない
    env.t(env.lender, "set(address,uint256,uint256)", HUGE, DEBT[HUGE], int(DEBT[HUGE] / 0.5 / PRICE))
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["fail_kind"] == {"no_opportunity": 1} and r["positive"] == 0 and "intents" not in r
    rows = r["rehearsal"]["rows"]
    assert [x["lender"] for x in rows] == [env.lender[:10]] and rows[0]["ok"] is True and rows[0]["borrow_usd"] >= 25_000, rows
    assert r["near"][0]["to_break"] > 0.4 and r["read_now"] == len(DEBT)
    env.t(env.feed, "set(int256)", PRICE * W)                              # 値段だけが動いた回も、覚えている借金から割れた人を見つける
    assert u.step(st)["positive"] == 1


@need_evm
def test_step_counts_markets_without_a_route(env):
    env.t(env.uni, "set(address,address,uint24,address)", env.coll, env.weth, 100, u.ZERO)
    r = u.step({})
    assert r["broken_no_route"] == 3 and r["no_route"] == [env.coll] and r["positive"] == 0 and r["errors"] == 0

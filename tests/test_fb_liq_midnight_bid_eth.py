"""bots/fb_liq_midnight_bid_eth のテスト（fb_liq_midnight_eth の写し ＋ 作り手への払い）。前半はネットワークなし、後半は anvil に Midnight・Morpho・プールのまねを置いて契約を動かす。"""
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

UNIT = "fb_liq_midnight_bid_eth"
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
MID = u.MARKET_IDS[0]


def A(n):
    return "0x%040x" % n


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True, encoding="utf-8").stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def new_res():
    return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}


def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    assert check_code(SRC) == []
    assert u.INTERVAL_SEC == 30 and u.WATCH_SEC < u.INTERVAL_SEC and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/ethereum"
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: ethereum", "exploration_only: false", *u.EARNERS, *u.EVIDENCE_TXS):
        assert key in man
    assert all(x in SRC.split('"""')[1] for x in (*u.EARNERS, *u.EVIDENCE_TXS))
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "liquidate" and cfg["chains"] == ["ethereum"]
    assert [a.lower() for a in cfg["args_ethereum"]] == [u.MORPHO, u.MIDNIGHT, u.WETH, u.BID_POOL]
    assert ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_LIQUIDATE.hex()
    assert ai_live.static_check(SOL, cfg["entry"]) == []
    assert u.USDC in ai_live.CASH["ethereum"]                              # 利益の通貨は換金の表にある
    assert u.WETH in ai_live.CASH["ethereum"]
    # 審査済みに載っているなら、載せた時の契約と同じであること（載せるのは判定役。契約を変えたら、もう一度確かめるまで落ちる）
    import hashlib
    note = json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8")).get(UNIT)
    assert note is None or hashlib.sha256(SOL.replace("\r\n", "\n").encode()).hexdigest() in note
    assert f"BID_BPS = {round(u.BID_SHARE * 10_000)};" in SOL and "GAS_ALLOW = 900_000;" in SOL and u.GAS_ALLOW == 900_000
    assert "import quantdesk" not in SRC and "from bots" not in SRC and "from quantdesk" not in SRC


def test_step_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("Connection refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and r["sim_positive_step"] == 0
    json.dumps(r)


def test_market_is_parsed_like_the_real_answer():
    # 12-23 に toMarket(0x3323abf2…) が返した中身（値はそのまま）
    raw = encode([u.MARKET_ABI], [(1, u.MIDNIGHT, u.USDC, [(u.WBTC, 860000000000000000, 300000000000000000, "0xdddd770badd886df3864029e4b377b5f6a2b6b83"),
                 (u.USDC, 980000000000000000, 300000000000000000, "0x8d1a84515b54c58bac3b18315b6b1f17da5cf6ca")], 1798210800, 300000000000, u.ZERO, u.ZERO)])
    m = u.parse_market(raw)
    assert m == {"loan": u.USDC, "colls": [u.WBTC, u.USDC], "maturity": 1798210800} and time.gmtime(m["maturity"])[:5] == (2026, 12, 25, 15, 0)


def test_plans_start_small_and_keep_collateral_apart():
    users = {A(1): ["0xc"], A(2): ["0xc", "0xd"], A(3): ["0xd"], A(4): ["0xc"]}
    debts = {A(1): 30_000 * 10 ** 6, A(2): 9_000 * 10 ** 6, A(3): 10 ** 12, A(4): 500 * 10 ** 6}
    big, small = u.plans(debts, users, "0xc")
    assert [a for _us, a in big] == [2_000 * 10 ** 6, 5_000 * 10 ** 6, 10_000 * 10 ** 6, 20_000 * 10 ** 6, 39_500 * 10 ** 6 + 1]
    assert big[0][0] == [A(1)] and big[-1][0] == [A(1), A(2), A(4)]
    assert small == [([A(4)], 500 * 10 ** 6 + 1)]
    assert u.plans({A(1): 0}, users, "0xc") == [] and u.plans(debts, users, "0xe") == []


def test_min_profit_covers_gas():
    assert u.min_profit_floor(100_000_000, 100.0, 1.0) == 50_000_000            # 半分のほうが大きい
    assert u.min_profit_floor(1_000_000, 1.0, 0.5) == 750_001                   # ガス代の 1.5 倍のほうが大きい
    assert u.min_profit_floor(1_000_000, 1.0, 0.9) == 1_000_000


T32 = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
SUP = {"topics": [u.T_SUPPLY, MID, T32(A(0xCB)), T32(A(7))], "data": "0x", "blockNumber": "0x64", "transactionHash": "0x1"}
LIQ = {"topics": [u.T_LIQ, MID, T32(A(0xCB)), T32(A(7))], "blockNumber": "0x65", "transactionHash": "0x2",
       "data": "0x" + encode(["address"] + ["uint256"] * 3, [u.EARNERS[0], 29, 17_078, 1]).hex()}


def test_scan_collects_borrowers_of_every_market(monkeypatch):
    other = {**SUP, "topics": [u.T_SUPPLY, "0x" + "ab" * 32, *SUP["topics"][2:]]}
    monkeypatch.setattr(u, "get_logs", lambda lo, hi: [SUP, LIQ, other] if lo <= 100 <= hi else [])
    st, res = {"fwd": 90, "back": 90, "back_floor": 50}, new_res()
    fresh = u.scan(st, 120, res)
    assert st["users"][MID][A(7)] == [A(0xCB)] and st["users"]["0x" + "ab" * 32] == {A(7): [A(0xCB)]}
    assert st["fwd"] == 121 and st["back"] == 50 and res["errors"] == 0
    assert all(set(us) <= set(st["users"][m]) for m, us in u.SEED_USERS.items())
    assert fresh == [{"block": 101, "tx": "0x2", "by": u.EARNERS[0], "mid": MID, "user": A(7), "repaid": 0.017078}]


def test_old_logs_that_cannot_be_read_become_holes_and_are_read_again(monkeypatch):
    up = [False]

    def logs(lo, hi):
        if hi < 1_000 and not up[0]:
            raise u.RpcError({"code": -32602, "message": "Archive requests require a personal token"})
        return [SUP] if lo <= 100 <= hi else []
    monkeypatch.setattr(u, "get_logs", logs)
    st = {"fwd": 1_000, "back": 1_000, "back_floor": 0, "chunk": 1_000}
    for _ in range(u.HOLE_AFTER):
        res = new_res()
        u.scan(st, 1_000, res)
        assert res["errors"] == 0 and "back_error" in res
    assert st["back"] == 0 and st["holes"] == [[0, 999]] and A(7) not in st["users"].get(MID, {})
    up[0] = True
    u.scan(st, 1_000, new_res())
    assert st["holes"] == [] and A(7) in st["users"][MID]


def test_race_is_judged_by_block(monkeypatch):
    mk = {MID: {"maturity": 1}}
    x = lambda b: [{"block": b, "tx": "0x2", "by": A(9), "mid": MID, "user": A(7), "repaid": 1.0}]  # noqa: E731
    for block, want in ((102, "won_race"), (101, "lost_race"), (100, "lost_race")):
        st = {"markets": mk, "seen": {MID + A(7): {"block": 100, "net": 1, "race": "unknown"}}}
        u.judge_race(st, x(block))
        assert st["seen"][MID + A(7)]["race"] == want
    st = {"markets": mk}
    u.judge_race(st, x(5))
    assert st["seen"][MID + A(7)]["race"] == "lost_race"
    st = {"markets": {MID: {"maturity": 1 << 40}}}
    u.judge_race(st, x(5))                                                 # 期限の前の清算は数えない
    assert "seen" not in st


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=20).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts.update({"MidnightBidLiquidator": solc_json(UNITDIR / "live" / "Contract.sol")["MidnightBidLiquidator"]})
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
        assert self.send({"to": to, "data": "0x" + (u.sel(sig) + encode(types, list(args))).hex()})["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.S_BALANCE + encode(["address"], [who])).hex()}, "latest"]), 16)


COINBASE = A(0xC01BA5E)
BONUS = 100                    # 1%
BIG, MIDDLE, SMALL, SHORT, CASHU = A(0xB16), A(0xB17), A(0xB18), A(0xB19), A(0xB1A)
DEBTS = {BIG: 40_000 * 10 ** 6, MIDDLE: 5_000 * 10 ** 6, SMALL: 300 * 10 ** 6}
DEPTH = 14 * 10 ** 9           # 担保 140 枚（5,600,000 USDC）で値段がゼロになる深さ


@pytest.fixture(scope="module")
def anvil():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent", "--chain-id", "1"])
    try:
        for _ in range(100):
            try:
                _rpc(f"http://127.0.0.1:{port}", "eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        e = Env(f"http://127.0.0.1:{port}")
        e.usdc, e.btc, e.morpho = e.d("Token"), e.d("Token"), e.d("MockMorpho")
        e.weth = e.d("MockWETH")
        e.bid = e.d("MockBidPool", ["address", "address", "uint256"], [e.usdc, e.weth, 10 ** 15])
        assert e.send({"to": e.weth, "value": hex(1000 * 10 ** 18), "data": "0x" + u.sel("deposit()").hex()})["status"] == "0x1"
        e.t(e.weth, "transfer(address,uint256)", e.bid, 1000 * 10 ** 18)
        e.t0 = int(_rpc(e.url, "eth_getBlockByNumber", ["latest", False])["timestamp"], 16)
        ty = ["address", "address", "uint256", "uint256"]
        e.mid = e.d("MockMidnight", ty, [e.usdc, e.btc, e.t0 - 100, BONUS])
        e.early = e.d("MockMidnight", ty, [e.usdc, e.btc, e.t0 + 10 ** 6, BONUS])
        e.pool = e.d("MockPool", ty, [e.usdc, e.btc, DEPTH, 10 ** 18])
        e.short_pool = e.d("MockPool", ty, [e.usdc, e.btc, 10 ** 18, 10 ** 6])
        for tok, to, n in ((e.usdc, e.morpho, 10 ** 12), (e.usdc, e.pool, 10 ** 12), (e.usdc, e.short_pool, 10 ** 12), (e.btc, e.mid, 10 ** 10),
                           (e.usdc, e.mid, 10 ** 12), (e.btc, e.early, 10 ** 10)):
            e.t(tok, "mint(address,uint256)", to, n)
        for who, n in DEBTS.items():
            for m in (e.mid, e.early):
                e.t(m, "set(address,uint256,uint256,uint256)", who, n, n // 200, 0)
        e.t(e.mid, "set(address,uint256,uint256,uint256)", SHORT, 1_000 * 10 ** 6, 101 * 10 ** 4, 0)      # 担保は 404 USDC 分だけ
        e.t(e.mid, "set(address,uint256,uint256,uint256)", CASHU, 1_000 * 10 ** 6, 0, 2_000 * 10 ** 6)     # 担保も USDC
        yield e
    finally:
        p.terminate()
        p.wait(10)


@pytest.fixture
def env(anvil, monkeypatch):
    snap = _rpc(anvil.url, "evm_snapshot", [])
    for k, v in {"RELAY": anvil.url, "MIDNIGHT": anvil.mid, "MORPHO": anvil.morpho, "USDC": anvil.usdc, "WETH": anvil.weth, "BID_POOL": anvil.bid}.items():
        monkeypatch.setattr(u, k, v)
    yield anvil
    _rpc(anvil.url, "evm_revert", [snap])
    _rpc(anvil.url, "anvil_setCoinbase", [COINBASE])                       # 作り手の番地は evm_revert では戻らない


def sim(env, users, borrow, min_profit=0, frm=None, index=0, route=None, at=None):
    data = u.liq_data(MID, index, users, borrow, [[env.pool, env.usdc]] if route is None else route, min_profit)
    return decode(["uint256"], u.call(u.DRY_ADDR, data, frm=frm or u.DRY_OWNER, override=u.dry_override(), gas=u.SIM_GAS, at=at))[0]


def gain(*repaid):
    x = sum(d * (10_000 + BONUS) // 10_000 // 400 for d in repaid)
    out = (x - x * 5 // 10_000) * 400
    return out - out * x // DEPTH - sum(repaid)


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["MidnightBidLiquidator"]["bin-runtime"]
    assert len(now) > 2000 and u.RUNTIME[2:-106] == now[:-106]


@need_evm
def test_evm_exact_profit_for_many_users_and_for_a_part(env):
    everyone = sum(DEBTS.values())
    assert sim(env, [BIG], DEBTS[BIG]) == gain(DEBTS[BIG]) > 0
    assert sim(env, list(DEBTS), everyone) == gain(*DEBTS.values())
    # もう誰かに取られた人・借金の無い人は飛ばして、残りの人の分だけ取る
    assert sim(env, [BIG, A(0xDEAD), SMALL], everyone) == gain(DEBTS[BIG], DEBTS[SMALL])
    # 借りた額が足りなければ、最後の人は残りの分だけ返す
    assert sim(env, [BIG], 10_000 * 10 ** 6) == gain(10_000 * 10 ** 6) > 0
    assert sim(env, [MIDDLE, BIG], 6_000 * 10 ** 6) == gain(5_000 * 10 ** 6, 1_000 * 10 ** 6)


@need_evm
def test_evm_short_collateral_and_cash_collateral(env):
    # 担保が借金に足りない人：全部返す形は断られ、担保を全部受け取る形で通る
    x = 101 * 10 ** 4
    paid = x * 400 * 10_000 // (10_000 + BONUS)
    out = (x - x * 5 // 10_000) * 400
    assert sim(env, [SHORT], 1_000 * 10 ** 6) == out - out * x // DEPTH - paid > 0
    # 担保が USDC の人：売らない（route は空）。上乗せがそのまま残る
    assert sim(env, [CASHU], 1_000 * 10 ** 6, index=1, route=[]) == 10 * 10 ** 6


@need_evm
def test_evm_reverts(env, monkeypatch):
    def kind(fn):
        with pytest.raises(u.RpcError) as e:
            fn()
        return u.classify_revert(e.value)[1], e.value.data[:10]
    ok = gain(DEBTS[BIG])
    assert sim(env, [BIG], DEBTS[BIG], ok) == ok
    assert kind(lambda: sim(env, [BIG], DEBTS[BIG], ok + 1))[0] == "NotEnoughProfit"
    assert kind(lambda: sim(env, [A(0xDEAD)], 10 ** 6))[0] == "NothingLiquidated"
    assert kind(lambda: sim(env, [BIG], DEBTS[BIG], route=[]))[0] == "BadRoute"                                # WBTC を持ったまま終わる道は無い
    assert kind(lambda: sim(env, [BIG], DEBTS[BIG], route=[[env.pool, env.btc]]))[0] == "BadRoute"
    assert kind(lambda: sim(env, [BIG], DEBTS[BIG], route=[[env.short_pool, env.usdc]]))[0] == "SwapShort"      # 売り残しは取り消し
    assert kind(lambda: sim(env, [BIG], DEBTS[BIG], frm=A(0xBAD)))[1] == "0x" + u.sel("NotOwner()").hex()
    for sig, types, args in (("onMorphoFlashLoan(uint256,bytes)", ["uint256", "bytes"], [1, b""]),
                             ("uniswapV3SwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 1, b""])):
        for frm in (env.morpho, env.pool, u.DRY_OWNER):
            got = kind(lambda: u.call(u.DRY_ADDR, u.sel(sig) + encode(types, args), frm=frm, override=u.dry_override()))
            assert got[1] == "0x" + u.sel("BadCallback()").hex()
    monkeypatch.setattr(u, "MIDNIGHT", env.early)                          # 期限の前は誰も清算できない
    assert kind(lambda: sim(env, [BIG], DEBTS[BIG]))[0] == "NothingLiquidated"


def eth(env, who):
    return int(_rpc(env.url, "eth_getBalance", [who, "latest"]), 16)


def deploy(env, bid=None, mid=None):
    return env.d("MidnightBidLiquidator", ["address"] * 5, [env.admin, env.morpho, mid or env.mid, env.weth, bid or env.bid])


def fire(env, c, min_profit, tip=0, coinbase=COINBASE, users=None, frm=None):
    """本物の取引を 1 本。→ (受領書, 作り手の増えた ETH からガスのチップを引いたもの)"""
    _rpc(env.url, "anvil_setCoinbase", [coinbase])
    users = users or list(DEBTS)
    base = int(_rpc(env.url, "eth_getBlockByNumber", ["latest", False])["baseFeePerGas"], 16)
    before = eth(env, coinbase)
    data = "0x" + u.liq_data(MID, 0, users, sum(DEBTS[x] for x in users), [[env.pool, env.usdc]], min_profit).hex()
    rec = env.send({"from": frm or env.admin, "to": c, "data": data, "gas": hex(3_000_000), "maxFeePerGas": hex(base * 2 + tip), "maxPriorityFeePerGas": hex(tip)})
    blk = _rpc(env.url, "eth_getBlockByNumber", [rec["blockNumber"], False])
    assert blk["miner"].lower() == coinbase
    chip = int(rec["gasUsed"], 16) * (int(rec["effectiveGasPrice"], 16) - int(blk["baseFeePerGas"], 16))
    return rec, eth(env, coinbase) - before - chip


def paid_in_event(rec, c):
    lg = [x for x in rec["logs"] if x["address"].lower() == c and x["topics"][0] == "0x" + u.kec(b"Liquidated(bytes32,uint256,uint256,uint256)").hex()]
    assert len(lg) == 1
    return decode(["uint256"] * 3, bytes.fromhex(lg[0]["data"][2:]))


def nothing_left(env, c):
    return [env.bal(t, c) for t in (env.usdc, env.weth, env.btc)] + [eth(env, c)] == [0, 0, 0, 0]


def bought(gross):
    """利益の 7 割で買える WETH。"""
    x = gross * 7000 // 10_000
    return x, (x - x * 5 // 10_000) * 10 ** 12 // 1467


@need_evm
def test_evm_pays_the_builder_out_of_profit_and_owner_gets_the_rest(env):
    """(a)(b)(d)(e)：minProfit に 1 足りなければ作り手に 1 wei も払わない。足りれば利益の 7 割相当が届き、残りは全部 owner へ。"""
    c, lent, want = deploy(env), env.bal(env.usdc, env.morpho), gain(*DEBTS.values())
    rec, got = fire(env, c, want + 1, tip=10 ** 9)
    assert rec["status"] == "0x0" and got == 0 and env.bal(env.usdc, env.admin) == env.bal(env.weth, env.admin) == 0
    rec, got = fire(env, c, 1, frm=env.other)
    assert rec["status"] == "0x0" and got == 0                              # owner 以外は断る
    rec, got = fire(env, c, want, tip=10 ** 9)
    x, w = bought(want)
    assert rec["status"] == "0x1" and got == w > 0 and paid_in_event(rec, c) == (3, want, w)
    assert got * 1467 / 1e12 == pytest.approx(0.7 * want, rel=1e-3)
    assert env.bal(env.usdc, env.admin) == want - x and env.bal(env.weth, env.admin) == 0 and env.bal(env.usdc, env.morpho) == lent
    kept_wei = (want - x) * 10 ** 12 // 1467
    assert kept_wei >= 1.5 * int(rec["gasUsed"], 16) * int(rec["effectiveGasPrice"], 16) and nothing_left(env, c)


@need_evm
def test_evm_payment_shrinks_when_gas_is_high(env):
    """(b)(c)：ガスが高いと払いが減り、owner に残る額はガス代の 1.5 倍を保つ。もっと高いと 0。"""
    c, want = deploy(env), gain(DEBTS[SMALL])                               # 約 3 ドル弱の小さい利益
    x, w = bought(want)
    keep = w * 3000 // 7000
    seen = []
    # ちょうど半分だけ払う値段・全部 owner に残しても足りない値段・ただ同然の値段
    for price in ((keep + w // 2) // 1_350_000, (keep + w) // 1_350_000 + 10 ** 6, keep // 1_350_000 // 2):
        snap = _rpc(env.url, "evm_snapshot", [])
        _rpc(env.url, "anvil_setNextBlockBaseFeePerGas", [hex(price)])
        _rpc(env.url, "anvil_setCoinbase", [COINBASE])
        b0, u0, w0 = eth(env, COINBASE), env.bal(env.usdc, env.admin), env.bal(env.weth, env.admin)
        data = "0x" + u.liq_data(MID, 0, [SMALL], DEBTS[SMALL], [[env.pool, env.usdc]], want).hex()
        rec = env.send({"to": c, "data": data, "gas": hex(3_000_000), "maxFeePerGas": hex(price), "maxPriorityFeePerGas": "0x0"})
        assert rec["status"] == "0x1" and int(rec["effectiveGasPrice"], 16) == price
        got = eth(env, COINBASE) - b0
        need = price * 1_350_000
        assert got == max(0, w - max(0, need - keep)) == paid_in_event(rec, c)[2]
        rest = env.bal(env.weth, env.admin) - w0
        assert rest == w - got and env.bal(env.usdc, env.admin) - u0 == want - x and nothing_left(env, c)
        used = int(rec["gasUsed"], 16) * price
        if got:
            assert rest + (want - x) * 10 ** 12 // 1467 >= 1.5 * used
        seen.append(got)
        # 単位の見込み（ドル）が契約と同じ分け方になる
        pay, kept = u.split_profit(want / 1e6, 1467.0, price)
        assert pay == pytest.approx(got * 1467 / 1e18, abs=2e-3) and kept == pytest.approx((want - x) / 1e6 + rest * 1467 / 1e18, abs=2e-3)
        _rpc(env.url, "evm_revert", [snap])
    assert 0 < seen[0] < w and seen[1] == 0 and seen[2] == w


@need_evm
def test_evm_no_payment_when_the_pool_is_not_for_the_loan_token(env):
    """借りる通貨がプールの相手でない市場では、払わずに利益を全部 owner へ。"""
    other = env.d("MockBidPool", ["address", "address", "uint256"], [env.btc, env.weth, 10 ** 15])
    c, want = deploy(env, bid=other), gain(*DEBTS.values())
    rec, got = fire(env, c, want)
    assert rec["status"] == "0x1" and got == 0 and paid_in_event(rec, c) == (3, want, 0)
    assert env.bal(env.usdc, env.admin) == want and nothing_left(env, c)


@need_evm
def test_evm_reverts_whole_when_payment_cannot_be_made(env):
    """払う WETH を買いきれない・作り手が ETH を受け取らないときは、全部取り消し（owner にも作り手にも動かない）。"""
    short = env.d("MockBidPool", ["address", "address", "uint256"], [env.usdc, env.weth, 10])
    rec, got = fire(env, deploy(env, bid=short), 1)
    assert rec["status"] == "0x0" and got == 0
    rec, got = fire(env, deploy(env), 1, coinbase=env.d("NoEth"))
    assert rec["status"] == "0x0" and got == 0 and env.bal(env.usdc, env.admin) == env.bal(env.weth, env.admin) == 0


@need_evm
def test_evm_builder_cannot_reenter_while_being_paid(env):
    """清算の最中（実行中の印が立っている間）でも、作り手からの呼び戻し・引き出しは断る。"""
    evil, c = env.d("EvilBuilder"), deploy(env)
    rec, got = fire(env, c, 1, coinbase=evil)
    assert rec["status"] == "0x1" and got == paid_in_event(rec, c)[2] > 0 and nothing_left(env, c)
    assert decode(["uint256"], u.call(evil, u.sel("tried()")))[0] == 1 and decode(["bool"], u.call(evil, u.sel("broke()")))[0] is False


@need_evm
def test_evm_callbacks_and_rescue_are_closed_on_the_deployed_contract(env):
    c = deploy(env)
    for sig, types, args in (("uniswapV3SwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 1, b""]),
                             ("onMorphoFlashLoan(uint256,bytes)", ["uint256", "bytes"], [1, b""]),
                             ("rescue(address,uint256)", ["address", "uint256"], [env.usdc, 0])):
        data = "0x" + (u.sel(sig) + encode(types, args)).hex()
        for frm in (env.other,) if sig.startswith("rescue") else (env.other, env.admin):
            assert env.send({"from": frm, "to": c, "data": data})["status"] == "0x0"
    for who in (env.bid, env.pool, env.morpho):                             # 本物のプール・Morpho からでも、清算の最中でなければ断る
        with pytest.raises(u.RpcError) as e:
            u.call(c, u.sel("uniswapV3SwapCallback(int256,int256,bytes)") + encode(["int256", "int256", "bytes"], [1, 1, b""]), frm=who)
        assert e.value.data[:10] == "0x" + u.sel("BadCallback()").hex()


@pytest.fixture
def looker(env, monkeypatch):
    real = u.call
    monkeypatch.setattr(u, "call", lambda to, data, **k: encode(["int256"], [1467 * 10 ** 8]) if to == u.ETH_FEED else real(to, data, **k))
    monkeypatch.setattr(u, "read_debts", lambda st, mid, everyone=False: {x: DEBTS.get(x, 0) for x in st["users"][mid]})
    m = {"loan": env.usdc, "colls": [env.btc, env.usdc], "maturity": 1000}
    st = {"users": {MID: {x: [env.btc] for x in (*DEBTS, A(0xDEAD))}}, "routes": {env.btc: {"t": 10 ** 12, "v": u.ROUTES_V, "r": [[[env.pool, env.usdc]]]}}}
    return m, st


@need_evm
def test_look_finds_the_best_size_and_asks_once(env, looker, monkeypatch):
    m, st = looker
    res = {**new_res(), "head": 55}
    row = u.look(st, MID, m, 1120, res)
    # 45,300 USDC の全部より、途中の額のほうが残る。全部の額を手で計算して比べる
    best = max(gain(a) for a in (2_000 * 10 ** 6, 5_000 * 10 ** 6, 10_000 * 10 ** 6, 20_000 * 10 ** 6))
    assert row["best_usd"] == pytest.approx(max(best, gain(*DEBTS.values())) / 1e6, abs=1e-3) and row["borrow_usd"] == 20_000
    assert row["after_sec"] == 120 and row["left_users"] == 3 and row["gas_src"] == "estimate" and row["gas"] > 100_000
    gp = u.prices()[1]
    pay, kept = u.split_profit(row["gross_usd"], 1467.0, gp)
    assert row["pay_usd"] == pytest.approx(pay, abs=1e-3) and row["net_usd"] == pytest.approx(kept - row["gas_usd"], abs=1e-3)
    assert row["net_usd"] < 0.31 * row["gross_usd"] and res["gross_usd"] == pytest.approx(row["best_usd"], abs=1e-3) and row["sender_ok"] is True
    assert res["sim_positive_step"] == 1 and res["est_net_usd"] == pytest.approx(row["net_usd"], abs=1e-3) and len(res["intents"]) == 1
    args = decode(u.LIQ_TYPES, bytes.fromhex(res["intents"][0]["data"][10:]))
    assert args[2][0] == BIG and set(args[2]) == set(DEBTS) and args[3] == 20_000 * 10 ** 6 and args[5] / 1e6 >= max(row["best_usd"] / 2 - 1e-3, 1.5 * row["gas_usd"] - 1e-3)
    assert st["seen"][MID + BIG] == {"block": 55, "net": row["net_usd"], "race": "unknown"}
    for after in (1130, 1120 + u.RESEND_SEC):                              # 状況（純益）が変わらない間は、同じ依頼を出し直さない
        again = new_res()
        u.look(st, MID, m, after, again)
        assert "intents" not in again and again["sim_positive_step"] == 0 and again["est_net_usd"] == 0
    st["sent"] = {k: [v[0], v[1] / 2, v[2]] for k, v in st["sent"].items()}      # 純益が 1.2 倍より増えたら出し直すが、数え直さない
    more = new_res()
    u.look(st, MID, m, 1120 + u.RESEND_SEC, more)
    assert len(more["intents"]) == 1 and more["sim_positive_step"] == 0 and more["est_net_usd"] == 0
    st["sent"] = {k: [v[0], v[1], v[2] + 1] for k, v in st["sent"].items()}      # 借金が変わったとき（一部だけ取れた後）も出し直す
    part = new_res()
    u.look(st, MID, m, 1120 + 2 * u.RESEND_SEC, part)
    assert len(part["intents"]) == 1 and part["est_net_usd"] == 0


@need_evm
def test_look_does_not_ask_when_gas_eats_the_profit(env, looker, monkeypatch):
    m, st = looker
    monkeypatch.setattr(u, "prices", lambda: (1467.0, 10 ** 12))           # 1,000 gwei
    res = new_res()
    row = u.look(st, MID, m, 1120, res)
    assert row["best_usd"] > 0 > row["net_usd"] and "intents" not in res and res["fail_kind"] == {"sim_negative": 1} and res["positive"] == 0


@need_evm
def test_rehearsal_moves_only_the_clock(env, looker, monkeypatch):
    """期限の前の市場でも、時刻だけ進めれば試せる。成績には数えない。"""
    m, st = looker
    real = u.call
    seen = []

    def fake(to, data, at=None, **k):                                      # この PC の anvil は時刻の上書きを受けないことがあるので、渡し方だけ確かめる
        seen.append(at)
        return real(to, data, **k)
    monkeypatch.setattr(u, "call", fake)
    st["markets"] = {MID: {**m, "maturity": 5_000}}
    monkeypatch.setattr(u.time, "time", lambda: 4_000.0)
    rows = u.rehearse(st, 4_000.0)
    assert [r["sec"] for r in rows] == list(u.REHEARSE_AT) and all(r["rank_usd"] > 0 for r in rows)
    assert {a for a in seen if a} == {5_000 + s for s in u.REHEARSE_AT} and "seen" not in st and "sent" not in st


def test_time_override_is_passed_to_the_node(monkeypatch):
    got = []
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: got.append(p) or "0x")
    u.call(A(1), b"\x01", override={A(1): {"code": "0x"}}, at=1798210920)
    u.call(A(1), b"\x01")
    assert got[0][2:] == [{A(1): {"code": "0x"}}, {"time": hex(1798210920)}] and len(got[1]) == 2


def test_routes_prefer_the_cheap_pool_when_it_is_deep_enough(monkeypatch):
    pools = {(u.WBTC, u.USDC, 500): (A(1), 33_623 * 10 ** 6), (u.WBTC, u.USDC, 3000): (A(2), 5_801_735 * 10 ** 6), (u.WBTC, u.WETH, 500): (A(3), 10_129 * 10 ** 18),
             (u.WBTC, u.WETH, 3000): (A(4), 13_881 * 10 ** 18), (u.WETH, u.USDC, 500): (A(5), 8_498_433 * 10 ** 6)}      # 12-23 の残高

    def mc(calls, block="latest"):
        out = []
        for to, data in calls:
            if data[:4] == u.S_V3POOL:
                a, b, f = decode(["address", "address", "uint24"], data[4:])
                out.append((True, encode(["address"], [pools.get((a, b, f), (u.ZERO,))[0]])))
            else:
                who = decode(["address"], data[4:])[0]
                out.append((True, encode(["uint256"], [next(n for p, n in pools.values() if p == who)])))
        return out
    monkeypatch.setattr(u, "multicall", mc)
    assert u.find_routes(u.WBTC) == [[[A(2), u.USDC]], [[A(3), u.WETH], [A(5), u.USDC]]]
    assert u.find_routes(u.USDC) == [[]] and u.find_routes(A(0xBAD)) == []
    # 12-23 15:35：cbBTC は 3 段。WBTC から USDT か WETH をはさむ（WBTC → USDC の直は 0.3%）
    pools.update({(u.CBBTC, u.WBTC, 100): (A(6), 145 * 10 ** 8), (u.WBTC, u.USDT, 500): (A(7), 2_227_922 * 10 ** 6), (u.USDT, u.USDC, 100): (A(8), 7_285_075 * 10 ** 6)})
    r = u.find_routes(u.CBBTC)
    assert r == [[[A(6), u.WBTC], [A(2), u.USDC]], [[A(6), u.WBTC], [A(7), u.USDT], [A(8), u.USDC]], [[A(6), u.WBTC], [A(3), u.WETH], [A(5), u.USDC]]]
    assert all(len(x) <= 3 and x[-1][1] == u.USDC for x in r + u.find_routes(u.WBTC))      # 契約の上限は 3 段


def test_watch_window(monkeypatch):
    """期限の前は待つだけ。期限の後 10 分は 12 秒おき、その後は 1 回に 1 度、2 時間を過ぎたら 10 分おき。"""
    clock = [10_000_000.0]
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    monkeypatch.setattr(u.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(u, "rpc", lambda *a, **k: "0x64")
    backs = []
    monkeypatch.setattr(u, "scan", lambda st, h, r, back=True: backs.append(back) or [])
    monkeypatch.setattr(u, "load_markets", lambda st: None)
    looks = []
    monkeypatch.setattr(u, "look", lambda st, i, m, now, res: looks.append(now) or {"net_usd": -1.0})

    def go(after, **kw):
        looks.clear()
        st = {"users": {}, "rehearse_t": clock[0], "markets": {MID: {"loan": u.USDC, "maturity": clock[0] - after, "colls": []}}, **kw}
        return u.step(st), st, len(looks)
    r, _st, n = go(-1_000)
    assert n == 0 and r["errors"] == 0 and r["fail_kind"] == {"no_opportunity": 1} and r["next"][0]["in_sec"] == 1_000
    assert go(u.WATCH_FROM - 5)[2] == 1                                    # 始まる前に回が始まったら、始まってから見る
    assert go(120)[2] == 2 and go(3_000)[2] == 1 and go(7_400)[2] == 1
    r, st, n = go(9_000)
    assert n == 1
    looks.clear()
    u.step(st)
    assert looks == []                                                     # 10 分たつまでは見ない
    clock[0] += u.TAIL_GAP
    u.step(st)
    assert len(looks) == 1
    assert go(u.TAIL_TO + 10)[2] == 0
    # 12-23：期限の 2 分前から 2 時間後までは、古いログを読まない（見る時間を残す）
    for after, back in ((-1_000, True), (-u.HOT_BEFORE - 1, True), (-u.HOT_BEFORE, False), (60, False), (u.WATCH_TO, False), (u.WATCH_TO + 1, True)):
        backs.clear()
        go(after)
        assert backs == [back], after


def test_scan_without_back_reads_only_new_logs(monkeypatch):
    asked = []
    monkeypatch.setattr(u, "get_logs", lambda lo, hi: asked.append((lo, hi)) or [])
    st = {"fwd": 90, "back": 90, "back_floor": 50}
    u.scan(st, 120, new_res(), back=False)
    assert asked == [(90, 120)] and st["back"] == 90 and st["fwd"] == 121


def test_rehearsal_has_its_own_time_and_says_when_it_runs_out(monkeypatch):
    """12-23：集める時間が長い回でも予行は動く。時間が切れたら 0 行ではなく out_of_time を残す。"""
    clock = [4_000.0]
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    monkeypatch.setattr(u, "prices", lambda: (1_500.0, 10 ** 9))
    monkeypatch.setattr(u, "read_debts", lambda st, mid: {A(7): 5})

    def search(*a, **k):
        clock[0] += 15
        return None, {"x": 1}
    monkeypatch.setattr(u, "search", search)
    st = {"markets": {MID: {"loan": u.USDC, "maturity": 90_000}, "0x" + "ab" * 32: {"loan": u.USDC, "maturity": 90_001}}}
    rows = u.rehearse(st, 4_000.0 - 500)                                    # 回の始めから 500 秒たっていても始める
    assert [r.get("took") for r in rows] == [15, 15, 15, None] and rows[-1]["why"] == {"out_of_time": 1}


@need_evm
def test_batched_search_equals_one_by_one(env, looker, monkeypatch):
    """12-23：まとめて試した値は、1 つずつの値と同じ。探した答えも前からの探し方と同じか、より多く残る。"""
    m, st = looker
    arts = solc_json(ROOT / "bots" / "fb_liq_morpho_flr" / "contracts" / "test" / "Mocks.sol")["Multicall"]
    h = _rpc(env.url, "eth_sendTransaction", [{"from": _rpc(env.url, "eth_accounts", [])[0], "data": "0x" + arts["bin"], "gas": hex(3_000_000)}])
    rec = None
    while not rec:
        rec = _rpc(env.url, "eth_getTransactionReceipt", [h])
    monkeypatch.setattr(u, "MULTICALL3", rec["contractAddress"])
    debts = u.read_debts(st, MID)
    route = [[env.pool, env.usdc]]
    jobs = [(0, us, a, route) for rows in u.plans(debts, st["users"][MID], env.btc) for us, a in rows] + [(0, [BIG], 10 ** 9, [[env.short_pool, env.usdc]])]
    got = u.sim_batch(MID, jobs)
    assert len(got) >= 5 and any(isinstance(x, int) for x in got)
    for (i, us, a, r), x in zip(jobs, got):
        try:
            one = sim(env, us, a, route=r)
        except u.RpcError as e:
            one = u.classify_revert(e)[1]
        assert x == one, (us, a)
    calls = []
    real = u.call
    monkeypatch.setattr(u, "call", lambda *a, **k: calls.append(1) or real(*a, **k))
    fast, why = u.search(st, MID, m, debts, 1120, 1467.0, 10 ** 8)
    n_fast = len(calls)
    slow, _ = u.search_slow(st, MID, m, debts, 1120, 1467.0, 10 ** 8)
    assert not any(k.startswith("batch_failed") for k in why)
    assert fast["rank"] >= slow["rank"] and fast["borrow"] == slow["borrow"] and n_fast < len(calls) - n_fast


def test_batches_stay_under_the_gas_cap_and_failures_fall_back(monkeypatch):
    jobs = [(0, ["u"] * n, 1, []) for n in (1, 25, 25, 25, 25, 25, 1, 3)]
    parts = u.batches(jobs)
    assert [j for p in parts for j in p] == jobs and len(parts) > 1
    assert all(sum(1.4 * (u.GAS_FIRST + u.GAS_NEXT * (len(j[1]) - 1)) for j in p) <= u.BATCH_GAS + 10 for p in parts)
    monkeypatch.setattr(u, "sim_batch", lambda *a: 1 / 0)
    monkeypatch.setattr(u, "search_slow", lambda *a: ({"rank": 1}, {}))
    monkeypatch.setattr(u, "routes_of", lambda *a: [[]])
    best, why = u.search({"users": {MID: {A(7): [A(1)]}}}, MID, {"colls": [A(1)]}, {A(7): 5 * 10 ** 9}, 0, 1.0, 1)
    assert best == {"rank": 1} and any(k.startswith("batch_failed") for k in why)


def test_batch_out_of_gas_is_split_in_halves_not_one_by_one(monkeypatch):
    """12-23：提供元がまとめた試算を out of gas で断ったら、半分に分ける。順番は変えない。ガスと関係ない失敗は、そのまま上げる。"""
    jobs, asked = [(k, ["a"], k, []) if True else (k, ["a"], k) for k in range(20)], []

    def fake(js):
        asked.append(len(js))
        if len(js) > 6:
            raise RuntimeError("out of gas: gas required exceeds allowance")
        return [j[0] for j in js]
    monkeypatch.setattr(u, "sim_batch", lambda m, js, at=None: fake(js))
    assert u.sim_split("m", jobs) == list(range(20)) and len(asked) == 7
    assert u.job_gas(jobs[0]) * len(jobs) <= u.BATCH_GAS
    asked.clear()
    monkeypatch.setattr(u, "sim_batch", lambda m, js, at=None: 1 / 0)
    try:
        u.sim_split("m", jobs)
        raise AssertionError("上がらない")
    except ZeroDivisionError:
        pass


def test_routes_are_not_reread_around_maturity(monkeypatch):
    asked = []
    monkeypatch.setattr(u, "find_routes", lambda c: asked.append(c) or [["new"]])
    old = {"t": 0, "r": [["old"]]}
    now = u.ROUTES_TTL + 1
    assert u.routes_of({"routes": {"0xc": dict(old)}, "hot": True}, "0xc", now) == [["old"]] and asked == []
    assert u.routes_of({"routes": {"0xc": dict(old)}, "hot": False}, "0xc", now) == [["new"]]
    assert u.routes_of({"routes": {}, "hot": True}, "0xc", now) == [["new"]] and len(asked) == 2      # 知らない担保は、その時でも探す
    # 道の探し方を変えたら（番号が違えば）、6 時間を待たずに読み直す。期限の前後は読み直さない
    fresh = {"t": now, "r": [["old"]]}
    st = {"routes": {"0xc": dict(fresh)}, "hot": True}
    assert u.routes_of(st, "0xc", now) == [["old"]] and len(asked) == 2
    st["hot"] = False
    assert u.routes_of(st, "0xc", now) == [["new"]] and u.routes_of(st, "0xc", now) == [["new"]] and len(asked) == 3


def test_intent_leaves_at_once_and_next_run_starts_from_the_unseen_market(monkeypatch):
    """12-25：依頼が出たら残りの市場を待たずに回を終える（前は全部の市場を試し終わるまで渡さなかった）。次の回は見ていない市場から始める。"""
    clock = [10_000_000.0]
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    monkeypatch.setattr(u.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(u, "rpc", lambda *a, **k: "0x64")
    monkeypatch.setattr(u, "scan", lambda st, h, r, back=True: [])
    monkeypatch.setattr(u, "load_markets", lambda st: None)
    mids, looks, good = ["0x" + c * 64 for c in "abcd"], [], {"0x" + "a" * 64}

    def look(st, i, m, now, res):
        looks.append(i)
        clock[0] += 20                                     # 1 市場に 20 秒かかる
        if i in good:
            res.setdefault("intents", []).append({"chain": u.CHAIN, "data": "0x", "why": i})
            good.discard(i)
        return {"net_usd": 1.0}
    monkeypatch.setattr(u, "look", look)
    st = {"users": {}, "rehearse_t": clock[0], "markets": {i: {"loan": u.USDC, "maturity": clock[0] - 5, "colls": []} for i in mids}}
    t0 = clock[0]
    r = u.step(st)
    assert looks == mids[:1] and len(r["intents"]) == 1 and clock[0] - t0 == 20      # 前の作りでは 4 市場ぶんの 80 秒
    r = u.step(st)
    assert looks[1:] == mids[1:] + mids[:1] and "intents" not in r                   # 見ていない 3 つが先、見た市場は最後


def test_rehearsal_reaches_every_market(monkeypatch):
    """12-25：予行は前の回の続きから。前は毎回 1 つ目の市場から始め、中継が混むと後ろの市場が時間切れになっていた。"""
    clock = [4_000.0]
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    monkeypatch.setattr(u, "prices", lambda: (1_500.0, 10 ** 9))
    monkeypatch.setattr(u, "read_debts", lambda st, mid: {A(7): 5})
    seen = set()

    def search(state, mid, m, debts, now, eth, gp, at=None):
        clock[0] += 15
        seen.add((mid, at - m["maturity"]))
        return None, {"x": 1}
    monkeypatch.setattr(u, "search", search)
    mids = ["0x" + c * 64 for c in "abcd"]
    st = {"markets": {i: {"loan": u.USDC, "maturity": 90_000} for i in mids}}
    for _ in range(4):
        u.rehearse(st, 4_000.0)
        clock[0] += 1_800
    assert seen == {(i, s) for i in mids for s in u.REHEARSE_AT}


def test_one_failed_part_does_not_redo_everything_slowly(monkeypatch):
    """12-25：まとまりの 1 つが読めなくても、読めた分で決める。全部だめなときだけ 1 つずつの試しに落とす。"""
    monkeypatch.setattr(u, "routes_of", lambda st, c, now: [[[A(9), u.USDC]]])
    monkeypatch.setattr(u, "BATCH_GAS", 1)                 # 1 つずつ別のまとまりにする
    slow, n = [], [0]
    monkeypatch.setattr(u, "search_slow", lambda *a, **k: slow.append(1) or (None, {}))

    def split(mid, jobs, at=None):
        n[0] += 1
        if n[0] == 1 or slow is None:
            raise RuntimeError("Read timed out.")
        return [50 * 10 ** 6] * len(jobs)
    monkeypatch.setattr(u, "sim_split", split)
    st = {"users": {MID: {A(7): [A(5)]}}}
    best, why = u.search(st, MID, {"colls": [A(5)]}, {A(7): 9_000 * 10 ** 6}, 0, 1_500.0, 10 ** 8)
    assert best and best["profit"] == 50 * 10 ** 6 and why == {"part_failed": 1} and not slow

    def dead(mid, jobs, at=None):
        raise RuntimeError("Read timed out.")
    monkeypatch.setattr(u, "sim_split", dead)
    best, why = u.search(st, MID, {"colls": [A(5)]}, {A(7): 9_000 * 10 ** 6}, 0, 1_500.0, 10 ** 8)
    assert best is None and slow == [1] and list(why) == ["batch_failed:Read timed out."]


def test_growing_profit_is_asked_again_every_block(monkeypatch):
    """12-25：取り分が 1 ブロックで 1.2 倍以上に増えている間は、毎ブロック依頼を出し直す。増えていなければ出し直さない。"""
    profit = [100 * 10 ** 6]
    monkeypatch.setattr(u, "prices", lambda: (1_500.0, 10 ** 8))
    monkeypatch.setattr(u, "read_debts", lambda st, mid, everyone=False: {A(7): 9_000 * 10 ** 6})
    monkeypatch.setattr(u, "search", lambda *a, **k: ({"rank": 1.0, "profit": profit[0], "route": [[A(9), u.USDC]], "users": [A(7)], "borrow": 10 ** 9, "index": 0, "mid": MID}, {}))
    monkeypatch.setattr(u, "gas_usd", lambda best, eth, gp: (0.1, 700_000, "x"))
    st, m, asked = {"users": {MID: {A(7): [A(5)]}}}, {"loan": u.USDC, "maturity": 1_000, "colls": [A(5)]}, []
    for k in range(6):                                     # 6 ブロック：初めの 3 回は増え、後の 3 回は同じ
        res = new_res()
        u.look(st, MID, m, 1_060 + 12 * k, res)
        asked.append(len(res.get("intents", [])))
        if k < 2:
            profit[0] = profit[0] * 13 // 10
    assert asked == [1, 1, 1, 0, 0, 0]                     # 前（60 秒）は [1, 0, 0, 0, 0, 1]


def test_early_after_maturity_only_tries_sizes_that_can_win():
    """12-25：期限の直後は、足りないと分かっている大きい額を試さない（試算のガスが 3 割以上減る）。後の時間は前と同じ。"""
    usd = [24_780_902, 15_969_619, 784_190, 553_199, 216_641, 20_000, 5_000, 300, 50, 20]
    debts = {A(100 + i): x * 10 ** 6 for i, x in enumerate(usd)}
    users, m = {a: [A(5)] for a in debts}, {"maturity": 1_000_000}

    def parts(after):
        rows = u.plans(debts, users, A(5), u.early_cap(m, m["maturity"] + after))
        return [a for r in rows for _, a in r], sum(u.job_gas((0, us, a, [])) for r in rows for us, a in r)
    full, gas_full = parts(3_000)
    assert max(full) == sum(debts.values()) + 1 and u.early_cap(m, m["maturity"] + 901) is None and u.early_cap(m, 999_000) is None
    early, gas_early = parts(120)
    assert max(early) == 500_000 * 10 ** 6 and set(early) <= set(full) and gas_early < 0.7 * gas_full
    assert max(parts(600)[0]) == 1_000_000 * 10 ** 6
    few = {A(7): 40_000 * 10 ** 6}                          # 残りが少なければ、全部返す案も早い時間から試す
    assert max(a for r in u.plans(few, {A(7): [A(5)]}, A(5), 500_000 * 10 ** 6) for _, a in r) == 40_000 * 10 ** 6 + 1


@need_evm
def test_spares_keep_the_request_alive_when_the_big_one_is_taken_first(env, looker, monkeypatch):
    """12-25：依頼を出してから送るまでに大口を取られても、同じ依頼が次の人で成り立つ。誰も取っていなければ利益は同じ。"""
    m, st = looker
    res = new_res()
    u.look(st, MID, m, 1120, res)
    mid, i, line, borrow, route, _floor = decode(u.LIQ_TYPES, bytes.fromhex(res["intents"][0]["data"][10:]))
    assert line[0] == BIG and set(line) == set(DEBTS)                      # 借金の無い人（0xDEAD）は入れない

    def run(who):
        data = u.S_LIQUIDATE + encode(u.LIQ_TYPES, [mid, i, who, borrow, route, 1])
        return decode(["uint256"], u.call(u.DRY_ADDR, data, frm=u.DRY_OWNER, override=u.dry_override(), gas=u.SIM_GAS))[0]
    assert run([BIG]) - run(line) in (0, 1) and run(line) > 0              # 借金 + 1 単位を借りる組では、余りの 1 単位（0.000001 USDC）が予備の返済に回る
    env.t(env.mid, "set(address,uint256,uint256,uint256)", BIG, 0, 0, 0)   # 先に取られた
    with pytest.raises(u.RpcError) as e:
        run([BIG])
    assert u.classify_revert(e.value)[1] == "NothingLiquidated"
    assert run(line) > 0


def test_spares_are_the_next_biggest_with_the_same_collateral():
    debts = {A(1): 9, A(2): 8, A(3): 0, A(4): 7, A(5): 6, **{A(100 + n): 1 for n in range(40)}}
    users = {x: ["0xc"] for x in debts}
    users[A(4)] = ["0xother"]
    got = u.with_spares({"users": [A(1)]}, debts, users, "0xc")
    assert got[:3] == [A(1), A(2), A(5)] and len(got) == 1 + u.SPARES and A(3) not in got and A(4) not in got
    assert u.with_spares({"users": [A(1), A(2)]}, {A(1): 9, A(2): 8}, users, "0xc") == [A(1), A(2)]


def test_gas_guess_counts_only_the_picked_borrowers(monkeypatch):
    """見積もれないときのガスは、選んだ人数で数える（予備の分まで清算の費用で数えると、小さい機会を赤字と読む）。"""
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(u.RpcError("no estimate")))
    best = {"mid": MID, "index": 0, "users": [A(1)], "borrow": 1, "route": [[A(9), A(8)]]}
    one = u.gas_usd(best, 1500.0, 10 ** 9)
    assert one[2] == "fallback" and u.gas_usd({**best, "users": [A(n) for n in range(1, 9)], "n": 1}, 1500.0, 10 ** 9) == one

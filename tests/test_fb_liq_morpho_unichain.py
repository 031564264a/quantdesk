"""bots/fb_liq_morpho_unichain のテスト。前半はネットワークなし。後半は anvil に Morpho・オラクル・Uniswap v4 の PoolManager・WETH のまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだコードと、デプロイした契約の両方で、利益・返済・取り消しを確かめる（anvil・solc が無ければ飛ばす）。"""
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

UNIT = "fb_liq_morpho_unichain"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18
TX1 = "0x7c0b5014b8fa08044a62244415d2891c248888b426da556ae9751c9ea0605434"


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)
ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")
SOL = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == [] and 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and "8545/live" not in src
    for f in (UNITDIR / "unit.py", UNITDIR / "live" / "Contract.sol", UNITDIR / "live" / "live.yaml", UNITDIR / "manifest.yaml", UNITDIR / "contracts" / "test" / "Mocks.sol"):
        low = f.read_text(encoding="utf-8").lower()
        for bad in ("private" + "_key", "secret", "mnemonic"):
            assert bad not in low, (f, bad)
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, TX1):
        assert key in man
    assert TX1 in src[:3000] and "0xa8fcef0f8959befccd10060df57e51fad3fb44cc" in src[:3000]
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == [u.CHAIN] and cfg["args_" + u.CHAIN] == [u.MORPHO, u.MANAGER, u.WETH]
    assert ai_live.static_check(SOL, cfg["entry"]) == [] and ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_RUN.hex()
    if u.CHAIN in ai_live.CASH:                                                    # 12-23 の時点では unichain は CASH に無い（判定役に頼む）。足されたら、利益の通貨が入っていること
        assert set(u.DECIMALS) <= set(ai_live.CASH[u.CHAIN])
    assert all(len(m) == 66 for m in u.SEEDS) and len(u.SEEDS) == 5 and all(len(x) == 42 and x == x.lower() for us in u.SEEDS.values() for x in us)
    assert all(len(a) == 42 and a == a.lower() for a in (u.MORPHO, u.MANAGER, u.WETH, u.USDC, u.USDT0, u.PRICE_ORACLE))


def test_min_profit_and_ladder():
    assert u.min_profit_for(1000, 100) == 500 and u.min_profit_for(1000, 500) == 750 and u.min_profit_for(1000, 5000) == 1000
    p = {"mp": [u.USDC], "shares": 10 ** 15, "debt": 1000 * 10 ** 6, "coll": 5}
    assert u.ladder(p) == [(0, 5 * 10 ** 13), (0, 15 * 10 ** 13), (0, 4 * 10 ** 14), (0, 10 ** 15), (5, 0)]
    assert u.ladder({**p, "debt": 40 * 10 ** 6}) == [(0, 10 ** 15), (5, 0)]


def test_routes_and_calldata():
    """相手の形（担保 → native ETH 500・10 → USDC 500・10）がいちばん先。WETH はほどいてから売る。calldata は相手の取引と同じ市場・借り手で組める。"""
    wbtc = "0x927b51f251480a681271180da4de28d44ec4afb8"
    rs = u.routes({}, 0, wbtc, u.USDC)
    assert rs[0] == [[u.ZERO, 500, 10], [u.USDC, 500, 10]] and [[u.ZERO, 100, 1], [u.USDC, 3000, 60]] in rs and len(rs) == 8 and rs[-2:] == [[[u.USDC, 500, 10]], [[u.USDC, 3000, 60]]]
    rw = u.routes({}, 0, u.WETH, u.USDC)
    assert all(r[0] == [u.ZERO, u.UNWRAP, 0] for r in rw[:3]) and len(rw) == 5
    p = {"mp": [u.USDC, wbtc, "0xdade74e41c52e34212c89c4372e455f2e48c7873", "0x9a6061d51743b31d2c3be75d83781fa423f53f0e", 86 * 10 ** 16], "user": "0xaa7b75d1cb91b1f261eaae69edc8899da7cc373d"}
    d = u.liq_data(p, 0, 929640379051523, rs[0], 7)
    assert d[:4] == u.S_RUN and decode([u.MP, "address", "uint256", "uint256", u.HOP + "[]", "uint256"], d[4:])[4] == ((u.ZERO, 500, 10), (u.USDC, 500, 10))
    ov = u.dry_override()[u.DRY_ADDR]["stateDiff"]
    assert [v[-40:] for v in ov.values()] == [x[2:] for x in (u.DRY_OWNER, u.MORPHO, u.MANAGER, u.WETH)]


def test_hot_and_cold_borrowers():
    m, a, b, c = "0x" + "aa" * 32, "0x" + "01" * 20, "0x" + "02" * 20, "0x" + "03" * 20
    st = {"users": {m: [a, b, c], "0x" + "bb" * 32: [a]}, "hf": {a + m: 1.05, b + m: 1.8}}
    ps = {m: [u.USDC, "0xc", "0xo", "0xi", 1], "0x" + "bb" * 32: ["0xother", "0xc", "0xo", "0xi", 1]}      # 借入が USDC・USD₮0 でない市場は見ない
    assert u.pairs_of(st, ps, False) == [(m, a), (m, b), (m, c)]
    assert u.pairs_of(st, ps, True) == [(m, a), (m, c)]


def test_rpc_down(monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("refused")))
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and json.dumps(r)


def test_scan_learns_and_judge(monkeypatch):
    m, a, b, by = list(u.SEEDS)[0], "0x" + "11" * 20, "0x" + "22" * 20, "0x" + "33" * 20
    t = lambda x: "0x" + u.pad(x).hex()  # noqa: E731
    top = u.SEEDED_TO
    logs = [{"topics": [u.T_BORROW, m, t(a), t(by)], "blockNumber": hex(top + 5), "transactionHash": "0x1"},
            {"topics": [u.T_LIQ, m, t(by), t(b)], "blockNumber": hex(top + 900), "transactionHash": "0x2"}]

    def rpc(method, p, timeout=20):
        f, to = int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)
        if to - f + 1 > 700:
            raise u.RpcError({"message": "block range too large"})
        return [x for x in logs if f <= int(x["blockNumber"], 16) <= to]
    monkeypatch.setattr(u, "rpc", rpc)
    st, res, got = {}, {"fail_kind": {}, "errors": 0}, []
    for _ in range(6):
        got += u.scan(st, top + 1200, res)
    assert got == [(top + 900, "0x2", by, b + m)] and {a, b} <= set(st["users"][m]) and st["fwd"] == top + 1200 - u.LOG_LAG + 1
    st = {"episodes": {"am": {"block": 99}}, "watched": ["bm"], "first_block": 50, "sent": {"am": 1}}
    u.judge(st, [(100, "0x1", "0xz", "am"), (101, "0x2", "0xz", "bm"), (102, "0x3", "0xz", "cm")], res)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and st["episodes"] == {} and st["sent"] == {}


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["Bot"] = solc_json(UNITDIR / "live" / "Contract.sol")["MorphoV4Liquidator"]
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
        return u.word(self.view(tok, "balanceOf(address)", ["address"], [who]))


@pytest.fixture(scope="module")
def anvil():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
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


USER, USER2 = "0x" + "77" * 20, "0x" + "88" * 20
Z = "0x" + "00" * 20
LIF = 1 / (1 - 0.3 * 0.23)


@pytest.fixture
def world(anvil, monkeypatch):
    """担保 C（1 C = 0.025 ドル）・USDC のまね・WETH のまね（1 ETH = 2,500 ドル）。売り場は v4 のまねの native/C（500・10）と native/USDC（500・10）だけ＝相手と同じ 2 段。"""
    e = anvil
    co, us, ut = (e.deploy("Token") for _ in range(3))
    weth, mgr = e.deploy("MockWeth"), e.deploy("MockManager")
    morpho, ora, ora2, irm = e.deploy("MockMorpho"), e.deploy("Oracle"), e.deploy("Oracle"), e.deploy("Irm")
    K = ["address", "address", "uint24", "int24"]
    e.tx(mgr, "set(address,address,uint24,int24,uint256,uint256)", K + ["uint256", "uint256"], [Z, co, 500, 10, 10 ** 5, 1])              # 1 ETH = 100,000 C
    e.tx(mgr, "set(address,address,uint24,int24,uint256,uint256)", K + ["uint256", "uint256"], [Z, us, 500, 10, 2500 * 10 ** 6, E18])      # 1 ETH = 2,500 USDC
    for t in (us, co):
        e.tx(t, "mint(address,uint256)", ["address", "uint256"], [mgr, 10 ** 30])
    for t in (co, weth):
        e.tx(t, "mint(address,uint256)", ["address", "uint256"], [morpho, 10 ** 30])
    _rpc(e.url, "anvil_setBalance", [weth, hex(10 ** 24)])
    e.tx(ora, "set(uint256)", ["uint256"], [25_000 * 10 ** 36 // E18])
    e.tx(ora2, "set(uint256)", ["uint256"], [2500 * 10 ** 24])
    mp, mp2 = (us, co, ora, irm, 77 * 10 ** 16), (us, weth, ora2, irm, 77 * 10 ** 16)
    from Crypto.Hash import keccak
    mid, mid2 = ("0x" + keccak.new(digest_bits=256, data=encode([u.MP], [x])).hexdigest() for x in (mp, mp2))
    for x in (mp, mp2):
        e.tx(morpho, "create((address,address,address,address,uint256))", [u.MP], [x])
    for k, x in {"RELAY": e.url, "MORPHO": morpho, "MANAGER": mgr, "WETH": weth, "USDC": us, "USDT0": ut, "DECIMALS": {us: 6, ut: 6}, "PRICE_ORACLE": ora2,
                 "MULTICALL3": e.deploy("Multicall"), "SEEDS": {mid: (USER,), mid2: (USER2,)}, "SEEDED_TO": 0, "NEAR_SEC": 0, "FULL_EVERY_SEC": 0}.items():
        monkeypatch.setattr(u, k, x)
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(5 * 10 ** 7) if m == "eth_gasPrice" else real(m, p, timeout))

    def put(debt, coll, who=USER, m=mid):
        e.tx(morpho, "put(bytes32,address,uint128,uint128)", ["bytes32", "address", "uint128", "uint128"], [bytes.fromhex(m[2:]), who, debt, coll])

    def cap(x):
        e.tx(mgr, "cap(address,address,uint24,int24,uint256)", K + ["uint256"], [Z, co, 500, 10, x])
    return {"e": e, "co": co, "us": us, "weth": weth, "mgr": mgr, "morpho": morpho, "ora": ora, "ora2": ora2, "irm": irm, "put": put, "cap": cap, "mid": mid, "mid2": mid2,
            "bot": e.deploy("Bot", ["address", "address", "address", "address"], [e.admin, morpho, mgr, weth])}


def native(e, who):
    return int(_rpc(e.url, "eth_getBalance", [who, "latest"]), 16)


@need_evm
def test_embedded_code_matches_source():
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731
    assert cut(u.RUNTIME[2:]) == cut(solc_json(UNITDIR / "live" / "Contract.sol")["MorphoV4Liquidator"]["bin-runtime"])


@need_evm
def test_two_hop_full_repay_and_real_send(world):
    m, e = world, world["e"]
    m["put"](1000 * 10 ** 6, 53_000 * E18)                                          # 上限 1020：健全
    st = {}
    r = u.step(st)
    assert r["watching"] == 1 and r["liquidatable"] == 0 and r["errors"] == 0 and "intents" not in r and r["eth_usd"] == pytest.approx(2500), r
    e.tx(m["ora"], "set(uint256)", ["uint256"], [24_000 * 10 ** 36 // E18])           # 値下がり：上限 979
    r = u.step(st)
    c = r["candidates"][0]
    # 1000 を返す → 担保 1000 × 1.0741 / 0.024 を、C → native ETH → USDC の 2 段で 0.025 で売る。刻み（50・150・400）より全部がいちばん残る
    assert c["result"] == "sim_ok" and c["part"] == 1.0 and c["hops"] == 2 and c["profit"] / 1e6 == pytest.approx(1000 * LIF * 25 / 24 - 1000, rel=1e-3) and c["by_interest"] == 0, r
    assert c["net_usd"] == pytest.approx(c["profit"] / 1e6 - c["gas_usd"], abs=1e-4) and c["gas_usd"] > 0          # 純益はガス代を引いた後
    assert r["positive"] == r["sim_positive_step"] == 1 and len(r["intents"]) == 1
    r2 = u.step(st)
    assert r2["positive"] == 0 and r2["sim_positive_now"] == 1 and "intents" not in r2  # 同じ機会は 1 回だけ数え、同じ状況の依頼は出し直さない
    data, before = bytes.fromhex(r["intents"][0]["data"][2:]), e.bal(m["us"], e.admin)
    assert e.send(m["bot"], data, frm=e.other)["status"] == "0x0"                       # owner 以外は呼べない
    assert e.send(m["bot"], data)["status"] == "0x1"
    assert e.bal(m["us"], e.admin) - before == c["profit"]                             # 利益は借入の通貨で owner へ
    assert e.bal(m["us"], m["bot"]) == e.bal(m["co"], m["bot"]) == native(e, m["bot"]) == 0     # 契約には何も残らない（担保も、途中の ETH も）
    assert e.bal(m["us"], m["morpho"]) == pytest.approx(1000 * 10 ** 6, abs=2)        # Morpho に返済が入った
    assert e.send(m["bot"], data)["status"] == "0x0"                                    # 2 回目は健全なので取り消し
    _rpc(e.url, "anvil_mine", [hex(5)])                                               # ログは先頭から数ブロック遅れて読む
    st["scan_t"] = 0
    r = u.step(st)
    assert r["race_cum"]["won_race"] == 1 and r["watching"] == 0                        # ログから清算を読んで数える


@need_evm
def test_weth_collateral_is_unwrapped_and_sold(world):
    """担保が WETH の市場（実物の 0x24ad6142…）：WETH を native にほどき、native → USDC の 1 つのプールで売る。"""
    m, e = world, world["e"]
    m["put"](1000 * 10 ** 6, 53 * 10 ** 16, USER2, m["mid2"])                         # 0.53 ETH = 1,325 ドル、上限 1,020
    e.tx(m["ora2"], "set(uint256)", ["uint256"], [2400 * 10 ** 24])                    # オラクルは 2,400、売り場は 2,500
    r = u.step({})
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["hops"] == 2 and c["profit"] / 1e6 == pytest.approx(1000 * LIF * 25 / 24 - 1000, rel=1e-3), r
    before = e.bal(m["us"], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    assert e.bal(m["us"], e.admin) - before == c["profit"] and e.bal(m["us"], m["bot"]) == e.bal(m["weth"], m["bot"]) == native(e, m["bot"]) == 0


@need_evm
def test_thin_pool_sizes_down_and_not_enough_profit(world, monkeypatch):
    m, e = world, world["e"]
    m["put"](1000 * 10 ** 6, 53_000 * E18)
    e.tx(m["ora"], "set(uint256)", ["uint256"], [24_000 * 10 ** 36 // E18])
    m["cap"](5_000 * E18)                                                            # 1 段目は 5,000 C（約 125 ドル）分しか売れない
    st = {}
    r = u.step(st)
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["part"] == 0.05 and c["profit"] / 1e6 == pytest.approx(50 * LIF * 25 / 24 - 50, rel=1e-3), r      # 50 ドルの刻みで取る（150 は売り切れない＝取り消し）
    before = e.bal(m["us"], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1" and e.bal(m["us"], e.admin) - before == c["profit"]
    r = u.step(st)                                                                    # 残りは次の回：持分が減ったので依頼を出し直す
    assert r["candidates"][0]["result"] == "sim_ok" and len(r["intents"]) == 1 and r["positive"] == 0, r
    m["cap"](100 * E18)
    r = u.step({})
    assert r["candidates"][0]["result"] == "sim_revert_swap" and r["positive"] == 0 and "intents" not in r     # 売れないときは機会に数えない（健全度だけでは数えない）
    m["cap"](2 ** 255)
    p = {"mp": (m["us"], m["co"], m["ora"], m["irm"], 77 * 10 ** 16), "user": USER}
    route = [[Z, 500, 10], [m["us"], 500, 10]]
    before, coll = e.bal(m["us"], e.admin), e.bal(m["co"], m["morpho"])
    assert e.send(m["bot"], u.liq_data(p, 0, 5 * 10 ** 14, route, 10 ** 12))["status"] == "0x0"      # 最低利益に届かなければ全部取り消し
    with pytest.raises(u.RpcError) as ei:
        u.rpc("eth_call", [{"from": e.admin, "to": m["bot"], "data": "0x" + u.liq_data(p, 0, 5 * 10 ** 14, route, 10 ** 12).hex(), "gas": hex(3_000_000)}, "latest"])
    assert ei.value.data[:10] == "0x" + u.sel("NotEnoughProfit(uint256,uint256)").hex()
    assert e.bal(m["us"], e.admin) == before and e.bal(m["co"], m["morpho"]) == coll and native(e, m["bot"]) == 0
    monkeypatch.setattr(u, "MIN_NET_USD", 10 ** 6)                                    # ガスの後で足りなければ依頼を出さない
    r = u.step({})
    assert r["candidates"][0]["result"] == "sim_ok" and "intents" not in r and r["positive"] == 0 and r["fail_kind"] == {"dust_skipped": 1}


@need_evm
def test_swap_short_when_pool_price_is_below_repay(world):
    """売り場の値段がオラクルより安い（1 ETH = 2,000 USDC）と、売っても返済に届かない → SwapShort で取り消し、機会に数えない。"""
    m, e = world, world["e"]
    e.tx(m["mgr"], "set(address,address,uint24,int24,uint256,uint256)", ["address", "address", "uint24", "int24", "uint256", "uint256"], [Z, m["us"], 500, 10, 2000 * 10 ** 6, E18])
    m["put"](1000 * 10 ** 6, 53_000 * E18)
    e.tx(m["ora"], "set(uint256)", ["uint256"], [24_000 * 10 ** 36 // E18])
    r = u.step({})
    assert r["liquidatable"] == 1 and r["candidates"][0]["result"] == "sim_revert_swap" and r["positive"] == 0 and r["est_net_usd"] == 0 and "intents" not in r, r
    p = {"mp": (m["us"], m["co"], m["ora"], m["irm"], 77 * 10 ** 16), "user": USER}
    with pytest.raises(u.RpcError) as ei:
        u.simulate(p, 0, 10 ** 15, [[Z, 500, 10], [m["us"], 500, 10]])
    assert ei.value.data[:10] == "0x" + u.sel("SwapShort(uint256,uint256)").hex()


@need_evm
def test_callbacks_cannot_be_called_by_others(world):
    m, e = world, world["e"]
    e.tx(m["us"], "mint(address,uint256)", ["address", "uint256"], [m["bot"], 10 ** 9])
    a = e.deploy("Attacker")
    assert decode(["bool", "bool", "bool"], e.view(a, "hit(address)", ["address"], [m["bot"]])) == (False, False, False)
    assert e.send(a, u.sel("hit(address)") + encode(["address"], [m["bot"]]))["status"] == "0x1" and e.bal(m["us"], m["bot"]) == 10 ** 9
    # 清算の最中（unlock の中）に、別の番地が呼び返し・rescue を叩いても通らない。清算そのものは成功する
    e.tx(m["mgr"], "setSpy(address)", ["address"], [a])
    m["put"](1000 * 10 ** 6, 53_000 * E18)
    e.tx(m["ora"], "set(uint256)", ["uint256"], [24_000 * 10 ** 36 // E18])
    r = u.step({})
    before = e.bal(m["us"], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    assert u.word(e.view(m["mgr"], "leaked()")) == 0 and u.word(e.view(m["mgr"], "spy()")) == int(a, 16)
    assert e.bal(m["us"], e.admin) - before == r["candidates"][0]["profit"] + 10 ** 9   # 置いてあった分も owner に戻る。ほかへは出ない
    assert e.bal(m["us"], a) == e.bal(m["co"], a) == 0


def test_scan_back_learns_relay_limit_and_pauses_without_archive(monkeypatch):
    """12-23：中継は「needs more than 40 chunks of N」と断る。上限 40×N を覚えて、広げて断られるのを繰り返さない。古いログを持たない提供元では、さかのぼりだけ休む。"""
    asked, mode = [], {"m": "limit"}

    def rpc(method, p, timeout=20):
        f, to = int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)
        asked.append(to - f + 1)
        if mode["m"] == "archive":
            raise u.RpcError({"code": -32602, "message": "Archive requests require a personal token."})
        if to - f + 1 > 4000:
            raise u.RpcError({"code": -32005, "message": "log range %d needs more than 40 chunks of 100; ask for a smaller range" % (to - f + 1)})
        return []
    monkeypatch.setattr(u, "rpc", rpc)
    st, res = {}, {"fail_kind": {}, "errors": 0}
    top = u.SEEDED_TO - 1
    u.scan_back(st, res)                                         # 1 回目は断られる → 上限 4,000 を覚える（エラーに数えない）
    assert st["back_cap"] == 4000 and st["back_chunk"] == 4000 and st["back"] == top and res["errors"] == 0 and res["fail_kind"] == {}
    for _ in range(3):
        u.scan_back(st, res)                                     # 以後は 4,000 のまま進み、断られない
    assert asked[1:] == [4000, 4000, 4000] and st["back"] == top - 12000 and st["back_chunk"] == 4000 and res["errors"] == 0
    mode["m"] = "archive"
    u.scan_back(st, res)                                         # 古いログが無い → 休む。エラーに数えず、位置も動かさない
    assert st["back"] == top - 12000 and st["back_pause_until"] > u.time.time() + 1700 and res["errors"] == 0 and "back_paused" in res
    n = len(asked)
    u.scan_back(st, res)                                         # 休みの間は聞かない
    assert len(asked) == n


def test_refresh_api_adds_old_borrowers_and_is_soft_on_failure(monkeypatch):
    """古い借り手は Morpho の API からも覚える（足すだけ）。API が落ちてもエラーに数えず、30 分後にもう一度聞く。"""
    m, a, b = "0x" + "ab" * 32, "0x" + "11" * 20, "0x" + "22" * 20
    calls = []

    class R:
        def __init__(self, j):
            self._j = j

        def json(self):
            return self._j

    class S:
        mode = "ok"

        def post(self, url, json=None, headers=None, timeout=None):
            calls.append((url, json["variables"]))
            if S.mode == "down":
                raise OSError("down")
            if S.mode == "err":
                return R({"errors": [{"message": "unknown chain"}]})
            return R({"data": {"marketPositions": {"items": [{"user": {"address": a.upper().replace("0X", "0x")}, "market": {"marketId": m}},
                                                               {"user": {"address": b}, "market": {"marketId": m}}]}}})
    monkeypatch.setattr(u, "SESSION", S())
    st, res = {"users": {m: [a]}}, {"fail_kind": {}, "errors": 0}
    u.refresh_api(st, 1000.0, res)
    assert calls == [(u.API, {"c": [130], "s": 0})] and st["users"][m] == [a, b] and st["api_added"] == 1 and st["api_next"] == 1000.0 + u.API_EVERY_SEC
    u.refresh_api(st, 1001.0, res)                               # 間隔の中では聞かない
    assert len(calls) == 1
    for mode in ("err", "down"):
        S.mode = mode
        t = st["api_next"] + 1
        u.refresh_api(st, t, res)                                # 落ちてもエラーに数えず、借り手は消さない
        assert st["users"][m] == [a, b] and res["errors"] == 0 and res["fail_kind"] == {} and st["api_next"] == t + u.API_RETRY_SEC and res["api_note"].startswith("api:")

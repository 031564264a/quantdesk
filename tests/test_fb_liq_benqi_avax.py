"""bots/fb_liq_benqi_avax のテスト（tests/test_fb_liq_tectonic_cro.py を写した）。

前半はネットワークなし。後半は anvil に Benqi・Aave v3・DEX のまね（contracts/test/Mocks.sol）を置き、単位の 1 回（step）を丸ごと動かし、
unit.py に埋め込んだ実行後バイトコードの利益・返済・取り消しを 1 単位まで確かめる。契約をふつうにデプロイして送る取引も確かめる。
"""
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

UNIT = "fb_liq_benqi_avax"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18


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


def A(n):
    return "0x%040x" % n


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True, encoding="utf-8").stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    assert check_code(SRC) == []
    assert u.INTERVAL_SEC == 30 and u.ENABLED is True and u.NAME == UNIT and u.CHAIN == "avalanche"
    assert u.RELAY == "http://127.0.0.1:8545/paper/avalanche"
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: avalanche", "exploration_only: false"):
        assert key in man
    for a in (*u.EARNERS, *u.EVIDENCE_TXS):
        assert a in man and a in SRC.split('"""')[1]          # まねた相手と証拠は単位の先頭にも書く
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "liquidate" and cfg["chains"] == ["avalanche"]
    assert [a.lower() for a in cfg["args_avalanche"]] == [u.AAVE_POOL, u.WAVAX, u.QIAVAX]
    assert ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_LIQUIDATE.hex()
    assert ai_live.static_check(SOL, cfg["entry"]) == []
    # 呼び出し元の確かめを外せば、2 つとも今までどおり止まる
    bad = SOL.replace("msg.sender != aavePool || ", "").replace("msg.sender != curPool || ", "")
    assert {p.split(" ")[1] for p in ai_live.static_check(bad, cfg["entry"])} == {"executeOperation", "uniswapV3SwapCallback"}
    assert SOL.count("revert BadCallback()") == 2
    assert {u.WAVAX, u.USDC, u.USDT} <= set(ai_live.CASH["avalanche"]) and ai_live.NATIVE_CG["avalanche"]
    assert '"' + UNIT + '"' in (ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8")      # 12-23 paper-judge が契約を確かめて載せた
    assert "import quantdesk" not in SRC and "from bots" not in SRC and "from quantdesk" not in SRC


def test_step_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("Connection refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    for k in ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind"):
        assert k in r
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and r["sim_positive_step"] == 0
    json.dumps(r)


def test_money_math():
    # 証拠の取引 0x7cdc5f71…：724.559526 USDt・2,334,348 gas・ガス代 16.726967 AVAX（AVAX 5.6 ドルなら約 93.7 ドル）
    p, cost, net = u.net_usd(724_559_526, 10 ** 30, 2_334_348, 16_726_966_926_469_799_724 // 2_334_348, 5.6)
    assert p == pytest.approx(724.559526) and cost == pytest.approx(93.67, abs=0.01) and net == pytest.approx(p - cost)
    # minProfit は利益の半分とガス代の 1.5 倍の大きい方、利益は超えない
    assert u.min_profit_floor(1000, 10.0, 0.1) == 500
    assert u.min_profit_floor(1000, 10.0, 5.0) == 751
    assert u.min_profit_floor(1000, 10.0, 9.0) == 1000 and u.min_profit_floor(1000, 0, 1) == 1000


def test_pick_pair_caps_by_close_factor_collateral_and_cash():
    d = {"m": A(1), "bal": 0, "borrow": 1000 * 10 ** 6, "rate": E18, "price": 10 ** 30, "cash": 0}
    c = {"m": A(2), "bal": 10 * E18, "borrow": 0, "rate": E18, "price": 200 * E18, "cash": 10 ** 30}
    p = u.pick_pair([d, c], E18 // 2, 11 * E18 // 10)
    assert (p["t_debt"], p["t_coll"], p["repay"]) == (A(1), A(2), 500 * 10 ** 6 * 999 // 1000)
    p = u.pick_pair([d, {**c, "cash": E18}], E18 // 2, 11 * E18 // 10)          # 市場の現金 200 ドルまで
    assert p["repay_usd"] == pytest.approx(200 * 0.98 / 1.1 * 0.999, rel=1e-6)
    assert u.pick_pair([d], E18 // 2, E18) is None
    c2 = {**c, "m": A(3), "bal": E18}
    assert u.pick_pair([d, c, c2], E18 // 2, E18, exclude=A(2))["t_coll"] == A(3)          # 2 番目の担保
    busd = {**d, "m": next(iter(u.NO_BORROW)), "borrow": 9000 * 10 ** 6}      # 12-23：返す通貨を用意できない市場は選ばない
    assert u.pick_pair([busd, c], E18 // 2, E18) is None and u.pick_pair([busd, d, c], E18 // 2, E18)["t_debt"] == A(1)


def test_event_signatures_and_parse():
    # 公開 RPC で見たログの topic0。どれも indexed なし
    assert u.T_LIQ == "0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52"
    assert u.T_REDEEM.startswith("0xe5b754fb1a")
    assert u.S_ALL.hex() == "b0772d0b" and u.S_CF.hex() == "e8755446" and u.S_INC.hex() == "4ada90af"     # Benqi の Comptroller で答えが返った
    assert u.S_LIQUIDITY.hex() == "5ec88c79"

    def lg(t, types, args, blk):
        return {"address": u.EVIDENCE_MARKET, "topics": [t], "data": "0x" + encode(types, args).hex(), "blockNumber": hex(blk), "transactionHash": "0x77"}
    b, rd, liqs = u.parse_logs([
        lg(u.T_BORROW, ["address"] + ["uint256"] * 3, [A(7), 1, 2, 3], 10), lg(u.T_REDEEM, ["address", "uint256", "uint256"], [A(8), 1, 2], 11),
        lg(u.T_LIQ, ["address", "address", "uint256", "address", "uint256"], [u.EARNERS[0], A(9), 2187861593, A(5), 51], 12)])
    assert b == {A(7): 10, A(9): 12} and rd == {A(8): 11}
    assert liqs == [{"block": 12, "tx": "0x77", "liquidator": u.EARNERS[0], "borrower": A(9), "t_debt": u.EVIDENCE_MARKET, "t_coll": A(5), "repay": 2187861593}]


def test_classify_revert():
    def err(sig, args=b""):
        return u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (u.sel(sig) + args).hex()})
    # 1 つ前のブロックで本当に返った取り消し（LiquidateFailed(3) ＝ 健全）
    e = u.RpcError({"code": 3, "message": "execution reverted", "data": "0x7f268b0c" + "0" * 63 + "3"})
    assert u.classify_revert(e) == ("sim_revert_protocol", "LiquidateFailed:3")
    assert u.classify_revert(err("SwapShort(uint256,uint256)")) == ("sim_revert_swap", "SwapShort")
    assert u.classify_revert(err("NotEnoughProfit(uint256,uint256)"))[0] == "sim_negative"
    assert u.classify_revert(requests.ConnectionError("Connection aborted")) == ("rpc_denied", "rpc")


def test_hot_list_ranks_by_margin_over_debt():
    """余裕の額だけで並べると、小さい借金の人が枠を埋めて大口を落とす。割合で並べる。"""
    debt = {A(1): 100_000.0, A(2): 30.0, A(3): 5.0, A(4): 200_000.0}
    liq = {A(1): (500 * E18, 0), A(2): (3 * E18, 0), A(3): (0, E18), A(4): (0, 10 * E18), A(5): (1, 0)}
    assert u.rank_hot(liq, debt) == [A(4), A(1), A(2)]                 # 5 ドルの借金と、借金の分からない人は入れない


def test_race_detail_records_competitor_gas(monkeypatch):
    def rpc(m, p, timeout=20):
        assert m == "eth_getTransactionReceipt"
        return {"transactionIndex": "0x0", "effectiveGasPrice": hex(57_958 * 10 ** 9), "gasUsed": hex(924_090)}
    monkeypatch.setattr(u, "rpc", rpc)
    seen = []

    def acc(state, bs, block="latest"):
        seen.append(int(block, 16))
        return {bs[0]: (0, 5) if int(block, 16) == 99 else (7, 0)}
    monkeypatch.setattr(u, "accrued_liquidity", acc)
    monkeypatch.setattr(u, "positions_of", lambda *a: [])
    monkeypatch.setattr(u, "best_of", lambda *a: ({"debt_price": 10 ** 30}, {"profit": 7_500_000}))
    st = {"cf": E18 // 2, "inc": E18}
    d = u.race_detail(st, {"tx": "0x1", "block": 100, "liquidator": A(1), "borrower": A(2), "repay": 5})
    assert d["index"] == 0 and d["gas_gwei"] == 57958.0 and d["gas_avax"] == pytest.approx(53.558, abs=0.01)
    assert d["open_before"] == {"1": True, "2": False} and seen == [99, 98]
    assert d["replay_usd"] == 7.5 and st["replay_cum"] == {"n": 1, "usd": 7.5}


# ---------- anvil：偽の Benqi・DEX で、埋め込んだバイトコードと単位を動かす ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=20).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    """anvil と、置いた偽の契約。"""

    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["BenqiLiquidator"] = solc_json(UNITDIR / "live" / "Contract.sol")["BenqiLiquidator"]
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]
        self.addr = {}

    def send(self, tx):
        h = _rpc(self.url, "eth_sendTransaction", [{"from": self.admin, "gas": hex(8_000_000), **tx}])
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

    def t(self, to, sig, *args, value=0, ok=True):
        types = [x for x in sig[sig.index("(") + 1:-1].split(",") if x]
        r = self.send({"to": to, "data": "0x" + (u.sel(sig) + encode(types, list(args))).hex(), "value": hex(value)})
        assert (r["status"] == "0x1") == ok
        return r

    def read(self, to, sig, *args):
        types = [x for x in sig[sig.index("(") + 1:-1].split(",") if x]
        return int(_rpc(self.url, "eth_call", [{"to": to, "data": "0x" + (u.sel(sig) + encode(types, list(args))).hex()}, "latest"]), 16)


BRINK, SOUND, AVAXGUY = A(0xA11CE), A(0xCA401), A(0xA7A8)


@pytest.fixture(scope="module")
def anvil():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent", "--chain-id", "43114"])
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                _rpc(url, "eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        e = Env(url)
        aa = ("address", "address")
        usdc, wbtc, wcro, usdt, aave = e.d("Token"), e.d("Token"), e.d("WNative"), e.d("Token"), e.d("MockAave")
        orc = e.d("MockOracle")
        core = e.d("MockCore", ["address"], [orc])
        tusdc, twbtc = e.d("MockTToken", aa, [usdc, core]), e.d("MockTToken", aa, [wbtc, core])
        tcro = e.d("MockTNative", ["address"], [core])
        for m, px in ((tusdc, 10 ** 30), (twbtc, 40_000 * 10 ** 28), (tcro, 4 * 10 ** 16)):     # USDC 1・WBTC 40,000・CRO 0.04 ドル
            e.t(core, "add(address)", m)
            e.t(orc, "set(address,uint256)", m, px)
        v3t = ["address", "address", "uint24", "uint256", "uint256"]
        # WBTC/USDC の v3 プール（手数料 0.3%）：1 WBTC（1e8）= 40,000 USDC（4e10）→ 1:400
        n, dd = (400, 1) if wbtc < usdc else (1, 400)
        cl = e.d("MockV3Pool", v3t, [wbtc, usdc, 3000, n, dd])
        p1, p2 = e.d("MockPair", [*aa, "uint256"], [wbtc, wcro, 17]), e.d("MockPair", [*aa, "uint256"], [wcro, usdc, 30])
        vvs, mmf = e.d("MockFactory"), e.d("MockFactory")
        # LFJ の Liquidity Book：WAVAX/USDC（1 AVAX = 0.04 ドル）
        lbf, lb = e.d("MockFactory"), e.d("MockLB", ["address", "address", "uint256", "uint256"], [wcro, usdc, 4, 10 ** 14])
        e.t(lbf, "addLB(address,address,address,bool)", wcro, usdc, lb, False)
        e.t(lbf, "addLB(address,address,address,bool)", wcro, usdc, A(0xBAD), True)
        v3f = e.d("MockFactory")
        e.t(mmf, "set2(address,address,address)", wbtc, wcro, p1)
        e.t(vvs, "set2(address,address,address)", wcro, usdc, p2)
        mint = lambda tok, to, amt: e.t(tok, "mint(address,uint256)", to, amt)  # noqa: E731
        for tok, to, amt in ((usdc, aave, 10 ** 12), (wcro, aave, 10 ** 24), (usdc, lb, 10 ** 13), (wcro, lb, 10 ** 26), (usdc, cl, 10 ** 12), (wbtc, cl, 10 ** 10),
                             (wbtc, twbtc, 10 ** 10), (wbtc, p1, 10 ** 11), (wcro, p1, 10 ** 9 * E18), (wcro, p2, 10 ** 9 * E18), (usdc, p2, 4 * 10 ** 13)):
            mint(tok, to, amt)
        for p_ in (p1, p2, lb):
            e.t(p_, "sync()")
        e.t(wcro, "fund()", value=1000 * E18)
        # 限度いっぱいの借り手：担保 1 WBTC × 0.75 ＝ 30,000 ドル、借入 29,999.999 USDC ＋ まだ足していない利息 0.004 USDC
        e.t(twbtc, "setPosition(address,uint256,uint256,uint256)", BRINK, 10 ** 8, 0, 0)
        e.t(tusdc, "setPosition(address,uint256,uint256,uint256)", BRINK, 0, 29_999_999_000, 4_000)
        e.t(twbtc, "setPosition(address,uint256,uint256,uint256)", SOUND, 10 ** 8, 0, 0)
        e.t(tusdc, "setPosition(address,uint256,uint256,uint256)", SOUND, 0, 10_000 * 10 ** 6, 4_000)
        e.addr = {"usdc": usdc, "wbtc": wbtc, "wcro": wcro, "usdt": usdt, "aave": aave, "lbf": lbf, "lb": lb, "core": core, "tusdc": tusdc, "twbtc": twbtc, "tcro": tcro,
                  "cl": cl, "p1": p1, "p2": p2, "vvs": vvs, "mmf": mmf, "v3f": v3f, "orc": orc,
                  "mc": e.d("MockMulticall")}
        yield e
    finally:
        p.terminate()
        p.wait(10)


@pytest.fixture
def env(anvil, monkeypatch):
    """テストごとに元の状態に戻す。単位の宛先を偽の契約に向ける。"""
    snap = _rpc(anvil.url, "evm_snapshot", [])
    a = anvil.addr
    for k, v in {"RELAY": anvil.url, "COMPTROLLER": a["core"], "EVIDENCE_MARKET": a["tusdc"], "QIAVAX": a["tcro"], "WAVAX": a["wcro"], "USDC": a["usdc"], "USDT": a["usdt"],
                 "AAVE_POOL": a["aave"], "CL_FACTORY": a["v3f"], "LB_FACTORIES": (a["lbf"],), "MULTICALL3": a["mc"], "V3_FACTORY": a["v3f"], "V2_FACTORIES": ((a["vvs"], 30), (a["mmf"], 17))}.items():
        monkeypatch.setattr(u, k, v)
    yield anvil
    _rpc(anvil.url, "evm_revert", [snap])


def _sim(data, frm=None):
    return decode(["uint256"], u.call(u.DRY_ADDR, data, frm=frm or u.DRY_OWNER, override=u.dry_override(), gas=u.SIM_GAS))[0]


def v2_out(x, r_in, r_out, bps):
    y = x * (10000 - bps)
    return y * r_out // (r_in * 10000 + y)


def seized(repay):
    """1,000 USDC → 担保 0.0275 WBTC、市場に残る 2.8/110 を引いた手取り。"""
    n = repay * 10 ** 30 // (40_000 * 10 ** 28) * 11 // 10
    return n - n * 28 // 1100


def two_hop(a):
    return [[a["p1"], 3, 17, a["wcro"]], [a["p2"], 3, 30, a["usdc"]]]


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["BenqiLiquidator"]["bin-runtime"]
    assert len(now) > 2000 and u.RUNTIME[2:-106] == now[:-106]


@need_evm
def test_evm_exact_profit_v2_two_hops_and_v3(env):
    a, repay = env.addr, 1_000 * 10 ** 6
    fee = repay * 5 // 10 ** 4                         # Aave v3 のフラッシュローンの手数料 0.05%
    got = seized(repay)
    out = v2_out(v2_out(got, 10 ** 11, 10 ** 9 * E18, 17), 10 ** 9 * E18, 4 * 10 ** 13, 30)
    assert _sim(u.liq_data(a["tusdc"], a["twbtc"], BRINK, repay, two_hop(a))) == out - repay - fee > 60 * 10 ** 6
    # 集中流動性（v3 の swap のコールバック）：手数料 0.3%、1 WBTC = 40,000
    x = got - got * 3000 // 10 ** 6
    assert _sim(u.liq_data(a["tusdc"], a["twbtc"], BRINK, repay, [[a["cl"], 0, 0, a["usdc"]]])) == x * 400 - repay - fee


@need_evm
def test_evm_reverts_and_only_owner(env):
    a, repay = env.addr, 1_000 * 10 ** 6
    ok = _sim(u.liq_data(a["tusdc"], a["twbtc"], BRINK, repay, two_hop(a)))
    assert _sim(u.liq_data(a["tusdc"], a["twbtc"], BRINK, repay, two_hop(a), ok)) == ok         # ちょうどは通る

    def kind(data, frm=None):
        with pytest.raises(u.RpcError) as e:
            _sim(data, frm)
        return u.classify_revert(e.value), e.value.data[:10]
    base = (a["tusdc"], a["twbtc"])
    assert kind(u.liq_data(*base, BRINK, repay, two_hop(a), ok + 1))[0] == ("sim_negative", "NotEnoughProfit")
    assert kind(u.liq_data(*base, SOUND, repay, two_hop(a)))[0] == ("sim_revert_protocol", "LiquidateFailed:3")     # 健全な借り手
    assert kind(u.liq_data(*base, BRINK, 20_000 * 10 ** 6, two_hop(a)))[0] == ("sim_revert_protocol", "LiquidateFailed:17")
    assert kind(u.liq_data(*base, BRINK, repay, [[a["p1"], 3, 17, a["wcro"]]]))[0] == ("sim_revert_route", "BadRoute")
    assert kind(u.liq_data(*base, BRINK, repay, [[a["lb"], 9, 0, a["usdc"]]]))[0] == ("sim_revert_route", "BadRoute")      # 知らない種類のプール
    # 値の悪いプール（担保が 3 割安い）→ 返せないので全部取り消し
    n, dd = (280, 1) if a["wbtc"] < a["usdc"] else (1, 280)
    bad = env.d("MockV3Pool", ["address", "address", "uint24", "uint256", "uint256"], [a["wbtc"], a["usdc"], 500, n, dd])
    env.t(a["usdc"], "mint(address,uint256)", bad, 10 ** 12)
    assert kind(u.liq_data(*base, BRINK, repay, [[bad, 0, 0, a["usdc"]]]))[0] == ("sim_revert_swap", "SwapShort")
    data = u.liq_data(*base, BRINK, repay, two_hop(a))
    assert kind(data, A(0xBAD))[1] == "0x" + u.sel("NotOwner()").hex()
    for sig, args in (("executeOperation(address,uint256,uint256,address,bytes)", (A(1), 0, 0, A(2), b"")), ("uniswapV3SwapCallback(int256,int256,bytes)", (1, 1, b""))):
        types = sig[sig.index("(") + 1:-1].split(",")
        assert kind(u.sel(sig) + encode(types, args))[1] == "0x" + u.sel("BadCallback()").hex()        # 外からコールバックは呼べない


@need_evm
def test_evm_native_debt_and_native_collateral(env):
    a = env.addr
    # 借入が CRO：WCRO を借りてほどいて返済し、WBTC を WCRO に替えて返す
    env.t(a["tcro"], "setPosition(address,uint256,uint256,uint256)", AVAXGUY, 0, 760_000 * E18, 0)       # 30,400 ドル
    env.t(a["twbtc"], "setPosition(address,uint256,uint256,uint256)", AVAXGUY, 10 ** 8, 0, 0)
    repay = 500 * E18                                                                                    # 20 ドル
    n = repay * (4 * 10 ** 16) // (40_000 * 10 ** 28) * 11 // 10
    out = v2_out(n - n * 28 // 1100, 10 ** 11, 10 ** 9 * E18, 17)
    prof = _sim(u.liq_data(a["tcro"], a["twbtc"], AVAXGUY, repay, [[a["p1"], 3, 17, a["wcro"]]]))
    assert prof == out - repay - repay * 5 // 10 ** 4 > 0
    # 担保が CRO：届いた CRO を包んで USDC に替える
    who = A(0xC121)
    assert env.send({"to": a["tcro"], "value": hex(2_000 * E18)})["status"] == "0x1"
    env.t(a["tcro"], "setPosition(address,uint256,uint256,uint256)", who, 2_000 * E18, 0, 0)             # 80 ドル × 0.75 = 60
    env.t(a["tusdc"], "setPosition(address,uint256,uint256,uint256)", who, 0, 61 * 10 ** 6, 0)
    repay = 30 * 10 ** 6
    n = repay * 10 ** 30 // (4 * 10 ** 16) * 11 // 10
    out = v2_out(n - n * 28 // 1100, 10 ** 9 * E18, 4 * 10 ** 13, 30)
    assert _sim(u.liq_data(a["tusdc"], a["tcro"], who, repay, [[a["p2"], 3, 30, a["usdc"]]])) == out - repay - repay * 5 // 10 ** 4 > 0


@need_evm
def test_evm_liquidity_book_and_route_search(env):
    """LFJ の Liquidity Book（先に渡して swap を呼ぶ）で、両方の向きに売れる。使わない印のプールは道に入れない。"""
    a, repay = env.addr, 1_000 * 10 ** 6
    amt = v2_out(seized(repay), 10 ** 11, 10 ** 9 * E18, 17)
    prof = _sim(u.liq_data(a["tusdc"], a["twbtc"], BRINK, repay, [[a["p1"], 3, 17, a["wcro"]], [a["lb"], 4, 0, a["usdc"]]]))
    assert prof == (amt * 998 // 1000) * 4 // 10 ** 14 - repay - repay * 5 // 10 ** 4 > 0
    assert (a["lb"], 4, 0) in u.direct_pools(a["wcro"], a["usdc"]) and all(p[0] != A(0xBAD) for p in u.direct_pools(a["wcro"], a["usdc"]))
    # USDC → WAVAX の向き（担保 USDC、借入 AVAX）
    who = A(0xC122)
    env.t(a["usdc"], "mint(address,uint256)", a["tusdc"], 10 ** 12)
    env.t(a["tusdc"], "setPosition(address,uint256,uint256,uint256)", who, 100 * 10 ** 6, 0, 0)
    env.t(a["tcro"], "setPosition(address,uint256,uint256,uint256)", who, 0, 1_900 * E18, 0)              # 76 ドル > 75
    rp = 500 * E18
    n = rp * (4 * 10 ** 16) // 10 ** 30 * 11 // 10
    got = (n - n * 28 // 1100) * 998 // 1000 * 10 ** 14 // 4
    assert _sim(u.liq_data(a["tcro"], a["tusdc"], who, rp, [[a["lb"], 4, 0, a["wcro"]]])) == got - rp - rp * 5 // 10 ** 4 > 0


@need_evm
def test_evm_deployed_contract_pays_owner_and_keeps_nothing(env):
    """ふつうにデプロイして、本当に送る：利益は owner へ、貸し手には手数料つきで戻り、契約には何も残らない。失敗した取引では何も動かない。"""
    a, repay = env.addr, 1_000 * 10 ** 6
    c = env.d("BenqiLiquidator", ["address"] * 4, [env.admin, a["aave"], a["wcro"], a["tcro"]])
    bal = lambda tok, who: env.read(tok, "balanceOf(address)", who)  # noqa: E731
    lender = bal(a["usdc"], a["aave"])
    want = _sim(u.liq_data(a["tusdc"], a["twbtc"], BRINK, repay, two_hop(a)))
    r = env.send({"to": c, "data": "0x" + u.liq_data(a["tusdc"], a["twbtc"], BRINK, repay, two_hop(a), want + 1).hex()})
    assert r["status"] == "0x0" and bal(a["usdc"], env.admin) == 0 and bal(a["usdc"], a["aave"]) == lender and bal(a["twbtc"], BRINK) == 10 ** 8
    data = "0x" + u.liq_data(a["tusdc"], a["twbtc"], BRINK, repay, two_hop(a), want).hex()
    assert env.send({"from": env.other, "to": c, "data": data})["status"] == "0x0"                       # owner 以外
    r = env.send({"to": c, "data": data})
    assert r["status"] == "0x1" and bal(a["usdc"], env.admin) == want
    assert bal(a["usdc"], a["aave"]) == lender + repay * 5 // 10 ** 4
    for tok in ("usdc", "wbtc", "wcro", "twbtc", "tusdc"):
        assert bal(a[tok], c) == 0
    assert int(_rpc(env.url, "eth_getBalance", [c, "latest"]), 16) == 0
    b, _rd, liqs = u.parse_logs(r["logs"])
    assert len(liqs) == 1 and liqs[0]["liquidator"] == c and liqs[0]["borrower"] == BRINK and liqs[0]["repay"] == repay
    # もう一度 Busy にならずに使える（同じ借り手は健全に戻ったので清算の失敗で取り消し）
    assert env.send({"to": c, "data": data})["status"] == "0x0"


@need_evm
def test_step_end_to_end_finds_the_brink_borrower(env, monkeypatch):
    """単位の 1 回を丸ごと：利息を足す前は健全に見える借り手を見つけ、ルート・貸し手を自分で探し、試算し、依頼を 1 回だけ出す。"""
    a = env.addr
    methods = []
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: (methods.append(m), real(m, p, timeout))[1])
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    assert r["markets"] == 3 and r["borrowers"] == 2 and st["markets"][a["tcro"]] == a["wcro"]
    stored = u.stored_liquidity(st, [BRINK])[BRINK]
    assert stored[0] > 0 and stored[1] == 0                            # 素の getAccountLiquidity では健全に見える
    assert r["shortfall_accounts"] == 1 and r["debts_known"] == 2 and r["watching"] == 2 and r["nearest"][0]["borrower"] == SOUND
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 1 and r["positive"] == 1
    c = r["candidates"][0]
    assert c["borrower"] == BRINK and c["result"] == "sim_ok" and c["gas_src"] == "estimate" and c["hops"] in (1, 2)
    assert 200_000 < c["gas"] < 1_500_000 and c["net_usd"] == pytest.approx(c["profit_usd"] - c["gas_usd"], abs=1e-5)
    assert r["est_net_usd"] == pytest.approx(c["net_usd"]) and c["repay_usd"] == pytest.approx(c["repay_max_usd"], rel=1e-3)   # 深いプールなので上限いっぱい
    it = r["intents"]
    assert len(it) == 1 and it[0]["chain"] == "avalanche" and set(it[0]) == {"chain", "why", "data"}
    args = decode(u.LIQ_TYPES, bytes.fromhex(it[0]["data"][10:]))
    assert args[:3] == (a["tusdc"], a["twbtc"], BRINK) and args[5] >= int(c["profit_usd"] * 10 ** 6) // 2
    assert _sim(bytes.fromhex(it[0]["data"][2:])) >= args[5]            # 依頼そのものも試算で通る
    assert not any("send" in m.lower() or "sign" in m.lower() for m in methods)
    json.dumps(r), json.dumps(st)
    # 2 回目：同じ機会は数え直さず、依頼も出し直さない
    r2 = u.step(st)
    assert r2["sim_positive_step"] == 0 and "intents" not in r2 and r2["sim_positive_now"] == 1 and r2["errors"] == 0
    # 他人が先に清算 → こちらは前のブロックでプラスを見ていたので won_race
    data = "0x" + it[0]["data"][2:]
    c2 = env.d("BenqiLiquidator", ["address"] * 4, [env.admin, a["aave"], a["wcro"], a["tcro"]])
    assert env.send({"to": c2, "data": data})["status"] == "0x1"
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r3["hist"]["n"] == 1
    d = r3["race_log"][0]
    assert d["race"] == "won_race" and d["gas_gwei"] > 0 and d["index"] == 0 and d["open_before"]["1"] is True and d["our_net_usd"] == c["net_usd"]
    assert r3["shortfall_accounts"] == 0 and r3["fail_kind"] == {"no_opportunity": 1} and r3["sim_positive_step"] == 0


@need_evm
def test_step_lost_race_dust_and_expensive_gas(env, monkeypatch):
    a = env.addr
    # ガス価格が 400 万 gwei のとき：ガス後マイナスは数えない
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(4_000_000 * 10 ** 9 * 100) if m == "eth_gasPrice" else real(m, p, timeout))
    st = {}
    r = u.step(st)
    assert r["fail_kind"] == {"sim_negative": 1} and r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and "intents" not in r
    assert r["candidates"][0]["net_usd"] < 0
    # だめだった借り手はしばらく飛ばす。プラスを見ないまま他人が取る → lost_race
    c = env.d("BenqiLiquidator", ["address"] * 4, [env.admin, a["aave"], a["wcro"], a["tcro"]])
    assert env.send({"to": c, "data": "0x" + u.liq_data(a["tusdc"], a["twbtc"], BRINK, 10 ** 9, two_hop(a)).hex()})["status"] == "0x1"
    r2 = u.step(st)
    assert r2["race"]["lost_race"] == 1 and r2["fail_kind"].get("race_lost") == 1 and r2["race_log"][0]["race"] == "lost_race"


@need_evm
def test_failed_simulation_reason_is_kept(env, monkeypatch):
    """12-23 paper-judge：取り消しになった試算の理由を直近 8 件残す（次の回に候補が消えても読める）。"""
    def no(state, borrower, pair, now, deadline, reverts, block="latest"):
        reverts.append(("sim_revert_protocol", "LiquidateFailed:17"))
    monkeypatch.setattr(u, "simulate", no)
    st = {"misses": [{"borrower": str(i)} for i in range(8)]}
    r = u.step(st)
    assert r["fail_kind"] == {"sim_revert_protocol": 1} and len(r["misses"]) == 8
    m = r["misses"][-1]
    assert m["borrower"] == BRINK and m["reverts"] == ["LiquidateFailed:17"] and m["result"] == "sim_revert_protocol"
    assert u.step(st)["misses"] == r["misses"]           # 飛ばしている間も消えない
    json.dumps(st)


@need_evm
def test_wrong_market_is_reported(env, monkeypatch):
    monkeypatch.setattr(u, "EVIDENCE_MARKET", env.addr["usdc"])
    r = u.step({})
    assert r["fail_kind"] == {"market_config_bad": 1} and r["errors"] == 1 and r["sim_positive_step"] == 0


def test_heavy_reads_are_throttled(monkeypatch):
    """古いログのさかのぼりは HEAVY_SEC に 1 回だけ。間の回は新しいログだけを読む。"""
    clock, asked = [1000.0], []
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    monkeypatch.setattr(u, "get_logs", lambda *a: (asked.append(a[1:3]), [])[1])
    st, res = {"markets": {}, "fwd": 50_000, "back": 50_000, "back_floor": 0}, {"fail_kind": {}, "errors": 0}
    args = (st, 50_100, 1000.0, res) if u.scan.__code__.co_argcount == 4 else (st, 50_100, res)
    u.scan(*args)
    assert len(asked) == 1 + u.BACK_CHUNKS and st["heavy"] is True
    clock[0] += 1
    asked.clear()
    u.scan(st, 50_150, *args[2:])
    assert len(asked) == 1 and asked[0][0] > 50_000 and st["heavy"] is False
    clock[0] += u.HEAVY_SEC
    u.scan(st, 50_200, *args[2:])
    assert st["heavy"] is True


SEED_REAL = u.SEED_HEX


@pytest.fixture(autouse=True)
def _no_seed(monkeypatch):
    """本物の借り手の一覧は、手元のチェーンのテストには入れない（居ない人ばかりになる）。"""
    monkeypatch.setattr(u, "SEED_HEX", "")
    monkeypatch.setattr(u, "SCAN_SEC", 0)


def test_seed_borrowers_and_back_budget(monkeypatch):
    """前もって集めた借り手は 1 回だけ入る。全部読めた範囲はさかのぼらない。さかのぼりは HEAVY_BUDGET_SEC で切り上げる。"""
    for a in SEED_REAL.split():
        assert len(a) == 40 and int(a, 16) > 0
    monkeypatch.setattr(u, "SEED_HEX", "ab" * 20)
    known, st = {}, {"back_floor": 100}
    u.apply_seed(st, known)
    assert list(known) == ["0x" + "ab" * 20] and st["back_floor"] == 100      # 範囲が分からなければ、さかのぼりは続ける
    known.clear()
    u.apply_seed(st, known)
    assert known == {}
    monkeypatch.setattr(u, "SEED_FROM", 50)
    monkeypatch.setattr(u, "SEED_TO", 900)
    st = {"back_floor": 100}
    u.apply_seed(st, known)
    assert st["back_floor"] == 900
    clock, asked = [1000.0], []

    def slow(*a):
        asked.append(a[1:3])
        clock[0] += u.HEAVY_BUDGET_SEC + 1
        return []
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    monkeypatch.setattr(u, "get_logs", slow)
    st, res = {"markets": {}, "fwd": 50_000, "back": 50_000, "back_floor": 0}, {"fail_kind": {}, "errors": 0}
    u.scan(*((st, 50_100, 1000.0, res) if u.scan.__code__.co_argcount == 4 else (st, 50_100, res)))
    assert len(asked) == 2          # 新しい側 1 回と、古い側 1 回だけ


def test_back_chunk_shrinks_on_timeout_and_recovers(monkeypatch):
    """さかのぼりが時間切れなら幅を半分にして同じ所からやり直し、読めたら少しずつ戻す。抜けは作らない。"""
    asked, bad = [], [True]

    def logs(_m, frm, to, *t):
        if t:                       # さかのぼりだけ待ち時間が付く
            asked.append((frm, to))
            if bad[0]:
                raise RuntimeError("Read timed out.")
        return []
    monkeypatch.setattr(u, "get_logs", logs)
    monkeypatch.setattr(u, "heavy_due", lambda st: True)
    st, res = {"markets": {}, "fwd": 50_000, "back": 50_000, "back_floor": 0}, {"fail_kind": {}, "errors": 0}
    args = (st, 50_100, 1000.0, res) if u.scan.__code__.co_argcount == 4 else (st, 50_100, res)
    for _ in range(6):
        u.scan(*args)
    assert st["back"] == 50_000 and st["back_chunk"] == u.BACK_CHUNK_MIN and asked[0] == (48_000, 49_999) and asked[1] == (49_000, 49_999)
    bad[0] = False
    asked.clear()
    for _ in range(10):
        u.scan(*args)
    assert st["back_chunk"] == u.LOG_CHUNK and all(a[0] == b[1] + 1 for a, b in zip(asked, asked[1:])) and st["back"] == asked[-1][0]


def test_hot_check_comes_first_and_opportunity_skips_other_reads(monkeypatch):
    """2 回目からは割れた人の確認が先。割れた人が居る回は、ログ・借金の読み直しをしない。"""
    seq, bad = [], []
    A = "0x" + "a1" * 20
    monkeypatch.setattr(u, "load_markets", lambda st, now: st.update(markets={}, core=A, oracle=A, cf=1, inc=1, markets_skipped=0))
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: "0x64")
    monkeypatch.setattr(u, "avax_price", lambda st: 5.5)
    monkeypatch.setattr(u, "scan", lambda st, *a: (seq.append("logs"), st.update(heavy=True, borrowers={A: 1}, active={}), [])[2])
    monkeypatch.setattr(u, "judge_races", lambda *a: {"won_race": 0, "lost_race": 0, "unknown": 0})
    monkeypatch.setattr(u, "refresh", lambda st, *a: (seq.append("refresh"), st.update(hot=[A]))[0])
    monkeypatch.setattr(u, "warm_routes", lambda *a: seq.append("warm"))
    monkeypatch.setattr(u, "shortfalls", lambda *a: (seq.append("hot"), list(bad))[1])
    monkeypatch.setattr(u, "positions_of", lambda *a: (seq.append("try"), [])[1])
    st = {"scan": {}, "fwd": 0, "back": 0, "back_floor": 0}
    assert u.step(st)["errors"] == 0 and seq == ["logs", "refresh", "hot"]
    seq.clear()
    assert u.step(st)["errors"] == 0 and seq == ["hot", "logs", "refresh", "warm"]
    seq.clear()
    bad.append((A, 5))
    u.step(st)
    assert seq == ["hot", "try"]


def test_debts_are_reread_once_per_round(monkeypatch):
    clock, asked = [10_000.0], []
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    monkeypatch.setattr(u, "read_debts", lambda st, bs: (asked.append(len(bs)), {b: 1.0 for b in bs})[1])
    st = {"borrowers": {str(i): 1 for i in range(150)}}
    for _ in range(3):
        u.refresh_debts(st)
        clock[0] += 30
    assert asked == [150]
    n = len(asked)
    clock[0] += u.DEBT_ROUND_SEC
    u.refresh_debts(st)
    assert len(asked) == n + 1 and asked[-1] == 150
    st["borrowers"]["new"] = 1
    clock[0] += 1
    u.refresh_debts(st)
    assert asked[-1] == 1                                   # 新しい人だけはすぐ読む


@pytest.mark.parametrize("peak,most", [((1, 1), 11), ((3, 10), 11), ((1, 10), 11), ((1, 20), 11)])
def test_simulate_climbs_to_the_same_best_with_fewer_calls(monkeypatch, peak, most):
    """大きさの山登りは、全部試した場合と同じ答えになる。2 回目は覚えた道だけを比べる。"""
    C, D, calls = "0x" + "c1" * 20, "0x" + "d1" * 20, []
    routes = [[["0x" + f"{i:02x}" * 20, 0, 500, D]] for i in range(1, 6)]
    pair = {"t_coll": C, "t_debt": D, "repay": 10 ** 9}
    monkeypatch.setattr(u, "find_routes", lambda *a: routes)
    want = 10 ** 9 * peak[0] // peak[1]

    def call(to, data, frm=None, override=None, gas=None, block="latest"):
        a = decode(u.LIQ_TYPES, data[4:])
        calls.append(a[3])
        k = int(a[4][0][0][2:4], 16)
        return encode(["uint256"], [max(0, 10 ** 12 - abs(a[3] - want) * 100) + k])
    monkeypatch.setattr(u, "call", call)
    st = {"markets": {C: C, D: D}}
    b = u.simulate(st, "0x" + "ee" * 20, pair, 1000.0, 9e12, [])
    assert b["repay"] == want and b["route"] == routes[4] and len(calls) <= 5 + 8
    calls.clear()
    b = u.simulate(st, "0x" + "ee" * 20, pair, 1001.0, 9e12, [])
    assert b["repay"] == want and b["route"] == routes[4] and len(calls) <= most

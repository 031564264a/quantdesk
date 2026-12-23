"""bots/fb_redeem_yamato_eth のテスト。前半はネットワークなし。後半は anvil に Yamato・Curve・Morpho のまね（contracts/test/Mocks.sol）を本物の番地に置き、
unit.py に埋め込んだコードとデプロイした契約で、利益・返済・売り戻し・取り消しを確かめる（anvil・solc が無ければ飛ばす。飛ばしたら確かめたことにしない）。"""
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
from eth_abi import encode

UNIT = "fb_redeem_yamato_eth"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18
MORPHO, CRVUSD = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb", "0xf939e0a03fb07f59a73314e73794be0e57ac1b4e"
SOL = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")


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


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == [] and u.INTERVAL_SEC == 30 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/ethereum" and "8545/live" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: ethereum", u.YAMATO, "0x1e2d08fa1857c91bf2135acccba7ea7a5e179a7c43e7b620cf91ace6a22beacd"):
        assert key in man
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == ["ethereum"]
    assert ai_live.static_check(SOL, cfg["entry"]) == [] and ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_ARB.hex()
    assert u.WETH in ai_live.CASH["ethereum"]                            # 残るのは WETH だけ
    for a in (u.YAMATO, u.WETH, u.CJPY, u.POOL_DIRECT, u.POOL_CRV, u.POOL_JPY, MORPHO, CRVUSD):
        assert a in SOL.lower()                                          # 契約の定数と単位の番地が同じ
    assert '"' + UNIT + '"' not in (ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8")   # 自分では載せない


def test_edge_and_min_profit():
    assert u.edge_pct(245788 * E18, 301124 * E18) == 23.74               # 12-23 の本物の値
    assert u.edge_pct(300 * E18, 290 * E18) < 0
    assert u.min_profit_for(1000, 100) == 500 and u.min_profit_for(1000, 600) == 900
    assert u.min_profit_for(1000, 700) is None                           # ガス代の 1.5 倍に届かなければ頼まない


def test_rpc_down(monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("refused")))
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and json.dumps(r)


def test_quiet_step_is_one_call(monkeypatch):
    calls = []
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: calls.append(m))
    monkeypatch.setattr(u, "read_many", lambda c: calls.append("read") or [100, 0, 245788 * E18, 3011 * E18, 1520 * 10 ** 8])
    r = u.step({"study_t": time.time(), "probe_t": time.time()})
    assert calls == ["read"] and r["fail_kind"] == {"no_opportunity": 1} and r["errors"] == 0


def test_races(monkeypatch):
    res = {"fail_kind": {}, "errors": 0}
    st = {"first_block": 100, "episodes": [{"block": 200, "gone_block": 300, "net_eth": 1.0}]}
    u.judge_races(st, [(50, "0xa"), (150, "0xb"), (250, "0xc"), (400, "0xd")], res)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 2, "unknown": 1} and st["won"][0]["their_tx"] == "0xc"
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(u.RpcError({"message": "block range too large"})))
    assert u.scan(st, 10 ** 6, res) == [] and st["chunk"] == u.LOG_CHUNK // 2


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["YamatoRedeemArb"] = solc_json(UNITDIR / "live" / "Contract.sol")["YamatoRedeemArb"]
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]

    def send(self, to, data, frm=None):
        tx = {"from": frm or self.admin, "data": data, "gas": hex(6_000_000)}
        h = _rpc(self.url, "eth_sendTransaction", [dict(tx, to=to) if to else tx])
        for _ in range(200):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.03)
        raise TimeoutError

    def tx(self, to, sig, types, args):
        assert self.send(to, "0x" + (u.sel(sig) + encode(types, args)).hex())["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)


@pytest.fixture()
def m(monkeypatch):
    """1 ETH = 契約 22 万円・市場 30 万 CJPY。償還できるのは 100 万 CJPY。"""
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
        e = Env(url)
        for a, n in ((u.WETH, "Token"), (u.CJPY, "Token"), (CRVUSD, "Token"), (MORPHO, "MockMorpho"), (u.POOL_DIRECT, "MockCurve"), (u.POOL_CRV, "MockCurve"),
                     (u.POOL_JPY, "MockCurve"), (u.YAMATO, "MockYamato"), (u.MULTICALL3, "Multicall")):
            _rpc(url, "anvil_setCode", [a, "0x" + e.arts[n]["bin-runtime"]])
        pool = lambda a, x, y, px, d: e.tx(a, "set(address,address,uint256,uint256)", ["address", "address", "uint256", "uint256"], [x, y, px, d])  # noqa: E731
        pool(u.POOL_DIRECT, u.WETH, u.CJPY, 300_000 * E18, 60 * E18)
        pool(u.POOL_CRV, CRVUSD, u.WETH, E18 // 1500, 15_000_000 * E18)
        pool(u.POOL_JPY, CRVUSD, u.CJPY, 200 * E18, 60_000 * E18)
        for tok, to in ((u.WETH, MORPHO), (u.WETH, u.POOL_DIRECT), (u.CJPY, u.POOL_DIRECT), (CRVUSD, u.POOL_CRV), (u.CJPY, u.POOL_JPY)):
            e.tx(tok, "mint(address,uint256)", ["address", "uint256"], [to, 10 ** 9 * E18])
        _rpc(url, "anvil_setBalance", [u.YAMATO, hex(1000 * E18)])
        for k, v in {"RELAY": url, "REGISTRY": u.YAMATO, "FEED": u.YAMATO, "ETH_USD": u.YAMATO}.items():
            monkeypatch.setattr(u, k, v)
        e.market = lambda price, room, cap: e.tx(u.YAMATO, "set(address,uint256,uint256,uint256)", ["address", "uint256", "uint256", "uint256"], [u.CJPY, price * E18, room * E18, cap * E18])
        e.market(220_000, 1_000_000, 5_000)
        r = e.send(None, "0x" + e.arts["YamatoRedeemArb"]["bin"] + encode(["address"], [e.admin]).hex())
        assert r["status"] == "0x1"
        e.bot = r["contractAddress"].lower()
        yield e
    finally:
        p.terminate()
        p.wait(10)


def _call(e, data, frm=None, to=None):
    return int(u.rpc("eth_call", [{"from": frm or e.admin, "to": to or e.bot, "data": data}, "latest"])[:66], 16)


def _why(e, data, frm=None, to=None):
    with pytest.raises(u.RpcError) as x:
        _call(e, data, frm, to)
    return u.classify_revert(x.value)[1], x.value.data[:10]


def _clean(e):
    """契約に何も残っていない・貸し手に全額戻っている。"""
    assert [e.bal(t, e.bot) for t in (u.WETH, u.CJPY, CRVUSD)] == [0, 0, 0] and int(_rpc(e.url, "eth_getBalance", [e.bot, "latest"]), 16) == 0
    assert e.bal(u.WETH, MORPHO) == 10 ** 9 * E18


@need_evm
def test_embedded_bytecode_matches_source():
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(solc_json(UNITDIR / "live" / "Contract.sol")["YamatoRedeemArb"]["bin-runtime"])


@need_evm
def test_unit_finds_it_and_real_tx_pays_owner(m):
    st = {}
    r = u.step(st)
    assert r["positive"] == r["sim_positive_step"] == 1 and r["errors"] == 0 and r["fail_kind"] == {} and len(r["intents"]) == 1, r
    c = r["candidate"]
    assert c["via_crv"] > 0 and 3 < c["direct"] + c["via_crv"] < 4.6             # 100 万 CJPY ÷ 30 万 の少し上。両方の経路に分ける
    assert r["est_net_usd"] == c["net_usd"] == pytest.approx((c["profit_eth"] - c["gas_eth"]) * 1400, rel=1e-3)
    again = u.step(st)
    assert again["positive"] == 0 and again["sim_positive_now"] == 1 and "intents" not in again and "sims" not in again   # 二重に数えない・頼まない・選び直さない
    data = r["intents"][0]["data"]
    want, before = _call(e := m, data), m.bal(u.WETH, m.admin)
    assert m.send(m.bot, data)["status"] == "0x1" and m.bal(u.WETH, m.admin) - before == want and abs(want / E18 - c["profit_eth"]) < 1e-5
    _clean(e)
    # 取り切った後：同じ依頼は取り消し。単位も閉じたと見て、確かめの試算の理由を残す
    assert m.send(m.bot, data)["status"] == "0x0" and _why(m, data)[0] == u.CLOSED
    r = u.step(st)
    assert r["fail_kind"] == {"no_opportunity": 1} and r["probe"] == u.CLOSED and r["cap_missed"] == 0 and "gone_block" in st["episodes"][-1]


@need_evm
@pytest.mark.parametrize("plan", [(35 * E18 // 10, 0), (0, 35 * E18 // 10), (5 * E18, 0), (3 * E18, 3 * E18)])
def test_both_routes_and_sell_back(m, plan):
    want, before = _call(m, u.arb_data(*plan)), m.bal(u.WETH, m.admin)
    assert want > 0 and m.send(m.bot, u.arb_data(*plan))["status"] == "0x1"
    assert m.bal(u.WETH, m.admin) - before == want
    _clean(m)


@need_evm
def test_reverts(m):
    ok = (3 * E18, 0)
    got = _call(m, u.arb_data(*ok))
    assert _call(m, u.arb_data(*ok, got)) == got and _why(m, u.arb_data(*ok, got + 1))[0] == "NotEnoughProfit"
    not_owner = "0x" + u.sel("NotOwner()").hex()
    assert _why(m, u.arb_data(*ok), frm=m.other)[1] == not_owner
    assert _why(m, "0x" + (u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [u.WETH, 1])).hex(), frm=m.other)[1] == not_owner
    assert _why(m, u.arb_data(0, 0))[1] == "0x" + u.sel("BadSize()").hex()
    fake = encode(["uint256"] * 4, [1, 0, 0, 0])
    bad = "0x" + u.sel("BadCallback()").hex()
    assert _why(m, "0x" + (u.sel("poke(address,bytes)") + encode(["address", "bytes"], [m.bot, fake])).hex(), to=MORPHO)[1] == bad      # 借りていないとき
    assert _why(m, "0x" + (u.sel("onMorphoFlashLoan(uint256,bytes)") + encode(["uint256", "bytes"], [1, fake])).hex())[1] == bad        # Morpho 以外から
    assert _why(m, u.arb_data(40 * E18, 0))[0] == "RepayShort"                    # 大きすぎる：売り戻しの損で返せない
    before = m.bal(u.WETH, m.admin)
    assert m.send(m.bot, u.arb_data(*ok, got + 1))["status"] == "0x0" and m.bal(u.WETH, m.admin) == before
    m.market(320_000, 1_000_000, 5_000)                                          # 契約の値段が市場より高い：差が無い
    assert _why(m, u.arb_data(*ok))[0] == "RepayShort"
    r = u.step({})
    assert r["edge_pct"] < 0 and r["opportunities"] == 0 and r["fail_kind"] == {"no_opportunity": 1}


@need_evm
def test_dust_opening_is_not_requested(m):
    """12-05 の 26559870 と同じ形：数千 CJPY だけ開いている → ガス代に届かず、頼まない。同じ状態なら選び直さない。"""
    m.market(220_000, 5, 5)
    st = {}
    r = u.step(st)
    assert r["opportunities"] == 1 and r["positive"] == 0 and r["fail_kind"] == {"sim_negative": 1} and "intents" not in r and "sims" in r
    r = u.step(st)
    assert r["fail_kind"] == {"sim_negative": 1} and "sims" not in r


@need_evm
def test_probe_catches_a_wrong_signal(m):
    m.market(220_000, 1_000_000, 0)                                              # 合図は 0 なのに償還できる
    assert u.step({})["cap_missed"] == 1

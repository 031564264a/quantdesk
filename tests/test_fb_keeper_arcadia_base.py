"""bots/fb_keeper_arcadia_base のテスト。前半はネットワークなし。後半は anvil に清算の契約・貸し手のプール・口座・売り場のまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだコードとデプロイした契約で、報酬・下限・取り消し・残り 0 を確かめる（anvil・solc が無ければ飛ばす。飛ばしたら確かめたことにしない）。"""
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

UNIT = "fb_keeper_arcadia_base"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
HTTP = requests.Session()      # 接続を使い回す（ポートを使い切らない）
E6, E8, E18 = 10 ** 6, 10 ** 8, 10 ** 18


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
    assert check_code(src) == [] and u.INTERVAL_SEC == 30 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/base" and "8545/live" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: base", "0x14c80c195e3f917296857f1fbf71bc2def1c2b80a6e1d4a6044fa1e658b16768"):
        assert key in man
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == ["base"]
    assert cfg["args_base"] == [u.LIQUIDATOR] + [p[1] for p in u.POOLS] + [u.USDC, u.CBBTC, u.MARKET]
    assert ai_live.static_check(SOL, cfg["entry"]) == [] and ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_RUN.hex()
    assert {u.USDC, u.WETH} <= set(ai_live.CASH["base"])                # 届くのはこの 2 つだけ（cbBTC は売ってから）


def test_event_names():
    """12-23 に本物のログで見た印。"""
    assert u.T_START == "0x846a4e40815baaa2b21f6db4e117bb994f314fdeb45061f3ae3101e3177693b4"
    assert u.T_FINISH == "0x212af1f2c2f6bd8194697adfafd5ef352c5fc730c77be9a8d25a2ab21668e674"
    assert [x.hex() for x in (u.S_START, u.S_END)] == ["8ac5d4a3", "2872abbc"]


def test_min_out():
    assert u.min_out_for(10 * E6, 0.1, 1.0, 6) == 150_001                # ガス代の 1.5 倍
    assert u.min_out_for(E18, 1.5, 1500.0, 18) == int(1.5 * 1.5 / 1500 * E18) + 1
    assert u.min_out_for(100_000, 0.1, 1.0, 6) is None                   # 届かなければ頼まない


def test_rpc_down(monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("refused")))
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and json.dumps(r)


# ---------- anvil ----------

def _rpc(url, m, p):
    j = HTTP.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["Bot"] = solc_json(UNITDIR / "live" / "Contract.sol")["ArcadiaKeeper"]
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
        return self.wait(_rpc(self.url, "eth_sendTransaction", [{"from": frm or self.admin, "to": to, "data": "0x" + data.hex(), "gas": hex(5_000_000)}]))

    def tx(self, to, sig, types=(), args=()):
        assert self.send(to, u.sel(sig) + encode(list(types), list(args)))["status"] == "0x1"

    def why(self, to, data, frm=None):
        """取り消しの理由の先頭 4 バイト（取り消されなければ None）。"""
        j = HTTP.post(self.url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"from": frm or self.admin, "to": to, "data": "0x" + data.hex()}, "latest"]}, timeout=10).json()
        return j["error"].get("data", "")[:10] if "error" in j else None

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)


@pytest.fixture
def world(monkeypatch):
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
        usdc, weth, cb = (e.deploy("Token") for _ in range(3))
        liq, fac = e.deploy("MockLiquidator"), e.deploy("MockFactory")
        pools = [e.deploy("MockPool", ["address"] * 2, [t, liq]) for t in (usdc, weth, cb)]
        market = e.deploy("MockMarket", ["address"] * 2, [usdc, cb])
        for tok, who in list(zip((usdc, weth, cb), pools)) + [(usdc, market)]:
            e.tx(tok, "mint(address,uint256)", ["address", "uint256"], [who, 10 ** 24])
        feeds = [e.deploy("MockFeed", ["int256"], [x * E8]) for x in (1500, 50_000)]
        bot = e.deploy("Bot", ["address"] * 8, [e.admin, liq, *pools, usdc, cb, market])
        for k, v in {"RELAY": url, "LIQUIDATOR": liq, "FACTORY": fac, "USDC": usdc, "WETH": weth, "CBBTC": cb, "MARKET": market, "FEEDS": feeds,
                     "MULTICALL3": e.deploy("Multicall"), "POOLS": [(p[0], a, *p[2:]) for p, a in zip(u.POOLS, pools)]}.items():
            monkeypatch.setattr(u, k, v)

        def account(pool, debt, value):
            a = e.deploy("MockAccount", ["address"] * 2, [pools[pool], liq])
            e.tx(pools[pool], "setDebt(address,uint256)", ["address", "uint256"], [a, debt])
            e.tx(a, "setValue(uint256)", ["uint256"], [value])
            e.tx(fac, "add(address)", ["address"], [a])
            return a
        yield {"e": e, "toks": [usdc, weth, cb], "liq": liq, "pools": pools, "market": market, "bot": bot, "account": account}
    finally:
        p.terminate()


@need_evm
def test_embedded_code_matches_source():
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731
    assert cut(u.RUNTIME[2:]) == cut(solc_json(UNITDIR / "live" / "Contract.sol")["ArcadiaKeeper"]["bin-runtime"])


def name(sig):
    return "0x" + u.sel(sig).hex()


@need_evm
@pytest.mark.parametrize("pool,unit,out,rate", [(0, E6, 0, 1), (1, E18, 1, 1), (2, E8, 0, 500)])
def test_start_and_end_reward_to_owner(world, pool, unit, out, rate):
    """3 つのプールとも：始め・終わりの報酬が試算と同じ額だけ owner に届き、契約とプールの預かりに何も残らない。"""
    m, e = world, world["e"]
    a = m["account"](pool, 1000 * unit, 900 * unit)
    want = 1000 * unit * 12 // 10000 * rate
    tok = m["toks"][out]
    for kind in ("start", "end"):
        item, data = [(kind, a)], lambda mo, i=((kind, a),): u.run_data(pool, list(i), mo)
        if kind == "end":
            assert e.why(m["bot"], data(1)) == name("NotEnough(uint256,uint256)")              # まだ終われない
            e.tx(m["pools"][pool], "setDebt(address,uint256)", ["address", "uint256"], [a, 0])     # 持ち主が全部返した
        assert u.simulate(pool, item) == want
        assert e.why(m["bot"], data(1), e.other) == name("NotOwner()")
        assert e.why(m["bot"], data(want + 1)) == name("NotEnough(uint256,uint256)")
        assert e.why(m["bot"], u.run_data(3, item, 1)) is not None                               # 決めた 3 つ以外のプールは無い
        before = e.bal(tok, e.admin)
        for bad, frm in ((data(1), e.other), (data(want + 1), None)):
            assert e.send(m["bot"], bad, frm)["status"] == "0x0"
        assert e.bal(tok, e.admin) == before
        assert e.send(m["bot"], data(want))["status"] == "0x1" and e.bal(tok, e.admin) == before + want
        assert [e.bal(t, m["bot"]) for t in m["toks"]] == [0, 0, 0]
        left = _rpc(e.url, "eth_call", [{"to": m["pools"][pool], "data": "0x" + (u.sel("liquidityOf(address)") + u.word(m["bot"])).hex()}, "latest"])
        assert int(left, 16) == 0
        assert e.send(m["bot"], data(1))["status"] == "0x0"                                      # もう取った後


@need_evm
def test_batch_skips_taken_ones_but_not_low_gas(world):
    m, e = world, world["e"]
    a, b, c = (m["account"](0, d * E6, 1) for d in (1000, 2000, 3000))
    healthy = m["account"](0, 1000 * E6, 2000 * E6)
    e.tx(m["liq"], "liquidateAccount(address)", ["address"], [b])                                 # b は先に取られた
    items = [("start", x) for x in (a, b, healthy, c)]
    want = 4000 * E6 * 12 // 10000
    assert u.simulate(0, items) == want
    gas = int(_rpc(e.url, "eth_estimateGas", [{"from": e.admin, "to": m["bot"], "data": "0x" + u.run_data(0, items, 1).hex()}]), 16)
    r = e.wait(_rpc(e.url, "eth_sendTransaction", [{"from": e.admin, "to": m["bot"], "data": "0x" + u.run_data(0, items, 1).hex(), "gas": hex(gas)}]))
    assert r["status"] == "0x1" and e.bal(m["toks"][0], e.admin) == want                            # 見積もったガスで、取れる 2 つとも取れる
    assert e.why(m["bot"], u.run_data(0, [], 1)) == name("NotEnough(uint256,uint256)")


@need_evm
def test_unsold_cbbtc_and_callback_guard(world):
    m, e = world, world["e"]
    a = m["account"](2, 1000 * E8, 1)
    e.tx(m["market"], "setCap(uint256)", ["uint256"], [1000])
    assert e.why(m["bot"], u.run_data(2, [("start", a)], 1)) == name("NotAllSold(uint256)")
    e.tx(m["toks"][2], "mint(address,uint256)", ["address", "uint256"], [m["bot"], E8])
    cb = u.sel("uniswapV3SwapCallback(int256,int256,bytes)") + encode(["int256", "int256", "bytes"], [0, E8, b""])
    assert e.why(m["bot"], cb) == e.why(m["bot"], cb, m["pools"][0]) == e.why(m["bot"], cb, m["market"]) == name("NotMarket()")     # 売り場からでも、売っている間だけ
    for sig, types, args in (("rescue(address,uint256)", ["address", "uint256"], [m["toks"][2], E8]), ("sweep(uint256)", ["uint256"], [0])):
        assert e.why(m["bot"], u.sel(sig) + encode(types, args), e.other) == name("NotOwner()")
        assert e.send(m["bot"], u.sel(sig) + encode(types, args))["status"] == "0x1"
    assert e.bal(m["toks"][2], e.admin) == E8


@need_evm
def test_step_flow(world, monkeypatch):
    """一覧を作る → 割れた 2 口座を 1 本で頼む → 取られた（won）→ 全部返した口座を終わらせる → 見えないうちに取られた（lost）・買いで終わった分は数えない。"""
    m, e = world, world["e"]
    clock = [10 ** 6]
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    monkeypatch.setattr(u, "BACK", (1,))
    monkeypatch.setattr(u, "SCAN_CHUNK", 3)
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda k, p, timeout=20: hex(10 ** 8) if k == "eth_gasPrice" else real(k, p, timeout))   # 0.1 gwei
    A, B = (m["account"](0, d * E6, int(d * 1.05 * E6)) for d in (10_000, 20_000))
    C = m["account"](1, 10 * E18, 20 * E18)
    dust = m["account"](0, 100 * E6, 101 * E6)
    m["account"](0, 0, 0)

    def go(st, sec=30):
        clock[0] += sec
        r = u.step(st)
        json.dumps([r, st])
        return r
    val = lambda a, v: e.tx(a, "setValue(uint256)", ["uint256"], [v])  # noqa: E731
    st = {}
    r = go(st)
    assert r["accounts"] == 4 and r["errors"] == 0 and r["fail_kind"] == {"no_opportunity": 1} and "intents" not in r, r
    assert r["scan"]["next"] == r["scan"]["total"] == 5 and r["debt_usd_total"] == 45_100 and len(r["nearest"]) == 3
    for a in (A, B, dust):
        val(a, 1)
    r = go(st)
    assert r["watched_hot"] == 2 and r["opportunities"] == 2 and r["positive"] == 1 and len(r["intents"]) == 1 and r["errors"] == 0, r
    assert r["est_net_usd"] == pytest.approx(r["candidates"][0]["net_usd"], abs=1e-3) and r["candidates"][0]["reward"] == 36.0 and [x[1] for x in r["candidates"][0]["items"]] == [B, A] and r["candidates"][0]["gas_guess"] == 0 and r["candidates"][0]["gas"] < 10 ** 6, r["candidates"]
    r = go(st, 5)
    assert r["positive"] == 0 and r["opportunities"] == 0 and "intents" not in r and r["sim_positive_now"] == 1
    r = go(st)
    assert len(r["intents"]) == 1 and r["positive"] == 0
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    r = go(st)
    assert r["race_cum"] == {"won_race": 2, "lost_race": 0, "unknown": 0} and r["in_auction"] == 2 and r["last_takes"][0]["by"].lower() == e.admin.lower(), r
    e.tx(m["pools"][0], "setDebt(address,uint256)", ["address", "uint256"], [A, 0])
    r = go(st)
    assert len(r["intents"]) == 1 and r["candidates"][0]["items"][0][:2] == ["end", A] and r["candidates"][0]["reward"] == 12.0, r
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    e.tx(m["liq"], "bidAll(address)", ["address"], [B])
    e.tx(m["pools"][0], "setDebt(address,uint256)", ["address", "uint256"], [B, 0])
    val(C, 1)
    e.tx(m["liq"], "liquidateAccount(address)", ["address"], [C])                                 # 見えないうちに WETH の口座が取られる
    new = m["account"](0, 5000 * E6, 1)                                                             # 新しい借り手（ログから足す）
    r = go(st)
    assert r["race_cum"] == {"won_race": 3, "lost_race": 1, "unknown": 0} and r["bought_by_bid"] == 1 and C in st["auction"], r
    assert new in st["debt"] and "intents" not in go(st)                                            # 次の回に借金と余裕を読み、その次から見る
    r = go(st)
    assert [x[1] for c in r["candidates"] for x in c["items"]] == [new] and len(r["intents"]) == 1, r


@need_evm
def test_gas_above_reward_is_not_asked(world, monkeypatch):
    m = world
    m["account"](0, 1000 * E6, 1)
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda k, p, timeout=20: hex(10 ** 13) if k == "eth_gasPrice" else real(k, p, timeout))
    st = {}
    u.step(st)
    r = u.step(st)
    assert r["positive"] == 0 and "intents" not in r and r["fail_kind"].get("sim_negative") == 1, r

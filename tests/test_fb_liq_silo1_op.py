"""bots/fb_liq_silo1_op のテスト。前半はネットワークなし。後半は anvil に silo・プール・見積もりのまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだ実行後バイトコードを動かして、利益・返済・取り消しを確かめる（anvil・solc が無ければ飛ばす）。"""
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

UNIT = "fb_liq_silo1_op"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()
ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")
def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and "8545/live" not in src
    assert "import quantdesk" not in src and "from bots" not in src and "from quantdesk" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, "0xa1cc0df449c068634b125a6a72f486da2e298c000908b197dd58bdec5736e7fe"):
        assert key in man
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "liquidate" and cfg["chains"] == [u.CHAIN]
    # 12-22 paper-judge：CALLBACKS に siloLiquidationCallback を足したので指摘は無い。呼び出し元の確かめを外せば止まる
    assert ai_live.static_check(sol, cfg["entry"]) == []
    bad = sol.replace("msg.sender != silo || ", "")
    assert bad != sol and [p.split(" ")[1] for p in ai_live.static_check(bad, cfg["entry"])] == ["siloLiquidationCallback"]
    assert ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_LIQ.hex()
    assert set(u.DECIMALS) <= set(ai_live.CASH[u.CHAIN])                       # 利益を残すのは換金できるお金だけ
    assert set(u.SEEDS) <= set(u.SILOS) and all(len(x) == 42 and x == x.lower() for m in u.SEEDS.values() for x in m)
    assert sol == (ROOT / "bots" / "fb_liq_silo1_all_arb" / "live" / "Contract.sol").read_text(encoding="utf-8")   # 審査済みの Arbitrum の版と同じ


def test_share_and_min_profit():
    assert u.share(10, 100, 30) == 33 and u.share(10, 100, 30, up=True) == 34 and u.share(0, 5, 5) == u.share(5, 5, 0) == 0
    assert u.min_profit_for(1000, 100) == 500 and u.min_profit_for(1000, 500) == 750 and u.min_profit_for(1000, 5000) == 1000


def test_step_keys_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert all(k in r for k in REQUIRED) and r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1}
    json.dumps(r)


def test_scan_reads_both_ways_and_shrinks_when_refused(monkeypatch):
    s, new, old = u.SILOS[0], "0x" + "11" * 20, "0x" + "22" * 20
    top = u.SCANNED_DOWN_TO

    def log(b, t, who):
        return {"address": s, "topics": [t, "0x" + "0" * 64, "0x" + u.pad(who).hex()], "blockNumber": hex(b), "transactionHash": hex(b)}
    logs = [log(top + 50_000, u.T_BORROW, new), log(top - 500, u.T_BORROW, old), log(top - 600, u.T_LIQUIDATE, old), log(top + 50_001, u.T_LIQUIDATE, new)]
    asked = []

    def rpc(m, p, timeout=20):
        a, b = int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)
        asked.append(b - a + 1)
        if b - a + 1 > 5000:
            raise u.RpcError({"message": "block range too large"})
        return [x for x in logs if a <= int(x["blockNumber"], 16) <= b]
    monkeypatch.setattr(u, "rpc", rpc)
    st, res = {"fwd": top + 49_000}, {"fail_kind": {}, "errors": 0}
    liqs = []
    for _ in range(3):
        liqs += u.scan(st, top + 51_000, res)
    assert liqs == [(top + 50_001, hex(top + 50_001), s, new)]                  # 古い清算は返さない
    assert {new, old} <= set(st["users"][s]) and st["dirty"] == 1 and st["back"] < top - 500 and st["fwd"] == top + 51_000 - u.LOG_LAG + 1
    assert res["fail_kind"]["rpc_range"] >= 1 and min(asked) >= 1


def test_rpc_kind_of_real_refusals():
    """12-22 23:16 にサーバーの中継が返した断り。範囲の話なので接続エラーに数えない。"""
    assert u.rpc_kind(u.RpcError({"code": -32602, "message": "request is too complex/large, try lesser input"})) == "rpc_range"
    assert u.rpc_kind(requests.ConnectionError("Max retries exceeded")) == "rpc_denied"


def test_judge(monkeypatch):
    s, a, b, c = u.SILOS[0], "0xa", "0xb", "0xc"
    st = {"first_block": 10, "active": {s: [a, b]}, "episodes": {s + a: {"block": 90, "net_usd": 1.0}}}
    res = {"fail_kind": {}, "errors": 0}
    u.judge(st, [(100, "0x1", s, a), (100, "0x1", s, a), (101, "0x2", s, b), (102, "0x3", s, c)], res)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and res["fail_kind"] == {"race_lost": 1} and st["episodes"] == {}


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts.update({"SiloFlashLiquidator": solc_json(UNITDIR / "live" / "Contract.sol")["SiloFlashLiquidator"]})
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]

    def receipt(self, h):
        for _ in range(200):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.03)
        raise TimeoutError

    def deploy(self, name, types=(), args=(), value=0):
        code = "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex()
        r = self.receipt(_rpc(self.url, "eth_sendTransaction", [{"from": self.admin, "data": code, "gas": hex(6_000_000), "value": hex(value)}]))
        assert r["status"] == "0x1"
        return r["contractAddress"].lower()

    def send(self, to, data, frm=None):
        return self.receipt(_rpc(self.url, "eth_sendTransaction", [{"from": frm or self.admin, "to": to, "data": "0x" + data.hex(), "gas": hex(3_000_000)}]))

    def tx(self, to, sig, types=(), args=()):
        assert self.send(to, u.sel(sig) + encode(list(types), list(args)))["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)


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


@pytest.fixture
def market(anvil, monkeypatch):
    """silo 1 つに WETH・USDC.e・ARB。値段は 1 WETH = 1500、1 ARB = 0.1 ドル。"""
    e = anvil
    w, uc, un, ar = sorted(e.deploy("Token") for _ in range(4))
    silo, fac = e.deploy("MockSilo"), e.deploy("MockFactory")
    pools = {}
    for name, x, y, fee, rate in (("wu", w, uc, 500, 1500 * 10 ** 6), ("ua", uc, ar, 3000, 10 * E18 * 10 ** 12), ("wa", w, ar, 500, 15000 * E18), ("wn", w, un, 500, 1500 * 10 ** 6)):
        p = pools[name] = e.deploy("MockV3", ["address", "address", "uint24", "uint256"], [x, y, fee, rate])
        e.tx(fac, "add(address)", ["address"], [p])
        for t in (x, y):
            e.tx(t, "mint(address,uint256)", ["address", "uint256"], [p, 10 ** 26])
    for t in (w, uc, ar):
        e.tx(silo, "add(address)", ["address"], [t])
        e.tx(t, "mint(address,uint256)", ["address", "uint256"], [silo, 10 ** 26])
    for k, x in {"RELAY": e.url, "SILOS": (silo,), "SEEDS": {}, "SCANNED_DOWN_TO": 0, "BACK_FLOOR": 0, "WETH": w, "USDCE": uc, "USDC": un,
                 "DECIMALS": {w: 18, uc: 6, un: 6}, "PRICE_POOL": e.deploy("MockPrice"), "FACTORY": fac, "QUOTER_V2": fac,
                 "MULTICALL3": e.deploy("Multicall")}.items():
        monkeypatch.setattr(u, k, x)
    real = u.rpc                     # anvil のガス価格は本物と違うので、0.04 gwei に固定する
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(4 * 10 ** 7) if m == "eth_gasPrice" else real(m, p, timeout))

    def put(user, **kw):
        for t, k in ((w, "w"), (uc, "uc"), (ar, "ar")):
            c, d = kw.get(k, (0, 0))
            if c or d:
                e.tx(silo, "put(address,address,uint256,uint256)", ["address", "address", "uint256", "uint256"], [t, user, c, d])
        monkeypatch.setitem(u.SEEDS, silo, (*u.SEEDS.get(silo, ()), user))
        e.tx(silo, "set(address,bool)", ["address", "bool"], [user, True])
    return {"e": e, "w": w, "uc": uc, "un": un, "ar": ar, "silo": silo, "pools": pools, "put": put, "bot": e.deploy("SiloFlashLiquidator", ["address"], [e.admin])}


USER = "0x" + "77" * 20


def real_send(m, r):
    """単位の依頼を、デプロイした契約に本当に送る。利益が owner に届き、何も残らず、2 回目は取り消し。"""
    e, c = m["e"], r["candidates"][0]
    tok = next(t for t in u.DECIMALS if t.startswith(c["in"]))
    before, data = e.bal(tok, e.admin), bytes.fromhex(r["intents"][0]["data"][2:])
    assert e.send(m["bot"], data)["status"] == "0x1"
    assert e.bal(tok, e.admin) - before == c["profit"]
    assert all(e.bal(m[t], m["bot"]) == 0 for t in ("w", "uc", "un", "ar"))
    assert e.send(m["bot"], data)["status"] == "0x0"
    return tok, c["profit"]


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["SiloFlashLiquidator"]["bin-runtime"]
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
def test_two_collaterals_one_cash_debt(market):
    """0xa1cc0df4… と同じ形：WETH と ARB の担保、USDC.e の借金。残りは全部 USDC.e で owner へ。"""
    m = market
    m["put"](USER, w=(E18, 0), ar=(3000 * E18, 0), uc=(0, 1500 * 10 ** 6))
    r = u.step({})
    assert r["sim_positive_step"] == r["positive"] == 1 and r["fail_kind"] == {} and r["errors"] == 0, r
    tok, got = real_send(m, r)
    assert tok == m["uc"] and got == pytest.approx(1500e6 * 0.9995 + 300e6 * 0.999 - 1500e6, rel=2e-3)      # 売値の合計 − 返済
    assert r["est_net_usd"] == pytest.approx(got / 1e6, abs=0.3) and u.step({})["positive"] == 0


@need_evm
def test_debt_that_is_not_cash(market):
    """ARB を借りて USDC.e を預けた借り手：要る ARB だけ買って返し、余りは売り戻す。ARB は 1 つも残らない。"""
    m = market
    m["put"](USER, uc=(2000 * 10 ** 6, 0), ar=(0, 15000 * E18))
    r = u.step({})
    assert r["positive"] == 1 and r["fail_kind"] == {}, r
    tok, got = real_send(m, r)
    assert tok == m["uc"] and 480e6 < got < 500e6


@need_evm
def test_small_second_debt(market):
    """0x85440245… と同じ形：USDC.e の借金に、塵の ARB の借金が付いている。"""
    m = market
    m["put"](USER, w=(E18 // 10, 0), uc=(0, 100 * 10 ** 6), ar=(0, E18))
    r = u.step({})
    assert r["positive"] == 1 and r["fail_kind"] == {}, r
    tok, got = real_send(m, r)
    assert tok == m["uc"] and got == pytest.approx(150e6 * 0.9995 - 100e6 - 0.1e6, rel=5e-3)


@need_evm
def test_healthy_poor_and_dust(market, monkeypatch):
    m, e = market, market["e"]
    m["put"](USER, w=(E18, 0), uc=(0, 1600 * 10 ** 6))                                   # 売っても返しきれない
    r = u.step({})
    assert r["positive"] == 0 and "intents" not in r and sum(r["fail_kind"].values()) == 1 and r["opportunities"] == 1, r
    e.tx(m["silo"], "set(address,bool)", ["address", "bool"], [USER, False])              # 健全に戻った
    r = u.step({})
    assert r["fail_kind"] == {"no_opportunity": 1} and r["watching"] == 1 and r["insolvent"] == 0 and r["candidates"] == []
    other = "0x" + "78" * 20
    m["put"](other, w=(E18 // 100, 0), uc=(0, 14 * 10 ** 6))
    monkeypatch.setattr(u, "MIN_NET_USD", 5.0)
    assert u.step({})["fail_kind"] == {"dust_skipped": 1}


@need_evm
def test_same_opportunity_is_counted_once(market):
    m, st = market, {}
    m["put"](USER, w=(E18, 0), uc=(0, 1000 * 10 ** 6))
    rs = [u.step(st) for _ in range(3)]
    assert [r["positive"] for r in rs] == [1, 0, 0] and all(r["intents"] for r in rs)


@need_evm
def test_reverts(market):
    m, e = market, market["e"]
    m["put"](USER, w=(E18, 0), uc=(0, 1000 * 10 ** 6))

    def why(data, frm=None, to=None):
        with pytest.raises(u.RpcError) as x:
            u.rpc("eth_call", [{"from": frm or e.admin, "to": to or m["bot"], "data": "0x" + data.hex()}, "latest"])
        return x.value.data[:10], u.classify_revert(x.value)
    sig = lambda s: "0x" + u.sel(s).hex()  # noqa: E731
    p = {"debts": [m["uc"]], "pre": [(m["pools"]["wu"], m["w"], 0)], "post": [], "tokens": [m["w"]], "profit": m["uc"]}
    ok = lambda q=p, mp=1: u.liq_data(m["silo"], USER, q, mp)  # noqa: E731
    got = int(u.rpc("eth_call", [{"from": e.admin, "to": m["bot"], "data": "0x" + ok().hex()}, "latest"]), 16)
    assert got == 499250000
    assert why(ok(mp=got + 1))[1] == ("sim_negative", "NotEnoughProfit")
    assert why(ok(), frm=e.other)[0] == sig("NotOwner()")
    assert why(u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [m["w"], 1]), frm=e.other)[0] == sig("NotOwner()")
    # 途中の通貨が残る → 取り消し（閉じ込めない）
    assert why(ok(dict(p, pre=[(m["pools"]["wu"], m["w"], 9 * E18 // 10)])))[1] == ("sim_revert_route", "Leftover")
    # 返さない → silo が取り消す。健全な借り手 → silo が取り消す
    assert why(ok(dict(p, debts=[])))[1] == ("sim_revert_protocol", "NotSolvent")
    assert why(u.liq_data(m["silo"], e.other, p))[1] == ("sim_revert_protocol", "UserIsSolvent")
    # 外からのコールバック（清算の途中でないとき）は、だれからでも断る
    cb = u.sel("siloLiquidationCallback(address,address[],uint256[],uint256[],bytes)") + encode(["address", "address[]", "uint256[]", "uint256[]", "bytes"], [USER, [], [], [], b""])
    assert why(cb)[0] == why(cb, frm=m["silo"])[0] == sig("BadCallback()")
    assert why(u.sel("uniswapV3SwapCallback(int256,int256,bytes)") + encode(["int256", "int256", "bytes"], [1, 0, b""]))[0] == sig("BadCallback()")
    assert why(u.sel("poke(address)") + encode(["address"], [m["bot"]]), to=m["pools"]["wu"])[0] == sig("BadCallback()")


def test_candidate_keys_do_not_collide(monkeypatch):
    """Optimism は OP（0x4200…0042）と WETH（0x4200…0006）の頭 8 字が同じ。記録の鍵で片方が消えないこと（12-25）。"""
    op, weth = "0x4200000000000000000000000000000000000042", u.WETH
    monkeypatch.setattr(u, "position", lambda info, silo, user: ({op: 5 * E18, weth: E18}, {u.USDC: 10 ** 6}))
    monkeypatch.setattr(u, "plan", lambda state, now, coll, debt: (None, "道が無い"))
    monkeypatch.setattr(u, "underwater", lambda *a: "")
    res = {"opportunities": 0, "candidates": [], "fail_kind": {}, "errors": 0}
    u.evaluate({}, res, {}, "0x" + "11" * 20, "0x" + "22" * 20, 1, 0.0, 1600.0)
    assert len(res["candidates"][0]["coll"]) == 2 and res["fail_kind"] == {"no_route": 1} and res["opportunities"] == 1

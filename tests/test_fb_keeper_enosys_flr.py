"""bots/fb_keeper_enosys_flr のテスト。前半はネットワークなし。後半は anvil に TroveManager・プール・トークンのまね（contracts/test/Mocks.sol）を置き、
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

UNIT = "fb_keeper_enosys_flr"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18
FIX = 10 ** 17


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
    assert u.RELAY == "http://127.0.0.1:8545/paper/flr" and "8545/live" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: flr", "0xf1db4a480c24373b5622dea62b78297286266bd0d1ea7deefc800251ebf65c77"):
        assert key in man
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    m = u.MARKETS
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == ["flr"]
    assert cfg["args_flr"] == [u.WFLR] + [x[1] for x in m] + u.POOLS
    assert ai_live.static_check(SOL, cfg["entry"]) == [] and ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_LIQ.hex()
    assert u.WFLR in ai_live.CASH["flr"]


def test_min_out():
    assert u.min_out_for(1000, 100) == 500 and u.min_out_for(1000, 600) == 900
    assert u.min_out_for(1000, 700) is None                             # ガス代の 1.5 倍に届かなければ頼まない


def test_rpc_down(monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("refused")))
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and json.dumps(r)


def test_liquidations_from_logs():
    op = lambda tx, t, o: {"blockNumber": "0x64", "transactionIndex": "0x1", "transactionHash": tx, "topics": [u.T_OP, hex(t)], "data": "0x" + u.u256(o, 0).hex()}  # noqa: E731
    liq = {"blockNumber": "0x64", "transactionIndex": "0x1", "transactionHash": "0xa", "topics": [u.T_LIQ], "data": "0x"}
    assert u.liquidations([op("0xa", 7, 5), op("0xa", 8, 6), op("0xa", 9, 5), liq, op("0xb", 1, 5), op("0xc", 2, 0)]) == [(100, 1, "0xa", ["7", "9"])]


def test_study_judges(monkeypatch):
    """先に見ていた → won、見ていたのに割れが見えなかった → lost、その前を見ていなかった → unknown。"""
    def logs(blk, t):
        base = {"blockNumber": hex(blk), "transactionIndex": "0x1", "transactionHash": hex(blk)}
        return [{**base, "topics": [u.T_OP, hex(t)], "data": "0x" + u.u256(5).hex()}, {**base, "topics": [u.T_LIQ], "data": "0x"}]
    allogs = logs(100, 1) + logs(101, 2) + logs(300, 3)

    def rpc(m, p, timeout=20):
        if m == "eth_getLogs":
            return allogs if p[0]["address"] == u.MARKETS[0][1] else []
        return {"from": "0xme"}
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "open_since", lambda *a: {"1": [0, 0]})
    st, res = {"fwd": [50] * 4, "heads": [97, 99], "open": {"0:1": {"block": 97, "last": 99}}}, {"fail_kind": {}, "errors": 0}
    u.study(st, 400, res)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and st["takes"][0]["blocks_open"] == [3] and st["takes"][1]["blocks_open"] == [None]
    assert st["fwd"] == [401] * 4 and st["open"] == {} and st["ids_t"] == 0 and res["fail_kind"] == {"race_lost": 1}


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["Bot"] = solc_json(UNITDIR / "live" / "Contract.sol")["EnosysLiquidator"]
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
        j = requests.post(self.url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"from": frm or self.admin, "to": to, "data": "0x" + data.hex()}, "latest"]}, timeout=10).json()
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
        wflr, fxrp, stx, sflr, usdt = (e.deploy("Token") for _ in range(5))
        colls = [fxrp, wflr, stx, sflr]
        tms = [e.deploy("MockTM", ["address"] * 2, [wflr, c]) for c in colls]
        # 1 stXRP = 1.1 FXRP、1 FXRP = 200 WFLR、1 FXRP = 1 USDT0、1 WFLR = 0.004 USDT0（USDT0 を通すと 250 WFLR）、1 sFLR = 1.5 WFLR
        pools = [e.deploy("MockPool", ["address", "address", "uint256", "uint256", "bool"], x) for x in (
            [stx, fxrp, 11, 10, False], [wflr, fxrp, 1, 200, False], [fxrp, usdt, 1, 1, True], [wflr, usdt, 1, 250, False], [sflr, wflr, 3, 2, True])]
        for tok, who in [(wflr, x) for x in tms + pools] + list(zip(colls, tms)) + [(fxrp, pools[0]), (usdt, pools[2])]:
            e.tx(tok, "mint(address,uint256)", ["address", "uint256"], [who, 10 ** 24])
        feed = e.deploy("MockFeed")
        bot = e.deploy("Bot", ["address"] * 11, [e.admin, wflr, *tms, *pools])
        for k, v in {"RELAY": url, "WFLR": wflr, "FXRP": fxrp, "STXRP": stx, "SFLR": sflr, "USDT0": usdt, "POOLS": pools, "MULTICALL3": e.deploy("Multicall"),
                     "MARKETS": [(n, t, feed, 110) for n, t in zip(("FXRP", "WFLR", "stXRP", "sFLR"), tms)]}.items():
            monkeypatch.setattr(u, k, v)
        monkeypatch.setattr(u, "flr_usd", lambda: 1500.0)
        yield {"e": e, "wflr": wflr, "fxrp": fxrp, "toks": [wflr, fxrp, stx, sflr, usdt], "tms": tms, "pools": pools, "bot": bot,
               "put": lambda i, t, c, b: e.tx(tms[i], "put(uint256,uint256,bool)", ["uint256", "uint256", "bool"], [t, c * E18, b])}
    finally:
        p.terminate()


@need_evm
def test_embedded_code_matches_source():
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731
    assert cut(u.RUNTIME[2:]) == cut(solc_json(UNITDIR / "live" / "Contract.sol")["EnosysLiquidator"]["bin-runtime"])


@need_evm
@pytest.mark.parametrize("i,best,rate", [(0, True, 250), (0, False, 400), (1, False, 1), (2, True, 275), (2, False, 440), (3, False, 1.5)])
def test_profit_to_owner_and_reverts(world, i, best, rate):
    """4 市場・FXRP の 2 つの売り道とも：試算と同じ額が owner に届き、契約に何も残らない。下限・owner 以外・割れていない Trove は取り消し。"""
    m, e = world, world["e"]
    if rate in (400, 440):                                              # 直接の売り場の方が高い時は、そちらを選ぶ
        e.tx(m["pools"][1], "setNum(uint256)", ["uint256"], [1])
        m["pools"][1] = e.deploy("MockPool", ["address", "address", "uint256", "uint256", "bool"], [m["wflr"], m["fxrp"], 1, 400, False])
        e.tx(m["wflr"], "mint(address,uint256)", ["address", "uint256"], [m["pools"][1], 10 ** 24])
        m["bot"] = e.deploy("Bot", ["address"] * 11, [e.admin, m["wflr"], *m["tms"], *m["pools"]])
    m["put"](i, 11, 100, True)
    m["put"](i, 12, 40, True)
    m["put"](i, 13, 999, False)
    want = 2 * FIX + int(140 * E18 // 200 * rate)
    ids = ["11", "12", "13"]                                            # まだ割れていない 13 は飛ばされる
    assert u.simulate(i, ids) == (want, best)
    name = lambda sig: "0x" + u.sel(sig).hex()  # noqa: E731
    assert e.why(m["bot"], u.liq_data(i, ids, best, 1), e.other) == name("NotOwner()")
    assert e.why(m["bot"], u.liq_data(i, ids, best, want + 1)) == name("NotEnough(uint256,uint256)")
    assert e.why(m["bot"], u.liq_data(i, ["13"], best, 1)) == name("NothingToLiquidate()")
    assert e.why(m["bot"], u.liq_data(4, ids, best, 1)) is not None     # 決めた 4 つ以外の市場は無い
    for bad, frm in ((u.liq_data(i, ids, best, 1), e.other), (u.liq_data(i, ids, best, want + 1), None)):
        assert e.send(m["bot"], bad, frm)["status"] == "0x0"
    assert e.bal(m["wflr"], e.admin) == 0
    assert e.send(m["bot"], u.liq_data(i, ids, best, want))["status"] == "0x1"
    assert e.bal(m["wflr"], e.admin) == want
    assert [e.bal(t, m["bot"]) for t in m["toks"]] == [0] * 5
    assert e.send(m["bot"], u.liq_data(i, ids, best, 1))["status"] == "0x0"   # もう取った後


@need_evm
def test_unsold_collateral_and_callback_guard(world):
    m, e = world, world["e"]
    left = "0x" + u.sel("NotAllSold(uint256)").hex()
    for i, pool in ((0, 1), (0, 2), (0, 3), (2, 0), (3, 4)):               # どの段で売れ残っても全部取り消し
        t = str(20 + 10 * i + pool)
        m["put"](i, int(t), 100, True)
        e.tx(m["pools"][pool], "setCap(uint256)", ["uint256"], [E18 // 10])
        assert e.why(m["bot"], u.liq_data(i, [t], pool in (2, 3), 1)) == left
        e.tx(m["pools"][pool], "setCap(uint256)", ["uint256"], [2 ** 255])
    m["put"](0, 99, 100, True)
    e.tx(m["pools"][1], "setCap(uint256)", ["uint256"], [E18 // 10])
    assert u.simulate(0, ["99"])[1] is True                                # 片方が売れ残るなら、もう片方を使う
    e.tx(m["fxrp"], "mint(address,uint256)", ["address", "uint256"], [m["bot"], E18])
    for nm in ("algebraSwapCallback", "enosysdexV3SwapCallback"):
        cb = u.sel(nm + "(int256,int256,bytes)") + encode(["int256", "int256", "bytes"], [E18, 0, b""])
        assert e.why(m["bot"], cb) == e.why(m["bot"], cb, m["pools"][0]) == "0x" + u.sel("NotPool()").hex()       # 自分が呼んでいない時は、決めたプールからでも払わない
    res = u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [m["fxrp"], E18])
    assert e.send(m["bot"], res, e.other)["status"] == "0x0" and e.send(m["bot"], res)["status"] == "0x1" and e.bal(m["fxrp"], e.admin) == E18


@need_evm
def test_step_flow(world, monkeypatch):
    """割れていない → 機会 0。割れた → 依頼を 1 回だけ、市場ごとに。取られた → won_race。見えないうちに取られた → lost_race。"""
    m, e = world, world["e"]
    clock = [1000.0]
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    monkeypatch.setattr(u, "BACK", (1,))
    for i, t in ((0, 31), (0, 32), (1, 33), (2, 34), (3, 35)):
        m["put"](i, t, 100, False)
    st = {}
    r = u.step(st)
    assert r["fail_kind"] == {"no_opportunity": 1} and r["errors"] == 0 and r["troves"] == {"FXRP": 2, "WFLR": 1, "stXRP": 1, "sFLR": 1}, r
    assert r["nearest"]["FXRP"]["lowest_icr_pct"] == 200.0 and "intents" not in r
    m["put"](0, 31, 100, True)
    m["put"](1, 33, 100, True)
    clock[0] += 30
    r = u.step(st)
    assert r["positive"] == 2 and r["opportunities"] == 2 and len(r["intents"]) == 2 and r["errors"] == 0, r
    assert r["est_net_usd"] == pytest.approx(sum(c["net_usd"] for c in r["candidates"]), abs=1e-3) and r["candidates"][0]["gas_guess"] == 0
    clock[0] += 30
    r = u.step(st)
    assert r["positive"] == 0 and "intents" not in r and r["sim_positive_now"] == 2          # 同じ機会は数え直さない・頼み直さない
    clock[0] += 40
    r = u.step(st)
    assert len(r["intents"]) == 2 and r["positive"] == 0
    for it in r["intents"]:
        assert e.send(m["bot"], bytes.fromhex(it["data"][2:]))["status"] == "0x1"
    m["put"](0, 32, 100, True)                                                                 # 割れてすぐ取られる
    assert e.send(m["bot"], u.liq_data(0, ["32"], True, 1))["status"] == "0x1"
    clock[0] += 200
    r = u.step(st)
    assert r["broken_now"] == 0 and r["race_cum"] == {"won_race": 2, "lost_race": 1, "unknown": 0} and r["last_takes"][0]["blocks_open"][0] >= 1, r
    assert r["last_takes"][0]["open_before"]["1"][0] in (1, "unreadable") and st["open"] == {}
    clock[0] += 30
    assert u.step(st)["troves"] == {"FXRP": 0, "WFLR": 0, "stXRP": 1, "sFLR": 1}
    assert json.dumps(st)


@need_evm
def test_gas_above_reward_is_not_asked(world, monkeypatch):
    m = world
    m["put"](0, 41, 1, True)
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda k, p, timeout=20: hex(10 ** 16) if k == "eth_gasPrice" else real(k, p, timeout))
    r = u.step({})
    assert r["positive"] == 0 and "intents" not in r and r["fail_kind"].get("sim_negative") == 1, r

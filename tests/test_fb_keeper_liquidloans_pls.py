"""bots/fb_keeper_liquidloans_pls のテスト。前半はネットワークなし。後半は anvil に VaultManager・値段・プールのまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだコードとデプロイした契約で、報酬・下限・取り消し・残り 0・時刻を進めた予想を確かめる（anvil・solc が無ければ飛ばす。飛ばしたら確かめたことにしない）。"""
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

UNIT = "fb_keeper_liquidloans_pls"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18
VAULTS = ["0x" + f"{i:02x}" * 20 for i in range(0xA1, 0xA9)]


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
    assert u.RELAY == "http://127.0.0.1:8545/paper/pls" and "8545/live" not in src and "opens_at\":" not in src.split("res[\"intents\"]")[1].split("\n")[0]
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: pls", "0xf5798956439ab79c91ba38afb5070dca0a65db94cb3a458851b99861bc2427a6"):
        assert key in man
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == ["pls"] and cfg["args_pls"] == [u.WPLS, u.VM, u.PAIR]
    assert ai_live.static_check(SOL, cfg["entry"]) == [] and ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_LIQ.hex()


def test_bid_and_min_out():
    assert u.min_out_for(1000, 100) == 500 and u.min_out_for(1000, 600) == 900 and u.min_out_for(1000, 700) is None
    assert u.bid_price(1000 * E18, 10 ** 6, 10 ** 12, 0.05) == 5 * 10 ** 13              # 報酬の 5% を使い切る値段
    assert u.bid_price(E18, 10 ** 6, 10 ** 15, 0.05) == int(1.2 * 10 ** 15)              # 下限はいまのガス価格の 1.2 倍


def test_rpc_down(monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("refused")))
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and json.dumps(r)


def test_node_that_ignores_time_is_not_believed(monkeypatch):
    monkeypatch.setattr(u, "multicall", lambda *a: [(True, u.u256(1000))] * 4)
    assert u.look([VAULTS[0]])["ts"] == 1000
    with pytest.raises(ValueError, match="time_override_ignored"):
        u.look([VAULTS[0]], "latest", 1010)


def test_orders():
    size = {v: (d, c) for v, d, c in zip("abc", (30, 10, 20), (90, 11, 25))}
    assert u.orders(["b", "c", "a"], size) == [["b", "c", "a"], ["a", "c", "b"], ["b", "a", "c"]]


def test_study_judges(monkeypatch):
    """先に「今清算できる」と見ていた → won、見ていたのに見えなかった → lost（予想していても won にしない）、見ていなかった → unknown。"""
    log = lambda blk, v: {"blockNumber": hex(blk), "transactionIndex": "0x1", "transactionHash": hex(blk), "topics": [u.T_VLIQ, "0x" + v[2:].rjust(64, "0")], "data": "0x"}  # noqa: E731
    got = [log(100, VAULTS[0]), log(101, VAULTS[1]), log(300, VAULTS[2])]
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: got if m == "eth_getLogs" else {"from": "0xme", "gasUsed": "0x1", "effectiveGasPrice": hex(5 * E18)})
    monkeypatch.setattr(u, "known_since", lambda *a: {})
    st, res = {"fwd": 50, "heads": [97, 99], "open": {VAULTS[0]: {"block": 97, "last": 99}}, "fc": {VAULTS[1]: {"block": 95, "t": 1}}}, {"fail_kind": {}, "errors": 0}
    u.study(st, 400, res)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1, "forecasted": 1} and st["takes"][1]["forecast_blocks"] == [6]
    assert st["fwd"] == 401 and st["open"] == {} and st["ids_t"] == 0 and res["fail_kind"] == {"race_lost": 1} and st["takes"][0]["gas_pls"] == 5


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["Bot"] = solc_json(UNITDIR / "live" / "Contract.sol")["LiquidLoansLiquidator"]
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]

    def send(self, to, data, frm=None, value=0):
        tx = {"from": frm or self.admin, "data": "0x" + data.hex(), "gas": hex(8_000_000), "value": hex(value), **({"to": to} if to else {})}
        h = _rpc(self.url, "eth_sendTransaction", [tx])
        for _ in range(300):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.02)
        raise TimeoutError

    def deploy(self, name, types=(), args=(), value=0):
        r = self.send(None, bytes.fromhex(self.arts[name]["bin"]) + encode(list(types), list(args)), None, value)
        assert r["status"] == "0x1"
        return r["contractAddress"].lower()

    def tx(self, to, sig, types=(), args=()):
        assert self.send(to, u.sel(sig) + encode(list(types), list(args)))["status"] == "0x1"

    def why(self, to, data, frm=None):
        """取り消しのデータ（取り消されなければ None）。"""
        j = requests.post(self.url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"from": frm or self.admin, "to": to, "data": "0x" + data.hex()}, "latest"]}, timeout=10).json()
        return j["error"].get("data", "") if "error" in j else None

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)

    def now(self):
        return int(_rpc(self.url, "eth_getBlockByNumber", ["latest", False])["timestamp"], 16)


@pytest.fixture
def world(monkeypatch):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent", "--balance", "1000000000"])
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                _rpc(url, "eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        e = Env(url)
        usdl, wpls, feed = e.deploy("Token"), e.deploy("Token"), e.deploy("MockFeed")
        vm = e.deploy("VaultManager", ["address"] * 2, [feed, usdl], 10 ** 6 * E18)
        pair = e.deploy("MockPair", ["address"] * 2, [usdl, wpls])
        for tok, who, a in ((usdl, vm, 10 ** 6), (usdl, pair, 10 ** 5), (wpls, pair, 4 * 10 ** 5)):
            e.tx(tok, "mint(address,uint256)", ["address", "uint256"], [who, a * E18])
        e.tx(pair, "sync()")
        bot = e.deploy("Bot", ["address"] * 4, [e.admin, wpls, vm, pair])
        for k, v in {"RELAY": url, "WPLS": wpls, "USDL": usdl, "PAIR": pair, "VM": vm, "FEED": feed, "MULTICALL3": e.deploy("Multicall")}.items():
            monkeypatch.setattr(u, k, v)
        yield {"e": e, "usdl": usdl, "wpls": wpls, "vm": vm, "pair": pair, "bot": bot,
               "put": lambda i, d, c: e.tx(vm, "put(address,uint256,uint256)", ["address", "uint256", "uint256"], [VAULTS[i], d * E18, c * E18]),
               "price": lambda o, n, at=0: e.tx(feed, "set(uint256,uint256,uint256)", ["uint256"] * 3, [int(o * E18), int(n * E18), at])}
    finally:
        p.terminate()


def sold(a, r0=10 ** 5 * E18, r1=4 * 10 ** 5 * E18):
    return a * 9971 * r1 // (r0 * 10000 + a * 9971)


@need_evm
def test_embedded_code_matches_source():
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731
    assert cut(u.RUNTIME[2:]) == cut(solc_json(UNITDIR / "live" / "Contract.sol")["LiquidLoansLiquidator"]["bin-runtime"])


@need_evm
def test_profit_to_owner_and_reverts(world):
    """試算と同じ額が owner に届き、契約に何も残らない。下限・owner 以外・割れていない Vault は取り消し。"""
    m, e = world, world["e"]
    m["put"](0, 1000, 1050)
    m["put"](1, 2000, 2100)
    m["put"](2, 1000, 90000)
    ids = [VAULTS[0], VAULTS[1], VAULTS[2]]
    want = sold(400 * E18) + 3150 * E18 // 200
    assert u.simulate(ids) == want
    name = lambda sig: "0x" + u.sel(sig).hex()  # noqa: E731
    assert e.why(m["bot"], u.liq_data(ids, 1), e.other)[:10] == name("NotOwner()")
    assert e.why(m["bot"], u.liq_data(ids, want + 1))[:10] == name("NotEnough(uint256,uint256)")
    assert b"nothing to liquidate".hex() in e.why(m["bot"], u.liq_data([VAULTS[2]], 1))
    for data, frm in ((u.liq_data(ids, 1), e.other), (u.liq_data(ids, want + 1), None)):
        assert e.send(m["bot"], data, frm)["status"] == "0x0"
    assert e.bal(m["wpls"], e.admin) == 0
    assert e.send(m["bot"], u.liq_data(ids, want))["status"] == "0x1"
    assert e.bal(m["wpls"], e.admin) == want and e.bal(m["wpls"], m["bot"]) == e.bal(m["usdl"], m["bot"]) == 0
    assert int(_rpc(e.url, "eth_getBalance", [m["bot"], "latest"]), 16) == 0
    assert e.send(m["bot"], u.liq_data(ids, 1))["status"] == "0x0"                          # もう取った後
    # 外から入ったものは owner だけが戻せる。残った PLS は包んでから
    e.tx(m["usdl"], "mint(address,uint256)", ["address", "uint256"], [m["bot"], E18])
    assert e.send(m["bot"], b"", None, E18)["status"] == "0x1"
    res = lambda t: u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [t, E18])  # noqa: E731
    assert e.send(m["bot"], res(m["usdl"]), e.other)["status"] == "0x0" and e.send(m["bot"], res(m["usdl"]))["status"] == "0x1" and e.send(m["bot"], res(m["wpls"]))["status"] == "0x1"
    assert e.bal(m["usdl"], e.admin) == E18 and e.bal(m["wpls"], e.admin) == want + E18


@need_evm
def test_constructor_rejects_wrong_pair(world):
    m, e = world, world["e"]
    bad = e.deploy("MockPair", ["address"] * 2, [m["wpls"], m["usdl"]])
    r = e.send(None, bytes.fromhex(e.arts["Bot"]["bin"]) + encode(["address"] * 4, [e.admin, m["wpls"], m["vm"], bad]))
    assert r["status"] == "0x0"


@need_evm
def test_recovery_mode_order(world):
    """TCR が 150% を割ると 110% より上も候補になる。大きい Vault を先に渡すと TCR が戻って残りが取れないので、小さい順のあとに大きいものを渡す案が選ばれる。"""
    m = world
    m["put"](0, 1000, 1200)
    m["put"](1, 2000, 2500)
    m["put"](2, 100_000, 130_000)
    m["put"](3, 40_000, 79_000)                                                             # 全体：143,000 の借金、212,700 の担保 = 148.7%
    x = u.look(VAULTS[:4])
    assert x["cands"] == [VAULTS[0], VAULTS[1], VAULTS[2]] and x["tcr"] < u.CCR and x["lowest"] == 12 * E18 // 10
    assert u.simulate([VAULTS[2], VAULTS[0], VAULTS[1]]) == sold(200 * E18) + 650 * E18     # 大きい 1 個だけで終わる
    ids, got = u.plan(x["cands"])
    assert set(ids) == set(VAULTS[:3]) and ids[-1] == VAULTS[2] and got == sold(600 * E18) + (133_700 * E18) // 200


@need_evm
def test_plan_drops_useless_tail(world):
    m = world
    for i, (d, c) in enumerate(((100_000, 130_000), (1000, 1400), (1000, 1410), (40_000, 75_000))):
        m["put"](i, d, c)                                                                   # 全体 146.4%
    x = u.look(VAULTS[:4])
    ids, got = u.plan([VAULTS[0]] + x["cands"][1:])
    assert got == u.simulate(ids) and got >= u.simulate(x["cands"])
    assert len(ids) == 1 or u.simulate(ids[:-1]) < got                                      # 最後の 1 個まで要る


@need_evm
def test_forecast_then_wait_then_ask(world, monkeypatch):
    """開く前：予想だけで依頼は出さない。開く時刻が近ければ待ち、そのブロックが出てから依頼を出す。取られた後は won_race。"""
    m, e = world, world["e"]
    monkeypatch.setattr(u, "MIN_NET_USD", 0.01)
    m["put"](0, 1000, 1200)
    m["put"](1, 1000, 90_000)
    at = e.now() + 65
    m["price"](1, 0.9, at)
    st = {}
    r = u.step(st)
    f = r["forecast"]
    assert r["positive"] == 0 and "intents" not in r and r["errors"] == 0 and r["broken_now"] == 0 and r["fail_kind"] == {"no_opportunity": 1}, r
    assert at <= f["opens_at"] < at + 10 and f["lead_sec"] in (60, 70) and f["n"] == 1 and f["pls"] == round((sold(200 * E18) + 6 * E18) / E18)
    assert r["pls_drop_to_open_pct"]["vault_110"] == pytest.approx(8.3)
    # 40 秒以内：待つ。待っている間にそのブロックが出る
    slept = []

    def sleep(sec):
        if sec < 1:                  # この試験の send の受領書待ち（0.02 秒）。混んだ PC で通ると時刻を巻き戻して落ちていた
            return
        slept.append(sec)
        _rpc(e.url, "evm_setNextBlockTimestamp", [f["opens_at"]])
        _rpc(e.url, "evm_mine", [])
    monkeypatch.setattr(u, "WAIT_SEC", 80)
    monkeypatch.setattr(u.time, "sleep", sleep)
    r = u.step(st)
    assert slept == [2] and r["waited"] == 1 and r["positive"] == 1 and r["errors"] == 0 and len(r["intents"]) == 1, r
    c = r["candidates"][0]
    assert c["gas_guess"] == 0 and r["est_net_usd"] == pytest.approx(c["net_usd"], abs=1e-3) and c["net_usd"] == pytest.approx(0.95 * c["pls"] * 0.9, rel=0.02)
    r = u.step(st)
    assert r["positive"] == 0 and "intents" not in r and r["sim_positive_now"] == 1           # 同じ機会は数え直さない・頼み直さない
    assert e.send(m["bot"], u.liq_data([VAULTS[0]], 1))["status"] == "0x1"
    st["study_t"] = 0
    r = u.step(st)
    assert r["broken_now"] == 0 and r["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0, "forecasted": 1} and r["last_takes"][0]["blocks_open"][0] >= 1, r
    assert st["open"] == {} and u.step(st)["vaults"] == 1 and json.dumps(st)


@need_evm
def test_gas_above_reward_is_not_asked(world, monkeypatch):
    m = world
    m["put"](0, 1000, 1050)
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda k, p, timeout=20: hex(10 ** 16) if k == "eth_gasPrice" else real(k, p, timeout))
    r = u.step({})
    assert r["positive"] == 0 and "intents" not in r and r["fail_kind"] == {"sim_negative": 1}, r

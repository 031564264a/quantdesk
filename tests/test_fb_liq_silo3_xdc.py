"""bots/fb_liq_silo3_xdc のテスト（XDC の Silo V3 の 3002 番の清算を、共有の実行契約の手順で行う単位）。

前半はネットワークなし。後半は anvil に Silo・Morpho の flashLoan・流動性が一定の v3 のプール・ルーターのまね（contracts/test/Mocks.sol）と、共有の実行契約そのもの（live/shared/Executor.sol）を置いて流す。
"""
import importlib.util
import json
import math
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
UNITDIR = ROOT / "bots" / "fb_liq_silo3_xdc"
spec = importlib.util.spec_from_file_location("fb_liq_silo3_xdc_unit", UNITDIR / "unit.py")
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)
E18, E6, Q96 = 10 ** 18, 10 ** 6, 2 ** 96
BIG, SMALL = "0x" + "77" * 20, "0x" + "88" * 20


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        for n in (name, name + ".exe"):
            if (d / n).exists():
                return str(d / n)
    return shutil.which(name)


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


def P(name, s, liq, fee=3000, via=u.ZERO):
    return {"pool": name, "fee": fee, "via": via, "s": s, "L": liq, "g": math.sqrt(1 - fee / 1e6)}


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + u.NAME, "type:", "earner_evidence:", "chain: " + u.CHAIN, "exploration_only: false", "guarantor: atomic_revert"):
        assert key in man
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "まねた相手"):
        assert w in src[:4500]
    assert "127.0.0.1:8545/live" not in src
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == [u.CHAIN]
    assert not (UNITDIR / "live" / "Contract.sol").exists()
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()


def test_sender_knows_the_chain():
    """利益（WXDC）と余り（USDC）は、どちらも送る係の換金できるお金に入っている。WXDC は native の値段で数える。"""
    from live import ai_live
    assert ai_live.CASH["xdc"] == {u.WXDC: "price", u.USDC: "usd"} and ai_live.WRAPPED_NATIVE["xdc"] == u.WXDC and ai_live.NATIVE_CG["xdc"]


def test_event_topics_are_the_real_ones():
    """12-25 に公開ノードがこの印の頭で返したログ（Borrow 22 件・LiquidationCall 2 件）。"""
    assert u.T_BORROW.startswith("0x96558a334f") and u.T_LIQ.startswith("0x3a84f64446")


def test_split_equalises_and_drops_bad_pools():
    a, b, bad = P("a", 1.58e-7, 10 ** 18), P("b", 1.58e-7, 3 * 10 ** 17), P("c", 1.2e-7, 10 ** 18)
    got = u.split([bad, a, b], 10 ** 10)
    assert [x[0] for x in got] == ["a", "b"] and sum(x[1] for x in got) == 10 ** 10 and got[0][1] / got[1][1] == pytest.approx(10 / 3, rel=1e-6)
    assert u.split([a], 10 ** 12) == []                        # プールの全部でも足りない
    assert u.split([], 5) == []


def test_best_need_is_the_top_of_the_curve():
    pools, price = [P("a", 1.50e-7, 10 ** 18), P("b", 1.49e-7, 4 * 10 ** 17)], int(0.0222 * 1e24)

    def left(need):
        cost = sum((p["L"] / (p["s"] - x[1] / p["L"]) - p["L"] / p["s"]) / 0.997 for x in u.split(pools, need) for p in pools if p["pool"] == x[0])
        return need * u.lif() / (price / 1e36) - cost
    top = u.best_need(pools, price)
    assert top > 10 ** 9 and left(top) > left(int(top * 0.9)) and left(top) > left(int(top * 1.1))
    assert u.lif() == 1.07


def test_calldata_steps():
    legs = [("0x" + "aa" * 20, 700, u.ZERO, 3000), ("0x" + "bb" * 20, 302, "0x" + "cc" * 20, 3000)]
    me = "0x" + "dd" * 20
    steps, profit, minp, sweep = decode([u.STEP, "address", "uint256", "address[]"], u.run_data(me, BIG, 1000, legs, 9)[4:])
    assert profit == u.WXDC and minp == 9 and sweep == (u.USDC,) and len(steps) == 1 and steps[0][0] == steps[0][1] == u.MORPHO
    tok, amt, data = decode(["address", "uint256", "bytes"], steps[0][4][4:])
    tok2, inner = decode(["address", u.STEP], data)
    assert (tok, amt, tok2) == (u.USDC, 1000, u.USDC) and [s[0] for s in inner] == [u.USDC, u.HOOK, u.USDC, legs[0][0], u.WXDC, legs[1][2], u.WXDC]
    assert decode(["address", "uint256"], inner[0][4][4:]) == (u.HOOK, 1000) and decode(["address", "uint256"], inner[2][4][4:]) == (u.HOOK, 0)      # 承認は返す分だけ、使ったら 0
    assert decode(["address", "address", "address", "uint256", "bool"], inner[1][4][4:]) == (u.WXDC, u.USDC, BIG, 1000, False)


def test_step_survives_a_dead_relay(monkeypatch):
    def dead(*a, **k):
        raise requests.exceptions.ConnectionError("Connection refused")
    monkeypatch.setattr(u, "rpc", dead)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and "intents" not in r


def test_scan_reads_owner_from_each_event(monkeypatch):
    t = lambda a: "0x" + "0" * 24 + a[2:]  # noqa: E731
    b, c, liq = ("0x" + x * 20 for x in ("b2", "c3", "d4"))
    logs = [{"topics": [u.T_BORROW, t(liq), t(liq), t(b)], "blockNumber": "0x1", "transactionHash": "0x1"},
            {"topics": [u.T_LIQ, t(liq), t(u.SILO_D), t(c)], "blockNumber": "0x5", "transactionHash": "0x3"}]
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: logs)
    st = {"fwd": 100}
    got = u.scan(st, 150, {"fail_kind": {}, "errors": 0})
    assert set(st["users"]) == set(u.SEEDS) | {b, c} and liq not in st["users"] and got == [(5, "0x3", liq, c)] and st["fwd"] == 148


def test_judge():
    st = {"first_block": 10, "watched": ["a", "b"], "episodes": {"a": {"block": 90, "net_usd": 1.0}}, "asked": {"a": [1, 1]}}
    res = {"fail_kind": {}, "errors": 0}
    u.judge(st, [(100, "0x1", "0xz", "a"), (101, "0x2", "0xz", "b"), (102, "0x3", "0xz", "c")], res)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and res["fail_kind"] == {"race_lost": 1} and st["episodes"] == {} and st["asked"] == {}


def test_ask_ok_limits():
    st = {}
    assert u.ask_ok(st, "a", 1000) and not u.ask_ok(st, "a", 1010) and u.ask_ok(st, "a", 1031)
    for i in range(20):
        u.ask_ok(st, "a", 2000 + 100 * i)
    assert st["asked"]["a"][1] == u.ASK_MAX


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["SharedExecutor"] = solc_json(ROOT / "live" / "shared" / "Executor.sol")["SharedExecutor"]
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]

    def send(self, to, data, frm=None):
        tx = {"from": frm or self.admin, "data": "0x" + data.hex(), "gas": hex(6_000_000), **({"to": to} if to else {})}
        h = _rpc(self.url, "eth_sendTransaction", [tx])
        for _ in range(300):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.02)
        raise TimeoutError

    def deploy(self, name, types=(), args=()):
        r = self.send(None, bytes.fromhex(self.arts[name]["bin"]) + encode(list(types), list(args)))
        assert r["status"] == "0x1"
        return r["contractAddress"].lower()

    def tx(self, to, sig, types=(), args=()):
        assert self.send(to, u.sel(sig) + encode(list(types), list(args)))["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + u.pad(who)).hex()}, "latest"]), 16)


@pytest.fixture(scope="module")
def anvil():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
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
def world(anvil, monkeypatch):
    """本物に近い数字：WXDC 0.0229 ドル、流動性 1.142e18 と 4.05e17 の 2 つのプール（2 つ目はルーター経由）、大口の担保 558,603 WXDC。"""
    e = anvil
    wx, us = sorted(e.deploy("Token") for _ in range(2))
    silo, morpho, f1, f2 = e.deploy("MockSilo", ["address", "address"], [wx, us]), e.deploy("MockMorpho"), e.deploy("Factory"), e.deploy("Factory")
    s = int(math.sqrt(0.0229 * 1e6 / 1e18) * Q96)
    pools = [e.deploy("MockPool", ["address", "address", "uint160", "uint128", "uint256"], [wx, us, s, liq, 3000]) for liq in (1142442608980138891, 404832078978096259)]
    router = e.deploy("MockRouter", ["address"], [pools[1]])
    for f, x in zip((f1, f2), pools):
        e.tx(f, "add(address,address,uint24,address)", ["address", "address", "uint24", "address"], [wx, us, 3000, x])
        e.tx(us, "mint(address,uint256)", ["address", "uint256"], [x, 10 ** 15])
    e.tx(us, "mint(address,uint256)", ["address", "uint256"], [morpho, 54_000 * E6])
    e.tx(wx, "mint(address,uint256)", ["address", "uint256"], [silo, 10 ** 30])
    for k, x in {"RELAY": e.url, "MORPHO": morpho, "USDC": us, "WXDC": wx, "ORACLE": silo, "SILO_D": silo, "SILO_C": wx, "PROTECTED": silo, "HOOK": silo,
                 "FACTORIES": {f1: u.ZERO, f2: router}, "SEEDS": (BIG, SMALL), "SEEDED_TO": 0, "NEAR_SEC": 0, "LOG_LAG": 0, "FULL_EVERY_SEC": 0}.items():
        monkeypatch.setattr(u, k, x)
    ex = e.deploy("SharedExecutor", ["address"], [e.admin])
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {"xdc": ex}}, raising=False)

    def price(p):
        e.tx(silo, "set(uint256)", ["uint256"], [int(p * 1e18)])

    def put(debt, coll, who=BIG):
        e.tx(silo, "put(address,uint256,uint256)", ["address", "uint256", "uint256"], [who, debt, coll])
    price(0.0229)
    return {"e": e, "wx": wx, "us": us, "silo": silo, "pools": pools, "router": router, "ex": ex, "put": put, "price": price}


def allowance(e, tok, a, b):
    return int(_rpc(e.url, "eth_call", [{"to": tok, "data": "0x" + (u.sel("allowance(address,address)") + u.pad(a) + u.pad(b)).hex()}, "latest"]), 16)


@need_evm
def test_embedded_runtime_is_the_shared_executor(anvil):
    now, got = anvil.arts["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert len(now) == len(got) > 4000 and got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
def test_whole_step_and_the_real_send(world):
    """健全 → 値下がりで割れる → 試算の儲け ＝ 本当に置いた契約で owner に入る WXDC。契約には何も残らず、承認も 0 に戻る。"""
    m, e = world, world["e"]
    m["put"](7_675 * E6, 558_603 * E18)                                             # 0.0229 で 上限 7,675.2：健全
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["liquidatable"] == 0 and r["watching"] == 1 and "intents" not in r and r["nearest"][0]["user"] == BIG, r
    m["price"](0.0222)
    r = u.step(st)
    c = r["candidates"][0]
    # 返せる上限は本物の hook が同じ数字で答えた 2,076.25 USDC（12-25、値段だけ 0.0222 に置き換え）と同じになる
    assert c["result"] == "sim_ok" and c["cap_usd"] == pytest.approx(2076.25, abs=1.5) and c["repay_usd"] == c["cap_usd"], r
    assert 130 < c["net_usd"] < 215 and r["positive"] == r["sim_positive_step"] == 1 and len(r["intents"]) == 1, r
    data, before, usdc = bytes.fromhex(r["intents"][0]["data"][2:]), e.bal(m["wx"], e.admin), e.bal(m["us"], e.admin)
    assert e.send(m["ex"], data, frm=e.other)["status"] == "0x0"                        # owner 以外は呼べない
    assert e.send(m["ex"], data)["status"] == "0x1"
    assert (e.bal(m["wx"], e.admin) - before) / E18 == pytest.approx(c["profit_wxdc"], rel=1e-6)
    assert 0 <= e.bal(m["us"], e.admin) - usdc <= 5                                     # 余った USDC（最小単位で数個）も owner に戻る
    assert e.bal(m["wx"], m["ex"]) == e.bal(m["us"], m["ex"]) == 0
    assert allowance(e, m["wx"], m["ex"], m["router"]) == allowance(e, m["us"], m["ex"], m["silo"]) == 0
    st["scan_t"] = 0
    r = u.step(st)
    assert r["race_cum"]["won_race"] == 1 and r["liquidatable"] == 0                    # 55% に戻って健全。ログから清算を読んで数える


@need_evm
def test_permissioned_again_and_min_profit(world):
    """清算できる人が許可制に戻ったら、依頼を出さず理由が残る。最低利益に届かなければ全部取り消し。"""
    m, e = world, world["e"]
    m["put"](7_675 * E6, 558_603 * E18)
    m["price"](0.0222)
    e.tx(m["silo"], "setOpen(bool)", ["bool"], [False])
    r = u.step({})
    assert r["positive"] == 0 and "intents" not in r and r["fail_kind"] == {"sim_revert_protocol": 1}, r
    assert r["candidates"][0]["detail"].startswith("[0, 1]:" + u.sel("NotOpen()").hex())
    e.tx(m["silo"], "setOpen(bool)", ["bool"], [True])
    pools = u.load_pools({}, time.time())
    g = u.simulate({"user": BIG}, 1_000 * E6, pools, {})
    assert e.send(m["ex"], u.run_data(m["ex"], BIG, g["repay"], g["legs"], g["profit"] + 1))["status"] == "0x0"
    assert e.send(m["ex"], u.run_data(m["ex"], BIG, g["repay"], g["legs"], g["profit"]))["status"] == "0x1"


@need_evm
def test_debt_shrunk_after_the_simulation_still_closes(world):
    """試算の後に上限が下がっても（借り手が少し返した）、返済は小さい方になり、余った USDC で Morpho に返せる。"""
    m, e = world, world["e"]
    m["put"](7_675 * E6, 558_603 * E18)
    m["price"](0.0222)
    pools = u.load_pools({}, time.time())
    g = u.simulate({"user": BIG}, 2_076 * E6, pools, {})
    m["put"](7_600 * E6, 558_603 * E18)
    before = e.bal(m["us"], e.admin)
    assert e.send(m["ex"], u.run_data(m["ex"], BIG, g["repay"], g["legs"], 1))["status"] == "0x0"       # 担保が減った分だけ売る量が足りず、全部取り消し（失うのはガス代だけ）
    g2 = u.simulate({"user": BIG}, 1_500 * E6, pools, {})
    assert g2 and e.send(m["ex"], u.run_data(m["ex"], BIG, g2["repay"], g2["legs"], g2["profit"] // 2))["status"] == "0x1" and e.bal(m["us"], e.admin) >= before


@need_evm
def test_thin_market_and_no_executor(world, monkeypatch):
    m, e = world, world["e"]
    m["put"](7_675 * E6, 450_000 * E18)
    m["price"](0.0229 * 1.2)                                                            # 売り場が担保の値段より 2 割安い：7% の上乗せでは返せない
    r = u.step({})
    assert r["liquidatable"] == 1 and r["positive"] == 0 and "intents" not in r and r["fail_kind"] == {"no_route": 1}, r
    m["put"](7_675 * E6, 558_603 * E18)
    m["price"](0.0222)
    monkeypatch.setattr(u, "RUNNER_CTX", {})
    st = {}
    r = u.step(st)
    assert r["positive"] == 1 and r["no_executor"] == 1 and "intents" not in r, r        # 契約が無い間は数えるだけ
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {"xdc": m["ex"]}})
    r = u.step(st)
    assert r["positive"] == 0 and len(r["intents"]) == 1
    assert e.send(m["ex"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"

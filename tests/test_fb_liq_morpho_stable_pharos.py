"""bots/fb_liq_morpho_stable_pharos のテスト。前半はネットワークなし。後半は anvil に Morpho・オラクル・集中流動性のプール・DODO の池のまね（contracts/test/Mocks.sol）と、
共有の実行契約そのもの（live/shared/Executor.sol）を置き、単位が作る calldata を流す（anvil・solc が無ければ飛ばす）。"""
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
NAME = "fb_liq_morpho_stable_pharos"
UNIT = ROOT / "bots" / NAME
E18 = 10 ** 18


def A(n):
    return "0x%040x" % n


@pytest.fixture
def u():
    spec = importlib.util.spec_from_file_location(NAME + "_unit", UNIT / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


# ---------- ネットワークなし ----------

def test_gate_and_manifest(u):
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNIT / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == ["使えない import: concurrent.futures"]        # fb_auction_comet_multi と同じ（チェーンを並べて聞く）
    assert u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.NAME == NAME and u.BASE_URL == "http://127.0.0.1:8545/paper/" and "8545/live" not in src
    man = (UNIT / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + NAME, "type:", "earner_evidence:", "0xf1be16254ee4ca9466e5a757690e9a49eb6d696e9fb8b1825b8ed1c0c3bf4fc0", "guarantor: atomic_revert"):
        assert key in man
    for w in ("まねた相手", "期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり"):
        assert w in src[:4500]
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    assert not (UNIT / "live").exists() and not any(c["send"] for c in u.CHAINS.values())       # 換金できるお金の表に無いチェーンだけなので、数えるだけ
    ok = lambda a: len(a) == 42 and a == a.lower()  # noqa: E731
    assert set(u.CHAINS) == set(u.SEEDS)
    for c, x in u.CHAINS.items():
        assert all(map(ok, (x["morpho"], x["mc"], *x["cash"], *x["mids"], *x["facs"], *(a for v in x["venues"] for a in v[1:]))))
        assert all(len(m) == 66 and us and all(map(ok, us)) for m, us in u.SEEDS[c].items())


def test_cross_time_of_the_real_case(u):
    """Polygon の 0x5ee14982…（ブロック 235707674）：1 つ前のブロックの状態から、割れる時刻を 1 秒の違いで当てる（fb_liq_morpho_polygon と同じ数字）。"""
    at, last = 1797913628, 1797827992
    p = {"shares": 14240403582503516158976927205, "tba": 15147061863229914499987, "tbs": 14242293562702172786341272180, "rate": 56387079156, "last": last,
         "limit": u.limit_of(15693374144012681338562, 1127594830000000000000000000000000000, 86 * 10 ** 16)}
    assert abs(u.cross_in(p, at - 600) - 600) <= 1 and u.cross_in(p, at + 1) == 0 and u.cross_in({**p, "rate": 0}, at) is None


def test_cross_time_with_growing_collateral(u):
    """12-25：担保の値段が毎日上がる市場は、その伸びも入れて割れる時刻を出す（fb_liq_morpho_xlayer と同じ式）。"""
    p = {"shares": 10 ** 24, "tba": 10 ** 18, "tbs": 10 ** 24, "rate": 10 ** 11, "last": 1000, "limit": 1_005 * 10 ** 15}      # 借金 +1e-7／秒、余裕 0.5%
    fixed = u.cross_in(p, 1000)
    assert 49_000 < fixed < 51_000 and u.cross_in({**p, "grow": None}, 1000) == fixed
    assert u.cross_in({**p, "grow": 1.2e-7}, 1000) is None and u.cross_in({**p, "grow": 0.5e-7}, 1000) > fixed * 1.9
    st, m = {}, u.GROW_MARKETS[0]
    assert u.price_growth(st, m, 1000, 10 ** 36) is None and u.price_growth(st, m, 1000 + u.GROW_MIN_SEC - 1, 2 * 10 ** 36) is None
    assert abs(u.price_growth(st, m, 1000 + 86400, int(1.0001 * 10 ** 36)) - 0.0001 / 86400) < 1e-12
    assert u.price_growth(st, m, 1000 + 2 * 86400, int(0.9999 * 10 ** 36)) == 0.0      # 下がって見えたら伸び 0
    assert all(len(x) == 66 and x in u.SEEDS["pharos"] for x in u.GROW_MARKETS)


def test_step_survives_a_dead_relay(u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("refused")))
    monkeypatch.setattr(u, "prices", lambda *a: {})
    st = {}
    r = u.step(st)
    assert r["errors"] == len(u.CHAINS) and r["positive"] == 0 and json.dumps(r) and json.dumps(st)


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=15).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def _receipt(url, h):
    for _ in range(200):
        r = _rpc(url, "eth_getTransactionReceipt", [h])
        if r:
            return r
        time.sleep(0.05)
    raise TimeoutError


@pytest.fixture(scope="module")
def chain():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    arts = solc_json(UNIT / "contracts" / "test" / "Mocks.sol")
    arts["SharedExecutor"] = solc_json(ROOT / "live" / "shared" / "Executor.sol")["SharedExecutor"]
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    url = f"http://127.0.0.1:{port}"
    for _ in range(80):
        try:
            _rpc(url, "eth_chainId", [])
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    yield url, arts
    p.terminate()


class Env:
    def __init__(self, u, url, arts):
        self.u, self.url, self.arts = u, url, arts
        self.me = _rpc(url, "eth_accounts", [])[0]

    def tx(self, d):
        r = _receipt(self.url, _rpc(self.url, "eth_sendTransaction", [{"from": self.me, "gas": hex(9_000_000), **d}]))
        assert r["status"] == "0x1"
        return r

    def d(self, name, types=(), args=()):
        return self.tx({"data": "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex()})["contractAddress"].lower()

    def t(self, to, sig, args=()):
        return self.tx({"to": to, "data": "0x" + self.u.call(sig, [x for x in sig[sig.index("(") + 1:-1].split(",") if x], args).hex()})

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + self.u.call("balanceOf(address)", ["address"], [who]).hex()}, "latest"]), 16)


MP = "(address,address,address,address,uint256)"


@pytest.fixture
def env(u, chain, monkeypatch):
    url, arts = chain
    e = Env(u, url, arts)
    # tuple の引数があるので、create だけは直に組む
    a, b = sorted((e.d("Token"), e.d("Token")), key=lambda x: int(x, 16))
    e.cash, e.coll = b, a
    e.morpho, e.ora, e.irm, e.fac, e.mc = e.d("MockMorpho"), e.d("Oracle"), e.d("Irm"), e.d("Factory"), e.d("Multicall")
    e.t(e.ora, "set(uint256)", [10 ** 36])
    e.mp = (e.cash, e.coll, e.ora, e.irm, 86 * 10 ** 16)
    e.tx({"to": e.morpho, "data": "0x" + (u.sel(f"create({MP})") + encode([MP], [e.mp])).hex()})
    e.id = "0x" + u.kec(encode([MP], [e.mp])).hex()
    e.t(e.cash, "mint(address,uint256)", [e.morpho, 10 ** 24])
    e.cfg = {"morpho": e.morpho, "mc": e.mc, "native": "ethereum", "send": True, "cash": {e.cash: (18, "usd")}, "mids": (e.cash,), "facs": {e.fac: ("uint24", (500,))}, "venues": []}
    monkeypatch.setattr(u, "CHAINS", {"t": e.cfg})
    monkeypatch.setattr(u, "SEEDS", {"t": {e.id: (A(0xB1),)}})
    monkeypatch.setattr(u, "prices", lambda *a: {"ethereum": 1500.0})

    def rpc(c, m, p, timeout=0):
        j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=30).json()
        if "error" in j:
            raise u.RpcError(j["error"])
        return j["result"]
    monkeypatch.setattr(u, "rpc", rpc)
    e.ex = e.d("SharedExecutor", ["address"], [e.me])
    u.RUNNER_CTX = {"executors": {"t": e.ex}}
    return e


def borrower(e, debt, coll, who=A(0xB1)):
    e.t(e.coll, "mint(address,uint256)", [e.morpho, coll])
    e.tx({"to": e.morpho, "data": "0x" + (e.u.sel("put(bytes32,address,uint128,uint128)") + encode(["bytes32", "address", "uint128", "uint128"], [bytes.fromhex(e.id[2:]), who, debt, coll])).hex()})


def v3(e, num=1, den=1):
    p = e.d("MockPool", ["address", "address", "uint256", "uint256"], [e.coll, e.cash, num, den])
    e.t(e.cash, "mint(address,uint256)", [p, 10 ** 24])
    e.t(e.fac, "add(address,address,uint24,address)", [e.coll, e.cash, 500, p])
    return p


def deliver(e, res):
    before = e.bal(e.cash, e.me)
    r = _receipt(e.url, _rpc(e.url, "eth_sendTransaction", [{"from": e.me, "to": e.ex, "gas": hex(6_000_000), "data": res["intents"][-1]["data"]}]))
    assert r["status"] == "0x1" and e.bal(e.cash, e.ex) == e.bal(e.coll, e.ex) == e.bal(e.coll, e.me) == 0
    return e.bal(e.cash, e.me) - before


@need_evm
def test_embedded_runtime_is_the_shared_executor(u, chain):
    now, got = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert len(now) == len(got) > 4000 and got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
def test_v3_route_profit_is_what_the_owner_gets(env):
    e, u = env, env.u
    v3(e, 999, 1000)
    borrower(e, 1000 * E18, 1100 * E18)                       # 1100×0.86 ＝ 946 < 1000。割引 1/(1−0.3×0.14) ＝ 4.38%
    st = {}
    res = u.step(st)
    row = res["candidates"][0]
    assert res["positive"] == 1 and row["result"] == "sim_ok" and row["part"] == 1 and 42 < row["profit"] / E18 < 44 and "gas_guess" not in row
    assert abs(deliver(e, res) - row["profit"]) < E18 // 1000
    assert u.step(st)["opportunities"] == 0


@need_evm
def test_dodo_venue(env):
    e, u = env, env.u
    d = e.d("MockDodo", ["address", "address"], [e.coll, e.cash])
    e.t(e.cash, "mint(address,uint256)", [d, 10 ** 22])
    e.t(d, "sync()")
    e.cfg["venues"] = [("dodo", d, e.coll, e.cash)]
    borrower(e, 1000 * E18, 1100 * E18)
    res = u.step({})
    row = res["candidates"][0]
    assert row["result"] == "sim_ok" and row["via"] == [d[:10]] and 43 < row["profit"] / E18 < 44
    assert deliver(e, res) > 43 * E18


@need_evm
def test_thin_venue_leaves_no_collateral(env):
    """売り場が途中で尽きる大きさは使わない（換金できない担保を残さない）。"""
    e, u = env, env.u
    p = v3(e)
    e.t(p, "cap(uint256)", [300 * E18])
    e.tx({"to": p, "data": "0x" + (u.sel("setPartial(bool)") + encode(["bool"], [True])).hex()})
    borrower(e, 1000 * E18, 1100 * E18)
    res = u.step({})
    row = res["candidates"][0]
    assert row["result"] == "sim_ok" and row["part"] <= 0.29
    assert deliver(e, res) > 10 * E18


@need_evm
def test_unknown_market_is_counted_but_not_sent_and_bad_debt_is_ignored(env):
    e, u = env, env.u
    v3(e)
    borrower(e, 1000 * E18, 1100 * E18)
    u.SEEDS["t"].clear()
    res = u.step({"chains": {"t": {"mk": {e.id: [A(0xB1)]}}}})
    assert res["positive"] == 1 and res["candidates"][0]["unchecked_market"] == 1 and not res["intents"]
    e.t(e.ora, "set(uint256)", [10 ** 35])                    # 担保が借金の 1 割しか無い（焦げ付き）
    assert u.step({"chains": {"t": {"mk": {e.id: [A(0xB1)]}}}})["opportunities"] == 0


@need_evm
def test_no_venue_is_reported(env):
    e, u = env, env.u
    borrower(e, 1000 * E18, 1100 * E18)
    st = {}
    res = u.step(st)
    assert res["fail_kind"] == {"no_route": 1} and res["positive"] == 0
    assert u.step(st)["opportunities"] == 0                   # 売れない人は間をあける

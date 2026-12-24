"""bots/fb_liq_silo2_sonic・fb_liq_silo2_avax のテスト。anvil に、にせの Silo・Aave・池と、本物の共有の実行契約（live/shared/Executor.sol）を置いて動かす。"""
import importlib.util
import json
import re
import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest
import requests
import yaml
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
UNITS = ("fb_liq_silo2_sonic", "fb_liq_silo2_avax")
ANVIL, SOLC = shutil.which("anvil"), shutil.which("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")
E18, E6 = 10 ** 18, 10 ** 6
WHO = "0x" + "b1" * 20


@pytest.fixture(params=UNITS)
def u(request):
    spec = importlib.util.spec_from_file_location(request.param + "_t", ROOT / "bots" / request.param / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ---------- ネットワークなし ----------

def test_markets_are_well_formed(u):
    for k, m in u.MARKETS.items():
        for a in [m[x] for x in ("silo", "coll_silo", "protected", "own_protected", "debt_tok", "hook", "config", "asset", "coll")] + [m["oc"] or u.Z, m["od"] or u.Z]:
            assert re.fullmatch(r"0x[0-9a-f]{40}", a), (k, a)
        assert m["asset"] in u.PRICE and u.profit_token(k) in u.CASH and (m["asset"] in u.CASH or m["asset"] in u.CASH_OUT), k      # 儲けは換金できる通貨で残す
        for route in m["routes"]:
            assert route[0][1] == m["coll"] and route[-1][2] == m["asset"] and all(x[2] == y[1] for x, y in zip(route, route[1:])), k
    assert set(u.LENDERS) <= set(u.MARKETS) and not any(le in (u.MARKETS[k]["silo"], u.MARKETS[k]["coll_silo"]) for k, le in u.LENDERS.items())
    assert u.NATIVE in u.PRICE and set(u.SEED_USERS) <= set(u.MARKETS)
    assert all(re.fullmatch(r"0x[0-9a-f]{40}", a) for us in u.SEED_USERS.values() for a in us)


def test_live_yaml_and_manifest(u):
    d = ROOT / "bots" / u.NAME
    assert yaml.safe_load((d / "live" / "live.yaml").read_text(encoding="utf-8")) == {"guarantor": "atomic_revert", "entry": "run", "shared": "executor", "chains": [u.CHAIN]}
    assert not (d / "live" / "Contract.sol").exists()
    m = yaml.safe_load((d / "manifest.yaml").read_text(encoding="utf-8"))
    assert m["name"] == u.NAME and m["chain"] == u.CHAIN and m["enabled"] is True and u.RELAY.endswith("/paper/" + u.CHAIN) and u.INTERVAL_SEC >= 30
    assert re.search(r"0x[0-9a-f]{64}", m["earner_evidence"])


def test_both_units_share_the_same_code():
    """2 本は設定（MARKETS など）だけが違う。片方だけ直した時に気づくため。"""
    cut = lambda n: (ROOT / "bots" / n / "unit.py").read_text(encoding="utf-8").split("MULTICALL3 = ", 1)[1]  # noqa: E731
    assert cut(UNITS[0]) == cut(UNITS[1])


def test_due_days(u):
    assert u.due_days(1.01, 0.05) == pytest.approx(72.6, abs=0.1) and u.due_days(0.9, 0.05) == 0 and u.due_days(1.1, 0) is None and u.due_days(None, 0.05) is None


def test_refused_logs_are_read_again(u, monkeypatch):
    k, m = next(iter(u.MARKETS.items()))
    asked, pad = [], lambda a: "0x" + a[2:].rjust(64, "0")

    def rpc(method, params, timeout=20):
        f = params[0]
        asked.append((int(f["fromBlock"], 16), int(f["toBlock"], 16)))
        if len(asked) == 1:
            raise u.RpcError({"code": -32600, "message": "block range too large"})
        return [{"topics": [u.T_TRANSFER, "0x" + "0" * 64, pad(WHO)], "address": m["debt_tok"], "blockNumber": "0x1"},
                {"topics": [u.T_LIQ, pad("0x" + "aa" * 20), pad(WHO)], "address": m["hook"], "blockNumber": "0x5", "transactionHash": "0xabc"}] if len(asked) == 2 else []
    monkeypatch.setattr(u, "rpc", rpc)
    st, res = {"users": {x: [] for x in u.MARKETS}, "fwd": 101, "chunk": 1000, "back": 0}, {"errors": 0, "fail_kind": {}}
    assert u.scan(st, 5000, res) == [] and res["fail_kind"] == {"rpc_range": 1} and st["fwd"] == 101 and st["chunk"] == 500
    t = u.scan(st, 5000, res)
    assert asked[1] == (101, 600) and WHO in st["users"][k] and u.Z not in st["users"][k]
    u.races(st, t)
    assert st["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0}


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


@pytest.fixture(scope="module")
def chain():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    arts = solc_json(ROOT / "bots" / UNITS[0] / "contracts" / "test" / "Mocks.sol")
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
    """担保 COL（18 桁・2 ドル）を預けて CASH（6 桁・1 ドル）を借りる市場。池は 1 COL = 1.98 CASH。"""

    def __init__(self, u, url, arts, monkeypatch):
        self.u, self.url, self.arts = u, url, arts
        self.me = _rpc(url, "eth_accounts", [])[0]
        a, b = self.d("Token"), self.d("Token")
        self.col, self.cash = min(a, b), max(a, b)
        self.aave = self.d("MockAave")
        self.oc, self.od = self.d("MockOracle", ("uint256",) * 2, (2 * E18, E18)), self.d("MockOracle", ("uint256",) * 2, (E18, E6))
        self.silo = self.d("MockSilo", ("address",) * 4 + ("uint256",) * 2, (self.col, self.cash, self.oc, self.od, E18, E6))
        cs = self.d("MockCollSilo", ("address",), (self.silo,))
        self.t(self.silo, "setOther(address)", cs)
        self.pool = self.d("MockPool", ("address", "address", "uint256"), (self.col, self.cash, 198 * E6 // 100))
        self.bad = self.d("MockPool", ("address", "address", "uint256"), (self.col, self.cash, 150 * E6 // 100))
        for tok, to, n in ((self.cash, self.aave, 10 ** 13), (self.cash, self.pool, 10 ** 13), (self.cash, self.bad, 10 ** 13), (self.col, self.silo, 10 ** 24)):
            self.t(tok, "mint(address,uint256)", to, n)
        mk = {"silo": self.silo, "coll_silo": cs, "protected": cs, "own_protected": self.silo, "debt_tok": self.silo, "hook": self.silo, "config": self.silo, "oc": self.oc, "od": self.od, "asset": self.cash, "dd": 6,
              "coll": self.col, "cd": 18, "routes": [[(self.bad, self.col, self.cash)], [(self.pool, self.col, self.cash)]]}
        for k, v in {"RELAY": url, "MULTICALL3": self.d("Multicall"), "AAVE": self.aave, "MARKETS": {"7": mk}, "SEED_USERS": {"7": (WHO,)}, "SEED_BLOCK": 0, "SEED_BACK": -1, "FIRST_BLOCK": 0, "NATIVE": self.col, "CASH_OUT": {}, "LENDERS": {},
                     "PRICE": {self.cash: (self.od, 6, None), self.col: (self.oc, 18, None)}}.items():
            monkeypatch.setattr(u, k, v)

    def tx(self, d):
        h = _rpc(self.url, "eth_sendTransaction", [{"from": self.me, "gas": hex(8_000_000), **d}])
        for _ in range(200):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.05)
        raise TimeoutError

    def d(self, name, types=(), args=()):
        r = self.tx({"data": "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex()})
        assert r["status"] == "0x1", name
        return r["contractAddress"].lower()

    def t(self, to, sig, *args):
        assert self.tx({"to": to, "data": "0x" + self.u.call(sig, *args).hex()})["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + self.u.call("balanceOf(address)", who).hex()}, "latest"]), 16)

    def put(self, coll, debt, who=WHO):
        self.t(self.silo, "put(address,uint256,uint256)", who, coll, debt)


@pytest.fixture
def env(u, chain, monkeypatch):
    return Env(u, *chain, monkeypatch)


@need_evm
def test_embedded_runtime_is_the_shared_executor(u, chain):
    now, got, own = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:], u.DRY_OWNER[2:].rjust(64, "0")
    assert len(now) == len(got) > 4000 and got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
def test_healthy_then_broken_counted_once_and_intent_pays_the_owner(u, env):
    env.put(1000 * E18, 1500 * E6)                                          # 2000 ドルの 0.8 = 1600 ≧ 1500
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["opportunities"] == 0 and r["fail_kind"] == {"no_opportunity": 1}, r
    assert r["due"][0]["hf"] == pytest.approx(1600 / 1500, abs=1e-4) and r["due"][0]["days"] == pytest.approx(235.6, abs=0.3)
    env.put(1000 * E18, 1700 * E6)
    r = u.step(st)                                                          # 共有の契約の番地がまだ無い：数えるだけ
    assert r["positive"] == 1 and "intents" not in r and r["candidates"][0]["route"] == 1, r
    want = 1700 * 1.065 * 0.99 - 1700 * 1.0005                              # 売った額 − 借りた額と手数料
    assert r["candidates"][0]["profit_raw"] / E6 == pytest.approx(want, abs=2.0)      # 差は、返す額に足した余裕の手数料
    ex = env.d("SharedExecutor", ("address",), (env.me,))
    u.RUNNER_CTX = {"executors": {u.CHAIN: ex}}
    st["open"] = {}
    r = u.step(st)
    (it,) = r["intents"]
    before = env.bal(env.cash, env.me)
    assert it["chain"] == u.CHAIN and env.tx({"to": ex, "data": it["data"]})["status"] == "0x1"
    assert env.bal(env.cash, env.me) - before == r["candidates"][0]["profit_raw"]
    assert env.bal(env.cash, ex) == env.bal(env.col, ex) == env.bal(env.col, env.me) == 0
    assert u.step(st)["broken_now"] == 0 and st["open"] == {}
    json.dumps(st)


@need_evm
def test_same_opportunity_is_not_counted_twice(u, env):
    env.put(1000 * E18, 1700 * E6)
    st = {}
    assert [u.step(st)["positive"] for _ in range(3)] == [1, 0, 0]


@need_evm
def test_min_profit_is_enforced(u, env):
    env.put(1000 * E18, 1700 * E6)
    ex, route = env.d("SharedExecutor", ("address",), (env.me,)), u.MARKETS["7"]["routes"][1]
    got, why = u.simulate("7", WHO, 1000 * E6, False, route)
    assert why == "NoProfit" and got > 40 * E6
    for low, ok in ((got + 1, "0x0"), (got, "0x1")):
        assert env.tx({"to": ex, "data": "0x" + u.run_data("7", WHO, 1000 * E6, False, route, low, ex).hex()})["status"] == ok


@need_evm
def test_loss_and_blocked_market_send_nothing(u, env, monkeypatch):
    env.put(1000 * E18, 1700 * E6)
    monkeypatch.setitem(u.MARKETS["7"], "routes", [u.MARKETS["7"]["routes"][0]])                 # 安くしか売れない → 返せない
    r = u.step({})
    assert r["positive"] == 0 and r["opportunities"] == 1 and set(r["fail_kind"]) <= {"sim_revert_protocol", "sim_negative"} and "intents" not in r, r
    env.t(env.silo, "block_()")                                                                  # 報酬の係が止める市場
    assert u.simulate("7", WHO, 1000 * E6, False, u.MARKETS["7"]["routes"][0])[0] is None


@need_evm
def test_same_token_position_needs_no_price_and_no_pool(u, env, monkeypatch):
    """担保と借金が同じ通貨の口座：値段の係が止まっていても清算でき、売らずに上乗せ分が残る（Sonic の 3 番の勝ち手と同じ形）。"""
    monkeypatch.setitem(u.PRICE, env.col, (env.od, 6, None))
    env.t(env.oc, "set(uint256)", 0)
    env.t(env.cash, "mint(address,uint256)", env.silo, 10 ** 10)
    env.t(env.silo, "putSame(address,uint256,uint256)", WHO, 1000 * E6, 801 * E6)
    ex = env.d("SharedExecutor", ("address",), (env.me,))
    u.RUNNER_CTX = {"executors": {u.CHAIN: ex}}
    r = u.step({})
    c = r["candidates"][0]
    assert r["positive"] == 1 and c["same"] is True and c["hf"] == pytest.approx(800 / 801, abs=1e-5) and c["profit_raw"] == pytest.approx(801 * E6 * (.065 - .0005), rel=.001), r
    before = env.bal(env.cash, env.me)
    assert env.tx({"to": ex, "data": r["intents"][0]["data"]})["status"] == "0x1" and env.bal(env.cash, env.me) - before == c["profit_raw"]


@need_evm
def test_other_silo_as_lender(u, env, monkeypatch):
    """Aave に現金が無い通貨（Sonic の USDC）は、別の silo から ERC-3156 で借りて同じ清算ができる。"""
    le = env.d("Mock3156")
    env.t(env.cash, "mint(address,uint256)", le, 10 ** 12)
    monkeypatch.setitem(u.LENDERS, "7", le)
    env.put(1000 * E18, 1700 * E6)
    ex = env.d("SharedExecutor", ("address",), (env.me,))
    u.RUNNER_CTX = {"executors": {u.CHAIN: ex}}
    r = u.step({})
    before = env.bal(env.cash, env.me)
    assert r["positive"] == 1 and env.tx({"to": ex, "data": r["intents"][0]["data"]})["status"] == "0x1" and env.bal(env.cash, env.me) - before == r["candidates"][0]["profit_raw"]


@need_evm
def test_profit_that_is_not_cash_is_swapped_out(u, env, monkeypatch):
    """借金が換金の表に無い通貨（stS）でも、残りを池で替えて、換金できる通貨だけが owner に残る。"""
    env.t(env.cash, "mint(address,uint256)", env.silo, 10 ** 10)
    env.t(env.col, "mint(address,uint256)", env.pool, 10 ** 24)
    monkeypatch.setitem(u.CASH_OUT, env.cash, (env.pool, env.col))
    env.t(env.silo, "putSame(address,uint256,uint256)", WHO, 1000 * E6, 801 * E6)
    ex = env.d("SharedExecutor", ("address",), (env.me,))
    u.RUNNER_CTX = {"executors": {u.CHAIN: ex}}
    r = u.step({})
    assert r["positive"] == 1 and r["candidates"][0]["net_usd"] == pytest.approx(801 * .0645 * 2 / 1.98, rel=.01), r
    before = env.bal(env.col, env.me)
    assert env.tx({"to": ex, "data": r["intents"][0]["data"]})["status"] == "0x1"
    assert env.bal(env.col, env.me) - before == r["candidates"][0]["profit_raw"] and env.bal(env.cash, env.me) == env.bal(env.cash, ex) == 0


@need_evm
def test_dead_price_feed_is_reported_not_guessed(u, env, monkeypatch):
    """値段の係が古い値を断る市場（Sonic の stS）：清算も通らない。健全度は None、機会にも数えない。"""
    env.put(1000 * E18, 1700 * E6)
    monkeypatch.setitem(u.PRICE, env.col, (env.od, 6, None))
    env.t(env.oc, "set(uint256)", 0)
    r = u.step({})
    assert r["dead_feed"] == ["7"] and r["broken_now"] == 0 and r["due"][0]["hf"] is None and r["errors"] == 0, r


def test_revert_names_are_unwrapped(u):
    inner = u.E_STEP + encode(["uint256", "bytes"], [1, bytes.fromhex("05357ce0")])
    e = u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (u.E_STEP + encode(["uint256", "bytes"], [0, inner])).hex()})
    assert u.revert_of(e) == ("reward_hook_blocks", None)
    assert u.revert_of(u.RpcError({"message": "execution reverted"})) == ("revert_no_data", None)


def test_run_data_shape(u, monkeypatch):
    """外側は貸し手だけを呼び、呼び返してよい相手も貸し手だけ。最後に hook への承認を 0 に戻す。"""
    k, m = next((k, m) for k, m in u.MARKETS.items() if m["routes"] and m["asset"] in u.CASH)
    monkeypatch.setattr(u, "LENDERS", {})
    d = u.run_data(k, WHO, 1000, False, m["routes"][0], 5)
    steps, profit, low, sweep = decode([u.STEP + "[]", "address", "uint256", "address[]"], d[4:])
    assert d[:4].hex() == "9a3adb86" and profit == m["asset"] and low == 5 and sweep[0] == m["coll"] and [s[:2] for s in steps] == [(u.AAVE.lower(), u.AAVE.lower())]
    to, asset, amt, params, _ = decode(["address", "address", "uint256", "bytes", "uint16"], steps[0][4][4:])
    inner = decode([u.STEP + "[]"], params)[0]
    assert (to, asset, amt) == (u.DRY_ADDR, m["asset"], 1000) and inner[1][0] == m["hook"] and inner[-1][4] == u.call("approve(address,uint256)", m["hook"], 0)


def test_back_scan_collects_borrowers_and_stops_at_the_floor(u, monkeypatch):
    k, m = next(iter(u.MARKETS.items()))
    asked = []

    def rpc(method, params, timeout=20):
        asked.append((int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)))
        return [{"topics": [u.T_TRANSFER, "0x" + "0" * 64, "0x" + WHO[2:].rjust(64, "0")], "address": m["debt_tok"], "blockNumber": "0x1"}]
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "FIRST_BLOCK", 1000)
    st = {"users": {x: [] for x in u.MARKETS}, "fwd": 200_000, "back": 100_000}
    u.scan(st, 200_000, {"errors": 0, "fail_kind": {}})
    assert asked == [(50_001, 100_000), (1000, 50_000)] and st["back"] == 999 and st["users"][k] == [WHO]

"""bots/fb_liq_starlay_astr・bots/fb_liq_sio2_astr のテスト。

前半はネットワークなし。後半は anvil に、Aave v2 型の貸し借りと v2 型の DEX のまね（contracts/test/Mocks.sol）と、共有の実行契約そのもの
（live/shared/Executor.sol）を置き、単位の step と calldata を流す（anvil・solc が無ければ飛ばす）。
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
from eth_abi import encode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
UNITS = ("fb_liq_starlay_astr", "fb_liq_sio2_astr")
E18 = 10 ** 18


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_unit", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(params=UNITS)
def u(request):
    return load(request.param)


def A(n):
    return "0x%040x" % n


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
    d = ROOT / "bots" / u.NAME
    src = (d / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN
    man = (d / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + u.NAME, "type:", "earner_evidence:", "chain: " + u.CHAIN, "exploration_only: false", "guarantor: atomic_revert"):
        assert key in man
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "まねた相手"):
        assert w in src[:4000]
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    assert u.CASH[0] == u.WNATIVE
    if u.CHAIN in ai_live.CASH:          # 送る係の表に astr が足されたら、利益の通貨がその中にあること
        assert set(u.CASH) <= {k.lower() for k in ai_live.CASH[u.CHAIN]}


def test_live_only_where_the_earner_keeps_enough():
    """SiO2 は相手の残りが 1 件 0.05 ドル未満なので live/ を付けない。"""
    from live import ai_live
    cfg = ai_live.load_yaml_flat(ROOT / "bots" / UNITS[0] / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == ["astr"]
    assert not (ROOT / "bots" / UNITS[1] / "live").exists()


def test_units_differ_only_in_config():
    a, b = ((ROOT / "bots" / n / "unit.py").read_text(encoding="utf-8").split("# ---------- ここから下は")[1] for n in UNITS)
    assert a == b


def test_seeds_are_whole_addresses(u):
    assert len(u.SEEDS) % 40 == 0 and len(u.SEEDS) >= 4000 and int(u.SEEDS, 16)


def test_min_profit(u):
    p = {"profit_raw": 1000, "profit_usd": 1.0, "gas_usd": 0.01}
    assert u.min_profit_for(p) == 500                                     # 見込みの半分
    assert u.min_profit_for({**p, "gas_usd": 0.5}) in (750, 751)           # ガス代の 1.5 倍
    assert u.min_profit_for({**p, "gas_usd": 2.0}) == 1000                 # 見込みは超えない


def test_executor_comes_from_runner(u):
    assert u.executor() is None
    u.RUNNER_CTX = {"executors": {u.CHAIN: A(0xABC)}}
    assert u.executor() == A(0xABC)


def test_step_survives_a_dead_relay(u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("Max retries exceeded")))
    r = u.step({})
    for k in ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind"):
        assert k in r
    assert r["errors"] == 1 and "intents" not in r


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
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


@pytest.fixture
def env(u, chain, monkeypatch):
    url, arts = chain
    me = _rpc(url, "eth_accounts", [])[0]

    def tx(d):
        r = _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": me, "gas": hex(12_000_000), **d}]))
        assert r["status"] == "0x1"
        return r

    def d(name, types=(), args=()):
        return tx({"data": "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex()})["contractAddress"].lower()

    def t(to, sig, *args):
        return tx({"to": to, "data": "0x" + u.call(sig, sig[sig.index("(") + 1:-1].split(",") if args else [], args).hex()})

    def bal(tok, who):
        return int(_rpc(url, "eth_call", [{"to": tok, "data": "0x" + u.call("balanceOf(address)", ["address"], [who]).hex()}, "latest"]), 16)

    w, usd, x = d("Token", ["uint8"], [18]), d("Token", ["uint8"], [6]), d("Token", ["uint8"], [18])        # WASTR・USDC・現金でない通貨
    pool, fac = d("LendingPool"), d("Factory")
    router = d("Router", ["address"], [fac])
    # 値段：WASTR 0.004 ドル・USDC 1 ドル・X 2 ドル
    for tok, px in ((w, 400_000), (usd, 10 ** 8), (x, 2 * 10 ** 8)):
        t(pool, "add(address,uint256,uint256,uint256)", tok, px, 8000, 10500)
    for a, b, na, nb in ((w, usd, 25_000_000 * E18, 100_000 * 10 ** 6), (x, usd, 50_000 * E18, 100_000 * 10 ** 6)):
        t(fac, "create(address,address)", a, b)
        pair = "0x" + _rpc(url, "eth_call", [{"to": fac, "data": "0x" + u.call("getPair(address,address)", ["address", "address"], [a, b]).hex()}, "latest"])[-40:]
        t(a, "mint(address,uint256)", pair, na)
        t(b, "mint(address,uint256)", pair, nb)
        t(pair, "sync()")
    for k, v in (("RELAY", url), ("POOL", pool), ("MULTICALL3", d("Multi")), ("V2", ((fac, router, 3000),)), ("WNATIVE", w), ("CASH", (w, usd)), ("MIDS", (w, usd)),
                 ("SEEDS", A(0xB1)[2:])):
        monkeypatch.setattr(u, k, v)
    st = {}
    u.load_market(st, time.time())
    for tok, n in ((w, 10 ** 7 * E18), (usd, 50_000 * 10 ** 6), (x, 50_000 * E18)):
        t(tok, "mint(address,uint256)", st["reserves"][tok]["a"], n)
    return {"u": u, "url": url, "d": d, "t": t, "bal": bal, "me": me, "w": w, "usd": usd, "x": x, "pool": pool}


@need_evm
def test_embedded_runtime_is_the_shared_executor(u, chain):
    now, got = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    assert len(now) == len(got) > 4000
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


def open_position(env, coll, ca, debt, da):
    env["t"](env["pool"], "open(address,address,uint256,address,uint256)", A(0xB1), coll, ca, debt, da)


CASES = [("w", 500_000 * E18, "usd", 1_000 * 10 ** 6, 240_000),              # 担保 WASTR・借金 USDC（利益は USDC のまま）
         ("usd", 1_300 * 10 ** 6, "x", 500 * E18, 90_000_000),               # 担保 USDC・借金 X（利益を現金に替える）
         ("usd", 1_300 * 10 ** 6, "usd", 1_050 * 10 ** 6, 10 ** 8)]          # 同じ通貨（換金なし）


@need_evm
@pytest.mark.parametrize("c,ca,d,da,shock", CASES)
def test_step_finds_and_the_owner_gets_what_was_promised(env, c, ca, d, da, shock):
    """健全な間は何もしない → 値段が下がって割れる → 依頼が出る → 本物の契約で送ると、試算の額が owner に届き、契約には何も残らない。"""
    u = env["u"]
    open_position(env, env[c], ca, env[d], da)
    st = {}
    if c != d:
        r = u.step(st)
        assert r["opportunities"] == 0 and r["errors"] == 0 and r["nearest"][0]["user"] == A(0xB1), r
        env["t"](env["pool"], "setPrice(address,uint256)", env[c], shock)
    ex = env["d"]("SharedExecutor", ["address"], [env["me"]])
    u.RUNNER_CTX = {"executors": {u.CHAIN: ex}}
    r = u.step(st)
    assert r["sim_positive_step"] == r["opportunities"] == 1 and len(r["intents"]) == 1 and r["errors"] == 0, r
    assert r["candidate"]["net_usd"] > 5
    cash = env[d] if d != "x" else None
    before = {t: env["bal"](env[t], env["me"]) for t in ("w", "usd", "x")}
    got = _receipt(env["url"], _rpc(env["url"], "eth_sendTransaction", [{"from": env["me"], "to": ex, "gas": hex(6_000_000), "data": r["intents"][0]["data"]}]))
    assert got["status"] == "0x1"
    gain = {t: env["bal"](env[t], env["me"]) - before[t] for t in before}
    if cash:
        assert abs(gain["usd"] / 10 ** 6 - r["candidate"]["profit_usd"]) < 0.01 and gain["x"] == 0
    else:
        assert gain["x"] == 0 and (gain["w"] > 0 or gain["usd"] > 0)          # X は残らない
    assert all(env["bal"](env[t], ex) == 0 for t in before)
    # 半分しか返せないので、まだ割れていれば次の回も同じ人を 1 回として数える
    assert u.step(st)["sim_positive_step"] in (0, 1)


@need_evm
def test_min_profit_reverts_everything(env):
    u = env["u"]
    open_position(env, env["w"], 500_000 * E18, env["usd"], 1_000 * 10 ** 6)
    env["t"](env["pool"], "setPrice(address,uint256)", env["w"], 240_000)
    st, now = {}, time.time()
    u.load_market(st, now)
    px, cash, unit, nat = u.load_prices(st)
    p, _, _ = u.best_of(st, px, cash, unit, nat, 10 ** 9, A(0xB1), now, now + 60)
    ex = env["d"]("SharedExecutor", ["address"], [env["me"]])
    ask = lambda m, who: _rpc(env["url"], "eth_call", [{"from": who, "to": ex, "data": "0x" + u.run_data(p, m, ex).hex()}, "latest"])  # noqa: E731
    assert ask(p["profit_raw"], env["me"]) == "0x"
    for m, who in ((p["profit_raw"] + 1, env["me"]), (1, A(0x1234))):        # 1 足りない・owner でない → 取り消し
        with pytest.raises(RuntimeError):
            ask(m, who)
    # いまの値段で割れていない口座は、プロトコルが断る
    env["t"](env["pool"], "setPrice(address,uint256)", env["w"], 400_000)
    got, why, txt = u.simulate(p)
    assert got is None and why == "sim_revert_protocol" and txt.endswith("42")


@need_evm
def test_no_cash_in_the_pool_and_paused_send_nothing(env):
    u = env["u"]
    open_position(env, env["w"], 500_000 * E18, env["usd"], 1_000 * 10 ** 6)
    env["t"](env["pool"], "setPrice(address,uint256)", env["w"], 240_000)
    st = {}
    u.load_market(st, time.time())
    a = st["reserves"][env["w"]]["a"]
    env["t"](env["w"], "burn(address,uint256)", a, env["bal"](env["w"], a))      # 担保の現金が 0（Starlay の WBTC・WETH と同じ）
    r = u.step({})
    assert r["unhealthy"] == 1 and r["opportunities"] == 0 and r["fail_kind"].get("no_opportunity") == 1 and r["errors"] == 0, r
    env["t"](env["pool"], "setPaused(bool)", True)
    assert u.step({})["fail_kind"].get("market_paused") == 1

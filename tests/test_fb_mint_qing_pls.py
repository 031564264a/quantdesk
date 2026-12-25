"""bots/fb_mint_qing_pls のテスト。前半はネットワークなし。後半は anvil に池・売り場・工場のまね（contracts/test/Mocks.sol）と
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
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
NAME = "fb_mint_qing_pls"
E18 = 10 ** 18
GWEI = 10 ** 9


@pytest.fixture
def u():
    spec = importlib.util.spec_from_file_location(NAME + "_unit", ROOT / "bots" / NAME / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def A(n):
    return "0x%040x" % n


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        for n in (name, name + ".exe"):
            if (d / n).exists():
                return str(d / n)
    return shutil.which(name)


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


def test_gate_and_manifest(u):
    from agents_ds.builder import check_code
    from live import ai_live
    d = ROOT / "bots" / NAME
    src = (d / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert u.NAME == NAME and u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.RELAY == "http://127.0.0.1:8545/paper/pls"
    man = (d / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + NAME, "type:", "earner_evidence:", "chain: pls", "exploration_only: false", "guarantor: atomic_revert"):
        assert key in man
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり", "まねた相手"):
        assert w in src[:6000]
    cfg = ai_live.load_yaml_flat(d / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == ["pls"]
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    assert u.WPLS in {k.lower() for k in ai_live.CASH["pls"]} and "pls" in ai_live.NATIVE_CG
    assert u.OWN_LAU == ""                                       # 空の間は QING の依頼を出さない


def test_tables(u):
    assert len(u.QING) == 4 and set(u.FLASH_PAIRS) <= set(u.POOLS) and u.USD_PAIR in u.POOLS and len(u.POOLS) > 3000
    for x in (*u.POOLS, *u.QING, *u.REACT_DOORS, *u.AFF_DOORS, *(t for v in u.POOLS.values() for t in v)):
        assert len(x) == 42 and x == x.lower()
    assert all(int(a, 16) < int(b, 16) for a, b in u.POOLS.values())      # v2 の池の並び
    for t in u.QING:
        assert any(t in v for v in u.POOLS.values())


def test_quote_round_trip(u):
    assert u.go(0, 5, 5) == 0 and u.back(5, 10, 5) is None
    for out in (1, 7, 10 ** 15, 3 * E18):
        x = u.back(out, 400 * E18, 50 * E18)
        assert u.go(x, 400 * E18, 50 * E18) >= out
        assert u.go(x - x // 1000 - 1, 400 * E18, 50 * E18) <= out


def test_plan_stops_at_margin(u):
    """売り場 1 枚 ＝ 1 Q（1 Q ＝ 約 10 WPLS）、池では 1 枚 100 WPLS から下がる。差が無くなる所で止まり、差が無ければ案は無い。"""
    t, q = A(5), A(7)
    pools = {"a": (t, u.WPLS, 100 * E18, 10_000 * E18), "b": (q, u.WPLS, 10 ** 6 * E18, 10 ** 7 * E18)}
    door = {"t": t, "kind": "react", "stock": 2 * E18, "room": 1000, "rates": {q: E18}}
    b = u.plan(pools, u.index(pools), door, set(), 0)
    assert b["n"] == 152 and b["mints"] == 150                     # 発行の上限 150 ＋ 在庫 2 で止まる
    door["room"] = 20
    assert u.plan(pools, u.index(pools), door, set(), 0)["n"] in (16, 22)
    big = {**door, "rates": {q: 9 * E18}}                           # 定価 90 WPLS：数枚で差が無くなる
    b = u.plan(pools, u.index(pools), big, set(), 0)
    assert 3 <= b["n"] <= 8 and b["gross"] > 0
    assert u.plan(pools, u.index(pools), {**door, "rates": {q: 11 * E18}}, set(), 0) is None
    assert u.plan(pools, u.index(pools), door, {"a"}, 0) is None    # 使わないと決めた池
    b = u.plan(pools, u.index(pools), door, set(), 10 ** 16)          # ガスが高ければ発行はせず、在庫の 2 枚だけ。純益はマイナス（_step が試算の前に落とす）
    assert b["mints"] == 0 and b["net"] < 0


def test_min_profit_floor(u):
    assert u.min_profit_floor(1000, 100) == 500 and u.min_profit_floor(1000, 600) == 901 and u.min_profit_floor(1000, 5000) == 1000


def test_errors_are_counted(u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.exceptions.ConnectionError("Max retries exceeded")))
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and "intents" not in r


def test_race_marks(u, monkeypatch):
    t = next(iter(u.QING))
    lg = [{"transactionHash": "0xaa", "address": t, "blockNumber": hex(100)}] * 5 + [{"transactionHash": "0xbb", "address": t, "blockNumber": hex(101)}] * 2
    monkeypatch.setattr(u, "rpc", lambda m, p, **k: [x for x in lg if x["address"] in p[0]["address"]])
    s, res = {"fwd": 90, "episodes": {t: {"block": 95}}}, {"fail_kind": {}, "errors": 0}
    u.watch_mints(s, res, 110)
    assert s["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and s["fwd"] == 109      # 2 枚だけの取引は数えない


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=20).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


@pytest.fixture(scope="module")
def chain():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    arts = solc_json(ROOT / "bots" / NAME / "contracts" / "test" / "Mocks.sol")
    arts["SharedExecutor"] = solc_json(ROOT / "live" / "shared" / "Executor.sol")["SharedExecutor"]
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent", "--gas-limit", "60000000"])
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
    """定価 0.07 PAY（1 PAY ＝ 約 1,000 WPLS）の QING と、AFFECTION 1 枚（約 30 WPLS）の売り場。どちらも池では 1 枚 約 1,000 WPLS。"""
    url, arts = chain
    me = _rpc(url, "eth_accounts", [])[0]

    def tx(d):
        h = _rpc(url, "eth_sendTransaction", [{"from": me, "gas": hex(40_000_000), **d}])
        for _ in range(200):
            r = _rpc(url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.02)
        raise TimeoutError

    def d(name, types=(), args=()):
        r = tx({"data": "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex()})
        assert r["status"] == "0x1"
        return r["contractAddress"].lower()

    def t(to, sig, *args):
        ty = [x for x in sig[sig.index("(") + 1:-1].split(",") if x]
        r = tx({"to": to, "data": "0x" + (u.sel(sig) + encode(ty, list(args))).hex()})
        assert r["status"] == "0x1", sig

    def rd(to, sig, out, *args):
        ty = [x for x in sig[sig.index("(") + 1:-1].split(",") if x]
        return decode([out], bytes.fromhex(_rpc(url, "eth_call", [{"to": to, "data": "0x" + (u.sel(sig) + encode(ty, list(args))).hex()}, "latest"])[2:]))[0]

    w, aff, pay, mid, dai = [d("Token") for _ in range(5)]
    tax = d("TaxToken")
    reactor, fac = d("Reactor"), d("Factory")
    q, c = d("Door", ["uint256", "address"], [5000, A(1)]), d("Door", ["uint256", "address"], [5000, reactor])
    t(q, "setRate(address,uint256)", pay, 7 * 10 ** 16)
    t(c, "setRate(address,uint256)", aff, E18)
    pools = {}
    for a, qa, b, qb in ((w, 3 * 10 ** 7, dai, 150), (w, 10 ** 6, pay, 1000), (w, 3 * 10 ** 6, aff, 10 ** 5), (q, 100, w, 10 ** 5), (q, 100, mid, 5000), (mid, 10 ** 6, w, 2 * 10 ** 7), (c, 100, w, 10 ** 5)):
        a, qa, b, qb = (a, qa, b, qb) if int(a, 16) < int(b, 16) else (b, qb, a, qa)
        p = d("Pair", ["address", "address"], [a, b])
        for x, n in ((a, qa), (b, qb)):
            t(x, "mint(address,uint256)", p, n * E18)
        t(p, "sync()")
        pools[p] = (a, b)
    ps = list(pools)
    for a, b in (("RELAY", url), ("WPLS", w), ("AFF", aff), ("FACTORY", fac), ("REACTOR", reactor), ("MULTICALL", d("Multi")), ("USD_PAIR", ps[0]), ("FLASH_PAIRS", (ps[0],)),
                 ("QING", {q: [pay]}), ("REACT_DOORS", [c]), ("AFF_DOORS", [c]), ("POOLS", pools), ("MIN_LOOK_PLS", 100), ("MINT_OK", True)):
        monkeypatch.setattr(u, a, b)
    u.RUNNER_CTX = {"executors": {}}
    return {"u": u, "url": url, "d": d, "t": t, "tx": tx, "me": me, "w": w, "aff": aff, "pay": pay, "mid": mid, "tax": tax, "q": q, "c": c, "pools": pools, "fac": fac, "rd": rd,
            "bal": lambda tok, a: rd(tok, "balanceOf(address)", "uint256", a)}


@need_evm
def test_runtime_matches_source(u, chain):
    """RUNTIME は、共有の実行契約を owner ＝ DRY_OWNER で置いた時の実行コード"""
    url, arts = chain
    me = _rpc(url, "eth_accounts", [])[0]
    h = _rpc(url, "eth_sendTransaction", [{"from": me, "gas": hex(5_000_000), "data": "0x" + arts["SharedExecutor"]["bin"] + encode(["address"], [u.DRY_OWNER]).hex()}])
    time.sleep(0.2)
    a = _rpc(url, "eth_getTransactionReceipt", [h])["contractAddress"]
    cut = lambda c: c[:-106]                                        # 末尾 53 バイトはコンパイルした場所で変わる付帯情報  # noqa: E731
    assert cut(_rpc(url, "eth_getCode", [a, "latest"])) == cut(u.RUNTIME) and len(u.RUNTIME) > 10_000


@need_evm
def test_step_finds_both_and_gates_intents(env):
    u, st = env["u"], {}
    r = u.step(st)
    rows = {x["t"]: x for x in r["candidates"]}
    assert r["errors"] == 0 and r["positive"] == 2 == r["sim_positive_now"], r
    for t, kind in ((env["q"], "join"), (env["c"], "react")):
        x = rows[t]
        assert x["result"] == "sim_ok" and x["kind"] == kind and x["mints"] == x["n"] > 50
        assert x["profit_pls"] >= 0.98 * x["expect_pls"] > 30_000
    assert "intents" not in r and r["needs_lau"] == 1 and r["no_executor"] == 1
    assert u.step(st)["positive"] == 0                              # 同じ差は 1 回だけ数える


def deploy(env):
    return env["d"]("SharedExecutor", ["address"], [env["me"]])


@need_evm
def test_real_send_react(env):
    """依頼の calldata をそのまま流す：WPLS だけが増え、ほかのコインも契約の残高も残らない。取った後は差が無い。"""
    u, me, st = env["u"], env["me"], {}
    ex = deploy(env)
    u.RUNNER_CTX = {"executors": {"pls": ex}}
    r = u.step(st)
    assert len(r["intents"]) == 1                                   # QING の分は出さない
    want = next(x for x in r["candidates"] if x["t"] == env["c"])["profit_pls"]
    rc = env["tx"]({"to": ex, "data": r["intents"][0]["data"]})
    assert rc["status"] == "0x1"
    assert abs(env["bal"](env["w"], me) / E18 - want) <= 1
    for tok in (env["aff"], env["c"], env["pay"], env["q"], env["mid"]):
        assert env["bal"](tok, me) == 0 == env["bal"](tok, ex)
    assert env["bal"](env["w"], ex) == 0
    assert env["tx"]({"to": ex, "data": r["intents"][0]["data"]})["status"] == "0x0"      # 2 回目は取り消し（失うのはガスだけ）


def test_mint_is_held_by_default(u):
    assert u.MINT_OK is False


@need_evm
def test_no_mint_intent_until_confirmed(env, monkeypatch):
    """発行の口を確かめるまでは、共有の契約があっても発行を含む依頼を出さない。試算と成績は続ける。"""
    u = env["u"]
    u.RUNNER_CTX = {"executors": {"pls": deploy(env)}}
    monkeypatch.setattr(u, "MINT_OK", False)
    r = u.step({})
    assert "intents" not in r and r["mint_unconfirmed"] == 1 and r["positive"] == 2


@need_evm
def test_real_send_join_with_own_lau(env, monkeypatch):
    """利用者トークンを先に作ってあれば、QING の依頼も出て通る。ほかの人の利用者トークンでは取り消し。"""
    u, me = env["u"], env["me"]
    ex = deploy(env)
    u.RUNNER_CTX = {"executors": {"pls": ex}}
    lau = env["rd"](env["fac"], "New(string,string)", "address", "qd", "qd").lower()
    env["t"](env["fac"], "New(string,string)", "qd", "qd")
    env["t"](lau, "Username(string)", "qd")
    monkeypatch.setattr(u, "OWN_LAU", lau)
    monkeypatch.setattr(u, "DRY_OWNER", me)                         # 試算も自分の番地から（RUNTIME の owner を合わせる）
    monkeypatch.setattr(u, "RUNTIME", _rpc(env["url"], "eth_getCode", [ex, "latest"]))
    r = u.step({})
    x = [i for i in r["intents"] if i["why"].startswith(env["q"][:10])]
    assert len(x) == 1 and "needs_lau" not in r
    assert env["tx"]({"to": ex, "data": x[0]["data"]})["status"] == "0x1"
    assert env["bal"](env["w"], me) > 30_000 * E18
    for tok in (env["pay"], env["q"], env["mid"]):
        assert env["bal"](tok, me) == 0 == env["bal"](tok, ex)


@need_evm
def test_tax_pool_is_banned_and_replanned(env):
    """売れない（送ると減る）コインを通る、見かけのよい池は 1 回で外し、別の道で組み直す。"""
    u, w, q, tax = env["u"], env["w"], env["q"], env["tax"]
    for a, qa, b, qb in ((q, 100, tax, 10 ** 5), (tax, 10 ** 6, w, 10 ** 8)):
        a, qa, b, qb = (a, qa, b, qb) if int(a, 16) < int(b, 16) else (b, qb, a, qa)
        p = env["d"]("Pair", ["address", "address"], [a, b])
        for x, n in ((a, qa), (b, qb)):
            env["t"](x, "mint(address,uint256)", p, n * E18)
        env["t"](p, "sync()")
        env["pools"][p] = (a, b)
    st = {}
    r = u.step(st)
    assert r["banned"] >= 1 and all(tax in env["pools"][p] for p in st["ban"])
    assert next(x for x in r["candidates"] if x["t"] == q)["result"] == "sim_ok"


def test_batched_answers_stay_under_100kb(monkeypatch):
    """池の答え（3 語）をまとめた返事が、返事の大きさを 100,000 バイトまでにしているノードでも通る大きさ（12-25：900 個ずつでは 201,664 バイトで断られた）。"""
    import importlib.util
    from pathlib import Path

    from eth_abi import decode, encode
    p = Path(__file__).resolve().parents[1] / "bots" / "fb_mint_qing_pls" / "unit.py"
    spec = importlib.util.spec_from_file_location("qing_size", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    sizes = []

    def rpc(method, params, timeout=20):
        n = len(decode(["bool", "(address,bytes)[]"], bytes.fromhex(params[0]["data"][10:]))[1])
        raw = encode(["(bool,bytes)[]"], [[(True, bytes(96))] * n])
        sizes.append(len(raw))
        return "0x" + raw.hex()

    monkeypatch.setattr(m, "rpc", rpc)
    assert len(m.multicall([("0x" + "11" * 20, m.S_RES)] * 3919)) == 3919
    assert max(sizes) <= 100_000 and len(sizes) == 10

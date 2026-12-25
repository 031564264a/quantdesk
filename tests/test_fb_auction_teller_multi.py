"""fb_auction_teller_multi（Teller v2 の期限切れの担保の競り）のテスト。前半はネットワークなし。後半は anvil にまねの契約を置き、共有の実行契約そのもので流す。"""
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
NAME = "fb_auction_teller_multi"
E18 = 10 ** 18


@pytest.fixture
def u():
    spec = importlib.util.spec_from_file_location(NAME + "_unit", ROOT / "bots" / NAME / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


ANVIL, SOLC = tool("anvil"), tool("solc")


# ---------- ネットワークなし ----------

def test_gate_and_manifest(u):
    from agents_ds.builder import check_code
    d = ROOT / "bots" / NAME
    src = (d / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == [] and u.INTERVAL_SEC >= 30 and u.RELAY == "http://127.0.0.1:8545/paper/"
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり：いいえ", "正直な限界") + u.MODELS:
        assert w in src[:5000]
    man = (d / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + NAME, "chain: multi", "exploration_only: false", "guarantor: atomic_revert", "earner_evidence:", "Account not registered"):
        assert key in man
    assert not (d / "live").exists()          # 登録簿で断られる間は、本番の形を付けない


def test_profit_tokens_are_cash(u):
    from live import ai_live
    for ch, c in u.CHAINS.items():
        cash = {k.lower() for k in ai_live.CASH[ch]}
        assert c["weth"] in cash and set(c["usd"]) <= cash
        assert all(a == a.lower() and len(a) == 42 for a in (c["teller"], c["cm"], c["v2"], c["eth_pool"], *c["hubs"]))


def test_auction_price_matches_the_pool(u):
    """12-25 に base のプール（元本 100 万）から読んだ 13 点と、過去の勝者 3 件の値。"""
    for h, v in ((0.1, 7603900), (1, 7279900), (3, 6559900), (12, 3319900), (18, 1159900), (20, 439900), (22, -280100), (24, -1000000)):
        assert abs(u.diff_at(10 ** 6, int(h * 3600)) - v) <= 200
    assert abs(u.diff_at(253112656, round(18.003 * 3600)) - 293306945) < 60_000
    assert u.diff_at(5, 90_000) == -5


def test_opens_after(u):
    assert u.opens_after(100 * 10 ** 6, 100 * 10 ** 6) == 76_400          # 売値 ＝ 元本 → 払いが元本になる時
    assert u.opens_after(100, 0) is None and u.opens_after(0, 5) is None
    assert u.opens_after(100, 10 ** 6) == 0
    s = u.opens_after(10 ** 9, 3 * 10 ** 9)
    assert abs(10 ** 9 + u.diff_at(10 ** 9, s) - 3 * 10 ** 9) < 10 ** 6


def test_v2_math(u):
    out = u.v2_out(1000, 10 ** 6, 2 * 10 ** 6)
    assert 0 < u.v2_in(out, 10 ** 6, 2 * 10 ** 6) <= 1001
    assert u.v2_in(10, 5, 10) == 0 and u.v2_out(5, 0, 5) == 0


def test_reasons(u):
    s = lambda w: u.E_STR + encode(["string"], [w])  # noqa: E731
    wrap = lambda i, d: u.E_STEP + encode(["uint256", "bytes"], [i, d])  # noqa: E731
    err = lambda d: u.RpcError({"message": "execution reverted", "data": "0x" + d.hex()})  # noqa: E731
    assert u.classify_revert(err(wrap(0, wrap(2, s("Account not registered"))))) == ("caller_not_registered", "Account not registered")
    assert u.classify_revert(err(wrap(0, wrap(1, s("Liquidations paused")))))[0] == "paused" and u.classify_revert(err(wrap(0, s("P"))))[0] == "paused"
    assert u.classify_revert(err(wrap(0, s("TAD")))) == ("sim_revert_protocol", "TAD")
    assert u.classify_revert(err(wrap(0, wrap(3, b"")))) == ("sim_revert_route", "0.3:0x")
    assert u.classify_revert(ConnectionError("Max retries exceeded"))[0] == "rpc_denied"


def test_dead_relay(u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("Max retries exceeded")))
    r = u.step({})
    assert r["errors"] == 3 and "intents" not in r and r["positive"] == 0


# ---------- anvil ----------

def compiled(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=15).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


@pytest.fixture(scope="module")
def node():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    arts = compiled(ROOT / "bots" / NAME / "contracts" / "test" / "Mocks.sol")
    arts["SharedExecutor"] = compiled(ROOT / "live" / "shared" / "Executor.sol")["SharedExecutor"]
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
def env(u, node, monkeypatch):
    """元本 1,000 USDC・担保 1,000 GEM（1 GEM ＝ 2 USDC）。GEM/WETH の v2 の組と、WETH/USDC の v3 の池。ETH は 2,000 ドル。"""
    url, arts = node
    me = _rpc(url, "eth_accounts", [])[0]

    def tx(d):
        h = _rpc(url, "eth_sendTransaction", [{"from": me, "gas": hex(12_000_000), **d}])
        for _ in range(200):
            r = _rpc(url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.03)

    def t(to, sig, *a):
        r = tx({"to": to, "data": "0x" + u.cd(sig, *a).hex()})
        assert r["status"] == "0x1", sig
        return r

    new = lambda n, args=b"": tx({"data": "0x" + arts[n]["bin"] + args.hex()})["contractAddress"].lower()  # noqa: E731
    bal = lambda tok, who: int(_rpc(url, "eth_call", [{"to": tok, "data": "0x" + u.cd("balanceOf(address)", who).hex()}, "latest"]), 16)  # noqa: E731
    _rpc(url, "anvil_setCode", [u.MULTICALL3, "0x" + arts["Multicall"]["bin-runtime"]])
    weth, usdc, gem = new("Token"), new("Token"), new("Token")
    fac, pair, p3, teller = new("Factory"), new("Pair"), new("Pool3"), new("Teller")
    t(pair, "init(address,address)", gem, weth)
    t(gem, "mint(address,uint256)", pair, 10 ** 6 * E18)
    t(weth, "mint(address,uint256)", pair, 1000 * E18)                      # 1 GEM ＝ 0.001 ETH ＝ 2 ドル
    t(pair, "sync()")
    z = int(weth, 16) < int(usdc, 16)
    raw = 2000 * 10 ** 6 / E18 if z else E18 / (2000 * 10 ** 6)
    n, d = (2000 * 10 ** 6, E18) if z else (E18, 2000 * 10 ** 6)
    t(p3, "init(address,address,uint256,uint256,uint160)", weth, usdc, n, d, int(raw ** 0.5 * 2 ** 96))
    t(weth, "mint(address,uint256)", p3, 1000 * E18)
    t(usdc, "mint(address,uint256)", p3, 2 * 10 ** 12)
    t(fac, "set(address,address,uint24,address)", gem, weth, 0, pair)
    t(fac, "set(address,address,uint24,address)", weth, usdc, 500, p3)
    ex = new("SharedExecutor", encode(["address"], [me]))
    cfg = {"teller": teller, "cm": teller, "weth": weth, "usd": {usdc: 6}, "hubs": (), "v2": fac, "v3": ((fac, u.UNI3, (500,)),), "eth_pool": p3, "min_usd": 0.1, "l1_usd": 0.0}
    monkeypatch.setattr(u, "CHAINS", {"base": cfg})
    monkeypatch.setattr(u, "rpc", lambda c, m, p, timeout=20: _call(u, url, m, p))

    def loan(hours_ago, strict=False, pt=usdc, p=10 ** 9, ct=gem, ca=1000 * E18, state=3):
        lp = new("LoanPool")
        t(lp, "init(address,bool)", teller, strict)
        now = int(_rpc(url, "eth_getBlockByNumber", ["latest", False])["timestamp"], 16)
        i = int(_rpc(url, "eth_call", [{"to": teller, "data": "0x" + u.cd("bidId()").hex()}, "latest"]), 16)
        t(teller, "add(address,address,uint256,uint32,uint8,address,uint256)", lp, pt, p, now - int(hours_ago * 3600), state, ct, ca)
        t(ct, "mint(address,uint256)", teller, ca)
        return i, lp

    return {"u": u, "url": url, "t": t, "tx": tx, "bal": bal, "me": me, "ex": ex, "usdc": usdc, "gem": gem, "weth": weth, "teller": teller, "pair": pair, "loan": loan, "new": new, "fac": fac}


def _call(u, url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=15).json()
    if "error" in j:
        raise u.RpcError(j["error"])
    return j["result"]


def run(e, state=None):
    state = {} if state is None else state
    r = e["u"].step(state)
    assert r["errors"] == 0, r
    return r, state


def test_runtime_is_the_shared_executor(u, node):
    want = node[1]["SharedExecutor"]["bin-runtime"]
    got = u.RUNTIME[2:].replace(u.DRY_OWNER[2:], "0" * 40)
    cut = lambda x: x[:x.rindex("a2646970667358")]  # noqa: E731  末尾はソースの改行などで変わる印（動きには関係しない）
    assert cut(got) == cut(want) and u.direct_code() != u.RUNTIME and u.DRY_OWNER[2:] not in u.direct_code()


def test_takes_when_the_price_has_fallen_and_the_intent_really_pays(env):
    """登録の要らないプール：20 時間後（払い 約 1,440 USDC、売値 約 1,990）に依頼を出し、共有の契約で実際に流すと USDC が owner に残る。"""
    e, u = env, env["u"]
    i, lp = e["loan"](20)
    u.RUNNER_CTX = {"executors": {"base": e["ex"]}}
    r, st = run(e)
    c = r["chains"]["base"]["candidates"][0]
    assert c["id"] == i and c["result"] == "sim_ok" and r["positive"] == 1 and 500 < c["gross_usd"] < 560
    r2, _ = run(e, st)
    assert r2["positive"] == 0 and r2["opportunities"] == 0            # 同じ貸し付けは 1 回だけ数える
    b0 = e["bal"](e["usdc"], e["me"])
    rc = e["tx"]({"to": e["ex"], "data": r["intents"][0]["data"]})
    got = e["bal"](e["usdc"], e["me"]) - b0
    assert rc["status"] == "0x1" and abs(got / 1e6 - c["gross_usd"]) < 1
    assert all(e["bal"](x, e["ex"]) == 0 for x in (e["usdc"], e["gem"], e["weth"]))
    r3, _ = run(e, st)
    assert r3["chains"]["base"]["race_cum"]["won_race"] == 1


def test_too_early_is_not_counted(env):
    e = env
    e["loan"](10)                       # 払い 約 5,040 USDC ＞ 売値
    r, _ = run(e)
    assert r["positive"] == 0 and r["opportunities"] == 0 and "intents" not in r


def test_unregistered_caller_is_never_counted_or_sent(env):
    """登録簿のあるプール：黒字でも、プラス・機会・依頼は 0。登録があれば残った額だけを別の欄に書く。"""
    e, u = env, env["u"]
    _, lp = e["loan"](20, strict=True)
    u.RUNNER_CTX = {"executors": {"base": e["ex"]}}
    r, st = run(e)
    c = r["chains"]["base"]["candidates"][0]
    assert c["kind"] == "caller_not_registered" and 500 < c["if_registered_usd"] < 560
    assert r["positive"] == r["opportunities"] == r["sim_positive_step"] == 0 and r["est_net_usd"] == 0 and "intents" not in r
    assert r["fail_kind"] == {"caller_not_registered": 1}
    e["t"](lp, "register(address)", u.DRY_ADDR)
    assert run(e, st)[0]["positive"] == 1


def test_paused_and_dust(env):
    e = env
    _, lp = e["loan"](20)
    e["t"](lp, "setPaused(bool)", True)
    r, _ = run(e)
    assert r["fail_kind"] == {"protocol_paused": 1} and r["chains"]["base"]["paused"] == 1 and "intents" not in r
    e["t"](lp, "setPaused(bool)", False)
    i, _ = e["loan"](30, p=1000, ca=E18 // 1000)       # 担保 0.002 ドル。払いは 0
    st = {}
    run(e, st)
    x = st["base"]["loans"][str(i)]
    assert x["dust"] == 1 and x["park"] > time.time()
    r, _ = run(e, st)
    assert r["chains"]["base"]["parked"] == 1


def test_principal_that_is_not_cash(env):
    """元本が GEM・担保が USDC：GEM を先に受け取り、もらった USDC を WETH に替えて返す。利益は WETH。"""
    e, u = env, env["u"]
    i, _ = e["loan"](21.5, pt=e["gem"], p=1000 * E18, ct=e["usdc"], ca=4000 * 10 ** 6)
    u.RUNNER_CTX = {"executors": {"base": e["ex"]}}
    r, _ = run(e)
    c = next(x for x in r["chains"]["base"]["candidates"] if x["id"] == i)
    assert c["result"] == "sim_ok" and c["in"] == e["weth"] and c["gross_usd"] > 1500
    b0 = e["bal"](e["weth"], e["me"])
    d = next(x["data"] for x in r["intents"] if f"{i} 番" in x["why"])
    assert e["tx"]({"to": e["ex"], "data": d})["status"] == "0x1" and e["bal"](e["weth"], e["me"]) > b0


def test_race_kinds_and_rehearsal(env):
    e = env
    i, _ = e["loan"](-48)                               # 期限は 2 日後
    r, st = run(e)
    reh = st["base"]["loans"][str(i)]["reh"]
    near = r["chains"]["base"]["nearest"][0]
    assert near["id"] == i and reh["result"] == "sim_ok" and 1.9e9 < reh["value"] < 2e9
    due = st["base"]["loans"][str(i)]["due"]
    assert abs((reh["opens_at"] - due) - e["u"].opens_after(10 ** 9, reh["value"])) <= 1 and "intents" not in r
    # 期限切れの後に他人が取った：値打ちを見ていたので lost_race
    e["t"](e["teller"], "setDue(uint256,uint32)", i, due - 60 * 3600)
    x = st["base"]["loans"][str(i)]
    x.update({"seen_default": 1, "seen_value": 1})
    e["t"](e["teller"], "setState(uint256,uint8)", i, 6)
    r, _ = run(e, st)
    assert r["chains"]["base"]["race_cum"]["lost_race"] == 1 and str(i) not in st["base"]["loans"]


def test_reads_old_and_new_loans(env, monkeypatch):
    e, u = env, env["u"]
    monkeypatch.setattr(u, "NEW_PER_RUN", 3)
    base = [e["loan"](5)[0] for _ in range(5)]
    st = {}
    st["base"] = {}
    for _ in range(40):
        u.scan_loans("base", st["base"])
        if st["base"]["lo"] == 0:
            break
    assert {str(i) for i in base} <= set(st["base"]["loans"])
    n = e["loan"](5)[0]
    u.scan_loans("base", st["base"])
    assert str(n) in st["base"]["loans"] and st["base"]["hi"] == n + 1

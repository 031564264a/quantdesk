"""bots/fb_liq_gearbox2_copy_pls のテスト。前半はネットワークなし。後半は anvil に PulseX・Balancer・Curve・Gearbox v2 のまね（contracts/test/Mocks.sol）と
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
NAME = "fb_liq_gearbox2_copy_pls"
E18 = 10 ** 18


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
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり", "まねた相手", "予行"):
        assert w in src[:6000]
    cfg = ai_live.load_yaml_flat(d / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == ["pls"]
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    assert u.WPLS in {k.lower() for k in ai_live.CASH["pls"]} and "pls" in ai_live.NATIVE_CG       # 利益は送る係が換金できるお金だけ
    who = [a[1] for a in u.ACCOUNTS]
    assert len(who) == len(set(who)) == 20 and all(len(x) == 42 and x == x.lower() for x in who) and {a[0] for a in u.ACCOUNTS} == set(u.MARKETS)


def plan(u, market, take, calls=(), pay=1000):
    return {"market": market, "user": A(0xB0), "take": take, "calls": list(calls), "pay": pay}


def test_weth_market_steps(u):
    """借りる →（承認 → 清算 → 承認を消す → stETH・FRAX・USDC を売る → WETH をちょうど買う）→ 余った WETH も売る。"""
    me = A(0xEE)
    steps, profit, minp, sweep = decode([u.STEP, "address", "uint256", "address[]"], u.run_data(me, plan(u, "WETH", [u.STETH, u.FRAX]), 77)[4:])
    assert (profit, minp) == (u.WPLS, 77) and set(sweep) == {u.WETH, u.STETH, u.FRAX, u.USDC}
    assert steps[0][0] == steps[0][1] == u.VAULT and [s[4][:4] for s in steps[1:]] == [u.S_APPROVE, u.S_SELL] and steps[2][2] == u.WETH
    to, toks, amts, inner = decode(["address", "address[]", "uint256[]", "bytes"], steps[0][4][4:])
    assert (to, list(toks), list(amts)) == (me, [u.WETH], [1000])
    inner = decode([u.STEP], inner)[0]
    m = u.MARKETS["WETH"]
    assert [(s[0], s[4][:4]) for s in inner[:3]] == [(u.WETH, u.S_APPROVE), (m["facade"], u.S_LIQ), (u.WETH, u.S_APPROVE)]
    assert decode(["address", "uint256"], inner[0][4][4:]) == (m["cm"], 1000) and decode(["address", "uint256"], inner[2][4][4:]) == (m["cm"], 0)
    who, dest, skip, conv, calls = decode(["address", "address", "uint256", "bool", "(address,bytes)[]"], inner[1][4][4:])
    assert (who, dest, conv, calls) == (A(0xB0), me, False, ()) and skip == 2 ** 256 - 1 - (1 | 1 << 1 | 1 << 7)      # WETH・stETH・FRAX だけ受け取る
    assert [s[4][:4] for s in inner[3:]] == [u.S_APPROVE, u.S_SELL, u.S_APPROVE, u.S_UNDER, u.S_APPROVE, u.S_SELL, u.S_APPROVE, u.S_BUY, u.S_APPROVE]
    assert [s[2] for s in inner[3:9]] == [u.STETH, u.STETH, u.FRAX, u.FRAX, u.USDC, u.USDC] and inner[6][3] == 68     # 量は全部、残高に書き換える
    assert decode(["uint256"], inner[10][4][4:36])[0] == 1000


def test_frax_market_needs_no_loan(u):
    calls = [(A(1), b"\x01"), (A(2), b"\x02")]
    steps, _p, _m, sweep = decode([u.STEP, "address", "uint256", "address[]"], u.run_data(A(0xEE), plan(u, "FRAX", [u.FRAX, u.USDC], calls))[4:])
    m = u.MARKETS["FRAX"]
    assert [(s[0], s[4][:4]) for s in steps] == [(m["facade"], u.S_LIQ), (u.FRAX, u.S_APPROVE), (u.CURVE, u.S_UNDER), (u.USDC, u.S_APPROVE), (u.ROUTERS[0], u.S_SELL)]
    assert all(s[1] == u.ZERO for s in steps) and set(sweep) == {u.FRAX, u.USDC}
    _w, _t, skip, _c, got = decode(["address", "address", "uint256", "bool", "(address,bytes)[]"], steps[0][4][4:])
    assert list(got) == calls and skip == 2 ** 256 - 1 - (1 | 1 << 4)


def test_reverts_races_and_errors(u, monkeypatch):
    e = lambda d: u.RpcError({"message": "execution reverted", "data": "0x" + d.hex()})  # noqa: E731
    st = lambda i, d: u.E_STEP + encode(["uint256", "bytes"], [i, d])  # noqa: E731
    msg = lambda m: bytes.fromhex("08c379a0") + encode(["string"], [m])  # noqa: E731
    assert u.classify_revert(e(st(0, st(1, bytes.fromhex("1fdd676f"))))) == ("sim_revert_protocol", "0/1:0x1fdd676f")
    assert u.classify_revert(e(st(0, bytes.fromhex("1fdd676f")))) == ("sim_revert_protocol", "0:0x1fdd676f")
    assert u.classify_revert(e(st(0, st(6, msg("K"))))) == ("sim_revert_swap", "0/6:K")
    assert u.classify_revert(u.RpcError({"message": "rate limit"})) == ("rpc_denied", "rpc")
    s = {"episodes": {A(1): {"block": 5, "net_usd": 3.0}, A(2): {"block": 9, "net_usd": 1.0}}}
    lq = lambda a, b: {"block": b, "tx": "0x", "liquidator": A(99), "user": a}  # noqa: E731
    u.judge_races(s, [lq(A(1), 6), lq(A(2), 9), lq(u.ACCOUNTS[0][1], 9), lq(A(4), 9)], {"fail_kind": {}, "errors": 0})
    assert s["race_cum"] == {"won_race": 1, "lost_race": 2, "unknown": 1}         # 同じブロックで見つけた分は勝ちに数えない
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.exceptions.ConnectionError("Max retries exceeded")))
    st = {}
    r = u.step(st)
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and "intents" not in r
    assert 0 < st["next"] - time.time() <= u.WAIT_DAY            # 失敗しても 300 秒は待たない


def test_wait_and_min_profit(u):
    assert u.wait_for([(77.4, "x")], 0) == u.wait_for([], 0) == 300
    assert u.wait_for([(0.9, "x")], 0) == 60 and u.wait_for([(0.04, "x")], 0) == 0 == u.wait_for([(77, "x")], 1)
    assert u.min_profit_floor(1000, 1.0, 0.1) == 500 and 900 <= u.min_profit_floor(1000, 1.0, 0.6) <= 901 and u.min_profit_floor(1000, 1.0, 5.0) == 1000


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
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
    arts = solc_json(ROOT / "bots" / NAME / "contracts" / "test" / "Mocks.sol")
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


RATE = 11 * 10 ** 15             # 年 1.1%。手数料（利息の半分）を足して 1.65% ずつ増える


@pytest.fixture
def env(u, chain, monkeypatch):
    """係の値段は本物と同じ（WETH 1,839・stETH 1,838・FRAX 0.99935）、池では WETH ＝ 1 PLS・stETH ＝ 約 232 PLS・USDC ＝ 約 127 PLS。"""
    url, arts = chain
    me = _rpc(url, "eth_accounts", [])[0]

    def tx(d):
        h = _rpc(url, "eth_sendTransaction", [{"from": me, "gas": hex(12_000_000), **d}])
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

    w, weth, frax, steth, bdai, lp, crv = [d("Token", ["uint8"], [18]) for _ in range(7)]
    usdc = d("Token", ["uint8"], [6])
    facs = [d("Factory"), d("Factory")]
    routers = tuple(d("Router", ["address"], [f]) for f in facs)
    for f, a, qa, b, qb in ((0, w, 3_937_034_851 * E18, usdc, 31_030_486 * 10 ** 6), (1, w, 6_143_996_279 * E18, weth, 6_144_410_770 * E18),
                            (1, w, 60_000_000 * E18, steth, 258_000 * E18), (0, w, 62_840_219_359 * E18, bdai, 318_771 * E18)):
        t(facs[f], "create(address,address)", a, b)
        p = rd(facs[f], "getPair(address,address)", "address", a, b)
        t(a, "mint(address,uint256)", p, qa)
        t(b, "mint(address,uint256)", p, qb)
        t(p, "sync()")
    vault, curve = d("Vault"), d("Curve", ["address", "address"], [frax, usdc])
    t(weth, "mint(address,uint256)", vault, 10 ** 6 * E18)
    t(usdc, "mint(address,uint256)", curve, 10 ** 9 * 10 ** 6)
    px = {weth: 183_936_300_000, steth: 183_817_966_092, frax: 99_934_766, usdc: 99_983_300 * 10 ** 12, lp: 101_272_356, crv: 83_881_405, A(0): 0}
    gf, gw = d("Gear", ["uint256", "address"], [RATE, lp]), d("Gear", ["uint256", "address"], [RATE, lp])
    for g, ts in ((gf, [frax, lp, steth, crv, usdc]), (gw, [weth, steth, A(0), crv, A(0), A(0), A(0), frax])):
        t(g, "set(address[],uint256[])", ts, [px[x] for x in ts])
    nf, nw = A(0xF001), A(0xE001)
    t(gf, "open(address,uint256,address[],uint256[])", nf, 514_340 * E18, [lp, usdc, crv], [563_969 * E18, 788 * 10 ** 6, 5 * E18])       # 担保 57 万・余裕 0.2%
    t(gw, "open(address,uint256,address[],uint256[])", nw, 495 * E18, [steth, frax, crv], [443 * E18, 209_118 * E18, 7 * E18])              # FRAX 20.9 万枚・余裕 1.2%
    mk = {"FRAX": {"facade": gf, "cm": gf, "under": frax, "bits": {frax: 0, steth: 2, usdc: 4}}, "WETH": {"facade": gw, "cm": gw, "under": weth, "bits": {weth: 0, steth: 1, frax: 7}}}
    for a, b in (("RELAY", url), ("MARKETS", mk), ("ACCOUNTS", (("FRAX", nf, True), ("WETH", nw, False))), ("VAULT", vault), ("CURVE", curve), ("CVX_POOL", lp), ("WETH", weth),
                 ("FRAX", frax), ("USDC", usdc), ("STETH", steth), ("WPLS", w), ("BDAI", bdai), ("ROUTERS", routers), ("FACTORY1", facs[0]), ("MULTICALL3", d("Multi")), ("SEED_TO", 0),
                 ("SELL_VIA", {usdc: 0, steth: 1, weth: 1})):
        monkeypatch.setattr(u, a, b)
    u.RUNNER_CTX = {"executors": {}}
    return {"u": u, "url": url, "d": d, "t": t, "tx": tx, "me": me, "gf": gf, "gw": gw, "nf": nf, "nw": nw, "w": w, "weth": weth, "frax": frax, "usdc": usdc, "steth": steth, "lp": lp, "crv": crv,
            "vault": vault, "bal": lambda tok, a: rd(tok, "balanceOf(address)", "uint256", a)}


def test_solidity_runtime_matches_the_shared_contract(u):
    """RUNTIME が、いまの live/shared/Executor.sol をコンパイルした結果（owner だけ差し替え）と同じ。"""
    if not SOLC:
        pytest.skip("solc が無い")
    want = solc_json(ROOT / "live" / "shared" / "Executor.sol")["SharedExecutor"]["bin-runtime"]
    got, own = u.RUNTIME[2:], u.DRY_OWNER[2:].rjust(64, "0")
    assert len(want) == len(got) and got.count(own) >= 2
    assert got[:-106].replace(own, "0" * 64) == want[:-106]       # 終わりの 53 バイトはソースの印


def sick(env, market):
    """割れた口座を 1 つ足す。"""
    who = A(0xBAD0 + (market == "WETH"))
    if market == "FRAX":
        env["t"](env["gf"], "open(address,uint256,address[],uint256[])", who, 520_000 * E18, [env["lp"], env["usdc"], env["crv"]], [563_969 * E18, 788 * 10 ** 6, 5 * E18])
    else:
        env["t"](env["gw"], "open(address,uint256,address[],uint256[])", who, 505 * E18, [env["steth"], env["frax"], env["crv"]], [443 * E18, 209_118 * E18, 7 * E18])
    return who


@need_evm
@pytest.mark.parametrize("market,lo,hi", [("FRAX", 2.4e6, 3.4e6), ("WETH", 25.5e6, 27e6)])
def test_liquidation_pays_wpls_and_leaves_nothing(env, monkeypatch, market, lo, hi):
    """割れた口座：試算の利益ちょうどで通り、1 wei 多く求めると取り消し。途中の通貨は手元にも契約にも残らない。受け取らない通貨（CRV）は来ない。"""
    u, who = env["u"], sick(env, market)
    monkeypatch.setattr(u, "ACCOUNTS", u.ACCOUNTS + ((market, who, market == "FRAX"),))
    st, rv = {}, []
    u.load_market(st, time.time())
    usd, cash = u.pls_usd(st)
    assert abs(usd / 5.0727e-6 - 1) < 1e-3 and cash == 10 ** 6 * E18
    v, w, d = u.read_accounts(st)[who]
    assert w < d and u.read_accounts(st)[env["nf"]][1] > u.read_accounts(st)[env["nf"]][2]
    b = u.simulate(u.plan_of(st, who, v), rv)
    assert b and not rv, rv
    assert lo < b["profit"] / E18 < hi and b["pay"] < v
    gas, src = u.gas_of(b)
    assert src == "estimate" and 200_000 < gas < 3_000_000
    ex = env["d"]("SharedExecutor", ["address"], [env["me"]])
    go = lambda m: "0x" + u.run_data(ex, b, m).hex()  # noqa: E731
    before = env["bal"](env["w"], env["me"])
    with pytest.raises(RuntimeError):
        _rpc(env["url"], "eth_call", [{"from": env["me"], "to": ex, "data": go(b["profit"] + 1)}, "latest"])
    with pytest.raises(RuntimeError):
        _rpc(env["url"], "eth_call", [{"from": A(0xBAD), "to": ex, "data": go(1)}, "latest"])
    assert env["tx"]({"to": ex, "data": go(b["profit"])})["status"] == "0x1"
    assert env["bal"](env["w"], env["me"]) - before == b["profit"]
    assert all(env["bal"](env[k], x) == 0 for k in ("weth", "frax", "usdc", "steth", "lp", "crv") for x in (ex, env["me"]))
    assert env["bal"](env["w"], ex) == 0 and env["bal"](env["weth"], env["vault"]) == 10 ** 6 * E18
    fresh = u.scan(st, int(_rpc(env["url"], "eth_blockNumber", []), 16) + u.LOG_LAG, {"fail_kind": {}, "errors": 0})
    assert any(x["user"] == who and x["liquidator"] == ex for x in fresh) and st["market_t"] == 0          # 清算のログが読め、口座の番地を読み直す
    u.load_market(st, time.time())
    assert who not in st["accts"] and env["nf"] in st["accts"]


@need_evm
def test_healthy_account_is_refused(env):
    u, st, rv = env["u"], {}, []
    u.load_market(st, time.time())
    v, _w, _d = u.read_accounts(st)[env["nw"]]
    assert u.simulate(u.plan_of(st, env["nw"], v), rv) is None and rv[0][0] == "sim_revert_protocol" and rv[0][1].startswith("0/1:0x")


@need_evm
def test_far_from_the_day_it_only_rehearses_and_then_waits(env, monkeypatch):
    u, st = env["u"], {}
    r = u.step(st)
    assert r["errors"] == 0 and "last_error" not in r and r["clock"] == "time_override", r
    assert r["positive"] == 0 and r["est_net_usd"] == 0 and "intents" not in r and r["unhealthy_accounts"] == 0 and r["open"] == 2
    near = {x["user"]: x for x in r["nearest"]}
    assert [x["user"] for x in r["nearest"]] == [env["nf"], env["nw"]]
    for who in near:
        assert abs(near[who]["days"] / ((near[who]["hf"] - 1) / .0165 * 365) - 1) < 0.01          # 年 1.65% で割れる日
    st["next"] = 0
    h = u.step(st)["rehearsal"]                                   # 1 回に 1 口座ずつ
    assert set(h) == {env["nf"], env["nw"]} and all(x["result"] == "ok" and x["hf_then"] < 1 for x in h.values()), h
    assert 2.4e6 < h[env["nf"]]["profit_pls"] < 3.4e6 and 25.5e6 < h[env["nw"]]["profit_pls"] < 27e6
    assert 295 < st["next"] - time.time() <= 300
    monkeypatch.setattr(u, "rpc", lambda *a, **k: pytest.fail("待っている間は読まない"))
    w = u.step(st)
    assert w["errors"] == 0 and w["waiting_sec"] > 200 and w["nearest"] == r["nearest"] and w["positive"] == 0


@need_evm
def test_time_override_refused_keeps_watching(env, monkeypatch):
    u, real, st = env["u"], env["u"].rpc, {}
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: real(m, p[:3] if len(p) > 3 else p, timeout))       # 4 つ目の引数を黙って捨てるノード
    r = u.step(st)
    assert r["clock"] == "none" and r["nearest"] == [] and r["errors"] == 0 and r["read"] == 2
    assert st["next"] - time.time() <= u.WAIT_DAY                 # 日数が分からないので 60 秒ごとに読む


@need_evm
def test_crossing_counts_once_and_sends_only_with_an_executor(env, monkeypatch):
    u, st, who = env["u"], {}, sick(env, "WETH")
    monkeypatch.setattr(u, "ACCOUNTS", u.ACCOUNTS + (("WETH", who, False),))
    r = u.step(st)
    assert r["errors"] == 0 and r["sim_positive_step"] == 1 and 125 < r["est_net_usd"] < 140 and r["no_executor"] == 1 and "intents" not in r, r
    assert st["next"] <= time.time() + 1                          # 割れた口座が居る間は毎回読む
    u.RUNNER_CTX = {"executors": {"pls": A(0xABCD)}}
    r = u.step(st)
    assert r["sim_positive_step"] == 0 and len(r["intents"]) == 1
    _, profit, minp, _ = decode([u.STEP, "address", "uint256", "address[]"], bytes.fromhex(r["intents"][0]["data"][10:]))
    assert profit == env["w"] and minp > 12_000_000 * E18
    assert not u.step(st).get("intents")                          # 同じ機会は ASK_GAP 秒は出し直さない

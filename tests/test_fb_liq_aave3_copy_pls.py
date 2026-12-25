"""bots/fb_liq_aave3_copy_pls のテスト。前半はネットワークなし。後半は anvil に PulseX・Balancer・Aave v3 のまね（contracts/test/Mocks.sol）と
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
NAME = "fb_liq_aave3_copy_pls"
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
    assert len(u.BORROWERS) == len(set(u.BORROWERS)) >= 41 and all(len(x) == 42 and x == x.lower() for x in u.BORROWERS)


def test_calldata_steps(u):
    """借りる → 承認 → 清算 → 道ごとに売る（最後の道は残り全部）→ ちょうど買う。途中の通貨は全部 sweep に入る。"""
    me, who = A(0xEE), A(0xB0)
    legs = [(1, (u.CBETH, u.CDAI, u.WPLS), 700), (0, (u.CBETH, u.WPLS), 300)]
    steps, profit, minp, sweep = decode([u.STEP, "address", "uint256", "address[]"], u.run_data(me, u.CBETH, who, 1000, legs, 77)[4:])
    assert (profit, minp, set(sweep), len(steps)) == (u.WPLS, 77, {u.CBETH, u.WETH, u.CDAI}, 1) and steps[0][0] == steps[0][1] == u.VAULT
    to, toks, amts, inner = decode(["address", "address[]", "uint256[]", "bytes"], steps[0][4][4:])
    assert (to, list(toks), list(amts)) == (me, [u.WETH], [1000])
    inner = decode([u.STEP], inner)[0]
    assert [s[4][:4] for s in inner] == [u.S_APPROVE, u.S_LIQCALL, u.S_APPROVE, u.S_SELL, u.S_APPROVE, u.S_SELL, u.S_APPROVE, u.S_BUY, u.S_APPROVE]
    assert [(s[2], s[3]) for s in inner[2:8]] == [(u.ZERO, 0), (u.ZERO, 0), (u.CBETH, 36), (u.CBETH, 4), (u.WPLS, 36), (u.WPLS, 36)]
    assert decode(["uint256"], inner[7][4][4:36])[0] == 1000
    assert decode(["address", "address", "address", "uint256", "bool"], inner[1][4][4:]) == (u.CBETH, u.WETH, who, 1000, False)


def test_split_beats_every_single_route(u):
    rs = [(0, ("a", "b"), [(294 * E18, 3_428_022 * E18)]), (1, ("a", "b"), [(392 * E18, 4_552_636 * E18)]),
          (1, ("a", "c", "b"), [(1423 * E18, 55_329 * E18), (157_237_706 * E18, 46_882_908_422 * E18)])]
    legs, out = u.split(670 * E18, rs)
    assert sum(a for _r, _p, a in legs) == 670 * E18 and len(legs) == 3
    assert out > 1.1 * max(u.amount_out(670 * E18, r[2]) for r in rs)
    assert u.split(0, rs) == ([], 0) == u.split(5, [])
    assert abs(out / E18 / 5_875_054 - 1) < 0.01                # 12-25 の予行（ブロック 28395523）の見込みと同じ


def test_reverts_races_and_errors(u, monkeypatch):
    e = lambda d: u.RpcError({"message": "execution reverted", "data": "0x" + d.hex()})  # noqa: E731
    st = lambda i, d: u.E_STEP + encode(["uint256", "bytes"], [i, d])  # noqa: E731
    msg = lambda m: bytes.fromhex("08c379a0") + encode(["string"], [m])  # noqa: E731
    assert u.classify_revert(e(st(0, st(1, msg("45"))))) == ("sim_revert_protocol", "45")
    assert u.classify_revert(e(st(0, st(3, msg("K"))))) == ("sim_revert_swap", "K")
    assert u.classify_revert(e(st(0, msg("BAL#528")))) == ("sim_revert_swap", "flash:BAL#528")
    assert u.classify_revert(u.RpcError({"message": "rate limit"})) == ("rpc_denied", "rpc")
    s = {"episodes": {A(1): {"block": 5, "net_usd": 3.0}, A(2): {"block": 9, "net_usd": 1.0}}}
    lq = lambda a, b: {"block": b, "tx": "0x", "liquidator": A(99), "user": a}  # noqa: E731
    u.judge_races(s, [lq(A(1), 6), lq(A(2), 9), lq(u.BORROWERS[0], 9), lq(A(4), 9)], {"fail_kind": {}, "errors": 0})
    assert s["race_cum"] == {"won_race": 1, "lost_race": 2, "unknown": 1}         # 同じブロックで見つけた分は勝ちに数えない
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.exceptions.ConnectionError("Max retries exceeded")))
    st = {}
    r = u.step(st)
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and "intents" not in r
    assert 0 < st["next"] - time.time() <= u.WAIT_DAY            # 失敗しても 300 秒は待たない


def test_wait_gets_shorter_near_the_day(u):
    assert u.wait_for([(77.4, "x")], 0) == u.wait_for([], 0) == 300
    assert u.wait_for([(0.9, "x")], 0) == 60
    assert u.wait_for([(0.04, "x")], 0) == 0 == u.wait_for([(77, "x")], 1)


def test_min_profit_floor(u):
    assert u.min_profit_floor(1000, 1.0, 0.1) == 500
    assert 900 <= u.min_profit_floor(1000, 1.0, 0.6) <= 901             # ガス代の 1.5 倍を下回らない
    assert u.min_profit_floor(1000, 1.0, 5.0) == 1000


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


RATE = 14 * 10 ** 15             # 年 1.4%


@pytest.fixture
def env(u, chain, monkeypatch):
    """係の値段は本物と同じ比（WETH 1,839・cbETH 1,900・wstETH 2,064）、池では WETH ＝ 1 PLS・cbETH ＝ 11,600 PLS・wstETH ＝ 264 PLS。借り手は 0xB0B（cbETH 担保）。"""
    url, arts = chain
    me = _rpc(url, "eth_accounts", [])[0]

    def tx(d):
        h = _rpc(url, "eth_sendTransaction", [{"from": me, "gas": hex(9_000_000), **d}])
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

    w, weth, cb, wst, cdai, bdai = [d("Token", ["uint8"], [18]) for _ in range(6)]
    facs = [d("Factory"), d("Factory")]
    routers = tuple(d("Router", ["address"], [f]) for f in facs)
    for f, a, qa, b, qb in ((0, w, 3_428_022, cb, 294), (1, w, 4_552_636, cb, 392), (1, cb, 1423, cdai, 55_329), (1, cdai, 157_237_706, w, 46_882_908_422),
                            (1, w, 187_602_993, wst, 711_559), (0, w, 23_949_546, wst, 90_651), (1, wst, 2599, weth, 691_058),
                            (1, w, 6_150_575_423, weth, 6_137_820_154), (0, w, 62_840_219_359, bdai, 318_771)):
        t(facs[f], "create(address,address)", a, b)
        p = rd(facs[f], "getPair(address,address)", "address", a, b)
        t(a, "mint(address,uint256)", p, qa * E18)
        t(b, "mint(address,uint256)", p, qb * E18)
        t(p, "sync()")
    vault = d("Vault")
    t(weth, "mint(address,uint256)", vault, 10 ** 6 * E18)
    pool = d("Aave3", ["address", "uint256"], [weth, RATE])
    for x, px in ((weth, 183_936_000_000), (cb, 190_055_000_000), (wst, 206_476_000_000)):
        t(pool, "add(address,uint256)", x, px)
        t(x, "mint(address,uint256)", pool, 10 ** 6 * E18)
    who = A(0xB0B)
    t(pool, "open(address,address,uint256,uint256)", who, cb, 1428 * E18, 1368 * E18)        # 健全度 1.0031
    for a, b in (("RELAY", url), ("POOL", pool), ("ORACLE", pool), ("VAULT", vault), ("WETH", weth), ("CBETH", cb), ("WSTETH", wst), ("CDAI", cdai), ("WPLS", w), ("BDAI", bdai),
                 ("ROUTERS", routers), ("FACTORIES", tuple(facs)), ("BUY", (1, (w, weth))), ("USD_PAIR", (0, (w, bdai))), ("MULTICALL3", d("Multi")), ("BORROWERS", (who,)), ("SEED_TO", 0),
                 ("ROUTES", {cb: ((0, (cb, w)), (1, (cb, w)), (1, (cb, cdai, w))), wst: ((1, (wst, w)), (0, (wst, w)), (1, (wst, weth, w)))})):
        monkeypatch.setattr(u, a, b)
    u.RUNNER_CTX = {"executors": {}}
    return {"u": u, "url": url, "d": d, "t": t, "tx": tx, "me": me, "pool": pool, "who": who, "w": w, "weth": weth, "cb": cb, "wst": wst, "cdai": cdai, "vault": vault,
            "bal": lambda tok, a: rd(tok, "balanceOf(address)", "uint256", a)}


def test_solidity_runtime_matches_the_shared_contract(u):
    """RUNTIME が、いまの live/shared/Executor.sol をコンパイルした結果（owner だけ差し替え）と同じ。"""
    if not SOLC:
        pytest.skip("solc が無い")
    want = solc_json(ROOT / "live" / "shared" / "Executor.sol")["SharedExecutor"]["bin-runtime"]
    got, own = u.RUNTIME[2:], u.DRY_OWNER[2:].rjust(64, "0")
    assert len(want) == len(got) and got.count(own) >= 2
    assert got[:-106].replace(own, "0" * 64) == want[:-106]       # 終わりの 53 バイトはソースの印


@need_evm
@pytest.mark.parametrize("coll,ca,da,part", [("cb", 1428, 1375, 2), ("wst", 370, 390, 2), ("wst", 370, 420, 1), ("cb", 100, 130, 1)])
def test_liquidation_pays_wpls_and_leaves_nothing(env, coll, ca, da, part):
    """割れた人：試算の利益ちょうどで通り、1 wei 多く求めると取り消し。担保・WETH・写しの DAI は手元にも契約にも残らない。"""
    u, who, c = env["u"], A(0xC0DE + ca + da), env[coll]
    env["t"](env["pool"], "open(address,address,uint256,uint256)", who, c, ca * E18, da * E18)
    st, rv = {}, []
    u.load_market(st, time.time())
    pools, prices, cash = u.read_pools(st)
    assert cash == 10 ** 6 * E18 and abs(u.pls_usd(pools) / 5.0727e-6 - 1) < 1e-3
    hf = u.read_accounts([who])[who][2]
    assert hf < 1
    b = u.best_of(st, pools, prices, who, hf, rv)
    assert b and not rv, rv
    cap = ca * E18 * 10_000 // 10_100 * prices[c] // prices[env["weth"]] * 999 // 1000
    assert abs(b["amount"] / min(cap, da * E18 // part) - 1) < 1e-6
    assert abs(b["profit"] - (b["expect"] - b["amount"])) < b["amount"] // 50                 # 売った額 − 返す WETH（1 枚 ＝ 約 1 PLS）
    gas, src = u.gas_of(b, who)
    assert src == "estimate" and 200_000 < gas < 3_000_000
    ex = env["d"]("SharedExecutor", ["address"], [env["me"]])
    go = lambda m: "0x" + u.run_data(ex, c, who, b["amount"], b["legs"], m).hex()  # noqa: E731
    before = env["bal"](env["w"], env["me"])
    # 借金は 1 秒ごとに増えるが、返す額は組んだ時に決まっているので利益は変わらない
    with pytest.raises(RuntimeError):
        _rpc(env["url"], "eth_call", [{"from": env["me"], "to": ex, "data": go(b["profit"] + 1)}, "latest"])
    with pytest.raises(RuntimeError):
        _rpc(env["url"], "eth_call", [{"from": A(0xBAD), "to": ex, "data": go(1)}, "latest"])
    assert env["tx"]({"to": ex, "data": go(b["profit"])})["status"] == "0x1"
    assert env["bal"](env["w"], env["me"]) - before == b["profit"]
    assert all(env["bal"](env[k], x) == 0 for k in ("weth", "cb", "wst", "cdai") for x in (ex, env["me"]))
    assert env["bal"](env["w"], ex) == 0 and env["bal"](env["weth"], env["vault"]) == 10 ** 6 * E18


@need_evm
def test_far_from_the_day_it_only_rehearses_and_then_waits(env, monkeypatch):
    u, st = env["u"], {}
    r = u.step(st)
    assert r["errors"] == 0 and "last_error" not in r and r["clock"] == "time_override", r
    assert r["positive"] == 0 and r["est_net_usd"] == 0 and "intents" not in r and r["unhealthy_accounts"] == 0
    days = r["nearest"][0]["days"]
    hf = 1428 * 1900.55 * .93 / (1368 * 1839.36)
    assert abs(days / ((hf - 1) / .014 * 365) - 1) < 0.03         # 利率 1.4% で割れる日
    h = r["rehearsal"]
    assert h["result"] == "ok" and h["hf_then"] < 1 and 5.5e6 < h["profit_pls"] < 6.2e6 and h["legs"] == 3, h
    assert 295 < st["next"] - time.time() <= 300
    monkeypatch.setattr(u, "rpc", lambda *a, **k: pytest.fail("待っている間は読まない"))
    w = u.step(st)
    assert w["errors"] == 0 and w["waiting_sec"] > 200 and w["nearest"] == r["nearest"] and w["positive"] == 0


@need_evm
def test_time_override_refused_falls_back_to_the_rate(env, monkeypatch):
    u, real = env["u"], env["u"].rpc

    def no_time(m, p, timeout=20):
        return real(m, p[:3] if len(p) > 3 else p, timeout)       # 4 つ目の引数を黙って捨てるノード
    monkeypatch.setattr(u, "rpc", no_time)
    r = u.step({})
    assert r["clock"] == "rate" and 60 < r["nearest"][0]["days"] < 100 and r["rehearsal"]["result"].startswith("ValueError: time_override_ignored"), r


@need_evm
def test_crossing_counts_once_and_sends_only_with_an_executor(env, monkeypatch):
    u, st, who = env["u"], {}, A(0xD0D0)
    env["t"](env["pool"], "open(address,address,uint256,uint256)", who, env["cb"], 1428 * E18, 1375 * E18)
    monkeypatch.setattr(u, "BORROWERS", (env["who"], who))
    r = u.step(st)
    assert r["errors"] == 0 and r["sim_positive_step"] == 1 and 25 < r["est_net_usd"] < 35 and r["no_executor"] == 1 and "intents" not in r, r
    assert st["next"] <= time.time() + 1                          # 割れた人が居る間は毎回読む
    u.RUNNER_CTX = {"executors": {"pls": A(0xABCD)}}
    r = u.step(st)
    assert r["sim_positive_step"] == 0 and len(r["intents"]) == 1
    _, profit, minp, _ = decode([u.STEP, "address", "uint256", "address[]"], bytes.fromhex(r["intents"][0]["data"][10:]))
    assert profit == env["w"] and minp > 2_000_000 * E18
    assert not u.step(st).get("intents")                          # 同じ機会は ASK_GAP 秒は出し直さない


@need_evm
def test_other_assets_are_counted_not_tried(env, monkeypatch):
    u, who = env["u"], A(0xE0E0)
    env["t"](env["pool"], "open(address,address,uint256,uint256)", who, env["weth"], 100 * E18, 100 * E18)
    monkeypatch.setattr(u, "BORROWERS", (who,))
    r = u.step({})
    assert r["fail_kind"] == {"unsupported_asset": 1} and r["positive"] == 0

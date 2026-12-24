"""bots/fb_liq_aave2_phiat_pls のテスト。前半はネットワークなし。後半は anvil に PulseX・Phiat のまね（contracts/test/Mocks.sol）と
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
NAME = "fb_liq_aave2_phiat_pls"
E18, E6 = 10 ** 18, 10 ** 6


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
    assert u.NAME == NAME and u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.RELAY == "http://127.0.0.1:8545/paper/pls" == u.RELAY
    man = (d / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + NAME, "type:", "earner_evidence:", "chain: pls", "exploration_only: false", "guarantor: atomic_revert"):
        assert key in man
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり", "まねた相手"):
        assert w in src[:6000]
    assert "127.0.0.1:8545/live" not in src
    cfg = ai_live.load_yaml_flat(d / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == ["pls"]
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    assert u.WPLS in {k.lower() for k in ai_live.CASH["pls"]} and "pls" in ai_live.NATIVE_CG       # 利益は送る係が換金できるお金だけ
    us = u.SEED_HEX.split()
    assert len(us) == len(set(us)) > 100 and all(len(x) == 40 for x in us)


def test_calldata_steps(u):
    """池から借りる → 承認 → 清算 → 売る → ちょうど買う → 池に返す。途中の通貨は全部 sweep に入る。"""
    me, coll, debt, who, pair = A(0xEE), u.PLSX, u.DAI, A(0xB0), A(0x77)
    r = u.ROUTERS[0]
    data = u.run_data(me, (pair, False), coll, debt, who, 1000 * E18, (r, [coll, u.WPLS]), (r, [u.WPLS, debt]), 77)
    steps, profit, minp, sweep = decode([u.STEP, "address", "uint256", "address[]"], data[4:])
    assert (profit, minp, set(sweep), len(steps)) == (u.WPLS, 77, {coll, debt}, 1) and steps[0][0] == steps[0][1] == pair
    o0, o1, to, inner = decode(["uint256", "uint256", "address", "bytes"], steps[0][4][4:])
    assert (o0, o1, to) == (0, 1000 * E18, me)
    inner = decode([u.STEP], inner)[0]
    assert [s[4][:4] for s in inner] == [u.S_APPROVE, u.S_LIQCALL, u.S_APPROVE, u.S_SELL, u.S_APPROVE, u.S_BUY, u.S_APPROVE, u.S_TRANSFER]
    assert [(s[2], s[3]) for s in inner[2:6]] == [(coll, 36), (coll, 4), (u.WPLS, 36), (u.WPLS, 36)]
    owed = decode(["address", "uint256"], inner[-1][4][4:])
    assert owed == (pair, 1000 * E18 + u.premium(1000 * E18)) and decode(["uint256"], inner[5][4][4:36])[0] == owed[1]
    assert owed[1] * 9971 >= 1000 * E18 * 10_000
    same = decode([u.STEP, "address", "uint256", "address[]"], u.run_data(me, (pair, True), debt, debt, who, 5, (r, [debt, u.WPLS]), None, 0)[4:])
    assert len(same[0]) == 3 and same[2] == 1          # 担保と借金が同じ通貨：返した残りだけを外で売る


def test_reverts_races_and_price(u, monkeypatch):
    e = lambda d: u.RpcError({"message": "execution reverted", "data": "0x" + d.hex()})  # noqa: E731
    st = lambda i, d: u.E_STEP + encode(["uint256", "bytes"], [i, d])  # noqa: E731
    boom = bytes.fromhex("930bb771")
    assert u.classify_revert(e(st(0, st(1, bytes.fromhex("08c379a0") + encode(["string"], ["42"]))))) == ("sim_revert_protocol", "42")
    assert u.classify_revert(e(st(0, st(3, boom)))) == ("sim_revert_swap", "0x930bb771")
    assert u.classify_revert(e(st(0, boom))) == ("sim_revert_swap", "repay_short:0x930bb771")
    assert u.classify_revert(u.RpcError({"message": "rate limit"})) == ("rpc_denied", "rpc")
    assert u.pls_usd({}) == 0 and abs(u.pls_usd({u.DAI: 200_000 * E18}) - 5e-6) < 1e-12
    s = {"episodes": {A(1): {"block": 5, "net_usd": 3.0}, A(2): {"block": 9, "net_usd": 1.0}}}
    lq = lambda n, b: {"block": b, "tx": "0x", "liquidator": A(99), "user": A(n)}  # noqa: E731
    u.judge_races(s, [lq(1, 6), lq(2, 9), lq(3, 9), lq(4, 9)], {A(3)}, {"fail_kind": {}, "errors": 0})
    assert s["race_cum"] == {"won_race": 1, "lost_race": 2, "unknown": 1}         # 同じブロックで見つけた分は勝ちに数えない
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.exceptions.ConnectionError("Max retries exceeded")))
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and "intents" not in r


def test_scan_reads_new_logs_and_jumps(u, monkeypatch):
    asked = []
    monkeypatch.setattr(u, "rpc", lambda m, p, t=20: asked.append(p[0]) or [{"topics": [u.T_BORROW, "0x", "0x" + A(0xAB)[2:].rjust(64, "0")], "data": "0x", "blockNumber": "0x1"}])
    s, res = {}, {"fail_kind": {}, "errors": 0}
    u.scan(s, u.SEED_TO + 100, res)
    assert s["known"][A(0xAB)] == 1 and len(s["known"]) == len(u.SEED_HEX.split()) + 1 and s["fwd"] == u.SEED_TO + 100 - u.LOG_LAG + 1
    u.scan(s, u.SEED_TO + 10 ** 6, res)
    assert s["scan_jumped"] == 1 and not res["fail_kind"]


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


@pytest.fixture
def env(u, chain, monkeypatch):
    """1 WPLS ＝ 1 とし、DAI（18 桁）・USDC（6 桁）は 100,000 PLS、PLSX は 1 PLS。借り手は 0xB0B（WPLS 担保・DAI 借金）。"""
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

    w, dai, usdc, plsx = d("Token", ["uint8"], [18]), d("Token", ["uint8"], [18]), d("Token", ["uint8"], [6]), d("Token", ["uint8"], [18])
    facs = [d("Factory"), d("Factory")]
    routers = tuple(d("Router", ["address"], [f]) for f in facs)
    px = {w: (1, E18), dai: (100_000, E18), usdc: (100_000, E6), plsx: (1, E18)}
    for i, (a, b, pls) in ((0, (w, dai, 10 ** 10)), (1, (w, dai, 10 ** 9)), (0, (w, usdc, 10 ** 10)), (0, (dai, usdc, 10 ** 10)), (0, (plsx, w, 10 ** 10))):
        t(facs[i], "create(address,address)", a, b)
        p = rd(facs[i], "getPair(address,address)", "address", a, b)
        for x in (a, b):
            t(x, "mint(address,uint256)", p, pls * px[x][1] // px[x][0])
        t(p, "sync()")
    pool = d("Phiat")
    for x, lt, lb in ((w, 5600, 11000), (dai, 7500, 10500), (usdc, 7500, 10500), (plsx, 4500, 11500)):
        t(pool, "add(address,uint256,uint256,uint256)", x, px[x][0] * E18, lt, lb)
        t(x, "mint(address,uint256)", pool, 10 ** 12 * E18)
    who = A(0xB0B)
    t(pool, "open(address,address,uint256,address,uint256)", who, w, 170 * 10 ** 6 * E18, dai, 1000 * E18)       # 健全度 0.952
    for a, b in (("RELAY", url), ("POOL", pool), ("WPLS", w), ("DAI", dai), ("USDC", usdc), ("PLSX", plsx), ("HEX", A(0x4E)), ("MIDS", (dai, usdc)), ("ROUTERS", routers),
                 ("FACTORIES", tuple(facs)), ("MULTICALL3", d("Multi")), ("SEED_HEX", who[2:]), ("SEED_TO", 0)):
        monkeypatch.setattr(u, a, b)
    u.RUNNER_CTX = {"executors": {}}
    return {"u": u, "url": url, "d": d, "t": t, "tx": tx, "me": me, "pool": pool, "who": who, "w": w, "dai": dai, "usdc": usdc, "plsx": plsx, "facs": facs,
            "bal": lambda tok, a: rd(tok, "balanceOf(address)", "uint256", a)}


@need_evm
def test_embedded_runtime_is_the_shared_executor(u, chain):
    now, got = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert len(now) == len(got) > 4000 and got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
@pytest.mark.parametrize("coll,debt", [("w", "dai"), ("plsx", "dai"), ("plsx", "w"), ("usdc", "usdc"), ("w", "w"), ("dai", "usdc")])
def test_simulated_profit_is_what_the_owner_really_gets(env, coll, debt):
    """担保・借金の組ごとに、試算の利益 ＝ 本当に置いた契約で owner の WPLS が増える額。契約には何も残らない。1 足りなければ全部取り消し。"""
    u, c, x, who = env["u"], env[coll], env[debt], A(0xC0DE)
    one = lambda a: (1 if a in (env["w"], env["plsx"]) else 100_000, E6 if a == env["usdc"] else E18)  # noqa: E731
    lt = {env["w"]: 56, env["plsx"]: 45}.get(c, 75)
    debt_pls = 10 ** 8
    env["t"](env["pool"], "open(address,address,uint256,address,uint256)", who, c, debt_pls * 98 // lt * one(c)[1] // one(c)[0], x, debt_pls * one(x)[1] // one(x)[0])
    st, rv = {}, []
    u.load_market(st, time.time())
    pr = u.read_prices(st)
    pairs = u.pairs_of(st, pr, *u.positions_of(st, who))
    assert [(p["coll"], p["debt"]) for p in pairs] == [(c, x)] and u.read_accounts([who])[who][2] < 1
    b = u.simulate(st, pr, who, pairs[0], time.time() + 60, rv)
    assert b, rv
    bonus = {env["w"]: .10, env["plsx"]: .15}.get(c, .05)
    assert 0.5 * bonus < b["profit"] / E18 / (b["amount"] * one(x)[0] / one(x)[1]) < bonus      # 上乗せから、手数料と値下がりを引いた分
    gas, src = u.gas_of(b, who)
    assert src == "estimate" and 200_000 < gas < 3_000_000
    ex = env["d"]("SharedExecutor", ["address"], [env["me"]])
    go = lambda m: "0x" + u.run_data(ex, b["lender"], c, x, who, b["amount"], b["sell"], b["buy"], m).hex()  # noqa: E731
    with pytest.raises(RuntimeError):
        _rpc(env["url"], "eth_call", [{"from": env["me"], "to": ex, "data": go(b["profit"] + 1)}, "latest"])
    before = env["bal"](env["w"], env["me"])
    assert env["tx"]({"to": ex, "data": go(b["profit"])})["status"] == "0x1"
    assert env["bal"](env["w"], env["me"]) - before == b["profit"]
    assert all(env["bal"](env[k], ex) == 0 for k in ("w", "dai", "usdc", "plsx"))
    assert all(env["bal"](env[k], env["me"]) == 0 for k in ("dai", "usdc", "plsx"))           # 換金できない通貨が手元に残らない


@need_evm
def test_healthy_borrower_is_refused(env):
    u = env["u"]
    st, rv = {}, []
    u.load_market(st, time.time())
    pr = u.read_prices(st)
    pair = u.pairs_of(st, pr, *u.positions_of(st, env["who"]))[0]
    env["t"](env["pool"], "setPrice(address,uint256)", env["dai"], 50_000 * E18)
    assert u.simulate(st, pr, env["who"], pair, time.time() + 60, rv) is None and set(rv) == {("sim_revert_protocol", "42")}


@need_evm
def test_whole_step_counts_once_and_sends_only_with_an_executor(env):
    u, st = env["u"], {}
    r = u.step(st)
    assert "last_error" not in r and r["errors"] == 0, r
    assert r["sim_positive_step"] == 1 and r["est_net_usd"] > 20 and r["no_executor"] == 1 and "intents" not in r, r
    assert r["with_coll"] == 1 and abs(r["debt_usd"] - 1000) < 2 and r["reserves"] == 4
    u.RUNNER_CTX = {"executors": {"pls": A(0xABCD)}}
    r = u.step(st)                                  # 後から契約が置かれたら、続いている機会の依頼を 1 回だけ出す。数えるのは最初の 1 回だけ
    assert r["sim_positive_step"] == 0 and len(r["intents"]) == 1
    _, profit, minp, _ = decode([u.STEP, "address", "uint256", "address[]"], bytes.fromhex(r["intents"][0]["data"][10:]))
    assert profit == env["w"] and minp > 10 ** 6 * E18
    assert not u.step(st).get("intents")


@need_evm
def test_forecast_sees_the_crossing_before_it_happens(env, monkeypatch):
    """値段が時刻で変わるとき、割れる前のブロックで分かる。依頼は出さない。取られたら、何ブロック前に分かったかを数える。"""
    u, st = env["u"], {}
    monkeypatch.setattr(u, "POLL_FOR", 0)
    ts = int(_rpc(env["url"], "eth_getBlockByNumber", ["latest", False])["timestamp"], 16)
    env["t"](env["pool"], "setPrice(address,uint256)", env["dai"], 94_000 * E18)               # 健全度 1.013
    env["t"](env["pool"], "setLater(address,uint256,uint256)", env["dai"], ts + 100, 100_000 * E18)
    u.RUNNER_CTX = {"executors": {"pls": A(0xABCD)}}
    r = u.step(st)
    assert r["errors"] == 0 and not r.get("time_override_ignored") and "intents" not in r and r["positive"] == 0, r
    f = r["forecast"][0]
    assert f["user"] == env["who"] and f["ahead"] == 12 and f["first"] == r["head"]          # 10 秒・30 秒先ではまだ、120 秒先で割れる
    u.judge_races(st, [{"block": r["head"] + 9, "tx": "0x", "liquidator": A(9), "user": env["who"]}], set(), {"fail_kind": {}, "errors": 0})
    assert st["forecast_cum"] == {"seen_before": 1, "not_seen": 0, "blocks_ahead": [9]}

"""bots/fb_liq_layerbank_robinhood のテスト（Robinhood Chain の LayerBank＝Aave v3 型の清算を、共有の実行契約の手順で試算する paper の単位）。

ネットワークなしの部と、この PC の anvil・solc で偽の Pool・Morpho・プールを置いて動かす部（利益の計算・返済・最低利益に届かないときの取り消し）。
土台は tests/test_fb_liq_hypurrfi_hyperevm.py。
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
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
UNITS = ("fb_liq_layerbank_robinhood",)
E18, E6 = 10 ** 18, 10 ** 6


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
        for n in (name, name + ".exe"):
            if (d / n).exists():
                return str(d / n)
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
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり", "まねた相手"):
        assert w in src[:4500]
    assert "@@" not in src and "127.0.0.1:8545/live" not in src
    # paper のみ：live/ は付けていない（Pool のフラッシュが止まっている・Morpho の残高と売り場が未確認・送る係に robinhood が無い）
    assert not (d / "live").exists()
    assert "paper のみ" in src[:600] and "live/ を付けていない理由" in src
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()


def test_live_needs_the_sender_to_know_the_chain_first(u):
    """送る係の CASH・NATIVE_CG に robinhood が入るまで live/ を付けない（入ったら、このテストが live.yaml を足す合図になる）。
    利益は WETH の役で受け取り、USDG（送る係の一覧に無い通貨）は同じ取引で替える。"""
    from live import ai_live
    d = ROOT / "bots" / u.NAME
    if u.CHAIN not in ai_live.CASH or u.CHAIN not in ai_live.NATIVE_CG:
        assert not (d / "live").exists()
    assert u.CASH_OUT == u.WNATIVE and u.NO_EXIT == (u.WNATIVE,) and u.USDG not in u.NO_EXIT
    assert u.exits_for({}, u.WNATIVE, 0.0) == [[]]


def test_calldata_steps(u):
    """借りる → 承認 → 清算 → 売る → 替える。売る額は契約の残高に置き換わり、途中の通貨は全部 sweep に入る。"""
    me, coll, debt, mid, cash, who = A(0xEE), A(5), A(9), A(7), A(1), A(0xB0)
    data = u.run_data(me, u.POOL, coll, debt, who, 1000, [[A(0x51), 0, mid], [A(0x52), 0, debt]], 77, [[A(0x53), 0, cash]])
    assert data[:4] == u.S_RUN
    steps, profit, minp, sweep = decode([u.STEP, "address", "uint256", "address[]"], data[4:])
    assert (profit, minp) == (cash, 77) and set(sweep) == {coll, mid, debt}
    assert steps[0][0] == steps[0][1] == u.POOL.lower() and steps[0][4][:4] == u.S_FLASH
    to, asset, amt, params, _ = decode(["address", "address", "uint256", "bytes", "uint16"], steps[0][4][4:])
    assert (to, asset, amt) == (me, debt, 1000)
    inner = decode([u.STEP], params)[0]
    assert [s[4][:4] for s in inner] == [u.S_APPROVE, u.S_LIQCALL, u.S_SWAP, u.S_SWAP]
    assert decode(["address", "address", "address", "uint256", "bool"], inner[1][4][4:]) == (coll, debt, who, 1000, False)
    assert [s[2] for s in inner[2:]] == [coll, mid] and all(s[3] == 68 and s[0] == s[1] for s in inner[2:])
    assert decode(["address", "bool", "int256", "uint160", "bytes"], inner[2][4][4:])[1] is True          # 5 → 9 の向きではなく、5 → 7（小さい番地 → 大きい番地）
    assert steps[1][0] == A(0x53) and steps[1][2] == debt and decode(["address", "bool", "int256", "uint160", "bytes"], steps[1][4][4:])[1] is False
    m = u.run_data(me, A(0x99), coll, debt, who, 1000, [[A(0x52), 0, debt]], 0)
    steps, profit, minp, _ = decode([u.STEP, "address", "uint256", "address[]"], m[4:])
    assert profit == debt and minp == 1 and steps[0][4][:4] == u.S_MFLASH and steps[0][0] == A(0x99)
    tok, am, d = decode(["address", "uint256", "bytes"], steps[0][4][4:])
    assert (tok, am) == (debt, 1000) and decode(["address", u.STEP], d)[0] == debt


def test_lender_prefers_free_loan(u, monkeypatch):
    monkeypatch.setattr(u, "MORPHO", A(0x99))
    assert u.lender_for(A(9), 100, 100) == A(0x99) and u.lender_for(A(9), 101, 100) == u.POOL
    monkeypatch.setattr(u, "MORPHO", u.ZERO)
    assert u.lender_for(A(9), 1, 10 ** 30) == u.POOL


def test_reverts_are_named(u):
    def e(data):
        return u.RpcError({"message": "execution reverted", "data": "0x" + data.hex()})
    st = lambda i, d: u.E_STEP + encode(["uint256", "bytes"], [i, d])  # noqa: E731
    boom = bytes.fromhex("930bb771")
    assert u.classify_revert(e(st(0, st(1, boom)))) == ("sim_revert_protocol", "0x930bb771")
    assert u.classify_revert(e(st(0, st(2, boom)))) == ("sim_revert_swap", "0x930bb771")
    assert u.classify_revert(e(st(0, boom))) == ("sim_revert_swap", "repay_short:0x930bb771")
    assert u.classify_revert(e(st(1, boom))) == ("sim_revert_swap", "0x930bb771")
    assert u.classify_revert(e(boom)) == ("sim_revert_protocol", "0x930bb771")
    assert u.classify_revert(e(st(0, u.E_STEP + b"\1"))) [0] == "sim_revert_swap"        # 壊れた中身でも落ちない
    assert u.classify_revert(u.RpcError({"message": "rate limit"})) == ("rpc_denied", "rpc")


def test_unpriced_profit_is_zero(u):
    best, pair = {"paid": u.CASH_OUT}, {"debt": A(9), "debt_dec": 18}
    assert u.paid_usd(10 ** 20, best, pair, {}, 10 ** 8, 1.0) == 0
    assert u.paid_usd(10 ** u.CASH_DEC, best, pair, {u.CASH_OUT: 3 * 10 ** 8}, 10 ** 8, 1.0) == 3


def test_far_behind_scan_jumps(u, monkeypatch):
    monkeypatch.setattr(u, "get_logs", lambda f, t, timeout=30: [])
    s = {"fwd": 1000, "back": 1000, "back_floor": 1000}
    u.scan(s, 10_000_000, {"fail_kind": {}, "errors": 0})
    assert s["scan_jumped"] == 1 and s["fwd"] > 10_000_000 - u.FWD_START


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
    return env_for(u, chain, monkeypatch)


def env_for(u, chain, monkeypatch):
    """担保 C（18 桁・1 枚 100 ドル）、借入 D（6 桁・1 ドル）、受け取る通貨 K（18 桁・1 枚 100 ドル）。清算の上乗せ 10%。"""
    url, arts = chain
    me = _rpc(url, "eth_accounts", [])[0]
    sel = u.sel

    def tx(d):
        r = _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": me, "gas": hex(8_000_000), **d}]))
        assert r["status"] == "0x1"
        return r

    def d(name, types=(), args=()):
        return tx({"data": "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex()})["contractAddress"].lower()

    def t(to, sig, types=(), args=()):
        return tx({"to": to, "data": "0x" + (sel(sig) + encode(list(types), list(args))).hex()})

    def bal(tok, who):
        return int(_rpc(url, "eth_call", [{"to": tok, "data": "0x" + (sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)

    c, x, k = (d("Token", ["uint8"], [n]) for n in (18, 6, 18))
    pool, morpho = d("MockPool"), d("MockMorpho")
    ac, vd = d("Token", ["uint8"], [18]), d("Token", ["uint8"], [6])
    mint = lambda tok, to, a: t(tok, "mint(address,uint256)", ["address", "uint256"], [to, a])  # noqa: E731
    for asset, px, a, v in ((c, 100, ac, A(0)), (x, 1, d("Token", ["uint8"], [6]), vd), (k, 100, d("Token", ["uint8"], [18]), A(0))):
        t(pool, "addReserve(address,uint256,address,address)", ["address", "uint256", "address", "address"], [asset, px * 10 ** 8, a, v])
    # C 1 枚 → D 98 枚（2% の値下がり）。D 100 枚 → K 0.99 枚
    cl = lambda a, b, r: d("MockCLPool", ["address", "address", "uint256"], [a, b, r])  # noqa: E731
    p1, p2 = cl(c, x, 98 * E6), cl(x, k, 99 * E18 * E18 // (10_000 * E6))
    for tok, to, a in ((c, pool, 10 ** 6 * E18), (x, pool, 10 ** 6 * E6), (x, p1, 10 ** 6 * E6), (k, p2, 10 ** 6 * E18)):
        mint(tok, to, a)

    def multicall(calls, block="latest"):
        out = []
        for to, data in calls:
            try:
                out.append((True, u.call(to, bytes(data), block=block)))
            except u.RpcError:
                out.append((False, b""))
        return out

    for a, b in (("RELAY", url), ("POOL", pool), ("MORPHO", u.ZERO), ("CASH_OUT", k), ("CASH_DEC", 18), ("NO_EXIT", (k,)), ("multicall", multicall)):
        monkeypatch.setattr(u, a, b)
    who = A(0xB0B)
    mint(vd, who, 1000 * E6)
    mint(ac, who, 12 * E18)
    t(pool, "setUnhealthy(address,bool)", ["address", "bool"], [who, True])
    now = time.time()
    state = {"routes": {c + "|" + x: {"t": now, "r": [[[p1, 0, x]]]}, x + "|" + k: {"t": now, "r": [[[p2, 0, k]]]}}}
    pair = {"coll": c, "debt": x, "amount": 1000 * E6, "debt_dec": 6, "debt_usd": 1000.0, "coll_usd": 1200.0}
    return {"u": u, "url": url, "d": d, "t": t, "mint": mint, "bal": bal, "me": me, "c": c, "x": x, "k": k, "pool": pool, "morpho": morpho,
            "who": who, "state": state, "pair": pair, "p1": p1, "p2": p2, "tokens": (c, x, k)}


def go(env):
    rv, now = [], time.time()
    return env["u"].simulate(env["state"], env["who"], env["pair"], now, now + 60, rv), rv


def send(env, ex, data):
    return _receipt(env["url"], _rpc(env["url"], "eth_sendTransaction", [{"from": env["me"], "to": ex, "gas": hex(5_000_000), "data": "0x" + data.hex()}]))


@need_evm
def test_embedded_runtime_is_the_shared_executor(u, chain):
    """埋め込んだバイトコード＝ live/shared/Executor.sol を今コンパイルしたもの（owner の所だけ DRY_OWNER、末尾のメタデータは除く）。"""
    now, got = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    assert len(now) == len(got) > 4000
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
@pytest.mark.parametrize("free_loan", [False, True])
def test_simulated_profit_is_what_the_owner_really_gets(env, monkeypatch, free_loan):
    """試算の儲け（NoProfit の額）＝ 本当に置いた契約で owner の残高が増える額。契約には何も残らない。最低利益に 1 足りなければ全部取り消し。"""
    u = env["u"]
    if free_loan:
        env["mint"](env["x"], env["morpho"], 10 ** 6 * E6)
        monkeypatch.setattr(u, "MORPHO", env["morpho"])
    best, rv = go(env)
    assert best and best["amount"] == 1000 * E6 and best["sendable"] and best["paid"] == env["k"] and best["src"] == ("morpho" if free_loan else "pool")
    # 11 枚の担保 → 1,078 D。返す額は 1,000（Pool なら +0.5）。残り 78（77.5）→ K
    left = 78 * E6 if free_loan else 77_500_000
    assert abs(best["profit"] - left * 99 * E18 // (10_000 * E6)) < 10 ** 12
    gas, src = u.gas_of(best["data"])
    assert src == "estimate" and gas > 200_000
    ex, before = env["d"]("SharedExecutor", ["address"], [env["me"]]), env["bal"](env["k"], env["me"])
    args = (ex, best["lender"], env["c"], env["x"], env["who"], best["amount"], best["route"])
    with pytest.raises(RuntimeError):
        _rpc(env["url"], "eth_call", [{"from": env["me"], "to": ex, "data": "0x" + u.run_data(*args, best["profit"] + 1, best["exit"]).hex()}, "latest"])
    r = send(env, ex, u.run_data(*args, best["profit"], best["exit"]))
    assert r["status"] == "0x1" and env["bal"](env["k"], env["me"]) - before == best["profit"]
    assert all(env["bal"](tok, ex) == 0 for tok in env["tokens"])


@need_evm
def test_healthy_or_unprofitable_is_refused(env):
    u = env["u"]
    bad = env["d"]("MockCLPool", ["address", "address", "uint256"], [env["c"], env["x"], 80 * E6])      # 20% 安くしか売れない → 返せない
    env["mint"](env["x"], bad, 10 ** 6 * E6)
    env["state"]["routes"][env["c"] + "|" + env["x"]]["r"] = [[[bad, 0, env["x"]]]]
    best, rv = go(env)
    assert best is None and {k for k, _ in rv} == {"sim_revert_swap"} and all(n.startswith("repay_short") for _, n in rv)
    env["t"](env["pool"], "setUnhealthy(address,bool)", ["address", "bool"], [env["who"], False])
    best, rv = go(env)
    assert best is None and {k for k, _ in rv} == {"sim_revert_protocol"}
    ex = env["d"]("SharedExecutor", ["address"], [A(0x1234)])       # owner でない人は呼べない
    with pytest.raises(RuntimeError):
        _rpc(env["url"], "eth_call", [{"from": env["me"], "to": ex, "data": "0x" + u.run_data(ex, env["pool"], env["c"], env["x"], env["who"], 1, []).hex()}, "latest"])


@need_evm
def test_unsold_collateral_is_visible_to_the_trap_check(env):
    """売り切れないプール：売れ残った担保は契約に黙って残らず、owner に送られる（＝送る係の閉じ込めの確認が見て止められる）。"""
    u = env["u"]
    half = env["d"]("MockHalfPool", ["address", "address"], [env["c"], env["x"]])
    env["mint"](env["x"], half, 10 ** 24)
    ex, before = env["d"]("SharedExecutor", ["address"], [env["me"]]), env["bal"](env["c"], env["me"])
    r = send(env, ex, u.run_data(ex, env["pool"], env["c"], env["x"], env["who"], 100 * E6, [[half, 0, env["x"]]], 1))
    assert r["status"] == "0x1" and env["bal"](env["c"], env["me"]) > before
    assert all(env["bal"](tok, ex) == 0 for tok in env["tokens"])


@need_evm
@pytest.mark.parametrize("deployed", [False, True])
def test_whole_step_counts_once_and_sends_only_with_an_executor(env, monkeypatch, deployed):
    """1 回分を通しで流す：プラスは 1 回だけ数え、依頼は共有の契約があるときだけ 1 回出す。後から置かれたら、続いている機会の依頼も出す。"""
    u = env["u"]
    for a, b in (("get_logs", lambda f, t, timeout=30: []), ("SEED_USERS", (env["who"],)), ("WNATIVE", env["k"]), ("STABLES", (env["x"],)), ("NATIVE_MIN_USD", 0),
                 ("routes_for", lambda s, a, b, n: env["state"]["routes"].get(a + "|" + b, {"r": []})["r"])):
        monkeypatch.setattr(u, a, b)
    ex = A(0xABCD)
    u.RUNNER_CTX = {"executors": {u.CHAIN: ex} if deployed else {}}
    st = {}
    r = u.step(st)
    assert "last_error" not in r and r["errors"] == 0, r
    assert r["sim_positive_step"] == 1 and r["est_net_usd"] > 50, {k: r.get(k) for k in ("fail_kind", "revert_detail", "candidates", "native_usd", "unhealthy_accounts", "error_detail", "gas_price_gwei")}
    assert len(r.get("intents", [])) == int(deployed)
    if deployed:
        steps, profit, minp, _ = decode([u.STEP, "address", "uint256", "address[]"], bytes.fromhex(r["intents"][0]["data"][10:]))
        assert profit == env["k"] and minp > 10 ** 17 and decode(["address"], steps[0][4][4:36])[0] == ex
    r = u.step(st)
    assert r["sim_positive_step"] == 0 and not r.get("intents")
    u.RUNNER_CTX = {"executors": {u.CHAIN: ex}}
    r = u.step(st)
    assert r["sim_positive_step"] == 0 and len(r.get("intents", [])) == int(not deployed)


# ---------- この単位だけの設定 ----------

def test_config_is_the_layerbank_market():
    u = load(UNITS[0])
    assert u.POOL == "0x433e21dc2bf027910b1635653c2eb630bc7dad43" and u.CHAIN == "robinhood" and u.INTERVAL_SEC == 60
    assert u.WNATIVE == "0x0bd7d308f8e1639fab988df18a8011f41eacad73" and u.USDG == "0x5fc5360d0400a0fd4f2af552add042d716f1d168" == u.USDC
    assert u.MORPHO == "0x9d53d5e3bd5e8d4cbfa6db1ca238aea02e651010" and u.V3_FACTORIES == ("0x1f7d7550b1b028f7571e69a784071f0205fd2efa",)
    assert u.V2_FACTORIES == () and u.ALG_FACTORIES == () and u.CL_FACTORY == u.ZERO and u.SYNC_FACTORY == u.ZERO      # 共有の契約の手順は v3 型の swap だけ
    for a in (u.POOL, u.WNATIVE, u.USDG, u.BTC_LIKE, u.MORPHO, *u.STOCK_LIKE, *u.SEED_USERS, *u.V3_FACTORIES):
        assert a == a.lower() and len(a) == 42
    assert u.EARNERS == () and u.EVIDENCE_POOLS == ()          # この Pool の清算はまだ 0 件
    man = (ROOT / "bots" / u.NAME / "manifest.yaml").read_text(encoding="utf-8")
    assert len(u.EVIDENCE_TX) == 66 and u.EVIDENCE_TX in man and "unverified:" in man and "builder-fable-pc-20261225-0215-layerbank-robinhood" in man
    known = {}
    u.apply_seed({"back_floor": 0}, known)
    assert known == {}                                          # 前もっての一覧は無い（SEED_USERS の 1 人は scan が入れる）
    assert u.NATIVE_MIN_USD >= 100 and u.SIM_GAS == 3_000_000 and u.LOG_CHUNK <= 20_000


def test_seed_user_is_known_after_the_first_scan(monkeypatch):
    u = load(UNITS[0])
    monkeypatch.setattr(u, "get_logs", lambda f, t, timeout=30: [])
    s = {}
    u.scan(s, 145_000_000, {"fail_kind": {}, "errors": 0})
    assert u.SEED_USERS[0] in s["borrowers"] and s["back_floor"] == 0      # チェーンの始まりまでさかのぼる


def test_pool_queries_use_only_the_uniswap_v3_factory():
    u = load(UNITS[0])
    qs = u.pool_queries(u.WNATIVE, u.USDG, {"factories": [], "fees": list(u.V3_FEES)})
    ab = encode(["address", "address"], [u.WNATIVE, u.USDG])
    assert [(f, d, k) for f, d, k in qs] == [(u.V3_FACTORIES[0], u.S_V3POOL + ab + encode(["uint24"], [fee]), 0) for fee in (100, 500, 3000, 10000)]
    assert u.S_V3POOL.hex() == "1698ee82"


def test_no_evidence_pools_means_venues_come_from_the_factory(monkeypatch):
    """相手のプールが無い市場：load_venues は何も呼ばずに空を返し、道は工場の getPool から作る（深い順）。"""
    u = load(UNITS[0])
    pool_a, pool_b = A(0xA1), A(0xB2)

    def multicall(calls, block="latest"):
        out = []
        for to, d in calls:
            d = bytes(d)
            if d[:4] == u.S_V3POOL:
                fee = decode(["address", "address", "uint24"], d[4:])[2]
                out.append((True, u.addr_word({500: pool_a, 3000: pool_b}.get(fee, u.ZERO))))
            elif d[:4] == u.S_BALANCE:
                out.append((True, encode(["uint256"], [{pool_a: 5, pool_b: 9}[decode(["address"], d[4:])[0]]])))
            else:
                out.append((False, b""))
        return out
    monkeypatch.setattr(u, "multicall", multicall)
    v = u.load_venues({}, 1000.0)
    assert v["pools"] == {} and v["factories"] == []
    r = u.find_routes(u.WNATIVE, u.USDG, v)
    assert [x[0][0] for x in r] == [pool_b, pool_a] and all(x[0][2] == u.USDG for x in r)


def test_flash_from_the_pool_is_named_when_morpho_is_short():
    """Pool のフラッシュは止まっている（設定の 63 ビット目が 0）。Morpho に足りなければ Pool に聞き、Aave のエラー "91" が理由に出る。"""
    u = load(UNITS[0])
    assert u.lender_for(u.USDG, 100, 100) == u.MORPHO and u.lender_for(u.USDG, 101, 100) == u.POOL
    usdg_conf = 0x100000000000000000000003e800089544000089544007d005062a3021341f40       # 答え scout-pc-20261224-1758-layerbank-robinhood-4 の getReserveData の 1 語目
    weth_conf = 0x100000000000000000000003e8000000bb8000000bb807d005122a301d4c1b58
    for conf, lt, dec in ((usdg_conf, 8500, 6), (weth_conf, 7500, 18)):
        assert (conf >> 63) & 1 == 0 and (conf >> 56) & 1 == 1 and (conf >> 58) & 1 == 1      # フラッシュ不可・有効・借りられる
        assert (conf >> 16) & 0xFFFF == lt and (conf >> 48) & 0xFF == dec and (conf >> 32) & 0xFFFF == 10800


def test_shared_executor_answers_the_callbacks_used_here():
    u = load(UNITS[0])
    for sig in ("uniswapV3SwapCallback(int256,int256,bytes)", "onMorphoFlashLoan(uint256,bytes)", "executeOperation(address,uint256,uint256,address,bytes)"):
        assert u.sel(sig).hex() in u.RUNTIME, sig

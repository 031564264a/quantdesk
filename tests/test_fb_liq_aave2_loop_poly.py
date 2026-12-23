"""bots/fb_liq_aave2_loop_poly のテスト：割れる時刻の計算・割れる直前の試算・道の選び方と、契約（利益・返済・最低利益に届かないときの取り消し）を anvil の偽のプールで確かめる。
借り手の読み方・依頼の出し方は写し元 fb_liq_aave2_curve_poly・fb_liq_aave2_poly_3f4a のテストが確かめている形のまま。"""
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

UNIT = "fb_liq_aave2_loop_poly"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin", Path.home() / ".local" / "bin"):
        for n in (name, name + ".exe"):
            if (d / n).exists():
                return str(d / n)
    return shutil.which(name)


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()
ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")
E18 = 10 ** 18


def A(n):
    return "0x%040x" % n


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True, encoding="utf-8").stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


# ---------- anvil：埋め込んだバイトコードそのものを試算する ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def _receipt(url, h):
    for _ in range(100):
        r = _rpc(url, "eth_getTransactionReceipt", [h])
        if r:
            return r
        time.sleep(0.05)
    raise TimeoutError


@pytest.fixture(scope="module")
def env():
    """WETH 1 個 = 2,000 ドル。Curve では am3CRV 1 個（1.1 ドル分）が 0.0006 WETH（1.2 ドル分）に替わる＝約 9% 得。alice は割れている、bob は 1 時間後に利息で割れる、carol は健全。"""
    arts = {**solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol"), **solc_json(UNITDIR / "live" / "Contract.sol")}
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    url = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            _rpc(url, "eth_chainId", [])
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    try:
        admin = _rpc(url, "eth_accounts", [])[0]

        def d(name, types=(), args=()):
            code = "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex()
            r = _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": admin, "data": code, "gas": hex(6_000_000)}]))
            assert r["status"] == "0x1"
            return r["contractAddress"].lower()

        def t(to, sig, types=(), args=()):
            data = "0x" + (u.sel(sig) + encode(list(types), list(args))).hex()
            return _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": admin, "to": to, "data": data, "gas": hex(5_000_000)}]))

        usdc, usdt, dai, lp = (d("Token", ["uint8"], [n]) for n in (6, 6, 6, 18))
        weth, wbtc = d("Token", ["uint8"], [18]), d("Token", ["uint8"], [8])
        a_usdc, v_usdc, a_usdt, v_usdt, a_weth, v_weth, a_wbtc = (d("Token", ["uint8"], [n]) for n in (6, 6, 6, 6, 18, 18, 8))
        pool, v3, morpho, vault = d("MockPool"), d("MockPool"), d("MockMorpho"), d("MockVault")
        add = lambda a, px, at, vt: t(pool, "addReserve(address,uint256,address,address)", ["address", "uint256", "address", "address"], [a, px, at, vt])  # noqa: E731
        for tok, px, at, vt in ((usdc, 10 ** 8, a_usdc, v_usdc), (usdt, 10 ** 8, a_usdt, v_usdt), (weth, 2000 * 10 ** 8, a_weth, v_weth)):
            add(tok, px, at, vt)
        tri = d("MockTri", ["address", "address", "address", "uint256", "uint256"], [lp, a_wbtc, a_weth, 10 ** 3, 6 * 10 ** 14])
        a3 = d("MockA3", ["address"] * 4, [lp, dai, a_usdc, a_usdt])
        cl = d("MockCLPool", ["address", "address", "uint256"], [weth, usdc, 2000 * 10 ** 6])     # WETH 1 個 = 2,000 USDC
        mint = lambda tok, to, amt: t(tok, "mint(address,uint256)", ["address", "uint256"], [to, amt])  # noqa: E731
        for to in (pool, v3, cl, vault):
            mint(usdc, to, 10 ** 13)
        mint(usdc, morpho, 100 * 10 ** 6)             # Morpho は 100 しか貸せない（大口は Aave v3 から）
        mint(weth, pool, 10 ** 24)
        mint(lp, tri, 10 ** 26)
        mint(lp, a3, 10 ** 26)
        mint(a_weth, tri, 10 ** 24)
        alice, bob, carol = A(0xA11CE), A(0xB0B), A(0xCA401)
        for who in (alice, bob, carol):
            mint(v_usdc, who, 9000 * 10 ** 6)
            mint(a_usdc, who, 11000 * 10 ** 6)
        t(pool, "setUnhealthy(address,bool)", ["address", "bool"], [alice, True])
        now = int(_rpc(url, "eth_getBlockByNumber", ["latest", False])["timestamp"], 16)
        t(pool, "setOpensAt(address,uint256)", ["address", "uint256"], [bob, now + 3600])
        live = d("AaveLoopLiquidator", ["address"] * 5, [admin, pool, morpho, vault, v3])
        yield {"url": url, "admin": admin, "send": t, "usdc": usdc, "usdt": usdt, "weth": weth, "a_usdc": a_usdc, "a_weth": a_weth, "lp": lp, "pool": pool, "v3": v3, "morpho": morpho,
               "vault": vault, "tri": tri, "a3": a3, "cl": cl, "alice": alice, "bob": bob, "carol": carol, "live": live, "opens": now + 3600, "mc": d("MockMulticall")}
    finally:
        p.terminate()


def _point(mp, env):
    for k, v in (("RELAY", env["url"]), ("POOL", env["pool"]), ("MORPHO", env["morpho"]), ("VAULT", env["vault"]), ("LENDER", env["v3"]), ("TRI", env["tri"]),
                 ("A3", env["a3"]), ("AM3CRV", env["lp"]), ("MULTICALL3", env["mc"]), ("COLLS", {env["usdc"]: 41}), ("OUTS", {env["usdc"]: 0, env["weth"]: 0}),
                 ("LEGS", ((env["weth"], 52, env["a_weth"]),))):
        mp.setattr(u, k, v)
    mp.setattr(u, "direct_pools", lambda a, b: [(env["cl"], 0)])


def _bal(env, tok, who):
    return int(_rpc(env["url"], "eth_call", [{"to": tok, "data": "0x" + (u.S_BALANCE + encode(["address"], [who])).hex()}, "latest"]), 16)


def _route(env):
    return [(env["a3"], 41, env["lp"]), (env["tri"], 52, env["a_weth"]), (env["pool"], 60, env["weth"]), (env["cl"], 0, env["usdc"])]


# 返済 9,000 → 預かり証 9,900 → am3CRV 9,000 → 0.0006 ずつで 5.4 WETH → 10,800 USDC → 利益 1,800（引き出すだけなら 900）
PROFIT, PLAIN = 1800 * 10 ** 6, 900 * 10 ** 6


@need_evm
def test_exact_profit_against_plain_withdrawal(env, monkeypatch):
    _point(monkeypatch, env)
    sim = lambda src, amt, route, who="alice", at=None: decode(["uint256"], u.call(u.DRY_ADDR, u.liq_data(src, env["usdc"], env["usdc"], env[who], amt, route), frm=u.DRY_OWNER, override=u.dry_override(), at=at))[0]  # noqa: E731
    assert abs(sim(1, 9000 * 10 ** 6, _route(env)) - PROFIT) <= 2 and sim(1, 9000 * 10 ** 6, []) == PLAIN
    assert abs(sim(2, 9000 * 10 ** 6, _route(env)) - PROFIT + 4_500_000) <= 2                    # Aave v3 の手数料 0.05%
    for who, at in (("carol", None), ("bob", None), ("bob", env["opens"] - 5)):                  # 健全な人・まだ割れない人は取れない
        with pytest.raises(u.RpcError):
            sim(1, 9000 * 10 ** 6, _route(env), who, at)
    assert abs(sim(1, 9000 * 10 ** 6, _route(env), "bob", env["opens"] + 1) - PROFIT) <= 2       # 時刻だけ進めれば通る
    with pytest.raises(u.RpcError):                                                              # 引き出し（60）は清算するプールからだけ
        sim(1, 9000 * 10 ** 6, [*_route(env)[:2], (env["v3"], 60, env["weth"]), _route(env)[3]])


@need_evm
def test_forecast_finds_the_crossing_time(env, monkeypatch):
    _point(monkeypatch, env)
    st = {"hf": {env["bob"]: [90 * 10 ** 8, 10 ** 18 + 1], env["carol"]: [90 * 10 ** 8, 10 ** 18 + 1], env["alice"]: [90 * 10 ** 8, 9 * 10 ** 17]}, "unit": 10 ** 8, "base_usd": 1.0}
    now = env["opens"] - 3600
    u.forecast(st, now)
    assert [d["user"] for d in st["due"]] == [env["bob"]] and abs(st["due"][0]["due_at"] - env["opens"]) <= 1 and st["due"][0]["debt_usd"] == 90.0
    st["due"] = []
    u.forecast(st, now + 60)                    # 10 分に 1 回だけ
    assert st["due"] == []


@need_evm
def test_step_tries_the_next_block_time_before_the_crossing(env, monkeypatch):
    """割れる 2 分前から、次のブロックの時刻で試す。通れば依頼を出し、まだなら失敗に数えない。"""
    _point(monkeypatch, env)
    ts = int(_rpc(env["url"], "eth_getBlockByNumber", ["latest", False])["timestamp"], 16)
    monkeypatch.setattr(u, "scan", lambda st, head, res: [])
    monkeypatch.setattr(u, "base_and_native", lambda px, unit: (1.0, 0.05))
    monkeypatch.setattr(u, "forecast", lambda st, now: None)
    row = {"user": env["bob"], "due_at": time.time() + 30, "hf": 1.0, "debt_usd": 90.0}
    st = {"borrowers": {env["bob"]: 0}, "due": [row], "base_usd": 1.0}
    monkeypatch.setattr(u, "BLOCK_STEP", env["opens"] - ts - 100)
    r = u.step(st)
    assert r["errors"] == 0 and r["opportunities"] == 0 and r["candidates"][0]["result"] == "not_yet" and "intents" not in r and not st["skip"], r
    monkeypatch.setattr(u, "BLOCK_STEP", env["opens"] - ts + 1)
    r = u.step(st)
    c = r["candidates"][0]
    assert c.get("result") == "sim_ok", r
    assert r["sim_positive_step"] == 1 and c["pre_open"] == 1 and c["hops"] == 4 and abs(c["profit_usd"] - 1800) < 0.1 and c["gas_src"] == "fallback"
    assert len(r["intents"]) == 1 and r["intents"][0]["chain"] == "polygon" and r["interest_due"] == [row]
    row["due_at"] = time.time() + 1000                 # まだ遠い人は試さない
    assert u.step(st)["fail_kind"] == {"no_opportunity": 1}


@need_evm
def test_deployed_contract_pays_owner_and_reverts_below_min(env, monkeypatch):
    """本物の取引として送る：最低利益に 1 足りなければ取り消し、足りれば利益だけが owner に届き、契約には何も残らない。"""
    _point(monkeypatch, env)
    amt = 900 * 10 ** 6
    data = lambda m: "0x" + u.liq_data(2, env["usdc"], env["usdc"], env["alice"], amt, _route(env), m).hex()  # noqa: E731
    send = lambda m, frm=None: _receipt(env["url"], _rpc(env["url"], "eth_sendTransaction", [{"from": frm or env["admin"], "to": env["live"], "gas": hex(5_000_000), "data": data(m)}]))  # noqa: E731
    want = decode(["uint256"], u.call(u.DRY_ADDR, bytes.fromhex(data(0)[2:]), frm=u.DRY_OWNER, override=u.dry_override()))[0]
    assert abs(want - 180 * 10 ** 6 + 450_000) <= 2
    before = (_bal(env, env["usdc"], env["admin"]), _bal(env, env["a_usdc"], env["alice"]))
    assert send(want + 1)["status"] == "0x0" and (_bal(env, env["usdc"], env["admin"]), _bal(env, env["a_usdc"], env["alice"])) == before
    assert send(0, _rpc(env["url"], "eth_accounts", [])[1])["status"] == "0x0"                 # owner 以外は呼べない
    lent = _bal(env, env["usdc"], env["v3"])
    assert send(want)["status"] == "0x1" and _bal(env, env["usdc"], env["admin"]) == before[0] + want and _bal(env, env["usdc"], env["v3"]) == lent + 450_000
    assert all(_bal(env, env[k], env["live"]) == 0 for k in ("usdc", "weth", "a_usdc", "a_weth", "lp"))
    for fn, ty, args in (("executeOperation(address,uint256,uint256,address,bytes)", ["address", "uint256", "uint256", "address", "bytes"], [env["usdc"], 1, 0, env["live"], b""]),
                         ("onMorphoFlashLoan(uint256,bytes)", ["uint256", "bytes"], [1, b""]), ("uniswapV3SwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 0, b""])):
        assert env["send"](env["live"], fn, ty, args)["status"] == "0x0"                       # コールバックを外から直接呼んでも断る


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["AaveLoopLiquidator"]["bin-runtime"]
    assert len(now) > 2000 and u.RUNTIME[2:-106] == now[:-106]


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    import yaml
    from agents_ds.builder import check_code
    from live.ai_live import static_check
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == [] and "8545/live" not in src and "8545/paper/polygon" in src
    m = yaml.safe_load((UNITDIR / "manifest.yaml").read_text(encoding="utf-8"))
    y = yaml.safe_load((UNITDIR / "live" / "live.yaml").read_text(encoding="utf-8"))
    assert m["name"] == UNIT and m["interval_sec"] == u.INTERVAL_SEC and m["guarantor"] == y["guarantor"] == "atomic_revert"
    assert y["entry"] == "liquidate" and y["contract"] == "AaveLoopLiquidator" and y["chains"] == ["polygon"]
    raw = (UNITDIR / "live" / "live.yaml").read_text(encoding="utf-8").lower()
    assert all(a.lower() in raw for a in (u.POOL, u.MORPHO, u.VAULT, u.LENDER))
    assert static_check((UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8"), "liquidate") == []


def test_step_returns_required_keys_when_rpc_is_down(monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("down")))
    r = u.step({})
    assert all(k in r for k in REQUIRED) and r["errors"] >= 1 and r["positive"] == 0


def test_pick_pair_and_routes(monkeypatch):
    usdc, usdt, pol = "0x2791bca1f2de4661ed88a30c99a7a9449aa84174", "0xc2132d05d31c914a87c6611c10748aeb04b58e8f", u.WNATIVE.lower()
    px = {usdc: E18 // 1500, usdt: E18 // 1500, u.WETH_: E18, pol: E18 // 25_000}
    p = lambda a, dec, coll, debt: {"asset": a, "dec": dec, "coll": coll, "debt": debt}  # noqa: E731
    pos = [p(pol, 18, 10 ** 24, 10 ** 24), p(u.WETH_, 18, 9 * E18, 0), p(usdc, 6, 500 * 10 ** 6, 400 * 10 ** 6), p(usdt, 6, 10 ** 6, 0)]
    got = u.pick_pair(pos, px, E18, 1500.0)
    assert (got["coll"], got["debt"], got["amount"]) == (usdc, usdc, 400 * 10 ** 6)             # WETH・WPOL の担保は選ばない（ほかの単位が見る）
    assert u.pick_pair(pos[:2], px, E18, 1500.0) is None
    monkeypatch.setattr(u, "direct_pools", lambda a, b: [(A(7), 0), (A(8), 3), (A(9), 3)])
    r = u.find_routes(usdc, usdc)
    assert r[0] == [] and len(r) == 5 <= u.MAX_ROUTES and all(x[0] == [u.A3, 41, u.AM3CRV] and x[2][:2] == [u.POOL, 60] and x[-1][2] == usdc and len(x) == 4 for x in r[1:])
    r = u.find_routes(usdt, u.WETH_)
    assert [] not in r and r[0] == [[u.A3, 42, u.AM3CRV], [u.TRI, 52, u.AMWETH], [u.POOL, 60, u.WETH_]]      # WETH の借金なら引き出した WETH をそのまま返す


def test_fail_wait_is_short_only_for_fresh_big_debts():
    st = {}
    assert u.fail_wait(st, "a", 100.0, 1000) == u.SKIP_FAIL_SEC and not st.get("since")
    assert u.fail_wait(st, "a", 9000.0, 1000) == u.FRESH_RETRY_SEC == u.fail_wait(st, "a", 9000.0, 1000 + u.FRESH_FOR_SEC - 1)
    assert u.fail_wait(st, "a", 9000.0, 1001 + u.FRESH_FOR_SEC) == u.SKIP_FAIL_SEC
    assert u.fail_wait(st, "a", 9000.0, 99_999) == u.FRESH_RETRY_SEC

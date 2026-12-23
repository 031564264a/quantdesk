"""bots/fb_liq_aave2_curve_poly のテスト：預かり証を Curve で売る道の選び方と、契約（利益・返済・最低利益に届かないときの取り消し）を anvil の偽のプールで確かめる。
借り手の読み方・依頼の出し方は写し元 fb_liq_aave2_poly_3f4a のテストが確かめている形のまま。"""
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

UNIT = "fb_liq_aave2_curve_poly"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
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
                         capture_output=True, text=True, check=True).stdout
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
    """偽の Aave v2・Aave v3・Morpho・Balancer・aTriCrypto・Curve の aave プール。WETH 1 個 = 2,000 ドル、Curve では 2,200 ドル分で売れる。"""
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
        add(usdc, 10 ** 8, a_usdc, v_usdc)
        add(usdt, 10 ** 8, a_usdt, v_usdt)
        add(weth, 2000 * 10 ** 8, a_weth, v_weth)
        tri = d("MockTri", ["address", "address", "address", "uint256", "uint256"], [lp, a_wbtc, a_weth, 50_000 * 10 ** 28, 2000 * E18])
        a3 = d("MockA3", ["address"] * 4, [lp, dai, usdc, usdt])
        cl = d("MockCLPool", ["address", "address", "uint256"], [usdt, usdc, E18])       # USDT 1 = USDC 1
        mint = lambda tok, to, amt: t(tok, "mint(address,uint256)", ["address", "uint256"], [to, amt])  # noqa: E731
        for tok in (usdc, usdt):
            for to in (pool, v3, a3, cl):
                mint(tok, to, 10 ** 13)
        mint(usdc, morpho, 100 * 10 ** 6)             # Morpho は 100 しか貸せない（大口は Aave v3 から）
        mint(usdc, vault, 10 ** 13)
        mint(lp, tri, 10 ** 26)
        alice, carol = A(0xA11CE), A(0xCA401)
        for who in (alice, carol):
            mint(v_usdc, who, 9000 * 10 ** 6)
            mint(a_weth, who, 5 * E18)
        t(pool, "setUnhealthy(address,bool)", ["address", "bool"], [alice, True])
        live = d("AaveCurveLiquidator", ["address"] * 5, [admin, pool, morpho, vault, v3])
        yield {"url": url, "admin": admin, "send": t, "usdc": usdc, "usdt": usdt, "weth": weth, "a_weth": a_weth, "lp": lp, "pool": pool, "v3": v3, "morpho": morpho,
               "vault": vault, "tri": tri, "a3": a3, "cl": cl, "alice": alice, "carol": carol, "live": live, "mc": d("MockMulticall")}
    finally:
        p.terminate()


def _point(mp, env):
    for k, v in (("RELAY", env["url"]), ("POOL", env["pool"]), ("MORPHO", env["morpho"]), ("VAULT", env["vault"]), ("LENDER", env["v3"]), ("TRI", env["tri"]),
                 ("A3", env["a3"]), ("AM3CRV", env["lp"]), ("MULTICALL3", env["mc"]), ("COLLS", {env["weth"]: 12}), ("OUTS", {env["usdc"]: 21, env["usdt"]: 22})):
        mp.setattr(u, k, v)
    mp.setattr(u, "direct_pools", lambda a, b: [(env["cl"], 0)])


def _bal(env, tok, who):
    return int(_rpc(env["url"], "eth_call", [{"to": tok, "data": "0x" + (u.S_BALANCE + encode(["address"], [who])).hex()}, "latest"]), 16)


def _route(env, via="usdc"):
    r = [(env["tri"], 12, env["lp"]), (env["a3"], 21 if via == "usdc" else 22, env[via])]
    return r + ([(env["cl"], 0, env["usdc"])] if via != "usdc" else [])


# 返済 9,000 → 預かり証 9,000 × 1.1 ÷ 2,000 = 4.95 個 → am3CRV 9,900 → 1.1 ドルずつで 10,890 USDC → 利益 1,890
PROFIT = 1890 * 10 ** 6


@need_evm
def test_exact_profit_for_each_lender(env, monkeypatch):
    _point(monkeypatch, env)
    sim = lambda src, amt, route: decode(["uint256"], u.call(u.DRY_ADDR, u.liq_data(src, env["weth"], env["usdc"], env["alice"], amt, route), frm=u.DRY_OWNER, override=u.dry_override()))[0]  # noqa: E731
    assert sim(1, 9000 * 10 ** 6, _route(env)) == PROFIT
    assert sim(2, 9000 * 10 ** 6, _route(env)) == PROFIT - 4_500_000                     # Aave v3 の手数料 0.05%
    assert sim(2, 9000 * 10 ** 6, _route(env, "usdt")) == PROFIT - 4_500_000             # USDT で引き出してから USDC に替える 3 段
    with pytest.raises(u.RpcError):
        sim(0, 9000 * 10 ** 6, _route(env))                                              # Morpho は残高が足りない
    assert sim(0, 100 * 10 ** 6, _route(env)) == 21 * 10 ** 6


@need_evm
def test_simulate_picks_lender_route_and_amount(env, monkeypatch):
    _point(monkeypatch, env)
    pair = {"coll": env["weth"], "debt": env["usdc"], "amount": 9000 * 10 ** 6, "debt_dec": 6, "debt_usd": 9000.0}
    head, st, rev = _rpc(env["url"], "eth_blockNumber", []), {}, []
    best = u.simulate(st, env["alice"], pair, time.time(), time.time() + 60, rev)
    assert best["profit"] == PROFIT and best["src"] == 1 and best["amount"] == 9000 * 10 ** 6 and len(best["route"]) == 2      # 手数料の無い Balancer に替えた
    assert len(st["routes"][env["weth"] + "|" + env["usdc"]]["r"]) == 2 and _rpc(env["url"], "eth_blockNumber", []) == head
    gas, src = u.gas_of(best["data"])
    assert src == "estimate" and 200_000 < gas < 1_500_000
    # 健全な人は取れない
    rev = []
    assert u.simulate(st, env["carol"], pair, time.time(), time.time() + 60, rev) is None and {k for k, _ in rev} == {"sim_revert_protocol"}
    # Aave v3 が貸せなくても、ほかの貸し手の小さい額で見つける
    monkeypatch.setattr(u, "LENDER", A(0xDEAD))
    got = u.simulate(st, env["alice"], pair, time.time(), time.time() + 60, [])
    assert got["src"] in (0, 1) and got["profit"] > 0


@need_evm
def test_deployed_contract_pays_owner_and_reverts_below_min(env, monkeypatch):
    """本物の取引として送る：最低利益に 1 足りなければ取り消し、足りれば利益だけが owner に届き、契約には何も残らない。"""
    _point(monkeypatch, env)
    send = lambda src, m, frm=None: _receipt(env["url"], _rpc(env["url"], "eth_sendTransaction", [{"from": frm or env["admin"], "to": env["live"], "gas": hex(5_000_000),  # noqa: E731
                                             "data": "0x" + u.liq_data(src, env["weth"], env["usdc"], env["alice"], 900 * 10 ** 6, _route(env), m).hex()}]))
    want = 189 * 10 ** 6 - 450_000
    b0, debt0 = _bal(env, env["usdc"], env["admin"]), _bal(env, env["a_weth"], env["alice"])
    assert send(2, want + 1)["status"] == "0x0" and _bal(env, env["usdc"], env["admin"]) == b0 and _bal(env, env["a_weth"], env["alice"]) == debt0
    other = _rpc(env["url"], "eth_accounts", [])[1]
    assert send(2, 0, other)["status"] == "0x0"                          # owner 以外は呼べない
    r = send(2, want)
    assert r["status"] == "0x1" and _bal(env, env["usdc"], env["admin"]) == b0 + want
    assert all(_bal(env, env[k], env["live"]) == 0 for k in ("usdc", "weth", "a_weth", "lp"))
    # 貸し手のコールバックを外から直接呼んでも断る
    for fn, ty, args in (("executeOperation(address,uint256,uint256,address,bytes)", ["address", "uint256", "uint256", "address", "bytes"], [env["usdc"], 1, 0, env["live"], b""]),
                         ("onMorphoFlashLoan(uint256,bytes)", ["uint256", "bytes"], [1, b""]), ("uniswapV3SwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 0, b""])):
        assert env["send"](env["live"], fn, ty, args)["status"] == "0x0"


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["AaveCurveLiquidator"]["bin-runtime"]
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
    assert y["entry"] == "liquidate" and y["contract"] == "AaveCurveLiquidator" and y["chains"] == ["polygon"]
    raw = (UNITDIR / "live" / "live.yaml").read_text(encoding="utf-8").lower()
    assert all(a.lower() in raw for a in (u.POOL, u.MORPHO, u.VAULT, u.LENDER))
    assert static_check((UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8"), "liquidate") == []


def test_step_returns_required_keys_when_rpc_is_down(monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("down")))
    r = u.step({})
    assert all(k in r for k in REQUIRED) and r["errors"] >= 1 and r["positive"] == 0


def test_pick_pair_only_takes_what_curve_can_sell():
    wbtc, weth, usdt = (k for k in ("0x1bfd67037b42cf73acf2047067bd4f2c47d9bfd6", "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619", "0xc2132d05d31c914a87c6611c10748aeb04b58e8f"))
    pol = u.WNATIVE.lower()
    px = {wbtc: 30 * E18, weth: E18, usdt: E18 // 1500, pol: E18 // 25_000}
    p = lambda a, dec, coll, debt: {"asset": a, "dec": dec, "coll": coll, "debt": debt}  # noqa: E731
    pos = [p(pol, 18, 10 ** 24, 10 ** 24), p(weth, 18, 2 * E18, 0), p(wbtc, 8, 10 ** 7, 0), p(usdt, 6, 0, 1000 * 10 ** 6)]
    got = u.pick_pair(pos, px, E18, 1500.0)
    assert (got["coll"], got["debt"], got["amount"]) == (wbtc, usdt, 1000 * 10 ** 6)      # WPOL の方が大きくても選ばない
    assert u.pick_pair(pos[:1] + pos[3:], px, E18, 1500.0) is None and u.pick_pair(pos[:3], px, E18, 1500.0) is None


def test_routes_start_with_the_receipt_token(monkeypatch):
    monkeypatch.setattr(u, "direct_pools", lambda a, b: [(A(7), 0), (A(8), 3), (A(9), 3)])
    usdce = "0x2791bca1f2de4661ed88a30c99a7a9449aa84174"
    r = u.find_routes("0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619", usdce)
    assert len(r) == 5 <= u.MAX_ROUTES and all(x[0] == [u.TRI, 12, u.AM3CRV] and x[1][0] == u.A3 and x[-1][2] == usdce for x in r)
    assert r[0][1][1] == 21 and {x[1][1] for x in r[1:]} == {20, 22}


def test_probe_splits_when_gas_is_refused(monkeypatch):
    seen = []

    def call(to, data, frm=None, override=None, gas=None):
        n = len(decode(["bool", "(address,bytes)[]"], data[4:])[1])
        seen.append(n)
        if n > 2:
            raise u.RpcError({"code": -32000, "message": "out of gas: gas required exceeds: 10000000"})
        return encode(["(bool,bytes)[]"], [[(False, u.S_NEP + encode(["uint256", "uint256"], [7, u.NO_PROFIT]))] * n])
    monkeypatch.setattr(u, "call", call)
    got = u.probe(A(5), {"coll": A(2), "debt": A(1)}, [(2, [[A(9), 0, A(1)]], 5)] * 7, [])
    assert set(got.values()) == {7} and len(got) == 7 and max(seen) == u.PROBE_CHUNK


def test_fail_wait_is_short_only_for_fresh_big_debts():
    st = {}
    assert u.fail_wait(st, "a", 100.0, 1000) == u.SKIP_FAIL_SEC and not st.get("since")
    assert u.fail_wait(st, "a", 9000.0, 1000) == u.FRESH_RETRY_SEC == u.fail_wait(st, "a", 9000.0, 1000 + u.FRESH_FOR_SEC - 1)
    assert u.fail_wait(st, "a", 9000.0, 1001 + u.FRESH_FOR_SEC) == u.SKIP_FAIL_SEC
    assert u.fail_wait(st, "a", 9000.0, 99_999) == u.FRESH_RETRY_SEC

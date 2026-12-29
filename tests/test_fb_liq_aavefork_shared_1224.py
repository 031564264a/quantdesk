"""共有の実行契約で送る Aave v3 型の清算の単位（12-24 に型 × チェーンの表の「無し」の行を埋めた 6 本）のテスト。

前半はネットワークなし。後半は anvil に市場・売り場・借り先のまね（bots/fb_liq_aave3_metis/contracts/test/Mocks.sol）と、共有の実行契約そのもの
（live/shared/Executor.sol）を置き、単位が作る calldata を流す（anvil・solc が無ければ飛ばす）。
"""
import importlib.util
import json
import re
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
UNITS = ("fb_liq_aave3_metis", "fb_liq_aave3_soneium", "fb_liq_aavefork_kaskad_robinhood", "fb_liq_aavefork_zona_robinhood",
         "fb_liq_aavefork_superlend_etherlink", "fb_liq_aavefork_dlend_eth", "fb_liq_aave3_sonic", "fb_liq_aave3_gnosis")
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
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin", Path.home() / ".local" / "bin"):
        for f in (name, name + ".exe"):
            if (d / f).exists():
                return str(d / f)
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
    assert d.name == u.NAME and u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN
    man = (d / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + u.NAME, "type:", "earner_evidence:", "chain: " + u.CHAIN, "exploration_only: false", "guarantor: atomic_revert", "waiting_for:"):
        assert key in man
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "まねた相手"):
        assert w in src[:4000]
    cfg = ai_live.load_yaml_flat(d / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == [u.CHAIN]
    assert not (d / "live" / "Contract.sol").exists()
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()


def test_addresses_are_wellformed(u):
    src = (ROOT / "bots" / u.NAME / "unit.py").read_text(encoding="utf-8")
    cfg = src[src.index("RELAY = "):src.index("# 共有の実行契約 live/shared/Executor.sol の実行後")]
    for a in re.findall(r'"(0x[0-9a-fA-F]+)"', cfg):
        assert len(a) == 42, a
    assert u.POOL == u.POOL.lower() and all(x == x.lower() for x in u.SEED + u.MIDS + u.NO_EXIT + u.STABLES + (u.CASH_OUT, u.WNATIVE))
    assert len(set(u.SEED)) == len(u.SEED) and u.CASH_OUT in u.NO_EXIT + (u.CASH_OUT,)
    for r in [r for rs in u.FIXED.values() for r in rs]:
        assert all(len(h) == 4 for h in r)
    for (a, b), rs in u.FIXED.items():
        assert all(r[-1][2] == b for r in rs)


def test_units_differ_only_in_config():
    """UNITS の単位は設定だけが違う（片方だけ直すと、もう片方が古いまま残る）。例外は zona の paid_usd の 2 行だけ（12-25）。"""
    z = (ROOT / "bots" / "fb_liq_aavefork_zona_robinhood" / "unit.py").read_text(encoding="utf-8")
    only = z[z.index("    if px <= 0 and CASH_OUT == WNATIVE"):z.index("    return value_usd(profit, CASH_DEC, px")]
    assert only.count("\n") == 2 and only.endswith("        return profit / 10 ** CASH_DEC * NATIVE_USD_FALLBACK\n")
    cut = lambda n: (lambda s: s[s.index("# ---------- ここから下は"):])((ROOT / "bots" / n / "unit.py").read_text(encoding="utf-8"))  # noqa: E731
    assert all(only not in cut(n) for n in UNITS if n != "fb_liq_aavefork_zona_robinhood")
    # 例外：sonic（12-25）。USDC の現金が貸し借りの側に無く、いちばん深いプールは tickSpacing で引く工場にある。審査済みの単位は unit.py の版で固定なので、そちらは変えない
    own = (("q[0] in V3_FACTORIES + CL_FACTORIES]", "q[0] in V3_FACTORIES]"), ("TOP_ROUTES = 3\n", "TOP_ROUTES = 2\n"))
    sonic = cut("fb_liq_aave3_sonic")
    for new, old in own:
        assert sonic.count(new) == 1 and all(new not in cut(n) for n in UNITS if n != "fb_liq_aave3_sonic")
        sonic = sonic.replace(new, old)
    # 例外：gnosis（12-25）。借りて同じ取引で返す人が 1,000 ブロックに 1,925 組いて借り手の枠を埋めていた（tests/test_fb_liq_aave3_gnosis_transient_1225.py）。
    # 審査済みの単位は unit.py の版で固定なので、そちらは変えない。差は「# gnosis-only ここから／ここまで」で挟んだ 3 か所と、数字の 1 項目だけ
    gnosis = cut("fb_liq_aave3_gnosis")
    assert gnosis.count("# gnosis-only ここから\n") == 3 and all("# gnosis-only" not in cut(n) for n in UNITS if n != "fb_liq_aave3_gnosis")
    gnosis = re.sub(r"[ ]*# gnosis-only ここから\n.*?# gnosis-only ここまで\n", "", gnosis, flags=re.S)
    stat = '"dropped_zero": state["dropped_zero"], '
    assert gnosis.count(stat) == 1
    gnosis = gnosis.replace(stat, "")
    # 例外：gnosis（12-29）。eth_gasPrice が 0 に近い回が本当にあるので、0 なら 1 gwei とみなす（ほかのチェーンは 0 なら見送る）
    zero = re.findall(r' or 10 \*\* 9      # 12-29：[^\n]*', gnosis)
    assert len(zero) == 1 and all(zero[0] not in cut(n) for n in UNITS if n != "fb_liq_aave3_gnosis")
    gnosis = gnosis.replace(zero[0], "")
    assert len({cut(n).replace(only, "") for n in UNITS if n not in ("fb_liq_aave3_sonic", "fb_liq_aave3_gnosis")} | {sonic, gnosis}) == 1


def test_sonic_can_borrow_usdc_from_a_tickspacing_pool(monkeypatch):
    """Sonic の Aave は USDC の現金が 0。Shadow（tickSpacing の工場）のプールも貸し手に数え、足りない所と売る道のプールは外す。S は 0.02 ドルでも値段ありと数える。"""
    s = load("fb_liq_aave3_sonic")
    pools = {("uint24", 500, s.WETH): A(1), ("int24", 50, s.WNATIVE): A(2), ("int24", 100, s.WETH): A(3)}
    bal = {A(1): 4_000 * 10 ** 6, A(2): 28_000 * 10 ** 6, A(3): 22_000 * 10 ** 6}

    def one(to, d):
        if d[:4] == s.S_BALANCE:
            return bal[s.word_addr(d[4:36])].to_bytes(32, "big")
        x, y = s.word_addr(d[4:36]), s.word_addr(d[36:68])
        other = y if x == s.USDC else x
        kind = {s.S_V3POOL: "uint24", s.S_CLPOOL: "int24"}.get(d[:4])
        return bytes.fromhex(pools.get((kind, int.from_bytes(d[68:100], "big"), other), s.ZERO)[2:].rjust(64, "0"))
    monkeypatch.setattr(s, "multicall", lambda calls, block="latest": [(True, one(to, d)) for to, d in calls])
    got = [f[1] for f in s.v3_lenders({}, s.USDC, 0)]
    assert got == [A(2), A(3), A(1)]
    fl = s.flashes_for({}, s.USDC, 5_000 * 10 ** 6, [[A(2), 0, s.USDC, None]], [], 0)
    assert [f[:2] for f in fl] == [["simple", s.POOL], ["v3", A(3)]]
    px = {s.USDC: 99_974_000, s.WNATIVE: 2_176_805}
    assert s.base_and_native(px, 10 ** 8) == (1.0, pytest.approx(0.02176805))


def test_zona_counts_weth_profit_without_oracle_price():
    """Zona のオラクルには WETH の値段が無い。前は 0.01 WETH の利益を 0.01 ドルと数え、ガス代に負けて依頼が出なかった。"""
    z = load("fb_liq_aavefork_zona_robinhood")
    usdc, unit = z.STABLES[0], 10 ** 8
    pair, best, none = {"debt": usdc, "debt_dec": 6}, {"paid": z.CASH_OUT}, {usdc: unit}
    base, native = z.base_and_native(none, unit)
    p = z.paid_usd(10 ** 16, best, pair, none, unit, base)
    assert abs(p - 15.7) < 1e-9 and native == 1570.0
    assert abs(z.paid_usd(10 ** 16, best, pair, {**none, z.CASH_OUT: 2000 * unit}, unit, base) - 20.0) < 1e-9      # 値段があるときは今までどおり
    assert z.paid_usd(5 * 10 ** 6, {"paid": usdc}, pair, none, unit, base) == 5.0                                    # 借入の通貨のまま受け取るときも同じ
    # 純益の符号と minProfit は、固定の値段が実際とずれても変わらない（利益もガス代も同じ WETH の量どうしの比）
    gas, price = 1_500_000, 10 ** 9            # 0.0015 WETH
    for fixed in (300.0, 1570.0, 5000.0):
        z.NATIVE_USD_FALLBACK = fixed
        for profit in (10 ** 15, 2 * 10 ** 15, 10 ** 16):
            usd = z.paid_usd(profit, best, pair, none, unit, base)
            cost, net = z.net_usd(usd, gas, price, z.base_and_native(none, unit)[1])
            assert (net > 0) == (profit > gas * price)
            if net > 0:
                want = min(profit, max(profit // 2, gas * price * 3 // 2))
                assert abs(z.min_profit_floor(profit, usd, cost) - want) <= 10 ** 6


def test_executor_comes_from_runner(u):
    assert u.executor() is None
    u.RUNNER_CTX = {"executors": {u.CHAIN: A(0xABC)}}
    assert u.executor() == A(0xABC)
    u.RUNNER_CTX = {"executors": {"other": A(1)}}
    assert u.executor() is None


def test_classify_nested_reverts(u):
    step = lambda i, d: u.E_STEP + encode(["uint256", "bytes"], [i, d])  # noqa: E731
    err = lambda d: u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + d.hex()})  # noqa: E731
    say = lambda t: u.E_ERROR + encode(["string"], [t])  # noqa: E731
    assert u.classify_revert(err(u.E_NOPROFIT + encode(["uint256", "uint256"], [7, 9]))) == ("profit", 7)
    assert u.classify_revert(err(step(0, step(1, say("45"))))) == ("sim_revert_protocol", "0.1:45")
    assert u.classify_revert(err(step(0, step(4, say("SPL"))))) == ("sim_revert_swap", "0.4:SPL")
    assert u.classify_revert(err(step(1, b""))) == ("sim_revert_swap", "1:no_data")
    # 中の手順が NoProfit に似たデータで失敗しても、利益とは読まない
    assert u.classify_revert(err(step(0, u.E_NOPROFIT + encode(["uint256", "uint256"], [7, 9]))))[0] != "profit"
    assert u.classify_revert(TimeoutError("timed out"))[0] == "rpc_denied"


def test_seed_is_loaded_once_and_stops_the_back_scan(u, monkeypatch):
    monkeypatch.setattr(u, "SEED", (A(1), A(2)))
    monkeypatch.setattr(u, "SEED_TO", 500)
    st, known = {"back": 1000, "back_floor": 0}, {}
    u.apply_seed(st, known)
    assert set(known) == {A(1), A(2)} and st["back_floor"] == 500
    known.clear()
    u.apply_seed(st, known)
    assert known == {}


def test_lender_is_never_a_pool_on_the_route(u, monkeypatch):
    monkeypatch.setattr(u, "FLASH", (("v3", ""),))
    monkeypatch.setattr(u, "v3_lenders", lambda *a: [["v3", A(1), True, 100], ["v3", A(2), True, 90], ["v3", A(3), True, 5]])
    assert [f[1] for f in u.flashes_for({}, A(9), 10, [[A(1), 0, A(9), None]], [], 0)] == [A(2)]


def test_step_survives_a_dead_relay(u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("Max retries exceeded")))
    r = u.step({})
    for k in ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind"):
        assert k in r
    assert r["errors"] == 1 and "intents" not in r


# ---------- anvil ----------

def solc_json(path, *extra):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def _receipt(url, h):
    for _ in range(200):          # 8 組を同時に流すと、受領書が少し遅れて出る
        r = _rpc(url, "eth_getTransactionReceipt", [h])
        if r:
            return r
        time.sleep(0.05)
    raise TimeoutError


@pytest.fixture(scope="module")
def chain():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    arts = solc_json(ROOT / "bots" / "fb_liq_aave3_metis" / "contracts" / "test" / "Mocks.sol")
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
def env(chain, monkeypatch):
    """担保 C（値段 2）→ 借金 D（値段 1）→ 現金 K（値段 1000）。値段は決まった比なので、儲けは割増 5% から手数料を引いた額になる。"""
    u = load(UNITS[0])
    url, arts = chain
    me = _rpc(url, "eth_accounts", [])[0]

    def tx(d):
        r = _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": me, "gas": hex(8_000_000), **d}]))
        assert r["status"] == "0x1"
        return r

    def d(name, types=(), args=()):
        return tx({"data": "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex()})["contractAddress"].lower()

    def t(to, sig, *args):
        return tx({"to": to, "data": "0x" + u.fn(sig, *args).hex()})

    def bal(tok, who):
        return int(_rpc(url, "eth_call", [{"to": tok, "data": "0x" + u.fn("balanceOf(address)", who).hex()}, "latest"]), 16)

    C, D, K = d("Token", ["bool"], [False]), d("Token", ["bool"], [True]), d("Token", ["bool"], [False])
    pool = d("MockAave")
    P = {C: 2, D: 1, K: 1000}

    def fund(who, *toks):
        for tok in toks:
            t(tok, "mint(address,uint256)", who, 10 ** 6 * E18)
        return who

    def v3(a, b, cap=0, alg=False):
        return fund(d("MockV3", ["address", "uint256", "address", "uint256", "uint256", "bool"], [a, P[a], b, P[b], cap, alg]), a, b)

    def desk(a, b):
        return fund(d("MockDesk", ["address", "uint256", "address", "uint256"], [a, P[a], b, P[b]]), a, b)

    fund(pool, C, D, K)
    for tok, p in P.items():
        t(pool, "set(address,uint256)", tok, p)
    who = A(0xB0B)
    t(pool, "borrower(address,uint256,bool)", who, 1000 * E18, True)
    t(pool, "setFlashOff(bool)", False)
    for k, v in (("RELAY", url), ("POOL", pool), ("CASH_OUT", K), ("NO_EXIT", (K,)), ("FLASH", (("simple", pool),)), ("MIDS", (D, K))):
        monkeypatch.setattr(u, k, v)

    def state(route, exit_=None, lenders=()):
        now = time.time()
        return {"routes": {C + "|" + D: {"t": now, "r": route}, D + "|" + K: {"t": now, "r": [exit_] if exit_ else []}},
                "lenders": {D: {"t": now, "r": [list(x) for x in lenders]}}}

    def check(st, coll=C):
        """試算の利益 ＝ 本当に置いた契約で run した時に owner が受け取る額。契約には何も残らない。"""
        rv = []
        best = u.simulate(st, who, {"coll": coll, "debt": D, "amount": 1000 * E18}, time.time(), time.time() + 60, rv)
        assert best, rv
        ex = d("SharedExecutor", ["address"], [me])
        data = lambda m: "0x" + u.run_data(best["flash"], coll, D, who, best["amount"], best["route"], best["exit"], m, ex).hex()  # noqa: E731
        with pytest.raises(RuntimeError):          # 最低利益に 1 足りない → 全部取り消し
            _rpc(url, "eth_call", [{"from": me, "to": ex, "data": data(best["profit"] + 1)}, "latest"])
        before = bal(best["paid"], me)
        tx({"to": ex, "data": data(best["profit"])})
        assert bal(best["paid"], me) - before == best["profit"] > 0
        assert all(bal(x, ex) == 0 for x in (coll, C, D, K))
        return best, rv

    return {"u": u, "url": url, "d": d, "t": t, "bal": bal, "v3": v3, "desk": desk, "state": state, "check": check, "who": who, "me": me, "pool": pool,
            "C": C, "D": D, "K": K, "fund": fund}


def near(got, want):
    assert abs(got - want) < want // 100, (got / E18, want / E18)


@need_evm
def test_embedded_runtime_is_the_shared_executor(chain):
    """埋め込んだバイトコード＝ live/shared/Executor.sol を今コンパイルしたもの（owner の所だけ DRY_OWNER、末尾のメタデータは除く）。"""
    u = load(UNITS[0])
    now, got = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    assert len(now) == len(got) > 4000
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
@pytest.mark.parametrize("alg", [False, True])
def test_own_flash_v3_or_algebra_and_exit_to_cash(env, alg):
    """清算するプール自身から借りて、v3 型・Algebra 型で売り、利益を現金に換える。借金の通貨は、許可が残ると断る（USDT と同じ）。"""
    p, q = env["v3"](env["C"], env["D"], alg=alg), env["v3"](env["D"], env["K"])
    best, _ = env["check"](env["state"]([[[p, 0, env["D"], None]]], [[q, 0, env["K"], None]]))
    # 1,000 の半分だけ返る。渡す額は 500（1/2）が最良：500 × (1.05 × 0.9995 − 1) − 手数料 0.25、現金は 1 枚 ＝ 1000
    near(best["profit"], int((500 * (1.05 * 0.9995 - 1) - 0.25) * 0.9995 * E18) // 1000)
    assert best["paid"] == env["K"] and best["sendable"] and best["flash"][0] == "simple" and best["amount"] == 500 * E18


@need_evm
def test_two_hops_v2_router_and_curve(env):
    a, b = env["desk"](env["C"], env["K"]), env["desk"](env["K"], env["D"])
    best, _ = env["check"](env["state"]([[[a, 3, env["K"], None], [b, 5, env["D"], [0, 1]]]], [[b, 5, env["K"], [1, 0]]]))
    near(best["profit"], int((500 * (1.05 * 0.9995 ** 2 - 1) - 0.25) * 0.9995 * E18) // 1000)


@need_evm
def test_v3_flash_when_the_market_lends_nothing(env, monkeypatch):
    """市場のフラッシュローンが閉じている時は、売る道に無い v3 のプールから借りる。同じプールしか無ければ、依頼を出さず理由を残す。"""
    u = env["u"]
    env["t"](env["pool"], "setFlashOff(bool)", True)
    sell, lend, out = env["v3"](env["C"], env["D"]), env["v3"](env["D"], env["K"]), env["v3"](env["D"], env["K"])
    route, ex = [[sell, 0, env["D"], None]], [[out, 0, env["K"], None]]
    pair = {"coll": env["C"], "debt": env["D"], "amount": 1000 * E18}
    rv = []
    assert u.simulate(env["state"]([route], ex), env["who"], pair, time.time(), time.time() + 60, rv) is None and rv[0][1] == "0:91"
    monkeypatch.setattr(u, "FLASH", (("v3", ""),))
    rv = []
    assert u.simulate(env["state"]([route], ex, [["v3", sell, True, 10 ** 30]]), env["who"], pair, time.time(), time.time() + 60, rv) is None
    assert set(rv) == {("sim_revert_route", "no_flash")}
    t0 = int(env["D"], 16) < int(env["K"], 16)
    best, _ = env["check"](env["state"]([route], ex, [["v3", lend, t0, 10 ** 30]]))
    assert best["flash"][0] == "v3"
    near(best["profit"], int((500 * (1.05 * 0.9995 - 1) - 0.25) * 0.9995 * E18) // 1000)


@need_evm
def test_mint_flash_and_vault_collateral(env, monkeypatch):
    """dUSD の形：通貨自身の発行で借りる → 担保（ERC-4626）を引き出して中身を売る。"""
    u = env["u"]
    monkeypatch.setattr(u, "FLASH", (("3156", env["D"]),))
    vault = env["d"]("MockVault", ["address"], [env["C"]])
    env["fund"](vault, env["C"])
    env["fund"](env["pool"], vault)
    env["t"](env["pool"], "set(address,uint256)", vault, 2)
    p, q = env["v3"](env["C"], env["D"]), env["v3"](env["D"], env["K"])
    st = env["state"]([], [[q, 0, env["K"], None]])
    st["routes"][vault + "|" + env["D"]] = {"t": time.time(), "r": [[[vault, 6, env["C"], None], [p, 0, env["D"], None]]]}
    best, _ = env["check"](st, coll=vault)
    near(best["profit"], int(500 * (1.05 * 1.1 * 0.9995 - 1) * 0.9995 * E18) // 1000)


@need_evm
def test_leftover_collateral_is_refused(env):
    """売り切れずに担保が残る取引は、利益が出ても選ばない。"""
    u = env["u"]
    # 1/2 の返済で担保 262.5 枚を受け取るが、プールは 260 枚しか買わない → 利益は出るが 2.5 枚残る
    p, q = env["v3"](env["C"], env["D"], cap=260 * E18), env["v3"](env["D"], env["K"])
    u.SIZES, u.PROBE, u.REFINE = ((1, 2),), (1, 2), ()
    rv = []
    pair = {"coll": env["C"], "debt": env["D"], "amount": 1000 * E18}
    assert u.simulate(env["state"]([[[p, 0, env["D"], None]]], [[q, 0, env["K"], None]]), env["who"], pair, time.time(), time.time() + 60, rv) is None
    assert ("sim_revert_swap", "leftover_collateral") in rv


@need_evm
def test_healthy_borrower_and_strangers_are_refused(env):
    u = env["u"]
    env["t"](env["pool"], "borrower(address,uint256,bool)", env["who"], 1000 * E18, False)
    p = env["v3"](env["C"], env["D"])
    pair, rv = {"coll": env["C"], "debt": env["D"], "amount": 1000 * E18}, []
    st = env["state"]([[[p, 0, env["D"], None]]])
    assert u.simulate(st, env["who"], pair, time.time(), time.time() + 60, rv) is None
    assert set(rv) == {("sim_revert_protocol", "0.1:45")}
    ex = env["d"]("SharedExecutor", ["address"], [A(0x1234)])
    with pytest.raises(RuntimeError):
        _rpc(env["url"], "eth_call", [{"from": env["me"], "to": ex, "data": "0x" + u.run_data(["simple", env["pool"]], env["C"], env["D"], env["who"], E18, [[p, 0, env["D"], None]], [], 1, ex).hex()}, "latest"])


@need_evm
def test_no_cash_exit_means_not_sendable(env):
    """利益を現金に換える道が無ければ、試算はするが依頼は出さない印（sendable = False）を付ける。"""
    p = env["v3"](env["C"], env["D"])
    pair = {"coll": env["C"], "debt": env["D"], "amount": 1000 * E18}
    best = env["u"].simulate(env["state"]([[[p, 0, env["D"], None]]]), env["who"], pair, time.time(), time.time() + 60, [])
    assert best["profit"] > 0 and best["sendable"] is False and best["paid"] == env["D"]

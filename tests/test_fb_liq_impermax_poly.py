"""bots/fb_liq_impermax_poly のテスト（tests/test_fb_liq_impermax.py を写し、Aave v3 の貸し手・QuickSwap v2 の Router・預け先の無い池に合わせたもの）。

前半はネットワークなし。後半は anvil に LP 担保の貸し借りのまね（contracts/test/Mocks.sol）と、共有の実行契約そのもの（live/shared/Executor.sol の
実行後バイトコード）を置き、単位が作る calldata を流す（anvil・solc が無ければ飛ばす）。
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
UNITS = ("fb_liq_impermax_poly",)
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
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事"):
        assert w in src[:4000]
    cfg = ai_live.load_yaml_flat(d / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == [u.CHAIN]
    assert not (d / "live" / "Contract.sol").exists()
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    cash = {k.lower() for k in ai_live.CASH[u.CHAIN]}
    for m in u.MARKETS:          # 利益の通貨は、送る係が換金できるお金と認めるものだけ
        assert m[5 + m[10]] in u.CASH and m[5 + m[10]] in cash and len(m) == 15 and m[12] >= m[13] > E18


def pool(u, **kw):
    k = {"xr": E18, "p": (E18, E18 // 1000), "cs": 100 * E18, "rate": (0, 0), "acc": (0, 0), "vxr": E18, "r": (50 * E18, 50_000 * E18), "ts": 100 * E18, "fee": 30}
    return {**k, **kw}


def test_health_counts_interest_and_crossing(u, monkeypatch):
    monkeypatch.setattr(u, "MARKETS", (("c", "b0", "b1", "v", "p", u.WPOL, A(9), 18, 18, False, 0, 1414210000000000000, 1080000000000000000, 1040000000000000000, "WETH/X"),))
    k = pool(u, rate=(10 ** 12, 0), acc=(1000, 1000))              # 1 秒に 0.0001%
    acc = (1_600 * E18 // 100, 10 * E18, 0)                        # 担保 16、借金 10 → 必要 10 × 1.41421 × 1.08 ＝ 15.273
    assert abs(u.health(0, k, acc, 1000) - 16 / 15.273468) < 1e-6
    t = u.cross_at(0, k, acc, 1000)
    assert u.health(0, k, acc, t) < 1 <= u.health(0, k, acc, t - 1)
    assert abs(t - 1000 - 47568) < 20                              # (16 / 15.273468 − 1) ÷ 10^-6 秒
    assert u.cross_at(0, pool(u), acc, 1000) is None               # 利息 0 なら割れない
    assert u.health(0, k, (E18, 0, 0), 1000) is None


def test_best_repay_is_partial_when_pool_is_thin(u, monkeypatch):
    """借り手が組の大半を持つ時、全額の清算は値崩れで赤字。儲けが最大の返済額を選ぶ。"""
    monkeypatch.setattr(u, "MARKETS", (("c", "b0", "b1", "v", "p", u.WPOL, A(9), 18, 18, False, 0, 1414210000000000000, 1080000000000000000, 1040000000000000000, "WETH/X"),))
    k = pool(u)
    acc = (45 * E18, 30 * E18, 0)
    g, side, rep, pay, venue = u.choices(0, k, acc, 0)[0]
    assert side == 0 and 0 < rep < 10 * E18 and g > 0 and pay == rep
    assert u.model(0, k, 0, 30 * E18)[0] < 0
    # 借金が現金でない側でも、買う分を含めて数える
    g, side, rep, pay, venue = u.choices(0, k, (45 * E18, 0, 30_000 * E18), 0)[0]
    assert side == 1 and pay > 0
    # 深い v3 の池があれば、返せるだけ返すのがいちばん儲かる
    monkeypatch.setattr(u, "VENUES", {"c": (A(77),)})
    g2, side, rep, pay, venue = u.choices(0, k, acc, 0)[0]
    assert venue == A(77) and rep == 30 * E18 and g2 > 0.03 * rep


def test_cap_counts_the_penalty(u, monkeypatch):
    """担保が借金より少ない借り手：受け取れるのは担保 ÷ liquidationPenalty まで（Incentive で割ると取り消しになった。Optimism 160960320 の再現）。"""
    monkeypatch.setattr(u, "MARKETS", (("c", "b0", "b1", "v", "p", u.WPOL, A(9), 18, 18, False, 0, 1414210000000000000, 1080000000000000000, 1040000000000000000, "WETH/X"),))
    monkeypatch.setattr(u, "VENUES", {"c": (A(77),)})
    reps = [x[2] for x in u.choices(0, pool(u), (54 * E18 // 10, 30 * E18, 0), 0)]
    assert max(reps) == 5 * E18


def test_native_price_counts_only_for_wpol(u):
    """利益の通貨が WPOL の時だけ POL の値段を掛ける。ほかはドルの通貨で桁だけ直す。ガス代は POL で数える。"""
    byname = {m[0][:8]: i for i, m in enumerate(u.MARKETS)}
    assert abs(u.usd_of(byname["0x372ee4"], 209_321_182, 0.0577) - 209.321182) < 1e-9
    assert abs(u.usd_of(byname["0x7620a1"], 100 * E18, 0.0577) - 5.77) < 1e-9
    row = {"gas_usd": 0.02, "profit_raw": 4_000_000}
    assert u.min_profit_for(byname["0x372ee4"], row, 0.0577) == 2_000_000
    assert u.min_profit_for(byname["0x372ee4"], {"gas_usd": 0.02, "profit_raw": 40_000}, 0.0577) == 30_001       # ガス代の 1.5 倍より下げない


def test_executor_comes_from_runner(u):
    assert u.executor() is None
    u.RUNNER_CTX = {"executors": {u.CHAIN: A(0xABC)}}
    assert u.executor() == A(0xABC)
    u.RUNNER_CTX = {"executors": {"other": A(1)}}
    assert u.executor() is None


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

    w, x, aave = d("Token"), d("Token"), d("MockAave")
    pair = d("MockPair", ["address", "address"], [w, x])
    router = d("MockRouter", ["address"], [pair])
    vault = d("MockVault", ["address", "uint256"], [pair, 2 * E18])          # 持ち分 1 ＝ LP 2
    coll = d("MockCollateral", ["address", "uint256"], [vault, 3 * E18 // 2])      # 担保 1 ＝ 持ち分 1.5
    b0, b1 = (d("MockBorrowable", ["address", "address", "uint256"], [tok, coll, 0]) for tok in (w, x))
    mint = lambda tok, to, a: t(tok, "mint(address,uint256)", ["address", "uint256"], [to, a])  # noqa: E731
    mint(w, aave, 1000 * E18)
    mint(w, pair, 50 * E18)
    mint(x, pair, 50_000 * E18)
    t(pair, "sync()")
    mint(pair, vault, 40 * E18)
    mint(pair, A(0xDEAD), 60 * E18)
    mint(vault, coll, 20 * E18)
    # LP 1 個 ＝ WETH 1 個分（50×2÷100）。持ち分 1 個 ＝ WETH 2 個分 → WETH 1 個 ＝ 持ち分 0.5、X 1 個 ＝ 0.0005
    t(coll, "set(uint256,uint256,address,address)", ["uint256", "uint256", "address", "address"], [E18 // 2, E18 // 2000, b0, b1])
    mk = (coll, b0, b1, vault, pair, w, x, 18, 18, False, 0, 1414210000000000000, 1080000000000000000, 1040000000000000000, "WETH/X")
    for k, v in (("RELAY", url), ("LENDER", aave), ("ROUTER", router), ("WPOL", w), ("CASH", {w: 18}), ("MARKETS", (mk,))):
        monkeypatch.setattr(u, k, v)
    return {"u": u, "url": url, "arts": arts, "d": d, "t": t, "mint": mint, "bal": bal, "me": me, "w": w, "x": x, "coll": coll, "b": (b0, b1), "pair": pair, "vault": vault}


def borrower(env, n, col, d0, d1):
    who = A(0xB000 + n)
    env["mint"](env["coll"], who, col)
    for b, a in zip(env["b"], (d0, d1)):
        env["t"](b, "setDebt(address,uint256)", ["address", "uint256"], [who, a])
    return who


@need_evm
def test_embedded_runtime_is_the_shared_executor(u, chain):
    """埋め込んだバイトコード＝ live/shared/Executor.sol を今コンパイルしたもの（owner の所だけ DRY_OWNER、末尾のメタデータは除く）。"""
    now, got = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    assert len(now) == len(got) > 4000
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
@pytest.mark.parametrize("side", [0, 1])
def test_simulated_profit_is_what_the_owner_really_gets(env, side):
    """試算の儲け（NoProfit の額）＝ 本当に置いた契約で run した時に owner の残高が増える額。契約には何も残らない。"""
    u = env["u"]
    who = borrower(env, side, 6 * E18, *((12 * E18, 0) if side == 0 else (0, 12_000 * E18)))       # 持ち分 9 個 < 6 × 1.527 ＝ 9.16
    rep = 2 * E18 if side == 0 else 2_000 * E18
    pay = rep if side == 0 else u.swap_in(rep * 1001 // 1000 + 2, 50 * E18, 50_000 * E18, 30)
    row, why = u.simulate(0, who, side, rep, pay, 1566.0, 10 ** 7)
    assert why is None and row["profit_raw"] > 0 and "gas_guess" not in row and row["gas"] > 200_000
    ex = env["d"]("SharedExecutor", ["address"], [env["me"]])
    before = env["bal"](env["w"], env["me"])
    # 最低利益に 1 足りない → 全部取り消し
    with pytest.raises(RuntimeError):
        _rpc(env["url"], "eth_call", [{"from": env["me"], "to": ex, "data": "0x" + u.run_data(0, who, side, rep, pay, row["profit_raw"] + 1, ex).hex()}, "latest"])
    r = _receipt(env["url"], _rpc(env["url"], "eth_sendTransaction", [{"from": env["me"], "to": ex, "gas": hex(5_000_000),
             "data": "0x" + u.run_data(0, who, side, rep, pay, row["profit_raw"], ex).hex()}]))
    assert r["status"] == "0x1"
    assert env["bal"](env["w"], env["me"]) - before == row["profit_raw"]
    for tok in (env["w"], env["x"], env["coll"], env["vault"], env["pair"]):
        assert env["bal"](tok, ex) == 0
    # 見込みの式（model）は試算と 1% 以内で合う
    ks = {"r": (50 * E18, 50_000 * E18), "p": (E18 // 2, E18 // 2000), "vxr": 2 * E18, "ts": 100 * E18, "fee": 30}
    assert abs(u.model(0, ks, side, rep)[0] - row["profit_raw"]) < max(row["profit_raw"] // 50, 10 ** 13)


@need_evm
def test_pool_without_a_vault(env, monkeypatch):
    """預け先の無い池（USDC/JPYC の 2 つ）：担保がそのまま LP。預け先を出す手順を飛ばしても、最後まで通って何も残らない。"""
    u, d, t, mint = env["u"], env["d"], env["t"], env["mint"]
    coll = d("MockCollateral", ["address", "uint256"], [env["pair"], E18])
    b0, b1 = (d("MockBorrowable", ["address", "address", "uint256"], [tok, coll, 0]) for tok in (env["w"], env["x"]))
    mint(env["pair"], coll, 20 * E18)
    t(coll, "set(uint256,uint256,address,address)", ["uint256", "uint256", "address", "address"], [E18 * 12 // 10, E18 * 12 // 10000, b0, b1])      # LP を 20 個足したので、1 個は WETH 0.833 個分
    m = u.MARKETS[0]
    monkeypatch.setattr(u, "MARKETS", ((coll, b0, b1, env["pair"], env["pair"]) + m[5:],))
    who = A(0xC001)
    mint(coll, who, 18 * E18)
    t(b0, "setDebt(address,uint256)", ["address", "uint256"], [who, 12 * E18])
    row, why = u.simulate(0, who, 0, 2 * E18, 2 * E18, 1.0, 10 ** 7)
    assert why is None and row["profit_raw"] > 0
    ex, before = d("SharedExecutor", ["address"], [env["me"]]), env["bal"](env["w"], env["me"])
    r = _receipt(env["url"], _rpc(env["url"], "eth_sendTransaction", [{"from": env["me"], "to": ex, "gas": hex(5_000_000),
             "data": "0x" + u.run_data(0, who, 0, 2 * E18, 2 * E18, row["profit_raw"], ex).hex()}]))
    assert r["status"] == "0x1" and env["bal"](env["w"], env["me"]) - before == row["profit_raw"]
    for tok in (env["w"], env["x"], coll, env["pair"]):
        assert env["bal"](tok, ex) == 0


@need_evm
@pytest.mark.parametrize("side", [0, 1])
def test_deep_venue_sells_and_buys_through_the_callback(env, side):
    """v3 の池で売る（借金が現金でない時は、返す分もそこで買う）。同じ組で売るより残り、契約には何も残らない。"""
    u = env["u"]
    v3 = env["d"]("MockV3", ["address", "address"], [env["w"], env["x"]])
    env["mint"](env["w"], v3, 500 * E18)
    env["mint"](env["x"], v3, 500_000 * E18)
    who = borrower(env, 20 + side, 6 * E18, *((12 * E18, 0) if side == 0 else (0, 12_000 * E18)))
    rep = 10 * E18 if side == 0 else 10_000 * E18
    pay = rep if side == 0 else 102 * E18 // 10
    row, why = u.simulate(0, who, side, rep, pay, 1566.0, 10 ** 7, venue=v3)
    assert why is None and 0.35 * E18 < row["profit_raw"] < 0.4 * E18 and "gas_guess" not in row      # 4% − 売り買いの 0.05%
    if side == 0:
        assert u.simulate(0, who, side, rep, pay, 1566.0, 10 ** 7)[0] is None      # 同じ組だけで 10 枚分を売ると赤字で、借りた分を返せない
    ex, before = env["d"]("SharedExecutor", ["address"], [env["me"]]), env["bal"](env["w"], env["me"])
    r = _receipt(env["url"], _rpc(env["url"], "eth_sendTransaction", [{"from": env["me"], "to": ex, "gas": hex(5_000_000),
             "data": "0x" + u.run_data(0, who, side, rep, pay, row["profit_raw"], ex, v3).hex()}]))
    assert r["status"] == "0x1" and env["bal"](env["w"], env["me"]) - before == row["profit_raw"]
    for tok in (env["w"], env["x"], env["coll"], env["vault"], env["pair"]):
        assert env["bal"](tok, ex) == 0


@need_evm
def test_healthy_borrower_is_refused_and_others_cannot_run(env):
    u = env["u"]
    ok = borrower(env, 7, 8 * E18, 12 * E18, 0)          # 持ち分 12 個 ＞ 9.16
    row, why = u.simulate(0, ok, 0, 2 * E18, 2 * E18, 1566.0, 10 ** 7)
    assert row is None and why.startswith("sim_revert_protocol")
    ex = env["d"]("SharedExecutor", ["address"], [A(0x1234)])
    with pytest.raises(RuntimeError):
        _rpc(env["url"], "eth_call", [{"from": env["me"], "to": ex, "data": "0x" + u.run_data(0, ok, 0, E18, E18, 1, ex).hex()}, "latest"])


def test_due_at_uses_the_price_of_that_time(u, monkeypatch):
    """12-25：値段の係は時間平均なので、割れる時刻はその時刻の値段で数え直す。"""
    k = {"p": (100, 1), "acc": (0, 0)}
    # 割れる時刻が値段だけで決まる形：今の値段 100 → 2,000 秒、時刻 2,000 の値段 110 → 2,500 秒、時刻 2,500 の値段 110 → 2,500 秒
    monkeypatch.setattr(u, "cross_at", lambda i, k, acc, t, h=0: {100: 2000, 110: 2500, 999: None}[k["p"][0]])
    asked = []
    monkeypatch.setattr(u, "prices_at", lambda i, at: asked.append(at) or (110, 1))
    assert u.due_at(0, k, (1, 1, 1), 1000) == 2500 and asked == [2000, 2500]
    # その時刻の値段だと割れない → None（時刻が決まっていない）
    monkeypatch.setattr(u, "prices_at", lambda i, at: (999, 1))
    assert u.due_at(0, k, (1, 1, 1), 1000) is None
    # 時刻を進めた読み取りが断られたら、前と同じ答え
    def no(i, at):
        raise u.RpcError({"message": "unsupported"})
    monkeypatch.setattr(u, "prices_at", no)
    assert u.due_at(0, k, (1, 1, 1), 1000) == 2000
    # もう割れている人は読み直さない
    monkeypatch.setattr(u, "cross_at", lambda i, k, acc, t, h=0: t)
    assert u.due_at(0, k, (1, 1, 1), 1000) == 1000


def test_prices_at_asks_the_collateral_with_time_moved(u, monkeypatch):
    seen = []
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: seen.append((m, p)) or "0x" + encode(["uint256", "uint256"], [7, 8]).hex())
    assert u.prices_at(0, 1000) == (7, 8)
    (m, p), = seen
    assert m == "eth_call" and p[0]["to"] == u.MARKETS[0][0] and p[1:] == ["latest", {}, {"time": hex(1000)}]


def test_seeds_belong_to_listed_pools(u):
    pools = {m[0] for m in u.MARKETS}
    assert set(u.SEEDS) <= pools and sum(len(v) for v in u.SEEDS.values()) >= 3
    assert all(a == a.lower() and len(a) == 42 for v in u.SEEDS.values() for a in v)

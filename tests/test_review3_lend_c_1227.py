"""12-27 外部レビューの指摘の直し（組 lend_c：QiDao・Fluid・Fraxlend・Impermax の通貨の側・LayerBank）。ネットワークなし。"""
import importlib.util
import json
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
E18 = 10 ** 18


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_review3c", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def w(n):
    return int(n).to_bytes(32, "big")


def new_res():
    return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}


# ---------- QiDao（avax・base・op・poly） ----------

QIDAO = ("fb_liq_qidao_avax", "fb_liq_qidao_base", "fb_liq_qidao_op", "fb_liq_qidao_poly")


def qidao(monkeypatch, name, reads):
    """清算できる金庫が 1 つ（7 番）だけの偽のチェーン。reads は、その回に答えない呼び出しの selector の集まり。best_of は黒字 2 ドルに固定。→ (単位, state, 動かす関数)"""
    u = load(name)
    vault = u.VAULTS[0][0] if isinstance(u.VAULTS, tuple) else next(iter(u.VAULTS))
    answer = {u.S_COST: 30 * E18, u.S_PCT: 120, u.S_DEBT: 60 * E18}
    now = {"miss": (), "head": 100}
    if name.endswith("base"):
        answer.update({u.S_OPEN: 1, u.S_EXTRACT: E18})
        plan = (1, 30 * 10 ** 6, [(10000, [])])
    elif name.endswith("poly"):
        answer.update({u.S_EXT: E18, u.S_MIN: 130})
        plan = (2_000_000, 1, 30 * 10 ** 6, [(10000, [])])
    else:
        plan = (E18, u.MAI_POOLS[0][0] if name.endswith("op") else u.MAI_POOLS[0]) + ((30, u.ZERO) if name.endswith("op") else ())

    def multi(calls, block="latest"):
        got = [b"" if d[:4] in now["miss"] else w(answer[d[:4]]) for _, d in calls]
        return [(b != b"", b) for b in got] if name.endswith("base") else got
    row = {"vault": vault, "id": 7, "profit_raw": 10 ** 6, "profit_usd": 2.0, "cost_raw": 1, "gas_usd": 0.01, "net_usd": 1.99}
    monkeypatch.setattr(u, "multi", multi)
    monkeypatch.setattr(u, "best_of", lambda *a, **k: (dict(row), plan))
    monkeypatch.setattr(u, "study", lambda *a: None)
    monkeypatch.setattr(u, "WATCH_SEC", 0)              # 1 回に 1 ブロックだけ見る
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(now["head"]) if m == "eth_blockNumber" else hex(10 ** 9))
    if name.endswith("base"):
        monkeypatch.setattr(u, "eth_price", lambda *a: 1500.0)
        st = {"rows": [[vault, 7, 125, 60 * E18]], "n_all": 1, "n_bad": 0, "pools": {}, "list_t": u.time.time()}
    else:
        monkeypatch.setattr(u, "market", lambda *a: (20.0, [(E18, E18)] * 2))
        key = vault if name.endswith("poly") else 0
        st = {"ids": [[key, 7]], "min_pct": {vault: 130} if name.endswith("poly") else [130] * len(u.VAULTS), "debt_mai": 60.0, "fees": [30, 30],
              "list_t": u.time.time(), "near_t": u.time.time(), "near": [[1.5, vault[:10], 7]]}

    def step(miss=()):
        now["miss"], now["head"] = [getattr(u, x) for x in miss], now["head"] + 3
        nonlocal st
        st = json.loads(json.dumps(st))                 # runner と同じく、保存して読み直した state で続ける
        r = u.step(st)
        assert r["errors"] == 0, r
        return r, st
    return u, step


MISSES = [(n, ("S_COST",)) for n in QIDAO] + [("fb_liq_qidao_base", ("S_PCT",)), ("fb_liq_qidao_base", ("S_OPEN",)), ("fb_liq_qidao_poly", ("S_EXT",))]


@pytest.mark.parametrize("name,miss", MISSES)
def test_qidao_unread_vault_is_not_gone(monkeypatch, name, miss):
    """成功 → 読めない → 成功：同じ機会なので、依頼もプラスも 1 回だけ。"""
    u, step = qidao(monkeypatch, name, ())
    r1, _ = step()
    r2, st = step(miss)
    assert "gone_block" not in st["episodes"][0] and not r2.get("intents")
    r3, st = step()
    assert [len(r.get("intents", [])) for r in (r1, r2, r3)] == [1, 0, 0]
    assert [r["positive"] for r in (r1, r2, r3)] == [1, 0, 0] and len(st["episodes"]) == 1


@pytest.mark.parametrize("name", QIDAO)
def test_qidao_read_zero_is_gone(monkeypatch, name):
    """0 と読めたら終わった機会。戻ってきたら新しい機会として数える（今までどおり）。"""
    u, step = qidao(monkeypatch, name, ())
    step()
    multi = u.multi
    zero = lambda calls, block="latest": [((True, w(0)) if isinstance(x, tuple) else w(0)) if d[:4] in (u.S_COST, getattr(u, "S_OPEN", b"")) else x  # noqa: E731
                                          for x, (_, d) in zip(multi(calls, block), calls)]
    monkeypatch.setattr(u, "multi", zero)
    _, st = step()
    assert st["episodes"][0]["gone_block"] == 106
    monkeypatch.setattr(u, "multi", multi)
    r, st = step()
    assert len(r["intents"]) == 1 and r["positive"] == 1 and len(st["episodes"]) == 2


def test_qidao_avax_one_pool_unreadable(monkeypatch):
    """MAI の組が 1 つ読めなくても、読めた組だけで試算する。両方だめなら値段なしとして止める。"""
    u = load("fb_liq_qidao_avax")
    bad = {u.MAI_POOLS[0]}
    monkeypatch.setattr(u, "multi", lambda calls, block="latest": [w(20 * 10 ** 8) if a == u.FEED else b"" if a in bad else w(10 ** 24) + w(5 * 10 ** 22) for a, _ in calls])
    usd, reserves = u.market()
    assert usd == 20.0 and [p for _, p in u.plans(30 * E18, reserves)] == [u.MAI_POOLS[1]]
    bad.add(u.MAI_POOLS[1])
    with pytest.raises(RuntimeError):
        u.market()


def sqrt_price(usd):
    return int((usd / 1e12) ** 0.5 * 2 ** 96)


def dex_rpc(u, price_pool, price, profit, gas, gas_price=10 ** 8, logs=()):
    """値段のプールは price(ブロックの印) ドル、試算は利益 profit・ガス gas を返す中継。"""
    def rpc(method, params, timeout=20):
        if method == "eth_call":
            if params[0]["to"] == price_pool:
                return "0x" + (w(sqrt_price(price(params[1]))) + w(0)).hex()
            assert params[0]["to"] == u.DRY_ADDR
            return hex(profit)
        return {"eth_estimateGas": hex(gas), "eth_gasPrice": hex(gas_price), "eth_blockNumber": hex(200), "eth_getLogs": list(logs),
                "eth_getBlockByNumber": {"baseFeePerGas": hex(gas_price)}}[method]
    return rpc


@pytest.mark.parametrize("eth,ok", [(0.0, False), (0.004, False), (1500.0, True)])
def test_qidao_base_needs_eth_price(monkeypatch, eth, ok):
    """ETH の値段が 0・ありえない値なら、ガス代 0 で黒字と数えず、依頼も出さない。"""
    u = load("fb_liq_qidao_base")
    vault = next(iter(u.VAULTS))
    monkeypatch.setattr(u, "WATCH_SEC", 0)
    monkeypatch.setattr(u, "study", lambda *a: None)
    monkeypatch.setattr(u, "plan", lambda *a, **k: [(1, 30 * 10 ** 6, [(10000, [])])])
    monkeypatch.setattr(u, "multi", lambda calls, block="latest": [(True, w({u.S_PCT: 120, u.S_OPEN: 1, u.S_COST: 30 * E18, u.S_EXTRACT: E18}[d[:4]])) for _, d in calls])
    monkeypatch.setattr(u, "rpc", dex_rpc(u, u.PRICE_POOL, lambda tag: eth, 2 * 10 ** 6, 10 ** 6))
    r = u.step({"rows": [[vault, 7, 125, 60 * E18]], "n_all": 1, "n_bad": 0, "pools": {}, "list_t": u.time.time()})
    assert r["errors"] == 0 and r["opportunities"] == 1
    assert (len(r.get("intents", [])), r["positive"]) == ((1, 1) if ok else (0, 0))
    assert r["fail_kind"] == ({} if ok else {"price_unreliable": 1})


def liq_log(vault, vid, mai, blk):
    data = w(vid) + w(0xabc) + w(0xdef) + w(mai) + w(0) + w(0)
    return {"address": vault, "blockNumber": hex(blk), "data": "0x" + data.hex(), "transactionHash": "0xt"}


def test_qidao_base_replay_uses_price_of_that_block(monkeypatch):
    """過去の清算の再現は、そのときの ETH の値段でガス代を数える（今の値段ではない）。"""
    u = load("fb_liq_qidao_base")
    vault = next(iter(u.VAULTS))
    monkeypatch.setattr(u, "plan", lambda *a, **k: [(1, 30 * 10 ** 6, [(10000, [])])])
    monkeypatch.setattr(u, "multi", lambda calls, block="latest": [(True, w({u.S_OPEN: 1, u.S_COST: 30 * E18, u.S_EXTRACT: E18}[d[:4]])) for _, d in calls])
    monkeypatch.setattr(u, "rpc", dex_rpc(u, u.PRICE_POOL, lambda tag: 3000.0 if tag == hex(149) else 1500.0, 10 ** 6, 10 ** 6, 2 * 10 ** 8, [liq_log(vault, 7, 30 * E18, 150)]))
    st = {"pools": {}, "fwd": 140}
    u.study(st, new_res(), 200)
    assert st["takes"][0]["net_usd"] == pytest.approx(1 - 0.0002 * 3000, abs=1e-3)      # 今の値段なら 0.7


def test_qidao_op_replay_uses_l1_fee_of_that_block(monkeypatch):
    """過去の再現は、そのブロックの L1 手数料を引く。今を見るときは最新のまま。"""
    u = load("fb_liq_qidao_op")
    tags = []

    def rpc(method, params, timeout=20):
        if method == "eth_call" and params[0]["to"] == u.L1_ORACLE:
            tags.append(params[1])
            return hex(3 * 10 ** 14 if params[1] == hex(149) else 10 ** 12)
        return hex(10 ** 15) if method == "eth_call" else hex(10 ** 6)
    monkeypatch.setattr(u, "rpc", rpc)
    plan = (E18, u.MAI_POOLS[0][0], 30, u.ZERO)
    then, now = u.simulate(0, 7, plan, 2000.0, 10 ** 6, 149), u.simulate(0, 7, plan, 2000.0, 10 ** 6)
    assert (then["cost_raw"], now["cost_raw"]) == (10 ** 12 + 3 * 10 ** 14, 2 * 10 ** 12) and tags == [hex(149), "latest"]


def test_qidao_op_picks_route_by_net(monkeypatch):
    """MAI が少し安い道でもガスが高ければ、純益の大きい方を選ぶ。差がガス代より大きければ 2 本目は試さない。"""
    u = load("fb_liq_qidao_op")
    tried = []

    def simulate(k, i, p, eth_usd, gas_price, block="latest"):
        tried.append(p[1])
        return {"net_usd": {"a": 0.10, "b": 0.30}[p[1]], "cost_raw": 5 * 10 ** 14}
    monkeypatch.setattr(u, "simulate", simulate)
    for gap, want, n in ((10 ** 14, "b", 2), (10 ** 15, "a", 1)):
        tried.clear()
        monkeypatch.setattr(u, "plans", lambda *a: [(E18, "a", 30, u.ZERO), (E18 + gap, "b", 30, u.ZERO)])  # noqa: B023
        row, p = u.best_of({"fees": [30, 30]}, 0, 7, 30 * E18, 2000.0, [], 10 ** 6)
        assert p[1] == want and len(tried) == n


def test_qidao_op_second_route_when_first_reverts(monkeypatch):
    u = load("fb_liq_qidao_op")

    def simulate(k, i, p, eth_usd, gas_price, block="latest"):
        if p[1] == "a":
            raise u.RpcError({"message": "execution reverted"})
        return {"net_usd": 0.3, "cost_raw": 1}
    monkeypatch.setattr(u, "simulate", simulate)
    monkeypatch.setattr(u, "plans", lambda *a: [(E18, "a", 30, u.ZERO), (2 * E18, "b", 30, u.ZERO)])
    assert u.best_of({"fees": [30, 30]}, 0, 7, 30 * E18, 2000.0, [], 10 ** 6)[1][1] == "b"


def test_qidao_poly_small_profit_does_not_stop_second_plan(monkeypatch):
    """1 本目が 0.01 ドルの黒字でも 2 本目を試し、0.20 ドルの方を選ぶ。2 本目の見込みが今の純益より小さければ試さない。"""
    u = load("fb_liq_qidao_poly")
    nets, tried = {}, []

    def simulate(k, i, p, pol_usd, gas_price, block="latest"):
        tried.append(p[1])
        return {"net_usd": nets[p[1]]}
    monkeypatch.setattr(u, "simulate", simulate)
    monkeypatch.setattr(u, "plans", lambda *a: [(500_000, 2, 1, []), (400_000, 1, 1, [])])
    for first, want, n in ((0.01, 1, 2), (0.45, 2, 1)):
        nets.update({2: first, 1: 0.20})
        tried.clear()
        row, p = u.best_of({}, "v", 7, 30 * E18, E18, 1, 0.1, (1, 1), 30 * 10 ** 9)
        assert p[1] == want and len(tried) == n


@pytest.mark.parametrize("pol,gas_price,ok", [(0.0, 30 * 10 ** 9, False), (0.1, 0, False), (0.1, 30 * 10 ** 9, True)])
def test_qidao_poly_needs_pol_price(monkeypatch, pol, gas_price, ok):
    """POL の値段かガス単価が 0 なら、ガス代 0 の黒字と数えない。"""
    u = load("fb_liq_qidao_poly")
    vault = next(iter(u.VAULTS))
    answer = {u.S_COST: 30 * E18, u.S_EXT: E18, u.S_DEBT: 60 * E18, u.S_PCT: 120, u.S_MIN: 130}
    monkeypatch.setattr(u, "multi", lambda calls, block="latest": [w(sqrt_price(pol)) + w(0) if a == u.POL_POOL else w(10 ** 13) + w(10 ** 25) if a == u.MAI_POOL
                                                                   else w(answer[d[:4]]) for a, d in calls])
    monkeypatch.setattr(u, "plans", lambda *a: [(2_000_000, 1, 30 * 10 ** 6, [(10000, [])])])
    monkeypatch.setattr(u, "study", lambda *a: None)
    monkeypatch.setattr(u, "WATCH_SEC", 0)
    monkeypatch.setattr(u, "rpc", dex_rpc(u, None, None, 2 * 10 ** 6, 10 ** 6, gas_price))
    r = u.step({"ids": [[vault, 7]], "min_pct": {vault: 130}, "debt_mai": 60.0, "list_t": u.time.time(), "near_t": u.time.time(), "near": [[1.5, vault[:10], 7]]})
    assert r["errors"] == 0 and (len(r.get("intents", [])), r["positive"]) == ((1, 1) if ok else (0, 0))
    assert r["fail_kind"] == ({} if ok else {"price_unreliable": 1})


# ---------- Fluid（bsc・plasma・poly） ----------

FLUID = ("fb_liq_fluid_bsc", "fb_liq_fluid_plasma", "fb_liq_fluid_poly")


def A(n):
    return "0x%040x" % n


def logs_of(monkeypatch, u, serve):
    """serve(最初のブロック, いまの先頭) が True の範囲だけログを答える中継で、study を 1 回ずつ進める。"""
    now = {"head": 10_000, "st": {"vaults": [[A(7), u.NATIVE, u.USDT, 18, 18]], "fwd": 9_700}}

    def rpc(method, params, timeout=20):
        assert method == "eth_getLogs"
        serve(int(params[0]["fromBlock"], 16), now["head"])
        return []
    monkeypatch.setattr(u, "rpc", rpc)

    def study():
        res = new_res()
        now["st"] = json.loads(json.dumps(now["st"]))
        u.study(now["st"], res, now["head"], 600.0)
        now["head"] += 67                               # 30 秒で約 67 ブロック進む
        return res, now["st"]
    return study


def test_fluid_bsc_logs_restart_after_a_long_stop(monkeypatch):
    """300 ブロック止まった後、最新の 250 ブロックしか答えない提供元だけでも、数回で最新の近くから読み直す（前は同じ古い先頭を聞き続けた）。"""
    u = load("fb_liq_fluid_bsc")

    def serve(frm, head):
        if head - frm > 250:
            raise u.RpcError({"message": "only the latest 250 blocks are served"})
    study = logs_of(monkeypatch, u, serve)
    got = [study() for _ in range(6)]
    assert got[0][0]["errors"] == 1 and got[-1][0]["errors"] == 0
    st = got[-1][1]
    assert st["fwd"] == 10_000 + 67 * 5 and 100 < st["log_skipped"] < 500 and got[-1][0]["log"]["skipped"] == st["log_skipped"]


def test_fluid_bsc_old_logs_are_still_read_when_served(monkeypatch):
    """接続切れ・回数の上限のあとでも、古い範囲を答える提供元なら 1 ブロックも飛ばさない。"""
    u = load("fb_liq_fluid_bsc")
    seen, bad = [], [u.requests.exceptions.ConnectionError("Connection reset")] * 4 + [u.RpcError({"message": "rate limit exceeded"})] * 4

    def serve(frm, head):
        if bad:
            raise bad.pop()
        seen.append(frm)
    study = logs_of(monkeypatch, u, serve)
    res, st = [study() for _ in range(10)][-1]
    assert seen[0] == 9_700 and res["errors"] == 0 and st["fwd"] == 10_000 + 67 * 9 and not st.get("log_skipped")


@pytest.mark.parametrize("name", FLUID[1:])
def test_fluid_price_is_not_rounded_between_blocks(monkeypatch, name):
    """同じ回の 2 ブロック目と過去の再現も、丸めていない native の値段（0.014 ドル）でガス代を数える。"""
    u = load(name)
    used, heads = [], iter([100, 101])
    v = [A(7), u.NATIVE, u.USDT, 18, 6]

    def best_of(state, res, v, avail, eth_usd, gas_price, block="latest"):
        used.append(eth_usd)
        return {"vault": v[0], "profit_raw": 1, "profit_usd": 0.03, "gas_usd": 0.0, "net_usd": round(0.03 - eth_usd, 4)}, None
    monkeypatch.setattr(u, "best_of", best_of)
    monkeypatch.setattr(u, "look", lambda *a, **k: [(v, E18, 100 * 10 ** 6)])
    monkeypatch.setattr(u, "total_borrow", lambda *a: 10 ** 12)
    monkeypatch.setattr(u, "eth_price", lambda *a: 0.014)
    monkeypatch.setattr(u, "study", lambda state, res, head, eth_usd: used.append(eth_usd))
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(next(heads, 101)) if m == "eth_blockNumber" else hex(10 ** 9))
    monkeypatch.setattr(u, "POLL_SEC", 0)
    monkeypatch.setattr(u, "WATCH_SEC", 0.05)
    r = u.step({"vaults": [v], "n_all": 1, "pools": {}, "list_t": u.time.time(), "list_form": u.LIST_FORM})
    assert r["errors"] == 0 and r["looks"] == 2 and used == [0.014] * 3 and r["eth_usd"] == 0.014


@pytest.mark.parametrize("name", FLUID[1:])
def test_fluid_unread_pool_balance_is_not_thin(monkeypatch, name):
    """残高が読めなかったプールは薄いと決めずに残し、一覧は 6 時間を待たずに読み直す。読めて少ないプールは今までどおり外す。"""
    u = load(name)
    a, b = sorted((u.USDT, u.WETH))
    good, unread, thin = A(0x500), A(0x3000), A(0x100)
    miss = {"on": True}

    def multi(calls, block="latest"):
        out = []
        for to, d in calls:
            if to == u.V3_FACTORY:
                fee = int.from_bytes(d[-32:], "big")
                hit = ("0x" + d[16:36].hex(), "0x" + d[48:68].hex()) == (a, b)
                out.append((True, w(int({500: good, 3000: unread, 100: thin}[fee], 16) if hit else 0)))
            else:
                p = "0x" + d[-20:].hex()
                out.append((False, b"") if p == unread and miss["on"] else (True, w(1 if p == thin else 10 ** 30)))
        return out
    calls = []
    monkeypatch.setattr(u, "multi", multi)
    monkeypatch.setattr(u, "list_vaults", lambda: (calls.append(1), ([[A(7), u.NATIVE, u.USDT, 18, 6]], 1))[1])
    monkeypatch.setattr(u, "load_dexes", lambda toks: {})
    monkeypatch.setattr(u, "eth_price", lambda *x: 0.1)
    monkeypatch.setattr(u, "once", lambda state, res, head: res.update({"eth_usd": 0.1}))
    monkeypatch.setattr(u, "study", lambda *x: None)
    monkeypatch.setattr(u, "WATCH_SEC", 0)
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(100))
    st = {}
    names = lambda: {p for k, p in st["pools"].items() if k.startswith("uni-")}  # noqa: E731
    u.step(st)
    assert names() == {good, unread} and len(calls) == 1
    st["list_t"] -= 300
    u.step(st)
    assert len(calls) == 1                              # 続けて何度も読み直さない
    st["list_t"] -= 400
    miss["on"] = False
    u.step(st)
    assert names() == {good, unread} and len(calls) == 2
    st["list_t"] -= 3600
    u.step(st)
    assert len(calls) == 2                              # 全部読めたら、次は 6 時間後


@pytest.mark.parametrize("name", FLUID)
def test_fluid_unread_vault_is_not_gone(monkeypatch, name):
    """金庫の答えが空（読めなかった）なら終わった機会にしない。「取れるものが無い」と答えたら終わり。"""
    u = load(name)
    dec = u.CASH[u.USDT]
    v = [A(7), u.NATIVE, u.USDT, 18, dec]
    row = {"vault": v[0], "flash": u.USDT, "amount": 1, "profit_raw": 10 ** dec, "profit_usd": 1.0, "gas": 1, "gas_usd": 0.001, "net_usd": 0.999}
    now = {}
    monkeypatch.setattr(u, "multi", lambda calls, block="latest": [(False, now["b"])] * len(calls))
    monkeypatch.setattr(u, "best_of", lambda *a, **k: (dict(row), (1.0, u.USDT, 1, [], [])))
    monkeypatch.setattr(u, "total_borrow", lambda *a: 10 ** 30)
    monkeypatch.setattr(u, "eth_price", lambda *a: 600.0)
    monkeypatch.setattr(u, "rpc", lambda *a, **k: hex(10 ** 9))
    if name.endswith("poly"):
        monkeypatch.setattr(u, "ETH_USD", {"v": 3000.0})
    st, got = {"vaults": [v]}, []
    opened, nothing = u.RESULT + w(E18) + w(1000 * 10 ** dec), u.sel("FluidVaultError(uint256)") + w(31014)
    for k, b in enumerate((opened, b"", opened, nothing, opened)):
        now["b"], res = b, new_res()
        u.once(st, res, 100 + k)
        got.append((len(res.get("intents", [])), res["positive"]))
    assert got == [(1, 1), (0, 0), (0, 0), (0, 0), (1, 1)]
    assert [e.get("gone_block") for e in st["episodes"]] == [103, None]


def path_quote(d, swap):
    """quoteExactInput の偽物：道をたどって swap(渡す通貨, 受け取る通貨, 手数料, 量) で計算する。"""
    p, x = decode(["bytes", "uint256"], d[4:])
    a, p = "0x" + p[:20].hex(), p[20:]
    while p and x:
        fee, b, p = int.from_bytes(p[:3], "big"), "0x" + p[3:23].hex(), p[23:]
        x, a = swap(a, b, fee, x), b
    return (True, w(x)) if x else (False, b"")


@pytest.mark.parametrize("name", FLUID)
def test_fluid_buys_the_debt_by_the_forward_quote(monkeypatch, name):
    """返す通貨を買う道：売る向きだけ値段が良く、買う向きには中身の無いプール（手数料 100）を選ばない。見込みの利益も、買えた分だけで数える。"""
    u = load(name)
    stable = u.USDC if name.endswith("poly") else u.USDT
    debt, col = A(0x60), u.WETH                         # 借金は 1 ドルの通貨（6 桁。現金には数えない）、担保は native（3000 ドルとする）
    v, usd_of = [A(7), u.NATIVE, debt, 18, 6], {debt: 1e-6, stable: 10.0 ** -u.CASH[stable], col: 3000 / E18}
    good, bad = A(0x500), A(0x100)
    fees = {frozenset((debt, stable)): {500: good, 100: bad}, frozenset((col, stable)): {500: A(0x501)}}

    def swap(a, b, fee, x):
        if fee not in fees.get(frozenset((a, b)), {}):
            return 0
        out = int(x * usd_of[a] * (1.0 if fee == 100 else 0.999) / usd_of[b])
        return min(out, 10 * 10 ** 6) if fee == 100 and b == debt else out      # 手数料 100 のプールに、返す通貨は 10 ドル分しかない

    def multi(calls, block="latest"):
        out = []
        for _, d in calls:
            if d[:4] == u.S_LIQ:
                x = decode(["uint256", "uint256", "address", "bool"], d[4:])[0]
                out.append((False, u.RESULT + w(int(x * 1e-6 * 1.05 / 3000 * E18)) + w(x)))      # 5% の割引
            else:
                assert d[:4] == u.S_QUOTE
                out.append(path_quote(d, swap))
        return out
    monkeypatch.setattr(u, "multi", multi)
    pools = {f"uni-{fee}-{min(pair)}-{max(pair)}": addr for pair, fs in fees.items() for fee, addr in fs.items()}
    if not name.endswith("bsc"):
        monkeypatch.setattr(u, "ETH_USD", {"v": 3000.0})
    plans = u.plan({"pools": pools}, v, 10_000 * 10 ** 6, 3000.0)
    top = plans[0]
    paid = top[2] * usd_of[top[1]]
    assert top[3][-1][0] == good and paid == pytest.approx(10_000, rel=0.003)
    sold = 10_500 * (1 if top[1] == col else 0.999)
    fee = paid * getattr(u, "FLASH_BPS", 0) / 10_000
    assert top[0] == pytest.approx(sold * paid * 0.999 / 10_000 - paid - fee, abs=5)
    assert all(h[0] != bad for p in plans if p[2] * usd_of[p[1]] > 20 for h in p[3])


def thin_pools(u, reserve, per):
    """USDC・USDT の薄いプール（x*y=k。手数料 → 片側の残高）と、1 持ち分に per の 2 通貨が要る配合の金庫。→ (金庫の行, state, 偽の multi, 買える量)"""
    v = [A(7), u.WBTC, u.USDC, 0, 18, u.USDT, A(8)]
    usdc, usdt = u.USDC, u.USDT
    exact = u.sel("quoteExactOutput(bytes,uint256)")

    def bought(fee, x):
        x = x * (10 ** 6 - fee) // 10 ** 6
        return reserve[fee] * x // (reserve[fee] + x)

    def swap(a, b, fee, x):
        if {a, b} == {usdc, usdt}:
            return bought(fee, x) if fee in reserve else 0
        return x * 600 if (a, b, fee) == (u.WBTC, usdc, 500) else 0      # 1 WBTC = 60,000 USDC

    def multi(calls, block="latest"):
        out = []
        for to, d in calls:
            if d[:4] == u.S_PAYBACK:
                x = decode(["uint256"] * 3 + ["bool"], d[4:])[0]
                out.append((False, u.PAIR_RESULT + w(x * per[0] // E18) + w(x * per[1] // E18)))
            elif d[:4] == u.S_QUOTE:
                out.append(path_quote(d, swap))
            else:
                assert d[:4] == exact and to == u.QUOTER
                p, y = decode(["bytes", "uint256"], d[4:])
                assert "0x" + p[:20].hex() == usdt and "0x" + p[23:43].hex() == usdc      # 届く通貨が先
                fee = int.from_bytes(p[20:23], "big")
                r = reserve[fee]
                out.append((True, w((r * y // (r - y) + 1) * 10 ** 6 // (10 ** 6 - fee) + 1)) if y < r else (False, b""))
        return out
    key = lambda f, a, b: f"uni-{f}-{min(a, b)}-{max(a, b)}"  # noqa: E731
    pools = {key(500, u.WBTC, usdc): A(0x501), **{key(f, usdc, usdt): A(f) for f in reserve}}
    return v, {"pools": pools}, multi, bought


def test_fluid_poly_second_token_is_quoted_by_the_amount_needed(monkeypatch):
    """薄いプール：2 番目の通貨を買う量は、要る量から直接聞く。どの大きさの案でも足り、2 つのプールのうち安い方を使う（前は逆向きの見積もりで足りなかった）。"""
    u = load("fb_liq_fluid_poly")
    v, state, multi, bought = thin_pools(u, {100: 40_000 * 10 ** 6, 500: 400_000 * 10 ** 6}, (1_800_000, 260_000))
    monkeypatch.setattr(u, "multi", multi)
    rows = [(s * E18, s * 206 * 10 ** 8 // 100 // 57_000) for s in (40_000, 4_000, 40)]
    plans = u.smart_plans(state, v, rows, 0.1)
    assert len(plans) == 3
    fee_of = {A(100): 100, A(500): 500}
    used = {}
    for _, fl, amt, rin, rout, (x, pay2) in plans:
        need, fee = x * 260_000 // E18, fee_of[rin[0][0]]
        assert need <= bought(fee, pay2) <= need * 1005 // 1000 + 20 and amt == (x * 1_800_000 // E18) * 1002 // 1000 + 10 + pay2
        used[x // E18] = fee
    assert used == {40_000: 500, 4_000: 500, 40: 100}       # 大きいときは深い 0.05% のプール、小さいときは手数料の安い 0.01% のプール


def test_fluid_poly_plan_exists_when_second_token_is_not_needed(monkeypatch):
    """2 番目の通貨が 0 でも案を捨てない。契約は 1 段の購入を必ず通すので、0.001 ドル分だけ買う。"""
    u = load("fb_liq_fluid_poly")
    v, state, multi, bought = thin_pools(u, {100: 40_000 * 10 ** 6}, (2_060_000, 0))
    monkeypatch.setattr(u, "multi", multi)
    plans = u.smart_plans(state, v, [(4_000 * E18, 4_000 * 206 * 10 ** 8 // 100 // 57_000)], 0.1)
    assert len(plans) == 1 and len(plans[0][3]) == 1 and 0 < bought(100, plans[0][5][1]) and plans[0][5][1] < 2_000


def poly_chain():
    spec = importlib.util.spec_from_file_location("fluid_poly_chain", ROOT / "tests" / "test_fb_liq_fluid_poly.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


POLY = poly_chain()
anvil, market = POLY.anvil, POLY.market                 # 偽のチェーンは単位のテストのものを借りる


@POLY.need_evm
def test_fluid_poly_real_contract_without_second_token(market):
    """2 番目の通貨が要らない配合の金庫を、本物の契約で清算する。買った端数は同じプールで戻り、何も残らない。"""
    m, e = market, market["e"]
    e.tx(m["v"]["mix"], "set(uint256,uint256,uint256,uint256,uint256)", 10 ** 8, 27_000 * E18, 2_060_000, 0, 0)
    r = POLY.u.step({})
    assert r["errors"] == 0 and r["positive"] == 1 and r["candidate"]["vault"] == m["v"]["mix"], r
    before = e.bal(m["usdc"], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    got = e.bal(m["usdc"], e.admin) - before
    assert got == r["candidate"]["profit_raw"] == pytest.approx((60_000 - 55_620) * 10 ** 6, rel=0.005)
    assert all(e.bal(m[t], m["bot"]) == 0 for t in ("usdc", "usdt", "wbtc", "weth")) and e.bal(m["usdt"], e.admin) == 0


# ---------- Fraxlend（frax） ----------

def frax_chain(u, monkeypatch, events, broken, born=1_000_000):
    """events = {(組, ブロック): 借り手の 1 バイト}。1 件で持ち分の合計が 1 増える。broken(組, ブロック) の間は合計だけが読めない。born より前は契約もまとめ読みも無い。→ 聞いた数を数える辞書"""
    n = {"eth_call": 0, "eth_getLogs": 0, "eth_getCode": 0}

    def rpc(method, params, timeout=20):
        n[method] += 1
        if method == "eth_getLogs":
            lo, hi, pairs = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16), params[0]["address"]
            return [{"address": q, "topics": [u.T_BORROW, "0x" + "0" * 24 + x * 20], "data": "0x", "blockNumber": hex(b)}
                    for (q, b), x in events.items() if q in pairs and lo <= b <= hi]
        blk = int(params[1], 16)
        if method == "eth_getCode":
            return "0x60" if blk >= born else "0x"
        if blk < born:
            return "0x"
        out = [(False, b"") if broken(pair, blk) else (True, w(0) + w(sum(1 for q, b in events if q == pair and b <= blk)))
               for pair, _, _ in decode(["(address,bool,bytes)[]"], bytes.fromhex(params[0]["data"][10:]))[0]]
        return "0x" + encode(["(bool,bytes)[]"], [out]).hex()
    monkeypatch.setattr(u, "rpc", rpc)
    return n


def test_fraxlend_unread_total_does_not_end_the_search(monkeypatch):
    """合計が 1 回読めなくても「借り手は居ない」と決めず、次の回に読み直して見つける。その間も、ほかの市場の探索は進む。契約ができる前まで下ったら終わる。"""
    u = load("fb_liq_fraxlend_frax")
    a, b = list(u.MARKETS)[:2]
    bad = {"on": True}
    frax_chain(u, monkeypatch, {(a, 4_000_100): "01", (b, 30_123_456): "03"}, lambda pair, blk: bad["on"] and pair == a)
    st = {"who": {p: [] for p in u.MARKETS}, "cover": {p: 1.0 for p in list(u.MARKETS)[2:]}, "hidden": {a: 9.0, b: 1.0}}
    res = new_res()
    u.look_back(st, res)
    assert st["seek"][a]["sig"] is None and res["fail_kind"] == {"rpc_denied": 1}
    assert st["seek"][b]["hi"] < u.SEED_BLOCK
    bad["on"] = False
    for _ in range(40):
        u.look_back(st, res)
        st = json.loads(json.dumps(st))
    assert st["who"][a] == ["0x" + "01" * 20] and st["who"][b] == ["0x" + "03" * 20] and res["errors"] == 1
    assert [st["seek"][p]["sig"] for p in (a, b)] == [0, 0]


def test_fraxlend_market_stopped_by_an_old_misread_is_checked_once(monkeypatch):
    """前の版が 0 と書いて止めた市場は 1 回だけ確かめ直す。本当に 0 なら、もう聞かない。"""
    u = load("fb_liq_fraxlend_frax")
    a, b = list(u.MARKETS)[:2]
    n = frax_chain(u, monkeypatch, {(a, 44_000_000): "01"}, lambda *x: False)
    old = {"hi": u.SEED_BLOCK, "sig": 0, "lo": None, "step": 50_000}
    st = {"who": {p: [] for p in u.MARKETS}, "cover": {p: 1.0 for p in list(u.MARKETS)[2:]}, "seek": {a: dict(old), b: dict(old)}}
    for _ in range(10):
        u.look_back(st, new_res())
        st = json.loads(json.dumps(st))
    assert st["who"][a] == ["0x" + "01" * 20] and st["who"][b] == []
    n["eth_call"] = 0
    u.look_back(st, new_res())
    assert n["eth_call"] == 0


# ---------- Impermax・Tarot の通貨の側（base・op） ----------

TOKDEBT = ("fb_liq_impermax_tokdebt_base", "fb_liq_impermax_tokdebt_op")
LP_K = {"xr": E18, "p": (E18, E18 // 1000), "cs": 100 * E18, "rate": (0, 0), "acc": (0, 0), "vxr": E18, "r": (50 * E18, 50_000 * E18), "ts": 100 * E18, "fee": 30}
LP_OPEN = (15 * E18, 0, 10_000 * E18)                   # 担保 15・現金でない側の借金 10 相当（必要 15.27）→ 健全度 0.98
PORTS = (A(0x51), A(0x52), A(0x53))


def lp_env(u, monkeypatch, ports=None):
    """偽の池 2 つ・割れた口座 1 つ。ports = {口: (現金, 手数料の率) か None（読めない）}。simulate は口ごとに決めた答え。→ (見る関数, 動かせる値, state)"""
    cash, x = next(iter(u.CASH)), A(9)
    monkeypatch.setattr(u, "MARKETS", tuple((f"0xc{i}", A(0xB0 + 2 * i), A(0xB1 + 2 * i), "v", "p", cash, x, 18, 18, False, 0, 1414210000000000000, 1080000000000000000,
                                             1040000000000000000, f"CASH/X{i}") for i in (0, 1)))
    monkeypatch.setattr(u, "SOURCES", {x: PORTS})
    now = {"ts": 1000, "acc": {(0, A(1)): LP_OPEN, (1, A(2)): (16 * E18, 0, 10_000 * E18)}, "no_pool": set(), "bad": set(), "tried": [],
           "ports": ports or {b: (E18 * 10 ** 6, 10 ** 14) for b in PORTS}}

    def multi(calls, block="latest"):
        out = []
        for to, d in calls:
            p = now["ports"][to]
            out.append(b"" if p is None else w(p[0 if d[:4] == u.sel("totalBalance()") else 1]))
        return out

    def simulate(i, user, repay, cash_in, src, eth, gas_price, block="latest", at=None):
        now["tried"].append(src[2])
        if src[2] in now["bad"]:
            return None, "sim_revert_protocol"
        return {"pool": "CASH/X", "user": user, "side": 1, "repay": repay, "fee": 1, "pay": cash_in, "source": src[2], "profit_raw": 10 ** 18, "profit_usd": 5.0,
                "gas": 10 ** 6, "gas_usd": 0.02, "net_usd": 4.98}, None
    monkeypatch.setattr(u, "markets", lambda idx, block="latest": ({i: dict(LP_K) for i in idx if i not in now["no_pool"]}, now["ts"], 1.0))
    monkeypatch.setattr(u, "accounts", lambda rows, block="latest": [now["acc"][r] for r in rows])
    monkeypatch.setattr(u, "liq_data", lambda i, a, repay, fee, pay, source, least: bytes.fromhex(source[2:]))
    monkeypatch.setattr(u, "simulate", simulate)
    monkeypatch.setattr(u, "multi", multi)
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(1))
    st = {"reh_t": u.time.time()}

    def see(sec=5, full=True):
        now["ts"] += sec
        res = new_res()
        u.look(st, res, [(0, A(1)), (1, A(2))], now["ts"] // 2, full)
        return res
    return see, now, st


@pytest.mark.parametrize("name", TOKDEBT)
def test_tokdebt_next_source_when_the_biggest_fails(name, monkeypatch):
    """現金がいちばん多い口の試算だけが取り消しになるとき、次の口で依頼を出す。1 つ目が通れば 2 つ目は試さない。"""
    u = load(name)
    see, now, st = lp_env(u, monkeypatch, {PORTS[0]: (9 * 10 ** 24, 10 ** 14), PORTS[1]: (5 * 10 ** 24, 10 ** 14), PORTS[2]: (10 ** 24, 10 ** 14)})
    now["bad"] = {PORTS[0]}
    r = see()
    assert r["positive"] == 1 and [x["data"] for x in r["intents"]] == [PORTS[1]] and r["fail_kind"] == {}
    now["bad"], now["tried"][:] = set(PORTS), []
    r = see()
    assert "intents" not in r and r["fail_kind"] == {"sim_revert_protocol": 1} and set(now["tried"]) == set(PORTS[:2])      # 3 つ目までは広げない
    now["bad"], now["tried"][:] = set(), []
    see()
    assert set(now["tried"]) == {PORTS[0]}


@pytest.mark.parametrize("name", TOKDEBT)
def test_tokdebt_unread_source_is_not_an_empty_source(name, monkeypatch):
    """借りる先が全部読めないときは rpc_denied（資金不足とは分からない）。全部読めて現金 0・手数料が高すぎるときだけ no_route。1 つでも使える口が読めれば進む。"""
    u = load(name)
    see, now, st = lp_env(u, monkeypatch, dict.fromkeys(PORTS))
    r = see()
    assert r["fail_kind"] == {"rpc_denied": 1} and r["errors"] == 1 and "intents" not in r
    now["ports"] = {PORTS[0]: (0, 10 ** 14), PORTS[1]: (0, 10 ** 14), PORTS[2]: (10 ** 24, 10 ** 17)}
    r = see()
    assert r["fail_kind"] == {"no_route": 1} and r["errors"] == 0 and now["tried"] == []
    now["ports"] = {PORTS[0]: None, PORTS[1]: (10 ** 24, 10 ** 14), PORTS[2]: None}
    assert len(see()["intents"]) == 1
    now["ports"], st["reh_t"], now["acc"][(0, A(1))] = dict.fromkeys(PORTS), 0, (15 * E18, 0, 9_800 * E18)      # 下見（まだ割れていない人）も同じ
    monkeypatch.setattr(u, "cross_at", lambda *a: now["ts"] + 9)
    see()
    assert {x["why"] for x in st["rehearsal"]} == {"rpc_denied"}


@pytest.mark.parametrize("name", TOKDEBT)
def test_tokdebt_same_cash_takes_the_lower_fee(name, monkeypatch):
    u = load(name)
    lp_env(u, monkeypatch, {PORTS[0]: (10 ** 24, 3 * 10 ** 14), PORTS[1]: (10 ** 24, 10 ** 14), PORTS[2]: (2 * 10 ** 24, 5 * 10 ** 14)})
    assert [b for _, _, b in u.sources([A(9)])[A(9)]] == [PORTS[2], PORTS[1], PORTS[0]]


@pytest.mark.parametrize("name", TOKDEBT)
@pytest.mark.parametrize("how", ["account", "pool"])
def test_tokdebt_unread_account_is_not_gone(name, how, monkeypatch):
    """口座か池が一度読めなかっただけで、機会が消えたことにしない：戻った時に数え直さず、出し直さず、重点の一覧にも残す。"""
    u = load(name)
    see, now, st = lp_env(u, monkeypatch)
    a = see()
    assert a["positive"] == 1 and len(a["intents"]) == 1 and [0, A(1)] in st["hot"] and [1, A(2)] in st["hot"]
    if how == "account":
        now["acc"][(0, A(1))] = None
    else:
        now["no_pool"] = {0}
    b = see()
    assert "intents" not in b and "gone_block" not in st["episodes"][0] and [0, A(1)] in st["hot"] and st["hot"].count([1, A(2)]) == 1
    now["acc"][(0, A(1))], now["no_pool"] = LP_OPEN, set()
    c = see()
    assert c["positive"] == 0 and "intents" not in c and c["sim_positive_now"] == 1 and st["hot"].count([0, A(1)]) == 1
    now["acc"][(0, A(1))] = (0, 0, 0)                   # 本当に無くなった時は、今までどおり終わりにする
    see()
    assert "gone_block" in st["episodes"][0] and [0, A(1)] not in st["hot"]


@pytest.mark.parametrize("name", TOKDEBT)
def test_tokdebt_waits_for_a_new_block(name, monkeypatch):
    """ブロックが進んでいない間は、同じ答えになる重い試算をやり直さない。依頼が出たら待たずに渡す。"""
    u = load(name)

    class Clock:
        now = 1000.0

        def time(self):
            return self.now

        def sleep(self, s):
            self.now += s
    clock, seen = Clock(), []
    monkeypatch.setattr(u, "time", clock)
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(500 + int(clock.now - 1000) // 6))      # 6 秒に 1 ブロック
    monkeypatch.setattr(u, "look", lambda state, res, rows, head, full: seen.append(head) or 0.99)
    monkeypatch.setattr(u, "follow", lambda *a: None)
    st, res = {"full_t": 999, "hot": [[0, A(1)]]}, new_res()
    u._step(st, res)
    assert seen == sorted(set(seen)) and seen[:3] == [500, 501, 502] and res["looks"] == len(seen)
    t = st["full_t"] = clock.now
    monkeypatch.setattr(u, "look", lambda state, res, rows, head, full: res.setdefault("intents", [1]) and 0.99)
    u._step(st, new_res())
    assert clock.now == t


def lp_log(u, topic, user, blk):
    t = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    return {"address": u.MARKETS[0][2], "topics": [topic, t(A(5)), t(user), t(A(6))], "blockNumber": hex(blk), "transactionHash": "0x%x" % blk,
            "data": "0x" + (w(1) + w(2) + w(3) + w(4) + w(5)).hex()}


@pytest.mark.parametrize("name", TOKDEBT)
def test_tokdebt_ended_episode_is_not_a_win(name, monkeypatch):
    """同じ口座の前の機会が終わった後の、見つけていない別の清算は勝ちに数えない。続いている機会・消えた時の清算は今までどおり勝ち。"""
    u = load(name)
    assert u.tok_side(0) == 1
    logs = [lp_log(u, u.T_LIQ, A(1), 5000), lp_log(u, u.T_LIQ, A(2), 5001), lp_log(u, u.T_LIQ, A(3), 5002)]
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: [x for x in logs if x["address"] in p[0]["address"]])
    st = {"fwd": 4900, "first_block": 4000, "episodes": [{"i": 0, "user": A(1), "block": 4100, "gone_block": 4200}, {"i": 0, "user": A(2), "block": 4100},
                                                         {"i": 0, "user": A(3), "block": 4100, "gone_block": 5001}]}
    res = new_res()
    u.follow(st, res, 5100)
    assert {t["user"]: t["race"] for t in st["takes"]} == {A(1): "lost_race", A(2): "won_race", A(3): "won_race"} and res["fail_kind"] == {"race_lost": 1}


@pytest.mark.parametrize("name", TOKDEBT)
def test_tokdebt_new_borrower_is_watched_at_once(name, monkeypatch):
    """借りた印で見つけた人は、次の全員の読み直し（5 分後）を待たずに次の回から見る。"""
    u = load(name)
    logs = [lp_log(u, u.T_BORROW, A(0x77), 5000), lp_log(u, u.T_BORROW, A(0x77), 5001)]
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: [x for x in logs if x["address"] in p[0]["address"]])
    st = {"fwd": 4900, "first_block": 4000, "hot": [[0, A(1)]]}
    u.follow(st, new_res(), 5100)
    assert A(0x77) in st["users"]["0"] and st["hot"] == [[0, A(1)], [0, A(0x77)]]
    st = {"fwd": 4900, "first_block": 4000, "hot": [[0, A(1)]]}
    logs[:] = [{**x, "address": u.MARKETS[0][1]} for x in logs]          # 現金の側だけを借りた人（今の単位の仕事）は、重点の一覧には入れない
    u.follow(st, new_res(), 5100)
    assert A(0x77) in st["users"]["0"] and st["hot"] == [[0, A(1)]]


# ---------- LayerBank（Robinhood Chain） ----------

ROBIN = "fb_liq_layerbank_robinhood"


def robin_sims(monkeypatch, cash, answer):
    """担保 C → 借入 D の道が 1 本、利益の道 D → 受け取る通貨が 3 本。cash ＝ Morpho の残高（None は読めない）。answer(利益の道の番号, 返す額) ＝ 儲け か None（利益の道のプールが断る）。
    call は本番と同じ中身を読み、フラッシュの止まった Pool から借りれば "91" で断る。→ (simulate の答え, 理由の一覧, 試した [(貸し手, 利益の道の番号, 返す額)])"""
    u, c, d, now = load(ROBIN), A(5), A(9), 1000.0
    u.PIN.update(block=None, until=None)
    out, tried, rv = [A(0xE1), A(0xE2), A(0xE3)], [], []

    def call(to, data, frm=None, override=None, block="latest"):
        steps = decode([u.STEP, "address", "uint256", "address[]"], data[4:])[0]
        lender, body = steps[0][0], steps[0][4][4:]
        amount = decode(["address", "uint256", "bytes"], body)[1] if lender == u.MORPHO else decode(["address", "address", "uint256", "bytes", "uint16"], body)[2]
        ex = out.index(steps[1][0])
        tried.append((lender, ex, amount))
        got = answer(ex, amount)
        if lender != u.MORPHO:
            bad = u.E_STEP + encode(["uint256", "bytes"], [0, u.sel("Error(string)") + encode(["string"], ["91"])])
        elif got is None:
            bad = u.E_STEP + encode(["uint256", "bytes"], [1, b""])
        else:
            bad = u.E_NOPROFIT + encode(["uint256", "uint256"], [got, 2 ** 200])
        raise u.RpcError({"message": "execution reverted", "data": "0x" + bad.hex()})
    monkeypatch.setattr(u, "call", call)
    monkeypatch.setattr(u, "multicall", lambda calls, block="latest": [(cash is not None, b"" if cash is None else w(cash))])
    st = {"routes": {c + "|" + d: {"t": now, "r": [[[A(0x51), 0, d]]]}, d + "|" + u.CASH_OUT: {"t": now, "r": [[[p, 0, u.CASH_OUT]] for p in out]}}}
    best = u.simulate(st, A(0xB0), {"coll": c, "debt": d, "amount": 160_000, "debt_dec": 6}, now, u.time.time() + 60, rv)
    return u, best, rv, tried


def test_robinhood_unread_morpho_is_not_an_empty_morpho(monkeypatch):
    """Morpho の残高が読めないだけなら、フラッシュの止まった Pool に替えない。本当に 0 なら、今までどおり Pool に聞いて "91" が理由に出る。"""
    u, best, rv, tried = robin_sims(monkeypatch, None, lambda ex, a: a)
    assert best and best["lender"] == u.MORPHO and best["amount"] == 160_000 and {x[0] for x in tried} == {u.MORPHO}
    u, best, rv, tried = robin_sims(monkeypatch, 0, lambda ex, a: a)
    assert best is None and {x[0] for x in tried} == {u.POOL} and rv
    u, best, rv, tried = robin_sims(monkeypatch, 50_000, lambda ex, a: a)                    # 足りる大きさだけ Morpho で通る
    assert best["lender"] == u.MORPHO and best["amount"] <= 50_000


def test_robinhood_next_exit_when_the_first_is_dead(monkeypatch):
    """利益を替える 1 本目のプールだけが断るとき、次の道で案を作る。増える試算は、替えた回数の分だけ。"""
    _, best, rv, all_ok = robin_sims(monkeypatch, 10 ** 9, lambda ex, a: a)
    assert best["exit"][0][0] == A(0xE1) and not rv
    _, best, rv, tried = robin_sims(monkeypatch, 10 ** 9, lambda ex, a: None if ex == 0 else a * (10 - ex) // 10)
    assert best and best["exit"][0][0] == A(0xE2) and best["amount"] == 160_000 and best["profit"] == 144_000 and len(tried) <= len(all_ok) + 2
    _, best, rv, tried = robin_sims(monkeypatch, 10 ** 9, lambda ex, a: a if ex == 2 else None)
    assert best["exit"][0][0] == A(0xE3) and best["amount"] == 160_000 and len(tried) <= len(all_ok) + 4
    _, best, rv, tried = robin_sims(monkeypatch, 10 ** 9, lambda ex, a: None)
    assert best is None and {x[1] for x in tried} == {0, 1, 2} and {k for k, _ in rv} == {"sim_revert_swap"}


def test_robinhood_exit_that_only_takes_small_sizes(monkeypatch):
    """1 本目は小さい額だけ良い → 大きい額は次の道で試し、儲けの大きい方を選ぶ。小さい額がいちばん良ければ、1 本目に戻す。"""
    _, best, _, _ = robin_sims(monkeypatch, 10 ** 9, lambda ex, a: (a if a <= 8_000 else None) if ex == 0 else a // 2)
    assert (best["exit"][0][0], best["amount"], best["profit"]) == (A(0xE2), 160_000, 80_000)
    _, best, _, _ = robin_sims(monkeypatch, 10 ** 9, lambda ex, a: (a if a <= 8_000 else None) if ex == 0 else max(0, 4_000 - a // 100))
    assert best["exit"][0][0] == A(0xE1) and best["profit"] >= 4_000


def robin_module():
    spec = importlib.util.spec_from_file_location("robin_chain", ROOT / "tests" / "test_fb_liq_layerbank_robinhood.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ROB = robin_module()
chain = ROB.chain                                        # 偽のチェーンは単位のテストのものを借りる


@ROB.need_evm
def test_robinhood_real_contract_with_a_dead_first_exit(chain, monkeypatch):
    """1 本目の利益のプールに受け取る通貨が無い（swap が断る）→ 2 本目で試算が通り、本当に送っても同じ額が入る。"""
    u = load(ROBIN)
    e = ROB.env_for(u, chain, monkeypatch)
    dead = e["d"]("MockCLPool", ["address", "address", "uint256"], [e["x"], e["k"], 99 * E18 * E18 // (10_000 * 10 ** 6)])
    e["state"]["routes"][e["x"] + "|" + e["k"]]["r"].insert(0, [[dead, 0, e["k"]]])
    best, rv = ROB.go(e)
    assert best and best["exit"][0][0] == e["p2"] and best["amount"] == 1000 * 10 ** 6 and best["sendable"], rv
    ex, before = e["d"]("SharedExecutor", ["address"], [e["me"]]), e["bal"](e["k"], e["me"])
    r = ROB.send(e, ex, u.run_data(ex, best["lender"], e["c"], e["x"], e["who"], best["amount"], best["route"], best["profit"], best["exit"]))
    assert r["status"] == "0x1" and e["bal"](e["k"], e["me"]) - before == best["profit"] and all(e["bal"](t, ex) == 0 for t in e["tokens"])


def robin_step(monkeypatch, bad, positions, pays=(), gas_price=10 ** 9):
    """_step の読み取りを偽物にする。bad ＝ [(借り手, 借入のドル)]、pays ＝ 試算が通る人。→ (単位, 時計 [秒], 試した人, 値段の表)"""
    u = load(ROBIN)
    clock, tried, px = [1_800_000_000.0], [], {u.USDG: 10 ** 8, u.WNATIVE: 1500 * 10 ** 8, A(5): 10 ** 8, A(9): 10 ** 8}

    class Clock:
        time, sleep = staticmethod(lambda: clock[0]), staticmethod(lambda s: None)

    def best_of(st, user, pos, prices, base, now, deadline, reverts):
        pair = u.pick_pair(pos, prices, 10 ** 8, base)
        tried.append(user)
        if user not in pays:
            reverts.append(("sim_revert_swap", "x"))
            return pair, None
        return pair, {"src": "morpho", "lender": u.MORPHO, "route": [[A(0x51), 0, A(9)]], "amount": 10 ** 6, "profit": 10 ** 7, "data": b"", "exit": [], "paid": pair["debt"], "sendable": True}
    for name, f in (("time", Clock), ("rpc", lambda m, p, timeout=20: {"eth_blockNumber": "0x64", "eth_gasPrice": hex(gas_price)}[m]), ("scan", lambda *a: []),
                    ("load_market", lambda st, now: st.update(reserves={}, unit=10 ** 8)), ("unhealthy", lambda st, res: [(b, float(d), 99 * 10 ** 16) for b, d in bad]),
                    ("read_prices", lambda st: dict(px)), ("positions_of", lambda st, user: positions), ("gas_of", lambda data: (10 ** 6, "estimate")), ("best_of", best_of)):
        monkeypatch.setattr(u, name, f)
    u.RUNNER_CTX = {"executors": {u.CHAIN: A(0xEC)}}
    return u, clock, tried, px


def owes(debt, *more):
    return [{"asset": A(5), "dec": 6, "coll": 900 * 10 ** 6, "debt": 0}, {"asset": A(9), "dec": 6, "coll": 0, "debt": debt}, *more]


def test_robinhood_fifth_borrower_gets_a_turn(monkeypatch):
    """試算が通らない大きい 4 人がいても、次の回に 5 人目を試す（25 秒の休みは 60 秒ごとの回では毎回切れる）。"""
    who = [A(0xB0 + i) for i in range(5)]
    u, clock, tried, _ = robin_step(monkeypatch, [(b, 900 - i) for i, b in enumerate(who)], owes(500 * 10 ** 6), pays=who[4:])
    st, got = {}, 0
    for _ in range(3):
        r = u.step(st)
        assert r["errors"] == 0, r
        got += r["sim_positive_step"]
        clock[0] += u.INTERVAL_SEC + 1
    assert set(tried) == set(who) and got == 1 and set(st["tried"]) <= set(who) and json.dumps(st)


def test_robinhood_missing_price_is_retried_soon(monkeypatch):
    """担保の値段・大きい借入の値段が 1 回取れないだけなら、6 時間休ませない。本当の塵は今までどおり休む。"""
    who, big = A(0xB0), A(0xD1)
    for pos, lost in ((owes(500 * 10 ** 6), A(5)), (owes(10 ** 5, {"asset": big, "dec": 6, "coll": 0, "debt": 700 * 10 ** 6}), big)):
        u, clock, tried, px = robin_step(monkeypatch, [(who, 500)], pos, pays=[who])
        st, px[big] = {}, 10 ** 8
        px[lost] = 0
        r = u.step(st)
        assert r["errors"] == 0 and r["fail_kind"] == {"price_unreliable": 1} and not tried
        px[lost] = 10 ** 8
        clock[0] += u.INTERVAL_SEC + 1
        assert u.step(st)["sim_positive_step"] == 1
    u, clock, tried, px = robin_step(monkeypatch, [(who, 0.1)], owes(10 ** 5), pays=[who])
    st = {}
    assert u.step(st)["fail_kind"] == {"dust_skipped": 1} and st["skip"][who] - clock[0] == u.SKIP_DUST_SEC


@pytest.mark.parametrize("gas_price,ok", [(0, False), (10 ** 7, True)])
def test_robinhood_zero_gas_price_is_not_free(monkeypatch, gas_price, ok):
    u, _, _, _ = robin_step(monkeypatch, [(A(0xB0), 500)], owes(500 * 10 ** 6), pays=[A(0xB0)], gas_price=gas_price)
    r = u.step({})
    assert r["errors"] == 0 and r["sim_positive_step"] == int(ok) and len(r.get("intents", [])) == int(ok) and r["fail_kind"] == ({} if ok else {"price_unreliable": 1})


def test_robinhood_unread_sender_is_unknown(monkeypatch):
    """清算した取引の送信者が読めないときは「負け」と決めない。"""
    u, who = load(ROBIN), A(0xB0)

    def judge(answer):
        def rpc(m, p, timeout=20):
            if answer == "boom":
                raise u.RpcError({"message": "no available upstreams"})
            return answer
        monkeypatch.setattr(u, "rpc", rpc)
        st, res = {"episodes": {who: {"block": 90, "t": 0, "net_usd": 1.0}}}, new_res()
        r = u.judge_races(st, [{"user": who, "block": 100, "tx": "0x1", "liquidator": A(9)}], {who}, res)
        assert r["sim_first"] == 1 and not st["episodes"]
        return r["won_race"], r["lost_race"], r["unknown"], res["fail_kind"].get("race_lost", 0)
    assert judge("boom") == judge(None) == judge({}) == (0, 0, 1, 0)
    assert judge({"from": A(5)}) == (0, 1, 0, 1) and judge({"from": u.OUR_SENDER}) == (1, 0, 0, 0)


# ---------- LayerBank（Rootstock） ----------

RSK = "fb_liq_layerbank_rsk"


def rsk_chain(u, monkeypatch, born, moves, broken):
    """born より前は契約が無い（空の答え）。ほかの 2 つの通貨は、できたブロックで 0xfirst が 5,000 ドルずつ借りたまま動かない。moves ＝ {ブロック: (増えるドル, 口座)}。broken ＝ {ブロック: [失敗する通貨の番号, 残りの回数]}（合計の呼び出しだけが失敗する）。→ 読んだブロックの一覧"""
    seen, moves = [], {born: (1, "0xfirst"), **moves}

    def rpc(method, params, timeout=15):
        assert method == "eth_call"
        b, calls = int(params[1], 16), decode(["bool", "(address,bytes)[]"], bytes.fromhex(params[0]["data"][10:]))[1]
        seen.append(b)
        rows = [(True, b"" if b < born else w(sum(v for k, (v, _) in moves.items() if k <= b) * 10 ** d[2] if n == 0 else 5_000 * 10 ** d[2]))
                for n, d in enumerate(u.DEBTS.values())]
        assert len(calls) == len(rows)
        if broken.get(b, ((), 0))[1] > 0:
            broken[b][1] -= 1
            rows = [(False, b"") if n in broken[b][0] else x for n, x in enumerate(rows)]
        return "0x" + encode(["(bool,bytes)[]"], [rows]).hex()
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "users_in_block", lambda b: {moves[b][1]} if b in moves else set())
    return seen


@pytest.mark.parametrize("miss", [(0, 1, 2), (1,)])
def test_rsk_unread_total_is_not_the_start_of_the_market(monkeypatch, miss):
    """過去の 1 点で合計が全部（または 1 つだけ）読めない：0 とは見ずに読み直し、その前にいる借り手も見つける。大きく動いたとも見ない。契約が無い所まで来たら、今までどおり終わる。"""
    u = load(RSK)
    head, born = 200_000, 60_000
    bad = head - 3 * u.HUNT_SPAN
    moves = {70_000: (9_000, "0xold"), 190_000: (8_000, "0xnew")}
    seen = rsk_chain(u, monkeypatch, born, moves, {bad: [miss, 2]})
    st, res = {"users": []}, {}
    for _ in range(4):
        u.hunt(st, res, head)
        json.dumps(st)
    h = st["hunt"]
    assert st["users"] == ["0xfirst", "0xnew", "0xold"] and h["empty"] == 0 and h["unread"] == 0 and "hunt_error" in res      # 空振りの受領書読みも起きない
    assert not h["stack"] and h["next"] == h["floor"] and born - u.HUNT_SPAN <= h["floor"] < born and min(seen) == h["floor"]


def test_rsk_total_that_never_reads_is_skipped_not_the_end(monkeypatch):
    """ずっと読めない 1 点は、4 回で 1 区間だけ飛ばして数を残し、その前を探し続ける。"""
    u = load(RSK)
    head = 200_000
    rsk_chain(u, monkeypatch, 60_000, {70_000: (9_000, "0xold")}, {head - 3 * u.HUNT_SPAN: [(0, 1, 2), 99]})
    st = {"users": []}
    for _ in range(6):
        u.hunt(st, {}, head)
    assert st["users"] == ["0xfirst", "0xold"] and st["hunt"]["unread"] == 1


def test_rsk_search_ended_by_an_old_misread_is_checked_once(monkeypatch):
    """前の版が読み取りの失敗で終えてしまった探索は、終わりの 1 点を 1 回だけ確かめ直し、借金があれば続ける。本当の終わりなら、そのまま（読みは 1 回だけ）。"""
    u = load(RSK)
    head, born = 200_000, 60_000
    seen = rsk_chain(u, monkeypatch, born, {70_000: (9_000, "0xold")}, {})
    stuck = {"next": 150_000, "v": [0.0] * 3, "floor": 150_000, "fwd": head, "fv": [9_000.0, 5_000.0, 5_000.0], "stack": [], "leaves": 0, "empty": 0, "reads": 9, "unread": 0, "fails": 0}
    st = {"users": [], "hunt": json.loads(json.dumps(stuck))}
    for _ in range(3):
        u.hunt(st, {}, head)
        st = json.loads(json.dumps(st))
    assert st["users"] == ["0xfirst", "0xold"] and st["hunt"]["floor"] < born and st["hunt"]["empty"] == 0
    n = len(seen)
    u.hunt(st, {}, head)
    assert len(seen) == n
    st = {"users": [], "hunt": {**stuck, "next": 50_000, "floor": 50_000}}
    seen.clear()
    for _ in range(3):
        u.hunt(st, {}, head)
    assert seen == [50_000] and st["users"] == [] and st["hunt"]["floor"] == 50_000


def test_rsk_indirect_borrower_in_the_same_block(monkeypatch):
    """同じブロックに、LayerBank を直接呼んだ小さい借り手と、別の契約を通した大きい借り手がいる → 2 人とも拾う。"""
    u = load(RSK)
    bor = next(k for k, v in u.USER_AT.items() if v == 2)
    log = lambda a: {"address": u.LEND, "topics": [bor, "0x" + "0" * 64, "0x" + a[2:].rjust(64, "0")]}  # noqa: E731
    logs = {"0x1": [log(A(0xB1))], "0x2": [log(A(0xB2))], "0x3": [], "0x4": [log(A(0xB4))]}
    txs = [{"hash": h, "to": to, "input": "0x" + "00" * 8} for h, to in (("0x1", A(0x77)), ("0x3", A(0x78)), ("0x2", u.LEND), ("0x4", A(0x79)))]
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=0: {"transactions": txs} if m == "eth_getBlockByNumber" else {"logs": logs[p[0]]})
    assert u.users_in_block(5) == {A(0xB1), A(0xB2), A(0xB4)}


def rsk_steps(monkeypatch, blocks):
    """借り手 1 人（いつも割れていて 5 ドル黒字）を 1 ブロックずつ見る。blocks ＝ [その回に読めないもの の集まり]：row ＝ 口座の行、w ＝ 預けた WRBTC だけ、px ＝ 値段、gas ＝ ガス単価。→ (state, 各回の答え)"""
    u, who, now = load(RSK), A(0xB0), {"miss": (), "head": 100}
    price = u.sel("getAssetPrice(address)")

    def multi(calls, b):
        out = []
        for to, d in calls:
            if d[:4] == price:
                out.append(None if "px" in now["miss"] else w(1000 * 10 ** 8))
            elif d[:4] == u.sel("getUserAccountData(address)"):
                out.append(None if "row" in now["miss"] else b"".join(map(w, (1000 * 10 ** 8, 900 * 10 ** 8, 0, 0, 0, 99 * 10 ** 16))))
            elif to == u.AW:
                out.append(None if "w" in now["miss"] else w(E18))
            else:
                out.append(w(900 * 10 ** next(x[2] for x in u.DEBTS.values() if x[1] == to)))
        return out
    monkeypatch.setattr(u, "multi", multi)
    monkeypatch.setattr(u, "hunt", lambda *a: None)
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=0: hex(now["head"]) if m == "eth_blockNumber" else hex(0 if "gas" in now["miss"] else 10 ** 7))
    monkeypatch.setattr(u, "evaluate", lambda x, row, b, gas_price, res: [{"debt": "usdt0", "amount": 1, "net": 5 * E18 // 1000}])
    st, out = {"users": [who], "n": 0}, []
    for miss in blocks:
        now["miss"], now["head"] = miss, now["head"] + 1
        out.append(u.step(st))
        assert out[-1]["errors"] == 0, out[-1]
        st = json.loads(json.dumps(st))
    return st, out


@pytest.mark.parametrize("miss", ["row", "w"])
def test_rsk_unread_borrower_is_not_gone(monkeypatch, miss):
    """勝ちと数えた機会の途中で、口座（または預けた担保）が 1 回読めない → 機会を終わりにせず、同じ機会の勝ちを 2 回数えない。"""
    st, out = rsk_steps(monkeypatch, [(), (), (miss,), (), ()])
    assert sum(r["opportunities"] for r in out) == 1 and sum(r["positive"] for r in out) == 1 and sum(r["est_net_usd"] for r in out) == 5.0
    assert st["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and len(st["eps"]) == 1
    st, out = rsk_steps(monkeypatch, [(), (miss,), ()])                                       # 次のブロックが読めなければ、勝ちとは言えない
    assert st["race_cum"] == {"won_race": 0, "lost_race": 0, "unknown": 1} and sum(r["positive"] for r in out) == 0


def test_rsk_unread_borrower_stays_on_the_watch_list(monkeypatch):
    """全員の読み直しの回に読めなかった人を、見張りの一覧から外さない（外すと、次の読み直しまで約 10 分見ない）。読めて健全なら外す。"""
    u, who, head, st = load(RSK), A(0xB0), [100], {"users": [A(0xB0)]}
    row = {"coll": 1.0, "debt": 900.0, "hf": 1.05, "w": 1.0, "usdt0": 900.0, "usdrif": 0.0, "doc": 0.0}
    monkeypatch.setattr(u, "multi", lambda c, b: [w(1)] * len(c))
    monkeypatch.setattr(u, "hunt", lambda *a: None)
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=0: hex(head[0]))

    def reread(rows):
        monkeypatch.setattr(u, "read_users", lambda us, b: rows)
        st["read_n"], head[0] = -1, head[0] + 1
        assert u.step(st)["errors"] == 0
        return st["near"]
    assert reread({who: row}) == [who] and reread({}) == [who] and reread({who: {**row, "hf": 2.0}}) == [] and reread({}) == []


@pytest.mark.parametrize("miss", ["px", "gas"])
def test_rsk_no_win_without_a_price(monkeypatch, miss):
    """WRBTC の値段・ガス単価が読めない回は、0 ドルの勝ち・ガス代 0 の勝ちに数えない。続いている機会は残す。"""
    st, out = rsk_steps(monkeypatch, [(miss,), (miss,), (miss,)])
    assert all(r["positive"] == r["opportunities"] == r["sim_positive_step"] == 0 and r["fail_kind"] == {"price_unreliable": 1} for r in out) and not st.get("eps")
    st, out = rsk_steps(monkeypatch, [(), (), (miss,), ()])
    assert sum(r["positive"] for r in out) == 1 and sum(r["opportunities"] for r in out) == 1 and len(st["eps"]) == 1

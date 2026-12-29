"""12-27 の直しを読み直して見つけた分（12-29）を確かめる。ネットワークなし、偽の RPC。
・通信の失敗だけが続く人が、試算の枠とログの読み取りを止めない  ・ガス単価 0 を、ガス代 0 の黒字と数えない"""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def load(name):
    return module(ROOT / "bots" / name / "unit.py", name + "_r3s")


def helper(name):
    return module(ROOT / "tests" / f"test_review3_{name}_1227.py", name + "_r3s")


def A(i):
    return "0x" + f"{i:040x}"


COMP = ["fb_liq_benqi_avax", "fb_liq_comp2_main_eth", "fb_liq_mendi_linea", "fb_liq_moonwell_op", "fb_liq_tectonic_cro", "fb_liq_tectonic_d_cro", "fb_liq_tectonic_l_cro"]


@pytest.mark.parametrize("err", ["invalid opcode: INVALID", "timed out"])
@pytest.mark.parametrize("name", COMP)
def test_people_who_always_fail_do_not_hold_the_slots(name, err, monkeypatch):
    """毎回「通信の失敗」に分類される大口が枠の数だけ居続けても、小さい人に番が来て、ログも読み続ける。"""
    u, now, scans, tried = load(name), [1_800_000_000.0], [], []
    big, small = [A(i) for i in range(1, u.MAX_CANDIDATES + 1)], A(99)
    pair = {"repay": 10 ** 18, "repay_usd": 100., "coll_usd": 100., "debt_price": 10 ** 18, "t_debt": A(500), "t_coll": A(501), "m_debt": A(500), "m_coll": A(501)}

    def simulate(state, b, p, t0, deadline, reverts, *a):
        tried.append(b)
        reverts.append(("sim_revert_swap", "x") if b == small else u.classify_revert(u.RpcError({"code": -32000, "message": err})))

    def scan(*a):
        scans.append(now[0])
        return []
    fake = {"time": SimpleNamespace(time=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s)), "rpc": lambda *a, **k: "0x64", "load_markets": lambda *a: None,
            "positions_of": lambda *a, **k: [{}], "pick_pair": lambda *a, **k: dict(pair), "simulate": simulate, "scan": scan, "note_debts": lambda *a: None,
            "shortfalls": lambda *a: [(b, 10 ** 18) for b in big] + [(small, 10 ** 17)], "judge_races": lambda *a: {}, "refresh": lambda *a: None,
            "avax_price": lambda *a: 20., "eth_price": lambda *a: 20., "cro_price": lambda *a: 20., "native_price": lambda *a: 20., "warm_routes": lambda *a: None,
            "release_cash_wait": lambda *a: None}
    for k, v in fake.items():
        if hasattr(u, k):
            monkeypatch.setattr(u, k, v)
    u.PIN["read"] = set()
    st = {"markets": {A(500): A(1), A(501): A(2)}, "borrowers": {b: 1 for b in big + [small]}, "markets_skipped": 0, "cf": 1, "inc": 1, "core": A(3), "fwd": 1, "back": 0, "back_floor": 0,
          "hot": big, "debt": {}, "active": {}, "episodes": {}, "skip": {}, "asked": {}, "race_cum": {}}
    for _ in range(8):
        res = {"opportunities": 0, "est_net_usd": 0., "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
        u.PIN["block"] = None
        u._step(st, res)
        st = json.loads(json.dumps(st))
        now[0] += 30
    assert small in tried and set(big) <= set(tried) and len(scans) >= 4, (tried.count(small), len(scans))


def test_euler_multi_unknown_results_go_to_the_back(monkeypatch):
    """通信の失敗でまだ分からない（None）大口が枠の数だけ居ても、小さい人に順番が回る。休みは付けない。"""
    b = helper("lend_b")
    for name, chain in (("fb_liq_euler_multi", "bsc"), ("fb_liq_euler_eth", "ethereum")):
        u, tried, st = load(name), [], {}
        who = [A(0x6000 + i) for i in range(u.MAX_CAND + 1)]
        for k, v in {"rpc": lambda *a, **k: hex(1000), "scan": lambda *a: None, "read": lambda *a: [b.multi_row(x, usd=1000.0 - i) for i, x in enumerate(who)],
                     "evaluate": lambda chain, st, res, p, now, px: tried.append(who.index(p["user"])) or (True if p["user"] == who[-1] else None)}.items():
            monkeypatch.setattr(u, k, v)
        for t in (100, 200, 300):
            u.one_chain(chain, st, t, {})
        n = u.MAX_CAND
        assert tried[:n] == list(range(n)) and tried[n] == tried[2 * n] == n and st["wait"] == {}, (name, tried)


# ---------- ガス単価 0 ----------

@pytest.mark.parametrize("name", ["fb_liq_aave2_radiant_base", "fb_liq_aave3_megaeth", "fb_liq_aave3_neverland_monad"])
@pytest.mark.parametrize("gas,ok", [(10 ** 9, 1), (0, 0)])
def test_aave_zero_gas_price(name, gas, ok, monkeypatch):
    t, u, who = helper("aave3a"), load(name), A(0xB0)
    t.drive(u, monkeypatch, [(who, 500)], lambda b: t.owes(), pays=[who], gas_price=gas, route=t.HOP3)
    r = u.step({})
    assert r["errors"] == 0 and r["sim_positive_step"] == ok and r["fail_kind"].get("price_unreliable", 0) == 1 - ok, r


def test_euler_eth_zero_gas_price(monkeypatch):
    t, u = helper("lend_a"), load("fb_liq_euler_eth")
    _, px = t.eth_forms(u, monkeypatch, [("loan", 2.5, 1_000_000)])
    monkeypatch.setattr(u, "rpc", lambda *a, **k: "0x0")
    res = t.eth_res()
    assert u.evaluate("ethereum", {}, res, {"user": A(1), "vault": next(iter(u.SEEDS["ethereum"])), "hf": 0.98, "usd": 100.0}, 0, px) is None
    assert "intents" not in res and res["positive"] == 0 and res["fail_kind"] == {"price_unreliable": 1}


def test_phiat_zero_gas_price(monkeypatch):
    u, seen = load("fb_liq_aave2_phiat_pls"), []
    for k, v in {"rpc": lambda m, *a, **k: "0x0" if m == "eth_gasPrice" else "0x64", "load_market": lambda *a: None, "scan": lambda *a: [], "judge_races": lambda *a: None,
                 "read_prices": lambda *a: {}, "pls_usd": lambda *a: 1e-5, "look": lambda *a: seen.append(1)}.items():
        monkeypatch.setattr(u, k, v)
    r = u.step({})
    assert not seen and r["fail_kind"].get("price_unreliable") == 1 and "intents" not in r, r


def test_morpho_xdc_zero_gas_price_and_an_old_take(monkeypatch):
    u, res = load("fb_liq_morpho_xdc"), None
    st = {"episodes": {A(7): {"block": 500, "net_usd": 1.0}}, "asked": {A(7): [1, 3]}, "users": [A(7)], "watched": [A(7)], "first_block": 1}
    u.judge(st, [(495, "0x1", A(8), A(7))], {"fail_kind": {}, "errors": 0})
    assert A(7) in st["episodes"] and st["asked"] == {A(7): [1, 3]}                   # 前の清算のログが後から届いても、残りの記録は消さない
    u.judge(st, [(505, "0x2", A(8), A(7))], {"fail_kind": {}, "errors": 0})
    assert st["episodes"] == {} and st["asked"] == {}
    monkeypatch.setattr(u, "best_size", lambda p, *a: p.__setitem__("cap", 1) or ({"profit": 10 ** 24, "legs": [], "repay": 1, "shares": 1}, 6))
    monkeypatch.setattr(u, "load_pools", lambda *a: [])
    monkeypatch.setattr(u, "run_data", lambda *a: b"\x01")
    monkeypatch.setattr(u, "rpc", lambda m, *a, **k: {"eth_estimateGas": "0xdbba0", "eth_gasPrice": "0x0"}[m])
    res = {"candidates": [], "opportunities": 0, "positive": 0, "sim_positive_now": 0, "sim_positive_step": 0, "est_net_usd": 0.0, "fail_kind": {}, "errors": 0}
    u.evaluate({}, res, {"user": A(7), "debt": 10 ** 8, "raw_debt": 10 ** 8, "coll": 10 ** 18, "limit": 9 * 10 ** 7, "hf": .9, "shares": 1}, 500, 10 ** 24, 1000)
    assert res["fail_kind"] == {"price_unreliable": 1} and res["positive"] == 0 and "intents" not in res

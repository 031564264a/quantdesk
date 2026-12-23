"""P179：Polygon の Aave v2 の 3 単位は、試す人がいない回（割れている人が全員 skip 中）に値段とガス価格を毎回読まない。試す人がいれば必ず読む。"""
import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
UNITS = ["fb_liq_aave2_poly_3f4a", "fb_liq_aave2_curve_poly", "fb_liq_aave2_loop_poly"]
A, B = "0x" + "11" * 20, "0x" + "22" * 20


@pytest.mark.parametrize("name", UNITS)
def test_idle_runs_do_not_read_prices(name, monkeypatch):
    spec = importlib.util.spec_from_file_location("idle_" + name, ROOT / "bots" / name / "unit.py")
    u = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(u)
    clock, n, tried = [1_000_000.0], {"price": 0, "gas": 0}, []

    def rpc(method, params, timeout=20):
        n["gas"] += method == "eth_gasPrice"
        return hex(10 ** 10)

    def prices(state):
        n["price"] += 1
        return {}

    def pos(state, user):
        tried.append((user, n["price"]))
        return []

    bad = [(A, 5, 9 * 10 ** 17)]
    for k, v in {"rpc": rpc, "read_prices": prices, "base_and_native": lambda p, unit: (2000.0, 0.5), "load_market": lambda s, t: None,
                 "fast_intents": lambda s, r, t: False, "scan": lambda s, h, r: [], "judge_races": lambda s, f, k, r: {},
                 "unhealthy": lambda s: list(bad), "positions_of": pos, "pick_pair": lambda *a: None}.items():
        monkeypatch.setattr(u, k, v)
    if hasattr(u, "forecast"):
        monkeypatch.setattr(u, "forecast", lambda s, t: None)
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    st = {"unit": 10 ** 18, "reserves": {}}

    def run():
        res = {"fail_kind": {}, "fail_by_kind": {}, "errors": 0, "opportunities": 0, "positive": 0, "sim_positive_step": 0, "est_net_usd": 0.0}
        u._step(st, res)
        clock[0] += 5
        return res

    run()
    assert n == {"price": 1, "gas": 1} and tried == [(A, 1)] and A in st["skip"]      # 初めての人：値段を読んで試す
    r = run()
    assert n == {"price": 1, "gas": 1} and r["native_usd"] == 0.5 and st["base_usd"] == 2000.0      # 全員 skip 中：読まない
    bad.append((B, 3, 9 * 10 ** 17))
    run()
    assert n == {"price": 2, "gas": 2} and tried[-1] == (B, 2)      # 新しく割れた人：その回に今の値段を読み直してから試す
    clock[0] += u.PRICE_IDLE_SEC
    run()
    assert n == {"price": 3, "gas": 3} and len(tried) == 2          # 試す人がいなくても 60 秒に 1 回は読む（線引きの値段を古くしない）

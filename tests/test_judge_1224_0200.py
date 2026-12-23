"""12-24 paper-judge：遅れた提供元の「block is out of range」を eth_call でも別の提供元へ回す（P184）、売れる担保を選ぶ（P185）。"""
import importlib.util
from pathlib import Path

import pytest

from tests.test_relay_not_available_1223 import CALL, LOGS, run

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_p185", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize("method,params", [("eth_call", [CALL[0], "0x5226b97"]), ("eth_getBlockByNumber", ["0x5226b97", False]), ("eth_getLogs", LOGS)])
def test_block_out_of_range_goes_to_another_provider(method, params):
    res, asked, first = run({"code": -32019, "message": "block is out of range"}, method, params)
    assert res.get("result") and len(asked) == 2
    assert not first.bad_methods and first.cooldown_until <= 0.0


def test_revert_with_similar_words_is_returned():
    res, asked, _ = run({"code": 3, "message": "execution reverted: block is out of range", "data": "0x"}, "eth_call", CALL)
    assert res["error"]["code"] == 3 and len(asked) == 1


u = load("fb_liq_venus_zksync")
USER = "0x" + "12" * 20
WUSDM = "0x" + "ab" * 20


def positions(*colls):
    return [{"v": "vusdt", "asset": u.USDT, "debt": 9_000_000, "price": 10 ** 30, "debt_usd": 9000.0, "coll_usd": 0.0, "member": True}] + [
        {"v": v, "asset": a, "debt": 0, "price": 1, "debt_usd": 0.0, "coll_usd": usd, "member": True} for v, a, usd in colls]


def drive(monkeypatch, pos, t0=1000.0):
    """try_users を 1 回動かす。WETH だけ売る道がある。→ (試算に渡った組, res, state, cands)"""
    seen, res, cands = [], {"fail_kind": {}, "errors": 0, "opportunities": 0, "positive": 0, "est_net_usd": 0.0, "sim_positive_step": 0}, []
    state = {"market": {"v": ["vweth"], "und": {"vweth": u.WNATIVE}}, "borrowers": {USER: {}}}
    monkeypatch.setattr(u, "read_prices", lambda s: {"vweth": 1500 * 10 ** 18})
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: "0x5f5e100")
    monkeypatch.setattr(u, "positions_of", lambda s, a, p, block="latest": pos)
    monkeypatch.setattr(u, "routes_for", lambda s, c, d, now: [[["pool", 4, d]]] if c == u.WNATIVE else [])

    def sim(s, a, pair, now, deadline, reverts, block="latest"):
        seen.append(pair["v_coll"])
        reverts.append(("no_route", "no_route") if pair["coll"] != u.WNATIVE else ("sim_revert_swap", "SwapShort"))
    monkeypatch.setattr(u, "simulate", sim)
    u.try_users(state, res, [USER], 1, t0, 9e18, cands, {})
    return seen, res, state, cands


def test_smaller_sellable_collateral_is_tried(monkeypatch):
    seen, res, state, _ = drive(monkeypatch, positions(("vwusdm", WUSDM, 950_000.0), ("vweth", u.WNATIVE, 5000.0)))
    assert seen == ["vweth"] and "no_route" not in res["fail_kind"]
    assert state["skip"][USER] == 1000.0 + u.SKIP_FAIL_SEC           # 売れなかっただけなら、今までどおりすぐ見直す


def test_unsellable_only_is_counted_once_per_half_hour(monkeypatch):
    seen, res, state, cands = drive(monkeypatch, positions(("vwusdm", WUSDM, 950_000.0)))
    assert seen == ["vwusdm"] and res["fail_kind"] == {"no_route": 1} and cands[0]["result"] == "no_route"
    assert state["skip"][USER] == 1000.0 + 1800


def test_without_the_filter_the_choice_is_unchanged():
    pos = positions(("vwusdm", WUSDM, 950_000.0), ("vweth", u.WNATIVE, 5000.0))
    assert u.pick_pair(pos)["v_coll"] == "vwusdm"

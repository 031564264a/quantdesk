"""12-25 paper-judge：同じ理由だけで断られ続ける人は、機会に数えない（fb_liq_aave2_radiant_base の "23"、fb_liq_aave3_neverland_monad の売り場の無い担保）。
大きい人の試算は止めない。売り場の値段が理由の取り消し・理由が混ざる回・1 回でも通った人は、今までどおり数える。"""
import pytest

from test_ask_again_1225 import WHO, load

UNITS = ["fb_liq_aave2_radiant_base", "fb_liq_aave3_megaeth", "fb_liq_aave3_neverland_monad"]
STUCK = {"protocol": [("sim_revert_protocol", "0x08c379a0")] * 18, "no_pool": [("sim_revert_route", "no_pool")]}
ALIVE = {"swap": [("sim_revert_swap", "0x08c379a0")] * 3, "mixed": [("sim_revert_protocol", "a"), ("sim_revert_protocol", "b")], "route": [("sim_revert_route", "other")],
         "nothing": []}


def go(unit, monkeypatch, reverts, debt, rounds=8):
    """reverts：{借り手: 取り消しの並び。None なら試算が通る} → (回ごとの機会の数, 試算した人, state, 時計, 単位)"""
    m, clock, broken = load(unit, monkeypatch)
    broken[:] = list(reverts)
    base, tried = m.best_of, []

    def best_of(state, user, positions, prices, base_usd, now, deadline, out):
        tried.append(user)
        pair, best = base()
        out += reverts[user] or []
        return {**pair, "debt_usd": debt}, best if reverts[user] is None else None
    monkeypatch.setattr(m, "best_of", best_of)
    st = {"borrowers": {}, "reserves": {}, "unit": 10 ** 8, "markets": {}}
    seen = []
    for _ in range(rounds):
        r = m.step(st)
        assert r["errors"] == 0 and r["opportunities"] >= 0, r.get("last_error")
        seen.append(r["opportunities"])
        clock[0] += 30
    return seen, tried, st, clock, m


@pytest.mark.parametrize("unit", UNITS)
@pytest.mark.parametrize("why", STUCK)
def test_stuck_is_not_counted(unit, why, monkeypatch):
    seen, tried, *_ = go(unit, monkeypatch, {WHO[0]: STUCK[why]}, 30_000.0)
    assert seen == [1, 1] + [0] * 6 and len(tried) == 8          # 大きい人：数えないが、試算は毎回続ける
    seen, tried, st, clock, m = go(unit, monkeypatch, {WHO[0]: STUCK[why]}, 1.4)
    assert seen == [1, 1] + [0] * 6 and len(tried) == 3          # 小さい人：試算も休む
    clock[0] += m.STUCK_SKIP_SEC
    assert m.step(st)["opportunities"] == 0 and len(tried) == 4  # 30 分たてばもう一度試す


@pytest.mark.parametrize("unit", UNITS)
@pytest.mark.parametrize("why", ALIVE)
def test_other_reasons_are_counted(unit, why, monkeypatch):
    assert go(unit, monkeypatch, {WHO[0]: ALIVE[why]}, 1.4)[0] == [1] * 8


@pytest.mark.parametrize("unit", UNITS)
def test_recovers_and_goes_last(unit, monkeypatch):
    rev = {u: STUCK["protocol"] for u in WHO}
    seen, tried, st, clock, m = go(unit, monkeypatch, rev, 30_000.0, 4)
    rev[WHO[1]] = None                                           # 池の停止が解けた
    r = m.step(st)
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 1 and WHO[1] not in st["stuck"]
    clock[0] += 30
    del tried[:]
    m.step(st)
    assert tried[0] == WHO[1]                                    # 取れる人が先、取れない人は後

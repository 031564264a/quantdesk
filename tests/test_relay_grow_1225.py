"""12-25 meta（P224）：断りの無い公開ノードは、枠を使い切っている間だけ、設定の 1.5 倍まで少しずつ速くする。"""
import pytest

from quantdesk.agentdesk import rpc_relay as R


def prov(name="pub_arbitrum_2", calls=5000, rps=4):
    p = R.Provider(name, ["arbitrum"], "http://x", rps, 10 ** 9, ["live", "paper"])
    p.calls = calls
    return p


def busy(p, start, sec, full=True):
    """sec 秒の間、毎秒の窓を使い切って（full）成功し続ける。1 秒に通せた最大の数を返す。"""
    most = 0
    for s in range(sec):
        t, n = start + s * 1.01, 0
        while p.rps_ok(t) and (full or n < 1):
            p.window.append(t)
            n += 1
        p.note_result(t, False)
        most = max(most, n)
    return most


def test_grows_to_cap_and_no_further():
    p = prov()
    assert busy(p, 1000.0, 50) == 4 or p.extra <= R.GROW_STEP
    assert busy(p, 1100.0, 1200) == 6
    assert p.eff_rps() == pytest.approx(6.0)


def test_steps_are_a_minute_apart():
    p = prov()
    busy(p, 1000.0, 55)
    assert p.eff_rps() == pytest.approx(4.5)


@pytest.mark.parametrize("p,full", [(prov(calls=100), True), (prov(name="polygon_public", rps=12), True), (prov(), False)])
def test_no_growth_when_unknown_named_or_idle(p, full):
    busy(p, 1000.0, 600, full)
    assert p.eff_rps() == p.rps


@pytest.mark.parametrize("kind", ["rate_limited", "blocked_page", "timeout"])
def test_one_failure_drops_it_and_holds(kind):
    p = prov()
    busy(p, 1000.0, 600)
    assert p.extra == pytest.approx(2.0)
    r = R.Router([p], clock=lambda: 2000.0)
    r.report_error(p, kind)
    assert p.eff_rps() <= 4 and p.extra == 0
    busy(p, 2100.0, 700)
    assert p.eff_rps() <= 4                           # 元の速さには戻るが、15 分は足さない
    busy(p, 2000.0 + R.GROW_HOLD_FIRST + 10, 900)
    assert p.eff_rps() > 4


def drop(p, t):
    p.extra, p.errors["rate_limited"] = 2.0, 1
    p.note_result(t, True)
    return p.grow_hold - t


def test_hold_doubles_when_it_keeps_failing_and_resets_after_an_hour():
    p = prov()
    p.grow_from = 1000.0
    assert [drop(p, 1100.0) for _ in range(7)] == [900, 1800, 3600, 7200, 14400, 21600, 21600]
    p.grow_from = 50_000.0
    assert drop(p, 50_000.0 + R.GROW_OK_SEC) == 900   # 足した速さで 1 時間もった後の 1 回は、数え直す


def test_grow_from_marks_the_start():
    p = prov()
    busy(p, 1000.0, 300)
    assert 1000.0 <= p.grow_from < 1070.0 and p.extra == pytest.approx(2.0)


def test_slowed_node_recovers_first():
    p = prov()
    p.rate_now, p.rate_at = 1.0, 1000.0
    busy(p, 1000.0, 30)
    assert p.extra == 0 and p.eff_rps() == 1.0


def test_switch_off(monkeypatch):
    monkeypatch.setattr(R, "GROW_MAX", 1.0)
    p = prov()
    busy(p, 1000.0, 600)
    assert p.eff_rps() == 4

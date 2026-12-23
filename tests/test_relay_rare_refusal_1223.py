"""12-23 meta（P172 の polygon）：めったに断らない提供元を、1 回の 429 で半分の速さにしない。"""
import random

import pytest

from quantdesk.agentdesk import rpc_relay as R


def prov(calls=10000, refused=12, rps=10):
    p = R.Provider("polygon_public", ["polygon"], "http://x", rps, 10 ** 9, ["live", "paper"])
    p.calls = calls
    p.errors["rate_limited"] = refused
    return p


def test_rare_refusal_cuts_a_little():
    p = prov()
    assert p.back_off(100.0, "rate_limited") == 3      # 最初の 1 回は 3 秒（12-23 16:00。前は 10 秒）
    assert p.eff_rps() == pytest.approx(8.0)


def test_rare_refusal_never_below_half():
    p = prov()
    t = 0.0
    for _ in range(20):
        t += 30
        p.back_off(t, "rate_limited")
        p.streak = 0                                    # 間に成功がある
    assert p.eff_rps() == pytest.approx(5.0)


def test_already_slow_is_not_raised():
    p = prov()
    p.rate_now = 2.0
    p.back_off(100.0, "rate_limited")
    assert p.eff_rps() == pytest.approx(2.0)


def test_three_in_a_row_halves():
    p = prov()
    for t in (100, 200, 300):
        p.back_off(float(t), "rate_limited")
    assert p.eff_rps() == pytest.approx(3.2)            # 10 → 8 → 6.4 → 3.2


@pytest.mark.parametrize("calls,refused", [(727, 93), (150, 1)])
def test_frequent_or_unknown_halves(calls, refused):
    p = prov(calls, refused)
    p.back_off(100.0, "rate_limited")
    assert p.eff_rps() == pytest.approx(5.0)


def simulate(monkeypatch, rare, refuse, seconds=7200, seed=1):
    """1 秒に使えるだけ使う。refuse(その秒に送った数, 乱数) が真なら 429。(1 秒あたり通った数, 断りの割合) を返す。"""
    monkeypatch.setattr(R, "RARE_REFUSAL", rare)
    rnd, p, ok, bad = random.Random(seed), prov(0, 0), 0, 0
    for sec in range(seconds):
        if sec < p.cooldown_until:
            continue
        for n in range(1, int(p.eff_rps()) + 1):
            p.calls += 1
            if refuse(n, rnd):
                bad += 1
                p.errors["rate_limited"] += 1
                p.cooldown_until = sec + p.back_off(float(sec), "rate_limited")
                break
            ok += 1
            p.note_result(float(sec), False)
    return ok / seconds, bad / max(1, ok + bad)


def test_simulation_measured_refusals(monkeypatch):
    """実測の割合（0.12%、速さによらない）なら、使える量が増える。"""
    f = lambda n, r: r.random() < 0.0012
    old, new = simulate(monkeypatch, -1, f), simulate(monkeypatch, 0.005, f)
    print("measured", old, new)
    assert new[0] > old[0] * 1.1


@pytest.mark.parametrize("limit", [3, 5, 7])
def test_simulation_hard_limit(monkeypatch, limit):
    """本当の上限が低い提供元でも、使える量は減らず、断りの割合は 2% 以下。"""
    f = lambda n, r: n > limit
    old, new = simulate(monkeypatch, -1, f), simulate(monkeypatch, 0.005, f)
    print("limit", limit, old, new)
    assert new[0] > old[0] * 0.9
    assert new[1] < 0.02

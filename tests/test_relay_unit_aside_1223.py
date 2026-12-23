"""12-23 meta（P172）：本番が空きに困ったチェーンでは unit が本番の第一候補を最後に使う／めったに断らない提供元の最初の 429 は 3 秒だけ外す。"""
from quantdesk.agentdesk import rpc_relay as R

ALL = ["live", "paper", "research"]


def router(clk):
    ps = [R.Provider(name="main", chains=["polygon"], url="", rps=2, monthly=10**6, lanes=ALL),
          R.Provider(name="pub_a", chains=["polygon"], url="", rps=2, monthly=10**5, used_month=10, lanes=ALL)]
    return R.Router(ps, clock=lambda: clk[0]), ps


def fill(ps, t):
    for p in ps:
        p.window.extend([t] * 2)


def test_unit_uses_main_first_when_live_is_fine():
    clk = [100.0]
    rt, _ = router(clk)
    assert rt.pick("unit", "polygon").name == "main"


def test_unit_steps_aside_after_live_ran_short_then_returns():
    clk = [100.0]
    rt, ps = router(clk)
    fill(ps, 100.0)
    assert rt.pick("live", "polygon") is None
    clk[0] = 102.0
    assert rt.pick("unit", "polygon").name == "pub_a"
    assert rt.pick("live", "polygon").name == "main"
    ps[1].window.extend([102.0] * 2)          # ほかが埋まっていれば第一候補も使う
    assert rt.pick("unit", "polygon").name == "main"
    clk[0] = 100.0 + R.UNIT_YIELD_SEC + 1
    assert rt.pick("unit", "polygon").name == "main"


def test_unit_shortage_does_not_trigger():
    clk = [100.0]
    rt, ps = router(clk)
    fill(ps, 100.0)
    assert rt.pick("unit", "polygon") is None
    clk[0] = 102.0
    assert rt.pick("unit", "polygon").name == "main"


def test_rare_refusal_rests_three_seconds_then_grows():
    p = R.Provider(name="main", chains=["polygon"], url="", rps=10, monthly=10**6, lanes=ALL)
    p.calls, p.errors["rate_limited"] = 1000, 1
    assert p.back_off(100.0, "rate_limited") == R.RARE_COOLDOWN
    p.cooldown_until = 103.0
    assert p.back_off(104.0, "rate_limited") == 20      # 続けて断られたら今までどおり
    q = R.Provider(name="often", chains=["polygon"], url="", rps=10, monthly=10**6, lanes=ALL)
    q.calls, q.errors["rate_limited"] = 1000, 100
    assert q.back_off(100.0, "rate_limited") == 10
    assert p.back_off(200.0, "timeout") >= 20           # 時間切れは変えない

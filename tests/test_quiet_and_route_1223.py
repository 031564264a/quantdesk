"""12-23 判定役の指摘：RAIN の送信の間、同じアドレスの Polygon の bot は送らない／dRPC の「Can't route」は別の提供元へ回す。"""
from types import SimpleNamespace

from quantdesk.agentdesk.rpc_relay import REQUEST_SHAPE_ERR
from tests.test_follow_1222 import bot, follow

DAY = 1797984000


def test_quiet_covers_the_whole_rain_burst_only_on_polygon(monkeypatch):
    assert not bot.quiet("polygon", DAY)          # 12-24 オーナー指示「rainやめる」：いまは空けない
    monkeypatch.setattr(bot, "QUIET", {"polygon": (86400, 20, 12)})
    assert DAY % 86400 == 0
    for dt, want in ((-21, False), (-19, True), (-14, True), (0, True), (11, True), (13, False), (3600, False)):
        assert bot.quiet("polygon", DAY + dt) is want, dt
    assert bot.quiet("polygon@x", DAY) and not bot.quiet("base", DAY)
    assert bot.QUIET["polygon"][1] > 14          # ai_live の burst が番号を読むのは 14 秒前から


def test_both_senders_stay_silent_in_the_window(monkeypatch):
    monkeypatch.setattr(bot, "quiet", lambda n: True)
    log = []
    monkeypatch.setattr(bot, "log_event", log.append)
    ch = SimpleNamespace(n="polygon", s={"skipped": 0})
    bot.Chain.send(ch, {}, {"user": "0x1"}, 1, 1, 1.0) if hasattr(bot, "Chain") else None
    assert ch.s["skip_quiet"] == 1 and log[0]["event"] == "skip_quiet"
    cls = next(c for c in vars(follow).values() if isinstance(c, type) and hasattr(c, "guarded_send"))
    ev, f = {}, SimpleNamespace(api=bot, n="polygon", s={})
    assert cls.guarded_send(f, {}, 1, 1.0, 1, None, ev) is None and ev["skip"] == "quiet"      # 帳簿の枠も押さえない


def test_drpc_route_error_goes_to_another_provider():
    assert REQUEST_SHAPE_ERR.search("Can't route your request to suitable provider, if you specified certain providers revise the list")
    assert not REQUEST_SHAPE_ERR.search("execution reverted: EpochFailed")

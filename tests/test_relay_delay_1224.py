"""12-24 meta（P179）：中継が、レーン・チェーンごとに実際にかかったミリ秒を数え、点検（relay_health.json）に出す。ネットに出ない。"""
from collections import defaultdict

from quantdesk.agentdesk import rpc_relay as rr
from tests.test_relay_doctor import _doc, _st


def test_relay_counts_time_by_lane_and_chain(monkeypatch):
    monkeypatch.setattr(rr, "HANDLER_BY", defaultdict(lambda: {"n": 0, "sum": 0.0, "over_500ms": 0, "over_2s": 0}))
    for ms in (100.0, 600.0, 2300.0):
        rr.note_handler_ms("live", ms, "polygon")
    rr.note_handler_ms("live", 50.0)                    # チェーンの無い呼び方（前の形）でも落ちない
    assert rr.Router([]).stats()["handler_by"] == {"live:polygon": {"n": 3, "sum": 3000.0, "over_500ms": 2, "over_2s": 1}}


def test_doctor_reports_the_delay_since_the_last_check():
    m = _doc()
    by = lambda n, s, a, b: {"live:base": {"n": n, "sum": s, "over_500ms": a, "over_2s": b}, "paper:bsc": {"n": n, "sum": s, "over_500ms": a, "over_2s": b}}  # noqa: E731
    _, state, _, _ = m.examine({**_st(1), "handler_by": by(1000, 9e5, 500, 500)}, [], {}, 1e9)
    rep, state, _, _ = m.examine({**_st(2), "handler_by": by(2000, 1e6, 510, 501)}, [], state, 1e9 + 900)
    want = {"avg_ms": 100.0, "over_500ms": 0.01, "over_2s": 0.001}
    assert rep["clogged"][0]["delay"] == want and rep["live_ms"] == {"base": want} and rep["history"][-1]["live_ms"] == {"base": want}


def test_old_relay_and_old_state_do_not_break_it():
    m = _doc()
    _, state, _, _ = m.examine(_st(1), [], {}, 1e9)
    state["snap"].pop("ms")
    rep, _, _, _ = m.examine(_st(2), [], state, 1e9 + 900)
    assert rep["clogged"][0]["delay"] is None and rep["live_ms"] == {}

"""12-22：RPC の定期の点検（tools/relay_doctor.py）と、中継の自動の対策（速さを半分・外す時間を倍々・後回し）。ネットに出ない。"""
import importlib.util
from pathlib import Path

from quantdesk.agentdesk import rpc_relay as rr

ROOT = Path(__file__).resolve().parents[1]


def _doc():
    s = importlib.util.spec_from_file_location("relay_doctor_t", ROOT / "tools/relay_doctor.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def _st(k, wait=50, fail=10):
    return {"callers": {"bot:x:paper:bsc": 100 * k, "b:live:base": 1000 * k}, "rps_wait_by": {"paper:bsc": wait * k}, "denied_by": {},
            "handler_ms": {"paper": {"n": 1100 * k, "over_2s": k}},
            "providers": [{"name": "pub_bsc_0", "calls": 30 * k, "errors": {"timeout": fail * k, "request_shape": 9 * k}, "rps": 4, "rps_now": 2}]}


PUB = [{"name": "bsc", "endpoints": [{"url": "https://a"}, {"url": "https://b"}]}]


def test_clog_is_reported_and_node_is_excluded_after_three_checks():
    m, state = _doc(), {}
    for i in range(1, 4):
        rep, state, bad, rebuild = m.examine(_st(i), PUB, state, 1e9 + i * 900)
        assert [c["chain"] for c in rep["clogged"]] == ["bsc"] and rep["clogged"][0]["calls"] == 100
        assert bool(bad) == (i == 3) == rebuild
    assert list(bad) == ["https://a"]
    rep, state, bad, rebuild = m.examine(_st(4), PUB, state, 1e9 + 4 * 900)
    assert not rebuild and state["want"]
    assert not m.examine(_st(5), PUB, state, 1e9 + 8 * 3600)[3]          # 12-25 P233：paper の詰まりだけなら 24 時間に 1 回まで
    assert m.examine(_st(5), PUB, state, 1e9 + 25 * 3600)[3]


def test_live_clog_still_rebuilds_every_six_hours():
    """本番の列（live）が 3 回続けて詰まったら、6 時間で作り直す。それより前はしない（P233）。"""
    m, state = _doc(), {"rebuilt": 1e9}
    def st(k):
        return {**_st(k, wait=0, fail=0), "rps_wait_by": {"live:base": 500 * k}}
    for i in range(1, 4):
        rep, state, _, rebuild = m.examine(st(i), PUB, state, 1e9 + i * 900)
        assert [c["lane"] for c in rep["clogged"]] == ["live"] and not rebuild
    assert m.examine(st(4), PUB, state, 1e9 + 7 * 3600)[3]


def test_restart_of_relay_does_not_make_negative_counts():
    m = _doc()
    _, state, _, _ = m.examine(_st(9), PUB, {}, 1e9)
    rep, _, _, _ = m.examine(_st(1, wait=1, fail=0), PUB, state, 1e9 + 900)
    assert rep["calls"] == 1100 and rep["ok"]


def _router(names, **kw):
    now = [0.0]
    ps = [rr.Provider(n, ["bsc"], "http://x", 4, 10**9, ["paper"]) for n in names]
    return rr.Router(ps, clock=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s), **kw), ps, now


def test_rate_limited_halves_speed_doubles_cooldown_and_recovers():
    r, (p,), now = _router(["a"])
    for want_rate, want_cd in ((2, 10), (1, 20), (1, 40)):
        r.report_error(p, "rate_limited", {"code": 429, "message": "x"}, "eth_call")
        r.report_error(p, "rate_limited", {"code": 429, "message": "x"}, "eth_call")   # 同時に断られた分は 1 回と数える
        assert p.eff_rps() == want_rate and p.cooldown_until - now[0] == want_cd
        now[0] = p.cooldown_until
    for _ in range(20):
        now[0] += 61
        r.call("paper", "bsc", "eth_call", [{}, "latest"], lambda q, b: ({"result": "0x1"}, 1.0), fresh=True)
    assert p.eff_rps() == 4 and p.streak == 0


def test_failing_provider_is_used_last_then_forgiven():
    r, (a, b), now = _router(["a", "b"])
    a.used_month, b.used_month = 0, 1000                        # ふだんは残り枠の多い a が先
    assert r.pick("paper", "bsc") is a
    for _ in range(4):
        r.report_error(a, "timeout")
        now[0] = a.cooldown_until
    assert r.pick("paper", "bsc") is b
    now[0] += 3600
    assert r.pick("paper", "bsc") is a


def test_node_that_refuses_only_logs_keeps_serving_other_calls():
    """12-22：BSC の公開ノードは eth_getLogs だけを「limit exceeded」で断る。ノードごと休ませない。"""
    from quantdesk.agentdesk.rpc_relay import Provider, Router
    a = Provider("pub_bsc_0", ["bsc"], "http://a", 4, 10**9, ["live", "paper"])
    b = Provider("ok", ["bsc"], "http://b", 4, 10**9, ["paper"])
    r, used = Router([a, b], 0, 0), []

    def send(p, pl):
        used.append((p.name, pl["method"]))
        if p is a and pl["method"] == "eth_getLogs":
            return {"error": {"code": -32005, "message": "limit exceeded"}}, 1.0
        return {"result": [] if pl["method"] == "eth_getLogs" else "0x1"}, 1.0
    q = [{"address": "0x1", "fromBlock": "0x1", "toBlock": "0x1"}]
    for _ in range(2):
        assert r.call("paper", "bsc", "eth_getLogs", q, send, fresh=True)["result"] == []
    assert used.count(("pub_bsc_0", "eth_getLogs")) <= 1
    assert a.cooldown_until == 0 and a.eff_rps() == 4 and a.streak == 0
    assert r.call("live", "bsc", "eth_call", [{}, "latest"], send, fresh=True)["result"] == "0x1"

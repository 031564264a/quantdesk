"""毎秒の窓の一部を live に残す（12-20 meta）。12-22 オーナー指示「本番を優先」で、全提供元・4 割・本番が動いているチェーンだけ、に変えた。"""
import pytest

from quantdesk.agentdesk.rpc_relay import Provider, Router


def _router(rps, lanes):
    t = [100.0]
    p = Provider("cs_base", ["base"], "http://x", rps, 3_000_000, lanes)
    return Router([p], clock=lambda: t[0]), p, t


@pytest.mark.parametrize("rps,room", [(22, 8), (10, 4), (4, 1)])
def test_paper_leaves_live_headroom_on_every_size(rps, room):
    r, p, t = _router(rps, ["live", "paper"])
    r.live_seen["base"] = t[0]
    p.window.extend([t[0]] * (rps - room))
    assert r.pick("paper", "base") is None and r.pick("live", "base") is p
    p.window.extend([t[0]] * room)
    assert r.pick("live", "base") is None
    t[0] += 1.5
    assert r.pick("paper", "base") is p


def test_no_headroom_when_live_is_quiet_or_provider_is_paper_only():
    r, p, t = _router(10, ["live", "paper"])
    p.window.extend([t[0]] * 9)
    assert r.pick("paper", "base") is p            # 本番が使っていないチェーンでは paper が全部使える
    r.live_seen["base"] = t[0] - 11
    assert r.pick("paper", "base") is p
    r2, p2, t2 = _router(22, ["paper", "research"])
    r2.live_seen["base"] = t2[0]
    p2.window.extend([t2[0]] * 21)
    assert r2.pick("paper", "base") is p2


def test_paper_yields_shared_nodes_while_live_waits():
    a = Provider("shared", ["bsc"], "http://a", 10, 10**9, ["live", "paper", "research"])
    b = Provider("paper_only", ["bsc"], "http://b", 3, 10**6, ["paper"])
    r = Router([a, b], clock=lambda: 100.0)
    r.live_seen["bsc"] = 100.0
    r.live_waiting["bsc"] = 1
    assert r.pick("paper", "bsc") is b and r.pick("research", "bsc") is None and r.pick("live", "bsc") is a
    assert r._only_rps_blocked("research", "bsc")   # 断らずに待たせる
    r.live_waiting["bsc"] = 0
    assert r.pick("research", "bsc") is a


def test_live_call_marks_the_chain_and_clears_waiting():
    t = [100.0]
    p = Provider("n", ["bsc"], "http://x", 1, 10**9, ["live", "paper"])
    p.window.append(100.0)
    seen = []

    def sleep(s):
        seen.append(r.live_waiting["bsc"])
        t[0] += s
    r = Router([p], clock=lambda: t[0], sleep=sleep)
    assert r.call("live", "bsc", "eth_call", [{}, "latest"], lambda q, b: ({"result": "0x1"}, 1.0), fresh=True) == {"result": "0x1"}
    assert set(seen) == {1} and r.live_waiting["bsc"] == 0 and r.live_seen["bsc"] >= 100.0

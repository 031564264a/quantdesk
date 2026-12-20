"""12-20 meta：live を持つ大きな提供元の毎秒の窓の 3 割を live に残す（研究 live-base-rps-share の 1）。"""
from quantdesk.agentdesk.rpc_relay import Provider, Router


def _router(rps, lanes):
    t = [100.0]
    p = Provider("cs_base", ["base"], "http://x", rps, 3_000_000, lanes)
    return Router([p], clock=lambda: t[0]), p, t


def test_paper_leaves_live_headroom():
    r, p, t = _router(22, ["live", "paper"])
    for _ in range(16):   # 22 - int(22*0.3)=16
        p.window.append(t[0])
    assert r.pick("paper", "base") is None
    assert r.pick("live", "base") is p
    for _ in range(6):
        p.window.append(t[0])
    assert r.pick("live", "base") is None
    t[0] += 1.5
    assert r.pick("paper", "base") is p


def test_small_or_paper_only_providers_unchanged():
    r, p, t = _router(10, ["live", "paper"])
    for _ in range(9):
        p.window.append(t[0])
    assert r.pick("paper", "base") is p
    r2, p2, t2 = _router(22, ["paper", "research"])
    for _ in range(21):
        p2.window.append(t2[0])
    assert r2.pick("paper", "base") is p2

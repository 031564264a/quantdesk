"""12-23 meta（P160）：幅を制限しない提供元が一瞬混んでいるだけで eth_getLogs を細かく分けない。分ける幅は、いまログを読める提供元の上限だけから取る。"""
from quantdesk.agentdesk.rpc_relay import Provider, Router

LANES = ["live", "paper", "research"]


def setup(wide_rps=3, narrow=25, narrow_blocked=True, wide=True, max_waits=50):
    """ankr_bsc（幅の制限なし・毎秒 3 回）と pub_bsc_9（上限 25 を覚えていて、eth_getLogs は 1 時間外されている）の形。"""
    t, used = [0.0], []
    a = Provider("wide", ["bsc"], "u", wide_rps, 10 ** 9, LANES)
    b = Provider("narrow", ["bsc"], "u", 1000, 10 ** 9, LANES)
    b.log_range["bsc"] = narrow
    if narrow_blocked:
        b.bad_methods["eth_getLogs"] = 1e9

    def send(p, q):
        f, e = (int(q["params"][0][k], 16) for k in ("fromBlock", "toBlock"))
        used.append((p.name, e - f + 1))
        return {"jsonrpc": "2.0", "id": 1, "result": [{"b": f}]}, 1.0

    def sleep(s):
        t[0] += s
    r = Router([a, b] if wide else [b], 0.2, 0.3, 0, clock=lambda: t[0], sleep=sleep, max_waits=max_waits)
    return r, send, used, t, a


def logs(r, send, n, lane="unit"):
    return r.call(lane, "bsc", "eth_getLogs", [{"address": "0x1", "fromBlock": hex(1000), "toBlock": hex(1000 + n - 1)}], send)


def test_waits_for_busy_wide_provider_instead_of_40_chunks():
    r, send, used, t, a = setup()
    a.window.extend([0.0] * 3)                        # 毎秒の枠を使い切った直後
    assert logs(r, send, 1000)["result"]
    assert used == [("wide", 1000)] and t[0] < 1.5     # 前：25 ブロック × 40 本


def test_too_many_chunks_waits_instead_of_error():
    r, send, used, t, a = setup()
    a.window.extend([0.0] * 3)
    assert logs(r, send, 2000).get("result")           # 前：「needs more than 40 chunks of 25」のエラー
    assert used == [("wide", 2000)]


def test_still_splits_when_only_narrow_can_serve():
    r, send, used, t, a = setup(narrow=100, narrow_blocked=False, wide=False)
    assert len(logs(r, send, 1000)["result"]) == 10
    assert used == [("narrow", 100)] * 10 and t[0] == 0


def test_splits_after_two_seconds_if_wide_stays_busy():
    r, send, used, t, a = setup(narrow=100, narrow_blocked=False)
    a.rps_ok = lambda now, room=0: False
    for lane in ("paper", "unit"):
        used.clear()
        t0 = t[0]
        assert len(logs(r, send, 500, lane)["result"]) == 5
        assert used == [("narrow", 100)] * 5 and 1.9 <= t[0] - t0 <= 2.3


def test_lagging_wide_provider_is_not_waited_for():
    r, send, used, t, a = setup(narrow=100, narrow_blocked=False)
    a.heads["bsc"] = 900                               # 要るブロックより遅れている
    assert len(logs(r, send, 300)["result"]) == 3
    assert used == [("narrow", 100)] * 3 and t[0] == 0


def test_research_waits_five_seconds_before_splitting():
    """P164：急がない research は、幅の広い提供元が 2 秒より長く混んでいても、5 秒までは分けない。"""
    r, send, used, t, a = setup(narrow=100, narrow_blocked=False)
    a.rps_ok = lambda now, room=0: t[0] >= 3.0
    assert logs(r, send, 1000, "research")["result"]
    assert used == [("wide", 1000)] and t[0] < 3.5
    used.clear()
    a.rps_ok = lambda now, room=0: False
    t0 = t[0]
    assert len(logs(r, send, 500, "research")["result"]) == 5
    assert used == [("narrow", 100)] * 5 and 4.9 <= t[0] - t0 <= 5.3

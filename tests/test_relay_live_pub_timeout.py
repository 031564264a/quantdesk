"""12-20 meta：live の公開ノードの時間切れ 2 秒・実際に待った回数（研究 live-base-after-share の 1・2）。"""
from quantdesk.agentdesk.rpc_relay import Provider, Router, send_timeout, SEND_TIMEOUT, LIVE_PUB_TIMEOUT


def test_send_timeout_only_live_pub_is_short():
    pub = Provider("pub_base_2", ["base"], "http://x", 5, 1_000_000, ["live", "paper"])
    keyed = Provider("chainstack_base", ["base"], "http://y", 22, 3_000_000, ["live", "paper"])
    assert send_timeout("live", pub) == LIVE_PUB_TIMEOUT == 2.0
    assert send_timeout("paper", pub) == SEND_TIMEOUT == 8.0
    assert send_timeout("live", keyed) == SEND_TIMEOUT


def test_rps_wait_counted():
    t = [100.0]
    p = Provider("cs_base", ["base"], "http://x", 2, 3_000_000, ["live"])
    slept = []

    def sleep(d):
        slept.append(d)
        t[0] += 1.5

    r = Router([p], clock=lambda: t[0], sleep=sleep)
    p.window.extend([t[0], t[0]])
    res = r.call("live", "base", "eth_blockNumber", [], lambda prov, pl: ({"jsonrpc": "2.0", "id": 1, "result": "0x1"}, 1.0))
    assert res["result"] == "0x1"
    assert r.rps_wait_by["live:base"] == len(slept) == 1
    assert r.stats()["rps_wait_by"] == {"live:base": 1}

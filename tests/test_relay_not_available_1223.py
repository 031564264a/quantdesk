"""12-23 paper-judge（P143）：「method not available」と提供元の中での時間切れを、別の提供元へ回す。"""
import pytest

from quantdesk.agentdesk import rpc_relay as rr


def run(err, method, params):
    a = rr.Provider("a", ["ethereum"], "http://a", 100, 1000, ["paper", "research", "live"])
    b = rr.Provider("b", ["ethereum"], "http://b", 100, 1000, ["paper", "research", "live"])
    r = rr.Router([a, b], 0.2, 0.3, 2, clock=lambda: 0.0, sleep=lambda s: None, max_waits=3)
    asked = []

    def send(p, payload):
        asked.append(p.name)
        if p.name == asked[0]:                       # 最初に選ばれた提供元だけが断る
            return {"jsonrpc": "2.0", "id": 1, "error": err}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": [{"x": 1}] if method == "eth_getLogs" else "0x10"}, 1.0
    res = r.call("paper", "ethereum", method, params, send, fresh=True)
    first = a if asked[0] == "a" else b
    return res, asked, first


LOGS = [{"address": "0x" + "1" * 40, "fromBlock": "0x1", "toBlock": "0x10"}]
CALL = [{"to": "0x" + "1" * 40, "data": "0x"}, "latest"]
SLOW = {"code": -32603, "message": "failsafe timeout policy exceeded on network-level after 351.096545ms: dynamic timeout exceeded"}
ABORT = {"code": -32000, "message": "execution aborted (timeout = 5s)"}


def test_method_not_available_blocks_only_that_method():
    res, asked, first = run({"code": -32000, "message": "method not available"}, "eth_getLogs", LOGS)
    assert res.get("result") and len(asked) == 2
    assert "eth_getLogs" in first.bad_methods and first.cooldown_until <= 0.0


@pytest.mark.parametrize("err,method,params", [(SLOW, "eth_getLogs", LOGS), (SLOW, "eth_call", CALL), (ABORT, "eth_getLogs", LOGS)])
def test_provider_timeouts_go_to_another_provider(err, method, params):
    res, asked, first = run(err, method, params)
    assert res.get("result") and len(asked) == 2
    assert not first.bad_methods and first.cooldown_until <= 0.0      # 提供元もメソッドも外さない


def test_heavy_eth_call_and_revert_are_returned_as_is():
    for err in (ABORT, {"code": 3, "message": "execution reverted: method not available"}):
        res, asked, _ = run(err, "eth_call", CALL)
        assert res.get("error") == err and len(asked) == 1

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


@pytest.mark.parametrize("err", [
    {"code": -32001, "message": "Historical queries outside the latest 128 blocks require an API key from https://example"},
    {"code": -32000, "message": "node_syncing"},
    {"code": -32602, "message": "request declined: this endpoint will not serve this request"}])
def test_more_refusals_go_to_another_provider(err):       # P146
    for method, params in (("eth_getLogs", LOGS), ("eth_call", CALL)):
        res, asked, first = run(err, method, params)
        assert res.get("result") and len(asked) == 2
        assert not first.bad_methods and first.cooldown_until <= 0.0


def test_exceeded_the_rate_limit_is_congestion():         # P146
    msg = "Due to the high consumption or frequency of RPC requests, you have exceeded the rate limit. To increase it, please consider"
    res, asked, first = run({"code": -32000, "message": msg}, "eth_call", CALL)
    assert res.get("result") and len(asked) == 2 and first.cooldown_until > 0


def test_heavy_eth_call_and_revert_are_returned_as_is():
    for err in (ABORT, {"code": 3, "message": "execution reverted: method not available"}):
        res, asked, _ = run(err, "eth_call", CALL)
        assert res.get("error") == err and len(asked) == 1


@pytest.mark.parametrize("err", [
    {"code": -32000, "message": "not found"},
    {"code": 27, "message": "Unknown state. First available state is 1"},      # P151
    {"code": -32019, "message": "block is out of range"},                      # P153（celo）
    {"code": -32062, "message": "Block range is too large"},                   # P153（celo）
    {"code": -32602, "message": "only the latest 250 blocks are served: fromBlock must be >= 140896624"},      # P153（bsc）
    {"code": -32602, "message": "block range too large; try a block range of at most 1 blocks"},               # P153（cro）
    {"code": -32602, "message": "eth_getLogs spans at most 10 blocks a call"},                                   # P159（pls）
    {"code": 26, "message": "Unknown block"},
    {"code": -32602, "message": "block range extends beyond current head block: requested 73863976, head 73863975"},
    {"code": -32000, "message": "block 113479254 is beyond the latest block 113479253 of this node, retry later"},
    {"code": -32603, "message": "block not found for eth_getLogs, requested toBlock 26375161 is not yet available on the node"},
    {"code": -32602, "message": "query exceeds block range limit", "data": "reduce the block range; this endpoint"}])
def test_missing_logs_go_to_another_provider(err):        # P148
    res, asked, first = run(err, "eth_getLogs", LOGS)
    assert res.get("result") and len(asked) == 2
    assert not first.bad_methods and first.cooldown_until <= 0.0 and not first.log_range


def test_not_found_outside_logs_is_returned_as_is():      # P148：ログ以外の「not found」は答えそのもの
    res, asked, _ = run({"code": -32000, "message": "not found"}, "eth_call", CALL)
    assert res["error"]["message"] == "not found" and len(asked) == 1


def test_one_timeout_on_the_free_plan_keeps_the_provider():      # P148：前は提供元ごと 1 時間外していた
    res, asked, first = run({"code": 30, "message": "Request timeout on the free plan, please upgrade to paid plan"}, "eth_getLogs", LOGS)
    assert res.get("result") and len(asked) == 2 and first.cooldown_until <= 0.0 and not first.bad_methods


def test_old_not_found_is_remembered():                   # P148：古いログの「not found」は 1 時間覚えて先に別へ回す
    p = rr.Provider("a", ["avalanche"], "http://a", 100, 1000, ["paper"])
    r = rr.Router([p], 0.2, 0.3, 2, clock=lambda: 0.0, sleep=lambda s: None)
    r._learn_refusal(p, "avalanche", 100, False, "not found")
    assert not p.old_logs
    r._learn_refusal(p, "avalanche", 9_000_000, False, "not found")
    assert p.old_logs["avalanche"][0] == 9_000_000


@pytest.mark.parametrize("err", [{"code": -32000, "message": "block not found: 26689207"}, {"code": 26, "message": "Unknown block"}])
def test_call_at_a_block_this_node_lacks_goes_to_another_provider(err):      # P162
    res, asked, first = run(err, "eth_call", CALL)
    assert res.get("result") and len(asked) == 2 and first.cooldown_until <= 0.0

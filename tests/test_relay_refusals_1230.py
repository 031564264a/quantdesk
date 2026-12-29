"""12-30：本番の bot の成績表に残っていた断りの文（中継が見分けられず、そのまま返していたもの）を、別の提供元へ回す。"""
import pytest

from quantdesk.agentdesk import rpc_relay as rr

ADDR = "0x" + "1" * 40
CALL = [{"to": ADDR, "data": "0x"}, "latest"]
HEAVY = ("Free API key required for heavy anonymous eth_getLogs (>50 blocks) or large batches (>2 calls). Create one in 1 command "
         "(no email, 250,000 free welcome credits, 10 req/s)")


def logs(frm=1, to=2000):
    return [{"address": ADDR, "fromBlock": hex(frm), "toBlock": hex(to)}]


def run(err, method, params, times=1):
    a = rr.Provider("a", ["x"], "http://a", 100, 1000, ["paper", "research", "live"])
    b = rr.Provider("b", ["x"], "http://b", 100, 1000, ["paper", "research", "live"])
    r = rr.Router([a, b], 0.2, 0.3, 2, clock=lambda: 0.0, sleep=lambda s: None, max_waits=3)
    asked = []

    def send(p, payload):
        asked.append(p.name)
        if p.name == asked[0]:                       # 最初に選ばれた提供元だけが断る
            return {"jsonrpc": "2.0", "id": 1, "error": err}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": [{"x": 1}] if method == "eth_getLogs" else "0x10"}, 1.0
    for _ in range(times):
        res = r.call("paper", "x", method, params, send, fresh=True)
    return res, asked, a if asked[0] == "a" else b


@pytest.mark.parametrize("code,msg", [
    (-32000, "requested fromBlock 250809273 is before earliest available block 251424157"),
    (-32000, "state at height 250809280 is unavailable: failed to load state at height 250809280; state store"),
    (-32602, "invalid argument 0: add 'address' or 'topics' to the log filter, or narrow the block range"),
    (1, "no available upstreams to process a request"),
    (-32603, "service temporarily unavailable"),
    (-32603, "upstream does not have the requested block yet"),
    (-32000, "header for number not found"),
    (-32603, "Internal error"),
    (-32000, "invalid block range params"),
    (-32602, "Block range limit exceeded. See more details at https://docs.chainstack.com/docs/limits#evm"),
    (-32001, HEAVY),
    (-32602, "query spans 125000 blocks (524260946 to 524385945), but only 100000 are allowed for this request")])
def test_refused_logs_go_to_another_provider(code, msg):
    res, asked, first = run({"code": code, "message": msg}, "eth_getLogs", logs(1, 125000))
    assert res.get("result") == [{"x": 1}] and len(asked) == 2
    assert not first.bad_methods and first.cooldown_until <= 0.0      # 提供元もメソッドも外さない


@pytest.mark.parametrize("code,msg", [
    (-32603, "upstream does not have the requested block yet"),
    (-32603, "Internal error"),
    (-32000, "state at height 9 is unavailable: failed to load state at height 9"),
    (1, "no available upstreams to process a request")])
def test_refused_calls_go_to_another_provider(code, msg):
    res, asked, first = run({"code": code, "message": msg}, "eth_call", CALL)
    assert res.get("result") == "0x10" and len(asked) == 2 and first.cooldown_until <= 0.0


def test_the_written_limit_is_learned_not_the_smallest_number():
    """「10 req/s」の 10 を範囲の上限と読むと、2,000 ブロックが 200 本に分かれて読めなくなる。"""
    assert rr.range_limit(HEAVY) == 50
    assert rr.range_limit("query spans 125000 blocks (524260946 to 524385945), but only 100000 are allowed for this request") == 100000
    assert rr.range_limit("block range too large (2001), maximum allowed is 2000 blocks") == 2000      # 前からの読み方は変えない
    res, asked, first = run({"code": -32001, "message": HEAVY}, "eth_getLogs", logs(), times=5)
    assert first.log_range["x"] == 50 and asked.count(first.name) == 1      # 2 回目からは、幅の広い読みを聞きに行かない


def test_a_limit_without_a_number_is_halved():
    msg = "Block range limit exceeded. See more details at https://docs.chainstack.com/docs/limits#evm"
    res, asked, first = run({"code": -32602, "message": msg}, "eth_getLogs", logs(1, 1000), times=5)
    assert first.log_range["x"] == 500 and asked.count(first.name) == 1


def test_sei_busy_is_congestion():
    res, asked, first = run({"code": -32000, "message": "eth_call rejected due to rate limit: server busy"}, "eth_call", CALL)
    assert res.get("result") == "0x10" and first.cooldown_until > 0


def test_contract_errors_are_still_returned():
    for err in ({"code": 3, "message": "execution reverted: Internal error"}, {"code": -32000, "message": "execution reverted"},
                {"code": -32602, "message": "invalid argument 0: hex string without 0x prefix"}):
        res, asked, first = run(err, "eth_call", CALL)
        assert res.get("error") and len(asked) == 1

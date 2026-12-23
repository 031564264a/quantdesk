"""12-23 稼ぎ手：説明の無い「Invalid parameters」（一部の提供元だけの断り）を、別の提供元へ回す。"""
import pytest

from quantdesk.agentdesk import rpc_relay as rr
from tests.test_relay_not_available_1223 import CALL, LOGS, run


@pytest.mark.parametrize("msg", ["Invalid parameters", "invalid parameters"])
@pytest.mark.parametrize("method,params", [("eth_call", CALL), ("eth_getLogs", LOGS), ("eth_estimateGas", [CALL[0]])])
def test_bare_invalid_parameters_goes_to_another_provider(msg, method, params):
    res, asked, first = run({"code": -32602, "message": msg}, method, params)
    assert res.get("result") and len(asked) == 2
    assert not first.bad_methods and first.cooldown_until <= 0.0      # 提供元もメソッドも外さない


@pytest.mark.parametrize("err", [
    {"code": -32602, "message": "invalid parameters: bad address"},
    {"code": 3, "message": "Invalid parameters", "data": "0x"}])
def test_explained_errors_and_reverts_are_returned(err):
    res, asked, _ = run(err, "eth_call", CALL)
    assert res["error"]["message"] == err["message"] and len(asked) == 1


def test_really_bad_arguments_still_come_back_as_the_error():
    """全部の提供元が断るなら、それぞれ 1 回ずつ聞いて、その断りを返す（回り続けない）。"""
    ps = [rr.Provider(n, ["ethereum"], "http://" + n, 100, 1000, ["paper", "research", "live"]) for n in "abc"]
    r = rr.Router(ps, 0.2, 0.3, 2, clock=lambda: 0.0, sleep=lambda s: None, max_waits=3)
    asked = []

    def send(p, payload):
        asked.append(p.name)
        return {"jsonrpc": "2.0", "id": 1, "error": {"code": -32602, "message": "Invalid parameters"}}, 1.0
    res = r.call("paper", "ethereum", "eth_call", CALL, send, fresh=True)
    assert res["error"]["message"] == "Invalid parameters" and len(asked) == len(set(asked)) <= 3

"""12-23 11:00 paper-judge（P168）：一部の提供元だけの断り（eth_getLogs の invalid_params、payload_too_large）を、別の提供元へ回す。"""
import pytest

from tests.test_relay_not_available_1223 import CALL, LOGS, run

INVALID = {"code": -32602, "message": "invalid_params", "data": {"reason": "invalid_params", "docs_url": "https://docs.blockvectra.com/x"}}


def test_bare_invalid_params_on_logs_goes_to_another_provider():
    res, asked, first = run(INVALID, "eth_getLogs", LOGS)
    assert res.get("result") and len(asked) == 2
    assert not first.bad_methods and first.cooldown_until <= 0.0


@pytest.mark.parametrize("err,method,params", [
    (INVALID, "eth_call", CALL),
    ({"code": -32602, "message": "invalid params: bad address"}, "eth_getLogs", LOGS)])
def test_real_argument_errors_are_returned(err, method, params):
    res, asked, _ = run(err, method, params)
    assert res["error"]["message"] == err["message"] and len(asked) == 1


def test_payload_too_large_is_rerouted_and_remembered():
    res, asked, first = run({"message": "payload_too_large"}, "eth_call", CALL)
    assert res.get("result") and len(asked) == 2 and first.cooldown_until <= 0.0
    assert "ethereum" in first.too_big

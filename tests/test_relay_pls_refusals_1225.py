"""12-25 判定役：PulseChain の一部の提供元だけの断り 2 つを、別の提供元へ回す。"""
import pytest

from tests.test_relay_not_available_1223 import CALL, LOGS, run

ZEROS = {"code": -32602, "message": "invalid argument 2: hex number with leading zero digits"}
BACK = {"code": -32602, "message": "eth_getLogs reaches back at most 100000 blocks, to 28297701"}


@pytest.mark.parametrize("err,method,params", [(ZEROS, "eth_call", CALL), (ZEROS, "eth_estimateGas", [CALL[0]]), (BACK, "eth_getLogs", LOGS)])
def test_goes_to_another_provider(err, method, params):
    res, asked, first = run(err, method, params)
    assert res.get("result") and len(asked) == 2
    assert not first.bad_methods and first.cooldown_until <= 0.0      # 提供元もメソッドも外さない


@pytest.mark.parametrize("err", [
    {"code": -32602, "message": "invalid argument 0: hex number with leading zero digits"},   # 本当に引数が悪い
    {"code": 3, "message": "execution reverted: hex number with leading zero digits", "data": "0x"}])
def test_other_errors_are_returned(err):
    res, asked, _ = run(err, "eth_call", CALL)
    assert res["error"]["message"] == err["message"] and len(asked) == 1

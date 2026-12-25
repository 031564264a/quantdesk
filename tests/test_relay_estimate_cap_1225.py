"""12-25：ガスの見積もりに自分の上限がある提供元（MegaETH の drpc、5,000 万）の断りを、別の提供元へ回す。"""
import pytest

from quantdesk.agentdesk import rpc_relay as rr
from tests.test_relay_not_available_1223 import CALL, run

CAP = {"code": -32003, "message": "out of gas: gas required exceeds: 50000000"}


def test_estimate_cap_goes_to_another_provider():
    res, asked, first = run(CAP, "eth_estimateGas", [CALL[0]])
    assert res.get("result") and len(asked) == 2
    assert not first.bad_methods and first.cooldown_until <= 0.0      # 提供元もメソッドも外さない


@pytest.mark.parametrize("err,method", [
    (CAP, "eth_call"),                                                                       # 見積もりだけ
    ({"code": -32000, "message": "gas required exceeds allowance (21000)"}, "eth_estimateGas"),   # 残高不足
    ({"code": 3, "message": "execution reverted: gas required exceeds: 5"}, "eth_estimateGas")])  # 契約の取り消し
def test_other_refusals_are_not_slow_errors(err, method):
    assert not rr.is_slow_error(err, method)


def test_when_everyone_refuses_the_refusal_comes_back():
    ps = [rr.Provider(n, ["ethereum"], "http://" + n, 100, 1000, ["paper", "research", "live"]) for n in "abc"]
    r = rr.Router(ps, 0.2, 0.3, 2, clock=lambda: 0.0, sleep=lambda s: None, max_waits=3)
    asked = []

    def send(p, payload):
        asked.append(p.name)
        return {"jsonrpc": "2.0", "id": 1, "error": dict(CAP)}, 1.0
    res = r.call("live", "ethereum", "eth_estimateGas", [CALL[0]], send, fresh=True)
    assert res["error"]["message"] == CAP["message"] and len(asked) == len(set(asked)) <= 3

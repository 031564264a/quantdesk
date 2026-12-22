"""12-22 meta（P129）：番号が 429 でない混雑の断りも別の提供元へ回す。"""
import pytest

from quantdesk.agentdesk import rpc_relay as rr

ZAN = "cu limit exceeded; Request too fast per second. Please visit https://zan.top/ and register to unlock more."


def _run(err):
    a = rr.Provider("pub_a", ["ethereum"], "http://a", 100, 1000, ["live"])
    b = rr.Provider("pub_b", ["ethereum"], "http://b", 100, 1000, ["live"])
    r = rr.Router([a, b], 0.2, 0.3, 2, clock=lambda: 0.0, sleep=lambda s: None, max_waits=3)
    seen = []

    def send(p, payload):
        seen.append(p.name)
        if len(seen) == 1:
            return {"error": err}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": "0x10"}, 1.0

    res = r.call("live", "ethereum", "eth_call", [{"to": "0x" + "0" * 40}, "latest"], send, fresh=True)
    return res, seen, {p.name: p for p in (a, b)}


@pytest.mark.parametrize("err", [{"code": -32000, "message": ZAN}, {"code": None, "message": ZAN}, ZAN])
def test_rate_text_goes_to_other_provider(err):
    res, seen, ps = _run(err)
    assert res.get("result") == "0x10"
    assert len(set(seen)) == 2
    assert ps[seen[0]].errors["rate_limited"] == 1


@pytest.mark.parametrize("err", [
    {"code": 3, "message": "too many requests"},
    {"code": -32000, "message": "execution reverted: rate limit exceeded"}])
def test_revert_is_returned_as_is(err):
    res, seen, _ = _run(err)
    assert res["error"] == err and len(seen) == 1

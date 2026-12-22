"""12-23 稼ぎ手：時刻の上書き（eth_call の 4 つ目の引数）を知らない提供元の断りを、その要求だけ別の提供元へ回す。"""
import pytest

from quantdesk.agentdesk import rpc_relay as rr

CALL = [{"to": "0x" + "1" * 40, "data": "0x"}, "latest", {}, {"time": "0x6a000000"}]
ERRS = [{"code": -32602, "message": "too many arguments, want at most 3"}, {"code": -32602, "message": "state overrides are not served"},
        {"code": -32700, "message": "parse error"}]      # 3 つとも 12-23 に PulseChain の提供元が返した文面


def ask(refuse, err):
    ps = [rr.Provider(n, ["pls"], "http://" + n, 100, 1000, ["paper"]) for n in "ab"]
    r = rr.Router(ps, 0.2, 0.3, 2, clock=lambda: 0.0, sleep=lambda s: None, max_waits=3)
    asked = []

    def send(p, payload):
        asked.append(p.name)
        if refuse == "all" or p.name == asked[0]:
            return {"jsonrpc": "2.0", "id": 1, "error": err}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": "0x10"}, 1.0
    return r.call("paper", "pls", "eth_call", CALL, send, fresh=True), asked, ps


@pytest.mark.parametrize("err", ERRS)
def test_goes_to_another_provider_and_keeps_the_first(err):
    res, asked, ps = ask("first", err)
    assert res.get("result") == "0x10" and len(asked) == 2
    assert all(not p.bad_methods and p.cooldown_until <= 0.0 for p in ps)      # ふつうの eth_call はそのまま使える


@pytest.mark.parametrize("err", ERRS)
def test_error_is_returned_when_nobody_can(err):
    res, asked, _ = ask("all", err)
    assert err["message"] in res["error"]["message"] and sorted(asked) == ["a", "b"]

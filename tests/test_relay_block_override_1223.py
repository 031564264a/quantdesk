"""12-23 稼ぎ手：時刻の上書き（eth_call の 4 つ目の引数）を知らない提供元の断りを、その要求だけ別の提供元へ回す。"""
from quantdesk.agentdesk import rpc_relay as rr

CALL = [{"to": "0x" + "1" * 40, "data": "0x"}, "latest", {}, {"time": "0x6a000000"}]
ERR = {"code": -32602, "message": "too many arguments, want at most 3"}


def ask(refuse):
    ps = [rr.Provider(n, ["pls"], "http://" + n, 100, 1000, ["paper"]) for n in "ab"]
    r = rr.Router(ps, 0.2, 0.3, 2, clock=lambda: 0.0, sleep=lambda s: None, max_waits=3)
    asked = []

    def send(p, payload):
        asked.append(p.name)
        if refuse == "all" or p.name == asked[0]:
            return {"jsonrpc": "2.0", "id": 1, "error": ERR}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": "0x10"}, 1.0
    return r.call("paper", "pls", "eth_call", CALL, send, fresh=True), asked, ps


def test_goes_to_another_provider_and_keeps_the_first():
    res, asked, ps = ask("first")
    assert res.get("result") == "0x10" and len(asked) == 2
    assert all(not p.bad_methods and p.cooldown_until <= 0.0 for p in ps)      # ふつうの eth_call はそのまま使える


def test_error_is_returned_when_nobody_can():
    res, asked, _ = ask("all")
    assert "too many arguments" in res["error"]["message"] and sorted(asked) == ["a", "b"]

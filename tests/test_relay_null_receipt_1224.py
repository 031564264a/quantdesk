"""P205：公開ノードが「受領書は無い」（null）と答えたとき、控えに残さず、急がない列では別の提供元に聞き直す。"""
import pytest

from quantdesk.agentdesk.rpc_relay import NULL_RETRY_MAX, Provider, Router

TX = ["0x" + "ab" * 32]


def router(names, lanes=("live", "paper", "research")):
    # 残りの枠が多い順に選ばれる
    return Router([Provider(n, ["ethereum"], "u", 1000, 10 ** (12 - i), list(lanes)) for i, n in enumerate(names)])


def sender(answers, asked):
    def send(p, payload):
        asked.append(p.name)
        return {"jsonrpc": "2.0", "id": 1, "result": answers[p.name]}, 1.0
    return send


@pytest.mark.parametrize("lane", ["paper", "research"])
def test_null_receipt_is_asked_elsewhere_and_only_the_real_answer_is_kept(lane):
    r, asked = router(["pruned", "full"]), []
    send = sender({"pruned": None, "full": {"status": "0x1"}}, asked)
    assert r.call(lane, "ethereum", "eth_getTransactionReceipt", TX, send)["result"] == {"status": "0x1"}
    assert sorted(asked) == ["full", "pruned"]
    assert r.null_rescued == 1
    n = len(asked)
    assert r.call(lane, "ethereum", "eth_getTransactionReceipt", TX, send)["result"] == {"status": "0x1"}
    assert len(asked) == n                    # 中身のある答えは今までどおり控えから


def test_null_is_never_remembered():
    r, asked, ans = router(["only"]), [], {"only": None}
    send = sender(ans, asked)
    assert r.call("research", "ethereum", "eth_getTransactionReceipt", TX, send)["result"] is None
    ans["only"] = {"status": "0x1"}           # 前の版は、控えの null をずっと返した
    assert r.call("research", "ethereum", "eth_getTransactionReceipt", TX, send)["result"] == {"status": "0x1"}


def test_retries_are_bounded_and_null_comes_back_without_an_error():
    names = [f"p{i}" for i in range(6)]
    r, asked = router(names), []
    out = r.call("research", "ethereum", "eth_getTransactionReceipt", TX, sender(dict.fromkeys(names), asked))
    assert out["result"] is None and "error" not in out
    assert len(asked) == 1 + NULL_RETRY_MAX
    assert sum(r.denied.values()) == 0


def test_live_lane_gets_the_first_answer_at_once():
    r, asked = router(["pruned", "full"]), []
    out = r.call("live", "ethereum", "eth_getTransactionReceipt", TX, sender({"pruned": None, "full": {"status": "0x1"}}, asked), fresh=True)
    assert len(asked) == 1 and r.null_rescued == 0
    assert out["result"] in (None, {"status": "0x1"})

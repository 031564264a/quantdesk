"""12-23 meta（P167）：待ちに入った要求が、どの提供元をなぜ使えなかったかを数える。選び方は変えない。"""
from quantdesk.agentdesk.rpc_relay import Provider, Router

LANES = ["live", "paper", "research"]


def make(names, **kw):
    t, used = [0.0], []
    ps = [Provider(n, ["optimism"], "u", 4, 10 ** 9, LANES) for n in names]

    def send(p, q):
        used.append(p.name)
        return {"jsonrpc": "2.0", "id": 1, "result": "0x1"}, 1.0

    def sleep(s):
        t[0] += s
    return Router(ps, 0.2, 0.3, 0, clock=lambda: t[0], sleep=sleep), ps, send, used


def test_counts_each_reason_once_per_request():
    r, (a, b, c), send, used = make(["a", "b", "c"])
    a.too_big["optimism"] = (10, 0.0)
    b.cooldown_until = 99.0
    c.window.extend([0.0] * 4)
    assert r.call("paper", "optimism", "eth_call", [{"data": "0x" + "00" * 50}, "latest"], send)["result"] == "0x1"
    assert used == ["c"] and r.rps_wait_by["paper:optimism"] > 1
    assert r.stats()["wait_why"] == {"paper:optimism:eth_call": {"a=size": 1, "b=cooldown": 1, "c=rps": 1}}


def test_research_and_free_requests_are_not_counted():
    r, (a,), send, used = make(["a"])
    r.call("paper", "optimism", "eth_call", [{}, "latest"], send)
    a.window.extend([0.0] * 4)
    r.call("research", "optimism", "eth_call", [{"x": 1}, "latest"], send)
    assert used == ["a", "a"] and r.stats()["wait_why"] == {}

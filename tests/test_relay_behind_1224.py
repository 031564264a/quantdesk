"""P196（12-24）：大きく遅れた提供元に、最新を聞く読みが集まらない。"""
from quantdesk.agentdesk.rpc_relay import BEHIND_RETRY_SEC, Provider, Router


def make(heads):
    t = [0.0]
    ps = [Provider(n, ["monad"], "u", rps=1000, monthly=10**6, lanes=["live", "paper", "research"]) for n in heads]
    r = Router(ps, cache_ttl=-1, clock=lambda: t[0], sleep=lambda s: None, max_waits=3)
    log = []

    def send(p, payload):
        t[0] += 0.01
        log.append((p.name, payload["method"]))
        return {"jsonrpc": "2.0", "id": 1, "result": hex(heads[p.name]) if payload["method"] == "eth_blockNumber" else p.name}, 1.0
    return r, send, log, t, heads


def head(r, send):
    return int(r.call("paper", "monad", "eth_blockNumber", [], send)["result"], 16)


def test_stale_node_is_not_the_favourite():
    r, send, log, t, heads = make({"a": 9_000_000, "b": 9_000_001, "old": 3_000_000})
    for _ in range(6):                                   # それぞれの先頭を覚える
        head(r, send)
    log.clear()
    for _ in range(40):                                  # 番号を指定した読み（old は使われない）と、最新を聞く読みを交互に
        r.call("paper", "monad", "eth_call", [{"to": "0x1"}, hex(9_000_000)], send)
        assert head(r, send) >= 9_000_000
        assert r.call("paper", "monad", "eth_call", [{"to": "0x2"}, "latest"], send)["result"] != "old"
    assert not [x for x in log if x[0] == "old"]


def test_stale_answer_is_never_returned_when_others_answer():
    r, send, *_ = make({"a": 9_000_000, "b": 9_000_001, "old": 3_000_000})
    r.providers[0].heads["monad"], r.providers[1].heads["monad"] = 9_000_000, 9_000_001
    assert all(head(r, send) >= 9_000_000 for _ in range(10))


def test_recovered_node_comes_back():
    r, send, log, t, heads = make({"a": 9_000_000, "b": 9_000_001, "old": 3_000_000})
    for _ in range(6):
        head(r, send)
    assert r.providers[2].behind_at
    heads["old"] = 9_000_005
    t[0] += BEHIND_RETRY_SEC + 1
    for _ in range(6):
        head(r, send)
    assert not r.providers[2].behind_at


def test_one_crazy_high_node_does_not_push_out_the_others():
    r, send, *_ = make({"a": 9_000_000, "b": 9_000_001, "crazy": 99_000_000})
    for _ in range(9):
        head(r, send)
    assert not any(p.behind_at for p in r.providers)


def test_still_used_when_nobody_else_can_answer():
    r, send, *_ = make({"a": 9_000_000, "b": 9_000_001, "old": 3_000_000})
    for _ in range(6):
        head(r, send)
    for p in r.providers[:2]:
        p.cooldown_until = 1e9
    assert r.call("paper", "monad", "eth_call", [{"to": "0x2"}, "latest"], send)["result"] == "old"
    assert head(r, send) == 3_000_000                    # 無限に聞き直さない

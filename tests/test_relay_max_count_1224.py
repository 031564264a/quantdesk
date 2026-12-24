"""12-24 meta（P208）：番地の数・引数の数の上限で断る提供元を覚えて、同じ形の要求を送り直さない。"""
from quantdesk.agentdesk.rpc_relay import REFUSE_SEC, Provider, Router

ADDRS = {"code": -32602, "message": "A maximum of 10 addresses is allowed. No limit on a dedicated node: https://www.allnodes.com/publicnode"}
ADDRS2 = {"code": -32602, "message": "invalid argument 0: 'address' filter exceeds the maximum of 10 addresses per request"}
ARGS = {"code": -32602, "message": "too many arguments, want at most 3"}


def setup(err, refuse, only=False):
    t = [0.0]
    a = Provider("fast", ["polygon"], "u", 1000, 10 ** 9, ["live", "paper"])          # 残りの枠が多いので先に選ばれる
    b = Provider("other", ["polygon"], "u", 1000, 10 ** 6, ["live", "paper"], used_month=1000)
    used = []

    def send(p, payload):
        used.append(p.name)
        if p is a and refuse(payload["params"]):
            return {"jsonrpc": "2.0", "id": 1, "error": err}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": [{"blockNumber": "0x1"}]}, 1.0
    r = Router([a] if only else [a, b], 0.2, 0.3, 0, clock=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + s), max_waits=3)
    return r, a, send, used, t


def logs(n, i=0):
    return [{"address": ["0x%040x" % k for k in range(n)], "fromBlock": hex(100 + i), "toBlock": hex(109 + i)}]


def many(params):
    return len(params[0]["address"]) > 10


def test_address_limit_is_remembered():
    for err in (ADDRS, ADDRS2):
        r, a, send, used, t = setup(err, many)
        for i in range(4):
            assert r.call("paper", "polygon", "eth_getLogs", logs(23, i), send)["result"]
        assert used == ["fast"] + ["other"] * 4            # 断られるのは最初の 1 回だけ
        used.clear()
        r.call("paper", "polygon", "eth_getLogs", logs(10, 50), send)      # 上限ちょうどは今までどおり
        assert used == ["fast"] and a.cooldown_until <= t[0] and not a.bad_methods


def test_argument_limit_is_remembered_per_method():
    r, a, send, used, t = setup(ARGS, lambda ps: len(ps) > 3)
    call = {"to": "0x" + "1" * 40, "data": "0x"}
    for i in range(3):
        r.call("paper", "polygon", "eth_call", [call, "latest", {}, {"time": hex(i + 1)}], send, fresh=True)
    assert used == ["fast", "other", "other", "other"]
    used.clear()
    r.call("paper", "polygon", "eth_call", [call, "latest", {}], send, fresh=True)
    assert used == ["fast"]


def test_expires():
    r, a, send, used, t = setup(ADDRS, many)
    r.call("paper", "polygon", "eth_getLogs", logs(23), send)
    t[0] += REFUSE_SEC + 1
    used.clear()
    r.call("paper", "polygon", "eth_getLogs", logs(23, 1), send)
    assert used == ["fast", "other"]


def test_not_learned_when_inside_the_limit():
    r, a, send, used, t = setup(ADDRS, lambda ps: True)
    r.call("paper", "polygon", "eth_getLogs", logs(5), send)
    assert not a.max_count


def test_only_refuser_left_returns_its_error():
    r, a, send, used, t = setup(ADDRS, many, only=True)
    for i in range(2):
        assert r.call("paper", "polygon", "eth_getLogs", logs(23, i), send)["error"] == ADDRS
    assert used == ["fast", "fast"] and not r.denied

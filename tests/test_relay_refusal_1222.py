"""12-22 meta（P135）：必ず断られる形の eth_getLogs（古いログ・番地なし）を覚えて、同じ提供元に送り直さない。"""
from quantdesk.agentdesk.rpc_relay import REFUSE_SEC, Provider, Router

ARCHIVE = {"code": -32602, "message": "Archive requests require a personal token. Get one at: https://www.allnodes.com/publicnode"}
NOADDR = {"code": -32701, "message": "Please specify an address in your request or, to remove restrictions, order a dedicated full node here"}
HEAD = 1_000_000


def setup(err, refuse, only=False):
    t = [0.0]
    a = Provider("fast", ["bsc"], "u", 1000, 10 ** 9, ["live", "paper"])          # 残りの枠が多いので先に選ばれる
    b = Provider("old", ["bsc"], "u", 1000, 10 ** 6, ["live", "paper"], used_month=1000)
    a.heads["bsc"] = HEAD
    used = []

    def send(p, payload):
        used.append(p.name)
        if p is a and refuse(payload["params"][0]):
            return {"jsonrpc": "2.0", "id": 1, "error": err}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": [{"blockNumber": "0x1"}]}, 1.0
    r = Router([a] if only else [a, b], 0.2, 0.3, 0, clock=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + s), max_waits=3)
    return r, a, send, used, t


def logs(age, addr="0x1"):
    q = {"fromBlock": hex(HEAD - age), "toBlock": hex(HEAD - age + 9)}
    return [{**q, "address": addr} if addr else q]


def old(q):
    return HEAD - int(q["fromBlock"], 16) >= 10_000


def test_old_logs_refusal_is_remembered():
    r, a, send, used, t = setup(ARCHIVE, old)
    for i in range(5):
        assert r.call("paper", "bsc", "eth_getLogs", logs(50_000 + i), send)["result"]
        t[0] += 1
    assert used == ["fast"] + ["old"] * 5                    # 断られるのは最初の 1 回だけ（前は 5 回）
    assert r.refusal_skips == 4 and a.errors["request_shape"] == 1
    used.clear()
    r.call("live", "bsc", "eth_getLogs", logs(50), send)     # 新しいログ・ほかの読みは今までどおり一番速い提供元
    r.call("paper", "bsc", "eth_call", [{"to": "0x1"}, "latest"], lambda p, q: (used.append(p.name), ({"result": "0x"}, 1.0))[1])
    assert used == ["fast", "fast"] and a.cooldown_until <= t[0]


def test_refusal_expires():
    r, a, send, used, t = setup(ARCHIVE, old)
    r.call("paper", "bsc", "eth_getLogs", logs(50_000), send)
    t[0] += REFUSE_SEC + 1
    used.clear()
    r.call("paper", "bsc", "eth_getLogs", logs(50_001), send)
    assert used == ["fast", "old"]


def test_recent_refusal_is_not_learned():
    r, a, send, used, t = setup(ARCHIVE, lambda q: True)
    r.call("paper", "bsc", "eth_getLogs", logs(20), send)
    assert not a.old_logs


def test_no_address_refusal_is_remembered():
    r, a, send, used, t = setup(NOADDR, lambda q: not q.get("address"))
    r.call("paper", "bsc", "eth_getLogs", logs(20, None), send)
    r.call("paper", "bsc", "eth_getLogs", logs(21, None), send)
    r.call("paper", "bsc", "eth_getLogs", logs(22), send)
    assert used == ["fast", "old", "old", "fast"]


def test_only_refuser_left_still_tried_and_error_returned():
    """ほかに提供元が無ければ、前と同じく送って、断りの文面をそのまま返す（no capacity にしない・待ち続けない）。"""
    r, a, send, used, t = setup(ARCHIVE, old, only=True)
    for i in range(2):
        assert r.call("paper", "bsc", "eth_getLogs", logs(50_000 + i), send)["error"] == ARCHIVE
    assert used == ["fast", "fast"] and not r.denied and t[0] == 0.0

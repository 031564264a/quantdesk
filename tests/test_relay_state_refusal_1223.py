"""12-23 meta（P172）：古い状態を持っていない・そのメソッドを出していないだけの断りで、提供元ごと 1 時間外さない。文面は relay_stats 12-23 13:39 版。"""
import pytest

from quantdesk.agentdesk.rpc_relay import Provider, Router

HEAD = 1_000_000
STATE = [{"code": -32000, "message": "unsupported block number 535864172"},
         {"code": -32000, "message": "historical state 0x" + "ab" * 32 + " is not available"},
         {"code": -32000, "message": "failed to fetch block result for height 100361993: height 100361993 is not available, lowest height is 113051544"}]
CORE = {"code": 401, "message": "Only core evm requests are allowed."}
QUOTA = {"code": -32001, "message": "You've reached the usage limit for your current plan. To continue with higher limits and uninterrupted access, please upgrade here: https://x"}


def setup(err, refuse):
    used = []
    a = Provider("fast", ["base"], "u", 1000, 10 ** 9, ["live", "paper"])
    b = Provider("other", ["base"], "u", 1000, 10 ** 6, ["live", "paper"], used_month=1000)
    a.heads["base"] = b.heads["base"] = HEAD

    def send(p, q):
        used.append(p.name)
        if p is a and refuse(q):
            return {"jsonrpc": "2.0", "id": 1, "error": err}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": "0x1"}, 1.0
    return Router([a, b], 0.2, 0.3, 0, clock=lambda: 0.0, sleep=lambda s: None, max_waits=3), send, used, a


@pytest.mark.parametrize("err", STATE)
def test_old_state_refusal_keeps_the_provider(err):
    r, send, used, a = setup(err, lambda q: q["params"][1] != "latest")
    for i in range(3):
        assert r.call("paper", "base", "eth_call", [{"to": "0x1", "data": hex(i)}, hex(HEAD - 10_000 - i)], send)["result"] == "0x1"
    assert used == ["fast", "other", "other", "other"]                 # 古い読みは覚えて別へ
    assert a.cooldown_until == 0 and a.errors["plan_limited"] == 0
    used.clear()
    r.call("live", "base", "eth_call", [{"to": "0x1"}, "latest"], send)
    assert used == ["fast"]                                            # 本番の「今」の読みには使い続ける


def test_core_only_blocks_the_method_not_the_provider():
    r, send, used, a = setup(CORE, lambda q: q["method"] == "eth_getBlockReceipts")
    for i in range(2):
        r.call("paper", "base", "eth_getBlockReceipts", [hex(HEAD - i)], send)
    r.call("live", "base", "eth_call", [{"to": "0x1"}, "latest"], send)
    assert used == ["fast", "other", "other", "fast"] and a.cooldown_until == 0


def test_used_up_plan_still_rests_the_provider():
    r, send, used, a = setup(QUOTA, lambda q: True)
    r.call("paper", "base", "eth_call", [{"to": "0x1"}, "latest"], send)
    assert a.cooldown_until == 3600

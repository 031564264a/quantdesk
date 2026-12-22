"""12-23 meta（P152）：必ず断られる要求を同じ提供元に送り続けない（消えた古いログ・古いログの 1 日の枠・鍵で使えないチェーン）。"""
import pytest

from quantdesk.agentdesk.rpc_relay import METHOD_BLOCK_SEC, Provider, Router

PRUNED = {"code": 4444, "message": "pruned history unavailable: requested 57684542, earliest available 60500000"}
QUOTA = {"code": -32005, "message": "More than 3000 archived blocks queried in one day"}
KEY = {"message": "message: API key is not allowed to access blockchain, json-rpc code: -32052, rest code: 403"}
HEAD = 1_000_000


def setup(err, refuse, only=False):
    t, used = [0.0], []
    a = Provider("fast", ["base"], "u", 1000, 10 ** 9, ["live", "paper"])
    b = Provider("other", ["base"], "u", 1000, 10 ** 6, ["live", "paper"], used_month=1000)
    a.heads["base"] = HEAD

    def send(p, q):
        used.append(p.name)
        if p is a and refuse(q):
            return {"jsonrpc": "2.0", "id": 1, "error": err}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": [{"blockNumber": "0x1"}]}, 1.0
    return Router([a] if only else [a, b], 0.2, 0.3, 0, clock=lambda: t[0], sleep=lambda s: None, max_waits=3), a, send, used, t


def logs(age):
    return [{"fromBlock": hex(HEAD - age), "toBlock": hex(HEAD - age + 9), "address": "0x1"}]


def is_old(q):
    return q["method"] == "eth_getLogs" and HEAD - int(q["params"][0]["fromBlock"], 16) >= 10_000


@pytest.mark.parametrize("err", [PRUNED, QUOTA])
def test_old_logs_are_asked_once_and_the_provider_stays(err):
    r, a, send, used, t = setup(err, is_old)
    for i in range(5):
        assert r.call("paper", "base", "eth_getLogs", logs(50_000 + i), send)["result"]
        t[0] += 1
    assert used == ["fast"] + ["other"] * 5
    used.clear()
    r.call("live", "base", "eth_getLogs", logs(50), send)
    r.call("live", "base", "eth_call", [{"to": "0x1"}, "latest"], send)
    assert used == ["fast", "fast"]                       # 新しい読みは今までどおり
    assert a.cooldown_until <= 0.0 and not a.rate_now and not a.bad_methods and not a.errors["rate_limited"]


def test_other_32005_is_still_congestion():
    r, a, send, used, t = setup({"code": -32005, "message": "daily request count exceeded, request rate limited"}, lambda q: True)
    r.call("paper", "base", "eth_call", [{"to": "0x1"}, "latest"], send)
    assert a.cooldown_until > 0 and a.errors["rate_limited"] == 1


def test_key_without_the_chain_blocks_the_method_for_an_hour():
    r, a, send, used, t = setup(KEY, lambda q: True)
    for i in range(4):
        assert r.call("paper", "base", "eth_getLogs", logs(50 + i), send)["result"]
    assert used == ["fast"] + ["other"] * 4 and a.cooldown_until <= 0.0
    t[0] += METHOD_BLOCK_SEC + 1
    used.clear()
    r.call("paper", "base", "eth_getLogs", logs(60), send)
    assert used == ["fast", "other"]                      # 1 時間後にもう一度だけ確かめる


@pytest.mark.parametrize("err", [PRUNED, QUOTA])
def test_only_provider_returns_the_refusal(err):
    r, a, send, used, t = setup(err, is_old, only=True)
    for i in range(2):
        assert r.call("paper", "base", "eth_getLogs", logs(50_000 + i), send)["error"] == err
    assert used == ["fast", "fast"] and not r.denied

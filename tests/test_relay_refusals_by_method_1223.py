"""12-23 meta（P155）：必ず断られる要求を覚えるのを、eth_getLogs 以外（古いブロックの読み・大きすぎる要求）にも広げる。"""
import pytest

from quantdesk.agentdesk.rpc_relay import REFUSE_SEC, Provider, Router

QUOTA = {"code": -32005, "message": "More than 3000 archived blocks queried in one day"}
RECENT = {"code": -32001, "message": "Historical queries outside the latest 128 blocks require an API key from https://x"}
NOADDR = {"code": -32602, "message": "invalid argument 0: missing required field 'address' for log filter"}
BIG = {"code": 413, "message": "Payload Too Large"}
HEAD = 1_000_000


def setup(err, refuse, only=False):
    t, used = [0.0], []
    a = Provider("fast", ["base"], "u", 1000, 10 ** 9, ["live", "paper"])
    b = Provider("other", ["base"], "u", 1000, 10 ** 6, ["live", "paper"], used_month=1000)
    a.heads["base"] = b.heads["base"] = HEAD

    def send(p, q):
        used.append(p.name)
        if p is a and refuse(q):
            return {"jsonrpc": "2.0", "id": 1, "error": err}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": {"ok": 1}}, 1.0
    return Router([a] if only else [a, b], 0.2, 0.3, 0, clock=lambda: t[0], sleep=lambda s: None, max_waits=3), send, used, t


def old(limit):
    return lambda q: q["params"][0].startswith("0x") and len(q["params"][0]) < 20 and HEAD - int(q["params"][0], 16) >= limit


@pytest.mark.parametrize("err,limit,age", [(RECENT, 128, 500), (QUOTA, 10, 40)])
def test_old_block_reads_are_asked_once(err, limit, age):
    r, send, used, t = setup(err, old(limit))
    for i in range(5):
        assert r.call("paper", "base", "eth_getBlockReceipts", [hex(HEAD - age - i)], send)["result"]
    assert used == ["fast"] + ["other"] * 5
    used.clear()
    r.call("live", "base", "eth_getBlockReceipts", [hex(HEAD - 1)], send)      # 新しいブロックは今までどおり
    r.call("live", "base", "eth_getBlockReceipts", ["0x" + "ab" * 32], send)   # ハッシュの指定は古さが分からない
    r.call("live", "base", "eth_getBlockByNumber", [hex(HEAD - 2), False], send)
    assert used == ["fast"] * 3
    t[0] += REFUSE_SEC + 1
    used.clear()
    r.call("paper", "base", "eth_getBlockReceipts", [hex(HEAD - age - 9)], send)
    assert used == ["fast", "other"]                                         # 1 時間後にもう一度だけ確かめる


def test_methods_do_not_share_the_age():
    r, send, used, t = setup(RECENT, lambda q: q["method"] == "eth_getBlockReceipts")
    r.call("paper", "base", "eth_getBlockReceipts", [hex(HEAD - 500)], send)
    used.clear()
    r.call("paper", "base", "eth_getBlockByNumber", [hex(HEAD - 501), False], send)
    r.call("paper", "base", "eth_call", [{"to": "0x1"}, hex(HEAD - 502)], send)
    assert used == ["fast", "fast"]


def test_too_large_is_remembered_by_size():
    r, send, used, t = setup(BIG, lambda q: len(q["params"][0]["data"]) > 1000)
    for i in range(3):
        assert r.call("paper", "base", "eth_call", [{"to": "0x1", "data": "0x" + str(i) * 2000}, "latest"], send)["result"]
    assert used == ["fast", "other", "other", "other"]
    used.clear()
    r.call("live", "base", "eth_call", [{"to": "0x1", "data": "0x01"}, "latest"], send)
    assert used == ["fast"]


def test_missing_address_is_remembered():
    r, send, used, t = setup(NOADDR, lambda q: "address" not in q["params"][0])
    for i in range(3):
        r.call("paper", "base", "eth_getLogs", [{"fromBlock": hex(HEAD - 9 - i), "toBlock": hex(HEAD - 5)}], send)
    assert used == ["fast", "other", "other", "other"]


def test_only_provider_is_still_asked():
    r, send, used, t = setup(BIG, lambda q: True, only=True)
    for i in range(2):
        assert r.call("paper", "base", "eth_call", [{"to": "0x1", "data": hex(i)}, "latest"], send)["error"] == BIG
    assert used == ["fast", "fast"] and not r.denied

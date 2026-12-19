"""12-20 meta：冷ましの原因の文面を relay_stats（stats の last_err）に残す。鍵らしい長い文字列は伏せる。"""
from quantdesk.agentdesk import rpc_relay as rr


def test_plan_limited_message_is_kept_and_redacted():
    cs = rr.Provider("chainstack_base", ["base"], "http://c", 100, 1000, ["paper", "live"])
    ok = rr.Provider("pub_base_0", ["base"], "http://o", 100, 1000, ["paper", "live"])
    r = rr.Router([cs, ok], 0.2, 0.3, 2, clock=lambda: 5.0, sleep=lambda s: None, max_waits=3)

    def send(p, payload):
        if p.name == "chainstack_base":
            return {"jsonrpc": "2.0", "id": 1, "error": {"code": -32000, "message": "this method is not available on your free plan, upgrade (key abcdefghijklmnopqrstuvwxyz0123456789)"}}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": "0x10"}, 1.0

    r.call("live", "base", "eth_blockNumber", [], send, fresh=True)
    st = {x["name"]: x for x in r.stats()["providers"]}
    le = st["chainstack_base"].get("last_err", {})
    assert cs.errors["plan_limited"] == 1
    e = le["plan_limited"]
    assert e["method"] == "eth_blockNumber" and e["code"] == -32000
    assert "abcdefghijklmnopqrstuvwxyz" not in e["message"] and "<redacted>" in e["message"]
    assert st["pub_base_0"]["last_err"] == {}


def test_rate_limited_message_is_kept():
    p = rr.Provider("alchemy_base", ["base"], "http://a", 100, 1000, ["paper", "live"])
    r = rr.Router([p], 0.2, 0.3, 2, clock=lambda: 1.0, sleep=lambda s: None, max_waits=1)
    r.report_error(p, "rate_limited", {"code": 429, "message": "Too Many Requests"}, "eth_call")
    assert p.last_err["rate_limited"]["message"] == "Too Many Requests"
    assert p.errors["rate_limited"] == 1

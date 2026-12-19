"""12-20 meta：blockvectra の -32011 state_window は、その要求だけ別の提供元へ回す。"""
from quantdesk.agentdesk import rpc_relay as rr


def test_state_window_goes_to_other_provider():
    bv = rr.Provider("pub_polygon_0", ["polygon"], "http://b", 100, 1000, ["paper", "research", "live"])
    ok = rr.Provider("pub_polygon_1", ["polygon"], "http://o", 100, 1000, ["paper", "research", "live"])
    r = rr.Router([bv, ok], 0.2, 0.3, 2, clock=lambda: 0.0, sleep=lambda s: None, max_waits=3)

    def send(p, payload):
        if p.name == "pub_polygon_0":
            return {"jsonrpc": "2.0", "id": 1, "error": {"code": -32011, "message": "state_window; see https://blockvectra.com/go/state_window?chain=polygon_mainnet",
                                                          "data": {"reason": "state_window"}}}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": "0x10"}, 1.0

    for _ in range(4):
        res = r.call("paper", "polygon", "eth_getBalance", ["0x" + "0" * 40, "latest"], send, fresh=True)
        assert res.get("result") == "0x10"
    # 提供元ごとは外さない（cooldown しない）
    assert bv.cooldown_until <= 0.0
    assert bv.errors["plan_limited"] == 0

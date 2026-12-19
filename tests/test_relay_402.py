"""12-20 meta：Infura の 402 Payment Required は別の提供元へ回す。"""
from quantdesk.agentdesk import rpc_relay as rr


def test_402_goes_to_other_provider():
    inf = rr.Provider("infura_base", ["base"], "http://i", 100, 1000, ["paper", "research", "live"])
    pub = rr.Provider("pub_base_0", ["base"], "http://p", 100, 1000, ["paper", "research", "live"])
    r = rr.Router([inf, pub], 0.2, 0.3, 2, clock=lambda: 0.0, sleep=lambda s: None, max_waits=3)

    def send(p, payload):
        if p.name == "infura_base":
            return {"error": {"code": 402, "message": str({"code": -32005, "message": "Payment Required",
                                                           "data": {"see": "https://infura.io/dashboard"}})}}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": "0x10"}, 1.0

    for _ in range(4):
        res = r.call("paper", "base", "eth_getBalance", ["0x" + "0" * 40, "latest"], send, fresh=True)
        assert res.get("result") == "0x10"
    assert inf.errors["plan_limited"] <= 1


def test_402_is_plan_error():
    assert rr.is_plan_error({"code": 402, "message": "Payment Required"})
    assert not rr.is_plan_error({"code": 3, "message": "execution reverted"})

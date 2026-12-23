"""12-23 稼ぎ手（P178）：そのメソッドだけを止めている提供元の断りは、呼び出し元へ返さず別の提供元へ回し、そのメソッドだけ 1 時間外す。
文面は status/rpc_answers/opus-20261223-1830-sendcheck-*.json の本物。"""
import pytest

from quantdesk.agentdesk import rpc_relay as rr

ERRS = [{"code": -32053, "message": "API key is not allowed to access method"},                      # flr・celo
        {"code": -32000, "message": "debug_traceCall method is disabled"},                           # optimism
        {"code": -32600, "message": "The method 'debug_traceCall' is found but the namespace 'Debug' is disabled for http://0.0.0.0:8545. Consider adding"},   # gnosis
        {"code": -33000, "message": "Trace and debug methods (debug_traceCall) need a paid plan, from Starter at $49/month"},                                # avalanche
        {"code": -32601, "message": "Method not permitted on public tier. Auto-mint a Pro key"}]


@pytest.mark.parametrize("err", ERRS)
def test_refused_method_moves_on_and_keeps_the_provider(err):
    bad = rr.Provider("bad", ["flr"], "http://a", 100, 10000, ["paper", "research", "live"])
    pub = rr.Provider("pub", ["flr"], "http://p", 100, 10000, ["paper", "research", "live"])
    now, asked = [0.0], []
    r = rr.Router([bad, pub], 0.2, 0.3, 2, clock=lambda: now[0], sleep=lambda s: None, max_waits=3)

    def send(p, payload):
        asked.append((p.name, payload["method"]))
        if p is bad and payload["method"] == "debug_traceCall":
            return {"error": err}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": "0x1"}, 1.0
    for i in range(12):
        now[0] += 5
        assert "error" not in r.call("live", "flr", "debug_traceCall", [{"to": "0x" + "%040x" % i}, "latest", {}], send, fresh=True)
        assert "error" not in r.call("live", "flr", "eth_getBalance", ["0x" + "%040x" % i, "latest"], send, fresh=True)
    assert asked.count(("bad", "debug_traceCall")) <= 1        # 1 回断られたら、そのメソッドは送らない
    assert bad.cooldown_until <= now[0]                        # ほかの読みは続ける


def test_contract_reverts_are_still_answers():
    for msg in ("execution reverted: method is disabled", "execution reverted: not permitted"):
        assert not rr.is_plan_error({"code": 3, "message": msg})

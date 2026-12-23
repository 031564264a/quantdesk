"""12-23 稼ぎ手（P176）：鍵を止められた提供元（Ankr）の断りは、呼び出し元へ返さず別の提供元へ回し、提供元ごと 1 時間外す。"""
import pytest

from quantdesk.agentdesk import rpc_relay as rr

MSG = "message: API key disabled, json-rpc code: -32051, rest code: 403"      # 本物の文面（wiki の live_liq_flash_l2.stats_send.json）


@pytest.mark.parametrize("err", [MSG, {"code": -32051, "message": "API key disabled"},
                                 {"message": "User monthly free request limit has been reached", "code": 37}])
@pytest.mark.parametrize("method,params", [("eth_getBalance", ["0x" + "0" * 40, "latest"]), ("eth_call", [{"to": "0x" + "1" * 40, "data": "0x"}, "latest"]),
                                           ("eth_getLogs", [{"fromBlock": "0x1", "toBlock": "0x5", "address": "0x" + "1" * 40}])])
def test_disabled_key_goes_to_other_provider_once(err, method, params):
    bad = rr.Provider("ankr_base", ["base"], "http://a", 100, 1000, ["paper", "research", "live"])
    pub = rr.Provider("pub_base_0", ["base"], "http://p", 100, 1000, ["paper", "research", "live"])
    now = [0.0]
    r = rr.Router([bad, pub], 0.2, 0.3, 2, clock=lambda: now[0], sleep=lambda s: None, max_waits=3)
    asked = []

    def send(p, payload):
        asked.append(p.name)
        return ({"error": err}, 1.0) if p is bad else ({"jsonrpc": "2.0", "id": 1, "result": "0x10" if method != "eth_getLogs" else [{"blockNumber": "0x2"}]}, 1.0)

    for lane in ("live", "paper", "research") * 3:
        now[0] += 5
        assert "error" not in r.call(lane, "base", method, params, send, fresh=True)
    assert asked.count("ankr_base") <= 1 and bad.cooldown_until > 3000      # 1 回断られたら、1 時間は送らない


def test_revert_text_is_not_a_plan_error():
    assert rr.is_plan_error({"code": None, "message": MSG})
    assert not rr.is_plan_error({"code": 3, "message": "execution reverted: key disabled"})
    assert not rr.is_plan_error({"code": 3, "message": "execution reverted: monthly limit reached"})
    assert not rr.is_plan_error({"code": 429, "message": "request limit reached"})      # 毎秒の混雑は今までどおり短い休み

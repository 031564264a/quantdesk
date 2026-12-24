"""12-25 meta（P222）：403 の HTML の画面（一時の断り）で、口を 1 時間外さない。鍵・無料枠の断りは今までどおり 1 時間。"""
import pytest

from quantdesk.agentdesk import rpc_relay as rr

HTML = "<!DOCTYPE html>\n<!--[if lt IE 7]> <html class=\"no-js ie6 oldie\" lang=\"en-US\"> <![endif]-->"
OK = {"jsonrpc": "2.0", "id": 1, "result": "0x10"}


def setup(answer):
    now = [1000.0]
    big = rr.Provider("polygon_public", ["polygon"], "http://b", 100, 10 ** 9, ["paper", "live"])
    pub = rr.Provider("pub_polygon_0", ["polygon"], "http://p", 100, 10 ** 6, ["paper", "live"])
    r = rr.Router([big, pub], 0.2, 0.3, 2, clock=lambda: now[0], sleep=lambda s: None, max_waits=3)

    def call():
        return r.call("paper", "polygon", "eth_getBalance", ["0x" + "0" * 40, "latest"],
                      lambda p, _: (answer[0] if p is big else OK, 1.0), fresh=True)
    return now, big, call


def test_one_page_is_short_and_goes_elsewhere():
    ans = [{"error": {"code": 403, "message": HTML}}]
    now, big, call = setup(ans)
    assert call()["result"] == "0x10"
    assert big.cooldown_until - now[0] == 60
    assert big.errors["blocked_page"] == 1 and big.errors["plan_limited"] == 0
    assert big.last_err["blocked_page"]["code"] == 403


def test_repeated_pages_back_off_to_an_hour_and_success_resets():
    ans = [{"error": {"code": 403, "message": HTML}}]
    now, big, call = setup(ans)
    waits = []
    for _ in range(8):
        call()
        waits.append(big.cooldown_until - now[0])
        now[0] = big.cooldown_until + 1
    assert waits == [60, 120, 240, 480, 960, 1920, 3600, 3600]
    ans[0] = OK
    call()
    assert big.streak == 0


@pytest.mark.parametrize("err", [
    {"code": 403, "message": "message: API key disabled, json-rpc code: -32051, rest code: 403"},
    {"code": 402, "message": "Payment Required"},
    {"code": 37, "message": "User monthly free request limit has been reached"},
])
def test_key_and_quota_still_one_hour(err):
    now, big, call = setup([{"error": err}])
    assert call()["result"] == "0x10"
    assert big.cooldown_until - now[0] == 3600

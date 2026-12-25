"""P235：古さを数えられない「Archive ... not available」1 回で、最新の eth_call まで 1 時間外さない。"""
from quantdesk.agentdesk import rpc_relay as rr

MSG = "Archive, Debug and Trace requests are not available on your current plan. Visit https://console.chainstack.com/user/settings/billing to upgrade.."


def _run(refused_params, method="eth_call", head=1000):
    t = [100.0]
    big = rr.Provider("big", ["base"], "http://k", 1000, 10 ** 9, ["live", "paper"])
    pub = rr.Provider("pub_base_1", ["base"], "http://p", 1000, 10 ** 9, ["live", "paper"])
    r = rr.Router([big, pub], 0.2, 0.3, 0, clock=lambda: t[0], sleep=lambda s: None, max_waits=3)
    if head:
        big.heads["base"] = pub.heads["base"] = head

    def send(p, payload):
        if p is big and payload["params"] == refused_params:
            return {"jsonrpc": "2.0", "id": 1, "error": {"code": -32002, "message": MSG}}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": "0x1"}, 1.0

    for i in range(4):                       # どちらが先に選ばれても、断る口に 1 回は当てる
        assert r.call("paper", "base", method, refused_params, send)["result"] == "0x1"      # 断りは別の口が答える
    return t, big, r, send


def test_unnumbered_archive_refusal_is_short():
    for params in ([{"to": "0x1"}, {"blockHash": "0xab"}], [{"to": "0x1"}, hex(1000 - 100)]):   # 古さが分からない・128 ブロックより新しい
        t, big, r, _ = _run(params)
        assert big.errors["plan_limited"] >= 1
        assert big.cooldown_until <= t[0]                                    # 口ごとは外さない
        assert t[0] < big.bad_methods["eth_call"] <= t[0] + rr.ARCHIVE_BLOCK_SEC
        t[0] += rr.ARCHIVE_BLOCK_SEC + 1
        assert r.pick("paper", "base", "eth_call") is not None
        assert big.bad_methods["eth_call"] <= t[0]                           # 1 分で戻る


def test_age_is_recorded():
    _, big, _, _ = _run([{"to": "0x1"}, hex(900)])
    assert big.last_err["plan_limited"]["age"] == 100
    _, big, _, _ = _run([{"to": "0x1"}, {"blockHash": "0xab"}])
    assert big.last_err["plan_limited"]["age"] is None


def test_old_numbered_read_keeps_latest_calls():
    _, big, _, _ = _run([{"to": "0x1"}, hex(100)])                           # P204 のまま：900 ブロック前は古さだけ覚える
    assert "eth_call" not in big.bad_methods and big.old_logs


def test_unsupported_method_stays_blocked_for_an_hour():
    t, big, _, _ = _run([{"to": "0x1"}, "latest"], method="debug_traceCall")
    assert big.bad_methods["debug_traceCall"] > t[0] + rr.ARCHIVE_BLOCK_SEC   # 使えないメソッドは前と同じ 1 時間

"""12-24 オーナー指示 Phase 2（RPC・情報受信の高速化）：中継の中の「同時の同じ要求の統合」「本番 bot の枠」「古いブロックのキャッシュ」
「接続の張り直し」「CPU の数え役」と、pending の受け口の「上限で断られたときの待ち方」「口ごとの欠落」。"""
import json
import threading
import time

import pytest
import requests

from quantdesk.agentdesk import pending_feed as pf
from quantdesk.agentdesk import rpc_relay as rr
from quantdesk.agentdesk.rpc_relay import Provider, Router


def _router(rps=10, lanes=("live", "paper", "research"), n=1, **kw):
    return Router([Provider(f"n{i}", ["base"], "http://x", rps, 10**9, list(lanes)) for i in range(n)], sleep=lambda s: None, max_waits=2, **kw)


class Slow:
    """往復の途中で止めておける、にせの提供元。"""

    def __init__(self, result="0x1"):
        self.calls, self.gate, self.started, self.result = [], threading.Event(), threading.Event(), result

    def __call__(self, p, payload):
        self.calls.append(payload["method"])
        self.started.set()
        assert self.gate.wait(5)
        return ({"jsonrpc": "2.0", "id": 1, "result": self.result} if self.result is not None else {"error": {"code": -32000, "message": "execution reverted"}}), 1.0


def _together(r, lane, method, params, send, n=4, fresh=True, clock=None):
    out, ts = [], []
    first = threading.Thread(target=lambda: out.append(r.call(lane, "base", method, params, send, fresh=fresh)))
    first.start()
    assert send.started.wait(5)
    for _ in range(n - 1):
        t = threading.Thread(target=lambda: out.append(r.call(lane, "base", method, params, send, fresh=fresh)))
        t.start()
        ts.append(t)
    time.sleep(0.15)                      # 後の要求が待ちに入るまで
    send.gate.set()
    for t in [first, *ts]:
        t.join(5)
    return out


def test_same_request_in_flight_goes_upstream_once():
    r, send = _router(n=4, clock=lambda: 100.0), Slow()
    out = _together(r, "live", "eth_call", [{"to": "0xa", "data": "0x01"}, "latest"], send)
    assert len(send.calls) == 1 and [o["result"] for o in out] == ["0x1"] * 4
    assert r.joined["live:eth_call"] == 3 and not r.inflight
    out[0]["id"] = 7
    assert all("id" not in o or o["id"] == 1 for o in out[1:])       # 答えは 1 人ずつ別の写し


def test_fresh_request_does_not_join_an_older_one():
    """新しさが要る要求（live・X-QD-Fresh）は、先の 1 本が 0.05 秒より前に出ていたら自分で聞く。"""
    now = [100.0]
    r, send = _router(n=4, clock=lambda: now[0]), Slow()
    out = []
    a = threading.Thread(target=lambda: out.append(r.call("live", "base", "eth_call", [{"to": "0xa"}, "latest"], send, fresh=True)))
    a.start()
    assert send.started.wait(5)
    now[0] += 0.2
    b = threading.Thread(target=lambda: out.append(r.call("live", "base", "eth_call", [{"to": "0xa"}, "latest"], send, fresh=True)))
    b.start()
    time.sleep(0.15)
    assert len(send.calls) == 2                                      # 一緒にせず、2 本目も提供元へ
    send.gate.set()
    a.join(5), b.join(5)
    assert len(out) == 2 and not r.joined and not r.inflight


def test_paper_joins_even_when_the_first_is_older():
    now = [100.0]
    r, send = _router(n=4, clock=lambda: now[0]), Slow()
    out = []
    a = threading.Thread(target=lambda: out.append(r.call("paper", "base", "eth_call", [{"to": "0xa"}, "latest"], send)))
    a.start()
    assert send.started.wait(5)
    now[0] += 0.5
    b = threading.Thread(target=lambda: out.append(r.call("paper", "base", "eth_call", [{"to": "0xa"}, "latest"], send)))
    b.start()
    time.sleep(0.15)
    send.gate.set()
    a.join(5), b.join(5)
    assert len(send.calls) == 1 and r.joined["paper:eth_call"] == 1


@pytest.mark.parametrize("method,params", [("eth_getTransactionCount", ["0xa", "latest"]), ("eth_estimateGas", [{"to": "0xa"}]),
                                           ("eth_simulateV1", [{"blockStateCalls": []}, "latest"]), ("debug_traceCall", [{"to": "0xa"}, "latest"])])
def test_nonce_gas_and_presend_checks_are_never_joined(method, params):
    r, send = _router(n=4, clock=lambda: 100.0), Slow()
    out = _together(r, "live", method, params, send, n=3)
    assert len(send.calls) == 3 and len(out) == 3 and not r.joined


def test_lanes_and_fresh_are_not_mixed():
    """本番の要求は paper の要求の後ろで待たない。新しさが要る要求は、キャッシュを読む要求と一緒にしない。"""
    r, send = _router(n=4, clock=lambda: 100.0), Slow()
    out, ts = [], []
    for lane, fresh in (("paper", False), ("live", True), ("paper", True)):
        t = threading.Thread(target=lambda lane=lane, fresh=fresh: out.append(r.call(lane, "base", "eth_blockNumber", [], send, fresh=fresh)))
        t.start()
        ts.append(t)
    time.sleep(0.2)
    assert len(send.calls) == 3
    send.gate.set()
    [t.join(5) for t in ts]
    assert len(out) == 3 and not r.joined


def test_error_from_the_first_is_not_shared():
    r, send = _router(n=4, clock=lambda: 100.0), Slow(result=None)
    out = _together(r, "paper", "eth_call", [{"to": "0xa"}, "latest"], send, n=2, fresh=False)
    assert len(out) == 2 and r.join_miss == 1 and not r.joined and len(send.calls) >= 2     # 後の要求は自分で聞き直した


def test_join_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(rr, "JOIN_ON", False)
    r, send = _router(n=4, clock=lambda: 100.0), Slow()
    assert len(_together(r, "paper", "eth_call", [{"to": "0xa"}, "latest"], send, n=3, fresh=False)) == 3 and len(send.calls) == 3


# --- 本番 bot の枠

def test_unit_leaves_room_only_where_a_live_bot_is_running():
    r = _router(clock=lambda: 100.0)
    p = r.providers[0]
    p.window.extend([100.0] * 7)                                     # 10 のうち 7 を使用中
    assert r.pick("unit", "base") is not None                        # 本番 bot がいないチェーン：前と同じく全部使える
    r.live_real["base"] = 99.0
    assert r.pick("unit", "base") is None and r.pick("live", "base") is not None      # 本番 bot がいる：残り 3 は本番の分
    p.window.clear()
    p.window.extend([100.0] * 5)
    assert r.pick("unit", "base") is not None
    r.live_real["base"] = 100.0 - rr.LIVE_ACTIVE_SEC - 1             # 本番 bot が止まって 10 秒：unit に戻す
    p.window.extend([100.0] * 4)
    assert r.pick("unit", "base") is not None


def test_unit_calls_do_not_count_as_a_live_bot():
    r = _router(clock=lambda: 100.0)
    ok = lambda p, pl: ({"jsonrpc": "2.0", "id": 1, "result": "0x1"}, 1.0)  # noqa: E731
    r.call("unit", "base", "eth_call", [{}, "latest"], ok, fresh=True)
    assert "base" not in r.live_real and "base" in r.live_seen
    r.call("live", "base", "eth_call", [{}, "latest"], ok, fresh=True)
    assert r.live_real["base"] == 100.0


def test_unit_room_does_not_touch_paper_only_nodes_and_can_be_switched_off(monkeypatch):
    r = _router(lanes=("paper",), clock=lambda: 100.0)
    r.live_real["base"] = 99.0
    r.providers[0].window.extend([100.0] * 9)
    assert r.pick("unit", "base") is not None                        # 本番が使えない提供元は空けない
    r = Router([Provider("pub_base_0", ["base"], "http://x", 10, 10**9, ["paper", "research", "live"])], clock=lambda: 100.0)
    r.live_real["base"] = 99.0
    r.providers[0].window.extend([100.0] * 9)
    assert r.pick("unit", "base") is not None                        # 公開ノードの一覧（pub_）も空けない
    r = _router(clock=lambda: 100.0)
    r.live_real["base"] = 99.0
    r.providers[0].window.extend([100.0] * 9)
    monkeypatch.setattr(rr, "UNIT_LIVE_ROOM", 0.0)
    assert r.pick("unit", "base") is not None


def test_wait_reason_for_unit_counts_the_room():
    r = _router(clock=lambda: 100.0)
    r.live_real["base"] = 99.0
    r.providers[0].window.extend([100.0] * 7)
    assert "error" in r.call("unit", "base", "eth_call", [{}, "latest"], None, fresh=True)
    assert r.wait_why["unit:base:eth_call"] == {"n0=rps": 1}


# --- キャッシュ

def test_old_pinned_block_is_shared_long_and_recent_one_is_not():
    now, n = [100.0], [0]

    def send(p, pl):
        n[0] += 1
        return {"jsonrpc": "2.0", "id": 1, "result": hex(1000) if pl["method"] == "eth_blockNumber" else "0xabc"}, 1.0
    r = _router(clock=lambda: now[0], cache_ttl=2.0)
    r.call("paper", "base", "eth_blockNumber", [], send)
    assert r.head_seen["base"] == 1000
    old, new = [{"to": "0xa"}, hex(1000 - rr.PINNED_MIN_DEPTH)], [{"to": "0xa"}, hex(990)]
    for q in (old, new, [{"to": "0xa"}, "latest"]):
        r.call("paper", "base", "eth_call", q, send)
    now[0] += 60
    before = n[0]
    r.call("paper", "base", "eth_call", old, send)
    assert n[0] == before and r.pinned_hits == 1                      # 古いブロック：60 秒後もキャッシュから
    r.call("paper", "base", "eth_call", new, send)
    r.call("paper", "base", "eth_call", [{"to": "0xa"}, "latest"], send)
    assert n[0] == before + 2                                         # 新しいブロックと latest：2 秒で切れる
    r.call("paper", "base", "eth_call", old, send, fresh=True)
    assert n[0] == before + 3                                         # X-QD-Fresh は今までどおりキャッシュを読まない


def test_pinned_cache_needs_a_known_head():
    r = _router(clock=lambda: 100.0)
    assert r._cache_key("base", "eth_call", [{"to": "0xa"}, "0x10"])[1] == r.cache_ttl
    assert r._cache_key("base", "eth_chainId", [])[1] is None


# --- HTTP

class _Sess:
    def __init__(self, fails):
        self.fails, self.n = fails, 0

    def post(self, url, json=None, timeout=None):
        self.n += 1
        if self.n <= self.fails:
            raise requests.ConnectionError("gone")
        return rr._Reply(200, b'{"jsonrpc":"2.0","id":1,"result":"0x1"}')


def test_stale_connection_is_retried_inside_the_pool(monkeypatch):
    s = _Sess(1)
    monkeypatch.setattr(rr, "_session", lambda: s)
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("requests に戻さない"))
    before = rr.HTTP_STATS["stale_retry"]
    res, _ = rr.http_send(Provider("n", ["base"], "http://x", 1, 1, ["paper"]), {"method": "eth_call"})
    assert res["result"] == "0x1" and s.n == 2 and rr.HTTP_STATS["stale_retry"] == before + 1


def test_second_failure_falls_back_to_requests_and_timeout_is_not_retried(monkeypatch):
    s = _Sess(2)
    monkeypatch.setattr(rr, "_session", lambda: s)
    monkeypatch.setattr(requests, "post", lambda *a, **k: rr._Reply(200, b'{"jsonrpc":"2.0","id":1,"result":"0x2"}'))
    assert rr.http_send(Provider("n", ["base"], "http://x", 1, 1, ["paper"]), {"method": "eth_call"})[0]["result"] == "0x2"

    class T:
        n = 0

        def post(self, *a, **k):
            T.n += 1
            raise requests.ReadTimeout("slow")
    monkeypatch.setattr(rr, "_session", lambda: T())
    with pytest.raises(TimeoutError):
        rr.http_send(Provider("n", ["base"], "http://x", 1, 1, ["paper"]), {"method": "eth_call"})
    assert T.n == 1                                                   # 時間切れは張り直さない（待ちが 2 倍になるだけ）


def test_pool_is_larger_than_the_number_of_hosts():
    assert rr.HTTP_POOLS >= 1024
    assert rr._FastSession().pool.pools._maxsize == rr.HTTP_POOLS


# --- CPU の数え役

def test_cpu_sampler_counts_busy_threads_and_skips_waiting_ones(monkeypatch):
    monkeypatch.setattr(rr, "_SAMPLE", {"n": 0, "threads": 0, "busy": 0, "by": rr.defaultdict(int), "started": False})
    stop = threading.Event()

    def spin():
        while not stop.is_set():
            sum(range(200))
    waiting = threading.Thread(target=stop.wait, daemon=True)
    busy = threading.Thread(target=spin, daemon=True)
    waiting.start(), busy.start()
    for _ in range(20):
        rr._sample_once(threading.get_ident())
    stop.set()
    s = rr.cpu_sample_stats()
    assert s["samples"] == 20 and any("test_relay_phase2_1224.py:spin" in k for k, _, _ in s["top"])
    assert not any(k.startswith("threading.py:wait") for k, _, _ in s["top"])
    assert json.dumps(Router([]).stats()["cpu_sample"])


# --- pending の受け口

def test_quota_refusal_waits_minutes_and_other_errors_keep_the_short_retry():
    assert pf.next_wait(1, "RuntimeError: {'code': -32003, 'message': 'request limit reached'}", 300) == (300, 600)
    assert pf.next_wait(8, "InvalidStatus: server rejected WebSocket connection: HTTP 429", 1200) == (1200, 1800)
    assert pf.next_wait(4, "ConnectionClosedError: no close frame received or sent", 600) == (4, 300)
    assert pf.next_wait(2, "TimeoutError: timed out", 300) == (2, 300)


class _WS:
    def __init__(self, first, msgs=()):
        self.first, self.msgs, self.sent = first, list(msgs), []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def send(self, x):
        self.sent.append(x)

    def recv(self, timeout=None):
        if self.first is not None:
            x, self.first = self.first, None
            return x
        if not self.msgs:
            raise TimeoutError("timed out")
        return self.msgs.pop(0)


def _tx(h, sel="0x6fadcf72"):
    return json.dumps({"jsonrpc": "2.0", "method": "eth_subscription", "params": {"subscription": "0x1", "result": {"hash": "0x" + h * 64, "input": sel + "00"}}})


def test_listen_backs_off_on_quota_and_counts_drops():
    clock, slept = [100.0], []
    f = pf.Feed("polygon", ["wss://a.example"], ["0x6fadcf72"], clock=lambda: clock[0])
    plan = [_WS(json.dumps({"id": 1, "error": {"code": -32003, "message": "request limit reached"}})),
            _WS(json.dumps({"id": 1, "error": {"code": -32003, "message": "request limit reached"}})),
            _WS(json.dumps({"id": 1, "result": "0x1"}), [_tx("a")]),
            _WS(json.dumps({"id": 1, "error": {"code": -32003, "message": "request limit reached"}}))]
    f.listen("wss://a.example", sleep=slept.append, connect=lambda *a, **k: plan.pop(0), rounds=4)
    assert slept == [300, 600, 1, 300]            # 上限：5 分 → 10 分。つながって届いた後の切断は 1 秒。次の上限はまた 5 分から
    s = f.stats()["sources"]["a.example"]
    assert s["connects"] == 1 and s["drops"] == 1 and s["quota_refused"] == 3 and s["up"] is False and f.seq == 1


def test_missed_and_late_are_counted_per_source():
    clock = [100.0]
    a, b, c = "wss://a.example", "wss://b.example", "wss://c.example"
    f = pf.Feed("polygon", [a, b, c], ["0x6fadcf72"], clock=lambda: clock[0])
    for i, h in enumerate("123456789a"):
        f.on_message(_tx(h), a)
        clock[0] += 0.1
        if i < 9:
            f.on_message(_tx(h), b)               # b は 10 件中 9 件を 0.1 秒遅れで。c は 1 件も届けない
            f.on_message(_tx(h), b)               # 同じ口の 2 回目は遅れに数えない
    f.on_message(_tx("f", sel="0xdeadbeef"), b)   # 設定した関数ではない取引は欠落に数えない
    assert f.stats()["sources"]["a.example"]["recent_matched"] == 0      # 5 秒たつまでは欠落と決めない
    clock[0] += 6
    s = f.stats()["sources"]
    assert [s[k]["recent_missed"] for k in ("a.example", "b.example", "c.example")] == [0, 1, 10] and s["a.example"]["recent_matched"] == 10
    assert s["b.example"]["late_ms_p50"] == 100 and s["b.example"]["late_ms_p90"] == 100 and len(f.lead[b]) == 9
    assert f.seq == 10 and s["a.example"]["first_matched"] == 10


# --- 入口（HTTP）と research の上限

@pytest.fixture(scope="module")
def relay_port():
    """本物の入口（serve）を、にせの提供元 1 本で立てる。"""
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    mp = pytest.MonkeyPatch()
    r = Router([Provider("n", ["base"], "http://x", 10**6, 10**12, ["live", "paper", "research"])])
    mp.setattr(rr, "build_router", lambda cfg: r)
    mp.setattr(rr, "start_feeds", lambda c: {})
    mp.setattr(rr, "start_cpu_sampler", lambda: None)
    mp.setattr(rr, "http_send", lambda p, pl, timeout=8: ({"jsonrpc": "2.0", "id": 1, "result": pl["params"][0] if pl["params"] else "0x1"}, 1.0))
    threading.Thread(target=rr.serve, args=({"rpc": {"listen": f"127.0.0.1:{port}"}},), daemon=True).start()
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            break
        except OSError:
            time.sleep(0.05)
    yield port
    mp.undo()


def _raw(port, data, read=65536):
    import socket
    with socket.create_connection(("127.0.0.1", port), 3) as c:
        c.sendall(data)
        c.settimeout(3)
        out = b""
        try:
            while chunk := c.recv(read):
                out += chunk
        except TimeoutError:
            pass
        return out


def _post(body, path="/paper/base", extra=b"", version=b"HTTP/1.1"):
    b = json.dumps(body).encode()
    return b"POST " + path.encode() + b" " + version + b"\r\nHost: x\r\nContent-Type: application/json\r\n" + extra + b"Content-Length: " + str(len(b)).encode() + b"\r\n\r\n" + b


@pytest.mark.parametrize("fast", [True, False])
def test_entry_answers_the_same_with_and_without_fast_parse(relay_port, monkeypatch, fast):
    monkeypatch.setattr(rr, "FAST_PARSE", fast)
    s = requests.Session()
    url = f"http://127.0.0.1:{relay_port}"
    for i in range(3):                                   # 同じ接続を使い回す
        r = s.post(f"{url}/paper/base", json={"jsonrpc": "2.0", "id": 5, "method": "eth_call", "params": [f"0x{i}"]}, headers={"X-QD-Caller": "t", "X-QD-Fresh": "1"})
        assert r.status_code == 200 and r.json() == {"jsonrpc": "2.0", "id": 5, "result": f"0x{i}"} and r.headers["Content-Type"] == "application/json"
    assert s.post(f"{url}/paper/base", json=[{"method": "eth_call"}]).json()["error"]["code"] == -32600
    assert s.post(f"{url}/nolane/base", json={"method": "eth_call", "params": []}).status_code == 404
    assert "providers" in s.get(url).json()


def test_fast_parse_keepalive_close_and_odd_requests(relay_port, monkeypatch):
    monkeypatch.setattr(rr, "FAST_PARSE", True)
    one = _post({"id": 1, "method": "eth_call", "params": ["0xa"]}, extra=b"x-qd-fresh: 1\r\nX-QD-CALLER:  bot \r\n")
    out = _raw(relay_port, one + _post({"id": 2, "method": "eth_call", "params": ["0xb"]}, extra=b"Connection: close\r\n"))
    assert out.count(b"HTTP/1.1 200 OK") == 2 and out.count(b"Connection: close") == 1 and b'"result": "0xb"' in out   # 2 本続けて、最後で閉じる
    out = _raw(relay_port, _post({"id": 1, "method": "eth_call", "params": ["0xc"]}, version=b"HTTP/1.0"))
    assert b"Connection: close" in out and b'"0xc"' in out                                                           # HTTP/1.0 は 1 回で閉じる
    assert _raw(relay_port, b"POST /paper/base HTTP/1.1\r\n" + b"".join(b"X-%d: 1\r\n" % i for i in range(150)) + b"\r\n").startswith(b"HTTP/1.1 431")
    assert b"400" in _raw(relay_port, b"GARBAGE\r\n\r\n").split(b"\r\n")[0]                                           # 形が違う要求は前の読み方が断る
    assert rr._Headers({"content-length": "3"})["Content-Length"] == "3" and rr._Headers().get("X-QD-Caller") is None


def test_research_gate_spaces_requests_and_never_refuses():
    now, slept = [100.0], []
    g = rr.LaneGate(10, max_wait=2.0, clock=lambda: now[0], sleep=slept.append)
    assert [round(g.enter(), 2) for _ in range(4)] == [0.0, 0.1, 0.2, 0.3]        # 1 秒 10 回：0.1 秒ずつ後ろへ
    now[0] += 5
    assert g.enter() == 0.0                                                      # 空いていれば待たない（ためておかない）
    for _ in range(40):
        g.enter()
    assert max(slept) <= 2.0 and g.enter() == 2.0                                # 並びすぎても 2 秒より長くは待たせない
    assert g.stats()["waited"] > 0 and rr.LaneGate(0).enter() == 0.0             # 0 は上限なし


def test_only_research_lane_goes_through_the_gate(relay_port, monkeypatch):
    seen = []
    monkeypatch.setattr(rr.LaneGate, "enter", lambda self: seen.append(1) or 0.0)
    url = f"http://127.0.0.1:{relay_port}"
    for lane in ("live", "paper", "research", "research"):
        assert requests.post(f"{url}/{lane}/base", json={"id": 1, "method": "eth_call", "params": ["0x1"]}, headers={"X-QD-Fresh": "1"}).json()["result"] == "0x1"
    assert len(seen) == 2


def test_no_capacity_from_the_first_is_shared_without_waiting_again():
    r = _router(rps=1, clock=lambda: 100.0)
    r.providers[0].window.append(100.0)                  # 毎秒の枠が埋まっている
    gate, entered, real_sleep = threading.Event(), threading.Event(), []

    def sleep(sec):                                      # 先の 1 本が空きを待っている間、止めておく
        real_sleep.append(sec)
        entered.set()
        assert gate.wait(5)
    r.sleep = sleep
    out = []
    a = threading.Thread(target=lambda: out.append(r.call("paper", "base", "eth_call", [{}, "latest"], None)))
    a.start()
    assert entered.wait(5)
    b = threading.Thread(target=lambda: out.append(r.call("paper", "base", "eth_call", [{}, "latest"], None)))
    b.start()
    time.sleep(0.15)
    gate.set()
    a.join(5), b.join(5)
    assert len(out) == 2 and all(o["error"]["code"] == -32005 for o in out) and out[0] is not out[1]
    assert r.denied["paper"] == 1 and r.join_miss == 0 and len(real_sleep) == 2      # 待ったのは先の 1 本だけ（max_waits=2）


def test_send_paths_are_counted_per_chain_and_per_provider():
    """数えるだけ：配り方（全部に同時に出し、最初の成功を返す）は変えない。"""
    now = [100.0]
    ps = [Provider("fast", ["base"], "http://a", 10, 10**9, ["live", "paper"]), Provider("slow", ["base"], "http://b", 10, 10**9, ["live"]),
          Provider("refuse", ["base"], "http://c", 10, 10**9, ["live"]), Provider("paper_only", ["base"], "http://d", 10, 10**9, ["paper"]),
          Provider("other", ["polygon"], "http://e", 10, 10**9, ["live"])]
    r = Router(ps, clock=lambda: now[0])
    done = threading.Event()

    def send(p, pl):
        if p.name == "refuse":
            return {"error": {"code": -32000, "message": "nonce too low"}}, 5.0
        if p.name == "slow":
            assert done.wait(5)
            return {"result": "0xhash"}, 80.0
        return {"result": "0xhash"}, 20.0
    assert r.call("live", "base", "eth_sendRawTransaction", ["0x02"], send)["result"] == "0xhash"
    done.set()
    for _ in range(100):
        if r.send_by[("base", "slow")]["sent"]:
            break
        time.sleep(0.02)
    st = r.stats()["live_send"]
    b = st["base"]
    assert (b["live_providers"], b["can_send"], b["ready_now"], b["broadcasts"], b["ok"], b["targets_avg"]) == (3, 3, 3, 1, 1, 3.0)
    assert b["first"] == {"fast": 1} and b["names"] == ["fast", "refuse", "slow"] and r.sent_first == {"fast": 1}
    assert b["by"]["fast"] == {"sent": 1, "ok": 1, "refused": 0, "ok_ms_avg": 20.0} and b["by"]["slow"]["ok_ms_avg"] == 80.0
    assert b["by"]["refuse"] == {"sent": 1, "ok": 0, "refused": 1, "ok_ms_avg": None}
    assert st["polygon"]["live_providers"] == 1 and st["polygon"]["broadcasts"] == 0 and json.dumps(st)

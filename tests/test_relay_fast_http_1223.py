"""12-23 meta（P161・P163）：中継の送り方を urllib3 直接に替えても、答え・例外の種類は requests のときと同じ。まとめた要求には答えを返す。"""
import gzip
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import requests

from quantdesk.agentdesk import rpc_relay as rr

PL = {"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []}


class Up(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_POST(self):
        self.server.seen.append((self.headers.get("Content-Type"), json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
        kind = self.path.strip("/")
        if kind == "slow":
            time.sleep(1.0)
        code, out = {"ok": (200, b'{"result":"0x1"}'), "gz": (200, gzip.compress(b'{"result":"0x2"}')), "slow": (200, b"{}"),
                     "429": (429, b"x"), "400": (400, b'{"error":{"code":-32000,"message":"nope"}}'), "404": (404, b"gone"),
                     "500": (500, b"x"), "307": (307, b"")}[kind]
        self.send_response(code)
        if kind == "gz":
            self.send_header("Content-Encoding", "gzip")
        if kind == "307":
            self.send_header("Location", "/ok")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


@pytest.fixture
def up():
    s = ThreadingHTTPServer(("127.0.0.1", 0), Up)
    s.seen = []
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()


@pytest.fixture(params=["1", "0"])
def fast(request, monkeypatch):
    monkeypatch.setenv("QD_RELAY_FASTHTTP", request.param)
    monkeypatch.setattr(rr, "_SESSION", None)
    return request.param


def go(port, path, timeout=5):
    return rr.http_send(rr.Provider("a", ["base"], f"http://127.0.0.1:{port}/{path}", 9, 9, ["paper"]), PL, timeout=timeout)[0]


def test_same_answers_both_ways(up, fast):
    port = up.server_address[1]
    assert isinstance(rr._session(), rr._FastSession) == (fast == "1")
    assert go(port, "ok") == {"result": "0x1"}
    assert go(port, "gz") == {"result": "0x2"}
    assert go(port, "307") == {"result": "0x1"}
    assert go(port, "429")["error"]["code"] == 429
    assert go(port, "400")["error"] == {"code": -32000, "message": "nope"}
    assert go(port, "404")["error"] == {"code": 404, "message": "gone"}
    with pytest.raises(requests.HTTPError):
        go(port, "500")
    assert up.seen[0] == ("application/json", PL)


def test_same_errors_both_ways(up, fast):
    with pytest.raises(TimeoutError):
        go(up.server_address[1], "slow", timeout=0.2)
    with socket.socket() as s:                 # 誰も聞いていない番号
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with pytest.raises((requests.ConnectionError, TimeoutError)):
        go(port, "ok", timeout=1)


def test_batch_gets_an_answer(monkeypatch):
    box = {}

    class S(rr.RelayServer):
        def __init__(self, *a):
            super().__init__(*a)
            box["s"] = self
    monkeypatch.setattr(rr, "RelayServer", S)
    monkeypatch.setattr(rr, "build_router", lambda cfg: rr.Router([rr.Provider("a", ["base"], "http://x", 9, 9, ["paper"])]))
    monkeypatch.setattr(rr, "start_feeds", lambda *a: {})
    monkeypatch.setattr(rr, "http_send", lambda p, pl, timeout=None: ({"jsonrpc": "2.0", "id": 1, "result": "0x5"}, 1.0))
    threading.Thread(target=rr.serve, args=({"rpc": {"listen": "127.0.0.1:0"}},), daemon=True).start()
    for _ in range(100):
        if "s" in box:
            break
        time.sleep(0.05)
    u = f"http://127.0.0.1:{box['s'].server_address[1]}/paper/base"
    try:
        for bad in ([PL], {"id": 1}, "x"):
            assert requests.post(u, json=bad, timeout=5).json()["error"]["code"] == -32600
        assert requests.post(u, json=PL, timeout=5).json()["result"] == "0x5"
        assert requests.get(u.rsplit("/", 2)[0], timeout=5).json()["client_gone"] == 0      # 相手が先に切った数も、数字の中に出る
    finally:
        box["s"].shutdown()


def test_a_caller_that_hangs_up_is_counted_not_logged_as_a_crash(capfd, monkeypatch):
    """12-31：入れ直した直後に「Exception occurred during processing of request」が 21 件出て、本物のエラーと見分けられなかった。"""
    monkeypatch.setattr(rr.RelayServer, "gone", 0)
    done = threading.Semaphore(0)

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            raise {"/gone": BrokenPipeError(32, "Broken pipe"), "/reset": ConnectionResetError(104, "reset")}.get(self.path) or KeyError("x")

        def log_message(self, *a):
            pass

    class S(rr.RelayServer):
        def shutdown_request(self, request):
            super().shutdown_request(request)
            done.release()

    s = S(("127.0.0.1", 0), H)
    s.__class__.gone = 0
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        for path in ("/gone", "/reset", "/bug"):
            with pytest.raises(requests.ConnectionError):
                requests.post(f"http://127.0.0.1:{s.server_address[1]}{path}", data=b"", timeout=5)
            assert done.acquire(timeout=5)
    finally:
        s.shutdown()
        s.server_close()
    err = capfd.readouterr().err
    assert S.gone == 2 and err.count("Traceback (most recent") == 1 and "KeyError: 'x'" in err      # 本物のエラーは今までどおり記録に残る
    assert rr.RelayServer.request_queue_size == 512 and rr.RelayServer.daemon_threads

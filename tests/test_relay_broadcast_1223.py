"""12-23：中継は、本番の送信を提供元の全部に同時に出す（毎秒の上限の空きを待たない）。"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quantdesk.agentdesk import rpc_relay as rr  # noqa: E402

RAW = "0x02c0"


def _router(**kw):
    ps = [rr.Provider(name=n, chains=["polygon"], url="http://x", rps=1, monthly=10 ** 6, lanes=lanes) for n, lanes in
          (("a", ["live", "paper"]), ("b", ["live"]), ("c", ["paper"]))]
    return rr.Router(ps, **kw)


def _call(r, send, lane="live", method="eth_sendRawTransaction"):
    return r.call(lane, "polygon", method, [RAW], send)


def test_goes_to_every_live_provider_and_returns_the_first():
    r, asked = _router(), []

    def send(p, body):
        asked.append(p.name)
        time.sleep(0.3 if p.name == "a" else 0)
        return {"result": "0x" + p.name}, 1.0
    for p in r.providers:                      # 毎秒の上限を使い切っていても待たない
        p.window.append(r.clock())
    t = time.time()
    assert _call(r, send)["result"] == "0xb" and time.time() - t < 0.25
    time.sleep(0.35)
    assert sorted(asked) == ["a", "b"] and r.stats()["sent_first"] == {"b": 1} and r.rps_wait_by == {}


def test_one_failure_is_hidden_and_all_failures_are_reported():
    r = _router()

    def half(p, body):
        if p.name == "b":
            raise TimeoutError
        time.sleep(0.05)
        return {"result": "0xok"}, 1.0
    assert _call(r, half)["result"] == "0xok"
    assert "nonce too low" in _call(r, lambda p, b: ({"error": {"code": -32000, "message": "nonce too low"}}, 1.0))["error"]["message"]


def test_already_known_means_sent():
    from Crypto.Hash import keccak
    out = _call(_router(), lambda p, b: ({"error": {"code": -32000, "message": "already known"}}, 1.0))
    assert out["result"] == "0x" + keccak.new(digest_bits=256, data=bytes.fromhex("02c0")).hexdigest()


def test_reads_and_paper_are_unchanged():
    r, asked = _router(), []
    send = lambda p, b: asked.append(p.name) or ({"result": "0x1"}, 1.0)  # noqa: E731
    _call(r, send, method="eth_gasPrice")
    assert len(asked) == 1
    r2, asked[:] = _router(), []
    _call(r2, send, lane="paper")
    assert len(asked) == 1

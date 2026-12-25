"""12-26：送る前の読み取りを、速い順に 3 か所へ同時に聞いて最初の成功を使う（X-QD-Race）。"""
import time

from quantdesk.agentdesk import rpc_relay as rr


def _router(names, **kw):
    ps = [rr.Provider(name=n, url="http://x/" + n, chains=["base"], lanes=["live"], rps=50, monthly=10 ** 6, **kw) for n in names]
    return rr.Router(ps)


def _send(table, log):
    def send(p, body):
        log.append(p.name)
        sec, res = table[p.name]
        time.sleep(sec)
        if isinstance(res, Exception):
            raise res
        return dict(res), sec * 1000
    return send


OK = {"result": "0x1"}


def test_first_success_wins_and_slow_one_is_dropped_next_time():
    r, log = _router(["a", "b", "c", "d"]), []
    t = {"a": (0.5, OK), "b": (0.01, {"result": "0x2"}), "c": (0.05, OK), "d": (0.02, OK)}
    t0 = time.time()
    assert r.race("live", "base", "eth_call", [], _send(t, log))["result"] in ("0x2", "0x1")
    assert time.time() - t0 < 0.3 and len(log) == rr.RACE_N
    time.sleep(0.6)
    log.clear()
    for _ in range(2):
        r.race("live", "base", "eth_call", [], _send(t, log))
        time.sleep(0.1)
    assert "a" not in log[-3:]


def test_revert_waits_for_a_success_elsewhere():
    rev = {"error": {"code": 3, "message": "execution reverted"}}
    r, log = _router(["a", "b", "c"]), []
    assert r.race("live", "base", "eth_call", [], _send({"a": (0.0, rev), "b": (0.05, OK), "c": (0.0, rev)}, log))["result"] == "0x1"
    assert r.race("live", "base", "eth_call", [], _send({"a": (0.0, rev), "b": (0.0, rev), "c": (0.0, rev)}, log))["error"]["code"] == 3


def test_falls_back_when_nobody_answers_or_only_one_is_left():
    bad = {"error": {"code": -32601, "message": "method not found"}}
    r, log = _router(["a", "b", "c"]), []
    assert r.race("live", "base", "eth_simulateV1", [], _send({k: (0.0, bad) for k in "abc"}, log)) is None
    assert _router(["a"]).race("live", "base", "eth_call", [], _send({"a": (0.0, OK)}, log)) is None
    assert "eth_sendRawTransaction" not in rr.RACE_OK and "eth_getLogs" not in rr.RACE_OK

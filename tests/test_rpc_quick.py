"""12-22 オーナー許可：この PC から公開 RPC に直接聞く小さな道具（読むだけ）。"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import rpc_quick as q  # noqa: E402
from rpc_requests import Budget  # noqa: E402


def _rpc(answers, calls=60, seen=None):
    def post(u, body):
        if seen is not None:
            seen.append(u)
        a = answers[u]
        if isinstance(a, Exception):
            raise a
        return a
    return q.make_rpc(list(answers), Budget(calls, 50), post=post, sleep=lambda s: None)


def test_only_reads_are_possible():
    seen = []
    rpc = _rpc({"https://a/": {"result": "0x1"}}, seen=seen)
    for m in ("eth_sendRawTransaction", "eth_sendTransaction", "eth_sign", "personal_unlockAccount", "eth_signTransaction"):
        assert "method_not_allowed" in rpc(m, [])["error"]
    assert seen == [] and rpc("eth_chainId", []) == {"result": "0x1", "node": "a"}


def test_falls_back_but_keeps_revert_as_the_answer():
    assert _rpc({"https://a/": TimeoutError(), "https://b/": {"error": {"code": 429}}, "https://c/": {"result": "0x2"}})("eth_call", [])["node"] == "c"
    r = _rpc({"https://a/": {"error": {"code": 3, "message": "execution reverted"}}, "https://b/": {"result": "0x"}})("eth_call", [])
    assert r["error"]["code"] == 3 and r["node"] == "a"


def test_empty_logs_are_checked_on_another_node():
    e = {"result": []}
    assert _rpc({"https://a/": e, "https://b/": {"result": [1]}})("eth_getLogs", [{}])["result"] == [1]
    assert _rpc({"https://a/": e, "https://b/": e})("eth_getLogs", [{}])["confirmed_by"] == "a"
    assert _rpc({"https://a/": e})("eth_getLogs", [{}])["unconfirmed_empty"] is True


def test_limits_and_node_list(monkeypatch):
    assert _rpc({"https://a/": {"result": "0x1"}}, calls=0)("eth_chainId", []) == {"error": "budget_exhausted"}
    with pytest.raises(SystemExit):
        q.main(["base", "--tx", ",".join(["0x" + "1" * 64] * 31)])
    with pytest.raises(SystemExit):
        q.main(["https://evil"])
    t = json.dumps([{"name": "base", "endpoints": [{"url": "http://plain"}, {"url": "https://ok"}, {"url": "https://base-rpc.publicnode.com"}]}])
    n = q.nodes("base", t)
    assert n[0] == "https://base-rpc.publicnode.com" and "https://ok" in n and len(n) == len(set(n))
    assert q.nodes("hyperevm", "[]") and all(u.startswith("https://") and "$" not in u for u in n + q.nodes("hyperevm", "[]"))

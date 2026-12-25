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
    # 12-25：古い状態を持たないノードの断りにも revert の字が入る（取り消しではない）→ 次のノードに聞く
    old = {"error": {"code": -32603, "message": "insufficient changesets to revert to block #160412600. Available changeset range: 161272032..=161282096"}}
    assert _rpc({"https://a/": old, "https://b/": {"result": "0x01"}})("eth_call", []) == {"result": "0x01", "node": "b"}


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


def test_wide_logs_first_then_split():
    """契約を指定した広い範囲：断ったノードは飛ばし、返したノードの答えを 1 回で使う。空は 2 つのノードで確かめる。広すぎて刻めないときは読まずにエラー。"""
    import rpc_quick as q
    urls = ["https://a.x/", "https://b.x/", "https://c.x/"]
    p = lambda n: [{"address": "0x1", "fromBlock": "0x0", "toBlock": hex(n)}]  # noqa: E731

    def boom(m, params):
        raise AssertionError("刻んで読んではいけない")
    ans = {"a.x": {"error": {"code": -32602, "message": "too wide"}}, "b.x": {"result": [{"n": 1}]}, "c.x": {"result": []}}
    post = lambda u, b: ans[u.split("/")[2]]  # noqa: E731
    r = q.get_logs_wide(boom, p(9_900_000), urls, q.Budget(60, 50), post, lambda s: None)
    assert r["result"] == [{"n": 1}] and r["node"] == "b.x"
    ans["b.x"] = {"result": []}
    r = q.get_logs_wide(boom, p(9_900_000), urls, q.Budget(60, 50), post, lambda s: None)
    assert r["result"] == [] and r["confirmed_by"] == "b.x"
    ans["b.x"] = ans["c.x"] = ans["a.x"]
    assert "error" in q.get_logs_wide(boom, p(9_900_000), urls, q.Budget(60, 50), post, lambda s: None)
    got = []
    r = q.get_logs_wide(lambda m, a: got.append(1) or {"result": []}, p(12_000), urls, q.Budget(60, 50), post, lambda s: None)
    assert len(got) == 3 and r["chunks"] == 3                                  # 刻んで読み切れる広さなら今までどおり


def test_past_state_is_not_asked_to_a_node_that_answers_with_now():
    """12-23：rpc.hyperliquid.xyz は、過去のブロックを指定しても黙って今の状態で答えた（清算の再現 40 回が全部「割れていない」に化けた）。"""
    now, old = "https://rpc.hyperliquid.xyz/evm", "https://b/"
    a = {now: {"result": "0xaa"}, old: {"result": "0xbb"}}
    c = {"to": "0x" + "11" * 20, "data": "0x"}
    for past in ("0x3294c49", {"blockHash": "0x" + "22" * 32}):
        assert _rpc(a)("eth_call", [c, past])["node"] == "b"
    assert _rpc(a)("eth_getStorageAt", ["0x" + "11" * 20, "0x0", "0x1"])["node"] == "b"
    for params in ([c, "latest"], [c]):                       # 今の状態なら今までどおり
        assert _rpc(a)("eth_call", params)["node"] == "rpc.hyperliquid.xyz"
    assert _rpc({now: {"result": "0xaa"}})("eth_call", [c, "0x1"]) == {"error": "no_node"}   # 読めるノードが無ければ、間違った答えではなくエラー


def test_degenprotocol_is_not_used_for_past_state():
    """12-25：rpc.degenprotocol.io（pls）は、引き出しの 1 つ前のブロックを指定しても、引き出した後の残高 0 を返した（別のノードは 912 万 PLS）。"""
    now, old = "https://rpc.degenprotocol.io/", "https://b/"
    a = {now: {"result": "0x0"}, old: {"result": "0x7ba"}}
    c = {"to": "0x" + "11" * 20, "data": "0x"}
    assert _rpc(a)("eth_call", [c, hex(28067477)])["node"] == "b"
    assert _rpc(a)("eth_call", [c, "latest"])["node"] == "rpc.degenprotocol.io"

"""tools/scout_batch_replay.py：前のブロックで流し直した答えの読み方（RPC は呼ばない）。"""
import importlib.util
import os

_p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "scout_batch_replay.py")
_s = importlib.util.spec_from_file_location("scout_batch_replay", _p)
m = importlib.util.module_from_spec(_s)
_s.loader.exec_module(m)


def test_verdict():
    assert m.verdict({"result": hex(100_000)}, 120_000) == "ok"
    assert m.verdict({"result": hex(30_000)}, 120_000) == "noop"  # 通るがガスが 6 割未満＝空振り
    assert m.verdict({"error": {"code": 3, "message": "execution reverted"}}, 1) == "revert"
    assert m.verdict({"error": {"code": -32000, "message": "missing trie node"}}, 1) == "unread"
    assert m.verdict(None) == "unread"


def test_lasted():
    assert m.lasted(["ok", "ok", "ok", "revert", "revert"]) == 10
    assert m.lasted(["revert", "ok", "ok", "ok", "ok"]) == 0  # 1 つ前で通らなければ、それより前は数えない
    assert m.lasted(["ok", "noop", "ok", "ok", "ok"]) == 1
    assert m.lasted(["unread", "ok", "ok", "ok", "ok"]) is None
    assert m.lasted(None) is None


def test_targets():
    led = {"top": [
        {"chain": "base", "addr": "0xa", "kind": "liquidation", "sig": "aave", "n_7d": 5, "actors": 2, "top": [{"from": "0x1", "to": "0x2", "tx": "0xt1"}]},
        {"chain": "base", "addr": "0xb", "kind": "harvest", "sig": "h", "n_7d": 9, "top": [{"tx": "0xt2"}]},
        {"chain": "sonic", "addr": "0xc", "kind": "auction", "sig": "x", "n_7d": 0, "top": [{"tx": "0xt3"}]},
    ]}
    t = m.targets(led, {"liquidation", "auction"}, 8, set())
    assert list(t) == ["base"] and t["base"][0]["tx"] == "0xt1"

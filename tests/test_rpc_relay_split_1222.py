"""12-22：中継が「もっと狭い範囲で」と断ったとき、依頼の道具が読める幅に縮めて最後まで読む。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import rpc_requests as q  # noqa: E402


def relay(per_node=100, chunks=40):
    """本物の中継の断り方（quantdesk/agentdesk/rpc_relay.py の _split_logs）を写したもの。"""
    asked = []

    def rpc(method, params):
        lo, hi = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
        asked.append((lo, hi))
        n = hi - lo + 1
        if (n + per_node - 1) // per_node > chunks:
            return {"error": {"code": -32005, "message": f"log range {n} needs more than {chunks} chunks of {per_node}; ask for a smaller range"}}
        return {"result": [{"b": b} for b in range(lo, hi + 1) if b % 1000 == 0]}
    return rpc, asked


def test_message_matches_the_relay_source():
    src = (Path(__file__).resolve().parents[1] / "quantdesk/agentdesk/rpc_relay.py").read_text(encoding="utf-8")
    assert "needs more than {MAX_SPLIT_CHUNKS} chunks of {limit}; ask for a smaller range" in src   # 中継の文が変わったら気づく


def test_reads_everything_after_the_relay_refuses():
    rpc, asked = relay()
    r = q.get_logs_split(rpc, [{"fromBlock": hex(1), "toBlock": hex(20000)}])
    assert "error" not in r and [x["b"] for x in r["result"]] == list(range(1000, 20001, 1000))      # 抜けも重なりも無い
    assert r["chunk_blocks"] == 4000 and all(hi - lo < 4000 for lo, hi in asked[1:])
    r = q.get_logs_split(relay()[0], [{"fromBlock": hex(1), "toBlock": hex(4500)}])                  # 5,000 以下の 1 回目で断られたときも
    assert len(r["result"]) == 4


def test_stops_and_says_so_when_too_wide():
    r = q.get_logs_split(relay()[0], [{"fromBlock": hex(1), "toBlock": hex(250_000)}])
    assert r["chunks"] == q.MAX_RELAY_SPLIT_CALLS and r["partial_to_block"] == hex(4000 * (q.MAX_RELAY_SPLIT_CALLS - 1)) and "打ち切った" in r["note"]


def test_other_errors_are_not_retried():
    calls = []
    r = q.get_logs_split(lambda m, p: calls.append(1) or {"error": {"code": -1, "message": "boom"}}, [{"fromBlock": "0x1", "toBlock": hex(20000)}])
    assert r["error"]["message"] == "boom" and len(calls) == 1

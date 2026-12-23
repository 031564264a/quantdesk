"""12-23：範囲が広いという断りを、文の中の数や、数の無い断りでも読んで分け直す（tools/rpc_requests.py）。文は status/rpc_answers に残っていた本物。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import rpc_requests as rr  # noqa: E402

PHAROS = "param error; The block range is too large. Consider narrowing it down to within 1,000 blocks."
STABLE = "maximum [from, to] blocks distance: 1024"


def node(msg, limit, hits):
    """limit ブロックより広い範囲を msg で断る提供元。hits のブロックに 1 件ずつログがある。"""
    asked = []

    def rpc(method, params):
        a, b = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
        asked.append(b - a + 1)
        if b - a + 1 > limit:
            return {"error": {"code": -32602, "message": msg}}
        return {"result": [x for x in hits if a <= x <= b]}
    return rpc, asked


@pytest.mark.parametrize("msg,limit", [(PHAROS, 1000), (STABLE, 1024), ("block range too large", 1000), ("Block range is too large", 300),
                                       ("request is too complex/large, try lesser input", 1000)])
@pytest.mark.parametrize("span", [5000, 12000])
def test_refused_range_is_split_and_nothing_is_lost(msg, limit, span):
    hits = [100, 1099, 1100, 100 + span // 2, 100 + span - 1]
    rpc, asked = node(msg, limit, hits)
    r = rr.get_logs_split(rpc, [{"address": "0x1", "fromBlock": hex(100), "toBlock": hex(100 + span - 1)}])
    assert "error" not in r and r["result"] == sorted(hits) and "partial_to_block" not in r
    assert len(asked) < 100


def test_numbers_in_words():
    assert rr._range_max({"message": PHAROS}, 5000) == 1000 and rr._range_max({"message": STABLE}, 5000) == 1024
    assert rr._range_max({"message": "block range too large"}, 5000) == 1000 and rr._range_max({"message": "block range too large"}, 1000) == 200
    assert rr._range_max({"message": "block range too large"}, 100) is None and rr._range_max({"message": "block range too large"}) is None      # 縮めきったらあきらめる


def test_other_refusals_are_not_ranges():
    for m in ("block range extends beyond current head block", "no capacity for lane research", "Invalid params", "timed out", "pruned history unavailable"):
        assert rr._range_max({"message": m}, 5000) is None
    calls = []

    def rpc(method, params):
        calls.append(1)
        return {"error": {"message": "no capacity for lane research"}}
    assert "error" in rr.get_logs_split(rpc, [{"fromBlock": "0x1", "toBlock": "0x2710"}]) and len(calls) == 1


def test_a_node_that_always_refuses_stops():
    rpc, asked = node("block range too large", 0, [])
    r = rr.get_logs_split(rpc, [{"fromBlock": "0x1", "toBlock": "0x1388"}])
    assert "error" in r and len(asked) <= 6

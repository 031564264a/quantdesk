"""tools/scout_batch_baserate.py：区間の作り方と答えのまとめ（RPC は呼ばない）。"""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("scout_batch_baserate", Path(__file__).resolve().parents[1] / "tools" / "scout_batch_baserate.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def test_topic_is_baserate_updated():
    from eth_hash.auto import keccak
    assert m.TOPIC == "0x" + keccak(b"BaseRateUpdated(uint256)").hex()


def test_build_calls_no_overlap():
    calls = m.build_calls(1000, 100, 3)
    spans = [(int(c["params"][0]["fromBlock"], 16), int(c["params"][0]["toBlock"], 16)) for c in calls]
    assert spans == [(901, 1000), (801, 900), (701, 800)]


def test_summarize_counts_and_skips_errors():
    calls = [
        {"result": [{"address": "0xaa", "blockNumber": "0x10", "transactionHash": "0x01", "data": hex(5 * 10**15)}]},
        {"error": "budget_exhausted"},
        {"result": [], "unconfirmed_empty": True},
    ]
    ok, unconf, by = m.summarize(calls)
    assert (ok, unconf) == (2, 1)
    assert by == {"0xaa": [(16, "0x01", 0.005)]}

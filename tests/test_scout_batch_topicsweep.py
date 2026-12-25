"""tools/scout_batch_topicsweep.py：印の計算・区間の作り方・答えのまとめ（RPC は呼ばない）。"""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("scout_batch_topicsweep", Path(__file__).resolve().parents[1] / "tools" / "scout_batch_topicsweep.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def test_topic_matches_known_hash():
    assert m.topic("BaseRateUpdated(uint256)") == "0xc454ee9b76c52f782a256af821b857ca6e125d1e3333bcede402fec2bed9600c"
    assert m.topic("Transfer(address,address,uint256)").startswith("0xddf252ad")


def test_build_calls_no_overlap_and_or_topics():
    calls = m.build_calls(1000, 100, 2, ["0xaa", "0xbb"])
    spans = [(int(c["params"][0]["fromBlock"], 16), int(c["params"][0]["toBlock"], 16)) for c in calls]
    assert spans == [(901, 1000), (801, 900)]
    assert calls[0]["params"][0]["topics"] == [["0xaa", "0xbb"]]


def test_summarize_groups_by_contract_and_topic():
    calls = [
        {"result": [{"address": "0xaa", "topics": ["0x01"], "blockNumber": "0x10", "transactionHash": "0xt1", "data": "0x05"},
                    {"address": "0xaa", "topics": ["0x02"], "blockNumber": "0x11", "transactionHash": "0xt2", "data": "0x"}]},
        {"error": "budget_exhausted"},
        {"result": [], "unconfirmed_empty": True},
    ]
    ok, unconf, by = m.summarize(calls)
    assert (ok, unconf) == (2, 1)
    assert by[("0xaa", "0x01")] == [(16, "0xt1", "0x05")]
    assert len(by) == 2

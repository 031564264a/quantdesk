import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import scout_batch_reward_names as R  # noqa: E402

# 本物の受領書で見た印：arbitrum 0xa3c28cf4…（Beanstalk の Incentivization）
REAL = "0xbb4f656853bc"


def test_topic_matches_real_receipt():
    assert R.topic("Incentivization(address,uint256)").startswith(REAL)
    assert len({R.topic(s) for s in R.SIGS}) == len(R.SIGS)


def test_query_covers_range_without_gap():
    q = R.query("base", 10_000, 100, 3, "auction")
    f = [(int(c["params"][0]["fromBlock"], 16), int(c["params"][0]["toBlock"], 16)) for c in q["calls"]]
    assert f == [(9901, 10_000), (9801, 9900), (9701, 9800)]
    assert len(q["calls"][0]["params"][0]["topics"][0]) == len(R.AUCTION)


def test_read_counts_and_says_unread(tmp_path, capsys):
    lg = {"address": "0xAB", "topics": [R.topic("Incentivization(address,uint256)"), "0x1"], "data": "0x02", "blockNumber": "0x10", "transactionHash": "0xaa"}
    p = tmp_path / "a.json"
    p.write_text(json.dumps({"chain": "base", "calls": [{"result": [lg, {**lg, "blockNumber": "0x12"}]}, {"error": "x"}]}), encoding="utf-8")
    R.main(["read", str(p)])
    out = capsys.readouterr().out
    assert "読めた区間 1 読めない区間 1" in out and "base 0xab Incentivization(address,uint256) 2 ブロック 16 18 0xaa" in out

"""tools/scout_batch_newmarkets.py：区間に重なりも隙間も無いこと、印の値が既知のものと合うこと。"""
import importlib.util
import pathlib

P = pathlib.Path(__file__).resolve().parents[1] / "tools" / "scout_batch_newmarkets.py"
spec = importlib.util.spec_from_file_location("nm", P)
N = importlib.util.module_from_spec(spec)
spec.loader.exec_module(N)


def test_ranges_no_gap_no_overlap():
    r = N.ranges(1_000_000, 2.0, 14, 30)
    assert len(r) == 30
    for (lo, hi), (lo2, hi2) in zip(r, r[1:]):
        assert lo <= hi and hi2 == lo - 1


def test_ranges_young_chain_stops_at_zero():
    r = N.ranges(1000, 1.0, 14, 30)
    assert r[-1][0] >= 0 and r[0][1] == 980


def test_known_topics():
    # Compound v2 の MarketListed（公開の ABI の値）
    assert N.topic("MarketListed(address)") == "0xcf583bb0c569eb967f806b11601c4cb93c10310485c67add5f8362c2f212321f"
    assert len(N.TOPICS) == len(N.SIGS)

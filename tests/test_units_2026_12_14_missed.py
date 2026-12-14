import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    s = importlib.util.spec_from_file_location(name, ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def test_visible_bucket():
    m = load("u_liq_missed")
    assert m.visible_bucket(lambda b: False, 1000, 2.0) == ("same_block", None)
    assert m.visible_bucket(lambda b: True, 1000, 2.0) == (">300s", 300)
    assert m.visible_bucket(lambda b: b >= 990, 1000, 2.0) == ("12s+", 12)


def test_topics():
    m = load("u_liq_missed")
    assert m.T_AAVE == "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"


def test_summary_counts_slow_catchable():
    m = load("u_liq_missed")
    ev = [{"src": "morpho_base", "t": 100, "bonus_usd": 5, "net_usd": 4, "bucket": "60s+", "slow": True, "liquidator": "a"},
          {"src": "morpho_base", "t": 100, "bonus_usd": 9, "net_usd": 8, "bucket": "same_block", "slow": False, "liquidator": "b"}]
    s = m.summarize(ev, 200)["morpho_base"]
    assert s["count"] == 2 and s["slow_catchable"] == 1 and s["slow_catchable_net_usd"] == 4


def test_earner_notes_are_read():
    m = load("u_earner_verify")
    rows = m.read_notes()
    assert rows and rows == sorted(rows, key=lambda x: -x["claim_24h"])


def test_tx_scout_imports():
    m = load("u_scout_tx_earners")
    assert m.MIN_PROFIT_USD > 0 and "base" in m.CHAINS

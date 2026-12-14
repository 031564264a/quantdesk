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


def test_fast_morpho_local_health(monkeypatch, tmp_path):
    import importlib.util
    from eth_abi import encode
    s = importlib.util.spec_from_file_location("fmb", ROOT / "bots" / "fast_morpho_base" / "bot.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    monkeypatch.setattr(m, "HERE", tmp_path)
    b = m.Bot()
    mid = "0x" + "11" * 32
    b.watch = [(mid, "0x" + "22" * 20, 0.86, 100.0, 110.0)]
    b.params = {mid: "0x" + "33" * 20}
    b.mkt = {mid: (1000, 1000 * 10 ** 6)}
    b.snap = {f"{'0x' + '22' * 20}:{mid}": (100 * 10 ** 6, 100)}    # 借入 ≈100、担保 100
    price_ok = 2 * 10 ** 36      # 担保 1 = 借入 2 → 健全
    price_bad = 1 * 10 ** 36     # 担保 1 = 借入 1 → 100×0.86 < 100 → 清算できる
    for price, want in ((price_ok, 0), (price_bad, 1)):
        monkeypatch.setattr(m, "multicall", lambda calls, p=price: [(True, encode(["uint256"], [1700000000]))] +
                            [(True, encode(["uint256"], [p]))])
        b.evaluate_fast(123, 0.0)
        assert b.stats["shots"] == want


def test_earner_follow_targets_and_summary():
    m = load("u_earner_follow")
    tg = m.targets()
    assert all(t["verdict"] not in ("no_profit", "overstated") for t in tg)
    s = m.summarize([{"net_usd": 1.0, "status": 1, "unpriced": 0, "gas_usd": 0.01, "tokens": ["a"], "peers": ["p"], "sel": "0x1", "t": 0},
                     {"net_usd": -0.5, "status": 1, "unpriced": 0, "gas_usd": 0.01, "tokens": ["a"], "peers": ["p"], "sel": "0x1", "t": 0}])
    assert s["txs"] == 2 and s["positive_share"] == 0.5 and s["top_tokens"] == ["a"]

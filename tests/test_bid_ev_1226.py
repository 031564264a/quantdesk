"""12-26 オーナー指示：入札額別の期待利益判定・split の 1.2 倍。"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPLIT, EARLY = "fb_liq_moonwell_split_base", "fb_liq_moonwell_early_base"


@pytest.fixture
def m():
    s = importlib.util.spec_from_file_location("ai_live_bid", ROOT / "live" / "ai_live.py")
    a = importlib.util.module_from_spec(s)
    s.loader.exec_module(a)
    return a


def plan(m, unit, got, est=1_000_000, base=10 ** 7, bal=10 ** 18):
    tip, npx = 10 ** 6, 1500.0
    fee = 2 * base + tip
    return m.fee_plan(unit, "base", {"big_bid_max_gwei": {"base": 5}}, "0x", "0x", got, got > est * 1.2 * fee / 1e18 * npx, "", 5.0,
                      int(est * 1.2), fee, tip, 2 * 10 ** 9, (fee, tip), base * 9 // 8 + tip, npx, bal, 0.95, est)


def test_best_share_maximises_expected_value(m):
    for got in (1.0, 4.9, 5.0, 19.0, 20.0, 300.0):
        win = next(w for lo, w in m.BID_WIN if got >= lo)
        f = m.best_share(got, 0.1)
        ev = lambda x: win[x] * (got - x * got) - (1 - win[x]) * x * got      # noqa: E731
        assert f <= 0.1 and all(ev(f) >= ev(x) - 1e-9 for x in win if x <= 0.1)
    assert m.best_share(10.0, 0.1) == 0.0 and m.best_share(25.0, 0.1) == 0.1
    assert m.best_share(25.0, 0.0) == 0.0


def test_split_counts_the_gas_it_expects_to_use(m):
    """実際に使う見込みのガス代の 1.2 倍の受け取りなら送る。払う上限 × その量は、受け取りを超えない。"""
    used = 1_000_000 * 10 ** 7 * 1.125 / 1e18 * 1500 + 1_000_000 * 10 ** 6 / 1e18 * 1500
    why, fee, tip, big = plan(m, SPLIT, used / 0.95 / 0.99 * 1.01)
    assert why is None and not big and 1_000_000 * fee / 1e18 * 1500 < used * 1.08
    assert plan(m, SPLIT, used * 0.99)[0]                                   # 期待純利益がマイナスなら送らない
    assert plan(m, EARLY, used / 0.95 / 0.99 * 1.01)[0]                      # ほかの単位は今までどおり


def test_grace_is_10ms():
    for u, k in (("fb_liq_moonwell_base", "BIG_GRACE"), (SPLIT, "BIG_GRACE"), (EARLY, "GRACE")):
        assert f"\n{k} = 0.01 " in (ROOT / "bots" / u / "unit.py").read_text(encoding="utf-8")

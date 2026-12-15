import copy
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from quantdesk.adapters.base import ExchangeAdapter, OrderIntent
from quantdesk.config import load_config, only_bots
from quantdesk.data.synthetic import generate
from quantdesk.data.validate import validate_bars
from quantdesk.engine import Engine
from quantdesk.features import resample_closed
from quantdesk.ladder import Ladder
from quantdesk.risk import RiskManager
from quantdesk.strategies import REGISTRY

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def cfg():
    c = load_config(ROOT / "config/desk.yaml")
    c["desk"]["event_calendar"] = None
    return c


def flat_bars(n=600, px=100.0, start="2026-01-01"):
    idx = pd.date_range(start, periods=n, freq="1min", tz="UTC")
    df = pd.DataFrame({"open": px, "high": px * 1.0001, "low": px * 0.9999, "close": px, "volume": 1.0,
                       "bid": px * 0.99995, "ask": px * 1.00005}, index=idx)
    return df


def test_validation_quarantines_and_dedupes():
    df = flat_bars(10)
    df.iloc[3, df.columns.get_loc("bid")] = 101  # crossed book
    df = pd.concat([df, df.iloc[[5]]])            # duplicate
    clean, rejected, rep = validate_bars(df, "X")
    assert rep["duplicates"] == 1
    assert rep["quarantined"] == 1
    assert "crossed_book" in rep["quarantine_reasons"]
    assert len(clean) == 9


def test_resample_drops_partial_bar():
    df = flat_bars(37)  # 2 full 15m bars + 7 minutes
    r = resample_closed(df, "15min")
    assert len(r) == 2
    assert r.index[-1] == df.index[0] + pd.Timedelta("30min")  # index = close time


def _one_trade(cfg, df):
    c = only_bots(copy.deepcopy(cfg), ["range_trap"])
    c["instruments"]["BTC-SPOT"]["min_notional"] = 0
    c["regime"]["switchboard"]["stale"]["range_trap"] = "ON"  # 平坦データは相場判定不能なので強制ON
    c["regime"]["switchboard"]["balanced"]["range_trap"] = "ON"
    ts = df.index[1200] + pd.Timedelta("1min")
    sig = pd.DataFrame({"side": [1], "entry_ref": [100.0], "stop": [99.0], "target": [np.nan],
                        "risk_per_unit": [1.0], "legs": [(("BTC-SPOT", 1, 1.0),)], "expire_bars": [100],
                        "limit": [False]}, index=pd.DatetimeIndex([ts]))
    res = Engine(c, {"BTC-SPOT": df}, bots=["range_trap"], signal_override={"range_trap": sig},
                 enforce_stops=False).run()
    assert len(res.episodes) == 1
    return res.episodes.iloc[0]


def test_stop_wick_loses_about_one_R(cfg):
    df = flat_bars(2000)
    df.iloc[1500, df.columns.get_loc("low")] = 98.9   # ヒゲで逆指値に触れる
    e = _one_trade(cfg, df)
    assert e["exit_reason"] == "stop"
    assert -1.1 < e["R"] < -0.9
    assert e["loss_class"] == "A"


def test_stop_gap_is_execution_incident(cfg):
    df = flat_bars(2000)
    df.loc[df.index[1500]:, ["open", "high", "low", "close", "bid", "ask"]] *= 0.98  # 窓開けで逆指値を飛び越す
    e = _one_trade(cfg, df)
    assert e["exit_reason"] == "stop"
    assert e["R"] < -1.5
    assert e["loss_class"] == "B"


def test_heat_cap_rejects(cfg):
    rm = RiskManager(cfg, ["a"])
    why = rm.check(pd.Timestamp("2026-01-01", tz="UTC"), "a", [("X", 1)], risk=50, equity=10000,
                   reserved_total=260, reserved_by_symdir={}, open_count=0, max_positions=2)
    assert why == "heat_cap"


def test_desk_stop_halts(cfg):
    rm = RiskManager(cfg, ["a"])
    t = pd.Timestamp("2026-01-01", tz="UTC")
    rm.on_mark(t, 10000, {"a": 0})
    ev = rm.on_mark(t + pd.Timedelta("1h"), 8900, {"a": 0})
    assert ("desk", "desk_stop") in ev and rm.halted


def test_no_lookahead_all_strategies(cfg):
    data = generate(days=40, seed=3)
    for name, cls in REGISTRY.items():
        c = copy.deepcopy(cfg)
        c["strategies"]["pair_spread"]["train_bars"] = 300
        st = cls(c["strategies"][name], c)
        sig, _ = st.compute(data)
        for ts in sig.index[:: max(1, len(sig) // 5)][:5]:
            s2, _ = st.compute({k: v[v.index < ts] for k, v in data.items()})
            assert ts in s2.index, (name, ts)
            assert np.isclose(s2.at[ts, "risk_per_unit"], sig.at[ts, "risk_per_unit"])


def test_ladder_requires_approval_and_gates(cfg, tmp_path):
    lad = Ladder(cfg, tmp_path / "l.json", tmp_path / "research")
    with pytest.raises(PermissionError):
        lad.promote("pair_spread", "", 100)
    with pytest.raises(PermissionError):
        lad.promote("pair_spread", "owner", 100)  # gates file missing
    (tmp_path / "research").mkdir()
    (tmp_path / "research" / "pair_spread_gates.json").write_text('{"passed": true}')
    assert lad.promote("pair_spread", "owner", 0) == "paper"
    with pytest.raises(PermissionError):
        lad.promote("pair_spread", "owner", 10)  # < 30 episodes
    assert lad.promote("pair_spread", "owner", 30) == "pilot"
    assert lad.rollback("pair_spread", "drift") == "paper"


class FakeAdapter(ExchangeAdapter):
    def __init__(self):
        super().__init__("TEST", trading=True)
        self.orders = {}

    def fetch_bars(self, symbol, since):
        return pd.DataFrame()

    def submit(self, order):
        self.orders[order.client_order_id] = {"id": order.client_order_id}
        return self.orders[order.client_order_id]

    def query(self, cid, symbol):
        return self.orders.get(cid)

    def cancel(self, cid, symbol):
        self.orders.pop(cid, None)


def test_idempotent_submit():
    a = FakeAdapter()
    o = OrderIntent("bot-1", "BTC/USDT", 0.01, "market")
    a.submit_idempotent(o)
    a.submit_idempotent(o)
    assert len(a.orders) == 1
    ro = FakeAdapter()
    ro.trading = False
    with pytest.raises(PermissionError):
        ro.submit_idempotent(o)




def test_runner_sums_verified_and_fail_kinds():
    """12-16：sim_positive_step は totals.positive_verified、fail_kind は totals.fail_by_kind に足す。"""
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("rn", Path(__file__).resolve().parents[1] / "runner" / "runner.py")
    rn = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rn)
    sb = {"totals": {}, "latest": {}}
    for _ in range(2):
        rn.merge(sb, {"opportunities": 1, "positive": 1, "sim_positive_step": 1, "fail_kind": {"sim_revert_swap": 2}, "x": 5})
    assert sb["totals"] == {"opportunities": 2, "positive": 2, "positive_verified": 2, "fail_by_kind": {"sim_revert_swap": 4}}
    assert sb["latest"] == {"x": 5}

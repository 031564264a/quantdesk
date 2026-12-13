from __future__ import annotations

import numpy as np
import pandas as pd

from ..features import resample_closed
from .base import Strategy


class RangeTrap(Strategy):
    """Bot 1: 直前N本のレンジを固定し、下抜けスイープ後にレンジ内へ戻ったら逆張り。"""

    name = "range_trap"

    def required(self):
        return {self.cfg["symbol"]: ["close", "bid", "ask"]}

    def compute(self, data):
        c = self.cfg
        sym = c["symbol"]
        f = resample_closed(data[sym], c["frame"])
        n = int(c["range_bars"])
        hh = f["high"].rolling(n).max().shift(1)
        ll = f["low"].rolling(n).min().shift(1)
        mid = (hh + ll) / 2
        spread_ok = f["spread_bps"] <= c["max_spread_bps"]
        tick = self.tick(sym)

        long_ = (f["low"] < ll) & (f["close"] > ll) & (f["close"] < mid) & spread_ok
        rows = []
        for ts in f.index[long_.fillna(False).to_numpy()]:
            px, stop = f.at[ts, "close"], f.at[ts, "low"] - tick
            rows.append((ts, 1, px, stop, mid[ts], px - stop))
        if c.get("allow_short"):
            short = (f["high"] > hh) & (f["close"] < hh) & (f["close"] > mid) & spread_ok
            for ts in f.index[short.fillna(False).to_numpy()]:
                px, stop = f.at[ts, "close"], f.at[ts, "high"] + tick
                rows.append((ts, -1, px, stop, mid[ts], stop - px))
        sig = pd.DataFrame(rows, columns=["ts", "side", "entry_ref", "stop", "target", "risk_per_unit"])
        sig = sig.set_index("ts").sort_index()
        sig = sig[~sig.index.duplicated()]
        sig["legs"] = [((sym, 1, 1.0),)] * len(sig)
        sig["expire_bars"] = int(c["exit_after_bars"])
        sig["limit"] = c.get("entry", "market") == "limit"
        exits = pd.DataFrame({"exit_long": False, "exit_short": False}, index=f.index)
        return sig, exits

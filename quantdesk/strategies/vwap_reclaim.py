from __future__ import annotations

import pandas as pd

from ..features import resample_closed, with_vwap
from .base import Strategy


class VWAPReclaim(Strategy):
    """Bot 2: VWAP 下で2本確定 → 買い越しを伴って上で確定したら順張り。"""

    name = "vwap_reclaim"

    def required(self):
        return {self.cfg["symbol"]: ["close", "volume", "buy_vol", "sell_vol"]}

    def compute(self, data):
        c = self.cfg
        sym = c["symbol"]
        f = resample_closed(with_vwap(data[sym]), c["frame"])
        v, cl = f["vwap"], f["close"]
        signed = f["buy_vol"] - f["sell_vol"]
        below2 = (cl.shift(1) < v.shift(1)) & (cl.shift(2) < v.shift(2))
        same_day = f.index.floor("1D") == (f.index - self.frame * 3).floor("1D")
        cond = below2 & (cl > v) & (signed > 0) & same_day
        seq_low = f["low"].rolling(3).min()
        tick = self.tick(sym)
        idx = f.index[cond.fillna(False).to_numpy()]
        stop = seq_low[idx] - tick
        entry = cl[idx]
        r = entry - stop
        sig = pd.DataFrame({
            "side": 1, "entry_ref": entry, "stop": stop,
            "target": entry + float(c["target_r"]) * r, "risk_per_unit": r,
        }, index=idx)
        sig = sig[sig["risk_per_unit"] > 0]
        sig["legs"] = [((sym, 1, 1.0),)] * len(sig)
        sig["expire_bars"] = int(c["exit_after_bars"])
        sig["limit"] = False
        exits = pd.DataFrame({"exit_long": (cl < v).fillna(False), "exit_short": False}, index=f.index)
        return sig, exits

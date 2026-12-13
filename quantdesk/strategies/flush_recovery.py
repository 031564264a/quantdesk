from __future__ import annotations

import numpy as np
import pandas as pd

from ..features import resample_closed
from .base import Strategy


class FlushRecovery(Strategy):
    """Bot 5: 清算スパイク → 清算前安値を回復 & 板が戻ったら買い。"""

    name = "flush_recovery"

    def required(self):
        return {self.cfg["symbol"]: ["close", "liq_vol", "depth"]}

    def compute(self, data):
        c = self.cfg
        sym = c["symbol"]
        f = resample_closed(data[sym], c["frame"])
        liq = f["liq_vol"]
        thr = liq.rolling(int(c["liq_window"]), min_periods=int(c["liq_window"]) // 2).quantile(float(c["liq_pct"])).shift(1)
        spike = ((liq > thr) & (f["close"] < f["open"])).fillna(False).to_numpy()
        lo, hi, cl, dp = (f[k].to_numpy() for k in ("low", "high", "close", "depth"))
        pre, win = int(c["pre_window"]), int(c["reclaim_window"])
        tick, tr = self.tick(sym), float(c["target_r"])
        rows = []
        i, n = pre, len(f)
        while i < n:
            if not spike[i]:
                i += 1
                continue
            pre_low = lo[i - pre:i].min()
            pre_mid = (hi[i - pre:i].max() + pre_low) / 2
            depth_ref = float(c["depth_ratio"]) * np.nanmedian(dp[i - pre:i])
            flush_low = lo[i]
            fired = False
            for j in range(i + 1, min(n, i + 1 + win)):
                flush_low = min(flush_low, lo[j])
                if cl[j] > pre_low and dp[j] >= depth_ref:
                    entry, stop = cl[j], flush_low - tick
                    r = entry - stop
                    target = min(pre_mid, entry + tr * r)
                    if r > 0 and target > entry:
                        rows.append((f.index[j], 1, entry, stop, target, r))
                    i = j + 1
                    fired = True
                    break
            if not fired:
                i += win + 1
        sig = pd.DataFrame(rows, columns=["ts", "side", "entry_ref", "stop", "target", "risk_per_unit"]).set_index("ts")
        sig["legs"] = [((sym, 1, 1.0),)] * len(sig)
        sig["expire_bars"] = int(c["exit_after_bars"])
        sig["limit"] = False
        exits = pd.DataFrame({"exit_long": False, "exit_short": False}, index=f.index)
        return sig, exits

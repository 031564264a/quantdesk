from __future__ import annotations

import pandas as pd

from ..features import resample_closed
from .base import Strategy


class BasisClip(Strategy):
    """Bot 3: 現物買い・先物売りのベーシス収束。2本足の損失上限はエンジン側で監視。"""

    name = "basis_clip"
    paired = True

    def required(self):
        return {
            self.cfg["spot"]: ["close", "bid", "ask"],
            self.cfg["perp"]: ["close", "bid", "ask", "funding_rate"],
        }

    def compute(self, data):
        c, fc = self.cfg, self.full_cfg
        s_sym, p_sym = c["spot"], c["perp"]
        S = resample_closed(data[s_sym], c["frame"])
        P = resample_closed(data[p_sym], c["frame"])
        idx = S.index.intersection(P.index)
        S, P = S.loc[idx], P.loc[idx]
        basis = P["close"] / S["close"] - 1

        ins, ex = fc["instruments"], fc["execution"]
        fee = 2 * (ins[s_sym]["taker_bps"] + ins[p_sym]["taker_bps"]) / 1e4
        slip = 4 * (ex["slippage_bps"] + ex["latency_bps"]) / 1e4
        spr = (S["spread_bps"] + P["spread_bps"]) / 1e4
        hurdle = fee + slip + spr  # 判断は基準コストで（ストレス時も同じシグナル）

        depth_ok = pd.Series(True, index=idx)
        if c.get("min_depth", 0) > 0 and "depth" in S and "depth" in P:
            depth_ok = (S["depth"] >= c["min_depth"]) & (P["depth"] >= c["min_depth"])

        fund = data[p_sym]["funding_rate"].dropna()
        fund.index = fund.index + pd.Timedelta("1min")
        last_fund = fund.reindex(idx, method="ffill")

        enter = (basis > hurdle * float(c["entry_mult"])) & (basis.shift(1) <= hurdle.shift(1) * float(c["entry_mult"]))
        enter &= depth_ok & (last_fund.fillna(0) >= 0)
        ids = idx[enter.fillna(False).to_numpy()]
        sp = S["close"][ids]
        b = basis[ids]
        sig = pd.DataFrame({
            "side": 1, "entry_ref": sp, "stop": float("nan"), "target": float("nan"),
            # 乖離が stop_widen 倍に広がったときの1単位あたり損失
            "risk_per_unit": sp * b * (float(c["stop_widen"]) - 1) + sp * hurdle[ids],
        }, index=ids)
        sig["legs"] = [((s_sym, 1, 1.0), (p_sym, -1, 1.0))] * len(sig)
        sig["expire_bars"] = int(c["max_hold_bars"])
        sig["limit"] = False
        exit_ = (basis < float(c["exit_band"])) | (last_fund < 0)
        exits = pd.DataFrame({"exit_long": exit_.fillna(False), "exit_short": False}, index=idx)
        return sig, exits

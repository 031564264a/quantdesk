from __future__ import annotations

import numpy as np
import pandas as pd

from ..features import resample_closed
from .base import Strategy


class PairSpread(Strategy):
    """Bot 4: 学習期間でヘッジ比率・残差の平均/標準偏差を凍結し、zスコアで平均回帰。"""

    name = "pair_spread"
    paired = True

    def __init__(self, cfg, full_cfg):
        super().__init__(cfg, full_cfg)
        self.params: dict | None = None
        self.fit_end: pd.Timestamp | None = None

    def required(self):
        return {self.cfg["a"]: ["close"], self.cfg["b"]: ["close"]}

    def _frames(self, data):
        A = resample_closed(data[self.cfg["a"]], self.cfg["frame"])["close"]
        B = resample_closed(data[self.cfg["b"]], self.cfg["frame"])["close"]
        idx = A.index.intersection(B.index)
        return np.log(A.loc[idx]), np.log(B.loc[idx])

    @staticmethod
    def _ols(la, lb):
        beta, alpha = np.polyfit(lb.to_numpy(), la.to_numpy(), 1)
        resid = la - alpha - beta * lb
        return {"alpha": float(alpha), "beta": float(beta), "mu": float(resid.mean()), "sd": float(resid.std())}

    def fit(self, data):
        la, lb = self._frames(data)
        self.params = self._ols(la, lb)
        self.fit_end = la.index[-1]

    def compute(self, data):
        c = self.cfg
        la, lb = self._frames(data)
        if self.params is None:
            n = int(c["train_bars"])
            if len(la) <= n:
                return _empty(la.index)
            p = self._ols(la.iloc[:n], lb.iloc[:n])
            start = la.index[n - 1]
        else:
            p, start = self.params, self.fit_end
        resid = la - p["alpha"] - p["beta"] * lb
        z = (resid - p["mu"]) / p["sd"]

        # β の不安定化チェック（直近30日のローリングβ）
        w = 24 * 30
        cov = la.diff().rolling(w).cov(lb.diff())
        var = lb.diff().rolling(w).var()
        beta_roll = cov / var
        stable = ((beta_roll - p["beta"]).abs() / abs(p["beta"]) <= float(c["beta_drift_max"])) | beta_roll.isna()

        ze, zx, zs = float(c["z_entry"]), float(c["z_exit"]), float(c["z_stop"])
        after = z.index > start
        up = (z > ze) & (z.shift(1) <= ze) & (z < zs)
        dn = (z < -ze) & (z.shift(1) >= -ze) & (z > -zs)
        A = np.exp(la)
        B = np.exp(lb)
        rows = []
        for mask, side in ((up, -1), (dn, 1)):
            for ts in z.index[(mask & after & stable).fillna(False).to_numpy()]:
                pa, pb = A[ts], B[ts]
                w_b = p["beta"] * pa / pb  # B数量 = A数量 × β × PA/PB（ドル中立に近いヘッジ）
                rpu = (zs - ze) * p["sd"] * pa
                rows.append((ts, side, pa, rpu, ((c["a"], 1, 1.0), (c["b"], -1, w_b))))
        sig = pd.DataFrame(rows, columns=["ts", "side", "entry_ref", "risk_per_unit", "legs"]).set_index("ts").sort_index()
        sig["stop"] = np.nan
        sig["target"] = np.nan
        sig["expire_bars"] = int(c["exit_after_bars"])
        sig["limit"] = False
        ex = ((z.abs() < zx) | (z.abs() > zs)).fillna(False)
        exits = pd.DataFrame({"exit_long": ex, "exit_short": ex}, index=z.index)
        return sig, exits


def _empty(idx):
    from .base import empty_signals
    return empty_signals(), pd.DataFrame({"exit_long": False, "exit_short": False}, index=idx)

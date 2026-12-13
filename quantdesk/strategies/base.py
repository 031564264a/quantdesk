from __future__ import annotations

import pandas as pd

from ..data.schema import has_col

SIGNAL_COLS = ["side", "entry_ref", "stop", "target", "risk_per_unit", "legs", "expire_bars", "limit"]


class Strategy:
    """戦略はベクトル化された純関数 compute(data) -> (signals, exits) を持つ。
    - signals: index=判断時刻, 列=SIGNAL_COLS。legs = ((symbol, 方向係数, 数量比), ...)
    - exits:   index=戦略足の判断時刻, 列=exit_long / exit_short (bool)
    同じ compute をリプレイとライブの両方が使う（プロンプト第4節）。"""

    name: str = "base"
    paired: bool = False

    def __init__(self, cfg: dict, full_cfg: dict):
        self.cfg = cfg
        self.full_cfg = full_cfg
        self.frame = pd.Timedelta(cfg["frame"])

    # --- データ要件
    def required(self) -> dict[str, list[str]]:
        raise NotImplementedError

    def symbols(self) -> list[str]:
        return list(self.required().keys())

    def coverage(self, data: dict[str, pd.DataFrame]) -> list[str]:
        missing = []
        for sym, cols in self.required().items():
            if sym not in data:
                missing.append(f"{sym}:*")
                continue
            for c in cols:
                if not has_col(data[sym], c):
                    missing.append(f"{sym}:{c}")
        return missing

    def tick(self, sym: str) -> float:
        return float(self.full_cfg["instruments"][sym]["tick"])

    def fit(self, data: dict[str, pd.DataFrame]) -> None:
        """学習期間で固定するパラメータ（ヘッジ比率など）。既定は何もしない。"""

    def compute(self, data: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
        raise NotImplementedError


def empty_signals() -> pd.DataFrame:
    return pd.DataFrame(columns=SIGNAL_COLS, index=pd.DatetimeIndex([], tz="UTC"))

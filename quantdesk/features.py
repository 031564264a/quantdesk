"""特徴量と相場判定。すべて「確定した足」だけを使う（未来データ禁止）。
1分足 index = バー開始時刻。リサンプル後の index = バー終了時刻（=判断時刻）。"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data.schema import AGG

ONE_MIN = pd.Timedelta("1min")


def with_vwap(df: pd.DataFrame) -> pd.DataFrame:
    """UTC 00:00 リセットの VWAP を1分足に付与。"""
    tp = (df["high"] + df["low"] + df["close"]) / 3
    day = df.index.floor("1D")
    pv = (tp * df["volume"]).groupby(day).cumsum()
    v = df["volume"].groupby(day).cumsum()
    out = df.copy()
    out["vwap"] = pv / v.replace(0, np.nan)
    return out


def resample_closed(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    """確定足のみ返す。index は足の終了時刻。"""
    freq = pd.Timedelta(rule)
    if freq == ONE_MIN:
        out = df.copy()
        out.index = out.index + ONE_MIN
    else:
        agg = {c: AGG[c] for c in df.columns if c in AGG}
        out = df.resample(rule, label="left", closed="left").agg(agg).dropna(subset=["close"])
        last_close = df.index[-1] + ONE_MIN
        out = out[out.index + freq <= last_close]
        out.index = out.index + freq
    if "bid" in out and "ask" in out:
        mid = (out["bid"] + out["ask"]) / 2
        out["spread_bps"] = (out["ask"] - out["bid"]) / mid * 1e4
    return out


def efficiency_ratio(close: pd.Series, n: int) -> pd.Series:
    change = (close - close.shift(n)).abs()
    path = close.diff().abs().rolling(n).sum()
    return change / path.replace(0, np.nan)


def regime_series(df1m: pd.DataFrame, cfg: dict) -> pd.Series:
    """1時間足で balanced / directional / dislocated を判定（stale はエンジン側で判定）。
    index = 判定が確定する時刻（時間足の終了時刻）。"""
    rc = cfg["regime"]
    h = resample_closed(df1m, "1h")
    er = efficiency_ratio(h["close"], rc["er_window"])
    state = pd.Series("balanced", index=h.index, dtype=object)
    state[er > rc["er_directional"]] = "directional"
    disloc = pd.Series(False, index=h.index)
    if "spread_bps" in h:
        med = h["spread_bps"].rolling(24 * 7, min_periods=24).median().shift(1)
        disloc |= h["spread_bps"] > rc["dislocated_spread_mult"] * med
    if "liq_vol" in h and h["liq_vol"].notna().any():
        thr = h["liq_vol"].rolling(24 * 7, min_periods=24).quantile(rc["dislocated_liq_pct"]).shift(1)
        disloc |= h["liq_vol"] > thr
    state[disloc] = "dislocated"
    state[er.isna()] = "stale"  # ウォームアップ不足は判定不能
    return state

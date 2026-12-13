from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .schema import ALL_COLS


def save_dataset(data: dict[str, pd.DataFrame], out_dir: str | Path, meta: dict | None = None) -> Path:
    """生データは追記専用の前提で csv.gz に保存し、manifest にハッシュを残す。"""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest = {"symbols": {}, "meta": meta or {}}
    for sym, df in data.items():
        p = out / f"{sym}.csv.gz"
        df.to_csv(p, index_label="ts", float_format="%.10g")
        manifest["symbols"][sym] = {
            "file": p.name,
            "rows": int(len(df)),
            "start": str(df.index.min()),
            "end": str(df.index.max()),
            "columns": list(df.columns),
            "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    return out


def load_dataset(data_dir: str | Path) -> dict[str, pd.DataFrame]:
    d = Path(data_dir)
    manifest = json.loads((d / "manifest.json").read_text())
    out = {}
    for sym, info in manifest["symbols"].items():
        df = pd.read_csv(d / info["file"], index_col="ts")
        df.index = pd.to_datetime(df.index, utc=True)
        out[sym] = df.astype("float64")
    return out


def load_ohlcv_csv(path: str | Path, ts_col: str = "ts") -> pd.DataFrame:
    """汎用CSV（ts, open, high, low, close, volume, [任意列]）を1分足スキーマで読む。"""
    df = pd.read_csv(path)
    ts = df.pop(ts_col)
    if np.issubdtype(ts.dtype, np.number):  # epoch ms
        idx = pd.to_datetime(ts, unit="ms", utc=True)
    else:
        idx = pd.to_datetime(ts, utc=True)
    df.index = idx
    keep = [c for c in df.columns if c in ALL_COLS]
    return df[keep].astype("float64").sort_index()


def load_exness_ticks(path: str | Path, symbol_filter: str | None = None) -> pd.DataFrame:
    """Exness のティックCSV（列: Exness, Symbol, Timestamp, Bid, Ask）を1分足に変換する。
    aggressor 方向・清算・板の厚さは無いので、該当列は作らない（戦略側で未完了扱い）。"""
    df = pd.read_csv(path)
    cols = {c.lower(): c for c in df.columns}
    if symbol_filter and "symbol" in cols:
        df = df[df[cols["symbol"]] == symbol_filter]
    ts = pd.to_datetime(df[cols["timestamp"]], utc=True)
    bid = df[cols["bid"]].astype(float).to_numpy()
    ask = df[cols["ask"]].astype(float).to_numpy()
    t = pd.DataFrame({"bid": bid, "ask": ask, "mid": (bid + ask) / 2}, index=ts).sort_index()
    g = t.resample("1min", label="left", closed="left")
    bars = pd.DataFrame({
        "open": g["mid"].first(), "high": g["mid"].max(), "low": g["mid"].min(),
        "close": g["mid"].last(), "volume": g["mid"].count().astype(float),
        "bid": g["bid"].last(), "ask": g["ask"].last(),
    })
    return bars.dropna(subset=["close"])

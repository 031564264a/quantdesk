"""データ検証（プロンプト第6節）。重複除去・異常値隔離・欠損/カバレッジ記録。"""
from __future__ import annotations

import pandas as pd

from .schema import ALL_COLS


def validate_bars(df: pd.DataFrame, symbol: str) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    report: dict = {"symbol": symbol, "rows_in": int(len(df))}
    df = df.sort_index(kind="stable")

    # 2. 重複: 同一時刻は最後の版を採用し、旧版は revisions として残す
    dup_mask = df.index.duplicated(keep="last")
    revisions = df[dup_mask].copy()
    revisions["reason"] = "superseded_revision"
    df = df[~dup_mask]
    report["duplicates"] = int(dup_mask.sum())

    # 3. 隔離: 板の逆転・あり得ない価格・負のサイズ
    bad = pd.Series(False, index=df.index)
    reasons = pd.Series("", index=df.index, dtype=object)

    def flag(mask, why):
        nonlocal bad
        mask = mask.fillna(False)
        reasons[mask & ~bad] = why
        bad = bad | mask

    flag(df[["open", "high", "low", "close"]].le(0).any(axis=1), "nonpositive_price")
    flag(df["high"] < df["low"], "high_below_low")
    flag((df["close"] > df["high"] * 1.000001) | (df["close"] < df["low"] * 0.999999), "close_outside_range")
    flag(df["volume"] < 0, "negative_volume")
    for c in ("buy_vol", "sell_vol", "depth", "liq_vol"):
        if c in df:
            flag(df[c] < 0, f"negative_{c}")
    if "bid" in df and "ask" in df:
        flag(df["bid"] > df["ask"], "crossed_book")
    quarantine = df[bad].copy()
    quarantine["reason"] = reasons[bad]
    clean = df[~bad]
    report["quarantined"] = int(bad.sum())
    report["quarantine_reasons"] = quarantine["reason"].value_counts().to_dict()

    # 欠損分（ギャップ）
    if len(clean) > 1:
        full = pd.date_range(clean.index[0], clean.index[-1], freq="1min")
        report["missing_minutes"] = int(len(full) - len(clean))
    else:
        report["missing_minutes"] = 0

    # 6. カバレッジ
    # funding は決済時刻だけ値が入る疎な列なので「存在するか」で評価
    report["coverage"] = {
        c: (1.0 if c == "funding_rate" and c in clean and clean[c].notna().any()
            else round(float(clean[c].notna().mean()), 4) if c in clean else 0.0)
        for c in ALL_COLS
    }
    report["rows_out"] = int(len(clean))
    rejected = pd.concat([revisions, quarantine]).sort_index()
    return clean, rejected, report


def validate_dataset(data: dict[str, pd.DataFrame]):
    clean, rejected, reports = {}, {}, []
    for sym, df in data.items():
        c, r, rep = validate_bars(df, sym)
        clean[sym], rejected[sym] = c, r
        reports.append(rep)
    return clean, rejected, reports


def coverage_markdown(reports: list[dict]) -> str:
    cols = ["buy_vol", "bid", "depth", "liq_vol", "funding_rate"]
    lines = ["| symbol | rows | dup | quarantined | missing min | " + " | ".join(cols) + " |",
             "|---|---|---|---|---|" + "---|" * len(cols)]
    for r in reports:
        cov = " | ".join(f"{r['coverage'].get(c, 0):.0%}" for c in cols)
        lines.append(f"| {r['symbol']} | {r['rows_out']} | {r['duplicates']} | {r['quarantined']} | {r['missing_minutes']} | {cov} |")
    return "\n".join(lines)

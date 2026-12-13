"""1分足バーの共通スキーマ。index = バー開始時刻 (UTC)。"""

BASE_COLS = ["open", "high", "low", "close", "volume"]
OPTIONAL_COLS = [
    "buy_vol",       # aggressor 買い出来高（VWAP Reclaim に必須）
    "sell_vol",      # aggressor 売り出来高
    "bid", "ask",    # バー終了時点の最良気配
    "depth",         # 表示板の厚さ（数量）
    "liq_vol",       # 清算出来高（Flush Recovery に必須）
    "funding_rate",  # 決済時刻の分だけ値が入る。それ以外は NaN
]
ALL_COLS = BASE_COLS + OPTIONAL_COLS

AGG = {
    "open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum",
    "buy_vol": "sum", "sell_vol": "sum", "bid": "last", "ask": "last",
    "depth": "last", "liq_vol": "sum", "funding_rate": "last", "vwap": "last",
}


def has_col(df, col: str) -> bool:
    return col in df.columns and df[col].notna().any()

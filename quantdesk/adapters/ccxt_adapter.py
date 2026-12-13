"""ccxt を使った実取引所アダプタ（任意依存）。pip install ccxt が必要。
注意: このファイルはネットワーク無しの環境で書かれており、実取引所での動作は未検証。
必ず testnet / demo 口座で確認してから使うこと。"""
from __future__ import annotations

import pandas as pd

from .base import ExchangeAdapter, OrderIntent


class CCXTAdapter(ExchangeAdapter):
    def __init__(self, exchange_id: str, key_alias: str, trading: bool = False, testnet: bool = True):
        super().__init__(key_alias, trading)
        import ccxt  # noqa: lazy import

        params = {"enableRateLimit": True}
        if trading:
            params["apiKey"] = self.secret(f"{key_alias}_KEY")
            params["secret"] = self.secret(f"{key_alias}_SECRET")
        self.ex = getattr(ccxt, exchange_id)(params)
        if testnet and hasattr(self.ex, "set_sandbox_mode"):
            self.ex.set_sandbox_mode(True)

    def fetch_bars(self, symbol, since):
        rows = self.ex.fetch_ohlcv(symbol, timeframe="1m", since=int(since.timestamp() * 1000), limit=1000)
        df = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume"])
        df.index = pd.to_datetime(df.pop("ts"), unit="ms", utc=True)
        ob = self.ex.fetch_order_book(symbol, limit=5)
        if ob["bids"] and ob["asks"]:
            df.loc[df.index[-1], "bid"] = ob["bids"][0][0]
            df.loc[df.index[-1], "ask"] = ob["asks"][0][0]
        return df

    def submit(self, order: OrderIntent):
        side = "buy" if order.qty > 0 else "sell"
        params = {"clientOrderId": order.client_order_id}
        if order.reduce_only:
            params["reduceOnly"] = True
        return self.ex.create_order(order.symbol, order.order_type, side, abs(order.qty), order.price, params)

    def query(self, client_order_id, symbol):
        try:
            return self.ex.fetch_order(None, symbol, {"clientOrderId": client_order_id})
        except Exception:
            return None

    def cancel(self, client_order_id, symbol):
        self.ex.cancel_order(None, symbol, {"clientOrderId": client_order_id})

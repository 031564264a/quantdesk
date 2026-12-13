"""取引所アダプタの共通インターフェース（プロンプト第4節 Credential boundaries）。
- 研究用キー（read-only）と執行用キー（trade, 出金無効）を分ける
- 鍵は .env / OS のシークレットストアから読む。ログには鍵エイリアスだけ出す
- 送信は client_order_id で冪等。不確実な送信は既存IDを照会してから再送"""
from __future__ import annotations

import os
from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd


@dataclass
class OrderIntent:
    client_order_id: str
    symbol: str
    qty: float            # 符号付き
    order_type: str       # market | limit | stop
    price: float | None = None
    reduce_only: bool = False


class ExchangeAdapter(ABC):
    def __init__(self, key_alias: str, trading: bool = False):
        self.key_alias = key_alias
        self.trading = trading

    @staticmethod
    def secret(name: str) -> str:
        v = os.environ.get(name)
        if not v:
            raise RuntimeError(f"secret {name} is not set (load it from .env or your secret store)")
        return v

    @abstractmethod
    def fetch_bars(self, symbol: str, since: pd.Timestamp) -> pd.DataFrame: ...

    @abstractmethod
    def submit(self, order: OrderIntent) -> dict: ...

    @abstractmethod
    def query(self, client_order_id: str, symbol: str) -> dict | None: ...

    @abstractmethod
    def cancel(self, client_order_id: str, symbol: str) -> None: ...

    def submit_idempotent(self, order: OrderIntent) -> dict:
        if not self.trading:
            raise PermissionError(f"adapter {self.key_alias} is read-only")
        existing = self.query(order.client_order_id, order.symbol)
        if existing:
            return existing
        return self.submit(order)

"""ペーパー約定モデル。リプレイとペーパー運用で共通。
- 成行: 次の1分足の始値 ± (半スプレッド + スリッページ + 遅延) × cost_mult
- 逆指値: 足内でヒットしたら逆指値価格（ギャップ時は始値）から不利側へ
- 指値: 足内で価格が到達したら指値（メイカー手数料）"""
from __future__ import annotations

import numpy as np


class PaperBroker:
    def __init__(self, cfg: dict, arrays: dict, cost_mult: float = 1.0):
        ex = cfg["execution"]
        self.ins = cfg["instruments"]
        self.slip_bps = ex["slippage_bps"] + ex["latency_bps"]
        self.default_spread_bps = ex["default_spread_bps"]
        self.cm = cost_mult
        self.a = arrays  # sym -> dict of numpy arrays (open/high/low/close/bid/ask/...)

    def half_spread(self, sym: str, i: int, ref: float) -> float:
        a = self.a[sym]
        j = i - 1 if i > 0 else i
        b, k = a["bid"][j], a["ask"][j]
        if np.isfinite(b) and np.isfinite(k) and k >= b:
            return (k - b) / 2
        return ref * self.default_spread_bps / 2e4

    def modeled_cost_bps(self, sym: str, i: int, ref: float) -> float:
        return (self.half_spread(sym, i, ref) / ref * 1e4 + self.slip_bps) * self.cm

    def _adverse(self, sym, i, ref, qty):
        side = 1 if qty > 0 else -1
        return ref + side * (self.half_spread(sym, i, ref) + ref * self.slip_bps / 1e4) * self.cm

    def fee(self, sym: str, qty: float, px: float, maker: bool = False) -> float:
        bps = self.ins[sym]["maker_bps" if maker else "taker_bps"]
        return abs(qty) * px * bps / 1e4 * self.cm

    def market(self, sym: str, qty: float, i: int) -> tuple[float, float]:
        px = self._adverse(sym, i, self.a[sym]["open"][i], qty)
        return px, self.fee(sym, qty, px)

    def stop(self, sym: str, qty: float, stop_px: float, i: int) -> tuple[float, float]:
        """qty は決済方向の数量（ロング決済なら負）。"""
        o = self.a[sym]["open"][i]
        ref = min(o, stop_px) if qty < 0 else max(o, stop_px)
        px = self._adverse(sym, i, ref, qty)
        return px, self.fee(sym, qty, px)

    def limit(self, sym: str, qty: float, limit_px: float, i: int) -> tuple[float, float] | None:
        a = self.a[sym]
        if qty > 0 and a["low"][i] <= limit_px:
            px = min(a["open"][i], limit_px)
        elif qty < 0 and a["high"][i] >= limit_px:
            px = max(a["open"][i], limit_px)
        else:
            return None
        return px, self.fee(sym, qty, px, maker=True)

    def at_close(self, sym: str, qty: float, i: int) -> tuple[float, float]:
        px = self._adverse(sym, i, self.a[sym]["close"][i], qty)
        return px, self.fee(sym, qty, px)

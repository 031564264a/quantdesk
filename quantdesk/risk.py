"""ポートフォリオ・リスクエンベロープ（プロンプト第8節）。送信前に予約し、上限で拒否する。"""
from __future__ import annotations

from collections import defaultdict

import pandas as pd


class RiskManager:
    def __init__(self, cfg: dict, bots: list[str], enforce_stops: bool = True):
        """enforce_stops=False は研究用：日次/スリーブ/デスクのストップを記録だけして止めない。"""
        self.cfg = cfg
        self.enforce = enforce_stops
        r = cfg["risk"]
        self.heat_cap = r["heat_cap"]
        self.symbol_cap = r["symbol_risk_cap"]
        self.daily_stop = r["daily_stop"]
        self.sleeve_stop = r["sleeve_stop"]
        self.desk_stop = r["desk_stop"]
        self.max_lev = r["max_leverage"]
        self.alloc = r["sleeve_alloc"]
        self.initial = float(cfg["desk"]["initial_equity"])
        self.desk_high = self.initial
        self.day = None
        self.day_start_equity = self.initial
        self.daily_blocked_day = None
        self.halted = False
        self.paused: dict[str, str] = {}
        self.sleeve_pnl = defaultdict(float)     # realized + unrealized per bot (updated by engine)
        self.sleeve_high = defaultdict(float)
        self.freeze_windows = self._load_calendar(cfg)

    @staticmethod
    def _load_calendar(cfg):
        path = cfg["desk"].get("event_calendar")
        if not path:
            return []
        from pathlib import Path
        p = Path(path)
        if not p.is_absolute():
            p = Path(cfg.get("_root", ".")) / p
        if not p.exists():
            return []
        cal = pd.read_csv(p)
        m = pd.Timedelta(minutes=cfg["risk"]["event_freeze_min"])
        ts = pd.to_datetime(cal["ts_utc"], utc=True)
        return [(t - m, t + m, n) for t, n in zip(ts, cal["name"])]

    # --- state updates
    def on_mark(self, ts: pd.Timestamp, equity: float, bot_pnl: dict[str, float]) -> list[tuple[str, str]]:
        events = []
        day = ts.floor("1D")
        if day != self.day:
            self.day, self.day_start_equity = day, equity
        if equity > self.desk_high:
            self.desk_high = equity
        if not self.halted and (self.desk_high - equity) / self.desk_high >= self.desk_stop:
            self.halted = True
            events.append(("desk", "desk_stop"))
        if self.daily_blocked_day != day and (self.day_start_equity - equity) / self.day_start_equity >= self.daily_stop:
            self.daily_blocked_day = day
            events.append(("desk", "daily_stop"))
        sleeve_cap = self.alloc * self.initial
        for bot, pnl in bot_pnl.items():
            self.sleeve_pnl[bot] = pnl
            self.sleeve_high[bot] = max(self.sleeve_high[bot], pnl)
            if bot not in self.paused and (self.sleeve_high[bot] - pnl) / sleeve_cap >= self.sleeve_stop:
                self.paused[bot] = str(ts)
                events.append((bot, "sleeve_stop"))
        return events

    def in_freeze(self, ts) -> str | None:
        for a, b, name in self.freeze_windows:
            if a <= ts <= b:
                return name
        return None

    # --- pre-trade check
    def check(self, ts, bot, legs_risk: list[tuple[str, int]], risk: float, equity: float,
              reserved_total: float, reserved_by_symdir: dict, open_count: int, max_positions: int) -> str | None:
        if self.enforce:
            if self.halted:
                return "desk_halt"
            if self.daily_blocked_day == ts.floor("1D"):
                return "daily_stop"
            if bot in self.paused:
                return "sleeve_paused"
        if self.in_freeze(ts):
            return "event_freeze"
        if open_count >= max_positions:
            return "max_positions"
        if reserved_total + risk > self.heat_cap * equity:
            return "heat_cap"
        for key in legs_risk:
            if reserved_by_symdir.get(key, 0.0) + risk > self.symbol_cap * equity:
                return "symbol_cap"
        return None

    def notional_room(self, equity: float, gross_notional: float, sleeve_notional: float) -> float:
        """新規に使える名目額。レバレッジ上限とスリーブ上限の小さい方（超過分はサイズを縮小）。"""
        desk_room = self.max_lev * equity - gross_notional
        sleeve_room = self.alloc * self.max_lev * equity - sleeve_notional
        return max(0.0, min(desk_room, sleeve_room))

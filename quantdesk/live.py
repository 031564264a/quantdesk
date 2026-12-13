"""ペーパー運用ループ（ライブ価格 × ペーパー約定）と本番ガード。

設計: 生バーを追記専用で保存し、ペーパー開始時刻からエンジンを決定論的にリプレイする。
→ 状態は常にイベントログから再構築できる（再起動に強い。プロンプト第4節）。"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pandas as pd

from .engine import Engine
from .ladder import Ladder
from .ledger import Ledger


def assert_live_allowed(cfg: dict, ladder: Ladder, bot: str) -> None:
    if cfg["desk"]["mode"] != "live":
        raise PermissionError("desk.mode is not 'live'")
    if os.environ.get("QD_LIVE_CONFIRM") != "yes":
        raise PermissionError("set QD_LIVE_CONFIRM=yes to acknowledge live trading")
    if ladder.level(bot) not in ("pilot", "limited", "planned"):
        raise PermissionError(f"{bot} is at ladder level '{ladder.level(bot)}' (needs pilot+ with owner approval)")


def _append_raw(store: Path, sym: str, bars: pd.DataFrame) -> None:
    p = store / f"{sym}.csv"
    bars.to_csv(p, mode="a", header=not p.exists(), index_label="ts")


def _read_raw(store: Path, syms) -> dict[str, pd.DataFrame]:
    out = {}
    for s in syms:
        p = store / f"{s}.csv"
        if p.exists():
            df = pd.read_csv(p, index_col="ts")
            df.index = pd.to_datetime(df.index, utc=True)
            out[s] = df[~df.index.duplicated(keep="last")].sort_index().astype(float)
    return out


def paper_loop(cfg, adapter, symbol_map: dict[str, str], paper_start, state_dir="state",
               cycles: int | None = None, poll_sec: int = 60, ladder: Ladder | None = None):
    """symbol_map: デスク内銘柄名 -> 取引所シンボル (例 {'BTC-SPOT': 'BTC/USDT'})"""
    store = Path(state_dir) / "raw_live"
    store.mkdir(parents=True, exist_ok=True)
    ledger = Ledger(Path(state_dir) / "desk.db")
    paper_start = pd.Timestamp(paper_start)
    warmup = paper_start - pd.Timedelta(days=35)
    k = 0
    while cycles is None or k < cycles:
        for desk_sym, ex_sym in symbol_map.items():
            have = _read_raw(store, [desk_sym]).get(desk_sym)
            since = have.index[-1] if have is not None and len(have) else warmup
            bars = adapter.fetch_bars(ex_sym, since)
            if len(bars):
                _append_raw(store, desk_sym, bars)
        data = _read_raw(store, symbol_map)
        alloc = {b: (ladder.allocation(b) or 1.0) for b in cfg["strategies"]} if ladder else None
        res = Engine(cfg, data, mode="paper", trade_start=paper_start, alloc_mult=alloc).run()
        ledger.con.execute("DROP TABLE IF EXISTS episodes_paper")
        ledger.append_episodes(res.episodes, table="episodes_paper")
        last = res.decisions.tail(5).to_dict("records") if len(res.decisions) else []
        print(f"[{pd.Timestamp.now(tz='UTC'):%H:%M:%S}] paper episodes={len(res.episodes)} last decisions={last}")
        k += 1
        if cycles is None or k < cycles:
            time.sleep(poll_sec)
    return res

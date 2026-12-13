"""台帳（SQLite）とラン出力。エピソード・判断ログ・研究試行を永続化する。"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


def _now():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


class Ledger:
    def __init__(self, path: str | Path = "state/desk.db"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(self.path)
        self.con.execute("""CREATE TABLE IF NOT EXISTS trials(
            day TEXT, bot TEXT, variant TEXT, ts TEXT, ok INTEGER)""")
        self.con.execute("""CREATE TABLE IF NOT EXISTS decisions_live(
            ts TEXT, bot TEXT, action TEXT, reason TEXT, trace_id TEXT, detail TEXT)""")
        self.con.commit()

    # --- 研究の試行回数（第7節 探索予算）
    def trials_today(self, bot: str) -> int:
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        return self.con.execute("SELECT COUNT(*) FROM trials WHERE day=? AND bot=?", (day, bot)).fetchone()[0]

    def register_trial(self, bot: str, variant: dict, ok: bool | None, limit: int) -> None:
        if self.trials_today(bot) >= limit:
            raise RuntimeError(f"search budget exceeded for {bot}: {limit} variants/day")
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        self.con.execute("INSERT INTO trials VALUES (?,?,?,?,?)",
                         (day, bot, json.dumps(variant, sort_keys=True, default=str), _now(), None if ok is None else int(ok)))
        self.con.commit()

    # --- ライブ/ペーパー: 送信前に判断を書き込む
    def log_decision(self, ts, bot, action, reason="", trace_id="", **detail):
        self.con.execute("INSERT INTO decisions_live VALUES (?,?,?,?,?,?)",
                         (str(ts), bot, action, reason, trace_id, json.dumps(detail, default=str)))
        self.con.commit()

    def append_episodes(self, episodes: pd.DataFrame, table: str = "episodes"):
        if len(episodes):
            episodes.astype({c: str for c in episodes.columns if "ts" in c}).to_sql(table, self.con, if_exists="append", index=False)

    def episodes(self, table: str = "episodes_paper", bot: str | None = None) -> pd.DataFrame:
        try:
            df = pd.read_sql(f"SELECT * FROM {table}", self.con)
        except Exception:
            return pd.DataFrame()
        return df[df["bot"] == bot] if bot else df


def write_run(result, out_root: str | Path = "runs", tag: str = "backtest") -> Path:
    run_dir = Path(out_root) / f"{_now()}_{tag}"
    run_dir.mkdir(parents=True, exist_ok=True)
    result.episodes.to_csv(run_dir / "episodes.csv", index=False)
    result.decisions.to_csv(run_dir / "decisions.csv", index=False)
    result.equity.to_csv(run_dir / "equity.csv", index_label="ts")
    (run_dir / "summary.json").write_text(json.dumps(result.summary(), indent=2, default=str, ensure_ascii=False))
    return run_dir

"""運用台帳（SQLite）：bot の状態遷移、損益、コスト、提案、対象の確保、セッション記録。"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

STATES = ["draft", "paper", "live", "stopped"]
SCHEMA = """
CREATE TABLE IF NOT EXISTS bots(name TEXT PRIMARY KEY, author TEXT, state TEXT, manifest TEXT, created TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS transitions(bot TEXT, frm TEXT, too TEXT, by TEXT, decision TEXT, reason TEXT, ts TEXT);
CREATE TABLE IF NOT EXISTS pnl(bot TEXT, usd REAL, note TEXT, ts TEXT);
CREATE TABLE IF NOT EXISTS costs(kind TEXT, role TEXT, usd REAL, note TEXT, ts TEXT);
CREATE TABLE IF NOT EXISTS proposals(id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, title TEXT, body TEXT, by TEXT,
                                     status TEXT, answer TEXT, ts TEXT, answered_ts TEXT);
CREATE TABLE IF NOT EXISTS claims(target TEXT PRIMARY KEY, by TEXT, ts TEXT);
CREATE TABLE IF NOT EXISTS sessions(role TEXT, model TEXT, category TEXT, outcome TEXT, note TEXT, ts TEXT);
"""


def now(dt: datetime | None = None) -> str:
    return (dt or datetime.now(timezone.utc)).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: str | Path = "state/agentdesk.db", clock=None):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(path)
        self.con.executescript(SCHEMA)
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def _ts(self):
        return now(self.clock())

    def q(self, sql, *args):
        return self.con.execute(sql, args).fetchall()

    def x(self, sql, *args):
        cur = self.con.execute(sql, args)
        self.con.commit()
        return cur

    # ---- bots
    def bot(self, name):
        r = self.q("SELECT name, author, state, manifest FROM bots WHERE name=?", name)
        return None if not r else {"name": r[0][0], "author": r[0][1], "state": r[0][2], "manifest": json.loads(r[0][3])}

    def upsert_bot(self, name, author, state, manifest):
        if self.bot(name):
            self.x("UPDATE bots SET manifest=?, updated=? WHERE name=?", json.dumps(manifest), self._ts(), name)
        else:
            self.x("INSERT INTO bots VALUES (?,?,?,?,?,?)", name, author, state, json.dumps(manifest), self._ts(), self._ts())

    def transition(self, name, to, by, decision="", reason=""):
        b = self.bot(name)
        self.x("UPDATE bots SET state=?, updated=? WHERE name=?", to, self._ts(), name)
        self.x("INSERT INTO transitions VALUES (?,?,?,?,?,?,?)", name, b["state"], to, by, decision, reason, self._ts())

    def bots_in(self, state):
        return [self.bot(r[0]) for r in self.q("SELECT name FROM bots WHERE state=?", state)]

    # ---- money
    def add_pnl(self, bot, usd, note=""):
        self.x("INSERT INTO pnl VALUES (?,?,?,?)", bot, usd, note, self._ts())

    def add_cost(self, kind, role, usd, note=""):
        self.x("INSERT INTO costs VALUES (?,?,?,?,?)", kind, role, usd, note, self._ts())

    def since(self, days):
        return now(self.clock() - timedelta(days=days))

    def objective(self, days=7) -> dict:
        s = self.since(days)
        pnl = self.q("SELECT bot, SUM(usd) FROM pnl WHERE ts>=? GROUP BY bot", s)
        costs = dict(self.q("SELECT kind, SUM(usd) FROM costs WHERE ts>=? GROUP BY kind", s))
        gross = sum(v for _, v in pnl)
        J = gross - costs.get("llm", 0.0) - costs.get("infra", 0.0)
        return {"J": J, "bot_pnl": gross, "llm": costs.get("llm", 0.0), "infra": costs.get("infra", 0.0),
                "per_bot": dict(pnl)}

    def today_loss(self):
        day = self.clock().strftime("%Y-%m-%d")
        r = self.q("SELECT SUM(usd) FROM pnl WHERE substr(ts,1,10)=?", day)[0][0]
        return r or 0.0

    # ---- proposals (人の採否は非同期)
    def propose(self, kind, title, body, by):
        return self.x("INSERT INTO proposals(kind,title,body,by,status,ts) VALUES (?,?,?,?, 'pending', ?)",
                      kind, title, body, by, self._ts()).lastrowid

    def answer(self, pid, answer):
        assert answer in ("adopt", "reject", "hold")
        self.x("UPDATE proposals SET status=?, answer=?, answered_ts=? WHERE id=?",
               "closed" if answer != "hold" else "hold", answer, self._ts(), pid)

    def proposals(self, status=None):
        sql = "SELECT id, kind, title, by, status, answer, ts FROM proposals"
        return self.q(sql + (" WHERE status=?" if status else "") + " ORDER BY id", *([status] if status else []))

    # ---- claims (他セッションとの重複防止)
    def claim(self, target, by, hours=24):
        r = self.q("SELECT by, ts FROM claims WHERE target=?", target)
        if r and r[0][0] != by and r[0][1] >= now(self.clock() - timedelta(hours=hours)):
            return False, r[0][0]
        self.x("INSERT OR REPLACE INTO claims VALUES (?,?,?)", target, by, self._ts())
        return True, by

    # ---- sessions (探索の偏りと「調べただけ」の比率)
    def log_session(self, role, model, category, outcome, note=""):
        assert outcome in ("built", "measured_no", "infra_needed", "researched_only")
        self.x("INSERT INTO sessions VALUES (?,?,?,?,?,?)", role, model, category, outcome, note, self._ts())

    def exploration(self, core: list[str], days=7) -> dict:
        rows = self.q("SELECT category, outcome FROM sessions WHERE ts>=? AND role='earner'", self.since(days))
        n = len(rows)
        if not n:
            return {"sessions": 0, "non_core_share": None, "researched_only_share": None}
        return {"sessions": n,
                "non_core_share": sum(1 for c, _ in rows if c not in core) / n,
                "researched_only_share": sum(1 for _, o in rows if o == "researched_only") / n}

"""ペーパー→本番の昇格ラダー（プロンプト第9節）。昇格は必ずオーナー名付きの承認が要る。"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class Ladder:
    def __init__(self, cfg: dict, path: str | Path = "state/ladder.json", research_dir: str | Path = "research"):
        self.cfg = cfg["ladder"]
        self.path = Path(path)
        self.research_dir = Path(research_dir)
        self.state = json.loads(self.path.read_text()) if self.path.exists() else {}

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.state, indent=2, ensure_ascii=False))

    def level(self, bot: str) -> str:
        return self.state.get(bot, {}).get("level", "research")

    def allocation(self, bot: str) -> float:
        return float(self.cfg["allocation"].get(self.level(bot), 0.0))

    def _history(self, bot, event, **kw):
        s = self.state.setdefault(bot, {"level": "research", "history": []})
        s["history"].append({"ts": datetime.now(timezone.utc).isoformat(), "event": event, **kw})

    def promote(self, bot: str, approved_by: str, episodes_in_level: int) -> str:
        if not approved_by:
            raise PermissionError("owner approval (approved_by) is required for every promotion")
        cur = self.level(bot)
        levels = ["research"] + list(self.cfg["levels"])
        if cur == levels[-1]:
            raise ValueError(f"{bot} is already at {cur}")
        nxt = levels[levels.index(cur) + 1]
        if cur == "research":
            gp = self.research_dir / f"{bot}_gates.json"
            if not gp.exists() or not json.loads(gp.read_text()).get("passed"):
                raise PermissionError(f"{bot}: research gates have not all passed ({gp})")
        else:
            need = int(self.cfg["min_episodes"].get(cur, 30))
            if episodes_in_level < need:
                raise PermissionError(f"{bot}: {episodes_in_level}/{need} reconciled episodes at {cur}")
        self.state.setdefault(bot, {"level": cur, "history": []})["level"] = nxt
        self._history(bot, "promote", frm=cur, to=nxt, approved_by=approved_by, episodes=episodes_in_level)
        self._save()
        return nxt

    def rollback(self, bot: str, reason: str) -> str:
        cur = self.level(bot)
        levels = ["research"] + list(self.cfg["levels"])
        prv = levels[max(0, levels.index(cur) - 1)]
        self.state.setdefault(bot, {"level": cur, "history": []})["level"] = prv
        self._history(bot, "rollback", frm=cur, to=prv, reason=reason)
        self._save()
        return prv

    def drift_check(self, recent_R: list[float], tail_R: float = -0.5) -> bool:
        """直近 drift_window 件の平均Rが許容下限を下回れば True（=ロールバック推奨）。"""
        w = int(self.cfg["drift_window"])
        if len(recent_R) < w:
            return False
        tail = recent_R[-w:]
        return sum(tail) / w < tail_R

"""機械の関門：paper 提出時と本番化の直前にコードで検査する（LLMの判断に頼らない）。"""
from __future__ import annotations

import ast
from pathlib import Path

REQUIRED = ["name", "author", "category", "chain", "max_loss_usd", "guarantor", "balance_usd", "expectation", "legal"]
EXPECT_KEYS = ["ev_usd_per_event", "good_signs", "bad_signs", "waiting_for"]
ALLOWED_IMPORT_ROOTS = None  # None = 標準ライブラリ＋サードパーティは可。禁止するのは共有コードだけ


def _imports(py: Path) -> list[str]:
    tree = ast.parse(py.read_text(encoding="utf-8"))
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out += [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            out.append(("." * n.level) + (n.module or ""))
    return out


def check_bot(bot_dir: Path, manifest: dict, cfg: dict, live_balances: float = 0.0, for_live: bool = False,
              today_loss: float = 0.0) -> list[str]:
    lim = cfg["limits"]
    fails = []
    for k in REQUIRED:
        if k not in manifest or manifest[k] in (None, "", []):
            fails.append(f"missing:{k}")
    exp = manifest.get("expectation") or {}
    for k in EXPECT_KEYS:
        if not exp.get(k):
            fails.append(f"missing:expectation.{k}")
    if "/" not in str(manifest.get("author", "")):
        fails.append("author must be role/model")
    ml = float(manifest.get("max_loss_usd") or 0)
    if ml <= 0 or ml > lim["x_bot_usd"]:
        fails.append(f"max_loss_usd {ml} not in (0, {lim['x_bot_usd']}]")
    if manifest.get("guarantor") not in lim["allowed_guarantors"]:
        fails.append(f"guarantor '{manifest.get('guarantor')}' not in {lim['allowed_guarantors']}")
    bal = float(manifest.get("balance_usd") or 0)
    if for_live and live_balances + bal > lim["X_total_usd"]:
        fails.append(f"total live balance {live_balances + bal:.2f} > X {lim['X_total_usd']}")
    if for_live and today_loss <= -lim["n_daily_usd"]:
        fails.append(f"daily loss {today_loss:.2f} reached n; no new live today")

    # 法的・禁止語（manifest とコードの両方）
    text = (str(manifest) + "\n" + "\n".join(p.read_text(encoding="utf-8") for p in bot_dir.glob("**/*.py"))).lower()
    for t in lim["banned_terms"]:
        if t in text:
            fails.append(f"banned term: {t}")

    # 自己完結（共有ライブラリ・他の bot を import しない）
    for py in bot_dir.glob("**/*.py"):
        for imp in _imports(py):
            if imp.startswith("quantdesk") or imp.startswith("bots") or imp.startswith(".."):
                fails.append(f"{py.name}: shared import '{imp}' (bots must be self-contained)")
    if not list(bot_dir.glob("*.py")):
        fails.append("no bot code")
    return fails


def check_judge(bot_author: str, judge: str) -> str | None:
    """作った本人に採点させない：役割も別、モデルも別。"""
    if "/" not in judge:
        return "judge must be role/model"
    br, bm = bot_author.split("/", 1)
    jr, jm = judge.split("/", 1)
    if jr != "paper_judge":
        return "only paper_judge can judge"
    if jm == bm:
        return f"judge model '{jm}' must differ from author model '{bm}'"
    return None

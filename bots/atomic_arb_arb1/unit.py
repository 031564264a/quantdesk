"""atomic_arb_arb1（runner の単位）：同じフォルダの bot.py の tick() を runner の1プロセスの中で呼ぶ。

オーナー方針で基準データとして残す bot。空きメモリ確保のため単体プロセス（qd-bot-atomic-arb）をやめて runner の単位に移した（2026-12-13）。
bot.py は単体でも動く（python bot.py）。stats.json と paper.jsonl はこれまでどおりこのフォルダに書く。自己完結。
"""
import importlib.util
from pathlib import Path

INTERVAL_SEC = 60  # 基準データ用。単体の時は10秒だったが runner では60秒（無料 RPC の節約）
ENABLED = True
_HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("atomic_arb_arb1_bot", _HERE / "bot.py")
bot = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bot)
_ctx = None
_prev = {}


def step(state):
    global _ctx
    if _ctx is None:
        _ctx = bot.new_ctx()
    st = bot.tick(_ctx)
    cur = {"opportunities": st["polls_with_opp"], "positive": st["verified_polls"],
           "est_net_usd": round(st["verified_sum_usd"], 4), "errors": st["errors"]}
    out = {k: v - _prev.get(k, 0) for k, v in cur.items()}
    _prev.update(cur)
    out.update({"pools": st.get("pools"), "polls": st.get("polls"), "max_best_usd": round(st.get("max_best_usd", 0), 4)})
    return out

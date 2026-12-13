"""arb_paper_celo（runner の単位）：同じフォルダの bot.py の tick() を runner の1プロセスの中で呼ぶ。

最初から runner の単位として作った（サーバーの空きメモリが少ないため、単体のサービスは持たない）。
bot.py は単体でも動く（python bot.py）。stats.json と paper.jsonl はこれまでどおりこのフォルダに書く。自己完結。
"""
import importlib.util
from pathlib import Path

INTERVAL_SEC = 60
ENABLED = True
_HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("arb_paper_celo_bot", _HERE / "bot.py")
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
    out.update({"pools": st.get("pools"), "others_arb_tx": st.get("others_arb_tx"),
                "others_profit_usd": st.get("others_profit_usd"), "max_best_usd": round(st.get("max_best_usd", 0), 4),
                "last_error": st.get("last_error"), "error_kinds": st.get("error_kinds"),
                "log_errors": st.get("log_errors", 0), "last_log_error": st.get("last_log_error")})
    return out

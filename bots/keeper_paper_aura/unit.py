"""keeper_paper_aura（runner の単位）：同じフォルダの bot.py の tick() を runner の1プロセスの中で呼ぶ。

サーバーの空きメモリが足りず、1 bot = 1 プロセスでは起動できなかった（2026-12-13 12:45Z、空き 79MB）ので単位に移した。
runner が渡す state（= このフォルダの state.json）を bot の state としてそのまま使う（runner の書き戻しと衝突しない）。自己完結。
"""
import importlib.util
from pathlib import Path

INTERVAL_SEC = 900
# 2026-12-13 停止：13:00Z の stats で 6 チェーンとも pools=0（全プール shutdown）。Aura は AIP-78（2026-04-12 可決、
# 賛成 100%）で「引き出しのみのモード・AURA の排出停止」に入っており、earmark する対象が残っていない。
# notes/2026-12-13-2230-loop-relay-failover-liquity-gold.md
ENABLED = False
_HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("keeper_paper_aura_bot", _HERE / "bot.py")
bot = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bot)
_ctx = None


def _totals(chains):
    return {"opportunities": sum(c.get("shots", 0) for c in chains.values()),
            "errors": sum(c.get("errors", 0) for c in chains.values())}


def step(state):
    global _ctx
    if _ctx is None:
        _ctx = bot.new_ctx()
    state.setdefault("claim", {})
    state.setdefault("shots", {})
    _ctx["state"] = state
    before = _totals(_ctx["stats"].get("chains", {}))   # 12-27：再起動直後に stats.json の累計を今回の分に数えない
    stats = bot.tick(_ctx)
    ch = stats.get("chains", {})
    out = {k: v - before[k] for k, v in _totals(ch).items()}
    out["best_net_usd"] = {k: c.get("best_net_usd") for k, c in ch.items()}
    out["still_open"] = sum(c.get("still_open", 0) for c in ch.values())
    out["earmarks_seen"] = sum(c.get("earmarks_seen", 0) for c in ch.values())
    return out

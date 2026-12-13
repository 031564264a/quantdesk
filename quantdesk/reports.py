"""オペレーター向けメッセージ（プロンプト第10節・元28章の固定フォーマット）。"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


def _load(run_dir):
    d = Path(run_dir)
    ep = pd.read_csv(d / "episodes.csv") if (d / "episodes.csv").stat().st_size > 1 else pd.DataFrame()
    dec = pd.read_csv(d / "decisions.csv") if (d / "decisions.csv").stat().st_size > 1 else pd.DataFrame()
    summ = json.loads((d / "summary.json").read_text())
    return ep, dec, summ


def morning_brief(run_dir, cfg, regime: str = "n/a") -> str:
    ep, dec, s = _load(run_dir)
    net = sum(b["net_pnl"] for b in s["bots"].values())
    active = [b for b in s["bots"] if b not in s.get("paused_sleeves", {}) and b not in s.get("disabled", {})]
    unexplained = int((ep["loss_class"].isin(["B", "C", "D"])).sum()) if len(ep) else 0
    heat = float(ep["peak_heat"].max()) if len(ep) else 0.0
    q = "なし"
    if s.get("paused_sleeves"):
        q = f"停止中スリーブ {', '.join(s['paused_sleeves'])} の再開を承認しますか？（調査結果は incidents を参照）"
    elif s.get("desk_halted"):
        q = "デスク停止中。再開を承認しますか？"
    return (
        f"{pd.Timestamp.now(tz='UTC'):%Y-%m-%d} | Regime {regime} | Mode {cfg['desk']['mode']}\n"
        f"Active sleeves {', '.join(active) or '-'} | Heat {heat:.2%}/{cfg['risk']['heat_cap']:.0%}\n"
        f"Net {net:,.2f} {cfg['desk']['quote_currency']} | Unexplained events {unexplained}\n"
        f"Owner decision {q}"
    )


def weekly_board(run_dir, cfg) -> str:
    ep, dec, s = _load(run_dir)
    lines = []
    eq_dd = s.get("max_drawdown", 0.0)
    total = sum(b["net_pnl"] for b in s["bots"].values())
    lines.append(f"Net {total:,.2f} | Max DD {eq_dd:.2%}")
    for bot, b in s["bots"].items():
        if b["episodes"] == 0:
            verdict = "bench" if bot in s.get("disabled", {}) else "hold"
        else:
            verdict = "promote?" if (b["expectancy_R"] or 0) > 0 and b["episodes"] >= cfg["research"]["min_episodes"] else (
                "bench" if (b["expectancy_R"] or 0) < 0 else "hold")
        lines.append(f"Sleeve {bot} | Fills {b['episodes']} | Gross {b['gross_pnl']:,.2f} | Costs {b['fees']:,.2f} | "
                     f"Funding {b['funding']:+,.2f} | Net {b['net_pnl']:,.2f} | E[R] {format(b['expectancy_R'], '.3f') if b['expectancy_R'] is not None else 'n/a'} | {verdict}")
    return "\n".join(lines)


def incident_reviews(run_dir) -> str:
    ep, dec, s = _load(run_dir)
    if not len(ep):
        return "No incidents."
    bad = ep[ep["loss_class"].isin(["B", "C", "D"])]
    meaning = {"B": "execution", "C": "conditions", "D": "hypothesis"}
    action = {"B": "アダプタ/コストモデル修正 → リプレイ", "C": "より狭い相場条件をテスト", "D": "ベンチ入りしメカニズム再検証"}
    out = []
    for _, r in bad.iterrows():
        out.append(f"[{r['episode_id']}] | [{r['bot']}] | Loss {r['R']:.2f}R | Class {r['loss_class']} ({meaning[r['loss_class']]})\n"
                   f"Expected exit by rule | Observed {r['exit_reason']} at {r['exit_ts']}\n"
                   f"Cause: regime@entry={r['regime']}, fees={r['fee']:.2f}, funding={r['funding']:+.2f} | Next check: {action[r['loss_class']]}")
    return "\n\n".join(out) if out else "No B/C/D incidents."

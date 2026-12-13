"""研究ゲート（プロンプト第7節）。各戦略を単独・ストップ非適用で評価する。"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .config import only_bots, with_overrides
from .engine import Engine
from .features import resample_closed
from .strategies import REGISTRY

PASS, FAIL, INCOMPLETE = "PASS", "FAIL", "INCOMPLETE"


def run_bot(cfg, data, bot, **kw):
    c = only_bots(copy.deepcopy(cfg), [bot])
    return Engine(c, data, bots=[bot], enforce_stops=False, **kw).run()


def _stats(res, bot):
    e = res.episodes
    e = e[e["bot"] == bot] if len(e) else e
    n = len(e)
    return {"n": n, "net": float(e["net_pnl"].sum()) if n else 0.0,
            "expR": float(e["R"].mean()) if n else float("nan")}


def gate_holdout(cfg, data, bot):
    rc = cfg["research"]
    start = min(df.index[0] for df in data.values())
    end = min(df.index[-1] for df in data.values())
    train, test = pd.Timedelta(days=rc["train_days"]), pd.Timedelta(days=rc["test_days"])
    folds, s = [], start
    while s + train + test <= end + pd.Timedelta("1min"):
        tr_end, te_end = s + train, s + train + test
        c = only_bots(copy.deepcopy(cfg), [bot])
        st = REGISTRY[bot](c["strategies"][bot], c)
        st.fit({k: v[(v.index >= s) & (v.index < tr_end)] for k, v in data.items()})
        res = Engine(c, data, strategies=[st], trade_start=tr_end, trade_end=te_end, enforce_stops=False).run()
        folds.append({"test_start": str(tr_end.date()), **_stats(res, bot)})
        s = s + test
    return folds


def _perturb(v, pct, up):
    if isinstance(v, float) and 0 < v < 1:  # 分位点・比率は補数側で動かす（0.95→0.94/0.96）
        return round(1 - (1 - v) * ((1 - pct) if up else (1 + pct)), 6)
    nv = v * (1 + pct) if up else v * (1 - pct)
    return max(1, int(round(nv))) if isinstance(v, int) else round(nv, 6)


def gate_stability(cfg, data, bot, ledger=None):
    sc = cfg["strategies"][bot]
    pct = cfg["research"]["stability_pct"]
    out = []
    for p in sc.get("stability_params", []):
        for up in (False, True):
            val = _perturb(sc[p], pct, up)
            if ledger:
                ledger.register_trial(bot, {p: val}, None, cfg["research"]["max_trials_per_sleeve_per_day"])
            r = run_bot(with_overrides(cfg, bot, **{p: val}), data, bot)
            out.append({"param": p, "value": val, **_stats(r, bot)})
    return out


def gate_bootstrap(ep: pd.DataFrame, cfg, rng) -> dict:
    if len(ep) == 0:
        return {"p95_dd": float("nan"), "p_positive": float("nan")}
    daily = ep.groupby(pd.to_datetime(ep["exit_ts"]).dt.floor("1D"))["net_pnl"].sum()
    full = pd.date_range(daily.index.min(), daily.index.max(), freq="1D")
    x = daily.reindex(full, fill_value=0.0).to_numpy()
    n, b = len(x), 5
    sleeve_cap = cfg["risk"]["sleeve_alloc"] * cfg["desk"]["initial_equity"]
    dds, totals = [], []
    for _ in range(cfg["research"]["bootstrap_n"]):
        starts = rng.integers(0, max(1, n - b + 1), size=int(np.ceil(n / b)))
        path = np.concatenate([x[s:s + b] for s in starts])[:n]
        eq = np.cumsum(path)
        dds.append(np.max(np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]) / sleeve_cap)
        totals.append(eq[-1])
    return {"p95_dd": float(np.percentile(dds, 95)), "p_positive": float(np.mean(np.array(totals) > 0))}


def random_signals(st, data, sig: pd.DataFrame, rng) -> pd.DataFrame:
    """同件数・同方向・同じ相対ストップ/ターゲット・同じ決済ルールでエントリー時刻だけランダム化。"""
    leg0 = sig["legs"].iloc[0][0][0]
    close = resample_closed(data[leg0], st.cfg["frame"])["close"]
    close = close[close.index >= sig.index.min()]
    pos = np.sort(rng.choice(len(close), size=min(len(sig), len(close)), replace=False))
    ts = close.index[pos]
    out = sig.iloc[: len(pos)].copy().reset_index(drop=True)
    new_px = close.iloc[pos].to_numpy()
    ratio = new_px / out["entry_ref"].to_numpy()
    out["entry_ref"] = new_px
    for col in ("stop", "target", "risk_per_unit"):
        out[col] = out[col].to_numpy() * ratio
    out.index = ts
    return out


def gate_timestamp(st, data, sig: pd.DataFrame, k: int, rng) -> dict:
    if len(sig) == 0:
        return {"checked": 0, "mismatch": 0}
    pick = sig.index[np.sort(rng.choice(len(sig), size=min(k, len(sig)), replace=False))]
    mism = []
    for ts in pick:
        trunc = {s: df[df.index < ts] for s, df in data.items()}
        s2, _ = st.compute(trunc)
        ok = ts in s2.index and int(s2.at[ts, "side"]) == int(sig.at[ts, "side"]) and \
            np.isclose(float(s2.at[ts, "risk_per_unit"]), float(sig.at[ts, "risk_per_unit"]), rtol=1e-9)
        if not ok:
            mism.append(str(ts))
    return {"checked": len(pick), "mismatch": len(mism), "examples": mism[:3]}


def run_gates(cfg, data, bot, ledger=None, quick: bool = False) -> dict:
    rc = cfg["research"]
    rng = np.random.default_rng(cfg["execution"]["seed"])
    sc = cfg["strategies"][bot]
    st = REGISTRY[bot](sc, cfg)
    missing = st.coverage(data)
    rows = []
    if missing:
        for g in ("1 Mechanism", "2 Execution", "3 Holdout", "4 Stability", "5 Luck", "6 Baseline", "7 Timestamp", "8 Paper"):
            rows.append({"gate": g, "result": INCOMPLETE, "detail": "missing: " + ", ".join(missing)})
        return {"bot": bot, "rows": rows, "passed": False, "incomplete": True}

    if ledger:
        ledger.register_trial(bot, {"base": True}, None, rc["max_trials_per_sleeve_per_day"])
    base = run_bot(cfg, data, bot)
    b = _stats(base, bot)

    ok = bool(sc.get("hypothesis")) and bool(sc.get("falsifier"))
    rows.append({"gate": "1 Mechanism", "result": PASS if ok else FAIL, "detail": sc.get("falsifier", "")})

    c2 = _stats(run_bot(cfg, data, bot, cost_mult=2.0), bot)
    rows.append({"gate": "2 Execution", "result": PASS if c2["n"] and c2["net"] > 0 else FAIL,
                 "detail": f"base net {b['net']:.2f} (n={b['n']}, E[R]={b['expR']:.3f}) / cost×2 net {c2['net']:.2f} E[R]={c2['expR']:.3f}"})

    folds = gate_holdout(cfg, data, bot)
    tot = sum(f["net"] for f in folds)
    rows.append({"gate": "3 Holdout", "result": PASS if folds and tot > 0 else (INCOMPLETE if not folds else FAIL),
                 "detail": f"{len(folds)} folds, combined net {tot:.2f}; " + "; ".join(f"{f['test_start']}:{f['net']:.1f}(n={f['n']})" for f in folds)})

    if quick:
        rows.append({"gate": "4 Stability", "result": INCOMPLETE, "detail": "skipped (--quick)"})
    else:
        stab = gate_stability(cfg, data, bot, ledger)
        exps = [s["expR"] for s in stab if s["n"]]
        ok = bool(exps) and b["expR"] > 0 and min(exps) > 0
        rows.append({"gate": "4 Stability", "result": PASS if ok else FAIL,
                     "detail": "; ".join(f"{s['param']}={s['value']}: E[R]={s['expR']:.3f}" for s in stab)})

    bs = gate_bootstrap(base.episodes, cfg, rng)
    ok = bs["p95_dd"] == bs["p95_dd"] and bs["p95_dd"] <= cfg["risk"]["sleeve_stop"]
    rows.append({"gate": "5 Luck", "result": PASS if ok else FAIL,
                 "detail": f"block-bootstrap p95 DD {bs['p95_dd']:.2%} of sleeve (limit {cfg['risk']['sleeve_stop']:.0%}), P(total>0)={bs['p_positive']:.2f}"})

    data_t = data
    sig, _ = st.compute(data_t)
    if len(sig) and not quick:
        base_exp = []
        for k in range(rc["baseline_runs"]):
            rs = random_signals(st, data, sig, np.random.default_rng(1000 + k))
            r = run_bot(cfg, data, bot, signal_override={bot: rs}, seed=2000 + k)
            base_exp.append(_stats(r, bot)["expR"])
        m = float(np.nanmean(base_exp))
        ok = b["expR"] == b["expR"] and b["expR"] > m
        rows.append({"gate": "6 Baseline", "result": PASS if ok else FAIL,
                     "detail": f"strategy E[R]={b['expR']:.3f} vs random mean {m:.3f} (runs={len(base_exp)})"})
    else:
        rows.append({"gate": "6 Baseline", "result": INCOMPLETE, "detail": "no signals" if not len(sig) else "skipped (--quick)"})

    ts = gate_timestamp(st, data, sig, rc["timestamp_samples"], rng)
    rows.append({"gate": "7 Timestamp", "result": PASS if ts["checked"] and ts["mismatch"] == 0 else FAIL,
                 "detail": f"{ts['checked']} signals recomputed on truncated data, mismatches {ts['mismatch']}"})

    rows.append({"gate": "8 Paper", "result": PASS if b["n"] >= rc["min_episodes"] else FAIL,
                 "detail": f"replay episodes {b['n']} (need {rc['min_episodes']}); live paper count is checked by the ladder"})
    passed = all(r["result"] == PASS for r in rows)
    return {"bot": bot, "rows": rows, "passed": passed, "incomplete": False, "base": b}


def gates_markdown(results: list[dict]) -> str:
    lines = ["# Research gate report", "",
             "> 合成データの結果は配管テストであり、エッジの証拠ではない。", ""]
    for r in results:
        verdict = "PASS → paper 候補" if r["passed"] else ("INCOMPLETE（データ不足）" if r["incomplete"] else "FAIL → paper 不可")
        lines += [f"## {r['bot']} — {verdict}", "", "| gate | result | detail |", "|---|---|---|"]
        lines += [f"| {x['gate']} | {x['result']} | {x['detail']} |" for x in r["rows"]]
        lines.append("")
    return "\n".join(lines)


def save_gates(results, out_dir="research"):
    p = Path(out_dir)
    p.mkdir(parents=True, exist_ok=True)
    (p / "gates.md").write_text(gates_markdown(results), encoding="utf-8")
    for r in results:
        (p / f"{r['bot']}_gates.json").write_text(json.dumps(r, indent=2, default=str, ensure_ascii=False))
    return p

"""quantdesk CLI.
  python -m quantdesk.cli gen-data --days 120
  python -m quantdesk.cli validate --raw data/raw/synthetic
  python -m quantdesk.cli backtest
  python -m quantdesk.cli research [--bot range_trap] [--quick]
  python -m quantdesk.cli report --run runs/<id>
  python -m quantdesk.cli ladder status | promote --bot X --approved-by NAME | rollback --bot X --reason R
  python -m quantdesk.cli import-exness --ticks ticks.csv --symbol XAUUSD
  python -m quantdesk.cli onchain            # アトミック裁定・清算の見積もり
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .config import load_config


def main(argv=None):
    ap = argparse.ArgumentParser(prog="quantdesk")
    ap.add_argument("--config", default="config/desk.yaml")
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("gen-data")
    g.add_argument("--days", type=int, default=120)
    g.add_argument("--seed", type=int, default=7)
    g.add_argument("--out", default="data/raw/synthetic")

    v = sub.add_parser("validate")
    v.add_argument("--raw", default="data/raw/synthetic")
    v.add_argument("--out", default="data/clean")

    b = sub.add_parser("backtest")
    b.add_argument("--data", default="data/clean")
    b.add_argument("--bots", nargs="*")
    b.add_argument("--cost-mult", type=float, default=1.0)

    r = sub.add_parser("research")
    r.add_argument("--data", default="data/clean")
    r.add_argument("--bot", nargs="*")
    r.add_argument("--quick", action="store_true")

    rp = sub.add_parser("report")
    rp.add_argument("--run", required=True)

    ld = sub.add_parser("ladder")
    ld.add_argument("action", choices=["status", "promote", "rollback"])
    ld.add_argument("--bot")
    ld.add_argument("--approved-by", default="")
    ld.add_argument("--reason", default="")
    ld.add_argument("--episodes", type=int, default=None, help="override reconciled episode count")

    ix = sub.add_parser("import-exness")
    ix.add_argument("--ticks", required=True)
    ix.add_argument("--symbol", default="XAUUSD")
    ix.add_argument("--out", default="data/raw/exness")

    oc = sub.add_parser("onchain", help="アトミック裁定・清算の合成ブロック見積もり")
    oc.add_argument("--onchain-config", default="config/onchain.yaml")
    oc.add_argument("--seed", type=int, default=0)

    a = ap.parse_args(argv)
    cfg = load_config(a.config)

    if a.cmd == "onchain":
        import yaml
        from .onchain.sim import monthly_report, sensitivity
        oc_cfg = yaml.safe_load(open(a.onchain_config, encoding="utf-8"))
        out = monthly_report(oc_cfg, a.seed) + "\n\n## 勝率 × 入札割合の感応度（月・円）\n\n" + sensitivity(oc_cfg, a.seed)
        Path("research").mkdir(exist_ok=True)
        Path("research/onchain_estimate.md").write_text(out, encoding="utf-8")
        print(out)
        return

    if a.cmd == "gen-data":
        from .data.io import save_dataset
        from .data.synthetic import generate
        out = save_dataset(generate(a.days, a.seed), a.out, {"source": "synthetic", "seed": a.seed, "days": a.days})
        print(f"synthetic data -> {out}  (配管テスト用。損益はエッジを意味しない)")

    elif a.cmd == "validate":
        from .data.io import load_dataset, save_dataset
        from .data.validate import coverage_markdown, validate_dataset
        clean, rejected, reports = validate_dataset(load_dataset(a.raw))
        out = save_dataset(clean, a.out, {"validated_from": a.raw})
        for s, df in rejected.items():
            if len(df):
                df.to_csv(Path(out) / f"{s}.rejected.csv")
        md = "# Data report\n\n" + coverage_markdown(reports) + "\n\n```json\n" + json.dumps(reports, indent=1) + "\n```\n"
        (Path(out) / "data_report.md").write_text(md, encoding="utf-8")
        print(coverage_markdown(reports))

    elif a.cmd == "backtest":
        from .data.io import load_dataset
        from .engine import Engine
        from .ledger import Ledger, write_run
        res = Engine(cfg, load_dataset(a.data), bots=a.bots, cost_mult=a.cost_mult).run()
        run_dir = write_run(res, "runs", "backtest")
        Ledger("state/desk.db").append_episodes(res.episodes, table="episodes_replay")
        print(json.dumps(res.summary(), indent=1, default=str, ensure_ascii=False))
        print(f"run -> {run_dir}")

    elif a.cmd == "research":
        from .data.io import load_dataset
        from .ledger import Ledger
        from .research import gates_markdown, run_gates, save_gates
        data = load_dataset(a.data)
        bots = a.bot or [k for k, s in cfg["strategies"].items() if s.get("enabled", True)]
        ledger = Ledger("state/desk.db")
        results = []
        for bot in bots:
            print(f"... {bot}", flush=True)
            results.append(run_gates(cfg, data, bot, ledger, quick=a.quick))
        out = save_gates(results)
        print(gates_markdown(results))
        print(f"report -> {out}/gates.md")

    elif a.cmd == "report":
        from .reports import incident_reviews, morning_brief, weekly_board
        print("## Morning brief\n" + morning_brief(a.run, cfg))
        print("\n## Weekly board\n" + weekly_board(a.run, cfg))
        print("\n## Incident reviews\n" + incident_reviews(a.run))

    elif a.cmd == "ladder":
        from .ladder import Ladder
        from .ledger import Ledger
        lad = Ladder(cfg)
        if a.action == "status":
            for bot in cfg["strategies"]:
                print(f"{bot:16s} {lad.level(bot):9s} alloc={lad.allocation(bot):.0%}")
        elif a.action == "promote":
            n = a.episodes
            if n is None:
                ep = Ledger("state/desk.db").episodes(table=f"episodes_{lad.level(a.bot)}", bot=a.bot)
                n = len(ep)
            print(f"{a.bot} -> {lad.promote(a.bot, a.approved_by, n)}")
        else:
            print(f"{a.bot} -> {lad.rollback(a.bot, a.reason)}")

    elif a.cmd == "import-exness":
        from .data.io import load_exness_ticks, save_dataset
        bars = load_exness_ticks(a.ticks, a.symbol)
        print(f"{len(bars)} bars -> {save_dataset({a.symbol: bars}, a.out, {'source': 'exness_ticks'})}")


if __name__ == "__main__":
    main()

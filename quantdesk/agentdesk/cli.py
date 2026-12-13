"""agentdesk CLI（エージェントも人もこれを使う）。
  python -m quantdesk.agentdesk.cli status
  python -m quantdesk.agentdesk.cli wiki search "清算 Base" | recent | open <id> | write ... | eval | stats
  python -m quantdesk.agentdesk.cli bot new <name> --author earner/deepseek
  python -m quantdesk.agentdesk.cli bot submit <name>
  python -m quantdesk.agentdesk.cli bot judge <name> promote --by paper_judge/opus --reason "..."
  python -m quantdesk.agentdesk.cli propose --kind money --title ... --body ... --by researcher/opus
  python -m quantdesk.agentdesk.cli answer <id> adopt|reject|hold      # 人がやるのはこれだけ
  python -m quantdesk.agentdesk.cli rpc serve
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from .gates import check_bot, check_judge
from .store import Store
from .wiki import DuplicatePage, Wiki

MANIFEST_TMPL = """name: {name}
author: {author}
category: other          # liquidation | atomic_arb | keeper | auction | other ...
chain: base
balance_usd: 0           # 本番で入金が要る額（X の合計に数えられる）
max_loss_usd: 0          # 1回の最大損失
guarantor: atomic_revert # 何がその上限を保証するか（許可リストから）
legal: "法的一次判定を書く（ミキサー・賭博・制裁・割り込みに該当しない理由）"
source: "どの稼いでいる主体・wiki ページから吸収したか"
expectation:
  ev_usd_per_event: 0
  good_signs: []
  bad_signs: []
  waiting_for: ""        # 待っている出来事（急落・オークション・期限など）と最後に起きた時刻
"""

BOT_TMPL = '''"""{name}: 自己完結の bot。共有ライブラリを import しない。
環境変数: RPC_URL（中継の /paper/<chain> または /live/<chain>）, MODE=paper|live"""
import json
import os
import time

RPC_URL = os.environ.get("RPC_URL", "http://127.0.0.1:8545/paper/base")
MODE = os.environ.get("MODE", "paper")


def detect():
    """機会を検出して、送るべきトランザクション（またはNone）を返す。"""
    return None


def main():
    while True:
        tx = detect()
        if tx is not None:
            record = {{"ts": time.time(), "mode": MODE, "tx": tx}}
            if MODE == "live":
                pass  # 署名・送信（鍵は .env から。ガス上限・最小利益を必ず設定）
            print(json.dumps(record), flush=True)  # paper: 模擬送信のログだけ
        time.sleep(2)


if __name__ == "__main__":
    main()
'''


def main(argv=None):
    ap = argparse.ArgumentParser(prog="agentdesk")
    ap.add_argument("--config", default="config/agentdesk.yaml")
    ap.add_argument("--db", default="state/agentdesk.db")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status")

    w = sub.add_parser("wiki")
    w.add_argument("action", choices=["search", "recent", "open", "write", "eval", "stats"])
    w.add_argument("arg", nargs="?")
    w.add_argument("--k", type=int)
    w.add_argument("--n", type=int, default=20)
    w.add_argument("--type")
    w.add_argument("--title")
    w.add_argument("--author")
    w.add_argument("--file")
    w.add_argument("--tags", nargs="*", default=[])
    w.add_argument("--update")
    w.add_argument("--session", default="")

    c = sub.add_parser("claim")
    c.add_argument("target")
    c.add_argument("--by", required=True)

    b = sub.add_parser("bot")
    b.add_argument("action", choices=["new", "submit", "judge", "stop", "list"])
    b.add_argument("name", nargs="?")
    b.add_argument("decision", nargs="?", choices=["promote", "fix", "wait", "demote"])
    b.add_argument("--author")
    b.add_argument("--by")
    b.add_argument("--reason", default="")
    b.add_argument("--bots-dir", default="bots")

    p = sub.add_parser("pnl")
    p.add_argument("bot")
    p.add_argument("usd", type=float)
    p.add_argument("--note", default="")

    co = sub.add_parser("cost")
    co.add_argument("kind", choices=["llm", "infra"])
    co.add_argument("usd", type=float)
    co.add_argument("--role", default="")

    se = sub.add_parser("session")
    se.add_argument("--role", required=True)
    se.add_argument("--model", required=True)
    se.add_argument("--category", required=True)
    se.add_argument("--outcome", required=True, choices=["built", "measured_no", "infra_needed", "researched_only"])
    se.add_argument("--note", default="")

    pr = sub.add_parser("propose")
    pr.add_argument("--kind", required=True, choices=["money", "key", "account", "risk"])
    pr.add_argument("--title", required=True)
    pr.add_argument("--body", required=True)
    pr.add_argument("--by", required=True)

    an = sub.add_parser("answer")
    an.add_argument("id", type=int)
    an.add_argument("answer", choices=["adopt", "reject", "hold"])

    r = sub.add_parser("rpc")
    r.add_argument("action", choices=["serve"])

    a = ap.parse_args(argv)
    cfg = yaml.safe_load(open(a.config, encoding="utf-8"))
    st = Store(a.db)
    wc = cfg["wiki"]
    wiki = lambda: Wiki(wc["path"], wc["search_k"], wc["dup_threshold"], wc["page_types"])  # noqa: E731

    if a.cmd == "status":
        o = st.objective()
        ex = st.exploration(cfg["limits"]["core_categories"])
        print(f"J(7d) = {o['J']:+.2f} USD  (bot純益 {o['bot_pnl']:+.2f} − LLM {o['llm']:.2f} − infra {o['infra']:.2f})")
        print(f"今日の損益 {st.today_loss():+.2f} / 許容 −{cfg['limits']['n_daily_usd']}")
        for s in ("live", "paper"):
            print(f"{s}: " + (", ".join(b["name"] for b in st.bots_in(s)) or "-"))
        if ex["sessions"]:
            warn = " ⚠ 偏り" if ex["non_core_share"] < cfg["limits"]["min_non_core_share"] else ""
            print(f"探索: {ex['sessions']}件, 清算/裁定以外 {ex['non_core_share']:.0%}{warn}, 調べただけ {ex['researched_only_share']:.0%}")
        pend = st.proposals("pending")
        print(f"人の判断待ち: {len(pend)}件")
        for row in pend:
            print(f"  #{row[0]} [{row[1]}] {row[2]} (by {row[3]})")

    elif a.cmd == "wiki":
        wk = wiki()
        if a.action == "search":
            for pid, t, s in wk.search(a.arg, k=a.k, session=a.session):
                print(f"{s:.3f}  {pid}  {t}")
        elif a.action == "recent":
            for pid, t, u, au in wk.recent(a.n, session=a.session):
                print(f"{u}  {pid}  {t}  ({au})")
        elif a.action == "open":
            pg = wk.open(a.arg, session=a.session)
            print(f"# {pg.title}\n[{pg.type}] {pg.author} {pg.updated}\n\n{pg.body}")
        elif a.action == "write":
            body = Path(a.file).read_text(encoding="utf-8") if a.file else a.arg
            try:
                print(wk.write(a.title, body, a.type, a.author, a.tags, a.update))
            except DuplicatePage as e:
                print(f"REFUSED: {e}")
                raise SystemExit(2)
        elif a.action == "eval":
            ev = yaml.safe_load(open(Path(wc["path"]) / "_eval.yaml", encoding="utf-8")) or []
            print(json.dumps(wk.evaluate(ev), indent=1))
        else:
            print(json.dumps(wk.stats(), indent=1, ensure_ascii=False))

    elif a.cmd == "claim":
        ok, who = st.claim(a.target, a.by)
        print("claimed" if ok else f"already claimed by {who}")
        raise SystemExit(0 if ok else 3)

    elif a.cmd == "bot":
        d = Path(a.bots_dir) / (a.name or "")
        if a.action == "list":
            for s in ("draft", "paper", "live", "stopped"):
                for bt in st.bots_in(s):
                    print(f"{s:8s} {bt['name']}  ({bt['author']})")
        elif a.action == "new":
            d.mkdir(parents=True, exist_ok=False)
            (d / "manifest.yaml").write_text(MANIFEST_TMPL.format(name=a.name, author=a.author), encoding="utf-8")
            (d / "bot.py").write_text(BOT_TMPL.format(name=a.name), encoding="utf-8")
            st.upsert_bot(a.name, a.author, "draft", {})
            print(f"scaffold -> {d}")
        elif a.action == "submit":
            man = yaml.safe_load((d / "manifest.yaml").read_text(encoding="utf-8"))
            fails = check_bot(d, man, cfg)
            if fails:
                print("GATE FAIL:\n  " + "\n  ".join(fails))
                raise SystemExit(2)
            st.upsert_bot(a.name, man["author"], "draft", man)
            st.transition(a.name, "paper", man["author"], "submit", "gate passed")
            print(f"{a.name} -> paper")
        elif a.action == "judge":
            bt = st.bot(a.name)
            why = check_judge(bt["author"], a.by or "")
            if why:
                print(f"REFUSED: {why}")
                raise SystemExit(2)
            if a.decision == "promote":
                live_bal = sum(float(x["manifest"].get("balance_usd", 0)) for x in st.bots_in("live"))
                fails = check_bot(d, bt["manifest"], cfg, live_bal, for_live=True, today_loss=st.today_loss())
                if fails:
                    print("LIVE GATE FAIL:\n  " + "\n  ".join(fails))
                    raise SystemExit(2)
                st.transition(a.name, "live", a.by, "promote", a.reason)
            elif a.decision == "demote":
                st.transition(a.name, "stopped", a.by, "demote", a.reason)
            else:
                st.transition(a.name, bt["state"], a.by, a.decision, a.reason)
            print(f"{a.name}: {a.decision}")
        elif a.action == "stop":
            st.transition(a.name, "stopped", a.by or "live_ops", "stop", a.reason)
            print(f"{a.name} stopped (残高を中間ウォレットへ戻すこと)")

    elif a.cmd == "pnl":
        st.add_pnl(a.bot, a.usd, a.note)
    elif a.cmd == "cost":
        st.add_cost(a.kind, a.role, a.usd)
    elif a.cmd == "session":
        st.log_session(a.role, a.model, a.category, a.outcome, a.note)
    elif a.cmd == "propose":
        print(f"proposal #{st.propose(a.kind, a.title, a.body, a.by)}")
    elif a.cmd == "answer":
        st.answer(a.id, a.answer)
        print(f"#{a.id}: {a.answer}")
    elif a.cmd == "rpc":
        from .rpc_relay import serve
        serve(cfg)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""本番の損益の見張り（読むだけ）。12-17 01:25 オーナー指示「本番で利益や損が出たら通知するように」。

15 分ごとに qd-sync が実行し、本番 bot の帳簿（live/bots/*/ledger.json、live/ai_ledger.json）を合計して、
前回（wiki の status/pnl.json）から増えた送信・利益・損失を events に積む。
クラウドの定期確認（毎時）が events を読み、新しいものがあればオーナーのスマホに通知する。
鍵・秘密には触れない。
"""
import json
import sys
import time
from pathlib import Path

R = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/ubuntu/quantdesk")
OUT = R / "wiki" / "status" / "pnl.json"
KEEP = 100


def load(p, default):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return default


def read_book(p):
    """帳簿。無ければ {}、あるのに読めなければ None（書きかけを読むと空に見え、損益が 0 に戻っていた。12-22 21:45、P132）。"""
    p = Path(p)
    for i in range(5):
        if not p.exists():
            return {}
        d = load(p, None)
        if isinstance(d, dict):
            return d
        time.sleep(0.05 * (i + 1))
    return None


def books():
    out = {}
    for p in sorted((R / "live" / "bots").glob("*/ledger.json")):
        out[p.parent.name] = read_book(p)
    out["ai_live"] = read_book(R / "live" / "ai_ledger.json")
    return out


def cancel_blips(events, ev):
    """同じ bot の直前の出来事をちょうど打ち消す増減（読みそこねで 0 に戻り、次の回に元へ戻った）は、両方とも消す。"""
    events, keep = list(events), []
    keys = ("profit_usd", "loss_usd", "sent", "deploys")
    for e in ev:
        i = next((i for i in range(len(events) - 1, -1, -1) if events[i].get("bot") == e["bot"]), None)
        if i is not None and (events[i].get("sent") or 0) < 0 and all(abs((events[i].get(k) or 0) + e[k]) < 1e-6 for k in keys):
            events.pop(i)
        else:
            keep.append(e)
    return events, keep


def totals(book):
    t = {"profit_usd": 0.0, "loss_usd": 0.0, "sent": 0, "deploys": 0}
    for day, v in book.items():
        if not (isinstance(v, dict) and len(day) == 10 and day[4] == "-"):
            continue
        for k in t:
            t[k] += v.get(k) or 0
    # 12-22：売れていない担保（held）。買った額は出ていったお金、利益に入っている評価益はまだお金でない。
    # sUSDX（morpho_hold_base、3.00 ドル、売り先なし）が「利益 0.13 ドル」と出ていたので、現金の損益 net_cash_usd を分けて出す
    held = [h for h in (book.get("held") or []) if isinstance(h, dict) and not h.get("sold_weth")]
    t["unsold_cost_usd"] = float(sum(h.get("cost_usd") or 0 for h in held))
    marks = sum(max(0.0, (h.get("mark_usd_at_entry") or 0) - (h.get("cost_usd") or 0)) for h in held)
    t["net_cash_usd"] = float(t["profit_usd"] - min(marks, t["profit_usd"]) - t["loss_usd"] - t["unsold_cost_usd"])
    return {k: round(v, 6) if isinstance(v, float) else v for k, v in t.items()}


def diff(prev, cur, now):
    ev = []
    for bot, t in cur.items():
        p = prev.get(bot) or {}
        d = {k: round((t.get(k) or 0) - (p.get(k) or 0), 6) for k in ("profit_usd", "loss_usd", "sent", "deploys")}
        if any(d.values()):
            ev.append({"t": now, "at": time.strftime("%Y-%m-%d %H:%M JST", time.gmtime(now + 9 * 3600)), "bot": bot, **d})
    return ev


def main(now=None):
    now = now or time.time()
    old = load(OUT, {})
    prev = old.get("totals") or {}
    raw = books()
    unreadable = [b for b, v in raw.items() if v is None]     # 読めない帳簿は前回の値のまま（0 にしない）
    cur = {b: totals(v) if v is not None else prev.get(b) or totals({}) for b, v in raw.items()}
    ev = diff(old.get("totals") or {}, cur, now) if old.get("totals") is not None else []
    past, ev = cancel_blips(old.get("events") or [], ev)
    rep = {
        "updated": time.strftime("%Y-%m-%d %H:%M JST", time.gmtime(now + 9 * 3600)),
        "t": now,
        "totals": cur,
        "sum": {k: round(sum(v.get(k) or 0 for v in cur.values()), 6) for k in ("profit_usd", "loss_usd", "sent", "deploys", "unsold_cost_usd", "net_cash_usd")},
        "events": (past + ev)[-KEEP:],
        "new_events": ev,
        "unreadable": unreadable,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    print(json.dumps({"sum": rep["sum"], "new_events": ev}, ensure_ascii=False))
    return rep


if __name__ == "__main__":
    main()

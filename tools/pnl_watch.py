#!/usr/bin/env python3
"""本番の損益の見張り（読むだけ）。12-17 01:25 オーナー指示「本番で利益や損が出たら通知するように」。

15 分ごとに qd-sync が実行し、本番 bot の帳簿（live/bots/*/ledger.json、live/ai_ledger.json）を合計して、
前回（wiki の status/pnl.json）から増えた送信・利益・損失を events に積む。
クラウドの定期確認（毎時）が events を読み、新しいものがあればオーナーのスマホに通知する。
12-31 オーナー指示「日毎のグラフも作って」「デプロイ代は損失に入れないで。別で表示して」：日ごと（日本時間）・帳簿ごとの表 days も作る。
  win_usd＝成功した取引の手取り（受け取り − ガス代）、lose_usd＝失敗した取引のガス代、deploy_usd＝契約を置いた費用。差し引き＝win − lose。
鍵・秘密には触れない。
"""
import copy
import json
import sys
import time
from pathlib import Path

R = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/ubuntu/quantdesk")
OUT = R / "wiki" / "status" / "pnl.json"
KEEP = 100
DAY_KEYS = ("win_usd", "lose_usd", "sent", "landed", "reverted", "deploy_usd", "deploys")
START = {"2026-12-17": {"ai_live": {**dict.fromkeys(DAY_KEYS, 0), "deploy_usd": 0.028429, "deploys": 1}}}      # 記録を始める前に置いた 1 本（12-17 00:15:20、0x806d8010…）
# 送信とデプロイが 1 行に混ざった昔の 2 行。ガス代は受領書の値（前の行：0x192cbfe2…、12-19 23:59:21、ETH 1,559.62 ドル／後の行：送信の履歴）
OLD = {("ai_live", "2026-12-20 00:00 JST"): {"gas_usd": 0.012215, "day": "2026-12-19"}, ("ai_live", "2026-12-22 22:57 JST"): {"gas_usd": 0.0114}}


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
    t = {"profit_usd": 0.0, "loss_usd": 0.0, "sent": 0, "deploys": 0, "deploy_usd": 0.0, "landed": 0, "reverted": 0}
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


def new_rows(sent, last_tx):
    """送信の履歴（ai_live_sent.json）のうち、前の回に見た最後の取引より後の行。前の回の取引が無ければ空。"""
    i = next((i for i in range(len(sent) - 1, -1, -1) if last_tx and sent[i].get("tx") == last_tx), None)
    return [] if i is None else sent[i + 1:]


def diff(prev, cur, now, rows=()):
    ev = []
    for bot, t in cur.items():
        p = prev.get(bot) or {}
        d = {k: round((t.get(k) or 0) - (p.get(k) or 0), 6) for k in ("profit_usd", "loss_usd", "sent", "deploys")}
        if any(d.values()):
            # 前の記録に項目が無い（この版に替えた最初の回）ときは、書かない＝昔の行と同じ分け方になる
            d.update({k: round((t.get(k) or 0) - (p.get(k) or 0), 6) for k in ("deploy_usd", "landed", "reverted") if k in p or bot not in prev})
            won = [x.get("gas_usd") or 0 for x in rows if x.get("status") == "0x1"]
            if bot == "ai_live" and d.get("landed") and len(won) == d["landed"]:
                d["won_gas_usd"] = round(sum(won), 6)      # 成功した分のガス代（失敗と同じ行に入ったときに分けるため）
            day = {str(x.get("at") or "")[:10] for x in rows}
            if bot == "ai_live" and len(rows) == d["sent"] and len(day) == 1 and "" not in day:
                d["day"] = day.pop()      # 送った日（日付が変わってから気づいた分を、次の日に数えない）
            ev.append({"t": now, "at": time.strftime("%Y-%m-%d %H:%M JST", time.gmtime(now + 9 * 3600)), "bot": bot, **d})
    return ev


def parts(e):
    """出来事 1 行を、取引の損益とデプロイ代に分ける。"""
    n, loss, got = e.get("sent") or 0, e.get("loss_usd") or 0.0, e.get("profit_usd") or 0.0
    dep = e.get("deploy_usd")
    if dep is None:      # 12-31 より前の行：送信かデプロイのどちらか片方だけ（混ざった 2 行は OLD）
        dep = 0.0 if not e.get("deploys") else loss - (OLD.get((e.get("bot"), e.get("at"))) or {}).get("gas_usd", 0.0) if n else loss
    gas, ok, bad = loss - dep, e.get("landed"), e.get("reverted")
    if ok is None:      # 12-31 より前の行：受け取りのある行は、どれも成功 1 件だけ
        ok, bad = (n, 0) if got > 0 else (0, n)
    if e.get("bot") != "ai_live" or not ok:      # 送る係のほかの帳簿は、profit_usd がもう手取り。成功の無い行はそのまま（多めに数えた損を戻した行はマイナス）
        win, lose = got, gas
    elif n > ok and e.get("won_gas_usd") is not None:
        win, lose = got - e["won_gas_usd"], gas - e["won_gas_usd"]
    else:      # 全部成功。失敗と混ざっていて分けられないときは、差し引きをどちらか片方に入れる（差し引きは正しい）
        win, lose = max(got - gas, 0.0), max(gas - got, 0.0)
    return {"win_usd": win, "lose_usd": lose, "sent": n, "landed": ok, "reverted": bad, "deploy_usd": dep, "deploys": e.get("deploys") or 0}


def fold(days, events):
    """出来事を日ごと（日本時間）・帳簿ごとの表に足す。"""
    for e in events:
        day = (OLD.get((e.get("bot"), e.get("at"))) or {}).get("day") or e.get("day") or str(e.get("at"))[:10]
        d = days.setdefault(day, {}).setdefault(e.get("bot"), dict.fromkeys(DAY_KEYS, 0))
        for k, v in parts(e).items():
            d[k] = round(d[k] + (v or 0), 6)
    return days


def main(now=None):
    now = now or time.time()
    old = load(OUT, {})
    prev = old.get("totals") or {}
    raw = books()
    unreadable = [b for b, v in raw.items() if v is None]     # 読めない帳簿は前回の値のまま（0 にしない）
    cur = {b: totals(v) if v is not None else prev.get(b) or totals({}) for b, v in raw.items()}
    sent = load(OUT.with_name("ai_live_sent.json"), {}).get("sent") or []
    ev = diff(old.get("totals") or {}, cur, now, new_rows(sent, old.get("last_tx"))) if old.get("totals") is not None else []
    past, ev = cancel_blips(old.get("events") or [], ev)
    kept = past + ev
    base = fold(copy.deepcopy(old.get("days_base") or START), kept[:-KEEP])      # events から落ちる行は、表に畳んで残す
    rep = {
        "updated": time.strftime("%Y-%m-%d %H:%M JST", time.gmtime(now + 9 * 3600)),
        "t": now,
        "totals": cur,
        "sum": {k: round(sum(v.get(k) or 0 for v in cur.values()), 6) for k in ("profit_usd", "loss_usd", "sent", "deploys", "unsold_cost_usd", "net_cash_usd")},
        "events": kept[-KEEP:],
        "new_events": ev,
        "days": fold(copy.deepcopy(base), kept[-KEEP:]),
        "days_base": base,
        "last_tx": sent[-1].get("tx") if sent else old.get("last_tx"),
        "unreadable": unreadable,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    print(json.dumps({"sum": rep["sum"], "new_events": ev}, ensure_ascii=False))
    return rep


if __name__ == "__main__":
    main()

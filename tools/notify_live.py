#!/usr/bin/env python3
"""本番の損益をリアルタイムで通知する（読むだけ）。12-17 01:28 オーナー指示「リアルタイムで通知して」。

qd-notify.service（ubuntu）が常に動かし、15 秒ごとに本番の帳簿（live/bots/*/ledger.json・live/ai_ledger.json）と
送信の成績（live/bots/*/stats_send.json の sent・landed・reverted）を読み、増えたらすぐ通知する。
通知先はオーナーが作る /etc/quantdesk/notify.env の SLACK_WEBHOOK_URL（Slack の Incoming Webhook。12-17 01:32 オーナー指示）
と NOTIFY_URL（ntfy.sh のトピックの URL）。どちらも秘密として扱い、リポジトリには書かない。両方あれば両方へ送る。
無ければ通知せず、標準出力に書くだけ。鍵・署名には触れない。
"""
import json
import os
import sys
import time
from pathlib import Path

import requests

R = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/ubuntu/quantdesk")
STATE = Path(os.environ.get("NOTIFY_STATE", "/var/tmp/qd-notify-state.json"))
POLL_SEC = 15
KEYS = ("profit_usd", "loss_usd", "deploy_usd", "sent", "deploys", "landed", "reverted", "unpriced", "profit_est_usd")


def load(p, default):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return default


def ledger_totals(book):
    t = {"profit_usd": 0.0, "loss_usd": 0.0, "deploy_usd": 0.0, "sent": 0, "deploys": 0}
    for day, v in (book or {}).items():
        if isinstance(v, dict) and len(day) == 10 and day[4] == "-":
            for k in t:
                t[k] += v.get(k) or 0
    return t


def snapshot(root=None):
    root = root or R
    snap = {}
    for d in sorted(p for p in (root / "live" / "bots").iterdir() if p.is_dir()):
        t = ledger_totals(load(d / "ledger.json", {}))
        st = load(d / "stats_send.json", {})
        chains = [v for v in st.values() if isinstance(v, dict) and ({"watching", "candidates", "landed", "sent"} & set(v))] or [st]   # Morpho は平らな形（revert_by_kind などの dict を数えない）
        t["landed"] = sum(c.get("landed") or 0 for c in chains)
        t["reverted"] = sum(c.get("reverted") or 0 for c in chains)
        t["unpriced"] = sum(c.get("unpriced") or 0 for c in chains)      # 12-27：受け取った額が受領書から読めなかった成功（見込みは利益に足していない）
        t["profit_est_usd"] = round(sum(c.get("profit_est_usd") or 0 for c in chains), 6)
        snap[d.name] = t
    ar = load(root / "live" / "auto_release_state.json", {}).get("days") or {}   # 自動デプロイ（liq_flash_l2・Morpho）の回数と費用
    dep = round(sum((v or {}).get("spent_est_usd") or 0 for v in ar.values()), 6)
    snap["auto_release"] = {"profit_usd": 0.0, "loss_usd": dep, "deploy_usd": dep, "sent": 0, "deploys": sum((v or {}).get("deploys") or 0 for v in ar.values()), "landed": 0, "reverted": 0}
    ai = load(root / "live" / "ai_ledger.json", {})
    days = [v for d, v in ai.items() if isinstance(v, dict) and len(d) == 10 and d[4] == "-"]
    snap["ai_live"] = {**ledger_totals(ai), **{k: round(sum(v.get(k) or 0 for v in days), 6) for k in ("landed", "reverted", "unpriced", "profit_est_usd")}}
    return snap


def changes(prev, cur):
    out = []
    for bot, t in cur.items():
        p = prev.get(bot)
        if p is None:
            continue
        d = {k: round((t.get(k) or 0) - (p.get(k) or 0), 6) if k in p else 0 for k in KEYS}      # 前の記録に無い項目は、足した時の分を増えたと数えない
        if any(d.values()):
            out.append((bot, d))
    return out


def message(bot, d, cur):
    parts = []
    dep = d.get("deploy_usd", 0)      # 12-31 オーナー「デプロイ代は損失に入れないで。別で表示して」：損失は取引の分だけ
    d = {**d, "loss_usd": round(d["loss_usd"] - dep, 6)}
    if d["profit_usd"]:
        parts.append(f"利益 +${d['profit_usd']:.4f}")
    if d["loss_usd"] < 0:      # 12-29：送る前に最悪の額を数え、結果が出てから差額を戻す送り方（live/moon_timed.py）
        parts.append(f"多めに数えた損失を戻した ${-d['loss_usd']:.4f}")
    elif d["loss_usd"]:
        parts.append(f"損失 -${d['loss_usd']:.4f}")
    if d["landed"]:
        parts.append(f"成功 {d['landed']} 件")
    if d["reverted"]:
        parts.append(f"取り消し {d['reverted']} 件")
    if d.get("unpriced"):      # 12-27：受け取った額が受領書から読めなかった成功。試算の見込みは利益に数えない
        parts.append(f"受け取り額が未確認 {d['unpriced']:.0f} 件（試算の見込み ${d.get('profit_est_usd') or 0:.4f}）")
    if d["sent"] and not (d["landed"] or d["reverted"]):
        parts.append(f"送信 {d['sent']} 件")
    if d["deploys"]:
        parts.append(f"デプロイ {d['deploys']} 回" + (f"（デプロイ代 ${dep:.4f}）" if dep else ""))
    title = ("利益" if d["profit_usd"] > 0 else "損失" if d["loss_usd"] > 0 else "動き") + f"：{bot}"
    body = "、".join(parts)
    # 12-23 オーナー指示「累計を出さない。1 回あたりの純利益を書いて」。純利益＝利益 − ガス代などの損失（デプロイ費は取引の損益ではないので除く）
    n = max(d["sent"], d["landed"] + d["reverted"])
    if n > 0 and d["loss_usd"] >= 0:      # 戻した回は、前の知らせで多めに数えた分が混ざるので、純利益を出さない（空振りが「利益」に見える）
        net = d["profit_usd"] - d["loss_usd"]
        usd = lambda v: f"{'-' if v < 0 else '+'}${abs(v):.4f}"  # noqa: E731
        body += f"\n1 回あたりの純利益：{usd(net / n)}" + (f"（{n:.0f} 件の平均。合計 {usd(net)}）" if n > 1 else "")
    return title, body


def notify(title, body, url=None, slack=None):
    url = url if url is not None else os.environ.get("NOTIFY_URL", "")
    slack = slack if slack is not None else os.environ.get("SLACK_WEBHOOK_URL", "")
    print(time.strftime("%H:%M:%S"), title, body.replace("\n", " / "), flush=True)
    ok = False
    if slack:
        try:
            requests.post(slack, json={"text": f"*{title}*\n{body}"}, timeout=10)
            ok = True
        except requests.RequestException as e:
            print("slack failed", type(e).__name__, flush=True)   # URL（秘密）を出さない
    if url:
        try:   # ntfy の JSON 形式（日本語の題名が通る）：https://ntfy.sh/<トピック> → POST https://ntfy.sh/ {"topic": ...}
            base, topic = url.rstrip("/").rsplit("/", 1)
            requests.post(base + "/", json={"topic": topic, "title": title, "message": body, "tags": ["moneybag"]}, timeout=10)
            ok = True
        except requests.RequestException as e:
            print("ntfy failed", type(e).__name__, flush=True)
    return ok


HEALTH = {"last": None, "seen": {}, "alerted": set()}   # 12-17 02:30：健康診断の問題を Slack に（2 回続けて出たら知らせ、消えたら知らせる）


def health_step(root=None):
    h = load((root or R) / "live" / "health_now.json", {})
    if not h or h.get("updated") == HEALTH["last"]:
        return
    HEALTH["last"] = h.get("updated")
    now = {f"{p.get('bot')}@{p.get('chain', '')}:{p.get('kind')}": p for p in h.get("problems") or []}
    for k in list(HEALTH["seen"]):
        if k not in now:
            HEALTH["seen"].pop(k)
    for k in now:
        HEALTH["seen"][k] = HEALTH["seen"].get(k, 0) + 1
    new = [now[k] for k in now if HEALTH["seen"][k] >= 2 and k not in HEALTH["alerted"]]
    gone = [k for k in HEALTH["alerted"] if k not in now]
    if new:
        notify("要対応：本番の健康診断", "\n".join(f"{p.get('bot')}{'@' + p['chain'] if p.get('chain') else ''}：{p.get('kind')}（{p.get('detail')}）" for p in new[:8]))
        HEALTH["alerted"].update(f"{p.get('bot')}@{p.get('chain', '')}:{p.get('kind')}" for p in new)
    if gone:   # 12-17 08:47 オーナー指示「問題があった時のみ通知」：解決は知らせない（同じ問題がまた出たら知らせ直せるよう記録だけ消す）
        HEALTH["alerted"].difference_update(gone)


def step(prev):
    cur = snapshot()
    for bot, d in changes(prev, cur):
        notify(*message(bot, d, cur))
    try:
        health_step()
    except Exception as e:  # noqa: BLE001
        print("health", str(e)[:120], flush=True)
    try:
        STATE.write_text(json.dumps(cur))
    except OSError:
        pass
    return cur


def main():
    prev = load(STATE, None) or snapshot()
    if os.environ.get("NOTIFY_URL") or os.environ.get("SLACK_WEBHOOK_URL"):
        notify("quantdesk の通知を開始", "本番の利益・損失・送信・デプロイが出たら、すぐここに届きます。")
    while True:
        try:
            prev = step(prev)
        except Exception as e:  # noqa: BLE001
            print("step", str(e)[:200], flush=True)
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    main()

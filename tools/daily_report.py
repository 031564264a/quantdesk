"""毎日同じ項目の日誌（12-16 19:20、オーナー指示「あいかわさんと全く同じようにして」）。

あいかわさんは毎日同じ項目で日誌を書く（24 時間の損益・累計、本番と paper の体数・チェーン数、作業→paper→本番の歩留まり、
ラベル（稼ぎ方・継続性・相手の状態・競争相手・初期資金）ごとの黒字の割合、RPC、モデル別、100 万トークンあたりの収益）。
同じ項目を wiki の status/daily/<日付>.md に書く（その日のうちは上書き、日付が変わると新しいファイル）。wiki_digest.py から呼ぶ。
測っていない項目は「未計測」と書く（数字を作らない）。
"""
import json
import re
import time
from pathlib import Path

LABEL_TYPE = [("liq", "清算"), ("arb", "DEX 間裁定"), ("cycle", "DEX 間裁定"), ("keeper", "keeper"), ("harvest", "harvest"),
              ("auction", "オークション"), ("redeem", "償還"), ("fast", "速さ勝負"), ("atomic", "裁定"), ("scout", "調査"), ("u_", "計測")]


def label_type(name, manifest):
    m = re.search(r"labels:\s*\n\s*type:\s*(\S+)", manifest or "")
    if m:
        return m.group(1)
    for k, v in LABEL_TYPE:
        if k in name:
            return v
    c = re.search(r"\ncategory:\s*(\S+)", "\n" + (manifest or ""))
    return {"liquidation": "清算", "arbitrage": "DEX 間裁定", "keeper": "keeper", "measurement": "計測"}.get(c.group(1), c.group(1)) if c else "その他"


def label_of(manifest, key):
    m = re.search(rf"\n\s*{key}:\s*(\S+)", manifest or "")
    return m.group(1) if m else "未記入"


def pnl_lines(st, now):
    """本番の全部（単位の送る係 ai_live も含む）の、これまでと直近 24 時間の送信・利益・損失。元は status/pnl.json。読めなければ空。
    12-25 meta（P216）：日誌は live_*.stats_send だけを数え、単位の送信 29 回と 12-24 の取り消し（−1.83 ドル）が載っていなかった。"""
    try:
        d = json.loads((st / "pnl.json").read_text(encoding="utf-8"))
        s, t = d["sum"], float(d["t"])
        ev = [e for e in d["events"] if float(e["t"]) > now - 86400]
        add = lambda k: sum(float(e.get(k) or 0) for e in ev)  # noqa: E731
        p, lo = add("profit_usd"), add("loss_usd")
        # 12-30：受け取り（profit_usd）はガス代を引く前の数字。見出しは手取り（notes/2026-12-30-0300-structural-diagnosis.md）
        pr, ls, un = float(s.get("profit_usd") or 0), float(s.get("loss_usd") or 0), float(s.get("unsold_cost_usd") or 0)
        net = float(s["net_cash_usd"]) if s.get("net_cash_usd") is not None else pr - ls - un
        old = "" if now - t < 3600 else f"。**pnl.json が {(now - t) / 3600:.0f} 時間前から更新されていない**"
        return [f"- 24 時間：{p - lo:+.2f} ドル（利益 {p:.2f}・損失 {lo:.2f}・送信 {add('sent'):.0f} 回・デプロイ {add('deploys'):.0f} 回。損失はデプロイ代を含む。pnl.json の events の合計）{old}",
                f"- これまでの全部の本番（単位の送る係も含む）：**手取り {net:+.2f} ドル**（受け取り {pr:.2f}・ガス代とデプロイ代 {ls:.2f}・"
                f"売れずに持っている分 {un:.2f}）・送信 {int(s['sent'])} 回・デプロイ {int(s['deploys'])} 回"]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def report(root, st, board, now=None):
    now = now or time.time()
    day = time.strftime("%Y-%m-%d", time.gmtime(now + 9 * 3600))
    bots = root / "bots"
    units = []
    for d in sorted(bots.iterdir()) if bots.exists() else []:
        if not (d / "unit.py").exists():
            continue
        man = (d / "manifest.yaml").read_text() if (d / "manifest.yaml").exists() else ""
        v = board.get(d.name) or {}
        tot = v.get("totals") or {}
        pos = (tot.get("positive_verified") or 0) > 0 or (tot.get("positive") or 0) > 0 or (tot.get("observed_positive") or 0) > 0
        units.append({"name": d.name, "active": not (d / "DISABLED").exists(), "type": label_type(d.name, man),
                      "continuity": label_of(man, "continuity"), "counterpart": label_of(man, "counterpart"),
                      "competition": label_of(man, "competition"), "capital": label_of(man, "capital"),
                      "pos": pos, "verified": (tot.get("positive_verified") or 0) > 0,
                      "est": float(tot.get("est_net_usd") or tot.get("observed_est_net_usd") or 0)})
    live = []
    for f in sorted(st.glob("live_*.stats_send.json")):
        try:
            d = json.loads(f.read_text())
        except Exception:  # noqa: BLE001
            continue
        live.append({"name": f.name.split(".")[0][5:], "sent": d.get("sent", 0), "landed": d.get("landed", 0),
                     "reverted": d.get("reverted", 0), "profit": d.get("profit_usd_total"), "loss_today": d.get("loss_today_usd")})
    dry = len(list(st.glob("live_*.stats_dryrun.json")))
    act = [u for u in units if u["active"]]
    relay = {}
    try:
        relay = json.loads((st / "relay_stats.json").read_text())
    except Exception:  # noqa: BLE001
        pass
    by = {}
    for u in act:
        r = by.setdefault(u["type"], {"paper": 0, "pos": 0, "verified": 0})
        r["paper"] += 1
        r["pos"] += u["pos"]
        r["verified"] += u["verified"]
    fails = {}
    for v in board.values():
        for k, n in ((v.get("totals") or {}).get("fail_by_kind") or {}).items():
            fails[k] = fails.get(k, 0) + n
    profit = sum(x["profit"] or 0 for x in live)
    # 12-18 meta：stats_send の profit_usd_total を書かない bot（morpho_hold_base）があり、日誌が「+0.00」で pnl.json（0.13）と食い違った。
    # 損益の元は pnl.json（status/pnl.json の sum）。あればそれを使い、利益・損失を分けて書く（利益は含み益を含む）。
    pnl_line = None
    try:
        s = json.loads((st / "pnl.json").read_text()).get("sum") or {}
        p, lo = float(s.get("profit_usd") or 0), float(s.get("loss_usd") or 0)
        cash = f"。**現金の損益 {float(s['net_cash_usd']):+.2f} ドル**（売れていない担保 {float(s.get('unsold_cost_usd') or 0):.2f} ドルを 0 と数える）" if "net_cash_usd" in s else ""
        pnl_line = f"- 累計：{p - lo:+.2f} ドル（利益 {p:.2f}・損失 {lo:.2f}、pnl.json。利益は持ち高の含み益を含む）{cash}"
    except Exception:  # noqa: BLE001
        pass
    lines = [f"# 日誌 {day}（{time.strftime('%H:%M', time.gmtime(now + 9 * 3600))} JST 更新、毎日同じ項目）", "",
             "## 損益（本番）",
             (pnl_line or f"- 累計：{profit:+.2f} ドル") + f"（単位を除く本番 bot の送信 {sum(x['sent'] for x in live)} 回・成功 {sum(x['landed'] for x in live)} 回・取り消し {sum(x['reverted'] for x in live)} 回）",
             *(pnl_lines(st, now) or ["- 24 時間：未計測（pnl.json が読めない）"]), "",
             "## 体数",
             f"- 本番：{len(live)} 体（送信モード）＋試し打ち {dry} 体",
             f"- paper：{len(act)} 体が稼働（止めたもの {len(units) - len(act)} 体）",
             f"- paper でプラスが出た：{sum(u['pos'] for u in act)} 体（同じ取引の試算で確かめたもの {sum(u['verified'] for u in act)} 体）", "",
             "## ラベル別（稼ぎ方）：paper → プラス → 確かめた", "| 稼ぎ方 | paper | プラス | 確かめた |", "|---|---|---|---|"]
    for k, r in sorted(by.items(), key=lambda x: -x[1]["paper"]):
        lines.append(f"| {k} | {r['paper']} | {r['pos']} | {r['verified']} |")
    unl = sum(1 for u in act if u["continuity"] == "未記入")
    lines += ["", f"- 継続性（一回きり／常にある）・相手の状態（旧世代・停止／active）・競争相手（いない／いる）・初期資金（フラッシュ／自己資金）："
              f"manifest の labels に書く。未記入 {unl} / {len(act)} 体", "",
              "## RPC",
              f"- 提供元 {len(relay.get('providers') or [])}・キャッシュ命中 {relay.get('cache_hits', '未計測')}・分割 {relay.get('log_splits', 0)}",
              "", "## 取れなかった理由（多い順）"]
    for k, n in sorted(fails.items(), key=lambda x: -x[1])[:8]:
        lines.append(f"- {k}：{n}")
    lines += ["", "## モデル別・100 万トークンあたりの収益", "- 未計測（作り手ごとのトークン使用量の記録が無い）"]
    out = st / "daily"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{day}.md").write_text("\n".join(lines) + "\n")
    return day

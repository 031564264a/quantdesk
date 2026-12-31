"""毎日同じ項目の日誌（12-16 19:20、オーナー指示「あいかわさんと全く同じようにして」）。

あいかわさんは毎日同じ項目で日誌を書く（24 時間の損益・累計、本番と paper の体数・チェーン数、作業→paper→本番の歩留まり、
ラベル（稼ぎ方・継続性・相手の状態・競争相手・初期資金）ごとの黒字の割合、RPC、モデル別、100 万トークンあたりの収益）。
同じ項目を wiki の status/daily/<日付>.md に書く（その日のうちは上書き、日付が変わると新しいファイル）。wiki_digest.py から呼ぶ。
測っていない項目は「未計測」と書く（数字を作らない）。12-31 監査で、体数・送信の数・デプロイ代の数え方を直した（notes/2026-12-31-0330-audit-check.md）。
"""
import importlib.util
import json
import re
import time
from pathlib import Path

_s = importlib.util.spec_from_file_location("pnl_watch_daily", Path(__file__).with_name("pnl_watch.py"))
pnl_watch = importlib.util.module_from_spec(_s)
_s.loader.exec_module(pnl_watch)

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
    """本番の全部（単位の送る係・清算 bot の契約も含む）の、直近 24 時間とこれまで。元は status/pnl.json（tools/pnl_watch.py）。読めなければ空。
    売買の損益・デプロイ代・売れ残りを分けて書く（12-31 オーナー「デプロイ代は損失に入れないで。別で表示して」）。"""
    try:
        d = json.loads((st / "pnl.json").read_text(encoding="utf-8"))
        v, t = d["view"], float(d["t"])
        rows = [pnl_watch.parts(e) for e in d["events"] if float(e["t"]) > now - 86400 and e.get("bot") not in pnl_watch.HOLD]
        win, lose, dep, n, k = (sum(r[x] or 0 for r in rows) for x in ("win_usd", "lose_usd", "deploy_usd", "sent", "deploys"))
        old = "" if now - t < 3600 else f"。**pnl.json が {(now - t) / 3600:.0f} 時間前から更新されていない**"
        return [f"- 24 時間：売買 {win - lose:+.2f} ドル（利益 {win:.2f}・失敗のガス代 {lose:.2f}・送信 {n:.0f} 回）・デプロイ代 {dep:.2f} ドル（{k:.0f} 回）{old}",
                f"- これまでの全部：**手取り {v['net_usd']:+.2f} ドル**（売買 {v['trade_usd']:+.2f}〔成功 {v['landed']}・取り消し {v['reverted']}〕、"
                f"デプロイ代 −{v['deploy_usd']:.2f}〔契約 {v['deploys']} 本。実際に払った額〕、売れずに持っている分 −{v['unsold_usd']:.2f}）"]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def standing(st):
    """常駐の本番 bot（live/bots）の、これまでの送信の数。市場ごとに分かれた記録は足し合わせる。"""
    n = dict.fromkeys(("sent", "landed", "reverted"), 0)
    for f in sorted(st.glob("live_*.stats_send.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for p in [d] if "sent" in d else [v for v in d.values() if isinstance(v, dict)]:
            for k in n:
                n[k] += p.get(k) or 0
    return n


def running(st):
    """いま動いている本番 bot（qd-live-*）・試し打ち（qd-bot-*）の名前。services.txt が読めなければ None。"""
    try:
        t = (st / "services.txt").read_text(encoding="utf-8")
    except OSError:
        return None
    on = [ln.split()[0] for ln in t.splitlines() if re.match(r"qd-(live|bot)-\S+\.service active", ln)]
    return [x for x in on if x.startswith("qd-live-")], [x for x in on if x.startswith("qd-bot-")]


def only_units(root):
    """動かす単位の一覧（live/only_units.txt）。{名前: 送るなら True、試算だけなら False}。無い・空なら {}（全部を動かす）。"""
    try:
        rows = [ln.split("#")[0].strip() for ln in (Path(root) / "live" / "only_units.txt").read_text(encoding="utf-8").splitlines()]
    except OSError:
        return {}
    return {r.removeprefix("paper:"): not r.startswith("paper:") for r in rows if r}


def market_lines(st, now):
    """市場の観測（tools/observe_liq.py の日ごとの記録）：きのうときょう。取り逃しの上限＝他人が取った清算のうち、12 秒以上残っていた分。"""
    try:
        days = json.loads((st / "liq_days.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        days = {}
    out = []
    for word, t in (("きのう", now - 86400), ("きょう", now)):
        d = days.get(time.strftime("%Y-%m-%d", time.gmtime(t + 9 * 3600)))
        if not d:
            out.append(f"- {word}：未計測")
            continue
        top = "・".join("%s %.2f" % (k, v["left12_usd"]) for k, v in [x for x in d["markets"].items() if x[1]["left12_usd"] > 0][:3])
        gap = sorted(d["gaps_h"].items(), key=lambda x: -x[1])
        far = "・".join("%s %g 時間" % x for x in gap[:3])
        out.append(f"- {word}：清算 {d['n']} 件（額まで測れた {d['looked']} 件）・全体の利益 {d['net_usd']:.2f} ドル・12 秒以上残っていた {d['left12_usd']:.2f} ドル"
                   + (f"（{top}）" if top else "") + f"・60 秒以上 {d['left60_usd']:.2f} ドル・まだ測れていない件の上乗せ {d['unseen_usd']:.2f} ドル・読めていない所 {len(gap)}"
                   + (f"（{far}）" if far else ""))
    return out


def seen_lines(act):
    """いま動かしている単位の見直し（12-31、2 つ目の監査の 2.2）：機会を 1 回でも見たものと、まだ 0 回のもの。30 日 0 回なら一覧から外す提案を書く。"""
    if not act:
        return []
    some = sorted((u for u in act if u["opp"]), key=lambda u: (-u["ok"], -u["opp"]))
    none = [u["name"] for u in act if not u["opp"]]
    return [f"- 稼働中のうち、機会を 1 回でも見たもの {len(some)} 本（これまでの回数・そのうち試算でプラスを確かめた回数）："
            + ("・".join(f"{u['name']} {u['opp']}・{u['ok']}" for u in some) or "なし"),
            f"- まだ機会が 0 回のもの {len(none)} 本（置いてから 30 日で 0 回なら、一覧から外す提案を書く）：" + ("・".join(none) or "なし")]


def report(root, st, board, now=None):
    now = now or time.time()
    day = time.strftime("%Y-%m-%d", time.gmtime(now + 9 * 3600))
    bots, only = root / "bots", only_units(root)
    units = []
    for d in sorted(bots.iterdir()) if bots.exists() else []:
        if not (d / "unit.py").exists():
            continue
        man = (d / "manifest.yaml").read_text() if (d / "manifest.yaml").exists() else ""
        v = board.get(d.name) or {}
        tot = v.get("totals") or {}
        pos = (tot.get("positive_verified") or 0) > 0 or (tot.get("positive") or 0) > 0 or (tot.get("observed_positive") or 0) > 0
        # 12-31 監査：前は DISABLED の印が無ければ「稼働」と数え、33 本しか動いていない時に 222 体と書いていた。
        # 動かす一覧があるときは、一覧にあり、2 時間以内に 1 回でも回り切った単位だけを数える
        on = not (d / "DISABLED").exists() and (not only or d.name in only and now - (v.get("last_ok") or 0) < 7200)
        units.append({"name": d.name, "active": on, "send": only.get(d.name, True), "type": label_type(d.name, man),
                      "continuity": label_of(man, "continuity"), "counterpart": label_of(man, "counterpart"),
                      "competition": label_of(man, "competition"), "capital": label_of(man, "capital"),
                      "pos": pos, "verified": (tot.get("positive_verified") or 0) > 0,
                      "opp": int(tot.get("opportunities") or 0), "ok": int(tot.get("positive_verified") or 0),
                      "est": float(tot.get("est_net_usd") or tot.get("observed_est_net_usd") or 0)})
    n, svc = standing(st), running(st)
    lost = n["sent"] - n["landed"] - n["reverted"]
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
    for v in (board.get(u["name"]) or {} for u in act):
        for k, c in ((v.get("totals") or {}).get("fail_by_kind") or {}).items():
            fails[k] = fails.get(k, 0) + c
    lines = [f"# 日誌 {day}（{time.strftime('%H:%M', time.gmtime(now + 9 * 3600))} JST 更新、毎日同じ項目）", "",
             "## 損益（本番）",
             *(pnl_lines(st, now) or ["- 24 時間・これまで：未計測（pnl.json が読めない）"]),
             f"- 上のうち、常駐の本番 bot（止めたものも含む）：送信 {n['sent']} 回・成功 {n['landed']} 回・取り消し {n['reverted']} 回" + (f"・ブロックに入らず {lost} 回" if lost else ""), "",
             "## 体数",
             "- 常駐の本番 bot：" + ("未計測（services.txt が読めない）" if svc is None else f"{len(svc[0])} 体（{'・'.join(svc[0]) or 'なし'}）＋試し打ち {len(svc[1])} 体"),
             f"- 単位：{len(act)} 本が稼働（本番 {sum(u['send'] for u in act)}・試算だけ {sum(not u['send'] for u in act)}。止めたもの {len(units) - len(act)} 本）",
             f"- 稼働中の単位のうち、試算でプラスが出たことがある：{sum(u['pos'] for u in act)} 本（同じ取引の試算で確かめたもの {sum(u['verified'] for u in act)} 本）",
             *seen_lines(act), "",
             "## 市場の観測（清算。読むだけで送らない）", *market_lines(st, now), "",
             "## ラベル別（稼ぎ方）：稼働中 → プラス → 確かめた", "| 稼ぎ方 | 稼働中 | プラス | 確かめた |", "|---|---|---|---|"]
    for k, r in sorted(by.items(), key=lambda x: -x[1]["paper"]):
        lines.append(f"| {k} | {r['paper']} | {r['pos']} | {r['verified']} |")
    unl = sum(1 for u in act if u["continuity"] == "未記入")
    fast = [f"- いちばん速い口（{p['name']}。送る直前の確かめ専用）：" + ("月の無料枠が切れている" if p["daily"].get("out") else "使える") + f"・今日 {p['daily'].get('used', 0):,} 回／上限 {p['daily'].get('max', 0):,} 回"
            for p in relay.get("providers") or [] if p.get("daily")]      # 12-31
    lines += ["", f"- 継続性（一回きり／常にある）・相手の状態（旧世代・停止／active）・競争相手（いない／いる）・初期資金（フラッシュ／自己資金）："
              f"manifest の labels に書く。未記入 {unl} / {len(act)} 体", "",
              "## RPC",
              f"- 提供元 {len(relay.get('providers') or [])}・キャッシュ命中 {relay.get('cache_hits', '未計測')}・分割 {relay.get('log_splits', 0)}", *fast,
              "", "## 取れなかった理由（稼働中の単位の、これまでの合計。多い順）"]
    for k, c in sorted(fails.items(), key=lambda x: -x[1])[:8]:
        lines.append(f"- {k}：{c}")
    lines += ["", "## モデル別・100 万トークンあたりの収益", "- 未計測（作り手ごとのトークン使用量の記録が無い）"]
    out = st / "daily"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{day}.md").write_text("\n".join(lines) + "\n")
    return day

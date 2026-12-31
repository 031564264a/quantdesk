#!/usr/bin/env python3
"""wiki の要約を作る（qd-sync が 15 分ごとに、サーバーで実行。12-16 06:30 Opus、オーナー指示「1〜6 を是正」）。

作るもの（すべて wiki/status/）：
  markets.json / markets.md … 清算の市場の表（tools/observe_liq.py の 24 時間）。清算者の数・遅くても取れた割合・狙う市場の印
  cards.json                … 機会カード。作り手（Codex・無料 AI）はこれを 1 枚ずつ型（agents/templates/code/registry.json）に当てはめる
  calibration.json          … paper の推定 → 同じ取引の試算 → 本番の着地の歩留まり、型×チェーン別の成績
  STATUS.md                 … 毎回読む固定の文脈（3,000 字以内）。agents/context.md の「固定」

読むだけ。取引は送らない。外部への通信はしない（サーバーの手元のファイルだけ）。
"""
import ast
import importlib.util
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
ST = ROOT / "wiki" / "status"
NOW = time.time()

# 狙う市場の選び方（12-16 06:40 改定：決め打ちのしきい値（清算者 2 人以下・遅い割合 30%）は測らずに決めた値だったのでやめる）。
# あいかわさん 10/20：競争相手がいない機会の歩留まり 66%、いる機会 27%。→ 点数 = 純益 ×（遅くても取れた割合＋0.1）÷ 清算者の数 で並べ、
# 純益プラス・2 件以上の市場の上位 TARGET_TOP を狙う。どれが当たったかは cards の pushed と試し打ちの sim_ok で後から確かめ、点数の式を直す。
TARGET_TOP = 6
MIN_COUNT = 2
# 12-16 07:45 オーナー指示「Arbitrum・Ethereum・HyperEVM に絞る」：狙う市場とカード（作り手が当てはめるもの）はこの 3 チェーンだけ。
# 市場の表そのものは全チェーンを載せる（比べるため）。外すときは空の集合にする。
FOCUS_CHAINS = set()   # 12-16 19:13 オーナー指示「（あいかわさんと）全く同じようにして」：絞り込みを外す（あいかわさんは約 90 チェーン）


def in_focus(chain):
    return not FOCUS_CHAINS or chain in FOCUS_CHAINS


def jst(t=None):
    return time.strftime("%m-%d %H:%M", time.gmtime((t or NOW) + 9 * 3600))


def load(p, default=None):
    try:
        return json.loads(Path(p).read_text())
    except Exception:  # noqa: BLE001
        return default


OLD_SEC = 86400      # これより前に測った数字を「いま」として使わない（12-31 監査：4 日前に止まった計測が、いまの市場の表に見えていた）


def seen_at(b, unit):
    """その単位が最後に測れた時刻（unix 秒）。分からなければ None。"""
    t = (b.get(unit) or {}).get("last_ok")
    return float(t) if t else None


def measured(t):
    """表の題に付ける「いつの数字か」。"""
    if not t:
        return "測った時刻は不明"
    return f"測ったのは {jst(t)} JST まで" + (f"。**計測は {(NOW - t) / 86400:.0f} 日前から止まっていて、いまの値ではない**" if NOW - t > OLD_SEC else "")


def board():
    b = {}
    for f in ("runner.scoreboard.json", "runner_ds.scoreboard.json"):
        d = load(ST / f, {})
        b.update((d or {}).get("board", {}))
    o = load(ROOT / "data" / "observe" / "latest.json", {}) or {}      # 12-31：市場の観測は runner ではなく tools/observe_liq.py が約 6 分おきに測る
    if o.get("summary_24h") is not None and o.get("updated", 0) > (seen_at(b, "u_liq_missed") or 0):
        b["u_liq_missed"] = {"latest": o, "last_ok": o["updated"]}
    return b


def sources():
    """市場の観測が読む市場（アドレス）の一覧。単位のコードは動かさず、書いてある値だけを読む（12-31）。読めなければ空。"""
    try:
        for n in ast.parse((ROOT / "bots" / "u_liq_missed" / "unit.py").read_text(encoding="utf-8")).body:
            if isinstance(n, ast.Assign) and [getattr(t, "id", "") for t in n.targets] == ["SOURCES"]:
                return {x["id"]: x for x in ast.literal_eval(n.value)}
    except Exception:  # noqa: BLE001
        pass
    return {}


def covered_liq_aave():
    """本番用 liq_flash_l2 が既に見ている Aave 系の市場（(チェーン, プール) の組。プールのアドレスはチェーンをまたいで同じことがある）。"""
    out = set()
    try:
        sp = importlib.util.spec_from_file_location("lfl2", ROOT / "live" / "bots" / "liq_flash_l2" / "bot.py")
        m = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(m)
        for k, v in {**m.CHAINS, **m.load_targets(ROOT / "live" / "bots" / "liq_flash_l2" / "targets.json")}.items():
            out.add((k.split("@")[0], v["pool"].lower()))
    except Exception:  # noqa: BLE001
        pass
    return out


def markets(b, srcs):
    s = ((b.get("u_liq_missed") or {}).get("latest") or {}).get("summary_24h") or {}
    at = seen_at(b, "u_liq_missed")
    rows = []
    for mid, v in s.items():
        if not isinstance(v, dict) or not v.get("count"):
            continue
        n_liq = v.get("n_liquidators") or len(v.get("top_liquidators") or [])
        slow = v.get("slow_share")
        if slow is None and v.get("speed"):   # 古い集計（slow_share が無い）でも速さの内訳から出す
            sp = v["speed"]
            chk = sum(c for k, c in sp.items() if k not in ("not_checked", "unknown"))
            slow = round(sum(c for k, c in sp.items() if k in (">300s", "60s+")) / chk, 2) if chk else None
        # 12-16 14:20：署名で見つけた市場（決め打ちの一覧に無い）は、集計に付いたチェーン・種類・アドレスを使う
        src = srcs.get(mid) or {"chain": v.get("chain"), "kind": v.get("kind"), "addr": v.get("addr"), "native": None}
        ok = v.get("count", 0) >= MIN_COUNT and (v.get("net_pos_usd") or 0) > 0 and in_focus(src.get("chain"))
        # 12-20（要因 2）：手持ちの資金で担保を持ったままの清算と、残った額が見込みの 2 割未満の清算は、狙う点数に入れない
        real_net = max(0.0, (v.get("net_pos_usd") or 0) - (v.get("slow_self_funded_net_usd") or 0) - (v.get("slow_unrealized_net_usd") or 0))
        score = round(real_net * ((slow or 0) + 0.1) / max(1, n_liq), 3) if ok else 0.0
        target = False
        rows.append({"market": mid, "chain": src.get("chain"), "kind": src.get("kind"), "addr": src.get("addr"),
                     "native": src.get("native"), "count_24h": v["count"], "net_pos_usd": v.get("net_pos_usd"),
                     "max_net_usd": v.get("max_net_usd"), "n_liquidators": n_liq, "slow_share": slow,
                     "slow_catchable_net_usd": v.get("slow_catchable_net_usd"),
                     # 12-31：12 秒以上、取れる状態が続いた分（いまの bot は 1〜8 秒でブロックに入る）と、詳しく見られた件数
                     "open12": v.get("open12", 0), "open12_net_usd": v.get("open12_net_usd", 0.0), "detailed": v.get("detailed"),
                     "slow_self_funded_net_usd": v.get("slow_self_funded_net_usd"),
                     "slow_unrealized_net_usd": v.get("slow_unrealized_net_usd"), "bad_debt": v.get("bad_debt"),
                     "top_liquidators": [x["addr"] for x in (v.get("top_liquidators") or [])[:3]],
                     "evidence": v.get("evidence") or [], "routes": v.get("routes") or {}, "price_suspect": v.get("price_suspect", 0),
                     "score": score, "target": bool(target), "observed_at": at and int(at)})
    rows.sort(key=lambda r: -r["score"])
    for r in rows[:TARGET_TOP]:
        r["target"] = r["score"] > 0
    return rows


def builder_attempts():
    """カードごとの作り手の結果（直近 24 時間）。同じカードで 2 回 skip・rejected なら止める（見送りの記憶）。"""
    out = {}
    for f in (ROOT / "agents" / "cardfill_log.jsonl",):
        if not f.exists():
            continue
        for line in f.read_text().splitlines()[-500:]:
            try:
                j = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            if NOW - j.get("ts", 0) > 86400 or not j.get("card"):
                continue
            o = out.setdefault(j["card"], {"skip": 0, "rejected": 0, "pushed": 0, "last": None})
            r = j.get("result", "")
            if r in ("skip", "rejected", "pushed"):
                o[r] += 1
            o["last"] = j.get("reason") or r
    return out


def off_chains():
    """live/limits.yaml の max_gas_gwei に 0 と書いたチェーン（本番に出さない）。表に無いチェーンは出してよい（12-22 オーナー指示）。"""
    m = re.search(r"^max_gas_gwei:\s*\{([^}]*)\}", (ROOT / "live" / "limits.yaml").read_text(encoding="utf-8"), re.M)
    return {k for k, v in re.findall(r"([\w-]+)\s*:\s*([0-9.]+)", m.group(1) if m else "") if float(v) == 0}


def unit_pools():
    """もう単位がある (チェーン, 番地) → 単位の名前。bots/*/unit.py に出てくる番地と、チェーンの名前で見る（測るだけの単位は除く）。"""
    out = {}
    for f in sorted((ROOT / "bots").glob("*/unit.py")):
        if f.parent.name.startswith("u_") or "scout" in f.parent.name:
            continue
        s = f.read_text(encoding="utf-8", errors="replace").lower()
        names = set(re.findall(r"[\"']([a-z][a-z0-9-]{1,20})[\"']", s))
        for a in set(re.findall(r"0x[0-9a-f]{40}\b", s)):
            for c in names:
                out.setdefault((c, a), f.parent.name)
    return out


def cards(mrows, b, registry):
    covered, made = covered_liq_aave(), unit_pools()
    off = off_chains()
    att = builder_attempts()
    out = []
    # 12-16 06:50 オーナー指示「チェーンを増やして」：狙う市場（点数の上位）だけでなく、清算が 1 件以上あった Aave 系の市場はすべてカードにする
    # （試し打ちに足して、本当に取れるかを eth_call で確かめる方が、点数で選ぶより確か）。並びは点数順＝作り手が上から当てはめる。
    for r in mrows:
        if not r["addr"] or not in_focus(r["chain"]) or not (r["target"] or (r["kind"] in ("aave", "aave_auto") and r["count_24h"] >= 1)):
            continue
        tpl = {"aave": "liq_aave_fork", "aave_auto": "liq_aave_fork", "aave2": "liq_aave_v2", "morpho": "liq_morpho", "morpho_auto": "liq_morpho",
               "comp2": "liq_comp2", "comet": "liq_comet", "euler": "liq_euler"}.get(r["kind"], "liq_morpho")
        cid = f"{tpl}:{r['market']}"
        a = att.get(cid, {})
        if tpl == "liq_aave_fork" and (r["chain"], r["addr"].lower()) in covered:
            status = "covered"
        elif (r["chain"], r["addr"].lower()) in made:
            status = "has_unit"         # 12-31 監査：「作れる」13 枚のうち 9 枚は、もう単位があった
        elif r.get("observed_at") and NOW - r["observed_at"] > OLD_SEC:
            status = "stale"            # 測ったのが 1 日より前：いまもあるか分からない
        elif (r["net_pos_usd"] or 0) < 0.01:
            status = "no_profit"        # 清算はあるが、取った人の純益が 0
        elif registry.get(tpl, {}).get("status") != "ready":
            status = "needs_template"
        elif a.get("skip", 0) + a.get("rejected", 0) >= 2:
            status = "blocked"          # 2 回見送り・却下：同じ理由で作り直させない。探索（Opus）に回す
        else:
            status = "ready"
        out.append({"id": cid, "template": tpl, "status": status, "chain": r["chain"], "market": r["market"],
                    "pool": r["addr"], "wnative": r["native"], "unit": made.get((r["chain"], r["addr"].lower())), "observed_at": r.get("observed_at"), "count_24h": r["count_24h"], "net_pos_usd": r["net_pos_usd"],
                    "n_liquidators": r["n_liquidators"], "slow_share": r["slow_share"], "liquidators": r["top_liquidators"],
                    "evidence": r["evidence"][:2], "attempts": a or None,
                    # 12-16 14:20：まねる相手の換金ルート（受領書から。清算回数の多い順に 2 人）
                    "routes": dict(sorted(r.get("routes", {}).items(), key=lambda kv: -kv[1].get("n", 0))[:2]),
                    "live_allowed": r["chain"] not in off})
    # 稼ぎ手（u_earner_follow の copyable、u_earner_verify の plausible）：まだ型が無いので Opus の深掘りに回す
    fol = ((b.get("u_earner_follow") or {}).get("latest") or {})
    ver = (((b.get("u_earner_verify") or {}).get("latest") or {}).get("cumulative") or {})
    # 12-16 14:05 オーナー指示「プラスになっていた時点で真似する」：確かめで 1 件でもプラスだった稼ぎ手（plausible）はすべてカードにする
    # 12-16 14:10：u_copy_replay が「同じ呼び出しを自分から出してもプラス」とした稼ぎ手は最優先のカード（型 copy_call）
    rep = ((b.get("u_copy_replay") or {}).get("latest") or {})
    for c in rep.get("copy_ok") or []:
        if FOCUS_CHAINS and c.get("chain") not in FOCUS_CHAINS:
            continue
        out.insert(0, {"id": f"copy_call:{c['note']}", "template": "copy_call",
                       "status": "ready" if registry.get("copy_call", {}).get("status") == "ready" else "needs_template",
                       "chain": c.get("chain"), "note": f"notes/earners/{c['note']}", "target": c.get("to"), "selector": c.get("sel"),
                       "copy_net_usd": c.get("net_usd"), "evidence": c.get("txs"), "live_allowed": c.get("chain") not in off})
    # 12-16 14:25：プロトコルのイベントで裏付けのある稼ぎ手だけをカードにする（スワップだけの「受け取り − 支払い」は入金・ブリッジが混ざる）
    notes = list(dict.fromkeys(ver.get("plausible_evented") or []))
    for note in notes[:60]:
        if FOCUS_CHAINS and note.split("-")[0] not in FOCUS_CHAINS:
            continue
        out.append({"id": f"earner:{note}", "template": None, "status": "needs_template", "note": f"notes/earners/{note}"})
    return out


def calibration(b):
    """歩留まり：paper の推定プラス → 同じ取引の試算がプラス → 本番の着地。型×チェーン別の成績。"""
    est_pos = [k for k, v in b.items() if (v.get("totals", {}).get("positive") or 0) > 0 and "scout" not in k and not k.startswith("u_")]
    verified = [k for k, v in b.items() if (v.get("totals", {}).get("positive_verified") or 0) > 0]
    reporting = [k for k, v in b.items() if "positive_verified" in v.get("totals", {}) or "fail_by_kind" in v.get("totals", {})]
    not_reporting = [k for k in est_pos if k not in reporting]
    live = {}
    for f in ST.glob("live_*.stats_*.json"):
        d = load(f, {}) or {}
        parts = [d] if "blocks" in d else [v for v in d.values() if isinstance(v, dict) and "blocks" in v]
        live[f.name.replace(".json", "")] = {k: sum(p.get(k, 0) or 0 for p in parts) for k in ("candidates", "sim_ok", "sim_positive", "sent", "landed", "reverted")}
    groups = {}
    for k, v in b.items():
        if k.startswith("u_"):
            continue
        typ = "scout" if "scout" in k else next((t for t in ("liq", "arb", "backrun", "bridged", "keeper", "xvenue", "cross_venue", "repeat_call", "copy")
                                                 if t in k), "other")
        chain = next((c for c in k.split("_")[1:] if c in ("base", "polygon", "arbitrum", "optimism", "ethereum", "bsc", "sonic", "gnosis",
                                                           "avalanche", "linea", "scroll", "unichain", "zksync", "mantle", "celo", "ink",
                                                           "soneium", "plasma", "fantom")), "multi")
        g = groups.setdefault(f"{typ}:{chain}", {"units": 0, "runs": 0, "opportunities": 0, "positive": 0, "positive_verified": 0, "errors": 0})
        t = v.get("totals", {})
        g["units"] += 1
        g["runs"] += v.get("runs", 0) or 0
        for x in ("opportunities", "positive", "positive_verified", "errors"):
            g[x] += t.get(x, 0) or 0
    for g in groups.values():
        g["stop_candidate"] = g["runs"] >= 200 and g["opportunities"] == 0   # 型×チェーンで機会 0：型ごと止める候補
    sp = sum(v.get("sim_positive", 0) for v in live.values())
    sent = sum(v.get("sent", 0) for v in live.values())
    landed = sum(v.get("landed", 0) for v in live.values())
    funnel = {"paper_est_positive_units": len(est_pos), "paper_verified_units": len(verified),
              "units_reporting_verified": len(reporting), "est_positive_not_reporting": not_reporting[:30],
              "live_sim_positive": sp, "live_sent": sent, "live_landed": landed,
              "est_to_verified": round(len(verified) / len(est_pos), 3) if est_pos else None,
              "verified_to_landed": round(landed / sp, 3) if sp else None}
    verdict = (f"判断できない：推定プラスの単位 {len(not_reporting)} 個が、同じ取引の試算（sim_positive_step）をまだ報告しない。"
               "直すか止める。それまでは本番用の試し打ち（live_*.stats_dryrun の sim_positive）で判断する" if est_pos and len(not_reporting) == len(est_pos) else
               "paper が緩すぎる（推定プラスの単位のうち、同じ取引の試算でもプラスは " + f"{len(verified)}/{len(est_pos)}）"
               if est_pos and len(verified) / len(est_pos) < 0.2 else
               "本番の着地が少ない（試算プラスに対して着地 " + f"{landed}/{sp}）" if sp and landed / sp < 0.3 else "目立つずれなし")
    # 12-30（notes/2026-12-30-0300-structural-diagnosis.md）：前の判断は、清算をやめた常駐 bot の古い数字（試算プラス 45・着地 1）で
    # 「本番の着地が少ない」と毎回出していた。実績に近かった paper の数字は「後のブロックでも残ったプラス」だけなので、それと手取りを先に見る。
    kept_units = [k for k, v in b.items() if (v.get("totals", {}).get("kept_verified") or 0) > 0]
    kept_usd = round(sum(float(v.get("totals", {}).get("est_net_kept_usd") or 0) for v in b.values()), 2)
    pnl = (load(ST / "pnl.json", {}) or {}).get("sum") or {}
    net = pnl.get("net_cash_usd")
    funnel.update({"paper_kept_units": len(kept_units), "paper_kept_usd": kept_usd, "net_cash_usd": net,
                   "all_sent": pnl.get("sent"), "all_deploys": pnl.get("deploys")})
    if net is not None and float(net) <= 0 and kept_usd < 10:
        verdict = (f"取れる額そのものが小さい：本番の手取り {float(net):+.2f} ドル、paper で後のブロックでも残ったプラスは合計 {kept_usd:.2f} ドル"
                   f"（{len(kept_units)} 本）。数を増やす・速くする前に、見込みの票（agents/process.md 2）で取れる額を測る")
    return {"updated": int(NOW), "funnel": funnel, "verdict": verdict, "live": live, "groups": groups}


def problems_top(n=5):
    out = []
    for line in (ROOT / "notes" / "problems.md").read_text().splitlines():
        if not line.startswith("| P"):
            continue
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if c[-1].startswith(("open", "fixing")):
            out.append(f"{c[0]} {c[1][:70]}（{c[-1].split('。')[0][:12]}）")
    return out[-n:]


def services():
    t = (ST / "services.txt").read_text() if (ST / "services.txt").exists() else ""
    live = [l.split()[0] for l in t.splitlines() if l.startswith("qd-live-")]
    builders = [l for l in t.splitlines() if "builder.timer" in l]
    return live, builders


def last_builder(n=3):
    out = []
    for f, who in ((ROOT / "agents" / "cardfill_log.jsonl", "card"), (ROOT / "agents_cx" / "builder_log.jsonl", "codex"),
                   (ROOT / "agents_ds" / "builder_log.jsonl", "free")):
        if f.exists():
            for line in f.read_text().splitlines()[-n:]:
                try:
                    j = json.loads(line)
                except Exception:  # noqa: BLE001
                    continue
                out.append(f"{who} {jst(j.get('ts'))} {j.get('llm', '')} {j.get('result') or j.get('error', '')} {str(j.get('card') or j.get('name') or '')[:40]}")
    return out


def wiki_usage():
    """作り手（cardfill）に渡した wiki のページの数と、notes の全ページ数。書くだけで読まれないページを数で見る。"""
    used = set()
    f = ROOT / "agents" / "cardfill_log.jsonl"
    if f.exists():
        for line in f.read_text().splitlines()[-1000:]:
            try:
                j = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            if NOW - j.get("ts", 0) <= 86400:
                used.update(j.get("context_pages") or [])
    total = sum(1 for _ in (ROOT / "notes").rglob("*.md"))
    return f"渡したページ {len(used)} / notes の全ページ {total}"


def health_lines():
    """12-17 01:25：本番の健康診断（tools/live_health.py）。問題があれば先頭近くに出す。12-31：オーナーの操作が要らないものは、要対応と分けて出す。"""
    try:
        rep = json.loads((ST / "live_health.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    hp = rep.get("problems") or []
    return ["- 健康診断：" + ("問題なし" if not hp else "**要対応** " + "／".join(
        f"{x.get('bot')}{'@' + x['chain'] if x.get('chain') else ''} {x['kind']}（{x['detail']}）" for x in hp[:6])),
        *[f"- お知らせ（オーナーの操作は要らない）：{x['detail']}" for x in (rep.get("notes") or [])[:3]]]


def status_md(mrows, cds, cal):
    live, builders = services()
    lines = [f"# STATUS（{jst()} JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）", "",
             "## 決まり（全文は CLAUDE.md。要点の 1 枚は agents/rules.md）",
             "- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。",
             "- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。",
             "- 進め方は agents/process.md（12-30）：目的の数字は手取りと「取れたはずの額」。新しい単位は見込みの票（tools/prospect.py）が通ってから。",
             "- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。",
             "- 狙うチェーン：" + ("・".join(sorted(FOCUS_CHAINS)) + "。カードと新しい bot はここだけ。" if FOCUS_CHAINS else "すべて（12-22 オーナー指示。絞り込み・優先なし）。"), "",
             "## 本番（実資金）", "- サービス：" + (", ".join(live) or "なし")]
    lines += health_lines()
    on, off = {x.removeprefix("qd-live-").removesuffix(".service").replace("-", "_") for x in live}, []
    for k, v in cal["live"].items():
        if "send" in k:
            name = k.replace("live_", "").replace(".stats_send", "")
            if name in on:
                lines.append(f"- {name}：候補 {v['candidates']}・試算プラス {v['sim_positive']}・送信 {v['sent']}・着地 {v['landed']}（これまでの合計。休ませた市場の分も含む）")
            else:
                off.append(name)
    if off:
        lines.append("- 止めてある本番 bot：" + ", ".join(off))
    try:   # 12-25 meta（P216）：上の行は常駐の本番 bot だけ。単位の送る係（ai_live）も含む損益を出す
        import daily_report
        lines += daily_report.pnl_lines(ST, NOW)
    except ImportError:
        pass
    f = cal["funnel"]
    lines += ["", "## 歩留まり（calibration.json。paper の合計 est_net_usd は判断に使わない：agents/process.md 8）",
              f"- paper（止めた単位も含む、これまでの全部）：推定プラスの単位 {f['paper_est_positive_units']} → 同じ取引の試算プラス {f['paper_verified_units']} → "
              f"後のブロックでも残った {f.get('paper_kept_units', 0)} 本（合計 {f.get('paper_kept_usd', 0)} ドル）",
              f"- 常駐の本番 bot（止めた bot の古い数字を含む。単位の送信は上の「これまでの全部」）：試算プラス {f['live_sim_positive']}・着地 {f['live_landed']}",
              f"- 判断：{cal['verdict']}"]
    stop = [k for k, g in cal["groups"].items() if g["stop_candidate"]]
    if stop:
        lines.append("- 型×チェーンで機会 0（止める候補）：" + ", ".join(stop[:12]))
    tg = [r for r in mrows if r["target"]][:5]
    lines += ["", f"## 狙う清算市場（markets.md。{measured(mrows[0].get('observed_at') if mrows else None)}。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）"]
    lines += [f"- {r['market']}：点数 {r['score']}・24h {r['count_24h']} 件・純益 {r['net_pos_usd']} ドル・清算者 {r['n_liquidators']}・遅い割合 {r['slow_share']}" for r in tg] or ["- なし"]
    cnt = {}
    for c in cds:
        cnt[c["status"]] = cnt.get(c["status"], 0) + 1
    word = {"ready": "作れる", "covered": "清算 bot が見ている", "has_unit": "もう単位がある", "stale": "数字が古い（1 日より前）", "no_profit": "純益が無い", "needs_template": "型が無い", "blocked": "2 回見送った"}
    lines += ["", "## 機会カード（cards.json）", "- 型に当てはまる（作るのは、見込みの票が通ってから） " + str(cnt.pop("ready", 0)) + "".join(f"・{word.get(k, k)} {v}" for k, v in sorted(cnt.items()))]
    lines += ["", "## 作り手（直近）", *[f"- {x}" for x in builders], *[f"- {x}" for x in last_builder()]]
    lines += ["", "## 未解決の問題（notes/problems.md の新しい 5 件）", *[f"- {x}" for x in problems_top()]]
    lines += ["", "## wiki の使われ方（直近 24 時間、作り手に渡したページ）", f"- {wiki_usage()}"]
    return "\n".join(lines) + "\n"


def markets_md(rows):
    out = [f"# 清算の市場の表（市場の観測 tools/observe_liq.py の 24 時間。{measured(rows[0].get('observed_at') if rows else None)}）", "",
           "点数＝純益 ×（60 秒以上前から取れた割合＋0.1）÷ 清算者の数（24h 2 件以上・純益プラスのみ）。上位 6 を狙う。", "",
           "| 市場 | 狙う | 点数 | 件数（詳しく見た） | 純益（ドル） | 最大 | 清算者 | 遅い割合 | 12 秒以上残った（ドル） | 60 秒以上残った（ドル） | 上位の清算者 |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['market']} | {'◎' if r['target'] else ''} | {r['score']} | {r['count_24h']}（{r.get('detailed', '—')}） | {r['net_pos_usd']} | {r['max_net_usd']} | {r['n_liquidators']} | "
                   f"{r['slow_share']} | {r.get('open12_net_usd', '—')} | {r['slow_catchable_net_usd']} | {' '.join(a[:10] for a in r['top_liquidators'])} |")
    return "\n".join(out) + "\n"


def protocols_md(sv, at=None):
    lines = [f"# プロトコル調査表（DefiLlama の EVM。{measured(at)}）", "",
             f"- プロトコル×チェーン {sv['protocol_chains']}・チェーン {sv['chains']}・調べた {sv['researched']}"
             f"（件数 {sv['coverage_count']:.1%}・TVL {sv['coverage_tvl']:.1%}。あいかわさんは 2 日で TVL 98%・件数 43%）", "",
             "## 次に深掘りする順（TVL の大きい未調査）", "| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |", "|---|---|---|---|---|"]
    for r in sv.get("queue", [])[:40]:
        lines.append(f"| {r['chain']} | {r['protocol']} | {r['category']} | {r['tvl']:,} | {r['check']} |")
    lines += ["", "## チェーン別（TVL 順）", "| チェーン | プロトコル | 調べた | 触らない |", "|---|---|---|---|"]
    for c, v in list(sv.get("by_chain", {}).items())[:40]:
        lines.append(f"| {c} | {v['protocols']} | {v['done']} | {v['no_touch']} |")
    return "\n".join(lines) + "\n"


def main():
    b = board()
    registry = load(ROOT / "agents" / "templates" / "code" / "registry.json", {}) or {}
    mrows = markets(b, sources())
    cds = cards(mrows, b, registry)
    cal = calibration(b)
    ST.mkdir(parents=True, exist_ok=True)
    (ST / "markets.json").write_text(json.dumps(mrows, indent=1))
    (ST / "markets.md").write_text(markets_md(mrows))
    (ST / "cards.json").write_text(json.dumps({"updated": int(NOW), "cards": cds}, indent=1))
    (ST / "calibration.json").write_text(json.dumps(cal, indent=1, ensure_ascii=False))
    (ST / "STATUS.md").write_text(status_md(mrows, cds, cal))
    # 12-16 19:20：あいかわさんと同じ形の調査表（DefiLlama 一巡）と毎日の日誌
    sv = ((b.get("u_protocol_survey") or {}).get("latest") or {})
    if sv.get("protocol_chains"):
        (ST / "protocols.json").write_text(json.dumps(sv, indent=1, ensure_ascii=False))
        (ST / "protocols.md").write_text(protocols_md(sv, seen_at(b, "u_protocol_survey")))
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("daily_report", Path(__file__).with_name("daily_report.py"))
        dr = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(dr)
        dr.report(ROOT, ST, b)
    except Exception as e:  # noqa: BLE001
        print("daily_report", e)
    print(f"markets {len(mrows)} (target {sum(r['target'] for r in mrows)}), cards {len(cds)}, groups {len(cal['groups'])}")


if __name__ == "__main__":
    main()

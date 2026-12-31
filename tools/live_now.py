#!/usr/bin/env python3
"""リアルタイムのダッシュボード（docs/index.html、GitHub Pages）用の今の状態を作る（読むだけ）。
12-17 01:30 オーナー指示「ダッシュボードもリアルタイムで確認するようにしたい」。

deploy/qd-livestatus.sh が 1 分ごとに実行し、出力の live_now.json を livestatus ブランチへ送る。
中身：本番 bot のチェーンごとの数字（stats_send.json）、帳簿の合計、送る係の状況、健康診断、KMS のアドレスの残高。
鍵・秘密・環境ファイルの中身は入れない（契約アドレスは stats に出ている公開の値だけ）。
"""
import json
import re
import os
import sys
import time
from pathlib import Path

import requests

R = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/ubuntu/quantdesk")
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else R / "livestatus" / "live_now.json"
sys.path.insert(0, str(Path(__file__).resolve().parent))      # pnl_watch・live_health を読むため
OWNER = "0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3"   # KMS のアドレス（公開情報、live/README.md）
RELAY = "http://127.0.0.1:8545/research/"
HDR = {"X-QD-Caller": "live_now"}   # 12-18：中継の記録（relay_stats の callers）で回数を追えるように名乗る
SLOW_EVERY_SEC = 1800               # 担保の金庫の調査・DEX のプール探し（1 件約 40 回の RPC）は 30 分に 1 回だけ読み直す
# 12-19 23:40：本番に出す（出そうとしている）チェーンを全部見る。前は base・arbitrum・polygon だけで、ブリッジで着いたお金が見えなかった
NATIVE = {"base": "coingecko:ethereum", "arbitrum": "coingecko:ethereum", "polygon": "coingecko:polygon-ecosystem-token",
          "ethereum": "coingecko:ethereum", "optimism": "coingecko:ethereum", "scroll": "coingecko:ethereum", "ink": "coingecko:ethereum",
          "mantle": "coingecko:mantle", "avalanche": "coingecko:avalanche-2", "bsc": "coingecko:binancecoin",
          "hyperevm": "coingecko:hyperliquid", "gnosis": "coingecko:xdai", "celo": "coingecko:celo",
          "berachain": "coingecko:berachain-bera", "linea": "coingecko:ethereum"}      # 12-31：本番の bot が動いているのに表に無かった 2 つ
LAST_BAL = {}   # 読めなかったチェーンは前に読めた値（前回書いた live_now.json）を出す（stale: true）。1 回の断りで「読めず」にしない
FIELDS = ("watching", "borrowers", "seeded_from_dryrun", "candidates", "sim_ok", "sim_positive", "sim_best_net_usd",
          "sent", "landed", "reverted", "skipped", "errors", "last_error", "contract_outdated")


def load(p, default):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return default


def ledger_totals(book):
    t = {"profit_usd": 0.0, "loss_usd": 0.0, "sent": 0, "deploys": 0}
    today = time.strftime("%Y-%m-%d", time.gmtime())
    td = dict(t)
    for day, v in (book or {}).items():
        if isinstance(v, dict) and len(day) == 10 and day[4] == "-":
            for k in t:
                t[k] += v.get(k) or 0
                if day == today:
                    td[k] += v.get(k) or 0
    return {"total": t, "today": td}


HIDDEN = {"morpho_hold_base"}   # 12-22 オーナー「sUSDX の分とデプロイ分のマイナスは書かないで」（帳簿と 1 日の上限の計算は変えない）


def limits_view(text):
    """limits.yaml のうち、画面の「本番に出す条件」に出す数字（読むだけ）。"""
    out = {}
    for k in ("x_per_tx_usd", "n_daily_loss_usd", "X_total_at_risk_usd"):
        m = re.search(rf"^{k}:\s*([0-9.]+)", text, re.M)
        out[k] = float(m.group(1)) if m else None
    m = re.search(r"^max_gas_gwei:\s*\{([^}]*)\}", text, re.M)
    pairs = [p.split(":") for p in (m.group(1) if m else "").split(",") if ":" in p]
    out["chains"] = [k.strip() for k, v in pairs if float(v) > 0]
    return out


def switch(name, etc=Path("/etc/quantdesk")):
    """オーナーのスイッチが有るか（有る・無いを見るだけ）。フォルダを見られないときは None＝「無い」と言わない。"""
    return (etc / name).exists() if os.access(etc, os.X_OK) else None


DAY_ZERO = {"profit_usd": 0.0, "loss_usd": 0.0, "sent": 0, "landed": 0, "reverted": 0, "deploy_usd": 0.0, "deploys": 0}


def jst_day(t):
    return time.strftime("%Y-%m-%d", time.gmtime(t + 9 * 3600))


def trading_view(pnl, raw, sent, auto, now=None):
    """画面の損益（日本時間の日ごと）。12-31 オーナー指示「日毎のグラフも作って」「デプロイ代は損失に入れないで。別で表示して」。
    profit_usd＝成功した取引の手取り、loss_usd＝失敗した取引のガス代、deploy_usd＝契約を置いた費用（損益には入れない）。HIDDEN の bot は入れない。
    元は tools/pnl_watch.py が 15 分ごとに残す表（days）。それより後の分は、いまの帳簿との差をその場で足す。
    前（12-22 から）は、デプロイのあった日の損を「本数 × 平均のガス代」で出していて、実際の約 3.1 ドルが約 1.4 ドルに見えていた。
    12-31 監査：デプロイ代は、置く前の上限の見積もり（13.65 ドル）を出していた。受領書で数えた実際の額は約 6.4 ドル（live/deploy_costs.json）。"""
    import copy
    import pnl_watch as pw
    now = now or time.time()
    days = copy.deepcopy(pnl.get("days")) or pw.shown_days(pw.fold(copy.deepcopy(pw.START), pnl.get("events") or []), R)
    if isinstance(pnl.get("totals"), dict):
        cur = {b: pw.totals(v) for b, v in raw.items() if v}      # 読めなかった帳簿（空）は比べない
        pw.fold(days, pw.diff(pnl["totals"], cur, now, pw.new_rows(sent, pnl.get("last_tx"))))
    rows = {}
    for day, books in days.items():
        r = rows.setdefault(day, dict(DAY_ZERO))
        for b, v in books.items():
            if b not in HIDDEN and not (b == "auto_release" and auto):
                for k, src in (("profit_usd", "win_usd"), ("loss_usd", "lose_usd"), *((k, k) for k in list(DAY_ZERO)[2:])):
                    r[k] = round(r[k] + (v.get(src) or 0), 6)
    for day, v in auto.items():      # liq_flash_l2 の契約（live/auto_release.py）。1 分ごとの新しい記録のほうを使う
        r = rows.setdefault(day, dict(DAY_ZERO))
        r["deploy_usd"], r["deploys"] = round(r["deploy_usd"] + v["deploy_usd"], 6), r["deploys"] + v["deploys"]
    out = [{"day": d, **r} for d, r in sorted(rows.items()) if any(r.values())]
    total = {k: round(sum(r[k] for r in out), 6) for k in DAY_ZERO}
    return {"total": total, "today": next((r for r in out if r["day"] == jst_day(now)), {"day": jst_day(now), **DAY_ZERO}), "days": out}


# 送信の履歴を残し始める前の 1 件（値はチェーンの受領書と、帳簿の受け取り額）
FIRST_TRADE = {"at": "2026-12-19 23:59 JST", "bot": "fb_liq_moonwell_split_base", "chain": "base", "ok": True, "net_usd": 0.010504, "gas_usd": 0.012215, "n": 1,
               "tx": "0x192cbfe2f72ad1718a938198808f056ac270a494816df8e1d7a2ffe21ec8a901"}


def shown(trades, now):
    """画面に渡す取引：新しい 120 件。「今日」の画面のため、今日の分は 400 件まで全部渡す。"""
    return trades[:max(120, min(400, sum(str(x["at"]).startswith(jst_day(now)) for x in trades)))]


def trades_view():
    """送った取引の一覧（新しい順）。1 行＝1 件。同じ取引を時刻に合わせて続けて出した分は 1 行にまとめ、n に本数。
    ok＝成功（True）・取り消し（False）・結果を読めていない（None）、net_usd＝手取り（失敗はガス代のマイナス、受け取りを読めない成功は None）。"""
    st, out = R / "wiki" / "status", [dict(FIRST_TRADE)]

    def add(at, bot, chain, txs, why=""):
        oks = [x.get("status") == "0x1" if x.get("status") else None for x in txs]
        gas, net = sum(x.get("gas_usd") or 0 for x in txs), 0.0
        for x, ok in zip(txs, oks):
            m = re.search(r"純益\s*([0-9.]+)\s*ドル", why) if ok and x.get("profit_is") == "estimate_before_send" else None      # 12-22 までは、帳簿も試算の額
            got = x.get("received_usd") if x.get("received_usd") is not None else float(m.group(1)) + (x.get("gas_usd") or 0) if m else 0.0 if not ok else None
            net = None if net is None or got is None else net + got - (x.get("gas_usd") or 0)
        out.append({"at": at, "bot": bot, "chain": chain, "ok": True if any(oks) else None if None in oks else False, "net_usd": net if net is None else round(net, 6),
                    "gas_usd": round(gas, 6), "n": len(txs), "won": sum(ok is True for ok in oks), "tx": next((x["tx"] for x, ok in zip(txs, oks) if ok), txs[0]["tx"])})
    for x in load(st / "ai_live_sent.json", {}).get("sent") or []:
        add(x.get("at"), x.get("unit"), x.get("chain"), [x], str(x.get("why")))
    for r in load(st / "ai_live_moon.json", {}).get("rows") or []:      # 値段の更新の直前から並べる分：1 場面＝1 行（約 26 本。1 本ごとの番号は残していないので、合計だけ）
        if isinstance(r, dict) and r.get("txs"):
            won, gas = r.get("landed") or 0, r.get("gas_usd") or 0.0
            out.append({"at": r.get("at"), "bot": r.get("unit"), "chain": r.get("chain") or "base", "ok": True if won else None if r.get("unknown") else False,
                        "net_usd": round((r.get("received_usd") or 0.0) - gas, 6), "gas_usd": round(gas, 6), "n": len(r["txs"]), "won": won, "tx": None})
    for f in ("ai_live_early.json", "ai_live_burst.json", "ai_live_feed.json", "ai_live_wait.json"):      # 最後は予約（入ったものだけ。入らずに切れたものは費用 0 なので出さない）
        for r in load(st / f, {}).get("rows") or []:
            txs = [x for x in r.get("txs") or [r] if x.get("tx")] if isinstance(r, dict) else []
            if txs:
                add(r.get("at"), r.get("unit"), r.get("chain") or "base", txs)
    try:
        with open(R / "live" / "bots" / "liq_flash_l2" / "send.jsonl", "rb") as f:      # 後ろの 2 MB だけ
            f.seek(max(0, f.seek(0, 2) - 2_000_000))
            lines = f.read().decode("utf-8", "ignore").splitlines()
    except OSError:
        lines = []
    sent = {}
    for ln in lines:
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        k, h = e.get("event"), e.get("tx")
        if k == "follow" and h:      # 値段の更新のすぐ後ろに並べた分（follow.py）：1 行に、送った時刻も結果も入っている。tx の無い行は、送らずに測っただけ
            add(time.strftime("%Y-%m-%d %H:%M JST", time.gmtime((e.get("t") or 0) + 9 * 3600)), "liq_flash_l2", e.get("chain"),
                [{"tx": h, "status": {"landed": "0x1", "reverted": "0x0"}.get(e.get("result")), "gas_usd": e.get("fee_usd") if e.get("fee_usd") is not None else e.get("gas_cost_usd"), "received_usd": e.get("received_usd")}])
        elif k in ("sent", "clear"):
            sent[h] = e
        elif k in ("landed", "reverted", "cleared", "no_receipt"):
            s = sent.get(h) or {}
            add(time.strftime("%Y-%m-%d %H:%M JST", time.gmtime((s.get("at") or 0) + 9 * 3600)) if s.get("at") else None, "liq_flash_l2", s.get("chain"),
                [{"tx": h, "status": {"landed": "0x1", "no_receipt": None}.get(k, "0x0"), "gas_usd": e.get("fee_usd") or e.get("loss_assumed_usd"), "received_usd": e.get("received_usd")}])
    return sorted(out, key=lambda x: str(x["at"] or ""), reverse=True)


def units_view(deployed, bots_rows, seen, trades):
    """画面の bot の一覧。state：live（本番で動いている）・paper（試算だけ）・deposit（ガス代の入金待ち）・off（停止中）。1 つの bot は 1 行（liq_flash_l2 は市場ごと）。"""
    import live_health as lh
    out, tot = [], {}
    for x in trades:
        t = tot.setdefault((x["bot"], x["chain"]) if x["bot"] == "liq_flash_l2" else x["bot"], {"n": 0, "ok": 0, "net_usd": 0.0})
        t["n"], t["ok"], t["net_usd"] = t["n"] + x["n"], t["ok"] + bool(x["ok"]), round(t["net_usd"] + (x["net_usd"] or 0), 6)
    names, paper = only_units(), only_units(paper=True)
    wait = {u: [c for c, w in v.items() if "deposit_needed" in str(w)] for u, v in (load(R / "wiki" / "status" / "ai_live.json", {}).get("units") or {}).items() if isinstance(v, dict)}
    for u in sorted(set(deployed) | set(names)):
        chains = list(deployed.get(u) or {}) or wait.get(u) or [c for c in [_man(u, "chain")] if c]
        state = "off" if names and u not in names else "paper" if u in paper else "live" if deployed.get(u) else "deposit" if wait.get(u) else "paper"
        s = seen.get(u) or {}
        out.append({"id": u, "chains": chains, "state": state, "seen": s.get("updated"), "watching": s.get("watching"), **tot.get(u, {})})
    off, rest = lh.stopped(R), lh.resting(R / "live" / "bots" / "liq_flash_l2")
    for r in bots_rows:
        if r["bot"] in HIDDEN:
            continue
        stop = f"qd-live-{r['bot'].replace('_', '-')}.service" in off or (r["bot"] == "liq_flash_l2" and r["chain"] in rest)
        out.append({"id": r["bot"], "chains": [r["chain"]], "state": "off" if stop else "live", "seen": r.get("updated"), "watching": r.get("watching"),
                    **tot.get((r["bot"], r["chain"]) if r["bot"] == "liq_flash_l2" else r["bot"], {})})
    return out


def bots(mode="send"):
    out = []
    for d in sorted(p for p in (R / "live" / "bots").iterdir() if p.is_dir()):
        st = load(d / f"stats_{mode}.json", {})
        if not st:
            continue
        chains = {k: v for k, v in st.items() if isinstance(v, dict) and ("watching" in v or "candidates" in v)} or {"polygon" if "polygon" in d.name else "base": st}
        for ch, v in chains.items():
            out.append({"bot": d.name, "chain": ch, **{k: v.get(k) for k in FIELDS if k in v},
                        "updated": st.get("updated")})
    return out


def balances():
    """12-18：チェーンごとに並べて読む（前は順に 1 本 8 秒待ちで、50 秒の打ち切りに引っかかっていた。P66）"""
    from concurrent.futures import ThreadPoolExecutor
    try:
        px = requests.get("https://coins.llama.fi/prices/current/" + ",".join(sorted(set(NATIVE.values()))), timeout=5).json()["coins"]
    except Exception:  # noqa: BLE001
        px = {}

    if not LAST_BAL:
        LAST_BAL.update({k: {"native": v["native"], "usd": v["usd"], "stale": int(v.get("stale") or 0)} for k, v in (load(OUT, {}).get("balances") or {}).items()
                         if isinstance(v, dict) and "native" in v})

    def one(item):
        ch, cid = item
        for lane in ("paper", "research"):   # 12-20：paper を先に（research の断りが 392 回・paper 12 回で、7 チェーンが毎回「前回の値」だった）
            try:
                j = requests.post(RELAY.replace("/research/", f"/{lane}/") + ch,
                                  json={"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [OWNER, "latest"]},
                                  timeout=4, headers=HDR).json()
                bal = int(j["result"], 16) / 1e18
                LAST_BAL[ch] = {"native": round(bal, 6), "usd": round(bal * (px.get(cid) or {}).get("price", 0), 2)}
                return ch, LAST_BAL[ch]
            except Exception:  # noqa: BLE001
                continue
        if ch not in LAST_BAL:
            return ch, None
        LAST_BAL[ch] = {**LAST_BAL[ch], "stale": int(LAST_BAL[ch].get("stale") or 0) + 1}   # 続けて読めなかった回数
        return ch, LAST_BAL[ch]
    with ThreadPoolExecutor(max_workers=max(1, len(NATIVE))) as ex:
        return dict(ex.map(one, NATIVE.items()))


def only_units(paper=False):
    """live/only_units.txt の名前（無ければ空＝全部動かす）。runner・送る係と同じ読み方。paper=True なら「paper:」の付いた、試算だけのもの。"""
    try:
        t = (R / "live" / "only_units.txt").read_text(encoding="utf-8")
    except OSError:
        return []
    names = {ln.split("#")[0].strip() for ln in t.splitlines()} - {""}
    return sorted(n.removeprefix("paper:").strip() for n in names if not paper or n.startswith("paper:"))


def ai_paper(deployed):
    """本番に出した AI の単位の paper の数字（見張り・候補・試算・エラー）。runner の scoreboard から。"""
    out = {}
    for sb in (R / "runner" / "scoreboard_ds.json", R / "runner" / "scoreboard.json"):
        board = load(sb, {}).get("board") or {}
        for unit in deployed:
            v = board.get(unit)
            if not v or unit in out:
                continue
            t, lt = v.get("totals") or {}, v.get("latest") or {}
            fk = t.get("fail_by_kind") or {}
            watch = next((lt[k] for k in ("watched_accounts", "watching", "borrowers", "accounts") if isinstance(lt.get(k), int)), None)
            out[unit] = {"watching": watch, "candidates": t.get("opportunities"),
                         "sim_ok": (t.get("positive") or 0) + (fk.get("sim_negative") or 0),
                         "sim_positive": t.get("positive_verified"), "errors": t.get("errors"), "runs": v.get("runs"), "updated": v.get("last_ok")}
    return out


# 12-22：P59（12-17 17:45）より前に、売れない担保をオラクルの値段で利益に数えた分（回数, ドル）。直した後のプラスは 0 回なので引く。
# 成績が作り直されて回数がこれより減ったら引かない
PAPER_OLD_MARK = {"fb_morpho_hold_arb": (8, 6.5245), "fb_morpho_hold_base": (9, 3.8789), "fb_liq_moola_celo": (1, 0.0391)}
PAPER_BASIS = "sim"          # 利益の数え方の版
PAPER_FRESH_SEC = 2 * 3600   # この時間のうちに動いた単位だけを「動いている」とする


def _man(unit, key):
    try:
        m = re.search(rf"^{key}:\s*([^#\n]+)", (R / "bots" / unit / "manifest.yaml").read_text(encoding="utf-8"), re.M)
    except OSError:
        return None
    return m.group(1).strip() if m else None


def paper_view(prev, deployed, now=None):
    """12-22 オーナー「本番ダッシュボードの下に paper のダッシュボードも。同じ項目で利益なども」。
    12-24 オーナー指示：利益に数えるのは、試し実行（eth_call）でプラスになった分（totals.positive_verified・est_net_usd）。
    12-23 の「後のブロックでもまだ取れた分だけ」は取り消し（その回数は kept・gone に出す）。
    試し実行をしていない単位の est_net_usd は式だけの値（12-22 は 1 単位で 2.6 万ドルなど実態と離れた値がある）なので、
    calc_usd に分け、合計に入れない。今日の分と出来事は、前の回（1 分前）からの差を足す。"""
    now = now or time.time()
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    jst = time.gmtime(now + 9 * 3600)
    prev = prev if isinstance(prev, dict) else {}
    if prev.get("basis") != PAPER_BASIS:          # 数え方が変わった：前の額との差を損益にしない
        prev = {}
    last, cur = prev.get("last") or {}, {}
    today = prev.get("today") if prev.get("day") == day else None
    today = dict(today or {"profit_usd": 0.0, "loss_usd": 0.0, "since": time.strftime("%m-%d %H:%M", jst)})
    events, units = list(prev.get("events") or []), []
    total = {"profit_usd": 0.0, "loss_usd": 0.0, "count": 0}
    calc_only = stopped = 0
    boards = [load(R / "runner" / f, {}).get("board") for f in ("scoreboard_ds.json", "scoreboard.json")]
    if not all(boards):
        return prev or None          # 書き換えの途中などで読めない回は前の値のまま
    done = set()        # 12-24：2 つの成績表の両方にいる単位が表に 2 回出ていた（179 行のうち 49 本）。先に見た方だけ使う
    for board in boards:
        for unit, v in board.items():
            if unit in done or not isinstance(v, dict):
                continue
            done.add(unit)
            t, lt = v.get("totals") or {}, v.get("latest") or {}
            est, runs, pos = t.get("est_net_usd") or 0.0, v.get("runs") or 0, t.get("positive_verified") or 0
            n_old, usd_old = PAPER_OLD_MARK.get(unit, (0, 0.0))
            if n_old and pos >= n_old:
                pos, est = pos - n_old, round(est - usd_old, 6)
            # 12-24 オーナー指示「試算でプラスになった時点で ok にして」：試し実行でプラスを確かめた時点で利益に数える
            # （12-23 の「後のブロックでもまだ取れた分だけ」は取り消し。その回数は kept・gone に残し、表の参考にする）
            seen, kept = None, t.get("kept_verified") or 0
            ok = pos > 0
            if ok:
                cur[unit] = [est, runs]
                total["profit_usd" if est >= 0 else "loss_usd"] += abs(est)
                total["count"] += pos
                old = last.get(unit) or ([0.0, 0] if last else None)        # 初めてプラスを確かめた単位は 0 からの差
                diff = est - old[0] if old and runs >= old[1] else 0.0      # runs が減った＝成績の作り直し（損益にしない）
                if abs(diff) > 1e-9:
                    today["profit_usd" if diff > 0 else "loss_usd"] += abs(diff)
                    events.append({"at": time.strftime("%Y-%m-%d %H:%M JST", jst), "bot": unit,
                                   "profit_usd": max(diff, 0.0), "loss_usd": max(-diff, 0.0)})
            if now - (v.get("last_ok") or 0) >= PAPER_FRESH_SEC or (R / "bots" / unit / "DISABLED").exists():
                stopped += 1
                continue
            calc = est if not ok and seen is None and est else None      # 試し実行をしていない単位の式だけの値
            calc_only += calc is not None
            fk, rc = t.get("fail_by_kind") or {}, lt.get("race_cum") or {}
            units.append({"bot": unit, "chain": _man(unit, "chain"), "author": _man(unit, "author"), "live": unit in deployed,
                          "watching": next((lt[k] for k in ("watched_accounts", "watching", "borrowers", "accounts") if isinstance(lt.get(k), int)), None),
                          "candidates": t.get("opportunities"), "sim_ok": pos + (fk.get("sim_negative") or 0),
                          "sim_positive": pos, "won": rc.get("won_race"), "lost": rc.get("lost_race"),
                          "errors": t.get("errors"), "net_usd": est if ok else None, "seen_usd": seen, "kept": kept,
                          "gone": t.get("gone_verified") or 0, "calc_usd": calc})
    units.sort(key=lambda x: (-(x["net_usd"] or 0), -x["sim_positive"], -(x["candidates"] or 0), x["bot"]))
    return {"day": day, "total": total, "today": today, "units": units, "stopped": stopped, "calc_only": calc_only,
            "events": events[-20:], "last": cur, "basis": PAPER_BASIS}


def diag():
    """12-17 02:08：本番・試し打ちの起動時刻と、試し打ちが書き出す見張りの一覧の時刻（サーバーに打ってもらわずに切り分けるため）。"""
    import subprocess
    out = {"started": {}, "watch_files": {}}
    for s in ("qd-live-liq-flash-l2", "qd-bot-liq-flash-dryrun", "qd-live-liq-morpho-base", "qd-ai-exec", "qd-notify"):
        try:
            out["started"][s] = subprocess.run(["systemctl", "show", "-p", "ActiveEnterTimestamp", "--value", s],
                                               capture_output=True, text=True, timeout=5).stdout.strip()
        except Exception:  # noqa: BLE001
            out["started"][s] = None
    for p in sorted((R / "live" / "bots" / "liq_flash_l2").glob("watch_*.json")):
        j = load(p, {})
        out["watch_files"][p.name] = {"written": time.strftime("%H:%M:%S", time.gmtime(p.stat().st_mtime + 9 * 3600)),
                                      "users": len(j.get("users") or [])}
    return out


STATE = Path("/var/lib/quantdesk")      # deploy/qd-pull.sh が取り込みの結果（pull.json）を置く所
ERR_LINE = re.compile(r"^[\w.]*(?:Error|Exception|Exit|Interrupt|Timeout)\b.*")


def _run(*a):
    import subprocess
    r = subprocess.run(a, capture_output=True, text=True, timeout=4)
    return r.stdout, r.stderr


def sync_view(now=None, run=_run):
    """12-31 オーナー指示「15分の同期を待つんじゃなくてすぐ再起動して同期して確かめるように」：いまサーバーに入っているコードの版と、
    最後の取り込みで入れ直したサービス・読み直した単位の、今の状態。push した側が tools/after_push.py で読む。"""
    now = now or time.time()
    p = load(STATE / "pull.json", {})
    out = {"head": run("git", "-C", str(R), "rev-parse", "HEAD")[0].strip() or None}
    dep = R / "wiki" / "status" / "ai_live_deploy.txt"      # 契約のデプロイの係の、最後の回（取り込みのすぐ後に動く）
    got = load(dep, {}).get("units")
    if isinstance(got, dict):
        out["deploy"] = {"at": int(dep.stat().st_mtime), "units": {u: re.sub(r"\w+://\S+", "<url>", json.dumps(v, ensure_ascii=False))[:300] for u, v in list(got.items())[:40]}}
    if not p or p.get("head") != out["head"]:      # qd-sync が取り込んだ回・まだ取り込んでいないとき：入れ直しの記録は無い
        return out
    t = p.get("restarted_at") or 0
    out.update(pulled=p.get("pulled"), restarted_at=t, services={}, units={})
    names = [n for n in p.get("restarted") or [] if isinstance(n, str)]
    if names:
        for b in run("systemctl", "show", "-p", "Id,ActiveState,NRestarts,ActiveEnterTimestampMonotonic", *names)[0].strip().split("\n\n"):
            d = dict(x.split("=", 1) for x in b.splitlines() if "=" in x)
            if d.get("Id"):
                out["services"][d["Id"].rsplit(".", 1)[0]] = {"state": d.get("ActiveState"), "again": int(d.get("NRestarts") or 0)}
        if now - t < 1800:      # 入れ直してから 30 分だけ、落ちた記録が無いかを見る（URL は出さない）
            text, err = run("journalctl", "--since", f"@{int(t)}", "-o", "cat", "--no-pager", "-n", "4000", *[x for n in names for x in ("-u", n)])
            lines = text.splitlines()
            out["tracebacks"] = None if not lines and "permission" in err.lower() else sum(x.startswith("Traceback (most recent") for x in lines)
            if out["tracebacks"]:
                last = [re.sub(r"\w+://\S+", "<url>", x)[:160] for x in lines if ERR_LINE.match(x) and not x.startswith("Exception occurred during processing")]      # 前置きの行（番号が毎回違う）は、本当の名前を押し出すので外す
                out["errors"] = list(dict.fromkeys(last))[-3:]
    boards = [load(R / "runner" / f, {}).get("board") or {} for f in ("scoreboard_fast.json", "scoreboard_fast2.json", "scoreboard_ds.json")] if p.get("units") else []
    for u in p.get("units") or []:
        v = max((b[u] for b in boards if u in b), key=lambda x: x.get("last_ok") or 0, default=None)
        if v is not None:      # 試算していない（一覧に無い）単位は出さない
            ok = (v.get("last_ok") or 0) >= (p.get("pulled") or 0)
            out["units"][u] = {"ran": ok, **({} if ok and not v.get("fail_streak") else {"error": re.sub(r"\w+://\S+", "<url>", str(v.get("last_error") or v.get("load_error") or ""))[:160]})}
    return out


def health_now():
    """12-17 02:30：健康診断を 1 分ごとに（RPC の詰まりをすぐ見つける）。結果は live/health_now.json（通知係が読む）と wiki にも書く。"""
    try:
        import live_health as lh
        lh.R, lh.LIVE, lh.OUT = R, R / "live" / "bots", R / "wiki" / "status" / "live_health.json"
        rep = lh.run()
        for p in (lh.OUT, R / "live" / "health_now.json"):
            try:
                p.write_text(json.dumps(rep, ensure_ascii=False, indent=1))
            except OSError:
                pass
        return rep
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "problems": [{"bot": "health", "kind": "error", "detail": str(e)[:160]}]}


WETH_BASE = "0x4200000000000000000000000000000000000006"
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"


def _call(chain, to, data):
    j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call",
                                           "params": [{"to": to, "data": data}, "latest"]}, timeout=8, headers=HDR).json()
    return j["result"]


def holdings(eth_usd, out=None):
    """12-17 15:31 オーナー指示「残高にダッシュボード表示されてない」：Base の WETH と、自己資金型の bot が持っている担保（今の評価額）。"""
    # 12-19 23:55：毎回 12 秒で時間切れになり、WETH と担保が丸ごと「読めず」になっていた。原因＝遅い調査（1 件約 40 回の RPC）の
    # 結果を最後にまとめて保存していて、時間切れのたびに捨てていた（毎分やり直し）。直し：途中までの結果を out に入れていく（時間切れでも使う）、
    # 遅い調査は行を作った後に 1 つずつ進めてその都度保存する（古い保存があればそれを表示に使う）。
    out = out if out is not None else {}
    out.update({"weth": None, "held": []})
    try:
        out["weth"] = int(_call("base", WETH_BASE, "0x70a08231" + OWNER[2:].lower().rjust(64, "0")), 16) / 1e18
    except Exception:  # noqa: BLE001
        pass
    held = load(R / "live" / "bots" / "morpho_hold_base" / "ledger.json", {}).get("held") or []
    # 12-18：10:09 JST から live_now.json が止まった（毎分の処理が 50 秒の上限を超えて、黙って終わっていたとみられる）。
    # 変わらない情報（トークン名・金庫の調査・DEX のプール）は 30 分ごとに読み直して使い回し、毎分は評価と売値だけ読む。
    cache_p = OUT.parent / "holdings_cache.json"
    cache = load(cache_p, {})
    for h in held[-20:]:
        row = {"token": h.get("collateral_token"), "cost_usd": h.get("cost_usd"), "mark_usd_at_entry": h.get("mark_usd_at_entry"),
               "tx": h.get("tx"), "at": h.get("at"), "now_usd": None}
        try:   # Morpho のオラクルで今の評価額（担保 1 単位 = 借入の資産 price/1e36）
            mp = _call("base", MORPHO, "0x2c3c9157" + h["market"][2:])
            oracle = "0x" + mp[2 + 64 * 2 + 24:2 + 64 * 3]
            price = int(_call("base", oracle, "0xa035b1fe"), 16)
            row["now_usd"] = round(int(h["collateral_amount"]) * price / 10 ** 36 / 1e18 * eth_usd, 4)
        except Exception:  # noqa: BLE001
            pass
        tok = h.get("collateral_token")
        c = cache.get(tok) or {}
        row.update(c.get("info") or {})
        row["vault"] = c.get("vault") or {}
        row["dex_pools"] = c.get("dex_pools") or []
        row["slow_checked_at"] = int(c.get("t") or 0)
        out["held"].append(row)          # ここまでで表示できる。売値は下で足す
        row["sell"] = None
        row["sell"] = sell_quote(tok, int(h.get("collateral_amount") or 0), eth_usd)
        v = row["vault"]
        if row["sell"] is None and v.get("asset_symbol") in ("USDC", "USDbC", "DAI", "USDT") and str(v.get("convert_to_assets", "")).isdigit():
            # 12-17 16:05：Uniswap に売り先が無いとき、金庫の換算（convertToAssets）でのドル額を出す（オラクルの評価と大きく違うことがある）
            row["sell"] = {"usd": round(int(v["convert_to_assets"]) / 10 ** int(v.get("asset_decimals") or 6), 6), "via": "vault_convertToAssets"}
    # 遅い調査：古くなったものを 1 つずつ読み直し、その都度保存する（途中で時間切れになっても次の回は続きから）
    for tok in dict.fromkeys(h.get("collateral_token") for h in held[-20:]):
        c = cache.setdefault(tok, {})
        for key, f in (("info", token_info), ("vault", vault_info), ("dex_pools", dex_pools)):
            if time.time() - (c.get("t_" + key) or 0) <= SLOW_EVERY_SEC:
                continue
            c[key] = f(tok)
            c["t_" + key] = c["t"] = time.time()
            try:
                cache_p.write_text(json.dumps(cache, ensure_ascii=False))
            except OSError:
                pass
    return out


def vault_info(token):
    """12-17 15:51 オーナー指示「3.13 ドルを戻して」：担保が金庫（ERC4626・ERC7540 の非同期）なら、すぐ払い戻せるか。1 つずつ調べる。"""
    w = lambda a: a[2:].lower().rjust(64, "0")   # noqa: E731
    out = {}
    try:
        bal = int(_call("base", token, "0x70a08231" + w(OWNER)), 16)
    except Exception as e:  # noqa: BLE001
        return {"error": "balance:" + str(e)[:80]}
    out["balance"] = str(bal)
    probes = {
        "asset": "0x38d52e0f",
        "max_redeem": "0xd905777e" + w(OWNER),                       # maxRedeem(owner)
        "max_withdraw": "0xce96cb77" + w(OWNER),                     # maxWithdraw(owner)
        "preview_redeem": "0x4cdad506" + hex(bal)[2:].rjust(64, "0"),
        "convert_to_assets": "0x07a2d13a" + hex(bal)[2:].rjust(64, "0"),
        "total_assets": "0x01e1d114",
        "paused": "0x5c975abb",
        "supports_7540_redeem": "0x01ffc9a7" + "620ee8e4".ljust(64, "0"),   # supportsInterface(ERC7540 非同期の払い戻し)
        "pending_redeem": "0xf5a23d8d" + "0" * 64 + w(OWNER),        # pendingRedeemRequest(0, owner)
        "claimable_redeem": "0xeaed1d07" + "0" * 64 + w(OWNER),      # claimableRedeemRequest(0, owner)
        "owner_contract": "0x8da5cb5b",
    }
    for k, data in probes.items():
        try:
            r = _call("base", token, data)
            out[k] = ("0x" + r[-40:]) if k in ("asset", "owner_contract") else str(int(r[:66], 16))
        except Exception as e:  # noqa: BLE001
            out[k] = "revert"
    if out.get("asset", "revert") != "revert":
        info = token_info(out["asset"])
        out["asset_symbol"], out["asset_decimals"] = info.get("symbol"), info.get("decimals")
        try:
            out["asset_in_vault"] = str(int(_call("base", out["asset"], "0x70a08231" + w(token)), 16))
        except Exception:  # noqa: BLE001
            pass
    return out


def dex_pools(token):
    """12-17 16:46 オーナー「償還や DEX できないの？」：Base の主な DEX に、担保と USDC・WETH の組のプールがあるか。"""
    w = lambda a: a[2:].lower().rjust(64, "0")   # noqa: E731
    found = []
    for q in (USDC_BASE, WETH_BASE):
        tries = [("aerodrome_v2_volatile", "0x420DD381b31aEf6683db6B902084cB0FFECe40Da", "0x79bc57d5" + w(token) + w(q) + "0" * 64),
                 ("aerodrome_v2_stable", "0x420DD381b31aEf6683db6B902084cB0FFECe40Da", "0x79bc57d5" + w(token) + w(q) + "0" * 63 + "1"),
                 ("uniswap_v2", "0x8909Dc15e40173Ff4699343b6eB8132c65e18eC6", "0xe6a43905" + w(token) + w(q))]
        tries += [(f"slipstream_ts{ts}", "0x5e7BB104d84c7CB9B682AaC2F3d509f5F406809A", "0x28af8d0b" + w(token) + w(q) + hex(ts)[2:].rjust(64, "0"))
                  for ts in (1, 50, 100, 200)]
        tries += [(f"uniswap_v3_{fee}", "0x33128a8fC17869897dcE68Ed026d694621f6FDfD", "0x1698ee82" + w(token) + w(q) + hex(fee)[2:].rjust(64, "0"))
                  for fee in (100, 500, 3000, 10000)]
        for name, fac, data in tries:
            try:
                pool = "0x" + _call("base", fac, data)[-40:]
            except Exception:  # noqa: BLE001
                continue
            if int(pool, 16):
                try:
                    tb = int(_call("base", token, "0x70a08231" + w(pool)), 16)
                except Exception:  # noqa: BLE001
                    tb = None
                found.append({"dex": name, "quote": "USDC" if q == USDC_BASE else "WETH", "pool": pool, "token_in_pool": str(tb)})
    return found


USDC_BASE = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
QUOTER_V2 = "0x3d4e44Eb1374240CE5F1B871ab261CD16335B76a"   # Uniswap v3 の QuoterV2（Base）


def _str(hexdata):
    b = bytes.fromhex(hexdata[2:])
    if len(b) >= 64:
        n = int.from_bytes(b[32:64], "big")
        return b[64:64 + n].decode("utf-8", "ignore")
    return b.rstrip(b"\0").decode("utf-8", "ignore")


def token_info(token):
    """12-17 15:33：持っている担保のトークン名（symbol・name・decimals）。"""
    out = {}
    for k, sig in (("symbol", "0x95d89b41"), ("name", "0x06fdde03")):
        try:
            out[k] = _str(_call("base", token, sig))[:40]
        except Exception:  # noqa: BLE001
            out[k] = None
    try:
        out["decimals"] = int(_call("base", token, "0x313ce567"), 16)
    except Exception:  # noqa: BLE001
        out["decimals"] = None
    return out


def sell_quote(token, amount, eth_usd):
    """今その担保を Uniswap v3 で WETH に売るといくらか（手数料 0.01・0.05・0.3・1% の一番良いもの）。売れなければ None。"""
    best = None
    for fee in (100, 500, 3000, 10000):
        data = ("0xc6a5026a" + token[2:].lower().rjust(64, "0") + WETH_BASE[2:].lower().rjust(64, "0")
                + hex(amount)[2:].rjust(64, "0") + hex(fee)[2:].rjust(64, "0") + "0" * 64)
        try:
            out = int(_call("base", QUOTER_V2, data)[2:66], 16)
        except Exception:  # noqa: BLE001
            continue
        if out and (best is None or out > best[0]):
            best = (out, fee)
    if not best:
        return None
    return {"weth": best[0] / 1e18, "usd": round(best[0] / 1e18 * eth_usd, 4), "fee": best[1]}


TOTAL_SEC = 40   # qd-livestatus.sh の 50 秒の打ち切りより前に必ず書き出す


def _bounded(name, f, sec, took):
    """f を別スレッドで動かし、sec 秒で見切る（12-18 P66：live_now が毎分 50 秒で打ち切られ、何も書けていなかった）。"""
    import threading
    box = {}
    t0 = time.time()

    def run():
        try:
            box["v"] = f()
        except Exception as e:  # noqa: BLE001
            box["v"] = {"error": f"{type(e).__name__}: {str(e)[:160]}"}
    th = threading.Thread(target=run, daemon=True)
    th.start()
    th.join(sec)
    took[name] = round(time.time() - t0, 1)
    if th.is_alive():
        took[name] = f"timeout>{sec}s"
        return {"timeout_sec": sec}
    return box.get("v")


def main():
    import threading
    now = time.time()
    took = {}
    # 健康診断（通知の係が読む live/health_now.json を書く）は別スレッドで先に始め、ほかと並べて走らせる
    hbox = {}
    hth = threading.Thread(target=lambda: hbox.setdefault("v", health_now()), daemon=True)
    hth.start()
    raw = {p.parent.name: load(p, {}) for p in sorted((R / "live" / "bots").glob("*/ledger.json"))}
    raw["ai_live"] = load(R / "live" / "ai_ledger.json", {})
    books = {k: ledger_totals(v) for k, v in raw.items()}
    sent_all = load(R / "wiki" / "status" / "ai_live_sent.json", {}).get("sent") or []
    try:
        lim = limits_view((R / "live" / "limits.yaml").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        lim = {}
    rh = load(R / "wiki" / "status" / "relay_health.json", {})
    # 12-20 03:50：liq_flash_l2 の市場の契約のデプロイ費用（auto_release の見積もり。12-19〜20 の 7 回で約 1 ドル）が損失に入っていなかった
    import pnl_watch
    ar = pnl_watch.auto_days(R)
    books["auto_release"] = ledger_totals({d: {"loss_usd": v["deploy_usd"], "deploys": v["deploys"]} for d, v in ar.items()})
    old = load(OUT, {})
    pnl = load(R / "wiki" / "status" / "pnl.json", {})
    trading = trading_view(pnl, raw, sent_all, ar, now) if pnl.get("events") else old.get("trading")      # 読めない回は前の値のまま（0 と出さない）
    trades = trades_view()
    ex = load(R / "wiki" / "status" / "ai_live_exec.json", {})
    bots_rows = _bounded("bots", bots, 5, took)
    bal = _bounded("balances", balances, 10, took) or {}
    if not isinstance(bal, dict) or "timeout_sec" in bal:
        # 12-20：時間切れのとき {"timeout_sec": 8} がそのまま残高の表に「timeout_sec」というチェーンとして出ていた → 前回の値を使う
        bal = {k: {**v, "stale": int(v.get("stale") or 0) + 1} for k, v in (load(OUT, {}).get("balances") or {}).items() if isinstance(v, dict)}
    base = bal.get("base") if isinstance(bal.get("base"), dict) else {}
    eth_usd = (base.get("usd") or 0) / max(base.get("native") or 1e-18, 1e-18)
    part = {}
    hold = _bounded("holdings", lambda: holdings(eth_usd, part), 12, took)
    if not (isinstance(hold, dict) and "held" in hold):   # 時間切れ：途中までの結果を使い、無い所は前回の値
        prevh = load(OUT, {}).get("holdings") or {}
        hold = {"weth": part.get("weth") if part.get("weth") is not None else prevh.get("weth"),
                "held": list(part.get("held") or prevh.get("held") or []), "partial": True}
    dg = _bounded("diag", diag, 6, took)
    left = max(0.5, TOTAL_SEC - (time.time() - now))
    hth.join(left)
    took["health"] = round(time.time() - now, 1) if not hth.is_alive() else f"timeout>{round(time.time() - now)}s"
    health = hbox.get("v") if not hth.is_alive() else {"ok": None, "problems": [{"bot": "health", "kind": "timeout",
                                                                                   "detail": f"live_health.run() が {TOTAL_SEC} 秒で終わらなかった（P66）"}]}
    rep = {
        "t": now,
        "at": time.strftime("%Y-%m-%d %H:%M:%S JST", time.gmtime(now + 9 * 3600)),
        "owner": OWNER,
        "bots": bots_rows if isinstance(bots_rows, list) else [],
        "ledgers": books,
        "trading": trading,   # 画面の損益はこれを使う（日ごと。デプロイ代は別の項目、sUSDX の bot は除く）
        "trades": shown(trades, time.time()),
        "switch": {"auto": switch("AUTO_RELEASE"), "kill": switch("KILL")},
        "limits": lim,
        "gate": {u: v["gate"] for u, v in (load(R / "wiki" / "status" / "ai_live.json", {}).get("units") or {}).items() if isinstance(v, dict) and v.get("gate")},
        "relay": {k: rh.get(k) for k in ("updated", "ok", "calls", "waits", "denied", "over_2s", "clogged", "actions", "excluded_nodes")} if rh else None,
        "ai_exec": {"sent": (ex.get("sent") or [])[-10:], "skipped": ex.get("skipped") or {}, "updated": ex.get("updated")},
        "ai_deployed": load(R / "live" / "ai_deployed.json", {}),
        "only": only_units(),      # 12-26：いま動かしている単位（空なら全部）。画面で止めた bot を「停止中」と出す
        # 12-20：送った取引の履歴（live/ai_live.py が wiki に足していく。利益は送る直前の試算）
        "ai_sent": sent_all[-20:],
        "health": health,
        "balances": bal,
        "holdings": hold,
        "diag": dg,
    }
    # 12-20 オーナー「ーになってるところ、記載できるなら全てして」：AI の単位の行に paper の成績（runner の scoreboard）を出す
    rep["ai_paper"] = ai_paper(sorted(set(rep["ai_deployed"]) | set(rep["only"])))
    un = _bounded("units", lambda: units_view(rep["ai_deployed"], rep["bots"], rep["ai_paper"], trades), 8, took)
    rep["units"] = un if isinstance(un, list) else old.get("units") or []
    before = old.get("paper")
    pv = _bounded("paper", lambda: paper_view(before, rep["ai_deployed"], now), 5, took)
    rep["paper"] = pv if isinstance(pv, dict) and "units" in pv else before     # 失敗・時間切れの回は前の値（今日の足し算を失わない）
    dry = _bounded("paper_dryrun", lambda: bots("dryrun"), 3, took)
    rep["paper_dryrun"] = dry if isinstance(dry, list) else []
    rep["sync"] = _bounded("sync", sync_view, 5, took)
    rep["took_sec"] = {**took, "total": round(time.time() - now, 1)}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rep, ensure_ascii=False))
    print(rep["at"], len(rep["bots"]), "rows", json.dumps(rep["took_sec"], ensure_ascii=False))
    sys.stdout.flush()


if __name__ == "__main__":
    main()
    os._exit(0)  # 見切ったスレッド（daemon）を待たずに終える

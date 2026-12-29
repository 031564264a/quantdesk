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
OWNER = "0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3"   # KMS のアドレス（公開情報、live/README.md）
RELAY = "http://127.0.0.1:8545/research/"
HDR = {"X-QD-Caller": "live_now"}   # 12-18：中継の記録（relay_stats の callers）で回数を追えるように名乗る
SLOW_EVERY_SEC = 1800               # 担保の金庫の調査・DEX のプール探し（1 件約 40 回の RPC）は 30 分に 1 回だけ読み直す
# 12-19 23:40：本番に出す（出そうとしている）チェーンを全部見る。前は base・arbitrum・polygon だけで、ブリッジで着いたお金が見えなかった
NATIVE = {"base": "coingecko:ethereum", "arbitrum": "coingecko:ethereum", "polygon": "coingecko:polygon-ecosystem-token",
          "ethereum": "coingecko:ethereum", "optimism": "coingecko:ethereum", "scroll": "coingecko:ethereum", "ink": "coingecko:ethereum",
          "mantle": "coingecko:mantle", "avalanche": "coingecko:avalanche-2", "bsc": "coingecko:binancecoin",
          "hyperevm": "coingecko:hyperliquid", "gnosis": "coingecko:xdai", "celo": "coingecko:celo"}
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


def trading_view(books, sent):
    """画面の損益：取引の利益とガス代だけ。デプロイ費と HIDDEN の bot は入れない。
    ai_live の帳簿はデプロイ費とガス代が 1 つの数字なので、デプロイのあった日は送信の記録のガス代を使う
    （記録を残す前の送信は、記録のある送信の平均で補う）。"""
    today = time.strftime("%Y-%m-%d", time.gmtime())
    t = {"total": {"profit_usd": 0.0, "loss_usd": 0.0, "sent": 0}, "today": {"profit_usd": 0.0, "loss_usd": 0.0, "sent": 0}}
    gas = [x["gas_usd"] for x in sent if x.get("gas_usd") is not None]
    avg = sum(gas) / len(gas) if gas else 0.0
    for bot, book in books.items():
        if bot in HIDDEN:
            continue
        for day, v in (book or {}).items():
            if not (isinstance(v, dict) and len(day) == 10 and day[4] == "-"):
                continue
            n = v.get("sent") or 0
            loss = (v.get("loss_usd") or 0) if not v.get("deploys") else min(v.get("loss_usd") or 0, n * avg)
            for part in ["total"] + (["today"] if day == today else []):
                t[part]["profit_usd"] += v.get("profit_usd") or 0
                t[part]["loss_usd"] += loss
                t[part]["sent"] += n
    t["avg_gas_usd"] = avg
    return t


def shown_events(events, avg):
    out = []
    for e in events:
        if e.get("bot") in HIDDEN or (e.get("deploys") and not e.get("sent")):
            continue
        if e.get("deploys"):
            e = {**e, "loss_usd": round(min(e.get("loss_usd") or 0, e["sent"] * avg), 6)}
        out.append({k: v for k, v in e.items() if k != "deploys"})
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


def only_units():
    """live/only_units.txt の名前（無ければ空＝全部動かす）。runner・送る係と同じ読み方。"""
    try:
        t = (R / "live" / "only_units.txt").read_text(encoding="utf-8")
    except OSError:
        return []
    return sorted({ln.split("#")[0].strip().removeprefix("paper:").strip() for ln in t.splitlines()} - {""})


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


def health_now():
    """12-17 02:30：健康診断を 1 分ごとに（RPC の詰まりをすぐ見つける）。結果は live/health_now.json（通知係が読む）と wiki にも書く。"""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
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
    trading = trading_view(raw, sent_all)
    try:
        lim = limits_view((R / "live" / "limits.yaml").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        lim = {}
    rh = load(R / "wiki" / "status" / "relay_health.json", {})
    # 12-20 03:50：liq_flash_l2 の市場の契約のデプロイ費用（auto_release の見積もり。12-19〜20 の 7 回で約 1 ドル）が損失に入っていなかった
    ar = {d: {"loss_usd": v.get("spent_est_usd") or 0, "deploys": v.get("deploys") or 0}
          for d, v in (load(R / "live" / "auto_release_state.json", {}).get("days") or {}).items() if isinstance(v, dict)}
    books["auto_release"] = ledger_totals(ar)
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
        "trading": trading,   # 12-22：画面の損益はこれを使う（デプロイ費と sUSDX の bot を除く）
        "limits": lim,
        "gate": {u: v["gate"] for u, v in (load(R / "wiki" / "status" / "ai_live.json", {}).get("units") or {}).items() if isinstance(v, dict) and v.get("gate")},
        "relay": {k: rh.get(k) for k in ("updated", "ok", "calls", "waits", "denied", "over_2s", "clogged", "actions", "excluded_nodes")} if rh else None,
        "ai_exec": {"sent": (ex.get("sent") or [])[-10:], "skipped": ex.get("skipped") or {}, "updated": ex.get("updated")},
        "ai_deployed": load(R / "live" / "ai_deployed.json", {}),
        "only": only_units(),      # 12-26：いま動かしている単位（空なら全部）。画面で止めた bot を「停止中」と出す
        # 12-20 オーナー「ーになってるところ、記載できるなら全てして」：AI の単位の行に paper の成績（runner の scoreboard）を出す
        "ai_paper": ai_paper(load(R / "live" / "ai_deployed.json", {})),
        # 12-20：送った取引の履歴（live/ai_live.py が wiki に足していく。利益は送る直前の試算）
        "ai_sent": sent_all[-20:],
        "health": health,
        "pnl_events": shown_events(load(R / "wiki" / "status" / "pnl.json", {}).get("events") or [], trading["avg_gas_usd"])[-20:],
        "balances": bal,
        "holdings": hold,
        "diag": dg,
    }
    before = load(OUT, {}).get("paper")
    pv = _bounded("paper", lambda: paper_view(before, rep["ai_deployed"], now), 5, took)
    rep["paper"] = pv if isinstance(pv, dict) and "units" in pv else before     # 失敗・時間切れの回は前の値（今日の足し算を失わない）
    dry = _bounded("paper_dryrun", lambda: bots("dryrun"), 3, took)
    rep["paper_dryrun"] = dry if isinstance(dry, list) else []
    rep["took_sec"] = {**took, "total": round(time.time() - now, 1)}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rep, ensure_ascii=False))
    print(rep["at"], len(rep["bots"]), "rows", json.dumps(rep["took_sec"], ensure_ascii=False))
    sys.stdout.flush()


if __name__ == "__main__":
    main()
    os._exit(0)  # 見切ったスレッド（daemon）を待たずに終える

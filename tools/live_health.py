#!/usr/bin/env python3
"""本番 bot の健康診断（読むだけ）。12-17 01:25・02:26 オーナー指示「今後このようなことは起きないように」「RPC が詰まったらすぐ検知」。

起きたこと（12-17）：本番の liq_flash_l2 が古い版のまま借り手を Base 2 人・Arbitrum 1 人・Polygon 0 人しか見ておらず（試し打ちは
数十〜百人）、送る係も古いコードのまま Moonwell の依頼を見送っていた。数字には出ていたのに誰も気づかなかった。
過去の wiki（notes/problems.md）でも、中継の容量切れ（P6）・中継の再起動中の接続拒否を「ルート無し」と覚える（P50）・
接続失敗を通常の判定と混ぜる（P18）が繰り返し起きている。

live_now.py（1 分ごと）と qd-sync（15 分ごと）が実行する。前回の数字（STATE）と比べて、次をチェーンごとに調べる：
  - blind       … 本番の見張りが試し打ちの 1 割未満（試し打ちが 20 人以上見張っているとき）
  - no_seed     … liq_flash_l2 の本番が試し打ちの見張りを読み込めていない
  - seed_stale  … 試し打ちの見張りの一覧（watch_<市場>.json）が 1 時間以上更新されていない
  - stale       … stats が 10 分以上更新されていない（bot が止まっている）
  - stalled     … stats は更新されているのに、前回から新しいブロックを 1 つも見ていない（RPC が詰まっている）
  - rpc_errors  … 前回から見たブロックのうち 2% 以上でエラー（RPC の接続切れ・断り）
  - outdated    … 契約が古い版（contract_outdated）
  - exec_skip   … 送る係が依頼を「entry でない」「契約が無い」で見送っている
  - relay_down  … 中継（127.0.0.1:8545）が 2 回続けて答えない（再起動中の 1 回は知らせない）
  - quota_low   … 本番（live）で使う提供元の月の枠の残りが 15% 未満
  - quota_out   … 送る直前の確かめに使う、いちばん速い口（config の daily の付いた口）の月の無料枠が切れた・今日の上限に達した。
                  オーナーの操作は要らないので、problems（要対応）でなく notes（お知らせ）に出す
  - live_denied … 中継が本番（live）の呼び出しを断った回数が前回から増えた（容量切れ）
  - observe_stale … 市場の観測（tools/observe_liq.py、約 6 分おき）が 90 分以上止まっている（12-31：12-26 から 5 日間、止まったことに誰も気づかなかった）
"""
import importlib.util
import json
import sys
import time
from pathlib import Path

R = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/ubuntu/quantdesk")
LIVE = R / "live" / "bots"
OUT = R / "wiki" / "status" / "live_health.json"
STATE = Path("/var/tmp/qd-health-prev.json")
RELAY_STATS = "http://127.0.0.1:8545/"
ERR_RATE = 0.02
STALE_SEC = 600
OBSERVE_SEC = 5400
STALL_WINDOW = 600   # 12-20 P106：差を比べる最短の間隔（live_now の 1 分ごとの呼び出しでは遅いチェーンが 0 ブロックに見えた）


def load(p, default):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return default


def per_chain(d):
    return {k: v for k, v in d.items() if isinstance(v, dict) and ("watching" in v or "candidates" in v)} if d else {}


def relay_stats():
    try:
        import requests
        return requests.get(RELAY_STATS, timeout=5).json()
    except Exception:  # noqa: BLE001
        return None


def relay_restart_blip(de, last_error):
    """12-22：中継の入れ替え（数秒）で各チェーンが 3 回ずつつながらず、ブロックの遅い Ethereum だけ率が 2% を超えて「要対応」と出ていた。
    中継につながらない失敗が 5 回以下なら知らせない。中継が止まったままなら relay_down と stalled が知らせる。"""
    s = str(last_error)
    return de <= 5 and "127.0.0.1" in s and "8545" in s and ("Max retries exceeded" in s or "Failed to establish" in s)


def stopped(root):
    """わざと止めているサービスの名前（deploy/stopped.txt。オーナーが live/owner_start.json で動かした分は除く）。"""
    try:
        spec = importlib.util.spec_from_file_location("owner_start", Path(__file__).resolve().parents[1] / "live" / "owner_start.py")      # 12-30：オーナーがスイッチで動かした分は、止めたものに数えない
        o = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(o)
        try:
            return set(o.stop_names(root))
        except o.Unread:      # git を読めない回：わざと止めたものを「止まっている」と知らせない
            return {n for n, _ in o.lines(root)}
    except OSError:
        return set()


def resting(bot_dir):
    """わざと休ませている市場の名前（liq_flash_l2 の rest_chains.json）。"""
    return set(load(Path(bot_dir) / "rest_chains.json", {}).get("rest") or {})


def quota_out(pv):
    """送る直前の確かめに使う、いちばん速い口（config の daily の付いた口）が使えないとき、その 1 行。
    12-31：chainstack_base が 12-27 に枠切れになり、確かめが 2.7 倍遅くなったのに、12-31 までだれも気づかなかった。"""
    d = pv.get("daily") or {}
    if not d or not d.get("out") and d.get("used", 0) < d.get("max", 0):
        return []
    why = "月の無料枠が切れている" if d.get("out") else f"今日の上限 {d.get('max', 0):,} 回に達した"
    return [{"bot": "relay", "chain": (pv.get("chains") or [""])[0], "kind": "quota_out", "info": True,
             "detail": f"いちばん速い口（{pv['name']}）の{why}。送る直前の確かめが遅くなる（戻れば自動でまた使う）"}]


def check(now=None, prev=None, relay=...):
    """(問題の一覧, 次回に比べる数字) を返す。prev は前回の数字（無ければ差分の項目は調べない）。"""
    now = now or time.time()
    prev = prev or {}
    cur = {}
    probs = []
    off = stopped(R)      # 12-22：deploy/stopped.txt でわざと止めた本番 bot は「止まっている」と知らせない
    for bot in sorted(p for p in LIVE.iterdir() if p.is_dir()):
        if f"qd-live-{bot.name.replace('_', '-')}.service" in off:
            continue
        send, dry = load(bot / "stats_send.json", {}), load(bot / "stats_dryrun.json", {})
        if not send:
            continue
        if dry.get("updated") and now - float(dry["updated"]) > 3600:
            dry = {}      # 12-22：止めた試し打ちの古い数字とは比べない
        upd = float(send.get("updated") or 0)
        if upd and now - upd > STALE_SEC:
            probs.append({"bot": bot.name, "kind": "stale", "detail": f"{int((now - upd) / 60)} 分更新なし"})
        if send.get("contract_outdated"):
            probs.append({"bot": bot.name, "kind": "outdated", "detail": "契約が古い版"})
        sc, dc = per_chain(send), per_chain(dry)
        if not sc and "watching" in send:
            sc = {"base": send}
        rest = resting(bot)
        for ch, v in sc.items():
            if ch in rest:      # 12-31：わざと休ませている 15 市場を「見張りの一覧が古い」と知らせ続けていた
                continue
            key = f"{bot.name}@{ch}"
            blocks, errors = int(v.get("blocks") or 0), int(v.get("errors") or 0)
            p = prev.get(key)
            # 12-20 P106：live_now（1 分ごと）と qd-sync（15 分ごと）が同じ STATE を使うので、前回との差が 1 分だと
            # 1 周が長い本番（11 市場を順に回す）の ethereum・optimism などが「0 ブロック」に見えて 1 回おきに stalled と出ていた。
            # 基準は STALL_WINDOW 以上たってから入れ替え、それまでは前の基準を持ち越して比べない
            if p and now - float(p.get("checked") or 0) < STALL_WINDOW:
                cur[key] = p
                p = None
            else:
                cur[key] = {"blocks": blocks, "errors": errors, "updated": upd, "checked": now}
            if p and upd and upd > float(p.get("updated") or 0):
                db, de = blocks - int(p.get("blocks") or 0), errors - int(p.get("errors") or 0)
                if db <= 0 and blocks:
                    probs.append({"bot": bot.name, "chain": ch, "kind": "stalled", "detail": "前回から新しいブロックを見ていない（RPC の詰まり）"})
                elif db > 0 and de / db > ERR_RATE and de >= 3 and not relay_restart_blip(de, v.get("last_error")):
                    probs.append({"bot": bot.name, "chain": ch, "kind": "rpc_errors",
                                  "detail": f"ブロック {db} 件中エラー {de} 件（{de / db:.0%}）：{str(v.get('last_error'))[:80]}"})
            w, dw = v.get("watching") or 0, (dc.get(ch) or {}).get("watching") or 0
            if dw >= 20 and w < dw * 0.1:
                probs.append({"bot": bot.name, "chain": ch, "kind": "blind", "detail": f"本番の見張り {w} 人 / 試し打ち {dw} 人"})
            if bot.name == "liq_flash_l2" and dw and "seeded_from_dryrun" not in v:
                probs.append({"bot": bot.name, "chain": ch, "kind": "no_seed", "detail": "試し打ちの見張りを読み込めていない"})
            wf = bot / f"watch_{ch}.json"
            if bot.name == "liq_flash_l2" and "seeded_from_dryrun" in v and wf.exists() and now - wf.stat().st_mtime > 3600:
                # 12-17 08:50：Polygon の一覧が 02:31 から更新されず（試し打ちの見直しが out of gas で毎回止まる）、本番は古い一覧のままだった
                probs.append({"bot": bot.name, "chain": ch, "kind": "seed_stale",
                              "detail": f"試し打ちの見張りの一覧が {int((now - wf.stat().st_mtime) / 60)} 分更新されていない"})
    ex = load(R / "wiki" / "status" / "ai_live_exec.json", {})
    for k, why in (ex.get("skipped") or {}).items():
        if "entry でない" in why or "契約が無い" in why:
            probs.append({"bot": "ai_live", "chain": k, "kind": "exec_skip", "detail": why})
    ob = load(R / "data" / "observe" / "latest.json", {}).get("updated")
    if ob and now - ob > OBSERVE_SEC and "qd-observe.timer" not in off:
        probs.append({"bot": "observe", "kind": "observe_stale", "detail": f"市場の観測が {int((now - ob) / 3600)} 時間止まっている（お金には関係しない）"})
    rs = relay_stats() if relay is ... else relay
    # 中継の入れ直しの間（数十秒。1 日 約 7 回）は前の回のまま（消えてまた出ない）
    cur["_quota_out"] = (prev.get("_quota_out") or []) if rs is None else [x for pv in rs.get("providers") or [] for x in quota_out(pv)]
    probs += cur["_quota_out"]
    if rs is None:
        # 12-19 23:40：設定を入れ替えた直後の再起動（鍵付き 96 本の確認で数十秒）で毎回 1 回だけ鳴っていた。2 回続けて答えないときだけ知らせる
        cur["_relay_down"] = int(prev.get("_relay_down") or 0) + 1
        if cur["_relay_down"] >= 2:
            probs.append({"bot": "relay", "kind": "relay_down", "detail": "中継（127.0.0.1:8545）が 2 回続けて答えない"})
    else:
        live_names = {k.split(":", 1)[1] for k in (rs.get("usage") or {}) if k.startswith("live:")}
        for pv in rs.get("providers") or []:
            rem = pv.get("remaining")
            if pv.get("name") in live_names and isinstance(rem, (int, float)) and rem < 0.15:
                probs.append({"bot": "relay", "chain": pv["name"], "kind": "quota_low", "detail": f"月の枠の残り {rem:.0%}"})
        dl = int((rs.get("denied") or {}).get("live") or 0)
        cur["_relay_denied_live"] = dl
        if "_relay_denied_live" in prev and dl > int(prev["_relay_denied_live"]):
            probs.append({"bot": "relay", "kind": "live_denied",
                          "detail": f"本番の呼び出しを断った回数が {dl - int(prev['_relay_denied_live'])} 回増えた（容量切れ）"})
    return probs, cur


def run(now=None):
    prev = load(STATE, {})
    probs, cur = check(now, prev)
    try:
        STATE.write_text(json.dumps(cur))
    except OSError:
        pass
    return {"updated": time.strftime("%Y-%m-%d %H:%M JST", time.gmtime((now or time.time()) + 9 * 3600)),
            "ok": not any(not p.get("info") for p in probs), "problems": [p for p in probs if not p.get("info")], "notes": [p for p in probs if p.get("info")]}


def main():
    rep = run()
    for p in (OUT, R / "live" / "health_now.json"):
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(rep, ensure_ascii=False, indent=1))
        except OSError:
            pass
    print(json.dumps(rep, ensure_ascii=False))


if __name__ == "__main__":
    main()

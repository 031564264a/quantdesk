#!/usr/bin/env python3
"""清算の市場の観測（読むだけ。取引は送らない・鍵に触らない）。約 6 分おきに 1 回だけ動いて終わる（deploy/qd-observe.timer）。

12-31：市場を測る単位 bots/u_liq_missed は、12-26 02:10 に runner ごと止めてから動いておらず、「どの市場に、いまの設備で取れる分が
残っているか」が誰にも見えなくなっていた（2 つ目の監査の指摘 2.1）。runner には戻さず、この道具が同じ読み方（unit.py の step）を
本番と切り離して動かす。
- 権限の無い qdbot・低い優先度・CPU は 1 つの 3 割まで。中継は research の列（混んだら先に断られる列）だけ＝本番の読み取りを遅らせない
- 前は 24 時間の窓だけで、過ぎた日の数字が残らなかった。日ごと・市場ごとの記録（days.json、日本時間の日付）を残す
- 「0 件」と「測れていない」を分ける：読めなかった時間（gaps_h）と、詳しく見られていない件の上乗せ（unseen_usd）を別に出す
- 読めなかった理由（gaps_why。最後のエラー）も出す：口が無い・番地なしのログを断る、を分けて直せるように
- 「残っていた分」は 12 秒以上取れる状態が続いた分（left12_usd）と 60 秒以上（left60_usd）。いまの bot は気づいてから 1〜8 秒でブロックに入る
出す物（data/observe/）：state.json（続きから読むための控え）、latest.json（24 時間のまとめ。tools/wiki_digest.py が市場の表にする）、days.json
"""
import calendar
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(os.environ.get("OBSERVE_OUT") or ROOT / "data" / "observe")
BUDGET_SEC = 240                  # 1 回に使う時間（qd-observe.service の打ち切り 330 秒より短く）
KEEP_SEC = 2 * 86400 + 3600       # 1 件ずつの記録を持つ時間（きのうの分を最後まで数え直せるように 2 日）
DAYS, TOP = 90, 30                # 日ごとの記録を残す日数と、1 日に名前を残す市場の数（合計は全部の分）


def load_unit(root=ROOT):
    spec = importlib.util.spec_from_file_location("u_liq_missed", Path(root) / "bots" / "u_liq_missed" / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.RELAY, m.HDR = "http://127.0.0.1:8545/research/", {"X-QD-Caller": "observe_liq"}
    m.STEP_BUDGET_SEC, m.MAX_EVENTS_PER_SOURCE, m.DISCOVER_PER_STEP = BUDGET_SEC, 25, 12
    m.KEEP, m.MAX_KEEP = KEEP_SEC, 12000
    return m


def day_of(t):
    return time.strftime("%Y-%m-%d", time.gmtime(t + 9 * 3600))


def day_start(d):
    return calendar.timegm(time.strptime(d, "%Y-%m-%d")) - 9 * 3600


def read(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def write(p, d):
    t = Path(p).with_suffix(".tmp")
    t.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(t, p)


def covered(state):
    """市場・チェーンごとの、読み終わった時間の合計（秒）。"""
    return {**(state.get("cover") or {}), **{f"chain:{c}": d.get("sec", 0) for c, d in (state.get("dstats") or {}).items()}}


def table(m, events, d):
    """日本時間の d の日の清算を、市場ごとにまとめる。"""
    rows, seen = {}, {}
    for e in events:
        if day_of(e["t"]) != d:
            continue
        g = (e.get("chain"), e.get("tx"), e.get("log_index"))
        if e.get("tx") and seen.setdefault(g, e["src"]) != e["src"]:      # 同じ清算を 2 つの市場の読み手が読んだら 1 回だけ
            continue
        r = rows.setdefault(e["src"], {"chain": e.get("chain"), "n": 0, "looked": 0, "net_usd": 0.0, "left12": 0, "left12_usd": 0.0,
                                       "left60_usd": 0.0, "same_block": 0, "unseen_usd": 0.0})
        r["n"] += 1
        net = e.get("net_usd")
        if net is None:                                                  # まだ詳しく見ていない・読めなかった：利益に数えず、上乗せ（ガス代の前）だけ残す
            r["unseen_usd"] += max(0.0, e.get("bonus_usd") or 0.0)
            continue
        r["looked"] += 1
        r["same_block"] += e.get("bucket") == "same_block"
        if m.unpriced(e):
            continue
        r["net_usd"] += max(0.0, net)
        if m.open12(e):
            r["left12"] += 1
            r["left12_usd"] += net
        if m.catchable(e):
            r["left60_usd"] += net
    for r in rows.values():
        for k in ("net_usd", "left12_usd", "left60_usd", "unseen_usd"):
            r[k] = round(r[k], 2)
    tot = {k: round(sum(r[k] for r in rows.values()), 2) for k in ("n", "looked", "net_usd", "left12", "left12_usd", "left60_usd", "same_block", "unseen_usd")}
    top = sorted(rows.items(), key=lambda x: -(x[1]["left12_usd"] * 1e6 + x[1]["net_usd"] + x[1]["unseen_usd"]))[:TOP]
    return {**tot, "markets_n": len(rows), "markets": dict(top)}


def gaps(m, got, d, since, now):
    """その日に読めていない時間（時間。0.5 時間より大きいものだけ）。市場は決め打ちの分、チェーンは署名で探す分。"""
    a, b = max(day_start(d), since), min(now, day_start(d) + 86400)
    names = [s["id"] for s in m.SOURCES] + [f"chain:{c}" for c in m.DISCOVER_CHAINS]
    miss = {n: round((b - a - got.get(n, 0)) / 3600, 1) for n in names}
    return {n: h for n, h in miss.items() if h > 0.5}


def run(m, out=None, now=None):
    out, t0 = Path(out or OUT), time.time()
    out.mkdir(parents=True, exist_ok=True)
    state, days = read(out / "state.json", {}), read(out / "days.json", {})
    since = state.setdefault("since", int(now or t0))
    was = covered(state)
    r = m.step(state)
    why = state.setdefault("why", {})
    why.update({k.replace("discover:", "chain:", 1): str(v)[:120] for k, v in (r.get("errors_detail") or {}).items()})
    now = now or time.time()
    today = day_of(now)
    reads = state.setdefault("day_read", {})
    got = reads.setdefault(today, {})
    for k, v in covered(state).items():
        got[k] = got.get(k, 0) + max(0, v - was.get(k, 0))
    for d in (day_of(now - 86400), today):
        if day_start(d) + 86400 > since:                                 # 観測を始める前の日は書かない（0 件に見えてしまう）
            gap = gaps(m, reads.get(d, {}), d, since, now)
            days[d] = {**table(m, state["events"], d), "gaps_h": gap, "gaps_why": {n: why[n] for n in gap if n in why},
                       "from": int(max(since, day_start(d))), "at": int(now)}
    state["day_read"] = {d: v for d, v in reads.items() if d >= day_of(now - 2 * 86400)}
    days = {d: days[d] for d in sorted(days)[-DAYS:]}
    write(out / "state.json", state)
    write(out / "days.json", days)
    write(out / "latest.json", {"updated": int(now), "since": since, "took_sec": round(time.time() - t0, 1), **r})
    return days[today]


def main():
    t0, d = time.time(), None
    d = run(load_unit())
    print(f"{time.time() - t0:.0f} 秒・きょう：清算 {d['n']} 件（詳しく見た {d['looked']} 件）・全体の利益 {d['net_usd']:.2f} ドル・12 秒以上残っていた {d['left12_usd']:.2f} ドル"
          f"・読めていない所 {len(d['gaps_h'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

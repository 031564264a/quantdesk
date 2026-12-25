"""本番と paper の歩留まり（見えた機会 → プラス → 依頼 → 送信）と、単位ごとの CPU を、wiki の成績表 2 版の差で出す（メタ役が毎回使う）。

使い方：git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki のあと
  python tools/funnel.py [時間（既定 24）]
読むだけ。RPC・鍵・サーバーは使わない。12-25 meta：日報で 2 回続けて「数えていない」と書いていた歩留まりを、手で数えずに出すため。

数字の読み方：
- 先に取られた・先に見つけた・不明は件数で、金額ではない。Moonwell（Base）のように 1 件 1 ドル未満ばかりの市場が上に来る。
- 見込みの合計は試算で、実現した利益ではない。実現した額は status/pnl.json。
- 累計が前の版より小さい（単位が数え直した）ときは 0 と数える。
- CPU は成績表の cpu_ms（1 回の CPU のならした値）× 回数。単位の中の別スレッドの分は入らない。
"""
import json
import subprocess
import sys
import time

REF = "origin/wiki"
BOARD = "status/runner_ds.scoreboard.json"      # qd-runner-fast・fast2 の成績も写される 1 枚（runner/runner.py）
RACE = ("won_race", "lost_race", "unknown")


def num(d, *keys):
    for k in keys:
        d = d.get(k) if isinstance(d, dict) else None
    return d if isinstance(d, (int, float)) and not isinstance(d, bool) else 0


def grew(a, b, *keys):
    return max(0, num(b, *keys) - num(a, *keys))


def rows(old, new):
    """単位ごとの差。調査専用（research）は入れない。"""
    dt = max(1, num(new, "updated") - num(old, "updated"))
    out = []
    for name, b in (new.get("board") or {}).items():
        if not isinstance(b, dict) or b.get("research"):
            continue
        prev = (old.get("board") or {}).get(name)
        a = prev or {}
        runs = grew(a, b, "runs") if prev else 0      # 新しい単位の CPU は、動いていた時間が分からないので数えない
        out.append({"unit": name, "live": bool(b.get("fast")), "new": prev is None, "intent_ever": bool(b.get("had_intent")),
                    **{k: grew(a, b, "latest", "race_cum", k) for k in RACE},
                    **{k: grew(a, b, "totals", k) for k in ("opportunities", "positive", "positive_verified")},
                    "est": grew(a, b, "totals", "est_net_usd"),
                    "core": runs * num(b, "cpu_ms") / 1000 / dt, "state_core": runs * num(b, "state_ms") / 1000 / dt})
    return out


def total(rs):
    keys = RACE + ("opportunities", "positive", "positive_verified", "est", "core", "state_core")
    return {"units": len(rs), "new": sum(r["new"] for r in rs), "seen_any": sum(1 for r in rs if any(r[k] for k in RACE)),
            "intent_ever": sum(r["intent_ever"] for r in rs), **{k: sum(r[k] for r in rs) for k in keys}}


def git(*a):
    return subprocess.run(["git", *a], capture_output=True, check=True).stdout.decode("utf-8", "replace")


def pick(log, since):
    """git log の行（新しい順の「版 時刻」）から、いちばん新しい版と、since 以後でいちばん古い版。"""
    v = [(h, int(t)) for h, t in (x.split() for x in log.splitlines() if x.strip())]
    return (v[0], min((x for x in v if x[1] >= since), key=lambda x: x[1], default=v[0])) if v else None


def load(h, path):
    return json.loads(git("show", f"{h}:{path}"))


def main(hours=24.0):
    got = pick(git("log", f"--since={int(time.time() - (hours + 2) * 3600)}", "--format=%h %ct", REF, "--", BOARD), time.time() - hours * 3600)
    if not got or got[0] == got[1]:
        print("比べる 2 つの版が無い（wiki を fetch したか確かめる）")
        return 1
    (h1, t1), (h0, t0) = got
    rs = rows(load(h0, BOARD), load(h1, BOARD))
    p1, p0 = (load(h, "status/pnl.json").get("sum", {}) for h in (h1, h0))
    at = lambda t: time.strftime("%m-%d %H:%M", time.gmtime(t + 9 * 3600))  # noqa: E731
    print(f"{at(t0)} → {at(t1)} JST（{(t1 - t0) / 3600:.1f} 時間）")
    print("| | 単位（うち新しい） | 他人が取ったのを見た | 先に見つけた・先に取られた・不明 | 機会 | プラス（本番と同じ試算） | 見込みの合計（試算、ドル） | 依頼を出したことがある | CPU（コア。うち状態の読み書き） |")
    print("|---|---|---|---|---|---|---|---|---|")
    for label, live in (("本番に置いた単位", True), ("paper", False)):
        t = total([r for r in rs if r["live"] is live])
        print(f"| {label} | {t['units']}（{t['new']}） | {t['seen_any']} 本 | {t['won_race']}・{t['lost_race']}・{t['unknown']} | {t['opportunities']} | "
              f"{t['positive']}（{t['positive_verified']}） | {t['est']:.2f} | {t['intent_ever']} 本 | {t['core']:.2f}（{t['state_core']:.2f}） |")
    print(f"送信（全部の bot）{grew(p0, p1, 'sent')} 件・デプロイ {grew(p0, p1, 'deploys')} 回・現金の差 {num(p1, 'net_cash_usd') - num(p0, 'net_cash_usd'):+.3f} ドル（sUSDX の元手も含む）")
    print("本番で先に取られた数の上位：", "、".join(f"{r['unit']} {r['lost_race']}" for r in sorted(rs, key=lambda r: -r["lost_race"]) if r["live"] and r["lost_race"])[:600])
    print("CPU の上位：", "、".join(f"{r['unit']} {r['core']:.3f}" for r in sorted(rs, key=lambda r: -r["core"])[:10]))
    print("状態の読み書きの上位：", "、".join(f"{r['unit']} {r['state_core']:.3f}" for r in sorted(rs, key=lambda r: -r["state_core"])[:6]))
    return 0


if __name__ == "__main__":
    sys.exit(main(*(float(x) for x in sys.argv[1:2])))

#!/usr/bin/env python3
"""push した後に 1 回：サーバーが取り込んだか・関係するサービスを入れ直したか・落ちずに動いているかを、その場で確かめる（読むだけ）。
12-31 オーナー指示「サーバーの15分の同期を待つんじゃなくてすぐ再起動して同期して確かめるようにしてすべてのことをね」。

使い方： python tools/after_push.py [コミット（書かなければ origin/main）] [--wait 秒（既定 300）]

サーバーは 15 秒ごとに main を見て取り込み（deploy/qd-pull.sh）、入れ直した結果を livestatus ブランチの live_now.json の sync に出す。
ここは git だけで読む（配信側の 5 分の使い回しに当たらない）。鍵もサーバーへの接続も要らない。
終わり方：0＝取り込み済みで、問題なし。1＝落ちている・動いていない物がある。2＝時間内に取り込まれない
（vlCVX を動かしている週の木曜、日本時間の 8:40〜9:01 だけはサーバーが休む）。
"""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REF = "refs/remotes/origin/livestatus"
SETTLE_SEC = 20      # 入れ直してから、この秒数たっても動いていれば「落ちていない」とみる
DEPLOY = re.compile(r"bots/[^/]+/(live/|prospect\.json)|live/(ai_reviewed\.json|only_units\.txt|ai_live\.py|shared/|prospects/)|tools/prospect\.py")      # 契約のデプロイに関わるファイル（12-31：票が通ると置かれる）


def git(*a):
    r = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, encoding="utf-8", timeout=60)
    if r.returncode:
        raise RuntimeError(f"git {a[0]}: {r.stderr.strip()[:200]}")
    return r.stdout.strip()


def latest():
    git("fetch", "-q", "--depth=1", "origin", f"+refs/heads/livestatus:{REF}")
    return json.loads(git("show", f"{REF}:live_now.json"))


def contains(head, want):
    """サーバーの版 head に、確かめたいコミット want が入っているか。"""
    if not head or head == want:
        return bool(head)
    for again in (False, True):
        r = subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", want, head], capture_output=True, timeout=60)
        if r.returncode in (0, 1) or again:
            return r.returncode == 0
        git("fetch", "-q", "origin", "main")      # 手元にまだ無い、もっと新しい版をサーバーが持っている
    return False


def judge(d, deploys=False):
    """1 分ごとのデータ 1 つを読む。→ (見終わったか, 悪い所, 伝える行)"""
    s = d.get("sync") or {}
    svc, units, bad, say = s.get("services") or {}, s.get("units") or {}, [], []
    seen = (d.get("t") or 0) + ((d.get("took_sec") or {}).get("total") or 0)
    done = not (svc or units) or seen >= (s.get("restarted_at") or 0) + SETTLE_SEC
    for n, v in svc.items():
        ok = v.get("state") == "active" and not v.get("again")
        say.append(f"  入れ直し {n}：{'動いている' if ok else '状態 ' + str(v.get('state')) + '・自動の再起動 ' + str(v.get('again')) + ' 回'}")
        if not ok:
            bad.append(n)
    if s.get("pulled") is None:
        say.append("  取り込みは 3 分ごとの道（qd-sync）で済んだ。入れ直しの記録は無い")
    elif not svc:
        say.append("  入れ直しが要るサービスは無い")
    if s.get("tracebacks"):
        bad.append("エラーの記録")
        say.append(f"  入れ直した後のエラーの記録 {s['tracebacks']} 件：{' ／ '.join(s.get('errors') or []) or '中身は読めない'}")
    elif svc and s.get("tracebacks", 0) is None:
        say.append("  エラーの記録は読めなかった（サーバーの権限）")
    for u, v in units.items():
        if v.get("error"):
            bad.append(u)
        say.append(f"  単位 {u}：{'新しい版で回っている' if v.get('ran') and not v.get('error') else 'エラー ' + v['error'] if v.get('error') else 'まだ回っていない'}")
        done = done and (v.get("ran") or bool(v.get("error")))
    if deploys:
        dep = s.get("deploy") or {}
        if s.get("pulled") and (dep.get("at") or 0) < s["pulled"]:
            done = False
            say.append("  契約のデプロイの係：まだ（取り込みのすぐ後に動く）")
        else:
            say += [f"  契約のデプロイの係：{u} {v}" for u, v in (dep.get("units") or {}).items()] or ["  契約のデプロイの係：新しく置くものは無い"]
    for x in (d.get("health") or {}).get("problems") or []:
        say.append(f"  健康診断：{x.get('bot')}{'・' + x['chain'] if x.get('chain') else ''} {str(x.get('detail') or x.get('kind'))[:160]}")
    return done, bad, say


def main(argv=None, sleep=time.sleep, now=time.time):
    p = argparse.ArgumentParser()
    p.add_argument("commit", nargs="?", default="origin/main")
    p.add_argument("--wait", type=int, default=300)
    a = p.parse_args(argv)
    want = git("rev-parse", a.commit)
    made, t0, first, res = int(git("show", "-s", "--format=%ct", want)), now(), None, None
    deploys = any(DEPLOY.match(f) for f in git("show", "--name-only", "--format=", want).splitlines())
    while True:
        try:
            d = latest()
            if contains((d.get("sync") or {}).get("head"), want):
                if first is None:
                    first = now()
                    pulled = d["sync"].get("pulled")
                    print(f"{want[:10]}：サーバーに入った" + (f"（コミットから {pulled - made} 秒で取り込み、{first - made:.0f} 秒で確認）" if pulled else f"（コミットから {first - made:.0f} 秒で確認）"))
                res = judge(d, deploys)
                if res[0]:
                    break
        except (RuntimeError, ValueError, subprocess.TimeoutExpired) as e:
            print(f"  読めなかった（また読む）：{str(e)[:160]}")
        if now() - t0 > a.wait:
            break
        sleep(5)
    if res is None:
        print(f"{want[:10]}：{a.wait} 秒待っても、サーバーに入っていない（vlCVX を動かしている週の木曜 8:40〜9:01 は休み。ほかの時刻なら deploy/qd-pull.sh と qd-sync を疑う）")
        return 2
    print("\n".join(res[2]))
    print("問題あり：" + "、".join(res[1]) if res[1] else "問題なし" if res[0] else "まだ見終わっていない（もう一度動かす）")
    return 1 if res[1] else 0 if res[0] else 2


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

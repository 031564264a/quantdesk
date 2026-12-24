"""偵察役：流し見で大きく稼いで見えるのに、仕分けの表に番地が載っただけで判定の本文が無い呼び出し先を、受領書で一度に見る（12-24 scout-pc）。

なぜ：scout_batch_hits.py は、番地が表に 1 度でも載ると「台帳にあり」にして候補から外す。載っただけで
だれも中身を読んでいない相手が、額の上位に残っていた（12-24 13:35：130 契約）。
読むだけ。RPC は tools/rpc_quick.py（公開ノード）だけ。1 契約 2 取引。
輪（増えただけ）になったものだけを出す。**この額は残った額ではない**：Uniswap v4 へ払った native と、ブロックの作り手への
払いは受領書に出ない。必ず前後のブロックの残高（送り主＋契約）で締める（12-24 は 6 契約とも、ほぼ 0 だった）。

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_unjudged.py [--days 3] [--top 130] [--out x.json]
"""
import argparse
import datetime
import glob
import json
import os
import re
import subprocess
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUTO = re.compile(r"earners/[a-z0-9-]+-(0x)?[0-9a-f]{8}\.md")   # 自動で書かれた稼ぎ手の行（判定の本文ではない）


def git(*a):
    return subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True, encoding="utf-8").stdout


def judged(files, addr8):
    """番地の頭 8 桁が、まとめの表・自動の行のほかの文書に出ているか。"""
    return any(addr8 in t for f, t in files.items() if "batch-" not in f and "INDEX" not in f and not AUTO.search(f))


def net(r):
    """送り主＋呼び出し先の差し引き。ほどいた分は native に、付けた value は引く。"""
    out = defaultdict(int)
    for a in {r["from"], r["to"]}:
        for tk, v in ((r.get("erc20_net") or {}).get(a) or {}).items():
            out[tk] += int(v)
        for tk, v in ((r.get("wrap_net") or {}).get(a) or {}).items():
            out[tk] += int(v)
            out["native"] -= int(v)
    out["native"] -= int(r.get("value_wei") or 0)
    return {k: v for k, v in out.items() if v}


def kind(r):
    if r.get("status") != 1:
        return "fail"
    v = net(r).values()
    pos, neg = any(x > 0 for x in v), any(x < 0 for x in v)
    return "swap" if pos and neg else "loop" if pos else "pay" if neg else "flat"


def receipts(chain, txs):
    out = {}
    for i in range(0, len(txs), 12):
        p = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "rpc_quick.py"), chain, "--file", "-"], cwd=ROOT,
                           input=json.dumps({"txs": txs[i:i + 12]}).encode(), capture_output=True, env=dict(os.environ, PYTHONUTF8="1"))
        try:
            out.update({r["tx"]: r for r in json.loads(p.stdout)["txs"] if "from" in r and r.get("to")})
        except (ValueError, KeyError):
            pass
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--top", type=int, default=130)
    ap.add_argument("--out")
    a = ap.parse_args()
    today = datetime.date.today()
    days = [str(today - datetime.timedelta(days=i)) for i in range(a.days)]
    agg, seen = {}, set()
    for f in git("ls-tree", "-r", "origin/wiki", "--name-only", "status/scout_tx_hits").split():
        if not any(d in f for d in days):
            continue
        for ln in git("show", "origin/wiki:" + f).splitlines():
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            n = r.get("net_usd") or 0
            if r.get("tx") in seen or abs(n) > 10000:
                continue
            seen.add(r.get("tx"))
            g = agg.setdefault((r.get("chain"), (r.get("to") or "").lower()), {"n": 0, "usd": 0.0, "from": set(), "neg": 0, "tx": []})
            g["n"] += 1
            g["usd"] += n - (r.get("gas_usd") or 0)
            g["from"].add(r.get("from"))
            g["neg"] += n < 0
            g["tx"].append(r.get("tx"))
    files = {f.replace("\\", "/"): open(f, encoding="utf-8", errors="ignore").read().lower() for f in glob.glob(os.path.join(ROOT, "notes", "**", "*.md"), recursive=True)}
    rows = []
    for (ch, to), g in sorted(agg.items(), key=lambda x: -x[1]["usd"]):
        if len(rows) >= a.top:
            break
        if not to or len(g["from"]) > 6 or g["n"] < 4 or g["neg"] > g["n"] * 0.3 or judged(files, to[2:10]):
            continue
        rows.append({"chain": ch, "to": to, "n": g["n"], "usd": round(g["usd"], 2), "tx": [g["tx"][len(g["tx"]) // 4], g["tx"][-1]]})
    by = defaultdict(list)
    for r in rows:
        by[r["chain"]] += r["tx"]
    got = {}
    for ch, l in by.items():
        got.update(receipts(ch, l))
    print(f"流し見 {len(seen)} 件、判定の本文が無い契約 {len(rows)}、受領書 {len(got)}/{sum(len(v) for v in by.values())}")
    for r in rows:
        r["kinds"] = [kind(got[t]) if t in got else "unread" for t in r["tx"]]
        if "loop" in r["kinds"]:
            print(r["chain"], r["to"], r["n"], r["usd"], r["kinds"], [(t, got[t]["block"], net(got[t])) for t in r["tx"] if t in got])
    if a.out:
        json.dump(rows, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()

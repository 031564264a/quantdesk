"""偵察役：流し見の薄いチェーンで、ブロックを丸ごと読んで「台帳にも当たりにも無い、増えただけの相手」を探す（12-23 scout-pc）。

読むだけ。RPC は tools/rpc_quick.py（公開ノード・読むだけ・1 回 60 呼び出しまで）を呼ぶ。自分では RPC に触らない。
なぜ：サーバーの流し見は bsc 6%・polygon 15%・optimism 21% のブロックしか読んでいない（notes/coverage_axes.md の「まだ」の行）。
見ていないブロックに別の型の相手がいるかは、散らした所を丸ごと読んで、知っている呼び出し先の割合を数えれば分かる。

数えるもの：取引ごとに「送り主＋呼び出し先」の ERC20 の差し引き（包み・ほどきのログも足す）。
  gain  : 増えたトークンだけ。受領書に value は無いので、native を払った買い手も混ざる（例の取引の value を別に見る）
  topics: 知らない呼び出し先が出したイベントの印（型を見分けるため）
known：呼び出し先か送り主の先頭 10 文字が notes/ か wiki の status/scout_tx_hits にある。

使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_blocks.py bsc --blocks 300 --hours 72 --json out.json
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
XFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
DEP = "0xe1fffcc4923d04b559f4d29a8bfc6cda04eb5b0d3c460751c2402c5c5cc9109c"
WDR = "0x7fcf532c15f0a6db0bd6d0e038bea71d30d808c7d98cb3bf7268a95bf5081b65"


def quick(chain, calls):
    p = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", "-"],
                       input=json.dumps({"calls": [{"method": m, "params": a} for m, a in calls]}).encode(),
                       capture_output=True, env=dict(os.environ, PYTHONUTF8="1"))
    try:
        return [c.get("result") for c in json.loads(p.stdout)["calls"]]
    except Exception:  # noqa: BLE001
        return [None] * len(calls)


def known_set(chain):
    seen = set()
    for f in glob.glob(os.path.join(ROOT, "notes", "**", "*.md"), recursive=True):
        with open(f, encoding="utf-8", errors="replace") as h:
            seen.update(x.lower() for x in re.findall(r"0x[0-9a-fA-F]{8}", h.read()))
    names = subprocess.run(["git", "-C", ROOT, "ls-tree", "--name-only", "origin/wiki", "status/scout_tx_hits/"],
                           capture_output=True).stdout.decode().split()
    for n in names:
        out = subprocess.run(["git", "-C", ROOT, "show", "origin/wiki:" + n], capture_output=True).stdout.decode("utf-8", "replace")
        for ln in out.splitlines():
            if chain in ln:
                seen.update(re.findall(r'"(0x[0-9a-f]{8})[0-9a-f]{32}"', ln))
    return seen


def flows(r):
    """送り主＋呼び出し先の差し引き {トークン: 量}。"""
    side, net = {r["from"], r.get("to")}, Counter()
    for g in r["logs"]:
        t = g["topics"]
        if not t:
            continue
        if t[0] == XFER and len(t) == 3 and len(g["data"]) >= 66:
            v = int(g["data"][2:66], 16)
            if "0x" + t[1][26:] in side:
                net[g["address"]] -= v
            if "0x" + t[2][26:] in side:
                net[g["address"]] += v
        elif t[0] in (DEP, WDR) and len(t) == 2 and len(g["data"]) >= 66 and "0x" + t[1][26:] in side:
            net[g["address"]] += int(g["data"][2:66], 16) * (1 if t[0] == DEP else -1)
    return {k: v for k, v in net.items() if v}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chain")
    ap.add_argument("--blocks", type=int, default=240)
    ap.add_argument("--hours", type=float, default=72)
    ap.add_argument("--json", default="")
    o = ap.parse_args()
    head = int(quick(o.chain, [("eth_blockNumber", [])])[0], 16) - 20
    a, b = quick(o.chain, [("eth_getBlockByNumber", [hex(head), False]), ("eth_getBlockByNumber", [hex(head - 5000), False])])
    sec = (int(a["timestamp"], 16) - int(b["timestamp"], 16)) / 5000
    span = int(o.hours * 3600 / sec)
    nums = [head - span * i // o.blocks for i in range(o.blocks)]
    known, n_tx, n_ok, n_known, got = known_set(o.chain), 0, 0, 0, 0
    grp = defaultdict(lambda: {"n": 0, "gain": 0, "fail": 0, "from": set(), "ex": None, "topics": Counter(), "tok": Counter()})
    for i in range(0, len(nums), 40):
        for blk in quick(o.chain, [("eth_getBlockReceipts", [hex(x)]) for x in nums[i:i + 40]]):
            if not blk:
                continue
            got += 1
            for r in blk:
                if not r.get("to"):
                    continue
                n_tx += 1
                ok = r["status"] == "0x1"
                if not r["logs"] and ok:
                    continue
                n_ok += 1
                if r["to"][:10] in known or r["from"][:10] in known:
                    n_known += 1
                    continue
                g = grp[r["to"]]
                g["n"] += 1
                g["from"].add(r["from"])
                if not ok:
                    g["fail"] += 1
                    continue
                f = flows(r)
                if f and min(f.values()) > 0 and r["to"] not in f:
                    g["gain"] += 1
                    g["ex"] = r["transactionHash"]
                    g["tok"].update(f.keys())
                g["ex"] = g["ex"] or r["transactionHash"]
                g["topics"].update({x["topics"][0][:10] for x in r["logs"] if x["topics"]})
    rows = [dict(to=k, n=v["n"], gain=v["gain"], fail=v["fail"], froms=len(v["from"]), ex=v["ex"], topics=v["topics"].most_common(8), tok=v["tok"].most_common(4))
            for k, v in grp.items()]
    rows.sort(key=lambda x: (-x["gain"], -x["n"]))
    out = {"chain": o.chain, "sec": sec, "blocks": got, "head": head, "hours": o.hours, "txs": n_tx, "with_logs_or_fail": n_ok, "known": n_known, "rows": rows}
    if o.json:
        with open(o.json, "w", encoding="utf-8") as h:
            json.dump(out, h)
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}), "unknown_to", len(rows), "gain_to", sum(1 for r in rows if r["gain"]))


if __name__ == "__main__":
    main()

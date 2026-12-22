"""偵察役：値下がりの日の決まった時間だけ、全部のチェーンでイベントの印を探す（契約の番地は絞らない。12-23 scout-pc）。

なぜ：清算の固定の報酬（Liquity 型など）は値下がりの日に固まる。台帳は 7 日の件数で並ぶので、Flare の Enosys Loans（148 日で約 9,170 ドル）は「7 日に 1 件」に見えていた。
読むだけ。tools/rpc_quick.py（公開ノード）を呼ぶ。ログが読めなかったチェーンは「読めない」と出す（0 件とは書かない）。
使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_crashwin.py <始まり unix 秒> <終わり unix 秒> <印,印,…> [--skip ethereum,base] [--only flr] [--out x.jsonl]
"""
import argparse
import collections
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))


def quick(chain, calls):
    p = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", "-"],
                       input=json.dumps({"calls": [{"method": m, "params": a} for m, a in calls]}).encode(),
                       capture_output=True, env=dict(os.environ, PYTHONUTF8="1"))
    try:
        r = json.loads(p.stdout)["calls"]
    except Exception:  # noqa: BLE001
        r = []
    return r + [{}] * (len(calls) - len(r))


def ts(chain, n):
    b = quick(chain, [("eth_getBlockByNumber", [hex(n), False])])[0].get("result")
    return int(b["timestamp"], 16) if b else None


def block_at(chain, t, head, ht):
    """時刻 t の直前のブロック（割線で数回。誤差 60 秒まで）"""
    lo, lt = max(1, head - 100000), None
    lt = ts(chain, lo)
    if not lt or lt >= ht:
        return None
    n, hi, hit = lo, head, ht
    for _ in range(8):
        n = max(1, int(hi - (hit - t) * (hi - lo) / max(1, hit - lt)))
        nt = ts(chain, n)
        if nt is None:
            return None
        if abs(nt - t) < 60:
            return n
        if n == hi or n == lo:
            return n
        lo, lt, hi, hit = (n, nt, hi, hit) if abs(hi - n) < abs(n - lo) else (lo, lt, n, nt)
        if lo > hi:
            lo, lt, hi, hit = hi, hit, lo, lt
        if lt == hit:
            return n
    return n


def one(a):
    chain, t0, t1, topics = a
    try:
        h = quick(chain, [("eth_getBlockByNumber", ["latest", False])])[0].get("result")
        if not h:
            return chain, "先頭が読めない", []
        head, ht = int(h["number"], 16), int(h["timestamp"], 16)
        b0, b1 = block_at(chain, t0, head, ht), block_at(chain, t1, head, ht)
        if not b0 or not b1 or b1 <= b0:
            return chain, "昔のブロックが読めない", []
        step = max(1000, min(5000, (b1 - b0) // 40 + 1))
        seg = [(x, min(x + step - 1, b1)) for x in range(b0, b1, step)][:200]
        out, bad = [], 0
        for i in range(0, len(seg), 20):
            for r in quick(chain, [("eth_getLogs", [{"topics": [topics], "fromBlock": hex(x), "toBlock": hex(y)}]) for x, y in seg[i:i + 20]]):
                if not isinstance(r.get("result"), list) or r.get("unconfirmed_empty"):
                    bad += 1
                else:
                    out += r["result"]
        return chain, f"区間 {len(seg)}・読めない {bad}（{b0}〜{b1}）", out
    except Exception as e:  # noqa: BLE001
        return chain, "失敗 " + str(e)[:80], []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("t0", type=int)
    ap.add_argument("t1", type=int)
    ap.add_argument("topics")
    ap.add_argument("--skip", default="")
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    d = json.loads(subprocess.run(["git", "show", "origin/wiki:status/public_rpcs.json"], capture_output=True).stdout)
    names = [c["name"] for c in d if c["name"] not in a.skip.split(",") and (not a.only or c["name"] in a.only.split(","))]
    f = open(a.out, "w", encoding="utf-8") if a.out else None
    with ThreadPoolExecutor(8) as ex:
        for ch, note, logs in ex.map(one, [(c, a.t0, a.t1, a.topics.split(",")) for c in names]):
            n = collections.Counter((x["address"].lower(), x["topics"][0][:10]) for x in logs)
            print("|", ch, "|", note, "|", len(logs), "|", dict(n.most_common(8)), "|", flush=True)
            if f:
                f.write(json.dumps({"chain": ch, "note": note, "logs": logs}) + "\n")
                f.flush()


if __name__ == "__main__":
    main()

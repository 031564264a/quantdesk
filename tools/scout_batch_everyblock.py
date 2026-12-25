"""偵察役：毎ブロックの先頭近くで、同じ宛先が高い優先手数料でくり返し呼ばれているものを並べる（12-25 scout-pc）。

なぜ：PulseChain の写しの Lido（1 ブロックに 23.4375 枚の発行の枠）は、14 日以上 毎ブロック取り合われていたのに、発行と売りが
別の取引で受領書が「片側だけ」に見え、台帳にも流し見の候補にも出なかった。ブロックの先頭に同じ宛先が並ぶことだけが印だった。
読むだけ。公開 RPC（tools/rpc_quick.py、1 チェーン 1 回・ブロック --n 個）。

使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_everyblock.py --chains pls,bsc,gnosis [--n 24] [--ratio 5]
出る行：チェーン・宛先・関数・出たブロックの数・送り主の数・ガスの値段 ÷ そのブロックの中央値（中央）・例の取引
"""
import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))


def quick(chain, calls):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump({"chain": chain, "calls": calls}, f)
    try:
        p = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", f.name],
                           capture_output=True, encoding="utf-8", timeout=100)
        return json.loads(p.stdout).get("calls", [])
    except (ValueError, subprocess.TimeoutExpired):
        return []
    finally:
        os.unlink(f.name)


def rank(blocks, ratio=5.0, head=5, min_blocks=3):
    """ブロック（取引の全体つき）の並びから、先頭 head 本か中央値の ratio 倍以上の取引を (宛先, 関数) ごとに数える。"""
    g = defaultdict(lambda: {"blocks": set(), "from": set(), "r": [], "tx": None})
    for b in blocks:
        txs = [t for t in b.get("transactions", []) if isinstance(t, dict)]
        prices = [int(t.get("gasPrice") or "0x0", 16) for t in txs]
        med = statistics.median(prices) if prices else 0
        for i, (t, p) in enumerate(zip(txs, prices)):
            if not t.get("to") or p <= 0 or not med:
                continue            # システムの取引（ガスの値段 0）と契約の作成
            r = p / med
            if i >= head and r < ratio:
                continue
            x = g[(t["to"].lower(), (t.get("input") or "0x")[:10])]
            x["blocks"].add(b["number"])
            x["from"].add(t["from"])
            x["r"].append(r)
            x["tx"] = t["hash"]
    rows = [(k[0], k[1], len(v["blocks"]), len(v["from"]), statistics.median(v["r"]), v["tx"]) for k, v in g.items()]
    return sorted([r for r in rows if r[2] >= min_blocks], key=lambda r: -r[2])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chains", required=True)
    ap.add_argument("--n", type=int, default=24)
    ap.add_argument("--ratio", type=float, default=5.0)
    ap.add_argument("--top", type=int, default=6)
    a = ap.parse_args()
    for ch in a.chains.split(","):
        h = quick(ch, [{"method": "eth_blockNumber", "params": []}])
        if not h or not h[0].get("result"):
            print(f"| {ch} | 読めない |", flush=True)
            continue
        top = int(h[0]["result"], 16) - 5
        r = quick(ch, [{"method": "eth_getBlockByNumber", "params": [hex(top - i), True]} for i in range(a.n)])
        blocks = [c["result"] for c in r if c.get("result")]
        print(f"## {ch}: {len(blocks)}／{a.n} ブロック（{top} まで）、取引 {sum(len(b['transactions']) for b in blocks)}", flush=True)
        for to, sel, n, fr, m, tx in rank(blocks, a.ratio)[:a.top]:
            print(f"| {ch} | {to} | {sel} | {n} | {fr} | {m:.1f} | {tx} |", flush=True)


if __name__ == "__main__":
    main()

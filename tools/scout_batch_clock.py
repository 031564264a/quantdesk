"""偵察役：決まった時刻（毎日・毎時）の直後のブロックで、ガスの値段が跳ねる（宛先・関数）を探す（12-23 scout-pc）。

読むだけ。RPC は tools/rpc_quick.py（公開ノード・読むだけ・1 回 60 呼び出しまで）を呼ぶ。自分では RPC に触らない。
なぜ：決まった時刻に誰でも取れる利益があると、取り合いでガスの値段が跳ねる。宛先が毎日同じなら、流し見の件数では見えない
1 日 1 回の仕事が見つかる（12-23 に Polygon の RAIN を見つけた。notes/earners/2026-12-23-polygon-rain-daily-epoch）。

使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_clock.py polygon                       毎日 00:00 UTC を 8 日分
  PYTHONUTF8=1 python tools/scout_batch_clock.py polygon --hours 1-23 --days 3  毎時を 3 日分
出力：同じ時刻に 2 日以上出た組（日数・時刻・中央値の何倍か・送り主の数・例の取引）。これは候補で、受領書の確認が要る。
"""
import argparse
import json
import os
import statistics
import subprocess
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
SKIP = {"0xa9059cbb", "0x095ea7b3", "0x23b872dd"}  # 送金・承認は数えない


def quick(chain, calls):
    p = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", "-"],
                       input=json.dumps({"calls": [{"method": m, "params": a} for m, a in calls]}).encode(),
                       capture_output=True, env=dict(os.environ, PYTHONUTF8="1"))
    try:
        r = [c.get("result") for c in json.loads(p.stdout)["calls"]]
    except Exception:  # noqa: BLE001
        r = []
    return r + [None] * (len(calls) - len(r))


def blocks(chain, nums, full=False):
    out = []
    for i in range(0, len(nums), 10):
        out += quick(chain, [("eth_getBlockByNumber", [hex(n), full]) for n in nums[i:i + 10]])
    return out


def spikes(groups, ratio):
    """groups＝[(時刻の秒, そのブロックの並び)] → {(宛先, 関数): [(日, 時, 倍率, tx, 送り主)]}"""
    hit = defaultdict(list)
    for t, bs in groups:
        txs = [x for b in bs if b for x in b["transactions"] if isinstance(x, dict)]
        gas = [g for g in (int(x.get("gasPrice") or "0x0", 16) for x in txs) if g]
        if len(gas) < 3:
            continue
        m = statistics.median(gas)
        for x in txs:
            g, sel = int(x.get("gasPrice") or "0x0", 16), (x.get("input") or "0x")[:10]
            if x.get("to") and len(sel) == 10 and sel not in SKIP and g > ratio * m:
                hit[(x["to"], sel)].append((t // 86400, t // 3600 % 24, round(g / m, 1), x["hash"], x["from"]))
    return hit


def rows(hit, min_days=2):
    out = []
    for key, v in hit.items():
        days = Counter(h for _, h in {(d, h) for d, h, *_ in v})
        hrs = sorted(h for h, c in days.items() if c >= min_days)
        if hrs:
            out.append((max(days.values()), hrs, max(z[2] for z in v), len({z[4] for z in v}), key, v[0][3]))
    return sorted(out, key=lambda r: (-r[0], -r[2]))


def main():
    a = argparse.ArgumentParser()
    a.add_argument("chain")
    a.add_argument("--hours", default="0-0", help="UTC の時の範囲（例 0-0、1-23）")
    a.add_argument("--days", type=int, default=8)
    a.add_argument("--ratio", type=float, default=8, help="中央値の何倍から数えるか")
    a.add_argument("--blocks", type=int, default=0, help="1 つの時刻で読むブロック（0＝約 4 秒分）")
    o = a.parse_args()
    head = quick(o.chain, [("eth_blockNumber", [])])[0]
    if not head:
        raise SystemExit("公開ノードで読めない")
    head = int(head, 16) - 10
    b = blocks(o.chain, [head, head - 100000])
    if not all(b):
        raise SystemExit("ブロックの時刻が読めない")
    t0 = int(b[0]["timestamp"], 16)
    sp = (t0 - int(b[1]["timestamp"], 16)) / 100000
    lo, hi = (int(x) for x in o.hours.split("-"))
    ts = [t0 // 86400 * 86400 - 86400 * d + 3600 * h for d in range(o.days) for h in range(lo, hi + 1)]
    ts = [t for t in ts if t < t0 - 60]
    g = [head - int((t0 - t) / sp) for t in ts]
    for _ in range(4):
        g = [n + round((t - int(y["timestamp"], 16)) / sp) if y else n for n, y, t in zip(g, blocks(o.chain, g), ts)]
    n = o.blocks or min(16, max(3, int(4 / sp) + 2))
    x = blocks(o.chain, [s - 1 + j for s in g for j in range(n)], True)
    print(f"{o.chain} 1 ブロック {sp:.2f} 秒、時刻 {len(ts)} 個、読めたブロック {sum(1 for y in x if y)}/{len(x)}")
    for d, hrs, r, who, key, tx in rows(spikes([(t, x[i * n:i * n + n]) for i, t in enumerate(ts)], o.ratio)):
        print(f"| {o.chain} | {key[0]} | {key[1]} | {d} 日 | {hrs[:8]} 時 | {r} 倍 | 送り主 {who} | {tx} |")


if __name__ == "__main__":
    main()

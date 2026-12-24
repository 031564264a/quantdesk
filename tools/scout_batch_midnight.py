"""偵察役：毎日 0 時（UTC）の最初のブロックにだけ出る「契約＋関数」を探す（12-24 scout-pc）。

なぜ：日替わりの直後に 1 回だけ取れるお金（Polygon の RAIN・Ethereum の Metronome v1）は、時刻が前もって分かる。
番地を知らなくても、「日が変わった直後のブロックに何日も出て、ほかの時刻のブロックにはほぼ出ない」呼び出しを数えれば見つかる。
読むだけ。公開 RPC は tools/rpc_quick.py だけを使う（1 回 60 呼び出しまで）。出たものは候補で、稼ぎ手ではない（管理者の定時の仕事が大半）。
受領書と debug_traceTransaction（native の行き先）で、呼んだ人に残る額を必ず確かめる。

使い方（clone の根で）：
  PYTHONUTF8=1 python tools/scout_batch_midnight.py ethereum [--days 8] [--blocks 2] [--min-days 3] [--weekly] [--hour 0]
  --weekly は木曜 0 時（UTC。Curve・Velodrome 型の週の切り替わり）だけを見る。
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DAY = 86400


def rpc(chain, calls):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump({"chain": chain, "calls": calls}, f)
    try:
        p = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", f.name], capture_output=True, text=True, encoding="utf-8")
        return [c.get("result") for c in json.loads(p.stdout)["calls"]]
    except (ValueError, KeyError):
        return [None] * len(calls)
    finally:
        os.unlink(f.name)


def get_blocks(chain, nums, full, size=6):
    out = {}
    for i in range(0, len(nums), size):
        for r in rpc(chain, [{"method": "eth_getBlockByNumber", "params": [hex(n), full]} for n in nums[i:i + size]]):
            if isinstance(r, dict):
                out[int(r["number"], 16)] = r
    return out


def targets(now, days, weekly=False, hour=0):
    """直近 days 回分の切り替わりの時刻（unix 秒、新しい順）。1970-01-01 は木曜。"""
    step = 7 * DAY if weekly else DAY
    last = (now - hour * 3600) // step * step + hour * 3600
    return [last - k * step for k in range(days)]


def locate(chain, ts, head):
    """各時刻以後の最初のブロック。まとめて挟み込む。"""
    hn, ht = int(head["number"], 16), int(head["timestamp"], 16)
    ref = get_blocks(chain, [max(1, hn - 200000)], False)
    rn, rt = next(((n, int(r["timestamp"], 16)) for n, r in ref.items()), (hn, ht - 1))
    sec = max((ht - rt) / max(1, hn - rn), 0.01)
    guess = {t: max(1, int(hn - (ht - t) / sec)) for t in ts}
    lo, hi = {t: 0 for t in ts}, {t: hn for t in ts}
    for _ in range(40):
        todo = [t for t in ts if hi[t] - lo[t] > 1]
        if not todo:
            break
        got = get_blocks(chain, sorted({guess[t] for t in todo}), False, 50)
        if not got:
            break
        for t in todo:
            g = guess[t]
            if g not in got:
                continue
            bt = int(got[g]["timestamp"], 16)
            if bt >= t:
                hi[t] = min(hi[t], g)
            else:
                lo[t] = max(lo[t], g)
            n = g + int((t - bt) / sec) if abs(t - bt) > 3 * sec else g + (1 if bt < t else -1)
            guess[t] = n if lo[t] < n < hi[t] else (lo[t] + hi[t]) // 2
    return {t: hi[t] for t in ts if hi[t] - lo[t] <= 1}


def count(edge, control, day_of, min_days, max_control):
    day, ctl, ex = defaultdict(set), defaultdict(int), {}
    key = lambda t: (t.get("to") or "create", t["input"][:10])
    for n, b in edge.items():
        for t in b["transactions"]:
            if len(t["input"]) >= 10:
                day[key(t)].add(day_of[n])
                ex[key(t)] = (t["hash"], t["from"], n)
    for b in control.values():
        for k in {key(t) for t in b["transactions"]}:
            ctl[k] += 1
    rows = [(len(v), ctl[k], k, ex[k]) for k, v in day.items() if len(v) >= min_days and ctl[k] <= max_control and k[1] != "0xa9059cbb"]
    return sorted(rows, key=lambda r: (-r[0], r[1], r[2]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chain")
    ap.add_argument("--days", type=int, default=8)
    ap.add_argument("--blocks", type=int, default=2)
    ap.add_argument("--min-days", type=int, default=3)
    ap.add_argument("--max-control", type=int, default=1)
    ap.add_argument("--hour", type=int, default=0)
    ap.add_argument("--weekly", action="store_true")
    a = ap.parse_args()
    h = rpc(a.chain, [{"method": "eth_blockNumber", "params": []}])[0]
    head = next(iter(get_blocks(a.chain, [int(h, 16) - 5], False).values())) if h else None
    if not head:
        sys.exit("先頭のブロックを読めない")
    first = locate(a.chain, targets(int(head["timestamp"], 16), a.days, a.weekly, a.hour), head)
    day_of = {n + k: t for t, n in first.items() for k in range(a.blocks)}
    gap = max(50, int(3 * 3600 / 12))
    edge = get_blocks(a.chain, sorted(day_of), True)
    control = get_blocks(a.chain, sorted({max(1, n - gap * k) for n in first.values() for k in (1, 2)}), True)
    print(f"{a.chain}: 切り替わり {len(first)}/{a.days} 回、読めたブロック {len(edge)}/{len(day_of)}、比べたブロック {len(control)}")
    for d, c, (to, sel), (tx, frm, n) in count(edge, control, day_of, a.min_days, a.max_control):
        print(f"{d}\t{c}\t{to}\t{sel}\t{frm}\t{n}\t{tx}")


if __name__ == "__main__":
    main()

"""写しのチェーン（PulseChain）で、写しの Curve・Balancer v2 の池と PulseX の値段の差を、状態だけで数える（12-25 earner-pc）。scout_batch_copyv3.py の続き。

回り方：WPLS →（PulseX）→ A →（写しの Curve の get_dy か、Balancer の queryBatchSwap）→ B →（PulseX）→ WPLS。写しの WETH と、池の中の native（0xeeee…）は 1 枚 ＝ 1 PLS。
ガスと、手数料つきトークンの目減りは引いていない。読むだけ・公開 RPC。
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_copycurve.py curve [--start 0] [--n 500] [--min 300] / balancer
"""
import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scout_batch_copydoors import WETH, mcall, num, pad, prices  # noqa: E402
from scout_batch_copyv3 import SIZES, addr, out_v2  # noqa: E402

META = "0xf98b45fa17de75fb1ad0e7afd971b0ca00e379fc"      # 写しの MetaRegistry
VAULT = "0xba12222222228d8ba445958a75a0704d566bf2c8"
T_REG = "0x3c13bc30b8e878c53fd2a36b679409c073afd75950be43d8858768e956fbc20e"     # PoolRegistered(bytes32,address,uint8)
ETH = "0x" + "e" * 40
NATIVE = (WETH, ETH)


def pulsex(toks):
    pool = {}
    toks = sorted(set(toks) - set(NATIVE) - {"0x" + "0" * 40})
    for i in range(0, len(toks), 400):
        for t, v in prices("pls", {k: k for k in toks[i:i + 400]}).items():
            px = [(q, q / p * 10 ** v["dec"], v["sym"][:12]) for q, p, f, _ in v["pools"] if f.startswith("px")]
            if px and px[0][0] >= 1_000:
                pool[t] = px[0]
    return pool


def curve(start, n):
    r = mcall("pls", [(META, "0x3a1d5d8e" + pad(i)) for i in range(start, start + n)], 500)
    ps = [addr(x) for x in r if num(x)]
    r = mcall("pls", [(META, "0x9ac90d3d" + pad(p)) for p in ps], 60)
    return [(p, [t for t in (addr(x[32 * k:32 * k + 32]) for k in range(8)) if int(t, 16)]) for p, x in zip(ps, r) if x and len(x) >= 256]


def balancer():
    q = json.dumps([{"address": VAULT, "topics": [T_REG], "fromBlock": hex(12_272_146), "toBlock": hex(17_233_000)}])
    p = subprocess.run([sys.executable, "tools/rpc_quick.py", "pls", "--call", "eth_getLogs", q], capture_output=True, text=True, encoding="utf-8")
    r = json.loads(p.stdout)["calls"][0]
    if not r.get("result"):
        sys.exit("Balancer の登録のログが読めない " + str(r)[:200])
    ids = [x["topics"][1] for x in r["result"]]
    out = []
    for i, x in zip(ids, mcall("pls", [(VAULT, "0xf94d4668" + i[2:]) for i in ids], 100)):
        if x:
            o = num(x) // 32
            toks = [addr(x[32 * (o + 1 + k):32 * (o + 2 + k)]) for k in range(num(x, o))]
            b = num(x, 1) // 32
            out.append((i, toks, [num(x, b + 1 + k) or 0 for k in range(len(toks))]))
    return out


def real(pools, px, floor=1_000):
    """Balancer：値段のある通貨の残りが floor PLS 以上あるものだけにする（写しの池の多くは空）。"""
    out = []
    for p, ts, bs in pools:
        keep = [t for t, b in zip(ts, bs) if (b / 1e18 if t in NATIVE else b * px[t][0] / px[t][1] if t in px else 0) >= floor]
        if len(keep) > 1:
            out.append((p, keep))
    return out


def bal_quote(pid, A, B, x):
    """queryBatchSwap(0, [(poolId,0,1,x,"")], [A,B], (自分,false,自分,false))"""
    step = pid[2:] + pad(0) + pad(1) + pad(x) + pad(160) + pad(0)
    swaps = pad(1) + pad(32) + step
    head = pad(0) + pad(224) + pad(224 + len(swaps) // 2) + pad(1) + pad(0) + pad(1) + pad(0)
    return "0xf84d066e" + head + swaps + pad(2) + pad(A) + pad(B)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=("curve", "balancer"))
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--n", type=int, default=500)
    ap.add_argument("--min", type=float, default=300)
    a = ap.parse_args()
    pools = curve(a.start, a.n) if a.kind == "curve" else balancer()
    px = pulsex([t for x in pools for t in x[1]])
    if a.kind == "balancer":
        pools = real(pools, px)[a.start:a.start + a.n]
    q, meta = [], []
    for p, ts in pools:
        for i, A in enumerate(ts):
            for j, B in enumerate(ts):
                if i == j or not all(t in NATIVE or t in px for t in (A, B)) or (A in NATIVE and B in NATIVE):
                    continue
                for s in SIZES[::2]:
                    x = s * 1e18 if A in NATIVE else out_v2(s * 1e18, px[A][0] * 1e18, px[A][1])
                    if x < 1:
                        continue
                    if a.kind == "curve":
                        qs = [(p, "0x5e0d443f" + pad(i) + pad(j) + pad(int(x))), (p, "0x556d6e9f" + pad(i) + pad(j) + pad(int(x)))]
                    else:
                        qs = [(VAULT, bal_quote(p, A, B, int(x)))]
                    for y in qs:
                        q.append(y)
                        meta.append((A, B, p, s))
    print(f"池 {len(pools)}・値段のある通貨 {len(px)}・見積もり {len(q)}", flush=True)
    best, answered = {}, 0
    n, step = (6000, 150) if a.kind == "curve" else (600, 25)
    for i in range(0, len(q), n):
        for (A, B, p, s), x in zip(meta[i:i + n], mcall("pls", q[i:i + n], step)):
            y = num(x) if a.kind == "curve" else (num(x, 3) if x and len(x) >= 128 else None)
            if not y:
                continue
            answered += 1
            if a.kind == "balancer":
                y = 2 ** 256 - y if y >> 255 else 0         # 受け取りは負の数で返る
            back = y / 1e18 if B in NATIVE else out_v2(y, px[B][1], px[B][0] * 1e18) / 1e18
            if back - s > best.get((p, A, B), (0,))[0]:
                best[(p, A, B)] = (back - s, s)
    rows = sorted(((v[0], v[1], *k) for k, v in best.items() if v[0] >= a.min), reverse=True)
    nm = lambda t: "PLS" if t in NATIVE else px[t][2]
    print(f"## 答えのあった見積もり {answered}・差 {a.min:,.0f} PLS 以上 {len(rows)}・合計 {sum(x[0] for x in rows):,.0f} PLS（ガスの前）")
    for g, s, p, A, B in rows[:50]:
        print(f"| {g:,.0f} | 入れる {s:,} | {nm(A)} → {nm(B)} | {p} | {A} | {B} |")


if __name__ == "__main__":
    main()

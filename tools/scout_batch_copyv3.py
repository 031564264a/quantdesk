"""写しのチェーン（PulseChain）で、写しの Uniswap V3・Mooniswap の池と PulseX の値段の差を、状態だけで数える（12-25 earner-pc）。

なぜ：0xb8dffa030c13b4479dcd2adb35b448f098b45511 が種類の違う古い売り場どうしに何時間も残る差を集めた。V2 どうしは scout_batch_copyarb.py で空と分かった。
回り方：WPLS →（PulseX）→ A →（写しの V3 か Mooniswap）→ B →（PulseX）→ WPLS。A・B が写しの WETH のときは 1 枚 ＝ 1 PLS（WETH.withdraw と WPLS.deposit）。
V3 の売れる額は写しの QuoterV2、Mooniswap は池の getReturn の eth_call。ガスと、手数料つきトークンの目減りは引いていない。読むだけ・公開 RPC。

使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_copyv3.py [--start 0] [--n 2000] [--min 300]
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scout_batch_copydoors import T, WETH, mcall, num, pad, prices  # noqa: E402

UNI = "0x5c69bee701ef814a2b6a3edd4b1652cb9cc5aa6f"
V3F, QUOTER = "0x1f98431c8ad98523631ae4a59f267346ea31f984", "0x61ffe014ba17989e743c5f6cb21bf9697530b21e"
MOONI = "0xbaf9a5d4b0052359326a6cdab54babaa3a3a9643"
FEES = (100, 500, 3000, 10000)
HUBS = [WETH] + [T[k] for k in ("USDC", "USDT", "DAI", "WBTC")]
SIZES = (300, 1_000, 3_000, 10_000, 30_000, 100_000, 300_000, 1_000_000, 3_000_000)
addr = lambda x: "0x" + x[12:32].hex() if x and len(x) >= 32 else ""


def out_v2(x, rin, rout, f=0.9971):
    if rin + x > 2 ** 112 - 1:                  # V2 型の組は uint112 を超える売りを断る（写しの LUSD は組がほぼ上限で、差が開いて見えるが売れない）
        return 0.0
    x *= f
    return x * rout / (rin + x)


def universe(start, n):
    r = mcall("pls", [(UNI, "0x1e3dd18b" + pad(i)) for i in range(start, start + n)], 400)
    ps = [addr(x) for x in r if num(x)]
    r = mcall("pls", [(p, s) for p in ps for s in ("0x0dfe1681", "0xd21220a7")], 400)
    return {addr(x) for x in r} - {""}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--n", type=int, default=2000)
    ap.add_argument("--min", type=float, default=300)
    a = ap.parse_args()
    toks = sorted(universe(a.start, a.n) | set(T.values()))
    pool = {}                                   # token -> (WPLS の量, 枚数の生の値, 工場)。いちばん深い PulseX の組
    for i in range(0, len(toks), 400):
        for t, v in prices("pls", {k: k for k in toks[i:i + 400]}).items():
            px = [(q, q / p * 10 ** v["dec"], f, v["sym"][:12]) for q, p, f, _ in v["pools"] if f.startswith("px")]
            if px and px[0][0] >= 1_000:
                pool[t] = px[0]
    pool[WETH] = None
    names = [t for t in pool if t != WETH]
    ask = [(t, h, f) for t in names for h in HUBS if t != h and h in pool and not (t in HUBS and h != WETH and t > h) for f in FEES]
    r = mcall("pls", [(V3F, "0x1698ee82" + pad(t) + pad(h) + pad(f)) for t, h, f in ask], 700)
    v3 = [(t, h, f, addr(x)) for (t, h, f), x in zip(ask, r) if num(x)]
    live = mcall("pls", [(p[3], "0x1a686502") for p in v3], 700)
    v3 = [p for p, x in zip(v3, live) if num(x)]
    r = mcall("pls", [(MOONI, "0x901754d7" + pad(t) + pad(h if h != WETH else 0)) for t in names for h in HUBS if t != h], 700)
    mo = [(t, h, None, addr(x)) for (t, h), x in zip([(t, h) for t in names for h in HUBS if t != h], r) if num(x)]
    print(f"トークン {len(toks)}・PulseX に 1,000 PLS 以上 {len(names)}・V3 の生きた池 {len(v3)}・Mooniswap {len(mo)}", flush=True)
    q, meta = [], []
    for t, h, f, p in v3 + mo:
        for A, B in ((t, h), (h, t)):
            for s in SIZES:
                x = s * 1e18 if A == WETH else out_v2(s * 1e18, pool[A][0] * 1e18, pool[A][1])
                if x < 1:
                    continue
                if f:
                    q.append((QUOTER, "0xc6a5026a" + pad(A) + pad(B) + pad(int(x)) + pad(f) + pad(0)))
                else:
                    z = lambda k: pad(0 if k == WETH else k)
                    q.append((p, "0x1e1401f8" + z(A) + z(B) + pad(int(x))))
                meta.append((A, B, f, p, s))
    print("見積もり", len(q), flush=True)
    best = {}
    for i in range(0, len(q), 2400):
        for m, x in zip(meta[i:i + 2400], mcall("pls", q[i:i + 2400], 60)):
            y = num(x)
            if not y:
                continue
            A, B, f, p, s = m
            back = y / 1e18 if B == WETH else out_v2(y, pool[B][1], pool[B][0] * 1e18) / 1e18
            if back - s > best.get((p, A), (0,))[0]:
                best[(p, A)] = (back - s, s, f or "mooni", A, B)
    rows = sorted(((*v, k[0]) for k, v in best.items() if v[0] >= a.min), reverse=True)
    nm = lambda t: "WETH" if t == WETH else pool[t][3]
    print(f"## 差 {a.min:,.0f} PLS 以上 {len(rows)}・合計 {sum(x[0] for x in rows):,.0f} PLS（ガスの前。同じ PulseX の組を使う行は同時には取れない）")
    for g, s, f, A, B, p in rows[:60]:
        print(f"| {g:,.0f} | 入れる {s:,} | {nm(A)} → {nm(B)} | {f} | {p} | {A} | {B} |")


if __name__ == "__main__":
    main()

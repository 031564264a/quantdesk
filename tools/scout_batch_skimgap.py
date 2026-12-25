"""偵察役：V2 型の組の「余り（残高 − 帳簿）」を、工場の番号順に状態だけで数える（12-25 scout-pc）。

なぜ：PulseChain の 0xff5a9bc1c9124ed68f72b891235a0aa36c23ba75 は、増えるトークン（aToken・配当つき）の組の余りを skim で集めて売り、
約 14 日で +1,285 万 PLS（ガスの後）。skim は印が Transfer だけなので、台帳にも流し見の候補にも出ない。
余りは だれでも skim(to) で受け取れる作り。値は組の中身で売った時の目安（手数料つきのトークンは実際より大きく出る）。
読むだけ。公開 RPC（tools/rpc_quick.py、Multicall3）。

使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_skimgap.py bsc [--n 1200] [--start 0] [--min 0.02]
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scout_batch_copydoors import mcall, num, pad  # noqa: E402

# チェーン: (工場たち, {値の分かる通貨: (桁, ドルの目安)})。native の値は引数 --native で渡す（渡さなければ native 建てで出す）
CH = {
    "bsc": (["0xca143ce32fe78f1f7019d7d551a6402fc5350c73"], {"0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c": (18, None), "0x55d398326f99059ff775485246999027b3197955": (18, 1), "0xe9e7cea3dedca5984780bafc599bd69add087d56": (18, 1)}),
    "ethereum": (["0x5c69bee701ef814a2b6a3edd4b1652cb9cc5aa6f", "0xc0aee478e3658e2610c5f7a4a2e1777ce9e4f2ac"], {"0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2": (18, None), "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48": (6, 1), "0xdac17f958d2ee523a2206206994597c13d831ec7": (6, 1), "0x6b175474e89094c44da98b954eedeac495271d0f": (18, 1)}),
    "base": (["0x8909dc15e40173ff4699343b6eb8132c65e18ec6"], {"0x4200000000000000000000000000000000000006": (18, None), "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913": (6, 1)}),
    "polygon": (["0x5757371414417b8c6caad45baef941abc7d3ab32"], {"0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270": (18, None), "0x2791bca1f2de4661ed88a30c99a7a9449aa84174": (6, 1), "0xc2132d05d31c914a87c6611c10748aeb04b58e8f": (6, 1)}),
    "avalanche": (["0x9ad6c38be94206ca50bb0d90783181662f0cfa10", "0xefa94de7a4656d787667c749f7e1223d71e9fd88"], {"0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7": (18, None), "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e": (6, 1)}),
    "gnosis": (["0xa818b4f111ccac7aa31d0bcc0806d64f2e0737d7"], {"0xe91d153e0b41518a2ce8dd3d7944fa863463a97d": (18, None)}),
    "pls": (["0x1715a3e4a142d8b698131108995174f37aeba10d", "0x29ea7545def87022badc76323f373ea1e707c523"], {"0xa1077a294dde1b09bb078844df40758a5d0f9a27": (18, None)}),
}


def gaps(chain, fac, ids, bases, native):
    r = mcall(chain, [(fac, "0x1e3dd18b" + pad(i)) for i in ids], 400)
    prs = [(i, "0x" + x[12:32].hex()) for i, x in zip(ids, r) if x and num(x)]
    r = mcall(chain, [(p, s) for _, p in prs for s in ("0x0dfe1681", "0xd21220a7", "0x0902f1ac")], 390)
    rows, q = [], []
    for k, (i, p) in enumerate(prs):
        a, b, g = r[3 * k:3 * k + 3]
        if not (a and b and g and len(g) >= 64 and len(a) >= 32 and len(b) >= 32):
            continue
        t0, t1 = "0x" + a[12:32].hex(), "0x" + b[12:32].hex()
        if (t0 in bases) or (t1 in bases):
            rows.append((i, p, t0, t1, num(g), num(g, 1)))
            q += [(t0, "0x70a08231" + pad(p)), (t1, "0x70a08231" + pad(p))]
    r = mcall(chain, q, 300)
    out = []
    for k, (i, p, t0, t1, r0, r1) in enumerate(rows):
        b0, b1 = num(r[2 * k]), num(r[2 * k + 1])
        if b0 is None or b1 is None or not r0 or not r1:
            continue
        s0, s1 = max(0, b0 - r0), max(0, b1 - r1)
        if not (s0 or s1):
            continue
        base = t1 if t1 in bases else t0
        dec, usd = bases[base]
        usd = usd or native
        if base == t1:
            v = s1 + r1 * s0 // (r0 + s0)
            pool = r1
        else:
            v = s0 + r0 * s1 // (r1 + s1)
            pool = r0
        out.append((v / 10 ** dec * usd, pool / 10 ** dec * usd, i, p, t0, t1, s0, s1))
    return len(rows), out


def recheck(chain, big, bases, native):
    r = mcall(chain, [c for o in big for c in ((o[3], "0x0902f1ac"), (o[4], "0x70a08231" + pad(o[3])), (o[5], "0x70a08231" + pad(o[3])))], 300) if big else []
    out = []
    for k, o in enumerate(big):
        g, b0, b1 = r[3 * k], num(r[3 * k + 1]), num(r[3 * k + 2])
        if not g or b0 is None or b1 is None or not num(g) or not num(g, 1):
            continue
        r0, r1 = num(g), num(g, 1)
        s0, s1 = max(0, b0 - r0), max(0, b1 - r1)
        dec, usd = bases[o[5] if o[5] in bases else o[4]]
        v = s1 + r1 * s0 // (r0 + s0) if o[5] in bases else s0 + r0 * s1 // (r1 + s1)
        if v:
            out.append((v / 10 ** dec * (usd or native),) + o[1:6] + (s0, s1))
    return sorted(out, reverse=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chain")
    ap.add_argument("--n", type=int, default=1200)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--fac", type=int, default=0)
    ap.add_argument("--min", type=float, default=0.02)
    ap.add_argument("--native", type=float, default=1.0)
    a = ap.parse_args()
    facs, bases = CH[a.chain]
    tot = num(mcall(a.chain, [(facs[a.fac], "0x574f2ba3")])[0])
    n, out = gaps(a.chain, facs[a.fac], range(a.start, min(tot or 0, a.start + a.n)), bases, a.native)
    out.sort(reverse=True)
    big = [o for o in out if o[0] >= a.min][:300]
    # 帳簿と残高を別の eth_call で読むと、動いている組は間のブロックの売買が余りに見える。候補は 1 回の eth_call で読み直す
    big = recheck(a.chain, big, bases, a.native)
    print(f"## {a.chain} 工場 {facs[a.fac]} 組の総数 {tot}、読んだ {a.start}〜{a.start + a.n}、値の分かる組 {n}、余りあり {len(out)}、{a.min} 以上 {len(big)}・合計 {sum(o[0] for o in big):.4g}")
    for o in big[:15]:
        print(f"| {o[0]:.4g} | 池 {o[1]:.4g} | {o[2]} | {o[3]} | {o[4]} | {o[5]} | {o[6]:.4g} | {o[7]:.4g} |")


if __name__ == "__main__":
    main()

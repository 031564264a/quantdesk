"""偵察役：写しのチェーン（PulseChain）で、同じトークンの V2 型の組どうし（PulseX 2 つ・写しの Uniswap V2・写しの Sushi）に残った差を状態だけで数える（12-25 scout-pc）。

なぜ：0xb8dffa030c13b4479dcd2adb35b448f098b45511 が、何時間も残っていた差を集めて約 1.2 日で 1,340 万 PLS を取った。
写しの Uniswap V2 の組を番号順に読み、写しの WETH（1 枚 = 1 PLS）との組があるトークンについて、2 つの組で「安い方で買って高い方で売る」最良の差を出す。
手数料 0.3%（PulseX は 0.29%）だけを引いた計算で、ガス・手数料つきトークンの目減りは入っていない。読むだけ。

使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_copyarb.py [--start 0] [--n 2000] [--min 5000]
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scout_batch_copydoors import WETH, mcall, num, pad, prices  # noqa: E402

UNI = "0x5c69bee701ef814a2b6a3edd4b1652cb9cc5aa6f"


def best(a, b, f=0.997):
    """組 a（PLS, 枚）で買って組 b で売る時の最良の差（PLS）と入れる額。"""
    (xa, ya), (yb, xb) = a, (b[1], b[0])
    # 出る額 = f*f*x*ya*xb / (yb*xa + x*f*(yb + f*ya))
    k, m, n = f * f * ya * xb, yb * xa, f * (yb + f * ya)
    x = (math.sqrt(k * m) - m) / n
    return (k * x / (m + n * x) - x, x) if x > 0 else (0.0, 0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--n", type=int, default=2000)
    ap.add_argument("--min", type=float, default=5000)
    a = ap.parse_args()
    r = mcall("pls", [(UNI, "0x1e3dd18b" + pad(i)) for i in range(a.start, a.start + a.n)], 400)
    ps = ["0x" + x[12:32].hex() for x in r if x and num(x)]
    r = mcall("pls", [(p, s) for p in ps for s in ("0x0dfe1681", "0xd21220a7")], 400)
    toks = {}
    for k in range(len(ps)):
        t = [("0x" + x[12:32].hex()) if x and len(x) >= 32 else "" for x in r[2 * k:2 * k + 2]]
        if WETH in t:
            o = t[1 - t.index(WETH)]
            toks[o] = o
    rows, names = [], list(toks)
    for i in range(0, len(names), 150):
        for t, v in prices("pls", {k: k for k in names[i:i + 150]}).items():
            pl = [(q, q / p, f, ad) for q, p, f, ad in v["pools"]]
            for x in pl:
                for y in pl:
                    if x is not y:
                        g, amt = best(x[:2], y[:2])
                        if g >= a.min:
                            rows.append((g, amt, v["sym"][:12], t, x[2], x[3], y[2], y[3]))
    rows.sort(reverse=True)
    print(f"## 組 {len(ps)}、WETH との組のトークン {len(names)}、差 {a.min:,.0f} PLS 以上 {len(rows)}・合計 {sum(x[0] for x in rows):,.0f} PLS")
    for x in rows[:20]:
        print(f"| {x[0]:,.0f} | 入れる {x[1]:,.0f} | {x[2]} | {x[3]} | {x[4]} {x[5]} → {x[6]} {x[7]} |")


if __name__ == "__main__":
    main()

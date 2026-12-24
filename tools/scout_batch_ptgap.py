"""偵察役：Spectra の満期を過ぎた PT を Curve のプールで買い、定価で戻す輪が黒字かを全チェーンで見る（12-24 scout-pc）。

読むだけ。RPC は tools/rpc_quick.py（公開ノード）だけを呼ぶ。1 チェーン 10 回ほど。
名簿 → 満期を過ぎた PT → Curve の工場の全プール → 量 11 通りの get_dy と previewRedeemForIBT を比べる。
出る数字は元の通貨（underlying）の単位で、ガスと換金の損の前。根拠：notes/earners/2026-12-24-sonic-spectra-expired-pt.md。
トークンの名前は出さない（だれでも好きな文字列を付けられ、AI への命令文を入れたものが実際にある）。

使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_ptgap.py                 全チェーン
  PYTHONUTF8=1 python tools/scout_batch_ptgap.py base sonic      絞る
出力：チェーン 満期を過ぎたプールの数 / 残り（元の通貨の枚数） プール PT 満期
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scout_batch_lrtgap import MC, batch, enc, mc, un, w0  # noqa: E402

V = "0x786da12e9836a9ff9b7d92e8bac1c849e2ace378"
# チェーン: (名簿, [PT のプールを作った Curve の工場])。工場は Spectra の工場の getCurveFactory() と、プールの factory() で読んだ
CH = {
    "sonic": ("0xcb671f588c85e1403ecb9b4f6da0dff0d1e9d3fb", ["0xec82abd7698befd9da441328fb4fd7959ef916a1", "0x2c869c812bf8519e4a8dc42dcd8793ec09f776c1"]),
    "ethereum": ("0x4973b53b300d64ab72147eff8c9d962f6b1da02e", ["0x90f584a7afa70eca0cf073082ab0ec95e5efe38a", "0x9bf01a7c253a8c3a6a599a38bf3946ec0b233778"]),
    "hyperevm": ("0xba4f8ef69d6d5cb48efb9149bf33ea43d6b66ccd", ["0x8f2ce1f5b4811b97b3ad3c8721f0a4676002c3b8"]),
    "monad": ("0x838e863044337c2083f89c2d1a0678685d7592f4", ["0x6fd134881c6842600962b778ce56e2e3c4698295"]),
    "base": (V, ["0x04ec86bf37dfd77397bcc2e386cb37f175b4e106", "0x928d0c9443f49a0e33f877f4e1f19270691c2ad2", "0x7ea3097e2af59ea705398544e0f58eddb7bd1852"]),
    "arbitrum": (V, ["0x786a2c6217080346c18242aefd12fc1ee5f33f65", "0x7ea3097e2af59ea705398544e0f58eddb7bd1852", "0x3034780de1ea0855acaad56259fd73532374da22"]),
    "avalanche": (V, ["0x7e32f4c44e22ab20df287f8a15eb6c0f54da6e30"]),
    "bsc": (V, ["0x7e32f4c44e22ab20df287f8a15eb6c0f54da6e30"]),
    "hemi": (V, ["0x7ea3097e2af59ea705398544e0f58eddb7bd1852", "0xc4dc44837caf8a53bb5fbcd4be42089ca03a37f1"]),
}
SIZES = [0.0001, 0.001, 0.005, 0.02, 0.05, 0.1, 0.2, 0.4, 0.8, 1.5, 3]


def mcall(chain, calls, n=150):
    qs = [("eth_call", [{"to": MC, "data": mc(calls[i:i + n])}, "latest"]) for i in range(0, len(calls), n)]
    out = []
    for (_, p), x, i in zip(qs, batch(chain, qs), range(0, len(calls), n)):
        out += un(x["result"]) if x.get("result") else [(False, b"")] * len(calls[i:i + n])
    return out


def addr(x):
    return "0x" + x[1][12:32].hex() if x[0] and len(x[1]) >= 32 else None


def scan(chain, now=None):
    now = now or time.time()
    reg, facs = CH[chain]
    n = w0(mcall(chain, [(reg, enc("pTCount()", []))])[0])
    pts = [a for a in map(addr, mcall(chain, [(reg, enc("getPTAt(uint256)", [i])) for i in range(n)])) if a]
    r = mcall(chain, [(p, enc(f, [])) for p in pts for f in ("maturity()", "getIBT()", "decimals()")])
    info = {p: (w0(r[3 * i]), addr(r[3 * i + 1]), w0(r[3 * i + 2])) for i, p in enumerate(pts)}
    cnt = [w0(x) for x in mcall(chain, [(f, enc("pool_count()", [])) for f in facs])]
    pools = [a for a in map(addr, mcall(chain, [(f, enc("pool_list(uint256)", [i])) for f, c in zip(facs, cnt) for i in range(min(c, 600))])) if a]
    r = mcall(chain, [(p, enc("coins(uint256)", [i])) for p in pools for i in (0, 1)])
    rows = []
    for i, p in enumerate(pools):
        c = (addr(r[2 * i]), addr(r[2 * i + 1]))
        for j in (0, 1):
            if c[j] in info and 0 < info[c[j]][0] < now:
                rows.append((p, c[j], 1 - j))      # プール・PT・IBT の番号
    r = mcall(chain, [x for p, pt, k in rows for x in (
        (p, enc("balances(uint256)", [k])), (info[pt][1], enc("decimals()", [])),
        (pt, enc("previewRedeemForIBT(uint256)", [10 ** info[pt][2]])), (info[pt][1], enc("convertToAssets(uint256)", [10 ** info[pt][2]])))])
    meta = [tuple(w0(x) for x in r[4 * i:4 * i + 4]) for i in range(len(rows))]
    q = [(p, enc(s, [k, 1 - k, max(1, int(m[0] * f))])) for (p, pt, k), m in zip(rows, meta) for f in SIZES
         for s in ("get_dy(uint256,uint256,uint256)", "get_dy(int128,int128,uint256)")]
    r = mcall(chain, q)
    out = []
    for i, ((p, pt, k), (bal, dec, red, ca)) in enumerate(zip(rows, meta)):
        unit = 10 ** info[pt][2]
        best = 0
        for j, f in enumerate(SIZES):
            b = 2 * (i * len(SIZES) + j)
            best = max(best, max(w0(r[b]), w0(r[b + 1])) * red // unit - max(1, int(bal * f)))
        out.append((best / 10 ** dec * ca / unit, p, pt, time.strftime("%Y-%m-%d", time.gmtime(info[pt][0]))))
    return sorted(out, reverse=True)


if __name__ == "__main__":
    for chain in sys.argv[1:] or CH:
        rows = scan(chain)
        print("##", chain, "満期を過ぎたプール", len(rows))
        for g, p, pt, m in rows[:5]:
            print(f"  {g:.6f} {p} {pt} {m}")

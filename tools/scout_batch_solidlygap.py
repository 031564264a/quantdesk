"""偵察役：番号で全部読める工場（Solidly 型 allPairs・Slipstream 型 allPools）のプールから「ERC4626 の持ち分と、その元の通貨」の組を拾い、定価との差を見る（12-24 scout-pc）。

なぜ：同じ見方を Curve だけで閉じていた（tools/scout_batch_erc4626gap.py、notes/coverage_axes.md「工場の全プールから…」）。
読むだけ。RPC は tools/rpc_quick.py（公開ノード）だけ。ログは読まない。
Solidly 型は getAmountOut で量 7 通りの残りを出す。Slipstream 型は slot0 の値段と定価の開き（手数料の前）だけを出す（量の試算は別に要る）。
**プラスでも取れるとは限らない**：待ち日数・停止・持ち主の制限を、プールを from にした redeem の eth_call で必ず確かめる。トークンの名前は出さない。

使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_solidlygap.py base optimism sonic
"""
import concurrent.futures as cf
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scout_batch_lrtgap import enc, w0  # noqa: E402
from scout_batch_ptgap import addr as ad, mcall  # noqa: E402

# 工場の番地は記憶からの候補。数（allPairsLength・allPoolsLength）が読めたものだけを使い、読めた数を必ず出す
V2 = {
    'base': ['0x420dd381b31aef6683db6b902084cb0ffece40da'],
    'optimism': ['0xf1046053aa5682b4f9a81b5481394da16be5ff5a', '0x25cbddb98b35ab1ff77413456b31ec81a6b6b746'],
    'sonic': ['0x2da25e7446a70d7be65fd4c053948becaa6374c8'],
    'bsc': ['0xafd89d21bdb66d00817d4153e055830b1c2b3970'],
    'arbitrum': ['0xaaa20d08e59f6561f242b08513d36266c5a29415', '0xaaa16c016bf556fcd620328f0759252e29b1ab57'],
    'fantom': ['0x3faab499b519fdc5819e3d7ed0c26111904cbc28', '0xc6366efd0af1d09171fe0ebf32c7943bb310832a'],
    'linea': ['0xbc7695fd00e3b32d08124b7a4287493aee99f9ee', '0xc0b920f6f1d6122b8187c031554dc8194f644592'],
}
CL = {
    'base': ['0x5e7bb104d84c7cb9b682aac2f3d509f5f406809a', '0x9cb220581b91b0c83223012fe69688b92ad07a76', '0xade65c38cd4849adba595a4323a8c8ddfe89716a', '0xf8f2eb4940cfe7d13603dddd87f123820fc061ef'],
    'optimism': ['0xcc0bddb707055e04e497ab22a59c2af4391cd12f', '0x548118c7e0b865c2cfa94d15ec86b666468ac758'],
}
SUPER = ('mode', 'ink', 'soneium', 'unichain', 'lisk', 'fraxtal', 'celo', 'metal', 'swell', 'superseed')
for _c in SUPER:
    V2.setdefault(_c, []).append('0x31832f2a97fd20664d76cc421207669b55ce4bc0')
    CL.setdefault(_c, []).append('0x04625b046c69577efc40e6c0bb83cdbafab5a55f')
FR = (1e-4, 1e-3, .01, .05, .15, .4, .8)


def pools(ch, facs, ln, at, cap=30000):
    n = [w0(x) for x in mcall(ch, [(a, enc(ln, [])) for a in facs])] if facs else []
    q = [(a, enc(at, [i])) for a, c in zip(facs, n) for i in range(min(c, cap))]
    r = mcall(ch, q)
    return dict(zip(facs, n)), sorted({ad(x) for x in r if ad(x) and int(ad(x), 16)})


def go(ch):
    n2, p2 = pools(ch, V2.get(ch, []), 'allPairsLength()', 'allPairs(uint256)')
    rest = [f for f in V2.get(ch, []) if not n2.get(f)]      # 新しい版は allPools。工場ごとに見る（まとめて見ると片方を落とす）
    n2b, p2b = pools(ch, rest, 'allPoolsLength()', 'allPools(uint256)')
    n2.update(n2b)
    p2 = sorted(set(p2) | set(p2b))
    n3, p3 = pools(ch, CL.get(ch, []), 'allPoolsLength()', 'allPools(uint256)')
    P = p2 + p3
    r = mcall(ch, [(p, enc(s, [])) for p in P for s in ('token0()', 'token1()')])
    tk = {p: (ad(r[2 * i]), ad(r[2 * i + 1])) for i, p in enumerate(P)}
    T = sorted({t for v in tk.values() for t in v if t})
    r = mcall(ch, [(t, enc('asset()', [])) for t in T])
    A = {t: ad(x) for t, x in zip(T, r) if ad(x) and int(ad(x), 16) and len(x[1]) == 32}
    L = [(p, s, A[s]) for p in P for s in tk[p] if s in A and A[s] in tk[p]]
    q = []
    for p, s, a in L:
        q += [(s, enc('balanceOf(address)', [p])), (a, enc('balanceOf(address)', [p])), (s, enc('decimals()', [])), (a, enc('decimals()', [])),
              (p, enc('slot0()', []))]
    r = mcall(ch, q)
    K = [(l, w0(r[5 * i]), w0(r[5 * i + 1]), w0(r[5 * i + 2]), w0(r[5 * i + 3]), r[5 * i + 4]) for i, l in enumerate(L)]
    s2 = set(p2)
    out = []
    v2 = [k for k in K if k[0][0] in s2 and k[1] and k[2]]
    q = []
    for (p, s, a), bs, ba, _d, _e, _z in v2:
        for f in FR:
            q += [(p, enc('getAmountOut(uint256,address)', [max(1, int(ba * f)), a])), (p, enc('getAmountOut(uint256,address)', [max(1, int(bs * f)), s]))]
    r = mcall(ch, q)
    q = []
    m = len(FR)
    for i, ((p, s, a), bs, ba, _d, _e, _z) in enumerate(v2):
        for h, f in enumerate(FR):
            q += [(s, enc('previewRedeem(uint256)', [w0(r[2 * (i * m + h)])])), (s, enc('previewMint(uint256)', [max(1, int(bs * f))]))]
    r2 = mcall(ch, q)
    for i, ((p, s, a), bs, ba, ds, da, _z) in enumerate(v2):
        best = (0, '', 0)
        for h, f in enumerate(FR):
            g = w0(r2[2 * (i * m + h)]) - max(1, int(ba * f))
            if g > best[0]:
                best = (g, '買って戻す', int(ba * f))
            c, o = w0(r2[2 * (i * m + h) + 1]), w0(r[2 * (i * m + h) + 1])
            if c and o - c > best[0]:
                best = (o - c, '作って売る', c)
        out.append((best[0] / 10 ** da, best[1], best[2] / 10 ** da, p, s, a, round(bs / 10 ** ds, 3), round(ba / 10 ** da, 3)))
    v3 = [k for k in K if k[0][0] not in s2 and (k[1] or k[2]) and k[5][0]]
    r = mcall(ch, [(s, enc('convertToAssets(uint256)', [10 ** ds])) for (p, s, a), bs, ba, ds, da, z in v3])
    cl = []
    for ((p, s, a), bs, ba, ds, da, z), x in zip(v3, r):
        sq, fair = w0(z), w0(x) / 10 ** ds
        if not sq or not fair:
            continue
        px = (sq / 2 ** 96) ** 2
        if tk[p][0] != s:
            px = 1 / px
        cl.append((px / fair - 1, p, s, a, round(bs / 10 ** ds, 3), round(ba / 10 ** da, 3)))
    out.sort(reverse=True)
    cl.sort(key=lambda t: -abs(t[0]) if (t[4] + t[5]) > 1e-3 else 0)
    return ch, n2, n3, len(P), len(T), len(A), len(L), out, cl


if __name__ == "__main__":
    def safe(c):
        try:
            return go(c)
        except Exception as e:
            return c, 'error', str(e)[:200], 0, 0, 0, 0, [], []
    for r in cf.ThreadPoolExecutor(5).map(safe, sys.argv[1:]):
        print('##', *r[:-2])
        for z in r[-2][:12]:
            print('  v2', z)
        for z in r[-1][:15]:
            print('  cl', z)
        sys.stdout.flush()

"""偵察役：写しのチェーン（PulseChain）で、旧トークン → 新トークンの交換口・包み・払い戻しの両側の値段と、口の残高を 1 回で並べる（12-25 scout-pc）。

なぜ：PulseChain は Ethereum を丸ごと写したので、決まった比で替える口（移行・包み・PSM）がそのまま残り、両側は別々の値段で売られている。
読むだけ。公開 RPC（tools/rpc_quick.py の eth_call、Multicall3 で 2〜3 回）。値段は V2 型の組の中身から出した目安で、量を入れた試算ではない。

使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_copydoors.py
"""
import json
import subprocess
import sys

MC = "0xca11bde05977b3631167028862be2a173976ca11"
WPLS, WETH = "0xa1077a294dde1b09bb078844df40758a5d0f9a27", "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
# 工場と、相手の通貨（写しの WETH は 1 枚 = 1 PLS で戻せる）
FACT = [("px1", "0x1715a3e4a142d8b698131108995174f37aeba10d", WPLS), ("px2", "0x29ea7545def87022badc76323f373ea1e707c523", WPLS),
        ("uni2", "0x5c69bee701ef814a2b6a3edd4b1652cb9cc5aa6f", WETH), ("sushi", "0xc0aee478e3658e2610c5f7a4a2e1777ce9e4f2ac", WETH)]
T = {"LEND": "0x80fb784b7ed66730e8b1dbd9820afd29931aab03", "AAVE": "0x7fc66500c84a76ad7e9c93437bfc5ac33e2ddae9",
     "KNCL": "0xdd974d5c2e2928dea5f71b9825b8b646686bd200", "KNC": "0xdefa4e8a7bcba345f687a2f1456f5edd9ce97202",
     "NU": "0x4fe83213d56308330ec302a8bd641f1d0113a4cc", "KEEP": "0x85eee30c52b0b379b046fb0f85f4f3dc3009afec", "T": "0xcdf7028ceab81fa0c6971208e83fa7872994bee5",
     "GNT": "0xa74476443119a942de498590fe1f2454d7d4ac0d", "GLM": "0x7dd9c5cba05e151c895fde1cf355c9a1d5da6429",
     "REP1": "0x1985365e9f78359a9b6ad760e32412f4a445e862", "REP2": "0x221657776846890989a759ba2973e427dff5c9bb",
     "SAI": "0x89d24a6b4ccb1b6faa2625fe562bdd9a23260359", "DAI": "0x6b175474e89094c44da98b954eedeac495271d0f",
     "ANT1": "0x960b236a07cf122663c4303350609a66a7b288c0", "ANT2": "0xa117000000f279d81a1d3cc75430faa017fa5a2e",
     "RGT": "0xd291e7a03283640fdc51b121ac401383a46cc623", "TRIBE": "0xc7283b66eb1eb5fb86327f08e1b5816b0720212b", "FEI": "0x956f47f50a910163d8bf957cf5846d573e7f87ca",
     "OHM1": "0x383518188c0c6d7730d91b2c03a03c837814a899", "OHM": "0x64aa3364f17a4d01c6f1751fd97c2bd3d7e7f1d5", "gOHM": "0x0ab87046fbb341d058f17cbc4c1133f25a20a52f",
     "SUSHI": "0x6b3595068778dd592e39a122f4f5a5cf09c90fe2", "xSUSHI": "0x8798249c2e607446efb7ad49ec89dd1865ff4272",
     "AMPL": "0xd46ba6d942050d489dbd938a2c909a5d5039a161", "wAMPL": "0xedb171c18ce90b633db442f2a6f72874093b49ef",
     "CRV": "0xd533a949740bb3306d119cc777fa900ba034cd52", "cvxCRV": "0x62b9c7356a2dc64a1969e19c23e4f579f9810aa7", "CVX": "0x4e3fbd56cd56c3e72c1403e103b45db9da5b9d2b",
     "HEZ": "0xeef9f339514298c6a857efcfc1a762af84438dee", "MATIC": "0x7d1afa7b718fb893db30a3abc0cfc608aacfebb0",
     "frxETH": "0x5e8422345238f34275888049021821e8e08caa1f", "sfrxETH": "0xac3e018457b222d93114458476f3e3416abbe38f",
     "stETH": "0xae7ab96520de3a18e5e111b5eaab095312d7fe84", "wstETH": "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0",
     "SPELL": "0x090185f2135308bad17527004364ebcc2d37e5f6", "sSPELL": "0x26fa3fffb6efe8c1e69103acb4044c26b9a106a9",
     "LUSD": "0x5f98805a4e8be255a32880fdec7f6728c6568ba0", "FRAX": "0x853d955acef822db058eb8505911ed77f175b99e", "FXS": "0x3432b6a60d23ca0dfca7761b7ab56459d9c964d0",
     "USDC": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", "USDT": "0xdac17f958d2ee523a2206206994597c13d831ec7", "MIM": "0x99d8a9c45b2eca8864373a26d1459e3dff1e17f3",
     "sUSD": "0x57ab1ec28d129707052df4df418d58a2d46d5f51", "RAI": "0x03ab458634910aad20ef5f1c8ee96f1d6ac54919", "WBTC": "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599",
     "STG": "0xaf5191b0de278c7286d6c7cc6ab6bb8a73ba2cd6", "MKR": "0x9f8f72aa9304c8b593d555f12ef6589cc3a579a2", "LINK": "0x514910771af9ca656af840dff83e8264ecf986ca",
     "BNT": "0x1f573d6fb3f13d689ff844b4ce37794d79a7ff1c", "SNX": "0xc011a73ee8576fb46f5e1c5751ca3b9fe0af2a6f", "ankrETH": "0xe95a203b1a91a908f9b9ce46459d101078c2c3cb",
     "swETH": "0xf951e335afb289353dc249e82926178eac7ded78", "rETH": "0xae78736cd615f374d3085123a210448e74fc6393", "cbETH": "0xbe9895146f7af43049ca1c1ae358b0541ea49704",
     "LDO": "0x5a98fcbea516cf06857215779fd812ca3bef1b32", "BUSD": "0x4fabb145d64652a948d72533023f6e7a623c7c53", "USDP": "0x8e870d67f660d95d5be530380d0ec0bd388289e1",
     "GUSD": "0x056fd409e1d7a124bd7017459dfea2f387b6d5cd", "TUSD": "0x0000000000085d4780b73119b644ae5ecd22b376", "PAXG": "0x45804880de22913dafe09f4980848ece6ecbaf78"}
# 口（住所, 中身を見る通貨）
HOLD = [("LEND→AAVE", "0x317625234562b1526ea2fac4030ea499c5291de4", "AAVE"), ("FEI→DAI a", "0x2a188f9eb761f70ecea083ba6c2a40145078dfc2", "DAI"),
        ("FEI→DAI b", "0x7842186cdd11270c4af8c0a99a5e0589c7f249ce", "DAI"), ("FRAX→USDC", "0x2fe065e6ffef9ac95ab39e5042744d695f560729", "USDC"),
        ("NU→T", "0x1cca7e410ee41739792ea0a24e00349dd247680e", "T"), ("KEEP→T", "0xe47c80e8c23f6b4a1ae41c34837a0599d5d16bb0", "T"),
        ("SAI→DAI", "0xc73e0383f3aff3215e6f04b0331d58cecf0ab849", "SAI"), ("ANT1→2", "0x078bebc744b819657e1927bf41ab8c74cbbf912d", "ANT2")]


def pad(x):
    return (x[2:] if isinstance(x, str) else "%x" % x).lower().rjust(64, "0")


def agg(calls):
    """aggregate3([(to, true, data)]) を作る。"""
    heads, tails, off = [], [], 32 * len(calls)
    for to, data in calls:
        d = data[2:]
        body = pad(to) + pad(1) + pad(96) + pad(len(d) // 2) + d.ljust((len(d) + 63) // 64 * 64, "0")
        heads.append(pad(off))
        tails.append(body)
        off += len(body) // 2
    return "0x82ad56cb" + pad(32) + pad(len(calls)) + "".join(heads) + "".join(tails)


def unagg(h):
    b = bytes.fromhex(h[2:])
    u = lambda i: int.from_bytes(b[i:i + 32], "big")
    base = u(0)
    n = u(base)
    out = []
    for i in range(n):
        p = base + 32 + u(base + 32 + 32 * i)
        ok, q = u(p), p + u(p + 32)
        out.append(b[q + 32:q + 32 + u(q)] if ok else None)
    return out


def mcall(chain, calls, step=120, block="latest", frm=None):
    reqs = []
    for i in range(0, len(calls), step):
        c = {"to": MC, "data": agg(calls[i:i + step])}
        reqs.append({"method": "eth_call", "params": [c, block]})
    p = subprocess.run([sys.executable, "tools/rpc_quick.py", chain, "--file", "-"], input=json.dumps({"chain": chain, "calls": reqs}),
                       capture_output=True, text=True, encoding="utf-8")
    out = []
    try:
        res = json.loads(p.stdout)["calls"]
    except (ValueError, KeyError):
        sys.exit("読めない " + (p.stdout + p.stderr)[-300:])
    for i, r in enumerate(res):
        n = len(calls[i * step:(i + 1) * step])
        v = r.get("result")
        out += unagg(v) if isinstance(v, str) and len(v) > 130 else [None] * n
        if not (isinstance(v, str) and len(v) > 130):
            print("!! 読めない塊", i, str(r)[:200])
    return out


num = lambda b, i=0: int.from_bytes(b[32 * i:32 * i + 32], "big") if b and len(b) >= 32 * i + 32 else None


def prices(chain="pls", toks=T):
    names = list(toks)
    c = []
    for n in names:
        c += [(toks[n], "0x95d89b41"), (toks[n], "0x313ce567"), (toks[n], "0x18160ddd")]
        c += [(f, "0xe6a43905" + pad(toks[n]) + pad(q)) for _, f, q in FACT]
    r = mcall(chain, c)
    k, info, pc = 3 + len(FACT), {}, []
    for i, n in enumerate(names):
        s = r[i * k:(i + 1) * k]
        sym = (s[0] or b"").replace(b"\0", b"").strip(b" \x03\x04\x05\x06").decode("latin1")
        info[n] = {"sym": sym, "dec": num(s[1]), "sup": num(s[2]), "pools": []}
        for (fn, _, q), a in zip(FACT, s[3:]):
            if a and num(a):
                pc.append((n, fn, q, "0x" + a[12:32].hex()))
    r = mcall(chain, [(p[3], "0x0902f1ac") for p in pc])
    for (n, fn, q, a), x in zip(pc, r):
        if not x or info[n]["dec"] is None:
            continue
        r0, r1 = num(x), num(x, 1)
        rt, rq = (r0, r1) if int(toks[n], 16) < int(q, 16) else (r1, r0)
        if rt and rq:
            info[n]["pools"].append((rq / 1e18, rq / 1e18 / (rt / 10 ** info[n]["dec"]), fn, a))
    for n in names:
        info[n]["pools"].sort(reverse=True)
    return info


def main():
    info = prices()
    print("| 名 | symbol | 桁 | 発行 | 池（相手側の PLS・1 枚の PLS・工場） |\n|---|---|---|---|---|")
    for n, v in info.items():
        sup = f"{v['sup'] / 10 ** v['dec']:.4g}" if v["sup"] is not None and v["dec"] is not None else "?"
        print(f"| {n} | {v['sym'][:12]} | {v['dec']} | {sup} | " + "; ".join(f"{a:,.0f}・{b:.6g}・{f}" for a, b, f, _ in v["pools"][:3]) + " |")
    r = mcall("pls", [(T[t], "0x70a08231" + pad(a)) for _, a, t in HOLD])
    for (nm, a, t), x in zip(HOLD, r):
        print(nm, a, t, num(x) / 10 ** (info[t]["dec"] or 18) if x else None)


if __name__ == "__main__":
    main()

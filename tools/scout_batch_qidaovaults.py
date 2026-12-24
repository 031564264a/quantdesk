"""偵察役：QiDao（MAI）型の金庫を番号で全部読み、いま清算できる金庫と、受け取れる担保を並べる（2026-12-25 scout-pc）。

なぜ：Optimism・Fantom などで MAI の市場の値段が 1 セント前後まで落ちた所では、割れた金庫を安い MAI で清算すると担保がほぼ丸ごと残る。
Fantom は「帳簿は億単位・担保は橋の壊れたトークン」と 1 行で閉じていたが、担保が native の包み（WFTM）の金庫は読んでいなかった。
読むだけ。RPC は tools/rpc_quick.py（公開ノード）の Multicall3 だけ。checkCost(番号) が 0 より大きい＝いま清算できる。checkExtract(番号) が受け取る担保。
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_qidaovaults.py fantom:0x1066…,arbitrum:0xc76a…
"""
import importlib.util
import os
import sys

from eth_utils import keccak

HERE = os.path.dirname(os.path.abspath(__file__))
_s = importlib.util.spec_from_file_location("so", os.path.join(HERE, "scout_batch_staleoracle_survey.py"))
so = importlib.util.module_from_spec(_s)
_s.loader.exec_module(so)
so.CHUNK = 300


def sel(sig):
    return keccak(text=sig)[:4].hex()


def u(x):
    return int.from_bytes(x[1][:32], "big") if x and x[0] and len(x[1]) >= 32 else None


def text(x):
    if not x or not x[0]:
        return "?"
    b = x[1]
    b = b[64:64 + int.from_bytes(b[32:64], "big")] if len(b) > 64 else b.rstrip(b"\0")
    return "".join(c for c in b.decode("ascii", "ignore")[:24] if c.isalnum() or c in ".-_/")


def many(chain, subs):
    out = []
    for i in range(0, len(subs), so.CHUNK * 25):
        out += so.multicall(chain, subs[i:i + so.CHUNK * 25])
    return out


def scan(chain, v):
    g = so.multicall(chain, [(v, sel(x)) for x in ("vaultCount()", "collateral()", "stabilityPool()", "mai()", "_minimumCollateralPercentage()", "gainRatio()", "paused()", "getEthPriceSource()", "getTokenPriceSource()", "debtRatio()", "priceSourceDecimals()", "closingFee()")])
    n, coll, sp, mai = u(g[0]), so.as_addr(g[1]), so.as_addr(g[2]), so.as_addr(g[3])
    head = {"chain": chain, "vault": v, "count": n, "collateral": coll, "stabilityPool": sp, "mai": mai, "minpct": u(g[4]), "gain": u(g[5]), "price": u(g[7]) or 0, "debt_ratio": u(g[9]), "price_dec": u(g[10])}
    if coll:
        t = so.multicall(chain, [(coll, sel("symbol()")), (coll, sel("decimals()")), (coll, sel("balanceOf(address)") + v[2:].rjust(64, "0"))])
        head.update(sym=text(t[0]), dec=u(t[1]), held=u(t[2]))
    ids = range(n or 0)
    d = many(chain, [(v, sel("vaultDebt(uint256)") + "%064x" % i) for i in ids])
    head["unread"] = sum(x is None for x in d)
    live = [i for i, x in zip(ids, d) if u(x)]
    c = many(chain, [(v, sel(f) + "%064x" % i) for i in live for f in ("checkCost(uint256)", "checkExtract(uint256)", "vaultCollateral(uint256)")])
    rows = []
    for k, i in enumerate(live):
        cost, ext, col = (u(x) for x in c[3 * k:3 * k + 3])
        rows.append((i, u(d[i]), cost, ext, col))
    head["with_debt"], head["debt"] = len(live), sum(r[1] for r in rows) / 1e18
    head["liquidatable"] = [r for r in rows if r[2]]
    return head


def main(args):
    for a in args.split(","):
        chain, v = a.split(":")
        h = scan(chain, v)
        dec = h.get("dec") or 18
        L = sorted(h.pop("liquidatable"), key=lambda r: -(r[3] or 0))
        print(h)
        print("  清算できる", len(L), "払う MAI 合計", round(sum(r[2] for r in L) / 1e18, 2), "受け取る担保 合計", sum(r[3] or 0 for r in L) / 10 ** dec)
        for r in L[:8]:
            print("   番号", r[0], "借金", round(r[1] / 1e18, 2), "払う", round(r[2] / 1e18, 2), "受け取る", (r[3] or 0) / 10 ** dec, "担保", (r[4] or 0) / 10 ** dec)


if __name__ == "__main__":
    main(sys.argv[1])

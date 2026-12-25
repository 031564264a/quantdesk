"""偵察役：Compound v2 型の貸し借りの値段の係が、ほかの貸し借りの値段（同じ名前の通貨の中央値）とずれている市場を並べる（12-26 scout-pc）。

なぜ：KCC で、値段の係が 4 年ぶりに更新されて KCS を 9.09 ドル（池は 2.72 ドル）と見ていたため、清算 1 回で上乗せよりずっと大きく残った（earners/kcs-0xf0a9bfa8）。
係の値が高すぎる通貨の借金は、割れていれば安く買って返せる。逆に低すぎる市場は、更新された瞬間に割れる人が出る。
読むだけ。tools/scout_batch_v2gaps.py の multi（Multicall3・公開ノード）で読む。読めないチェーンは「読めない」と出す（0 件とは書かない）。
**値段は名前で比べるだけ**なので、出た行は池の値段で必ず確かめる（切り離されたステーブルや橋の写しは名前が同じでも別の値段）。

使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_comp2price.py <預かり証の番地の一覧.json（{チェーン: [番地]}）> [--min-usd 200] [--off 0.1]
"""
import argparse
import collections
import concurrent.futures as cf
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scout_batch_comp2pools import markets, num, pad, text  # noqa: E402
from scout_batch_v2gaps import multi  # noqa: E402

ALIAS = {"WETH": "ETH", "WBTC": "BTC", "BTCB": "BTC", "WETH.E": "ETH", "WBTC.E": "BTC", "ETH.E": "ETH", "BTC.B": "BTC", "CBBTC": "BTC", "TBTC": "BTC", "KBTC": "BTC",
         "USDC.E": "USD", "USDC": "USD", "USDT": "USD", "USDT.E": "USD", "DAI": "USD", "USDT0": "USD", "USD₮0": "USD", "BUSD": "USD", "USDBC": "USD", "M.USDC": "USD", "M.USDT": "USD"}


def name(s):
    s = s.strip().upper()
    return ALIAS.get(s, s[1:] if s.startswith("W") and len(s) > 3 else s)


def read(chain, toks):
    c = multi(chain, [(t, "0x5fe3b567") for t in toks])
    comps = sorted({"0x" + b[12:32].hex() for b in c if b and len(b) >= 32 and int.from_bytes(b[:32], "big")})
    if not comps:
        return []
    h = multi(chain, [(x, d) for x in comps for d in ("0xb0772d0b", "0x7dc0d1d0")])
    rows = []
    for i, x in enumerate(comps):
        ms, o = markets(h[2 * i] or b""), h[2 * i + 1]
        if not ms or not o or len(o) < 32:
            continue
        o = "0x" + o[12:32].hex()
        v = multi(chain, [z for m in ms for z in ((m, "0x6f307dc3"), (m, "0x47bd3718"), (m, "0x3b1d21a2"), (o, "0xfc57d4df" + pad(m)))], size=80)
        und = ["0x" + v[4 * j][12:32].hex() if v[4 * j] and len(v[4 * j]) >= 32 else None for j in range(len(ms))]
        w = multi(chain, [z for u in und for z in ((u or "0x" + "0" * 40, "0x95d89b41"), (u or "0x" + "0" * 40, "0x313ce567"))], size=80)
        for j, m in enumerate(ms):
            dec = num(w[2 * j + 1] or b"") if und[j] else 18
            p = num(v[4 * j + 3] or b"")
            dec = 18 if dec is None or dec > 30 else dec
            price = p / 10 ** (36 - dec) if p else None
            b, k = num(v[4 * j + 1] or b"") or 0, num(v[4 * j + 2] or b"") or 0
            rows.append({"chain": chain, "comp": x, "oracle": o, "market": m, "sym": text(w[2 * j] or b"") if und[j] else "native", "price": price,
                         "borrow": b / 10 ** dec, "cash": k / 10 ** dec})
    return rows


def flag(rows, off, min_usd):
    """同じ名前の通貨の中央値（3 つ以上の貸し借り）から off 以上ずれ、中央値で数えた借金＋現金が min_usd 以上の市場。"""
    g = collections.defaultdict(dict)
    for r in rows:
        if r["price"] and r["sym"] and r["sym"] != "native":
            g[name(r["sym"])].setdefault(r["comp"], r["price"])
    ref = {s: statistics.median(d.values()) for s, d in g.items() if len(d) >= 3}
    if "USD" in ref:
        ref["USD"] = 1.0
    out = []
    for r in rows:
        m = ref.get(name(r["sym"] or ""))
        if not m or (r["borrow"] + r["cash"]) * m < min_usd:
            continue
        if not r["price"] or abs(r["price"] / m - 1) >= off:
            out.append({**r, "ref": m, "ratio": (r["price"] or 0) / m})
    return sorted(out, key=lambda r: -(r["borrow"] + r["cash"]) * r["ref"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tokens")
    ap.add_argument("--min-usd", type=float, default=200)
    ap.add_argument("--off", type=float, default=0.1)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    want = json.load(open(a.tokens, encoding="utf-8"))

    def one(c):
        try:
            return c, read(c, want[c])
        except Exception as e:  # noqa: BLE001
            return c, repr(e)[:120]
    rows = []
    with cf.ThreadPoolExecutor(6) as ex:
        for c, r in ex.map(one, want):
            if isinstance(r, str) or not r:
                print("読めない", c, r)
            else:
                rows += r
                print(c, "貸し借り", len({x["comp"] for x in r}), "市場", len(r), "値段なし", sum(not x["price"] for x in r), flush=True)
    if a.out:
        json.dump(rows, open(a.out, "w", encoding="utf-8"), ensure_ascii=False)
    print("| チェーン | 本体 | 市場 | 通貨 | 係の値段 | ほかの中央値 | 比 | 借金(枚) | 現金(枚) | 借金(USD、中央値で) |\n|---|---|---|---|---|---|---|---|---|---|")
    for r in flag(rows, a.off, a.min_usd):
        print(f"| {r['chain']} | {r['comp']} | {r['market']} | {r['sym']} | {r['price']} | {r['ref']:.6g} | {r['ratio']:.3f} | {r['borrow']:.6g} | {r['cash']:.6g} | {r['borrow'] * r['ref']:,.0f} |")


if __name__ == "__main__":
    main()

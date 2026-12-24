"""偵察役：貸し借りの値段の係に「値段の更新」を試しに呼び、呼ぶと値段が動くもの（だれかが呼ぶまで古い値段のまま）を探す（12-25 scout-pc）。

なぜ：Aurora の Bastion（notes/earners/2026-12-25-aurora-bastion-pull-price.md）は、保存された値段では健全に見える借り手が、
値段の更新（関数 0x207c64fb）を呼ぶと割れていて、約 4 時間残っていた。保存された値段だけを見る見張りには機会 0 に見える。
tools/scout_batch_staleoracle*.py は「値段が取り消し・0」の係だけを見るので、古い値段を黙って返す係はここで見る。
読むだけ：Multicall3 への eth_call 1 回の中で「値段 → 更新 → 値段」を続けて行う（何も送らない・何も残らない）。
呼ぶのは値段の更新として用意された名前だけ（値段を渡す関数は呼ばない）。署名つきの値段が要る係（Pyth・RedStone）は動かない＝ここでは見えない。

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  git archive -o <一時>/wiki.zip origin/wiki status/llama_survey status/event_ledger.json
  PYTHONUTF8=1 python tools/scout_batch_pullprice.py <一時>/wiki.zip [--chains aurora] [--comp aurora:0x…,…] [--out 表.md]
"""
import argparse
import collections
import os
import sys
from concurrent.futures import ThreadPoolExecutor

from eth_utils import keccak

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scout_batch_staleoracle_survey as V  # noqa: E402


def sel(s):
    if s.startswith("0x"):  # 名前の分からない関数は番号のまま
        return s[2:]
    return keccak(text=s)[:4].hex()


UPD_ARG = ["0x207c64fb", "updatePrice(address)", "update(address)", "updateAssetPrice(address)", "updateUnderlyingPrice(address)", "refreshPrice(address)"]
UPD_NOARG = ["updatePrice()", "update()", "updatePrices()", "updateAll()", "poke()", "refresh()"]
SEL_COMPTROLLER, SEL_UNDERLYING, SEL_SOURCE = "5fe3b567", "6f307dc3", "92bf2be0"
MOVE = 0.0005  # 動いたと数える幅（0.05%）


def pad(a):
    return a[2:].lower().rjust(64, "0")


def num(x):
    return int.from_bytes(x[1][:32], "big") if x and x[0] and len(x[1]) >= 32 else None


def moved(before, after):
    """値段の前後 → 動いた割合。動いていない・読めないときは None。"""
    if not before or not after or before == after:
        return None
    r = after / before - 1
    return r if abs(r) >= MOVE else None


def find_comps(chain, addrs):
    """番地（Comptroller か cToken）→ {comptroller: (値段の係, 市場)}。読めないチェーンは None。"""
    o = V.multicall(chain, [(a, s) for a in addrs for s in (V.SEL_MARKETS, V.SEL_COMP_ORACLE, SEL_COMPTROLLER)])
    if all(x is None for x in o):
        return None
    out, more = {}, set()
    for i, a in enumerate(addrs):
        mk, orc, up = V.as_list(o[3 * i]), V.as_addr(o[3 * i + 1]), V.as_addr(o[3 * i + 2])
        if mk and orc:
            out[a] = (orc, mk)
        elif up:
            more.add(up)
    more = sorted(more - set(out))
    o = V.multicall(chain, [(a, s) for a in more for s in (V.SEL_MARKETS, V.SEL_COMP_ORACLE)])
    for i, a in enumerate(more):
        mk, orc = V.as_list(o[2 * i]), V.as_addr(o[2 * i + 1])
        if mk and orc:
            out[a] = (orc, mk)
    return out


def updates(target, args):
    return [(target, sel(f) + pad(a)) for f in UPD_ARG for a in args if a] + [(target, sel(f)) for f in UPD_NOARG]


def probe(chain, orc, price_sel, keys, extra):
    """keys：値段を聞く引数の並び。extra：引数 → その通貨の値段の元（別の契約）。{引数: (前, 後)} と、束ごと落ちた数。"""
    out, lost = {}, 0
    for i in range(0, len(keys), 6):
        ks = keys[i:i + 6]
        ask = [(orc, price_sel + pad(k)) for k, _ in ks]
        up = [u for k, und in ks for u in updates(orc, [k, und])[:2 * len(UPD_ARG) if und else len(UPD_ARG)]] + [(orc, sel(f)) for f in UPD_NOARG]
        for k, und in ks:
            if extra.get(k):
                up += updates(extra[k], [und or k])
        up = list(dict.fromkeys(up))
        subs = ask + up + ask
        r = V.multicall(chain, subs) if len(subs) <= V.CHUNK else [None] * len(subs)
        if r[0] is None:  # 全ガスを食う関数が混ざると束ごと落ちる → 名前の多い分を落として 1 つだけ
            up = [(orc, sel(UPD_ARG[0]) + pad(k)) for k, _ in ks]
            r = V.multicall(chain, ask + up + ask)
        if r[0] is None:
            lost += len(ks)
            continue
        for j, (k, _) in enumerate(ks):
            out[k] = (num(r[j]), num(r[len(r) - len(ks) + j]))
    return out, lost


def scan(chain, addrs):
    comps = find_comps(chain, addrs)
    if comps is None:
        return None
    rows = []
    for c, (orc, mk) in comps.items():
        o = V.multicall(chain, [(m, s) for m in mk for s in (SEL_UNDERLYING, V.SEL_BORROWS)])
        und = [V.as_addr(o[2 * i]) for i in range(len(mk))]
        px, lost = probe(chain, orc, V.SEL_UPRICE, list(zip(mk, und)), {})
        for i, m in enumerate(mk):
            b, a = px.get(m, (None, None))
            rows.append(("comp2", c, orc, m, b, a, (num(o[2 * i + 1]) or 0) * (a or 0) / 1e36, lost))
    pools = V.scan_chain(chain, addrs) or {}
    for p, (orc, st) in pools.items():
        if not orc:
            continue
        rs = [r for r, _ in st]
        src = [V.as_addr(x) for x in V.multicall(chain, [(orc, SEL_SOURCE + pad(r)) for r in rs])]
        px, lost = probe(chain, orc, V.SEL_PRICE, [(r, None) for r in rs], dict(zip(rs, src)))
        for r in rs:
            b, a = px.get(r, (None, None))
            rows.append(("aave", p, orc, r, b, a, None, lost))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("zip")
    ap.add_argument("--chains", default="")
    ap.add_argument("--comp", default="", help="表に無い本体の番地（チェーン:番地、, 区切り）")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    by, name = collections.defaultdict(set), {}
    for chain, slug, tvl, addr in V.rows_from_zip(a.zip):
        by[chain].add(addr)
        name[(chain, addr)] = slug
    for x in filter(None, a.comp.split(",")):
        c, ad = x.split(":")
        by[c].add(ad.lower())
    if a.chains:
        by = {c: v for c, v in by.items() if c in a.chains.split(",")}
    with ThreadPoolExecutor(6) as ex:
        res = dict(zip(by, ex.map(lambda c: scan(c, sorted(by[c])), by)))
    bad = [c for c in by if res[c] is None]
    allr = [(c, *r) for c in by for r in (res[c] or [])]
    hot = [r for r in allr if moved(r[5], r[6]) is not None]
    dead = sum(1 for r in allr if r[5] is None)
    head = (f"番地 {sum(map(len, by.values()))} 個（{len(by)} チェーン）、本体 {len({(r[0], r[2]) for r in allr})} 個、値段 {len(allr)} 本（うち読めない {dead}）、"
            f"更新を呼ぶと動く {len(hot)} 本、読めないチェーン {len(bad)}（{', '.join(sorted(bad))}）")
    lines = ["| チェーン | 型 | 行 | 本体 | 値段の係 | 市場・通貨 | 前 | 更新の後 | 動き | 借金(USD) |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(hot, key=lambda r: -abs(moved(r[5], r[6]))):
        lines.append(f"| {r[0]} | {r[1]} | {name.get((r[0], r[2]), '')} | {r[2]} | {r[3]} | {r[4]} | {r[5]} | {r[6]} | {moved(r[5], r[6]):+.2%} | {'' if r[7] is None else format(r[7], ',.0f')} |")
    if a.out:
        with open(a.out, "w", encoding="utf8", newline="\n") as fh:
            fh.write(head + "\n\n" + "\n".join(lines) + "\n")
    print(head)
    print("\n".join(lines[:60]))


if __name__ == "__main__":
    main()

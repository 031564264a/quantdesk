"""偵察役：Liquity v1 型（Prisma 型の分家も）の TroveManager を、調査の表の番地から状態だけで全部並べ、いちばん健全度の低い口座を読む（12-24 scout-pc）。

なぜ：清算の印・TroveUpdated の印で探すと、動きの止まった古い分家は出ない。状態だけなら、割れたまま残っている口座も見える。
読むだけ。RPC は tools/rpc_quick.py（公開ノード）を通す。番地の集め方と一括の読みは tools/scout_batch_bounty_views.py。
注意：口座が 1 つだけの市場（n 1）は、割れていても清算できない作り。値段の係が取り消す市場は price None。

使い方：PYTHONUTF8=1 python tools/scout_batch_liquity1_state.py [--out x.json]
"""
import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

from eth_utils import keccak

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scout_batch_bounty_views as V  # noqa: E402

NAMES = ["zzNoSuchFunctionQd()", "MCR()", "getEntireSystemDebt()", "getEntireSystemColl()", "sortedTroves()", "priceFeed()", "troveManager()", "getTroveOwnersCount()",
         "borrowerOperations()", "borrowerOperationsAddress()", "troveManagerAddress()", "activePool()", "stabilityPool()"]


def as_addr(v):
    return "0x" + format(v, "040x") if 2 ** 120 < v < 2 ** 160 else None


def managers(chain, book, code):
    """→ {TroveManager: (行の名前, 読めた値)}。番地が周りの契約（預け口など）でも、そこから TroveManager へたどる。"""
    h = V.scan(chain, list(book), code, names=NAMES)[0]
    out = {a: (book[a], r) for a, r in h.items() if "MCR()" in r and "sortedTroves()" in r}
    near, ptr = {}, {}
    for hop in (h, None):
        hop = V.scan(chain, list(near), code, names=NAMES)[0] if hop is None and near else (hop or {})
        for a, r in hop.items():
            for k, v in r.items():
                x = as_addr(v)
                if x and k in ("troveManager()", "troveManagerAddress()"):
                    ptr.setdefault(x, book.get(a) or near.get(a))
                elif x and k in ("activePool()", "stabilityPool()", "borrowerOperations()", "borrowerOperationsAddress()"):
                    near.setdefault(x, book.get(a) or near.get(a))
    new = [p for p in ptr if p not in out]
    if new:
        out.update({a: (ptr[a], r) for a, r in V.scan(chain, new, code, names=NAMES)[0].items() if "MCR()" in r})
    return out


def call(to, sig, *words):
    return {"method": "eth_call", "params": [{"to": to, "data": "0x" + keccak(text=sig)[:4].hex() + "".join(format(w, "064x") for w in words)}, "latest"]}


def word(c):
    r = c.get("result")
    return int(r[:66], 16) if isinstance(r, str) and len(r) >= 66 else None


def state(chain, tms):
    keys, zero = list(tms), "0x" + "0" * 40
    q = []
    for a in keys:
        r = tms[a][1]
        q += [call(a, "fetchPrice()"), call(as_addr(r.get("priceFeed()", 0)) or zero, "fetchPrice()"), call(as_addr(r.get("sortedTroves()", 0)) or zero, "getLast()")]
    g = [word(c) for i in range(0, len(q), 45) for c in V.quick(chain, q[i:i + 45])]
    rows = []
    icr = V.quick(chain, [call(a, "getCurrentICR(address,uint256)", g[3 * i + 2] or 0, g[3 * i] or g[3 * i + 1] or 0) for i, a in enumerate(keys)]) if keys else []
    for i, a in enumerate(keys):
        name, r = tms[a]
        price = g[3 * i] or g[3 * i + 1]
        rows.append({"chain": chain, "tm": a, "slug": name, "n": r.get("getTroveOwnersCount()"), "debt": r.get("getEntireSystemDebt()", 0) / 1e18, "coll": r.get("getEntireSystemColl()", 0) / 1e18,
                     "mcr": r["MCR()"] / 1e18, "price": price and price / 1e18, "last": g[3 * i + 2] and "0x" + format(g[3 * i + 2], "040x"), "last_icr": word(icr[i]) / 1e18 if price and word(icr[i]) is not None else None})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    code, book, rows = V.compile_probe(), V.addrs_from_wiki(), []
    with ThreadPoolExecutor(6) as ex:
        for rs in ex.map(lambda c: state(c, managers(c, book[c], code)), list(book)):
            rows += rs
            for r in rs:
                print(json.dumps(r, ensure_ascii=False), flush=True)
    if a.out:
        json.dump(rows, open(a.out, "w", encoding="utf8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()

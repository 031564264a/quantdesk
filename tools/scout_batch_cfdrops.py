"""偵察役：Compound v2 型の貸し借りで、担保の掛け目が下がったブロックを状態の読みだけで見つけ、直後の清算を数える（2026-12-25 scout-pc）。

なぜ：NewCollateralFactor のログは、Base の 60 日（2,600 万ブロック）だと依頼が予算切れで 1 区間も読めなかった。
markets(市場) を過去のブロックで読めば 51 回で全期間の変化が分かり、分割の探索で変わったブロックまで絞れる。
使い方（clone の根で。読むだけ・tools/rpc_quick.py を通す）:
  PYTHONUTF8=1 python tools/scout_batch_cfdrops.py base 0xfBb21d0380beE3312B33c4353c8936a0F13EF26C --back 26000000 [--after 9000] [--json 出力先]
出力：下がった回ごとに、ブロック・市場・前後の掛け目・直後の清算の件数（ブロックの差ごと）・清算した人。
"""
import argparse
import collections
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scout_batch_timelocks import quick  # noqa: E402

MC = "0xcA11bde05977b3631167028862bE2a173976CA11"
LIQ = "0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52"   # LiquidateBorrow(address,address,uint256,address,uint256)
N = 50


def agg(calls):
    from eth_abi import encode
    return "0x82ad56cb" + encode(["(address,bool,bytes)[]"], [[(t, True, bytes.fromhex(d[2:])) for t, d in calls]]).hex()


def unagg(res):
    from eth_abi import decode
    return decode(["(bool,bytes)[]"], bytes.fromhex(res[2:]))[0]


def factors(res, word=1):
    """markets(市場) の答えの束 → 掛け目の一覧（word 番目の語。0 から数える。読めない市場は None）。"""
    return tuple(int.from_bytes(x[32 * word:32 * word + 32], "big") / 1e18 if ok and len(x) >= 32 * word + 32 else None for ok, x in unagg(res))


def liq_words(x):
    """LiquidateBorrow の印 → 清算した人・返した額・受け取った市場。Compound v2 は全部データ、Venus の小さい池は番地が topics に入る（同じ印の番号）。"""
    d = x["data"][2:]
    if len(x["topics"]) >= 4:
        return {"who": "0x" + x["topics"][1][-40:], "repay": int(d[:64], 16), "seizeToken": "0x" + x["topics"][3][-40:]}
    return {"who": "0x" + d[24:64], "repay": int(d[128:192], 16), "seizeToken": "0x" + d[216:256]}


def changes(points):
    """[(ブロック, 掛け目の一覧 か None)]（古い順）→ 変わった区間 [(前のブロック, 後のブロック, 前, 後)]。読めなかった点は飛ばす。"""
    out, prev = [], None
    for b, cf in points:
        if cf is None:
            continue
        if prev and cf != prev[1]:
            out.append((prev[0], b, prev[1], cf))
        prev = (b, cf)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chain")
    ap.add_argument("comptroller")
    ap.add_argument("--back", type=int, required=True)
    ap.add_argument("--after", type=int, default=9000)
    ap.add_argument("--word", type=int, default=1, help="markets() の何番目の語が清算の基準か（Venus は 3＝清算のしきい値）")
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    from eth_abi import decode
    q = quick(a.chain, [{"method": "eth_call", "params": [{"to": a.comptroller, "data": "0xb0772d0b"}, "latest"]}, {"method": "eth_blockNumber", "params": []}], f"cfm{a.comptroller[2:8]}")
    ms = decode(["address[]"], bytes.fromhex(q[0]["result"][2:]))[0]
    head = int(q[1]["result"], 16) - 20
    names = quick(a.chain, [{"method": "eth_call", "params": [{"to": MC, "data": agg([(m, "0x95d89b41") for m in ms])}, "latest"]}], f"cfs{a.comptroller[2:8]}")[0]["result"]
    sym = [decode(["string"], b)[0] if ok and len(b) >= 96 else m[:8] for m, (ok, b) in zip(ms, unagg(names))]
    data = agg([(a.comptroller, "0x8e8f294b" + m[2:].rjust(64, "0")) for m in ms])

    def points(lo, hi, tag):
        bl = sorted({lo + (hi - lo) * i // N for i in range(N + 1)})
        got = quick(a.chain, [{"method": "eth_call", "params": [{"to": MC, "data": data}, hex(b)]} for b in bl], tag)
        return [(b, factors(c["result"], a.word) if c.get("result") not in (None, "0x") else None) for b, c in zip(bl, got)]

    def narrow(iv):
        lo, hi = iv[0], iv[1]
        if hi - lo <= 1:
            return [iv]
        out = []
        for sub in changes(points(lo, hi, f"cf{lo}_{hi}")):
            if sub[1] - sub[0] >= hi - lo:      # 途中が読めず縮まない
                out.append(sub)
            else:
                out += narrow(sub)
        return out

    def after(iv):
        drop = {s: (p, x) for s, p, x in zip(sym, iv[2], iv[3]) if p is not None and x is not None and x < p}
        row = {"block": iv[1], "exact": iv[1] - iv[0] == 1, "drop": drop, "liqs": [], "logs_ok": 0, "logs_asked": 0}
        if not drop:
            return row
        calls = [{"method": "eth_getLogs", "params": [{"address": list(ms[i:i + 10]), "topics": [LIQ], "fromBlock": hex(iv[0]), "toBlock": hex(min(head, iv[1] + a.after))}]}
                 for i in range(0, len(ms), 10)]
        for c in quick(a.chain, calls, f"cfl{iv[1]}"):
            row["logs_asked"] += 1
            if isinstance(c.get("result"), list):
                row["logs_ok"] += 1
                row["liqs"] += [{"b": int(x["blockNumber"], 16) - iv[1], "i": int(x["transactionIndex"], 16), "tx": x["transactionHash"], "m": sym[[m.lower() for m in ms].index(x["address"].lower())],
                                 **liq_words(x)} for x in c["result"]]
        return row

    with ThreadPoolExecutor(6) as ex:
        first = points(head - a.back, head, f"cf0{a.comptroller[2:8]}")
        print(f"{a.chain} {a.comptroller[:10]}：市場 {len(ms)}、読めた点 {sum(p[1] is not None for p in first)}/{len(first)}（{a.back} ブロック）、変わった区間 {len(changes(first))}", flush=True)
        exact = [y for z in ex.map(narrow, changes(first)) for y in z]
        rows = list(ex.map(after, exact))
    for r in rows:
        if not r["drop"]:
            continue
        near = collections.Counter("0" if x["b"] <= 0 else "1-10" if x["b"] <= 10 else "11-150" if x["b"] <= 150 else "後" for x in r["liqs"])
        print(r["block"], "正確" if r["exact"] else "区間", r["drop"], f"ログ {r['logs_ok']}/{r['logs_asked']}", "清算", len(r["liqs"]), dict(near), collections.Counter(x["who"][:10] for x in r["liqs"]).most_common(3))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as h:
            json.dump(rows, h)


if __name__ == "__main__":
    main()

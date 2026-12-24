"""偵察役：1 人の相手の足あとを、ログもエクスプローラーも使わずに全部の取引まで出す（2026-12-25 scout-pc）。

読むだけ。RPC は tools/rpc_quick.py（公開ノード）だけ。昔のブロックの eth_getTransactionCount を 5 分割で絞り、送った回数が増えたブロックを見つけ、
そのブロックから送り主の取引を抜き、受領書の差し引き（送り主＋宛先の合計）を並べる。
同じ相手がどのチェーンに居るかは --where（全部のチェーンの今の回数と native の残高）で先に見る。
使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_nonce_trail.py 0x… --where
  PYTHONUTF8=1 python tools/scout_batch_nonce_trail.py 0x… --chain fuse --back 400000 [--max 60] [--out x.json]
"""
import argparse
import concurrent.futures as cf
import json
import subprocess
import sys


def quick(chain, calls, txs=None, timeout=70):
    """calls: [(method, params)] → result の並び（読めないものは None）。txs は取引の要約。"""
    out = []
    size = 45
    for i in range(0, max(1, len(calls)), size):
        q = {"id": "x", "chain": chain, "calls": [{"method": m, "params": p} for m, p in calls[i:i + size]]}
        if txs:
            q = {"id": "x", "chain": chain, "txs": txs}
        try:
            p = subprocess.run([sys.executable, "tools/rpc_quick.py", chain, "--file", "-"], input=json.dumps(q), capture_output=True, text=True, encoding="utf-8", timeout=timeout)
            d = json.loads(p.stdout)
        except Exception:
            d = {}
        if txs:
            return d.get("txs", [])
        got = [g.get("result") for g in d.get("calls", [])]
        out += got + [None] * (len(q["calls"]) - len(got))
    return out


def split(lo, hi, k=5):
    """lo と hi の間の点（両端を除く、重なりなし）"""
    return sorted({lo + (hi - lo) * i // k for i in range(1, k)} - {lo, hi})


def trail(count_at, lo, hi, a, b, limit):
    """count_at(blocks) → {block: n か None}。回数が増えたブロックの一覧（新しい順に limit 個まで）と、読めずに諦めた区間"""
    todo, found, lost = [(lo, hi, a, b)], [], []
    while todo:
        todo.sort(key=lambda t: -t[1])
        now, todo = todo[:9], todo[9:]
        pts = {(t[0], t[1]): split(t[0], t[1]) for t in now}
        val = count_at(sorted({x for v in pts.values() for x in v}))
        for lo_, hi_, a_, b_ in now:
            if hi_ - lo_ == 1:
                found.append((hi_, a_, b_))
                continue
            seq = [(lo_, a_)] + [(x, val.get(x)) for x in pts[(lo_, hi_)] if val.get(x) is not None] + [(hi_, b_)]
            if len(seq) == 2:
                lost.append((lo_, hi_, a_, b_))
                continue
            todo += [(x, y, m, n) for (x, m), (y, n) in zip(seq, seq[1:]) if n > m]
        if len(found) >= limit:
            break
    return sorted(found, reverse=True), lost + [t for t in todo if len(found) >= limit]


def net_of(t):
    net = {}
    for a in {t.get("from"), t.get("to")}:
        for k, v in ((t.get("erc20_net") or {}).get(a) or {}).items():
            net[k] = net.get(k, 0) + int(v)
    return {k: v for k, v in net.items() if v}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("who")
    ap.add_argument("--where", action="store_true")
    ap.add_argument("--chain")
    ap.add_argument("--back", type=int, default=400000)
    ap.add_argument("--max", type=int, default=60)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    who = a.who.lower()
    if a.where:
        d = json.loads(subprocess.run(["git", "show", "origin/wiki:status/public_rpcs.json"], capture_output=True).stdout)
        ch = [x["name"] for x in d]
        with cf.ThreadPoolExecutor(12) as ex:
            res = list(ex.map(lambda c: quick(c, [("eth_getTransactionCount", [who, "latest"]), ("eth_getBalance", [who, "latest"])]), ch))
        for c, r in zip(ch, res):
            if r[0] is None:
                print(c, "読めない")
            elif int(r[0], 16):
                print(c, int(r[0], 16), "%.4g" % (int(r[1] or "0x0", 16) / 1e18))
        return
    c = a.chain
    hi = int(quick(c, [("eth_blockNumber", [])])[0], 16) - 5
    lo = max(1, hi - a.back)

    def at(bs):
        return {b: (int(r, 16) if isinstance(r, str) else None) for b, r in zip(bs, quick(c, [("eth_getTransactionCount", [who, hex(b)]) for b in bs]))}
    e = at([lo, hi])
    print("##", c, "ブロック", lo, hi, "回数", e[lo], e[hi], flush=True)
    if e[lo] is None or e[hi] is None:
        print("昔のブロックを読めない")
        return
    if e[lo] == e[hi]:
        return
    found, lost = trail(at, lo, hi, e[lo], e[hi], a.max)
    if lost:
        print("読めていない区間", len(lost), "取引", sum(t[3] - t[2] for t in lost))
    txs = []
    for (b, _, _), blk in zip(found, quick(c, [("eth_getBlockByNumber", [hex(b), True]) for b, _, _ in found])):
        if isinstance(blk, dict):
            txs += [(b, int(blk["timestamp"], 16), t) for t in blk["transactions"] if t["from"].lower() == who]
        else:
            print("ブロックを読めない", b)
    rows = []
    for i in range(0, len(txs), 20):
        part = txs[i:i + 20]
        got = {t.get("tx"): t for t in quick(c, [], txs=[t["hash"] for _, _, t in part])}
        for b, ts, t in part:
            g = got.get(t["hash"]) or {}
            rows.append({"block": b, "ts": ts, "tx": t["hash"], "to": t.get("to"), "sel": t["input"][:10], "value": int(t["value"], 16), "status": g.get("status"), "gas": int(g.get("gas_cost_wei") or 0), "net": net_of(g), "logs": g.get("n_logs"), "index": int(t.get("transactionIndex") or "0x0", 16)})
    for r in rows:
        print(r["block"], r["ts"], r["index"], r["tx"], (r["to"] or "作成")[:10], r["sel"], "値 %.4g" % (r["value"] / 1e18), "成否", r["status"], "ガス %.3g" % (r["gas"] / 1e18), "印", r["logs"], {k[:10]: "%.4g" % v for k, v in r["net"].items()})
    if a.out:
        json.dump(rows, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()

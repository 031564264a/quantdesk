"""偵察役：Rocket Pool（Ethereum）の、出口に ETH がたまったまま分配されていない minipool を全部並べる（2026-12-25 scout-pc）。

なぜ：分配（distributeBalance）で預け主の分の ETH が rETH の契約に入った瞬間だけ、rETH をその場で定価の ETH に戻せる（burn）。
rETH が市場で定価より安い間は「分配 → 市場で rETH を買う → burn」が元手なしで黒字になる（まねる相手：ethereum 0x26316184…、
notes/earners/2026-12-25-ethereum-reth-burn-arb）。minipool は持ち主でなくても、beginUserDistribute から 90 日たった後の 2 日間だれでも分配できる。
読むだけ。tools/rpc_quick.py（公開ノード）を呼ぶ。約 170 呼び出し・1〜2 分。読めない束は failed に数える（0 件とは書かない）。
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_rpool.py [--min-eth 8] [--out x.json]
"""
import argparse
import concurrent.futures as cf
import json
import subprocess
import sys
import time

MC3 = "0xca11bde05977b3631167028862be2a173976ca11"
MANAGER = "0xe54b8c641fd96de5d6747f47c19964c6b824d62c"   # rocketMinipoolManager（RocketStorage から 2026-12-25 に読んだ）


def w(n):
    return format(n, "064x")


def agg(items):
    """aggregate3([(宛先, 失敗を許す, 中身)…]) の入力。items は (番地, 16 進の中身)。"""
    tup = []
    for a, d in items:
        n = len(d) // 2
        tup.append(w(int(a, 16)) + w(1) + w(96) + w(n) + d + "0" * (-len(d) % 64))
    heads, o = "", 32 * len(tup)
    for t in tup:
        heads += w(o)
        o += len(t) // 2
    return "0x82ad56cb" + w(32) + w(len(tup)) + heads + "".join(tup)


def unagg(res, n):
    b = bytes.fromhex(res[2:])

    def u(o):
        return int.from_bytes(b[o:o + 32], "big")
    base = u(0) + 32
    out = []
    for i in range(n):
        o = base + u(base + 32 * i)
        ln = u(o + 64)
        out.append(u(o + 96) if u(o) and ln == 32 else None)
    return out


def many(items, size=400):
    """items を束ねて読む。(値の一覧, 読めなかった束の数)。"""
    parts = [items[i:i + size] for i in range(0, len(items), size)]
    out, failed = [None] * len(parts), 0

    def job(j):
        q = {"chain": "ethereum", "calls": [{"method": "eth_call", "params": [{"to": MC3, "data": agg(parts[i])}, "latest"]} for i in j]}
        for _ in range(3):
            p = subprocess.run([sys.executable, "tools/rpc_quick.py", "ethereum", "--file", "-"], input=json.dumps(q), capture_output=True, text=True, encoding="utf-8")
            try:
                r = [x.get("result") for x in json.loads(p.stdout)["calls"]]
            except Exception:
                r = []
            if len(r) == len(j):
                for i, x in zip(j, r):
                    if x and out[i] is None:
                        out[i] = unagg(x, len(parts[i]))
            j = [i for i in j if out[i] is None]
            if not j:
                return
            q["calls"] = [{"method": "eth_call", "params": [{"to": MC3, "data": agg(parts[i])}, "latest"]} for i in j]
    idx = list(range(len(parts)))
    with cf.ThreadPoolExecutor(4) as ex:
        list(ex.map(job, [idx[i:i + 12] for i in range(0, len(idx), 12)]))
    vals = []
    for p, x in zip(parts, out):
        failed += x is None
        vals += x if x is not None else [None] * len(p)
    return vals, failed


def main():
    from Crypto.Hash import keccak

    def k(s):
        return keccak.new(digest_bits=256, data=s.encode()).hexdigest()[:8]
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-eth", type=float, default=8)
    ap.add_argument("--out")
    a = ap.parse_args()
    n = many([(MANAGER, k("getMinipoolCount()"))])[0][0]
    adr, f1 = many([(MANAGER, k("getMinipoolAt(uint256)") + w(i)) for i in range(n)])
    pools = [format(x, "040x") for x in adr if x]
    bal, f2 = many([(MC3, "4d2301cc" + p.rjust(64, "0")) for p in pools])
    big = [(p, b / 1e18) for p, b in zip(pools, bal) if b and b >= 1e18]
    fs = ["getStatus()", "getFinalised()", "getUserDistributed()", "getUserDepositBalance()", "getNodeDepositBalance()", "getNodeRefundBalance()"]
    v, f3 = many([("0x" + p, k(f)) for p, _ in big for f in fs])
    rows = []
    for i, (p, b) in enumerate(big):
        s = dict(zip(["status", "finalised", "distributed", "user", "node", "refund"], v[len(fs) * i:len(fs) * (i + 1)]))
        rows.append({"minipool": "0x" + p, "eth": b, **{x: (y / 1e18 if x in ("user", "node", "refund") and y is not None else y) for x, y in s.items()}})
    rows.sort(key=lambda r: -r["eth"])
    print(f"minipool {n}・番地 {len(pools)}・読めない束 {f1 + f2 + f3}・1 ETH 以上 {len(rows)}・{a.min_eth:g} ETH 以上 {sum(r['eth'] >= a.min_eth for r in rows)}（{time.strftime('%m-%d %H:%M')}）")
    for r in rows:
        if r["eth"] >= a.min_eth:
            print(r["minipool"], "%.4f ETH" % r["eth"], "状態", r["status"], "済み", r["finalised"], "分配", r["distributed"], "預け主", r["user"], "運営", r["node"], "戻し", r["refund"])
    if a.out:
        json.dump(rows, open(a.out, "w", encoding="utf-8"))


if __name__ == "__main__":
    main()

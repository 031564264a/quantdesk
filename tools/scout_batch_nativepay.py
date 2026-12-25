"""偵察役：ガスの通貨（ETH・BNB など）で払われる報酬の受け取り手を、ブロックの抜き取りで見つける（2026-12-25 scout-pc）。

なぜ：流し見（tx_skim）は ERC20 の出入りだけで稼ぎを数えるので、報酬が native で出る仕事（keeper の実行報酬・古い契約の片付け）は当たりに出ない。
やり方：直近 --hours 時間を等間隔に --blocks 個ぬき取り、ブロックごとに「取引の全部・受領書の全部・送り主全員の残高（前のブロックと同じブロック、
Multicall3 の getEthBalance）」の 4 回だけ読む。value 0 で、そのブロックに 1 件だけ送り、残高の増え＋ガス代がプラスの取引を拾う。
自分のトークンを出している取引（売り・ほどき）は落とす。残りを（宛先, 関数）でまとめる。
読むだけ。tools/rpc_quick.py（公開ノード）を呼ぶ。読めなかったブロックは failed に数える（0 件とは書かない）。
落とし穴：利用者の引き出し（橋・ステーキングの受け取り）も出る。同じ送り主が何度も出るか、宛先を呼ぶ人が少ないかで分ける。
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_nativepay.py base,bsc,ethereum --blocks 45 --hours 24 --out x.json
"""
import argparse
import collections
import concurrent.futures as cf
import json
import subprocess
import sys

MC3 = "0xca11bde05977b3631167028862be2a173976ca11"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def w(n):
    return format(n, "064x")


def balances_data(addrs):
    """aggregate3([(MC3, true, getEthBalance(a)), …]) の入力。"""
    tup = [w(int(MC3, 16)) + w(1) + w(96) + w(36) + "4d2301cc" + w(int(a, 16)) + "0" * 56 for a in addrs]
    size = len(tup[0]) // 2 if tup else 0
    heads = "".join(w(32 * len(tup) + i * size) for i in range(len(tup)))
    return "0x82ad56cb" + w(32) + w(len(tup)) + heads + "".join(tup)


def read_balances(res, n):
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


def rpc(chain, calls):
    p = subprocess.run([sys.executable, "tools/rpc_quick.py", chain, "--file", "-"], input=json.dumps({"chain": chain, "calls": calls}),
                       capture_output=True, text=True, encoding="utf-8")
    try:
        d = json.loads(p.stdout)
        return [x.get("result") for x in d.get("calls") or []]
    except Exception:
        return [None] * len(calls)


def paid(blk, rcs, before, after):
    """1 ブロックから、native を受け取った取引の一覧。before・after は {送り主: 残高}。"""
    rc = {r["transactionHash"]: r for r in rcs}
    by = collections.defaultdict(list)
    for t in blk["transactions"]:
        by[t["from"]].append(t)
    out = []
    for a, ts in by.items():
        if len(ts) != 1 or before.get(a) is None or after.get(a) is None:
            continue
        t = ts[0]
        r = rc.get(t["hash"])
        if not r or not t.get("to") or int(t.get("value") or "0x0", 16) or r.get("status") != "0x1" or len(t.get("input") or "0x") < 10:
            continue
        me = "0x" + a[2:].rjust(64, "0")
        if any(len(x["topics"]) == 3 and x["topics"][0] == TRANSFER and x["topics"][1] == me for x in r["logs"]):
            continue
        fee = int(r["gasUsed"], 16) * int(r.get("effectiveGasPrice") or "0x0", 16) + int(r.get("l1Fee") or "0x0", 16)
        net = after[a] - before[a]
        if net + fee > 0:
            out.append({"from": a, "to": t["to"], "sel": t["input"][:10], "tx": t["hash"], "got": net + fee, "fee": fee,
                        "logs": len(r["logs"]), "blk": int(blk["number"], 16)})
    return out


def scan(chain, n, hours):
    head = rpc(chain, [{"method": "eth_getBlockByNumber", "params": ["latest", False]}])[0]
    if not head:
        return chain, {"failed": n, "ok": 0, "rows": []}
    h, t = int(head["number"], 16), int(head["timestamp"], 16)
    old = rpc(chain, [{"method": "eth_getBlockByNumber", "params": [hex(max(1, h - 20000)), False]}])[0]
    sec = (t - int(old["timestamp"], 16)) / 20000 if old else 2
    span = int(hours * 3600 / max(sec, 0.05))
    nums = [h - 5 - span * i // n for i in range(n)]
    rows, ok, failed, seen = [], 0, 0, 0
    for i in range(0, n, 14):
        part = nums[i:i + 14]
        a = rpc(chain, [c for x in part for c in ({"method": "eth_getBlockByNumber", "params": [hex(x), True]},
                                                  {"method": "eth_getBlockReceipts", "params": [hex(x)]})])
        got = [(x, a[2 * j], a[2 * j + 1]) for j, x in enumerate(part) if isinstance(a[2 * j], dict) and isinstance(a[2 * j + 1], list)]
        failed += len(part) - len(got)
        calls, who = [], []
        for x, b, _ in got:
            s = sorted({q["from"] for q in b["transactions"]})[:400]
            who.append(s)
            for y in (x - 1, x):
                calls.append({"method": "eth_call", "params": [{"to": MC3, "data": balances_data(s)}, hex(y)]})
        bal = rpc(chain, calls) if calls else []
        for j, (x, b, r) in enumerate(got):
            if not who[j]:
                ok += 1
                continue
            try:
                p, q = (dict(zip(who[j], read_balances(bal[2 * j + k], len(who[j])))) for k in (0, 1))
            except Exception:
                failed += 1
                continue
            ok += 1
            seen += len(b["transactions"])
            rows += paid(b, r, p, q)
    return chain, {"ok": ok, "failed": failed, "txs": seen, "rows": rows}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chains")
    ap.add_argument("--blocks", type=int, default=42)
    ap.add_argument("--hours", type=float, default=24)
    ap.add_argument("--out")
    a = ap.parse_args()
    res = {}
    with cf.ThreadPoolExecutor(5) as ex:
        for c, r in ex.map(lambda c: scan(c, a.blocks, a.hours), a.chains.split(",")):
            res[c] = r
            g = collections.defaultdict(list)
            for x in r["rows"]:
                g[(x["to"], x["sel"])].append(x)
            print(f"## {c} 読めた {r['ok']}・読めない {r['failed']}・取引 {r.get('txs', 0)}・native を受け取った {len(r['rows'])}", flush=True)
            for (to, sel), v in sorted(g.items(), key=lambda z: -len(z[1]))[:25]:
                print(f"  {to} {sel} 件 {len(v)} 人 {len({x['from'] for x in v})} 受取中央 {sorted(x['got'] for x in v)[len(v)//2]/1e18:.6g} "
                      f"ガス中央 {sorted(x['fee'] for x in v)[len(v)//2]/1e18:.3g} {v[0]['from'][:10]} {v[0]['tx']}", flush=True)
    if a.out:
        json.dump(res, open(a.out, "w", encoding="utf-8"))


if __name__ == "__main__":
    main()

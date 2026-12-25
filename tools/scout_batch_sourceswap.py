"""偵察役：Aave v2・v3 型の Pool で、値段の係（オラクルの番地・資産ごとの出どころ）が替わったブロックを状態の読みだけで見つけ、その前後の値段の段差と、直後の清算を数える（2026-12-25 scout-pc）。

なぜ：市場の値段が動かなくても、運営が値段の出どころを替えると、その瞬間に評価が段になって動き、口座が割れることがある
（清算の基準の引き下げ＝tools/scout_batch_ltdrops.py と同じ「決まりの実行」の仲間。実行をだれでも呼べるなら、実行 ＋ 清算を 1 取引に入れられる）。
使い方（clone の根で。読むだけ・tools/rpc_quick.py を通す）:
  PYTHONUTF8=1 python tools/scout_batch_sourceswap.py <Pool の一覧の JSON [[chain, addr], …]> [--days 60] [--points 24] [--workers 6] --json <出力先>
出力：Pool ごとに読めた点の数と、替わった回（ブロック・資産・段差＝後の値段 ÷ 前の値段 − 1・直後 1 時間の清算の件数）。
弱いところ：段差は前後 1 ブロックの値段の差なので、その 1 ブロックの市場の値動きも少し混ざる。出どころの契約の中身だけを替えた変更（上限の幅など）は見えない。
"""
import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scout_batch_cfdrops import MC, agg, changes, unagg  # noqa: E402
from scout_batch_ltdrops import LIQ, call  # noqa: E402
from scout_batch_timelocks import quick  # noqa: E402


def pad(a):
    return a[2:].rjust(64, "0")


def steps(names, p0, p1):
    """前後の値段の一覧 → 替わった資産の段差（後 ÷ 前 − 1）。読めない・0 は None。"""
    return {n: (b / a - 1 if a and b else None) for n, a, b in zip(names, p0, p1)}


def ints(res):
    return [int.from_bytes(b[:32], "big") if ok and len(b) >= 32 else None for ok, b in unagg(res)] if res not in (None, "0x") else None


def look(chain, pool, days, n):
    from eth_abi import decode
    tag = "ss" + pool[2:8]
    q = quick(chain, [call(pool, "0xd1946dbc"), {"method": "eth_getBlockByNumber", "params": ["latest", False]}, call(pool, "0x0542975c"), call(pool, "0xfe65acfe")], tag)
    rs = decode(["address[]"], bytes.fromhex(q[0]["result"][2:]))[0]
    prov = next("0x" + x["result"][-40:] for x in q[2:4] if x.get("result") not in (None, "0x"))
    head, t1 = int(q[1]["result"]["number"], 16) - 20, int(q[1]["result"]["timestamp"], 16)
    step = min(200000, head // 2)
    q = quick(chain, [{"method": "eth_getBlockByNumber", "params": [hex(head - step), False]}, call(prov, "0xfca513a8")], tag)
    per_day = 86400 * step / max(1, t1 - int(q[0]["result"]["timestamp"], 16))
    orc = "0x" + q[1]["result"][-40:]
    symr = quick(chain, [call(MC, agg([(r, "0x95d89b41") for r in rs]))], tag)[0].get("result")
    names = [(decode(["string"], b)[0] if ok and len(b) >= 96 else "?") + f"({r[:8]})" for r, (ok, b) in zip(rs, unagg(symr) if symr else [(False, b"")] * len(rs))]
    data = agg([(prov, "0xfca513a8")] + [(orc, "0x92bf2be0" + pad(r)) for r in rs])

    def points(lo, hi, k):
        bl, got = sorted({lo + (hi - lo) * i // k for i in range(k + 1)}), []
        for i in range(0, len(bl), 13):
            got += quick(chain, [call(MC, data, hex(b)) for b in bl[i:i + 13]], f"{tag}_{lo}")
        out = []
        for b, c in zip(bl, got):
            v = ints(c.get("result"))
            out.append((b, tuple(v) if v and v[0] else None))
        return out

    def narrow(iv):
        if iv[1] - iv[0] <= 1:
            return [iv]
        out = []
        for s in changes(points(iv[0], iv[1], 12)):
            out += [s] if s[1] - s[0] >= iv[1] - iv[0] else narrow(s)
        return out

    first = points(max(1, int(head - days * per_day)), head, n)
    row = {"chain": chain, "pool": pool, "reserves": len(rs), "points_ok": sum(p[1] is not None for p in first), "points": len(first), "changes": len(changes(first)), "swaps": []}
    for lo, hi, a, b in [y for c in changes(first) for y in narrow(c)]:
        idx = [i for i in range(len(rs)) if a[0] != b[0] or a[i + 1] != b[i + 1]]
        o0, o1 = "0x" + hex(a[0])[2:].rjust(40, "0"), "0x" + hex(b[0])[2:].rjust(40, "0")
        px = quick(chain, [call(MC, agg([(o, "0xb3596f07" + pad(rs[i])) for i in idx]), hex(bl)) for o, bl in ((o0, lo), (o1, hi))]
                   + [{"method": "eth_getLogs", "params": [{"address": pool, "topics": [LIQ], "fromBlock": hex(lo), "toBlock": hex(min(head, hi + int(per_day / 24)))}]},
                      {"method": "eth_getBlockByNumber", "params": [hex(hi), False]}], tag)
        p0, p1 = ints(px[0].get("result")) or [None] * len(idx), ints(px[1].get("result")) or [None] * len(idx)
        logs = px[2].get("result")
        row["swaps"].append({"block": hi, "exact": hi - lo == 1, "t": int((px[3].get("result") or {"timestamp": "0x0"})["timestamp"], 16), "oracle_changed": a[0] != b[0],
                             "step": steps([names[i] for i in idx], p0, p1), "new": [a[i + 1] in (None, 0) for i in idx],
                             "liqs": [{"b": int(x["blockNumber"], 16) - hi, "tx": x["transactionHash"], "coll": x["topics"][1][-40:], "debt": x["topics"][2][-40:]} for x in logs] if isinstance(logs, list) else None})
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pools")
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--points", type=int, default=24)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--json", required=True)
    a = ap.parse_args()
    with open(a.pools, encoding="utf-8") as h:
        pools = json.load(h)
    rows = []

    def one(cp):
        for _ in range(3):
            try:
                return look(cp[0], cp[1], a.days, a.points)
            except Exception as e:      # 公開ノードの空の答え・断り。3 回までやり直す
                err = f"{type(e).__name__}: {str(e)[:120]}"
        return {"chain": cp[0], "pool": cp[1], "error": err}

    with ThreadPoolExecutor(a.workers) as ex:
        for r in ex.map(one, pools):
            rows.append(r)
            print(r["chain"], r["pool"][:10], r.get("error") or f"読めた点 {r['points_ok']}/{r['points']} 替わった回 {len(r['swaps'])}", flush=True)
            for d in r.get("swaps", []):
                big = {k: (None if v is None else round(v * 100, 3)) for k, v in d["step"].items()}
                print("   ", d["block"], d["t"], "正確" if d["exact"] else "区間", "オラクルごと" if d["oracle_changed"] else "", big, "清算（1 時間）", "読めない" if d["liqs"] is None else len(d["liqs"]), flush=True)
            with open(a.json, "w", encoding="utf-8", newline="\n") as h:
                json.dump(rows, h)


if __name__ == "__main__":
    main()

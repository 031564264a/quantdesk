"""偵察役：Aave v2・v3 型の Pool で、清算の基準（リザーブの LT・eMode の LT）が下がったブロックを状態の読みだけで見つけ、直後の清算を数える（2026-12-25 scout-pc）。

なぜ：Base の Moonwell では、基準の引き下げの「実行 ＋ 清算」が元手なしで取られていた（earners/2026-12-25-governance-execute-and-liquidate）。
Compound v2 型は tools/scout_batch_cfdrops.py で見た。Aave 型は読み取り関数の形がちがうので別に持つ。
使い方（clone の根で。読むだけ・tools/rpc_quick.py を通す）:
  PYTHONUTF8=1 python tools/scout_batch_ltdrops.py <Pool の一覧の JSON [[chain, addr], …]> [--days 60] [--points 24] [--workers 6] --json <出力先>
出力：Pool ごとに読めた点の数と、下がった回（ブロック・何が何から何へ・変えた取引・直後 1 時間の清算の件数）。
弱いところ：点と点の間で下げて戻した変更は見えない。過去の状態を読めるノードが無いチェーンは「読めない」と出る（0 件とは言えない）。
"""
import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scout_batch_cfdrops import MC, agg, changes, unagg  # noqa: E402
from scout_batch_timelocks import quick  # noqa: E402

LIQ = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"   # LiquidationCall(address,address,address,uint256,uint256,address,bool)
CATS = range(1, 41)


def lt_reserve(b):
    """getConfiguration のビット列 → 清算の基準（万分率。16〜31 ビット目）。"""
    return (int.from_bytes(b[:32], "big") >> 16) & 0xFFFF if len(b) >= 32 else None


def lt_emode(b):
    """getEModeCategoryData の答え（先頭が 0x20 の構造体）→ 清算の基準。無い区分は 0。"""
    if len(b) < 96:
        return None
    w = [int.from_bytes(b[32 * i:32 * i + 32], "big") for i in range(3)]
    return w[2] if w[0] == 32 else w[1]


def drops(names, before, after):
    return {n: (p, x) for n, p, x in zip(names, before, after) if p and x is not None and x < p}


def call(to, data, block="latest"):
    return {"method": "eth_call", "params": [{"to": to, "data": data}, block]}


def look(chain, pool, days, n):
    from eth_abi import decode
    tag = "lt" + pool[2:8]
    q = quick(chain, [call(pool, "0xd1946dbc"), {"method": "eth_getBlockByNumber", "params": ["latest", False]}], tag)
    rs = decode(["address[]"], bytes.fromhex(q[0]["result"][2:]))[0]
    head, t1 = int(q[1]["result"]["number"], 16) - 20, int(q[1]["result"]["timestamp"], 16)
    step = min(200000, head // 2)
    t0 = int(quick(chain, [{"method": "eth_getBlockByNumber", "params": [hex(head - step), False]}], tag)[0]["result"]["timestamp"], 16)
    per_day = 86400 * step / max(1, t1 - t0)
    data = agg([(pool, "0xc44b11f7" + r[2:].rjust(64, "0")) for r in rs] + [(pool, "0x6c6f6ae1" + hex(c)[2:].rjust(64, "0")) for c in CATS])
    symr = quick(chain, [call(MC, agg([(r, "0x95d89b41") for r in rs]))], tag)[0].get("result")
    sym = []
    for r, (ok, b) in zip(rs, unagg(symr) if symr else [(False, b"")] * len(rs)):
        sym.append(decode(["string"], b)[0] if ok and len(b) >= 96 else r[:10])
    names = [f"{s}({r[:8]})" for s, r in zip(sym, rs)] + [f"eMode{c}" for c in CATS]

    def read(res):
        if res in (None, "0x"):
            return None
        a = unagg(res)
        if not a[0][0]:
            return None
        return tuple(lt_reserve(b) if ok and i < len(rs) else lt_emode(b) if ok else None for i, (ok, b) in enumerate(a))

    def points(lo, hi, k):
        bl = sorted({lo + (hi - lo) * i // k for i in range(k + 1)})
        got = []
        for i in range(0, len(bl), 13):
            got += quick(chain, [call(MC, data, hex(b)) for b in bl[i:i + 13]], f"{tag}_{lo}")
        return [(b, read(c.get("result"))) for b, c in zip(bl, got)]

    def narrow(iv):
        if iv[1] - iv[0] <= 1 or not drops(names, iv[2], iv[3]):
            return [iv]
        out = []
        for s in changes(points(iv[0], iv[1], 12)):
            out += [s] if s[1] - s[0] >= iv[1] - iv[0] else narrow(s)
        return out

    first = points(max(1, int(head - days * per_day)), head, n)
    ok = sum(p[1] is not None for p in first)
    row = {"chain": chain, "pool": pool, "reserves": len(rs), "points_ok": ok, "points": len(first), "per_day": round(per_day), "changes": len(changes(first)), "drops": []}
    for iv in [y for c in changes(first) for y in narrow(c)]:
        d = drops(names, iv[2], iv[3])
        if not d:
            continue
        end = min(head, iv[1] + int(per_day / 24))
        lg = quick(chain, [{"method": "eth_getLogs", "params": [{"address": pool, "topics": [LIQ], "fromBlock": hex(iv[0]), "toBlock": hex(end)}]},
                           {"method": "eth_getBlockByNumber", "params": [hex(iv[1]), False]}], tag)
        logs = lg[0].get("result")
        row["drops"].append({"block": iv[1], "exact": iv[1] - iv[0] == 1, "t": int((lg[1].get("result") or {"timestamp": "0x0"})["timestamp"], 16), "drop": d,
                             "liqs": None if not isinstance(logs, list) else [{"b": int(x["blockNumber"], 16) - iv[1], "i": int(x["transactionIndex"], 16), "tx": x["transactionHash"],
                                                                                "coll": x["topics"][1][-40:], "user": x["topics"][3][-40:]} for x in logs]})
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
        for i in range(3):
            try:
                return look(cp[0], cp[1], a.days, a.points)
            except Exception as e:      # 公開ノードの空の答え・断り。3 回までやり直す
                err = f"{type(e).__name__}: {str(e)[:120]}"
        return {"chain": cp[0], "pool": cp[1], "error": err}

    with ThreadPoolExecutor(a.workers) as ex:
        for r in ex.map(one, pools):
            rows.append(r)
            print(r["chain"], r["pool"][:10], r.get("error") or f"読めた点 {r['points_ok']}/{r['points']} 変化 {r['changes']} 下がった回 {len(r['drops'])}", flush=True)
            for d in r.get("drops", []):
                print("   ", d["block"], d["t"], "正確" if d["exact"] else "区間", d["drop"], "清算（1 時間）", "読めない" if d["liqs"] is None else len(d["liqs"]))
            with open(a.json, "w", encoding="utf-8", newline="\n") as h:
                json.dump(rows, h)


if __name__ == "__main__":
    main()

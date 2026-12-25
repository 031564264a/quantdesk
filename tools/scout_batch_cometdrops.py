"""偵察役：Compound v3（Comet）の市場で、担保の清算の基準（liquidateCollateralFactor）が下がった・値段の係が替わったブロックを状態の読みだけで見つけ、直後の清算を数える（2026-12-25 scout-pc）。

使い方（clone の根で。読むだけ・tools/rpc_quick.py を通す）:
  PYTHONUTF8=1 python tools/scout_batch_cometdrops.py <Comet の一覧の JSON [[chain, addr], …]> [--days 120] [--points 30] [--workers 6] --json <出力先>
弱いところ：点と点の間で下げて戻した変更は見えない。
"""
import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scout_batch_cfdrops import MC, agg, changes, unagg  # noqa: E402
from scout_batch_ltdrops import call  # noqa: E402
from scout_batch_timelocks import quick  # noqa: E402

ABSORB = "0x9850ab1af75177e4a9201c65a2cf7976d5d28e40ef63494b44366f86b2f9412e"   # AbsorbCollateral(address,address,address,uint256,uint256)


def info(b):
    """getAssetInfo の答え → (担保, 値段の係, 清算の基準)。語の順は offset, asset, priceFeed, scale, borrowCF, liquidateCF, liquidationFactor, supplyCap。"""
    if len(b) < 256:
        return None
    w = [int.from_bytes(b[32 * i:32 * i + 32], "big") for i in range(8)]
    return "0x%040x" % w[1], "0x%040x" % w[2], w[5] / 1e18


def diff(a, b):
    """前後の {担保: (係, 基準)} → (下がったもの, 係が替わったもの)。外された担保は基準 0 とみなす。"""
    low = {k: (v[1], b[k][1] if k in b else 0) for k, v in a.items() if (b[k][1] if k in b else 0) < v[1]}
    return low, [k for k in a if k in b and a[k][0] != b[k][0]]


def look(chain, comet, days, n):
    tag = "cm" + comet[2:8]
    q = quick(chain, [call(comet, "0xa46fe83b"), {"method": "eth_getBlockByNumber", "params": ["latest", False]}], tag)
    na, head, t1 = int(q[0]["result"], 16), int(q[1]["result"]["number"], 16) - 20, int(q[1]["result"]["timestamp"], 16)
    step = min(200000, head // 2)
    per_day = 86400 * step / max(1, t1 - int(quick(chain, [{"method": "eth_getBlockByNumber", "params": [hex(head - step), False]}], tag)[0]["result"]["timestamp"], 16))
    data = agg([(comet, "0xc8c7fe6b" + hex(i)[2:].rjust(64, "0")) for i in range(na + 3)])

    def read(res):
        if res in (None, "0x"):
            return None
        v = [info(b) for ok, b in unagg(res) if ok]
        return tuple(sorted(x for x in v if x)) or None

    def points(lo, hi, k):
        bl, got = sorted({lo + (hi - lo) * i // k for i in range(k + 1)}), []
        for i in range(0, len(bl), 13):
            got += quick(chain, [call(MC, data, hex(b)) for b in bl[i:i + 13]], f"{tag}_{lo}")
        return [(b, read(c.get("result"))) for b, c in zip(bl, got)]

    def narrow(iv):
        if iv[1] - iv[0] <= 1:
            return [iv]
        out = []
        for s in changes(points(iv[0], iv[1], 12)):
            out += [s] if s[1] - s[0] >= iv[1] - iv[0] else narrow(s)
        return out

    first = points(max(1, int(head - days * per_day)), head, n)
    row = {"chain": chain, "comet": comet, "assets": na, "points_ok": sum(p[1] is not None for p in first), "points": len(first), "changes": len(changes(first)), "events": []}
    for lo, hi, a, b in [y for c in changes(first) for y in narrow(c)]:
        low, feeds = diff({x[0]: x[1:] for x in a}, {x[0]: x[1:] for x in b})
        if not low and not feeds:
            continue
        lg = quick(chain, [{"method": "eth_getLogs", "params": [{"address": comet, "topics": [ABSORB], "fromBlock": hex(lo), "toBlock": hex(min(head, hi + int(per_day / 24)))}]},
                           {"method": "eth_getBlockByNumber", "params": [hex(hi), False]}], tag)
        logs = lg[0].get("result")
        row["events"].append({"block": hi, "exact": hi - lo == 1, "t": int((lg[1].get("result") or {"timestamp": "0x0"})["timestamp"], 16), "low": low, "feeds": feeds,
                              "absorbs": [{"b": int(x["blockNumber"], 16) - hi, "tx": x["transactionHash"], "asset": x["topics"][3][-40:], "usd": int(x["data"][66:130], 16) / 1e8} for x in logs] if isinstance(logs, list) else None})
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("comets")
    ap.add_argument("--days", type=int, default=120)
    ap.add_argument("--points", type=int, default=30)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--json", required=True)
    a = ap.parse_args()
    with open(a.comets, encoding="utf-8") as h:
        cs = json.load(h)

    def one(c):
        for _ in range(3):
            try:
                return look(c[0], c[1], a.days, a.points)
            except Exception as e:      # 公開ノードの空の答え・断り。3 回までやり直す
                err = f"{type(e).__name__}: {str(e)[:120]}"
        return {"chain": c[0], "comet": c[1], "error": err}

    rows = []
    with ThreadPoolExecutor(a.workers) as ex:
        for r in ex.map(one, cs):
            rows.append(r)
            print(r["chain"], r["comet"][:10], r.get("error") or f"読めた点 {r['points_ok']}/{r['points']} 変化 {r['changes']}", flush=True)
            for e in r.get("events", []):
                ab = e["absorbs"]
                print("   ", e["block"], e["t"], "正確" if e["exact"] else "区間", "下げ", {k[:10]: v for k, v in e["low"].items()}, "係", [k[:10] for k in e["feeds"]],
                      "清算（1 時間）", "読めない" if ab is None else f"{len(ab)} 件 {sum(x['usd'] for x in ab):.0f} ドル", flush=True)
            with open(a.json, "w", encoding="utf-8", newline="\n") as h:
                json.dump(rows, h)


if __name__ == "__main__":
    main()

"""偵察役：小さいチェーンのフラッシュローンの借り手を、番地を絞らない印で全部並べる（2026-12-25 scout-pc）。

なぜ：台帳の名簿（event_ledger の flash_borrowers）は回数の上位 400 だけなので、回数が少なく 1 回が大きい借り手・小さいチェーンの借り手が載らない。
貸し手の種類は Morpho 型・Balancer v2・Aave v3・Uniswap v3 の flash の 4 つの印。借り手ごとに回数と見本の取引（最大 4 件）を JSON に書く。
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_flashsmall.py --out 出力先.json [--hours 24] チェーン [チェーン ...]
読むだけ。tools/rpc_quick.py（公開 RPC・1 回 60 呼び出しまで）を通す。読めた区間の数も必ず書く（読めない区間を 0 件と数えない）。
"""
import argparse
import collections
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

MORPHO = "0xc76f1b4fe4396ac07a9fa55a415d4ca430e72651d37d3401f3bed7cb13fc4f12"
BAL2 = "0x0d7d75e01ab95780d3cd1c8ec0dd6c2ce19e3a20427eec8bf53283b6fb8e95f0"
AAVE3 = "0xefefaba5e921573100900a3ad9cf29f222d995fb3b6045797eaea7521bd8d6f0"
UNI3 = "0xbdbdb71d7860376ba52b25a5028beea23581364a40522f6bcfb86bb1f2dca633"
NAMES = {MORPHO: "morpho", BAL2: "balancer_v2", AAVE3: "aave_v3", UNI3: "uni_v3"}


def borrower(lg):
    """借り手の番地。Morpho 型は topics[1]、Balancer v2 は recipient、Aave v3 は target、Uniswap v3 は sender（どれも topics[1]）。"""
    return "0x" + lg["topics"][1][-40:] if len(lg["topics"]) > 1 else ""


def quick(chain, calls):
    fd, p = tempfile.mkstemp(suffix=".json", prefix=f"flash_{chain}_")
    with os.fdopen(fd, "w", encoding="utf8") as f:
        json.dump({"chain": chain, "calls": calls}, f)
    r = subprocess.run([sys.executable, "tools/rpc_quick.py", chain, "--file", p], capture_output=True, text=True, encoding="utf-8")
    os.unlink(p)
    try:
        return json.loads(r.stdout)["calls"]
    except (ValueError, KeyError):
        return [{"error": (r.stdout + r.stderr)[-150:]}] * len(calls)


def sweep(chain, hours, n=12):
    a = quick(chain, [{"method": "eth_getBlockByNumber", "params": ["latest", False]}])[0].get("result")
    if not a:
        return {"error": "先頭が読めない"}
    head = int(a["number"], 16)
    b = quick(chain, [{"method": "eth_getBlockByNumber", "params": [hex(max(1, head - 20000)), False]}])[0].get("result")
    if not b:
        return {"error": "昔のブロックが読めない", "head": head}
    sec = max(0.05, (int(a["timestamp"], 16) - int(b["timestamp"], 16)) / 20000)
    span = min(int(hours * 3600 / sec), head - 1)
    step = max(1, span // n)
    calls = [{"method": "eth_getLogs", "params": [{"topics": [list(NAMES)], "fromBlock": hex(head - (i + 1) * step + 1), "toBlock": hex(head - i * step)}]} for i in range(n)]
    ok, by = 0, collections.defaultdict(lambda: {"n": 0, "via": collections.Counter(), "txs": []})
    for c in quick(chain, calls):
        if not isinstance(c.get("result"), list):
            continue
        ok += 1
        for lg in c["result"]:
            k = by[borrower(lg)]
            k["via"][NAMES[lg["topics"][0]]] += 1
            if lg["transactionHash"] not in k["txs"]:
                k["txs"].append(lg["transactionHash"])
    rows = [{"borrower": b, "n": len(v["txs"]), "via": dict(v["via"]), "txs": v["txs"][::max(1, len(v["txs"]) // 4)][:4]} for b, v in by.items()]
    return {"head": head, "sec": round(sec, 3), "span": span, "ok": ok, "of": n, "rows": sorted(rows, key=lambda r: -r["n"])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chains", nargs="+")
    ap.add_argument("--hours", type=float, default=24)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    with ThreadPoolExecutor(6) as ex:
        res = dict(zip(a.chains, ex.map(lambda c: sweep(c, a.hours), a.chains)))
    with open(a.out, "w", encoding="utf8") as f:
        json.dump(res, f, ensure_ascii=False)
    for c, r in res.items():
        print(c, r.get("error") or f"読めた {r['ok']}/{r['of']}・{r['span']} ブロック・借り手 {len(r['rows'])}・取引 {sum(x['n'] for x in r['rows'])}")


if __name__ == "__main__":
    main()

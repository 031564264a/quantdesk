#!/usr/bin/env python3
"""公開 RPC の一覧（chainlist.org の rpcs.json）から、メインネットの公開ノードを集めて動作を確かめ、
config/public_rpcs.json に書く。中継（rpc_relay）はこれを読み、チェーンごとに複数の公開ノードへ振り分ける。

- 対象：テストネットを除き、TVL の大きい順に上位 MAX_CHAINS チェーン。鍵の要る URL（${...} を含む）と追跡ありのものは除く。
- 確認：eth_chainId がそのチェーン ID と一致し、eth_blockNumber が返ること（1件ずつ、10秒で打ち切り）。
- 1チェーンにつき最大 MAX_PER_CHAIN 個の動く接続先を残す（速い順）。
- チェーン名：中継で使っている名前（arbitrum など）に合わせる。それ以外は chainlist の shortName を小文字にしたもの。
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
MAX_CHAINS = int(sys.argv[1]) if len(sys.argv) > 1 else 150
MAX_PER_CHAIN = 10   # 16:40 オーナー「RPC を増やせるなら増やして」：1 チェーン 4→10 の公開ノード
KNOWN = {1: "ethereum", 42161: "arbitrum", 8453: "base", 10: "optimism", 137: "polygon", 43114: "avalanche", 56: "bsc",
         100: "gnosis", 534352: "scroll", 324: "zksync", 146: "sonic", 42220: "celo", 59144: "linea", 5000: "mantle",
         1088: "metis", 1868: "soneium", 9745: "plasma", 57073: "ink", 250: "fantom", 130: "unichain", 80094: "berachain",
         999: "hyperevm", 747474: "katana", 480: "worldchain", 143: "monad", 4326: "megaeth", 1301: "unichain-sepolia"}


def probe(url, cid):
    t0 = time.monotonic()
    try:
        a = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []}, timeout=10).json()
        if int(a["result"], 16) != cid:
            return None
        b = requests.post(url, json={"jsonrpc": "2.0", "id": 2, "method": "eth_blockNumber", "params": []}, timeout=10).json()
        int(b["result"], 16)
        return round((time.monotonic() - t0) * 1000)
    except Exception:  # noqa: BLE001
        return None


def main():
    data = requests.get("https://chainlist.org/rpcs.json", timeout=60).json()
    chains = [c for c in data if not c.get("isTestnet") and "test" not in c.get("name", "").lower()
              and c.get("chainId") and c.get("rpc")]
    chains.sort(key=lambda c: -(c.get("tvl") or 0))
    chains = chains[:MAX_CHAINS]
    try:   # 12-22：点検（tools/relay_doctor.py）が外した公開ノードは、期限まで入れない（代わりに次に速いノードが入る）
        bad = {u for u, t in json.loads((ROOT / "config/rpc_bad.json").read_text()).items() if t > time.time()}
    except (OSError, ValueError):
        bad = set()
    jobs = []
    for c in chains:
        for r in c["rpc"]:
            url = r["url"] if isinstance(r, dict) else r
            track = r.get("tracking") if isinstance(r, dict) else None
            if url not in bad and url.startswith("https://") and "${" not in url and "{" not in url and track in (None, "none", "limited"):
                jobs.append((c["chainId"], url))
    with ThreadPoolExecutor(32) as ex:
        ms = list(ex.map(lambda j: probe(j[1], j[0]), jobs))
    ok = {}
    for (cid, url), m in zip(jobs, ms):
        if m is not None:
            ok.setdefault(cid, []).append((m, url))
    out = []
    for c in chains:
        eps = sorted(ok.get(c["chainId"], []))[:MAX_PER_CHAIN]
        if not eps:
            continue
        name = KNOWN.get(c["chainId"]) or (c.get("shortName") or c["name"]).lower().replace(" ", "-")
        out.append({"name": name, "chain_id": c["chainId"], "title": c["name"], "tvl": round(c.get("tvl") or 0),
                    "endpoints": [{"url": u, "ms": m} for m, u in eps]})
    (ROOT / "config/public_rpcs.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps({"chains_tried": len(chains), "endpoints_tried": len(jobs), "chains_ok": len(out),
                      "endpoints_ok": sum(len(c["endpoints"]) for c in out),
                      "sample": [c["name"] for c in out[:120]]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

"""エクスプローラーからの発見：検証済みの契約を名前で探し、貸付・DEX の「根」になる契約の番地を集める（ログをさかのぼれないチェーンの補い）。

使うのは Blockscout の公開 API（/api/v2/smart-contracts?q=）だけ。鍵が要るエクスプローラー（Etherscan 系）と、
ボット対策の確認ページを返すところは読まない（理由を残す）。読むだけ。出力は data/coverage/explorer_roots.json。

使い方：python coverage/explorer_scan.py [全体の秒]
"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

from common import UA, load, now, save

NAMES = ["Comptroller", "Unitroller", "LendingPool", "PoolConfigurator", "PoolAddressesProvider", "Comet", "Morpho", "EVault",
         "UniswapV2Factory", "UniswapV3Factory", "PancakeFactory", "AlgebraFactory", "PairFactory", "Liquidat"]


def one(c):
    key = c["key"]
    res = {"key": key, "checked_at": now(), "state": "no_explorer", "roots": []}
    for e in c.get("explorers") or []:
        base = (e.get("url") or "").rstrip("/")
        if not base.startswith("http"):
            continue
        try:
            r = requests.get(base + "/api/v2/smart-contracts", params={"q": NAMES[0]}, timeout=15, headers=UA)
        except Exception as ex:  # noqa: BLE001
            res["state"], res["reason"] = "unreachable", f"{base}: {type(ex).__name__}"
            continue
        ct = r.headers.get("content-type", "")
        if "json" not in ct:
            res["state"] = "not_readable"
            res["reason"] = f"{base}: " + ("ボット対策の確認ページ（通らない）" if "Just a moment" in r.text[:300] else
                                         f"Blockscout の API ではない（HTTP {r.status_code}。鍵の要る種類か別の作り）")
            continue
        res.update(state="read", explorer=base)
        seen = {}
        for q in NAMES:
            try:
                j = r.json() if q == NAMES[0] else requests.get(base + "/api/v2/smart-contracts", params={"q": q}, timeout=15, headers=UA).json()
            except Exception:  # noqa: BLE001
                continue
            for it in (j.get("items") or [])[:50]:
                a = it.get("address")
                a = (a.get("hash") if isinstance(a, dict) else a) or it.get("address_hash")
                nm = it.get("name") or (it.get("address") or {}).get("name") if isinstance(it.get("address"), dict) else it.get("name")
                if a:
                    seen.setdefault(a.lower(), {"address": a.lower(), "name": nm, "query": q})
            time.sleep(0.2)
        res["roots"] = list(seen.values())
        break
    return res


def main():
    chains, conn = load("chains.json", {}), load("conn.json", {})
    out = load("explorer_roots.json", {})
    budget = int(sys.argv[1]) if len(sys.argv) > 1 else 1800
    todo = [chains[k] for k, v in conn.items() if v.get("kind") == "evm" and v.get("state") == "rpc_ok" and k in chains]
    t0 = time.time()
    with ThreadPoolExecutor(24) as ex:
        futs = [ex.submit(one, c) for c in todo]
        for f in as_completed(futs):
            try:
                r = f.result()
                out[r["key"]] = r
            except Exception:  # noqa: BLE001
                pass
            if time.time() - t0 > budget:
                break
    save("explorer_roots.json", out)
    st = {}
    for r in out.values():
        st[r["state"]] = st.get(r["state"], 0) + 1
    print(st, "roots", sum(len(r["roots"]) for r in out.values()), "chains with roots", sum(1 for r in out.values() if r["roots"]))


if __name__ == "__main__":
    main()

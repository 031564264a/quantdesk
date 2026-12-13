#!/usr/bin/env python3
"""候補のチェーン（config/chains_candidates.txt の dRPC ネットワーク名）に eth_chainId と eth_blockNumber を問い合わせ、
応答したものを config/chains.json に書く。dRPC の URL は環境変数 DRPC_TEMPLATE（ネットワーク名の位置が {net}）から作る。
publicnode（https://<名前>-rpc.publicnode.com）も試し、使えれば記録する。鍵の値は出力しない。"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
TPL = os.environ.get("DRPC_TEMPLATE", "")


def ask(url):
    try:
        r = requests.post(url, json=[{"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []},
                                     {"jsonrpc": "2.0", "id": 2, "method": "eth_blockNumber", "params": []}], timeout=10)
        j = r.json()
        if isinstance(j, list):
            d = {x["id"]: x.get("result") for x in j}
            if d.get(1) and d.get(2):
                return int(d[1], 16), int(d[2], 16)
    except Exception:  # noqa: BLE001
        pass
    return None


def check(net):
    out = {"net": net}
    if TPL:
        a = ask(TPL.replace("{net}", net))
        if a:
            out.update(chain_id=a[0], head=a[1], drpc=True)
    b = ask(f"https://{net}-rpc.publicnode.com")
    if b:
        out.update(chain_id=out.get("chain_id", b[0]), head=out.get("head", b[1]), publicnode=True)
    return out


def main():
    nets = [w for line in (ROOT / "config/chains_candidates.txt").read_text().splitlines()
            if not line.startswith("#") for w in line.split()]
    nets = list(dict.fromkeys(nets))
    with ThreadPoolExecutor(16) as ex:
        res = list(ex.map(check, nets))
    ok, seen = [], set()
    for r in res:
        if "chain_id" in r and r["chain_id"] not in seen:  # 別名で同じチェーンは1つにする
            seen.add(r["chain_id"])
            ok.append(r)
    (ROOT / "config/chains.json").write_text(json.dumps(ok, indent=1))
    print(json.dumps({"candidates": len(nets), "verified": len(ok),
                      "missing": [r["net"] for r in res if "chain_id" not in r]}))
    if "--print" in sys.argv:
        print(json.dumps(ok))


if __name__ == "__main__":
    main()

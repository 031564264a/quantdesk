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


def one(url, method):
    r = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": []}, timeout=10)
    return int(r.json()["result"], 16)


LAST_ERR = {}


def ask(url, tag=None):
    """1件ずつ問い合わせる（dRPC の無料枠はバッチ要求を受け付けないことがある）。失敗の理由は鍵を伏せて残す。"""
    try:
        return one(url, "eth_chainId"), one(url, "eth_blockNumber")
    except Exception as e:  # noqa: BLE001
        if tag:
            msg = str(e)
            try:
                r = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []}, timeout=10)
                msg = f"HTTP {r.status_code}: {r.text[:200]}"
            except Exception:  # noqa: BLE001
                pass
            LAST_ERR[tag] = msg.replace(url, "<url>")
        return None


# publicnode の名前が dRPC と違うもの
PN_ALIAS = {"polygon": "polygon-bor", "avalanche": "avalanche-c-chain", "zksync": "zksync-era", "arbitrum": "arbitrum-one",
            "harmony-0": "harmony", "kaia": "kaia", "fantom": "fantom", "moonbeam": "moonbeam", "sei": "sei-evm"}


def check(net):
    out = {"net": net}
    if TPL:
        a = ask(TPL.replace("{net}", net), tag="drpc:" + net if net in ("arbitrum", "ethereum", "polygon") else None)
        if a:
            out.update(chain_id=a[0], head=a[1], drpc=True)
    pn = PN_ALIAS.get(net, net)
    b = ask(f"https://{pn}-rpc.publicnode.com")
    if b:
        out["pn_name"] = pn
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
                      "drpc_ok": sum(1 for r in ok if r.get("drpc")), "publicnode_ok": sum(1 for r in ok if r.get("publicnode")),
                      "drpc_errors_sample": LAST_ERR, "template_shape": TPL.split("?")[0].split("/")[2] if TPL else "",
                      "missing": [r["net"] for r in res if "chain_id" not in r]}))
    if "--print" in sys.argv:
        print(json.dumps(ok))


if __name__ == "__main__":
    main()

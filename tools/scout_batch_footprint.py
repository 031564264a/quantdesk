"""偵察役：何でも清算する相手の足あと（トークンの受け取り）から、まだ見ていない市場を見つける（12-23 scout-pc）。

なぜ：清算の印（topic）の一覧に無い市場は、印で探す道具（scout_batch_crashwin.py）に出てこない。多くのチェーンの小さい市場を
1 つの契約で清算する相手（0xa8fcef0f… など）は、うちの知らない市場も回っている。その契約へのトークンの Transfer を値下がりの日の時間だけ読み、
取引の受領書に出た（契約, 印）のうち、番地がノート・bots・requests に無いものを並べる。
読むだけ。tools/rpc_quick.py（公開ノード）を呼ぶ。読めなかった区間は数えて出す（0 件とは書かない）。
使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_footprint.py <始まり unix> <終わり unix> <契約,契約,…> --only avalanche,linea [--out x.json]
"""
import argparse
import collections
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scout_batch_crashwin import block_at, quick  # noqa: E402

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
# 送金・許可・両替・包みなど、どの取引にも出る印の先頭
NOISE = {"0xddf252ad", "0x8c5be1e5", "0xd78ad95f", "0x1c411e9a", "0xc42079f9", "0x19b47279", "0xe1fffcc4", "0x7fcf532c", "0x40e9cecb", "0xb3e27735"}


def known(root="."):
    s = set()
    for d in ("notes", "bots"):
        for r, _, fs in os.walk(os.path.join(root, d)):
            for f in fs:
                if f.endswith((".md", ".py", ".json", ".yaml", ".sol")):
                    with open(os.path.join(r, f), encoding="utf8", errors="ignore") as h:
                        s |= set(re.findall(r"0x[0-9a-f]{40}(?![0-9a-f])", h.read().lower()))
    return s


def one(a):
    chain, t0, t1, who = a
    h = quick(chain, [("eth_getBlockByNumber", ["latest", False])])[0].get("result")
    if not h:
        return chain, "先頭が読めない", {}, 0
    head, ht = int(h["number"], 16), int(h["timestamp"], 16)
    b0, b1 = block_at(chain, t0, head, ht), block_at(chain, t1, head, ht)
    if not b0 or not b1 or b1 <= b0:
        return chain, "昔のブロックが読めない", {}, 0
    step = max(1000, min(5000, (b1 - b0) // 40 + 1))
    seg = [(x, min(x + step - 1, b1)) for x in range(b0, b1, step)][:200]
    pad = ["0x" + "0" * 24 + w[2:] for w in who]
    tx, bad = {}, 0
    for i in range(0, len(seg), 20):
        for r in quick(chain, [("eth_getLogs", [{"topics": [TRANSFER, None, pad], "fromBlock": hex(x), "toBlock": hex(y)}]) for x, y in seg[i:i + 20]]):
            if not isinstance(r.get("result"), list) or r.get("unconfirmed_empty"):
                bad += 1
                continue
            for x in r["result"]:
                tx[x["transactionHash"]] = "0x" + x["topics"][2][26:]
    rc, hs = {}, list(tx)[:200]
    for i in range(0, len(hs), 25):
        for t, r in zip(hs[i:i + 25], quick(chain, [("eth_getTransactionReceipt", [t]) for t in hs[i:i + 25]])):
            if r.get("result"):
                rc[t] = [(x["address"].lower(), x["topics"][0] if x["topics"] else "-") for x in r["result"]["logs"]]
    return chain, f"{b0}-{b1} 区間 {len(seg)}・読めない {bad}・取引 {len(tx)}・受領書 {len(rc)}", rc, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("t0", type=int)
    ap.add_argument("t1", type=int)
    ap.add_argument("who")
    ap.add_argument("--only", required=True)
    ap.add_argument("--out")
    a = ap.parse_args()
    kn, res = known(), {}
    jobs = [(c, a.t0, a.t1, a.who.lower().split(",")) for c in a.only.split(",")]
    with ThreadPoolExecutor(5) as ex:
        for chain, msg, rc, _ in ex.map(one, jobs):
            print("==", chain, msg, flush=True)
            res[chain] = rc
            c, e = collections.Counter(), {}
            for t, ls in rc.items():
                for k in {(x, y) for x, y in ls if x not in kn and y[:10] not in NOISE}:
                    c[k] += 1
                    e.setdefault(k, t)
            for k, n in c.most_common(40):
                print("  ", n, k[0], k[1], e[k], flush=True)
    if a.out:
        with open(a.out, "w", encoding="utf8") as h:
            json.dump(res, h)


if __name__ == "__main__":
    main()

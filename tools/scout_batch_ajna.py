"""偵察役：Ajna の Kick から Take・BucketTake までの時間と取り手を、サーバーの eth_getLogs の答えから測る（12-22 scout-pc）。

読むだけ。RPC は呼ばない。入力は wiki の status/rpc_answers/<id>.json（calls の eth_getLogs の答え）。
署名（実際のログで確かめたもの）：Kick(address,uint256,uint256,uint256)＝0x9f9a32e7、BucketTake＝0xcb6905a5、
Take(address,uint256,uint256,uint256,bool)＝0x4591b2df。

使い方：PYTHONUTF8=1 python tools/scout_batch_ajna.py scout-20261222-2115-ajna-ethereum [id ...]
"""
import json
import subprocess
import sys
from collections import Counter, defaultdict

N = {"0x9f9a32e7": "kick", "0x4591b2df": "take", "0xcb6905a5": "bucket", "0x91a9dcdd": "settle"}
SEC = {"ethereum": 12, "base": 2, "arbitrum": 0.25, "optimism": 2, "polygon": 2}


def main():
    for i in sys.argv[1:]:
        p = subprocess.run(["git", "show", f"origin/wiki:status/rpc_answers/{i}.json"], capture_output=True)
        if p.returncode:
            print(i, "答えなし")
            continue
        d = json.loads(p.stdout)
        ch, logs, bad = d["chain"], [], 0
        for c in d.get("calls") or []:
            if c.get("method") != "eth_getLogs":
                continue
            if isinstance(c.get("result"), list):
                logs += c["result"]
            else:
                bad += 1
                print("  断り:", c.get("error"))
        ev = sorted(((int(l["blockNumber"], 16), int(l["logIndex"], 16), N.get(l["topics"][0][:10], "?"), l["address"].lower(),
                      "0x" + l["topics"][1][-40:], l["data"][2:], l["transactionHash"]) for l in logs), key=lambda x: x[:2])
        print(f"## {ch} {i}：ログ {len(ev)}（{dict(Counter(e[2] for e in ev))}）、断り {bad}、プール {len({e[3] for e in ev})}")
        kick, gaps = {}, defaultdict(list)
        for b, _, k, pool, who, data, tx in ev:
            w = [int(data[j:j + 64], 16) for j in range(0, len(data), 64)]
            if k == "kick":
                kick[(pool, who)] = b
                print(f"{b} kick   {pool[:10]} {who[:10]} debt {w[0] / 1e18:.6g} coll {w[1] / 1e18:.6g} bond {w[2] / 1e18:.6g} {tx}")
            elif k in ("take", "bucket"):
                a = w[1:] if k == "bucket" else w
                g = b - kick[(pool, who)] if (pool, who) in kick else None
                gaps[k].append(g)
                print(f"{b} {k:6} {pool[:10]} {who[:10]} quote {a[0] / 1e18:.6g} coll {a[1] / 1e18:.6g} "
                      f"kickから {g} ブロック（{'?' if g is None else round(g * SEC[ch] / 60)} 分） {tx}")
        for k, v in gaps.items():
            v = sorted(x for x in v if x is not None)
            if v:
                print(f"- {k}：{len(v)} 件、kick からの中央値 {v[len(v) // 2]} ブロック、最小 {v[0]}、最大 {v[-1]}")


if __name__ == "__main__":
    main()

"""偵察役：値下がりの日にだけ増えるイベントを、名前を知らないまま契約の番地から見つける（12-23 scout-pc）。

なぜ：tools/scout_batch_crashwin.py は清算のイベントの名前（印）を先に知っている必要があり、base・arbitrum・bsc・polygon は
公開ノードが番地なしのログを断って読めなかった。ここでは調査の表（llama_survey）の貸し借り・証拠金・オプションなどの契約の番地を絞りにして、
値下がりの日の時間と、同じ長さのふだんの時間の両方を読み、「値下がりの日だけに出た・何倍にも増えた」（契約, 印）を並べる。
読むだけ。tools/rpc_quick.py（公開ノード）を呼ぶ。読めなかった区間は数えて出す（0 件とは書かない）。
使い方（clone の根で。調査の表は git archive origin/wiki status/llama_survey を展開した場所か zip）:
  PYTHONUTF8=1 python tools/scout_batch_crashaddr.py <ans.zip> <チェーン> <値下がり t0> <t1> <ふだん t0> --out x.json [--step 5000] [--all]
    --all を付けないと、番地がノートに出てくる契約は落とす
"""
import argparse
import collections
import glob
import json
import os
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scout_batch_crashwin import block_at, quick  # noqa: E402

CATS = {"Lending", "CDP", "Derivatives", "Options", "NftFi", "NFT Lending", "Leveraged Farming", "Algo-Stables", "Synthetics", "Yield",
        "Yield Aggregator", "Uncollateralized Lending", "RWA Lending", "Options Vault", "Liquidity Manager", "Indexes", "Reserve Currency",
        "CDP Manager", "Farm", "Insurance", "Liquidity Automation", "Basis Trading", "Partially Algorithmic Stablecoin", "Decentralized Stablecoin",
        "Liquidity manager", "Dual-Token Stablecoin", "Perps Aggregator", "Trading App", "Payments", "Services", "Onchain Capital Allocator", None}
# 送金・許可・両替・預け入れなど、いつでも出る印
NOISE = {"0xddf252ad", "0x8c5be1e5", "0x1c411e9a", "0xd78ad95f", "0xc42079f9", "0x17307eab", "0xe1fffcc4", "0x7fcf532c", "0x4c209b5f"}


def notes_text():
    t = []
    for p in glob.glob("notes/**/*.md", recursive=True):
        t.append(open(p, encoding="utf-8", errors="ignore").read())
    return "\n".join(t).lower()


def addrs(z, chain, text, everything):
    out = {}
    for n in z.namelist():
        if not n.endswith(f"llama_survey/{chain}.json"):
            continue
        for p in json.loads(z.read(n))["protocols"]:
            for q in [p] + (p.get("parts") or []):
                if q.get("category", p.get("category")) not in CATS:
                    continue
                for a in (q.get("contracts_live") or []):
                    a = a.lower()
                    if everything or a not in text:
                        out.setdefault(a, f"{q.get('name')}|{q.get('category')}|{round(p.get('tvl_chain') or 0)}")
    return out


def window(chain, b0, b1, al, step, size):
    jobs = [(x, min(x + step - 1, b1), al[i:i + size]) for i in range(0, len(al), size) for x in range(b0, b1, step)]
    batches = [jobs[i:i + 8] for i in range(0, len(jobs), 8)]
    logs, bad = [], 0

    def go(bt):
        return quick(chain, [("eth_getLogs", [{"address": a, "fromBlock": hex(x), "toBlock": hex(y)}]) for x, y, a in bt])
    with ThreadPoolExecutor(4) as ex:
        for rs in ex.map(go, batches):
            for r in rs:
                if isinstance(r.get("result"), list):
                    logs += [(l["address"].lower(), (l["topics"] or ["0x"])[0], l["transactionHash"]) for l in r["result"]]
                else:
                    bad += 1
    return logs, len(jobs), bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("zip")
    ap.add_argument("chain")
    ap.add_argument("t0", type=int)
    ap.add_argument("t1", type=int)
    ap.add_argument("q0", type=int)
    ap.add_argument("--out", required=True)
    ap.add_argument("--step", type=int, default=5000)
    ap.add_argument("--size", type=int, default=60)
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    names = addrs(zipfile.ZipFile(a.zip), a.chain, "" if a.all else notes_text(), a.all)
    h = quick(a.chain, [("eth_getBlockByNumber", ["latest", False])])[0].get("result")
    head, ht = int(h["number"], 16), int(h["timestamp"], 16)
    bs = [block_at(a.chain, t, head, ht) for t in (a.t0, a.t1, a.q0, a.q0 + a.t1 - a.t0)]
    print(a.chain, "番地", len(names), "ブロック", bs, flush=True)
    al = sorted(names)
    crash, n1, b1 = window(a.chain, bs[0], bs[1], al, a.step, a.size)
    calm, n2, b2 = window(a.chain, bs[2], bs[3], al, a.step, a.size)
    print(f"値下がり {len(crash)} 件（区間 {n1}・読めない {b1}）、ふだん {len(calm)} 件（区間 {n2}・読めない {b2}）", flush=True)
    c1, c2 = collections.defaultdict(list), collections.Counter()
    for ad, t, tx in crash:
        c1[(ad, t)].append(tx)
    for ad, t, tx in calm:
        c2[(ad, t)] += 1
    rows = []
    for k, v in c1.items():
        if k[1][:10] in NOISE:
            continue
        if len(v) >= 3 * (c2[k] + 0.34):
            rows.append({"address": k[0], "topic": k[1], "crash": len(v), "calm": c2[k], "name": names[k[0]], "txs": sorted(set(v))[:3]})
    rows.sort(key=lambda r: (-r["crash"] / (r["calm"] + 1)))
    json.dump({"chain": a.chain, "blocks": bs, "unread": [b1, b2], "segs": [n1, n2], "rows": rows}, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for r in rows[:60]:
        print("|", r["address"], "|", r["topic"][:10], "|", r["crash"], "|", r["calm"], "|", r["name"], "|", r["txs"][0], "|")


if __name__ == "__main__":
    main()

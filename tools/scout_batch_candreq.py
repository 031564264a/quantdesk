"""偵察役：candcheck の「答え待ち」の組の取引を、流し見の当たりから拾ってチェーンごとの依頼にまとめる（12-20 scout-pc）。

読むだけ。RPC は呼ばない。

tools/scout_batch_candcheck.py の表で「答え待ち」（成功した受領書が 1 件以下）の (チェーン, 送り主, 呼び出し先) について、
wiki status/scout_tx_hits/*.jsonl（scan-* は除く）の当たりから純益の大きい順に 1 組 --per 件まで取引を拾い、
まだ requests/rpc/*.json に無いものを requests/rpc/<prefix>-<chain>.json（txs）に書く。
答えは tools/scout_batch_candcheck.py（同じ表）か tools/scout_batch_classify.py --id-prefix <prefix> で仕分ける。

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_candcheck.py --table hits.md --out cc.md
  PYTHONUTF8=1 python tools/scout_batch_candreq.py --table cc.md --prefix scout-20261220-1415-cand [--per 5] [--dry]
"""
import argparse
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scout_batch_hits as H  # noqa: E402
import scout_batch_requeue as R  # noqa: E402


def waiting_pairs(path):
    pairs = set()
    for line in open(path, encoding="utf-8"):
        if line.startswith("| 答え待ち"):
            c = [x.strip() for x in line.split("|")]
            pairs.add((c[2], c[3].lower(), c[4].lower()))
    return pairs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", required=True)
    ap.add_argument("--prefix", required=True)
    ap.add_argument("--per", type=int, default=5)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    pairs = waiting_pairs(a.table)
    known = H.requested_txs()
    got = collections.defaultdict(list)
    for h in R.load_hits():
        k = (h.get("chain"), str(h.get("from", "")).lower(), str(h.get("to", "")).lower())
        if k in pairs:
            got[k].append(h)
    by_chain = collections.defaultdict(list)
    for k, hs in got.items():
        hs.sort(key=lambda h: -(h.get("net_usd") or 0))
        for h in hs[: a.per]:
            tx = h["tx"].lower()
            if tx not in known:
                by_chain[k[0]].append(tx)
                known.add(tx)
    total = 0
    for chain, txs in sorted(by_chain.items()):
        rid = f"{a.prefix}-{chain}"
        total += len(txs)
        print(rid, len(txs))
        if not a.dry:
            with open(f"requests/rpc/{rid}.json", "w", encoding="utf-8") as f:
                json.dump({"id": rid, "by": "scout", "chain": chain,
                           "why": "流し見の深掘り候補（受領書が 1 件以下）の組の取引の受領書（tools/scout_batch_candreq.py）",
                           "txs": txs}, f, ensure_ascii=False, indent=1)
                f.write("\n")
    print(f"組 {len(pairs)}（当たりで見つかった組 {len(got)}）・依頼した取引 {total}・チェーン {len(by_chain)}")


if __name__ == "__main__":
    main()

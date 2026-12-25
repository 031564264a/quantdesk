"""偵察役：流し見の当たりの全部の日から「回数は少ないが、何日にもわたって残している」組を拾う（12-25 scout-fable-pc）。

読むだけ。RPC は呼ばない。
なぜ：scout_batch_hits.py は 24 時間の回数で選び、番地が表に 1 度でも載ると「台帳にあり」にして外す。
scout_batch_regular.py は 5 回以上・呼ぶ人 6 人以下。ここは (チェーン, 呼び出し先, 関数) で
3 回以上・ブロックの幅が 1 日以上・合計 50 ドル以上・ガス代が純益の 1 割未満（速さの取り合いでない目安）で、
番地が notes の「まとめの表（ledger/batch-*）以外」に 1 度も出てこないものだけを出す。
額はサーバーの流し見の値（受領書での確かめは別。片道の両替・自分のお金の引き出しが多く混ざる）。

使い方（clone の根で）：
  git archive --format=tar -o hits.tar origin/wiki status/scout_tx_hits ; tar -xf hits.tar -C <dir>
  PYTHONUTF8=1 python tools/scout_batch_quiet.py <dir>/status/scout_tx_hits [--out x.md] [--min-usd 50]
"""
import argparse, glob, io, json, os, statistics, collections

BLOCK_SEC = {"ethereum": 12, "bsc": 0.75, "base": 2, "optimism": 2, "arbitrum": 0.25, "polygon": 2, "gnosis": 5,
             "avalanche": 1.5, "sonic": 0.4, "monad": 0.4, "hyperevm": 1, "linea": 2, "mantle": 2, "celo": 1,
             "berachain": 2, "plasma": 1, "unichain": 1, "ink": 1, "zksync": 1, "scroll": 3, "blast": 2}


def notes_text(skip_batch):
    out = []
    for root in ("notes", "bots"):
        for d, _, fs in os.walk(root):
            for f in fs:
                if not f.endswith((".md", ".py", ".json", ".yaml", ".txt")):
                    continue
                if skip_batch and f.startswith("batch-"):
                    continue
                try:
                    out.append(io.open(os.path.join(d, f), encoding="utf8", errors="ignore").read().lower())
                except OSError:
                    pass
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--out", default="")
    ap.add_argument("--min-usd", type=float, default=50.0)
    ap.add_argument("--min-n", type=int, default=3)
    ap.add_argument("--top", type=int, default=80)
    a = ap.parse_args()
    g = collections.defaultdict(list)
    seen = set()
    total = 0
    for fn in sorted(glob.glob(os.path.join(a.dir, "2*.jsonl"))):
        for line in io.open(fn, encoding="utf8"):
            try:
                h = json.loads(line)
            except ValueError:
                continue
            tx = h.get("tx")
            if not tx or tx in seen or not h.get("to"):
                continue
            seen.add(tx)
            total += 1
            g[(h["chain"], h["to"].lower(), h.get("sel") or "")].append(
                (h.get("block") or 0, h.get("from", "").lower(), float(h.get("net_usd") or 0), float(h.get("gas_usd") or 0), tx))
    body = notes_text(True)
    rows = []
    for (chain, to, sel), v in g.items():
        if len(v) < a.min_n:
            continue
        net = sum(x[2] for x in v)
        gas = sum(x[3] for x in v)
        if net < a.min_usd or gas > 0.1 * net:
            continue
        blocks = [x[0] for x in v if x[0]]
        span_h = (max(blocks) - min(blocks)) * BLOCK_SEC.get(chain, 2) / 3600 if blocks else 0
        if span_h < 24:
            continue
        if to[:10] in body:
            continue
        senders = collections.Counter(x[1] for x in v)
        if any(s[:10] in body for s in senders):
            continue
        med = statistics.median(x[2] for x in v)
        if med > 5000:  # 大口の両替・振り込み
            continue
        rows.append((len(senders), chain, to, sel, len(v), round(span_h, 1), round(net, 2), round(med, 2), round(gas, 2),
                     max(v, key=lambda x: x[0])[4]))
    rows.sort(key=lambda r: (-r[0], -r[6]))
    lines = ["当たり %d 件（重なり除く）・%d 組のうち、条件に合い番地がノートの本文に無い組 %d。額はサーバーの流し見の値。" % (total, len(g), len(rows)), "",
             "| 呼ぶ人 | チェーン | 呼び出し先 | 関数 | 回数 | 幅(時間) | 合計(USD) | 中央値 | ガス | 新しい例 |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows[:a.top]:
        lines.append("| " + " | ".join(str(x) for x in r) + " |")
    txt = "\n".join(lines) + "\n"
    if a.out:
        io.open(a.out, "w", encoding="utf8").write(txt)
    print(txt[:200])
    print(len(rows))


if __name__ == "__main__":
    main()

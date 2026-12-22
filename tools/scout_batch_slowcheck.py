"""偵察役：scout_batch_slow.py の組を、届いている受領書の答え全部と突き合わせる（12-22 scout-pc）。

読むだけ。RPC は呼ばない。受領書の「輪が閉じて残った」（tools/scout_batch_loops.py の kind＝loop）だけを利益と数え、
残ったトークンが値段の要らないもの（classify の KNOWN）かも見る。受領書の無い組は「受領書なし」。

使い方：
  PYTHONUTF8=1 python tools/scout_batch_slow.py --out s.md --json s.json
  PYTHONUTF8=1 python tools/scout_batch_slowcheck.py --json s.json [--out x.md] [--request <prefix>]
--request：受領書が 3 件に満たない組の新しい取引を、チェーンごとの依頼（1 組 5 件まで）に書く。
"""
import argparse
import importlib.util
import json
import os
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--request", default="")
    ap.add_argument("--max-pairs", type=int, default=600)
    a = ap.parse_args()
    L, H = load("scout_batch_loops"), load("scout_batch_hits")
    rows = json.load(open(a.json, encoding="utf-8"))
    key = {(r["chain"], r["sender"], r["to"]): r for r in rows}
    got = defaultdict(dict)
    for ch, t in L.load("scout-"):
        k = (ch, (t.get("from") or "").lower(), (t.get("to") or "").lower())
        if k in key:
            got[k][t["tx"]] = t
    asked, req = H.requested_txs(), defaultdict(list)
    out = ["| チェーン | 送り主 | 呼び出し先 | 関数 | 1 日 $（中央値） | ガスの割合 | 日数・回数 | 受領書 | 種類 | 残ったもの（輪だけ・1 回の平均） | 例 |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    n = Counter()
    for i, r in enumerate(rows):
        k = (r["chain"], r["sender"], r["to"])
        ts = got.get(k, {})
        if len(ts) < 3 and i < a.max_pairs:
            req[r["chain"]] += [x for x in r["txs"] if x not in asked][:5]
        if not ts:
            n["受領書なし"] += 1
            continue
        c, net, ex, m = Counter(), Counter(), "", 0
        for t in ts.values():
            kd, nt = L.kind(t)
            c[kd] += 1
            if kd == "loop":
                m += 1
                ex = ex or t["tx"]
                for tok, v in nt.items():
                    net[tok] += v
        top = c.most_common(1)[0][0]
        n["過半 " + top] += 1
        r["kinds"], r["loop_share"] = dict(c), round(m / len(ts), 2)
        if m * 2 <= len(ts):
            continue
        s = []
        for tok, v in net.most_common(3):
            f = L.C.fmt_known(r["chain"], tok, v / m)
            s.append("%s %+.5g" % f if f else "%s %+.4g(生)" % (tok[:10], v / m))
        out.append(f"| {r['chain']} | {r['sender']} | {r['to']} | {r['sel']} | {r['per_day_median']} | {r['gas_share']:.2%} | "
                   f"{r['days']}・{r['n']} | {len(ts)} | {' '.join(f'{x}{y}' for x, y in c.most_common())} | {'・'.join(s)} | {ex} |")
    head = f"条件 (b)(c) の {len(rows)} 組：" + "、".join(f"{x} {y}" for x, y in n.most_common()) + f"。受領書の過半で輪が閉じた組 {len(out) - 2}。"
    text = head + "\n\n" + "\n".join(out) + "\n"
    if a.out:
        open(a.out, "w", encoding="utf-8", newline="\n").write(text)
    print(head if a.out else text)
    if a.request:
        for ch, tx in sorted(req.items()):
            tx = list(dict.fromkeys(tx))[:1000]
            if tx:
                i = f"{a.request}-{ch}"
                json.dump({"id": i, "by": "scout", "why": "速さを競わない条件 (b)(c) を満たす組の受領書", "chain": ch, "txs": tx},
                          open(f"requests/rpc/{i}.json", "w", encoding="utf-8"), indent=1)
                print(i, len(tx))


if __name__ == "__main__":
    main()

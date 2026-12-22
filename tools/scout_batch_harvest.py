"""偵察役：台帳（event_ledger）の harvest の呼び手が、受領書で「受け取り − ガス」がプラスかを一度に見る（12-22 scout-pc）。

読むだけ。RPC は呼ばない。notes/coverage_axes.md の「溜まった報酬の分配・harvest の呼び出し報酬」の軸。
台帳の top のうち kind が harvest の証拠の取引を status/rpc_answers の受領書と突き合わせ、送り主＋呼び出し先に残った
トークンを出す（値段の要らないものは記号で。ラップした native はガスと直接比べて「ガス差」を出す）。受領書の無い証拠は数えるだけ
（tools/scout_batch_gather.py が依頼する）。

使い方：PYTHONUTF8=1 python tools/scout_batch_harvest.py [--kind harvest] [--out x.md]
"""
import argparse
import json
import os
import subprocess
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scout_batch_classify as C  # noqa: E402
import scout_batch_payout as P  # noqa: E402

# そのチェーンのガスのお金を包んだもの（受け取りとガスを同じ単位で引ける）
NATIVE = {"base": "0x4200000000000000000000000000000000000006", "optimism": "0x4200000000000000000000000000000000000006",
          "arbitrum": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1", "ethereum": "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
          "bsc": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c", "linea": "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f",
          "avalanche": "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7", "gnosis": "0xe91d153e0b41518a2ce8dd3d7944fa863463a97d",
          "hyperevm": "0x5555555555555555555555555555555555555555", "sonic": "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38",
          "polygon": "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270", "fraxtal": "0xfc00000000000000000000000000000000000006"}


def judge(chain, txs):
    """→ (ガス差の合計 or None, 残ったトークンの Counter, 種類の Counter)"""
    kinds, tot, gas, nat = Counter(), Counter(), 0, NATIVE.get(chain)
    for t in txs:
        k, net = C.classify_tx(t)
        kinds[k] += 1
        gas += int(t.get("gas_cost_wei") or 0)
        for tok, v in net.items():
            tot[tok] += v
    return (tot.get(nat, 0) - gas if nat else None), tot, kinds, gas


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", default="harvest")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    led = json.loads(subprocess.run(["git", "show", "origin/wiki:status/event_ledger.json"], capture_output=True).stdout)
    want = {}
    for r in led["top"]:
        if r["kind"] == a.kind:
            for t in r["top"]:
                want.setdefault((r["chain"], t["tx"].lower()), []).append((r, t))
    have = {}
    for d in P.answers(""):
        for t in d.get("txs") or []:
            k = (d.get("chain"), (t.get("tx") or "").lower())
            if k in want and not t.get("error"):
                have[k] = t
    g, runs = defaultdict(list), defaultdict(float)
    for k, v in want.items():
        for r, t in v:
            key = (k[0], t["from"], t.get("to") or "")
            runs[key] += r["n_7d"] * t["n"] / max(1, sum(x["n"] for x in r["top"]))
        if k in have:
            g[(k[0], v[0][1]["from"], v[0][1].get("to") or "")].append(have[k])
    rows = []
    for key, txs in g.items():
        d, tot, kinds, gas = judge(key[0], txs)
        rows.append((key, len(txs), runs[key], d, tot, kinds, gas, txs[0]["tx"]))
    rows.sort(key=lambda r: -(r[3] / r[1] * r[2] if r[3] is not None else 0))
    L = ["証拠の取引 %d 件のうち受領書あり %d 件。送り主×呼び出し先 %d 組。" % (len(want), len(have), len(rows)), "",
         "| チェーン | 送り主 | 呼び出し先 | 7 日の回数（台帳の割合から） | 受領書 | 包んだ native − ガス（1 回） | 7 日の見積もり（native） | ほかに残ったもの | 種類 | 例の取引 |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for (ch, fr, to), n, run, d, tot, kinds, gas, tx in rows:
        nat = NATIVE.get(ch)
        other = "・".join(("%s %+.4g" % C.fmt_known(ch, t, v)) if C.fmt_known(ch, t, v) else "%s %+.3g(生)" % (t[:10], v)
                         for t, v in tot.most_common(4) if t != nat and v)
        L.append("| %s | %s | %s | %.0f | %d | %s | %s | %s | %s | %s |" % (
            ch, fr, to[:10], run, n, "%+.3g" % (d / n / 1e18) if d is not None else "?", "%+.3g" % (d / n / 1e18 * run) if d is not None else "?",
            other or "無し", "・".join("%s%d" % x for x in kinds.items()), tx))
    s = "\n".join(L) + "\n"
    if a.out:
        open(a.out, "w", encoding="utf-8", newline="\n").write(s)
    print(s if not a.out else L[0])


if __name__ == "__main__":
    main()

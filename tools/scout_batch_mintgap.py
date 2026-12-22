"""偵察役：受領書の答えから「発行・償還と市場の値段の差」の輪を集める（12-22 scout-pc）。

読むだけ。RPC は呼ばない。速さを競わない方法の候補（.claude/agents/earner.md の優先順 1 の「発行と償還の値段の差」）を探すため。
条件：成功・輪が閉じて相手の側に残るだけ（scout_batch_loops.kind＝loop）・0 番地の差し引きがゼロでない（＝どこかで発行か焼却がある）・
  残ったものに値段の要らないトークン（classify の KNOWN）がプラスである。
0 番地が減った＝発行（mint）、増えた＝焼却（burn・償還）。V2/V3 の LP の出し入れや rebasing の発行も入るので、発行・焼却したトークンを出す。

使い方：
  PYTHONUTF8=1 python tools/scout_batch_mintgap.py [--id-prefix scout-] [--out x.md]
"""
import argparse
import importlib.util
import os
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("L", os.path.join(HERE, "scout_batch_loops.py"))
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id-prefix", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    txs, g, led = L.load(a.id_prefix), defaultdict(list), L.ledger_text()
    for ch, t in txs:
        k, net = L.kind(t)
        zero = (t.get("erc20_net") or {}).get(L.ZERO) or {}
        z = {x: int(v) for x, v in zero.items() if int(v)}
        if k != "loop" or not z or not any(L.C.fmt_known(ch, x, v) and v > 0 for x, v in net.items()):
            continue
        g[(ch, t.get("to") or "")].append((t, net, z))
    rows = []
    for (ch, to), v in g.items():
        net, mint, burn = Counter(), Counter(), Counter()
        for t, n, z in v:
            net.update(n)
            for x, q in z.items():
                (mint if q < 0 else burn)[x] += 1
        rows.append((len(v), ch, to, len({t["from"] for t, _, _ in v}), net, mint, burn,
                     sum(int(t.get("gas_cost_wei") or 0) for t, _, _ in v) / 1e18, max(v, key=lambda x: x[0].get("block") or 0)[0]["tx"]))
    rows.sort(key=lambda r: -r[0])
    out = ["受領書 %d 件から、発行か焼却を含む閉じた輪 %d 件・契約 %d。" % (len(txs), sum(r[0] for r in rows), len(rows)), "",
           "| チェーン | 呼び出し先 | 送り主 | 件数 | 残った合計 | ガス(native) | 発行 | 焼却 | 台帳 | 例 |", "|---|---|---|---|---|---|---|---|---|---|"]
    for n, ch, to, s, net, mint, burn, gas, ex in rows:
        w = []
        for x, q in net.most_common(3):
            f = L.C.fmt_known(ch, x, q)
            w.append("%s %+.5g" % f if f else "%s %+.4g(生)" % (x[:10], q))
        out.append("| %s | %s | %d | %d | %s | %.3g | %s | %s | %s | %s |" % (
            ch, to, s, n, "・".join(w), gas, " ".join(x[:10] for x in list(mint)[:4]), " ".join(x[:10] for x in list(burn)[:4]),
            "あり" if to[:10].lower() in led else "", ex))
    text = "\n".join(out) + "\n"
    if a.out:
        open(a.out, "w", encoding="utf-8", newline="\n").write(text)
    print(out[0] if a.out else text)


if __name__ == "__main__":
    main()

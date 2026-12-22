"""偵察役：流し見の当たりから「速さを競わない方法」の条件のうち数字で見られるものを満たす組を選ぶ（12-22 scout-pc）。

読むだけ。RPC は呼ばない。

基準は .claude/agents/earner.md の「優先順」（12-22 オーナー指示）：
  (b) 同じ相手が 2 日以上・3 回以上取っている → ここで見る
  (c) 優先手数料などの支払いが利益の 1 割より小さい → ここでは「ガス代の全部 ÷（純益＋ガス代）」で見る（優先手数料より大きい値なので厳しめ。
      ただし契約の中でのビルダーへのチップは見えない）
  (a) 60 秒以上・5 ブロック以上残っていた → 当たりには無い。受領書とログで別に確かめる
hits.py は 1 時間ごとの回数と台帳の有無で選ぶが、ここは台帳にあっても出し（印を付ける）、1 日あたりの中央値で並べる。

net_usd の中央値で並べるのは、値段の付け違い・まれな 1 回で合計が大きくなる組を上に出さないため。

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_slow.py [--top 100] [--out x.md] [--json x.json]
"""
import argparse
import importlib.util
import json
import os
import statistics
import subprocess
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=100)
    ap.add_argument("--out", default="")
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    H = load("scout_batch_hits")
    pub, led, ver = H.load_public_entry(), H.ledger_text(a.out), H.verify_verdicts()
    names = [n for n in H.git("ls-tree", "-r", "--name-only", "origin/wiki", "status/scout_tx_hits").split()
             if "/scan-" not in n and n.endswith(".jsonl")]
    seen, g, callers, total = set(), defaultdict(list), defaultdict(set), 0
    for n in names:
        p = subprocess.Popen(["git", "show", "origin/wiki:" + n], stdout=subprocess.PIPE)
        for line in p.stdout:
            try:
                h = json.loads(line)
            except ValueError:
                continue
            k = (h.get("chain"), h.get("tx"))
            if not h.get("tx") or k in seen:
                continue
            seen.add(k)
            total += 1
            fr, to = (h.get("from") or "").lower(), (h.get("to") or "").lower()
            g[(h["chain"], fr, to)].append((h.get("t", 0), h.get("net_usd") or 0, h.get("gas_usd") or 0,
                                            h.get("sel") or "", h["tx"], h.get("block")))
            callers[(h["chain"], to)].add(fr)
        p.wait()
    rows, drop = [], defaultdict(int)
    for (c, fr, to), v in g.items():
        days = {t // 86400 for t, *_ in v}
        nets = [x[1] - x[2] for x in v]
        if len(v) < 3 or len(days) < 2:
            drop["2 日・3 回に足りない"] += 1
            continue
        if to in pub or len(callers[(c, to)]) >= 8:
            drop["公開の入口"] += 1
            continue
        med, gas = statistics.median(nets), sum(x[2] for x in v)
        tot = sum(x for x in nets if abs(x) < H.OUTLIER_USD)
        share = gas / (tot + gas) if tot + gas > 0 else 9
        if share >= 0.1:
            drop["ガス代が 1 割以上"] += 1
            continue
        if sum(1 for x in nets if x <= 0) > 0.2 * len(nets):
            drop["マイナスが 2 割超"] += 1
            continue
        span = max((max(x[0] for x in v) - min(x[0] for x in v)) / 86400, 1.0)
        perday = med * len(v) / span
        sels = defaultdict(int)
        for x in v:
            sels[x[3]] += 1
        rows.append(dict(chain=c, sender=fr, to=to, n=len(v), days=len(days), callers=len(callers[(c, to)]),
                         median=round(med, 4), total=round(tot, 2), per_day_median=round(perday, 2), gas_share=round(share, 4),
                         sel=max(sels, key=sels.get), verdict=ver.get(f"{c}-{fr[:10]}", ver.get(f"{c}-{fr[2:10]}", "")),
                         ledger=fr[:10] in led, last=max(x[0] for x in v),
                         txs=[x[4] for x in sorted(v, key=lambda x: -x[0])]))
    rows.sort(key=lambda r: -r["per_day_median"])
    out = [f"仕分けた当たり {total:,} 件・{len(g):,} 組。条件 (b)(c) を満たす組 {len(rows)}。落とした理由：" +
           "、".join(f"{k} {v:,}" for k, v in sorted(drop.items(), key=lambda x: -x[1])), "",
           "| チェーン | 送り主 | 呼び出し先 | 関数 | 回数 | 日数 | 呼ぶ人 | 1 回の中央値 $ | 1 日 $（中央値×回数） | ガスの割合 | u_earner_verify | 台帳 |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows[:a.top]:
        out.append(f"| {r['chain']} | {r['sender']} | {r['to']} | {r['sel']} | {r['n']} | {r['days']} | {r['callers']} | {r['median']} | "
                   f"{r['per_day_median']} | {r['gas_share']:.2%} | {r['verdict']} | {'あり' if r['ledger'] else ''} |")
    text = "\n".join(out) + "\n"
    if a.out:
        open(a.out, "w", encoding="utf-8", newline="\n").write(text)
    print(text if not a.out else out[0])
    if a.json:
        json.dump(rows, open(a.json, "w", encoding="utf-8"))


if __name__ == "__main__":
    main()

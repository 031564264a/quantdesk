"""偵察役：流し見の当たりを「呼び出し先 × 関数」でまとめ、何人もが呼んで毎回プラスになる公開の関数を並べる（2026-12-25 scout-fable-pc）。

tools/scout_batch_hits.py は「送り主 × 呼び出し先」で仕分け、8 人以上が呼ぶ先は「公開の入口」として閉じる。
そこに「だれでも呼べて、呼んだ人に報酬が出る関数」（清算でない keeper の仕事）が隠れていないかを見るための別の切り口。
読むだけ（wiki の status/scout_tx_hits と notes）。RPC は呼ばない。
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_pubsel.py [--min-senders 4] [--min-usd 50] [--min-hits 10] [--unseen-only] [--top 40] [--out notes/ledger/….md]
"""
import argparse
import json
import statistics
import subprocess
import time
from collections import defaultdict


def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout


def notes_addrs():
    """notes の earners・protocols・ledger・fb に出る番地の頭 10 文字（0x＋8 桁）の集合。"""
    out = set()
    txt = git("grep", "-ohIE", "0x[0-9a-fA-F]{8}", "--", "notes/earners", "notes/protocols", "notes/ledger", "notes/fb")
    for w in txt.split():
        out.add(w.lower())
    return out


def group(rows, min_senders, min_usd, min_hits=10, outlier=5000.0):
    g = defaultdict(list)
    for h in rows:
        g[(h.get("chain"), (h.get("to") or "").lower(), h.get("sel") or "-")].append(h)
    out = []
    for (chain, to, sel), hs in g.items():
        ok = [h for h in hs if abs(h.get("net_usd") or 0) <= outlier]
        senders = defaultdict(int)
        for h in ok:
            senders[(h.get("from") or "").lower()] += 1
        if len(senders) < min_senders or len(ok) < min_hits:
            continue
        pnls = [(h.get("net_usd") or 0) - (h.get("gas_usd") or 0) for h in ok]
        tot = sum(pnls)
        if tot < min_usd:
            continue
        days = len({time.strftime("%m-%d", time.gmtime(h.get("t", 0))) for h in ok})
        top_from, top_n = max(senders.items(), key=lambda kv: kv[1])
        ex = max(ok, key=lambda h: (h.get("net_usd") or 0))
        out.append(dict(chain=chain, to=to, sel=sel, n=len(ok), senders=len(senders), days=days, pnl=tot,
                        med=statistics.median(pnls), pos=sum(1 for p in pnls if p > 0) / len(pnls),
                        top_from=top_from, top_share=top_n / len(ok), tx=ex["tx"]))
    out.sort(key=lambda r: -r["pnl"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-senders", type=int, default=4)
    ap.add_argument("--min-usd", type=float, default=50.0)
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--min-hits", type=int, default=10)
    ap.add_argument("--unseen-only", action="store_true", help="呼び出し先の番地がノートに無い組だけを出す")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    names = [n for n in git("ls-tree", "-r", "--name-only", "origin/wiki", "status/scout_tx_hits").split()
             if "/scan-" not in n and n.endswith(".jsonl")]
    seen, rows = set(), []
    for n in names:
        for line in git("show", "origin/wiki:" + n).splitlines():
            try:
                h = json.loads(line)
            except Exception:
                continue
            k = (h.get("chain"), h.get("tx"))
            if not h.get("tx") or k in seen:
                continue
            seen.add(k)
            rows.append(h)
    known = notes_addrs()
    res = group(rows, a.min_senders, a.min_usd, a.min_hits)
    L = ["# 流し見の当たりを「呼び出し先 × 関数」でまとめた表（tools/scout_batch_pubsel.py、%s JST）" % time.strftime("%Y-%m-%d %H:%M"), "",
         "当たり %d 件、条件（送り主 %d 者以上・%d 件以上・合計 %.0f ドル以上）に合う組 %d。額はサーバーの流し見の値（受領書での確かめは別）。"
         % (len(rows), a.min_senders, a.min_hits, a.min_usd, len(res)),
         "ノート＝呼び出し先の番地が notes（earners・protocols・ledger・fb）に出ているか。", "",
         "| チェーン | 呼び出し先 | 関数 | 件数 | 送り主 | 日数 | 合計(USD) | 中央値 | プラスの率 | いちばん多い送り主の率 | ノート | 例の取引 |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    unseen = [r for r in res if r["to"][:10] not in known]
    for r in (unseen[:a.top] + ([] if a.unseen_only else [r for r in res if r["to"][:10] in known][:max(0, a.top - len(unseen))])):
        L.append("| %s | %s | %s | %d | %d | %d | %.2f | %.3f | %.2f | %.2f | %s | %s |" % (
            r["chain"], r["to"], r["sel"], r["n"], r["senders"], r["days"], r["pnl"], r["med"], r["pos"], r["top_share"],
            "あり" if r["to"][:10] in known else "無し", r["tx"]))
    txt = "\n".join(L) + "\n"
    if a.out:
        open(a.out, "w", encoding="utf-8", newline="\n").write(txt)
    print("当たり %d・合う組 %d・うち番地がノートに無い組 %d" % (len(rows), len(res), len(unseen)))
    for l in L[6:6 + 30]:
        print(l[:230])


if __name__ == "__main__":
    main()

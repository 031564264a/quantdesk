"""流し見の当たり（wiki の status/scout_tx_hits/*.jsonl）から「新顔」の送り主を拾う（読むだけ・RPC は呼ばない）。

なぜ（2026-12-25 scout-fable-pc）：この日に台帳から出た 2 者（PulseChain の写しの清算 0x2ab618d5…、Ethereum の Ring V2 の裁定 0x24ec07c0…）は、
  どちらも数日前に取引 0 本の新顔だった。新顔が稼ぎ始めた所は「開いたばかりの機会」か「まだ古株がいない場所」のことがある。
  ふだんの仕分け（scout_batch_hits.py）は呼び出し先が台帳にあれば候補から外すので、古い契約を新しい送り主が呼ぶ形は見えない。
やり方：全部の日の当たりを 1 回読み、(チェーン, 送り主) ごとに最初の時刻・回数・net・ガスを数える。
  最初の当たりが --new-hours（既定 72）時間以内で、そのチェーンの記録がそれより --min-history-hours（既定 48）時間以上前からある送り主だけを残す。
  大勢が呼ぶ入口（ルーター）への利用者の両替が上位を埋めるので、主な呼び出し先を呼ぶ送り主が --max-to-senders（既定 3）人以下の行だけ残す。
  net_usd は流し見の値（native の払いは見えない）なので、上位は tools/net_native.py で必ず引き直す。
使い方：PYTHONUTF8=1 python tools/scout_batch_newcomers.py [--new-hours 72] [--min-n 5] [--min-usd 5] [--top 40] [--seen 番地の頭 10 桁の一覧のファイル]
"""
import argparse
import collections
import json
import subprocess
import sys
import time


def files():
    out = subprocess.run(["git", "ls-tree", "--name-only", "origin/wiki", "status/scout_tx_hits/"], capture_output=True).stdout.decode().split()
    return [f for f in out if f.endswith(".jsonl")]


def summarize(lines, now, new_hours=72, min_history_hours=48, min_n=5, min_usd=5.0):
    """lines：当たりの dict の列。返り値：新顔の行（純益の大きい順）。"""
    first_chain = {}
    to_senders = collections.defaultdict(set)
    agg = {}
    seen_tx = set()
    for h in lines:
        tx, t = h.get("tx"), h.get("t") or 0
        if not tx or not t or tx in seen_tx:
            continue
        seen_tx.add(tx)
        ch, f = h.get("chain"), (h.get("from") or "").lower()
        if ch not in first_chain or t < first_chain[ch]:
            first_chain[ch] = t
        a = agg.setdefault((ch, f), {"first": t, "last": t, "n": 0, "net": 0.0, "gas": 0.0, "to": collections.Counter(), "tx": tx, "best": -1e18})
        a["first"], a["last"] = min(a["first"], t), max(a["last"], t)
        a["n"] += 1
        net = float(h.get("net_usd") or 0)
        a["net"] += net
        a["gas"] += float(h.get("gas_usd") or 0)
        a["to"][(h.get("to") or "").lower()] += 1
        to_senders[(ch, (h.get("to") or "").lower())].add(f)
        if net > a["best"]:
            a["best"], a["tx"] = net, tx
    rows = []
    for (ch, f), a in agg.items():
        if now - a["first"] > new_hours * 3600 or a["first"] - first_chain[ch] < min_history_hours * 3600:
            continue
        pure = a["net"] - a["gas"]
        if a["n"] < min_n or pure < min_usd:
            continue
        to, _ = a["to"].most_common(1)[0]
        rows.append({"chain": ch, "from": f, "to": to, "n_to": len(a["to"]), "to_senders": len(to_senders[(ch, to)]), "n": a["n"], "first": a["first"], "last": a["last"], "net": round(a["net"], 2), "gas": round(a["gas"], 2), "pure": round(pure, 2), "tx": a["tx"]})
    rows.sort(key=lambda r: -r["pure"])
    return rows


def read_all():
    for f in files():
        p = subprocess.Popen(["git", "show", "origin/wiki:" + f], stdout=subprocess.PIPE)
        for ln in p.stdout:
            try:
                yield json.loads(ln)
            except ValueError:
                continue
        p.wait()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--new-hours", type=float, default=72)
    ap.add_argument("--min-history-hours", type=float, default=48)
    ap.add_argument("--min-n", type=int, default=5)
    ap.add_argument("--min-usd", type=float, default=5.0)
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--seen", default="")
    ap.add_argument("--max-to-senders", type=int, default=3, help="主な呼び出し先を呼ぶ送り主がこの数以下の行だけ（大勢が呼ぶ入口＝利用者の両替を外す）。0 で絞らない")
    a = ap.parse_args()
    seen = set(open(a.seen, encoding="utf-8").read().split()) if a.seen else set()
    rows = summarize(read_all(), time.time(), a.new_hours, a.min_history_hours, a.min_n, a.min_usd)
    if a.max_to_senders:
        rows = [r for r in rows if r["to_senders"] <= a.max_to_senders]
    print(f"新顔の送り主 {len(rows)}（呼び出し先の送り主 {a.max_to_senders or '制限なし'} 人以下・最初の当たりが {a.new_hours:g} 時間以内・{a.min_n} 回以上・流し見の純益 {a.min_usd:g} ドル以上）")
    print("| チェーン | 送り主 | 主な呼び出し先(種類) | 回数 | 最初 | 流し見の純益(USD) | ノートに番地 | 例の取引 |")
    print("|---|---|---|---|---|---|---|---|")
    for r in rows[: a.top]:
        mark = ("送り主" if r["from"][:10] in seen else "") + ("・宛先" if r["to"][:10] in seen else "") if seen else "-"
        print(f"| {r['chain']} | {r['from']} | {r['to']}({r['n_to']}・{r['to_senders']} 人) | {r['n']} | {time.strftime('%m-%d %H:%M', time.localtime(r['first']))} | {r['pure']} | {mark or '無し'} | {r['tx']} |")


if __name__ == "__main__":
    sys.exit(main())

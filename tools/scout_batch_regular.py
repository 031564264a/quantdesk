"""偵察役：流し見の当たりから「間をあけて繰り返し取っている」組を選ぶ（12-22 scout-pc）。

読むだけ。RPC は呼ばない。速さを競わない・時間で始まる処理（keeper・エポックの締め・定期の分配）の候補を探すため。
条件：同じ (チェーン, 呼び出し先, 関数) で 5 回以上・2 日以上、間の中央値が 20 分以上、1 回の純益（サーバーの値）の中央値が 0.2 ドル以上、
呼び出し先を呼ぶ人が 6 人以下。届いている受領書で「両側の売買・払うだけ」が過半の組は落とす（在庫の売買）。
時間は当たりの t でなくブロックの番号で測る（past の行の t は読んだ時刻で、取引の時刻ではない）。

使い方：PYTHONUTF8=1 python tools/scout_batch_regular.py [--out x.md] [--request <prefix>]
--request：受領書が 3 件に満たない組の新しい取引を、チェーンごとの依頼（1 組 3 件まで）に書く。
"""
import argparse
import glob
import json
import os
import statistics
import subprocess
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scout_batch_classify as C  # noqa: E402
import scout_batch_payout as P  # noqa: E402

MIN_N, MIN_DAYS, MIN_GAP, MIN_USD, MAX_FROM = 5, 2, 1200, 0.2, 6


def hits():
    names = subprocess.run(["git", "ls-tree", "--name-only", "origin/wiki", "status/scout_tx_hits/"],
                           capture_output=True, text=True).stdout.split()
    for n in names:
        if os.path.basename(n).startswith("scan-"):
            continue
        for ln in C.git_show(n).decode("utf-8").splitlines():
            d = json.loads(ln)
            if d.get("tx") and d.get("to"):
                yield d


def block_seconds(rows):
    """チェーンごとの 1 ブロックの秒数（past でない当たりの t とブロックの傾き）。"""
    rows = sorted(rows)
    if len(rows) < 50:
        return None
    a, b = rows[len(rows) // 20], rows[-(len(rows) // 20) - 1]
    return (b[1] - a[1]) / (b[0] - a[0]) if b[0] > a[0] and b[1] > a[1] else None


def pick(rows, sec):
    """1 組の当たり → (間の中央値(秒), 純益の中央値) か None。"""
    if len(rows) < MIN_N:
        return None
    t = sorted(d["block"] * sec for d in rows)
    gaps = [b - a for a, b in zip(t, t[1:]) if b - a > 60]
    if len(gaps) < MIN_N - 1 or t[-1] - t[0] < MIN_DAYS * 86400:
        return None
    m = statistics.median(gaps)
    usd = statistics.median((d.get("net_low_usd", d["net_usd"]) or 0) - (d.get("gas_usd") or 0) for d in rows)
    return (m, usd) if m >= MIN_GAP and usd >= MIN_USD else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    ap.add_argument("--request", default="")
    a = ap.parse_args()
    g, who, tb = defaultdict(dict), defaultdict(set), defaultdict(list)
    for d in hits():
        who[(d["chain"], d["to"])].add(d["from"])
        g[(d["chain"], d["to"], d.get("sel"))][d["tx"]] = d
        if not d.get("past"):
            tb[d["chain"]].append((d["block"], d["t"]))
    sec = {c: block_seconds(v) for c, v in tb.items()}
    R = {}
    for k, v in g.items():
        if not sec.get(k[0]) or len(who[k[:2]]) > MAX_FROM or k[1][:10] in C.PUBLIC_ENTRY:
            continue
        r = pick(list(v.values()), sec[k[0]])
        if r:
            R[k] = r
    want = {h: k for k in R for h in g[k]}
    kinds = defaultdict(Counter)
    for d in P.answers(""):
        for t in d.get("txs") or []:
            if t.get("tx") in want and not t.get("error"):
                kinds[want[t["tx"]]][C.classify_tx(t)[0]] += 1
    keep = [k for k in R if kinds[k]["swap"] + kinds[k]["pay"] <= kinds[k]["gain"] + kinds[k]["loop_pos"]]
    keep.sort(key=lambda k: -R[k][1] * 86400 / R[k][0])
    L = ["当たり %d 組のうち、間をあけて繰り返す組 %d、受領書で在庫の売買と分かって落とした %d、残り %d。額はサーバーの流し見の値。" % (
        len(g), len(R), len(R) - len(keep), len(keep)), "",
        "| チェーン | 呼び出し先 | 関数 | 回数 | 間(時間) | 1 回(USD) | 送り主 | 受領書の種類 | 例の取引 |", "|---|---|---|---|---|---|---|---|---|"]
    for k in keep:
        L.append("| %s | %s | %s | %d | %.1f | %.2f | %d | %s | %s |" % (
            k[0], k[1], k[2], len(g[k]), R[k][0] / 3600, R[k][1], len(who[k[:2]]),
            "・".join("%s%d" % x for x in kinds[k].items()) or "無し", max(g[k].values(), key=lambda d: d["block"])["tx"]))
    if a.request:
        done = " ".join(open(p, encoding="utf-8").read() for p in glob.glob("requests/rpc/*.json"))
        req = defaultdict(list)
        for k in keep:
            if sum(kinds[k].values()) < 3:
                new = [d["tx"] for d in sorted(g[k].values(), key=lambda d: -d["block"]) if d["tx"] not in done]
                req[k[0]] += new[:3]
        for ch, v in req.items():
            if v:
                i = "%s-%s" % (a.request, ch)
                json.dump({"id": i, "by": "scout", "why": "流し見の当たりのうち、間をあけて繰り返し取っている組の受領書", "chain": ch, "txs": v[:3000]},
                          open("requests/rpc/%s.json" % i, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        L.append("\n依頼した取引 %d 件。" % sum(len(v) for v in req.values()))
    s = "\n".join(L) + "\n"
    if a.out:
        open(a.out, "w", encoding="utf-8", newline="\n").write(s)
    print(L[0] if a.out else s)


if __name__ == "__main__":
    main()

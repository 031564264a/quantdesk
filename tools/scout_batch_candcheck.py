"""偵察役：流し見の「深掘り候補」の組を、届いている受領書の答えで送り主ごとに確かめ直す（12-19 scout-pc）。

読むだけ。RPC は呼ばない。

なぜ：tools/scout_batch_hits.py の「深掘り候補」はサーバーの流し見の net_usd（値段付き）で決めている。
受領書（wiki status/rpc_answers/*.json の txs）を見ると、増えたトークンと減ったトークンの両方がある
「両側の売買」（自己資金の売り買い）で、値段の付け方の差が純益に見えているだけのことが多い。
ここでは hits の表の「深掘り候補」の行を (チェーン, 送り主) で全部の答えと突き合わせ、
tools/scout_batch_classify.py の classify_tx の種類を数えて判定する。

判定（成功した受領書の数で）:
  まねない（両側の売買） : 成功 2 件以上で swap・pay・flat が過半（1 取引で取り消せる形でない＝自己資金）
  深掘り候補（受け取り） : 成功 2 件以上で gain・loop_pos が過半
  答え待ち               : 成功 1 件以下

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_hits.py --top 100 --out hits.md
  PYTHONUTF8=1 python tools/scout_batch_candcheck.py --table hits.md --out notes/ledger/batch-....md
"""
import argparse
import collections
import io
import json
import os
import subprocess
import sys
import tarfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scout_batch_classify as C  # noqa: E402


def read_rows(path):
    rows = []
    for line in open(path, encoding="utf-8"):
        if line.startswith("| 深掘り候補"):
            c = [x.strip() for x in line.split("|")]
            rows.append({"chain": c[2], "from": c[3].lower(), "to": c[4].lower(), "n": c[5], "net": c[9]})
    return rows


def answers_by_sender(want):
    raw = subprocess.run(["git", "archive", "origin/wiki", "status/rpc_answers"], capture_output=True).stdout
    found = collections.defaultdict(dict)
    for m in tarfile.open(fileobj=io.BytesIO(raw)).getmembers():
        if not m.name.endswith(".json") or m.name.endswith("index.json"):
            continue
        try:
            d = json.load(tarfile.open(fileobj=io.BytesIO(raw)).extractfile(m.name))
        except Exception:
            continue
        for t in d.get("txs") or []:
            if not isinstance(t, dict) or t.get("error"):
                continue
            k = (t.get("chain") or d.get("chain"), (t.get("from") or "").lower())
            if k in want:
                found[k][t.get("tx") or t.get("hash")] = t
    return found


def judge(kinds):
    ok = sum(v for k, v in kinds.items() if k != "fail")
    if ok < 2:
        return "答え待ち"
    if kinds.get("gain", 0) + kinds.get("loop_pos", 0) > ok / 2:
        return "深掘り候補（受け取り）"
    return "まねない（両側の売買）"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", required=True)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    rows = read_rows(a.table)
    found = answers_by_sender({(r["chain"], r["from"]) for r in rows})
    out = ["| 判定 | チェーン | 送り主 | 呼び出し先 | 流し見の回数 | 流し見の純益(USD・読んだ数字) | 受領書の数 | 種類 | 受領書の例 |",
           "|---|---|---|---|---|---|---|---|---|"]
    tally = collections.Counter()
    for r in rows:
        txs = found.get((r["chain"], r["from"]), {})
        kinds = collections.Counter()
        for t in txs.values():
            try:
                kinds[C.classify_tx(t)[0]] += 1
            except Exception:
                kinds["unreadable"] += 1
        v = judge(kinds)
        tally[v] += 1
        ex = next(iter(txs), "")
        out.append("| %s | %s | %s | %s | %s | %s | %d | %s | %s |" % (
            v, r["chain"], r["from"], r["to"], r["n"], r["net"], len(txs),
            "・".join("%s %d" % kv for kv in kinds.most_common()) or "-", ex))
    head = "判定ごとの組数：" + "、".join("%s %d" % kv for kv in tally.most_common())
    text = head + "\n\n" + "\n".join(out) + "\n"
    if a.out:
        open(a.out, "w", encoding="utf-8").write(text)
    print(head)


if __name__ == "__main__":
    main()

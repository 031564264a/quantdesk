"""偵察役：llama_survey で「no_logs・no_candidate・rpc_error」のまま、名前も番地もノートに出てこないプロトコルを数百件まとめて見る（12-23 scout-pc）。

なぜ：調査の表は 2,000 ブロックしか読まない。日に数件の報酬（USDN の清算など）は no_logs に見える（notes/coverage_axes.md）。
やり方：
  1) fresh   ：名前・番地がノートに無い行を集め、チェーンごとの番地の一覧を作る（RPC なし）
  2) quiet   ：直近の短い窓でログの多い番地（＝ふつうの利用者の多い契約・トークン）を落とす（tools/rpc_quick.py、公開ノード）
  3) request ：静かな番地だけを数週間ぶん読む依頼を requests/rpc に書く（1 本 30 区間まで。サーバーが読む）
  4) read    ：答えを (契約, イベントの印) ごとに数え、取引の一覧を出す
使い方（clone の根で。調査の表は git archive origin/wiki status/llama_survey を展開した場所）:
  PYTHONUTF8=1 python tools/scout_batch_nologs.py fresh <展開先/status/llama_survey> fresh.json
  PYTHONUTF8=1 python tools/scout_batch_nologs.py quiet fresh.json quiet.json ethereum base ...
  PYTHONUTF8=1 python tools/scout_batch_nologs.py request quiet.json scout-<時刻>-nologs --days 21
  PYTHONUTF8=1 python tools/scout_batch_nologs.py read fresh.json 答え.json...
"""
import collections
import glob
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKIP = {"Dexs", "Bridge", "Cross Chain Bridge", "Launchpad", "Gaming", "NFT Marketplace", "Payments", "RWA", "Services", "AI Agents",
        "DEX Aggregator", "CEX", "Chain", "OTC Marketplace", "Risk Curators", "Prediction Market", "Privacy", "Gambling", "Lottery", "Luck Games"}
STEP = 5000
# ノートで測った 1 ブロックの秒数が無いチェーンは、quiet が 2 つのブロックの時刻から測る


def quick(chain, calls):
    p = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", "-"],
                       input=json.dumps({"calls": [{"method": m, "params": a} for m, a in calls]}).encode(),
                       capture_output=True, env=dict(os.environ, PYTHONUTF8="1"))
    try:
        r = json.loads(p.stdout)["calls"]
    except Exception:  # noqa: BLE001
        r = []
    return [c.get("result") for c in r] + [None] * (len(calls) - len(r))


def fresh(src, out):
    txt = "".join(open(f, encoding="utf-8", errors="replace").read().lower() for f in glob.glob("notes/**/*.md", recursive=True))
    seen = set(re.findall(r"0x[0-9a-f]{8}", txt))  # 番地は集合で引く（12-23 21:15：全文の検索だと 1 分で終わらなかった）
    words, hit = set(re.findall(r"[a-z0-9]+", txt)), {}

    def said(s):  # 名前がノートに出るか。語が 1 つでも無ければ全文を探さない
        if s not in hit:
            hit[s] = all(w in words for w in re.findall(r"[a-z0-9]+", s)) and s in txt
        return hit[s]

    rows = []
    for f in glob.glob(src + "/*.json"):
        d = json.load(open(f, encoding="utf-8"))
        for p in d.get("protocols") or []:
            for q in p.get("parts") or [p]:
                live = [a.lower() for a in q.get("contracts_live") or []]
                name, slug = (q.get("name") or "").lower(), q.get("slug") or "#"
                if not live or q.get("category") in SKIP or any(a[:10] in seen for a in live) or said(name) or said(slug):
                    continue
                rows.append({"chain": d.get("relay_chain") or d.get("chain"), "name": q.get("name"), "cat": q.get("category"),
                             "tvl": p.get("tvl_chain") or 0, "reason": q.get("reason"), "addrs": live})
    rows.sort(key=lambda r: -r["tvl"])
    json.dump(rows, open(out, "w", encoding="utf-8"), ensure_ascii=False)
    print(len(rows), "行", collections.Counter(r["chain"] for r in rows).most_common(25))


def quiet(src, out, chains):
    rows, res = json.load(open(src, encoding="utf-8")), {}
    if os.path.exists(out):
        res = json.load(open(out, encoding="utf-8"))
    for ch in chains:
        addrs = sorted({a for r in rows if r["chain"] == ch for a in r["addrs"]})
        head = quick(ch, [("eth_blockNumber", [])])[0]
        if not head or not addrs:
            print(ch, "読めない", len(addrs))
            continue
        head = int(head, 16) - 20
        a, b = quick(ch, [("eth_getBlockByNumber", [hex(head), False]), ("eth_getBlockByNumber", [hex(head - 5000), False])])
        sec = (int(a["timestamp"], 16) - int(b["timestamp"], 16)) / 5000 if a and b else None
        groups = [addrs[i:i + 25] for i in range(0, len(addrs), 25)]
        w = min(1000, max(50, int(1800 / sec))) if sec else 500
        n, bad = collections.Counter(), []
        got = []
        for i in range(0, len(groups), 20):
            got += quick(ch, [("eth_getLogs", [{"address": g, "fromBlock": hex(head - w), "toBlock": hex(head)}]) for g in groups[i:i + 20]])
        for g, r in zip(groups, got):
            if not isinstance(r, list):
                bad += g
                continue
            for x in r:
                n[x["address"].lower()] += 1
        ok = [x for x in addrs if n[x] <= 3 and x not in bad]
        res[ch] = {"head": head, "sec": sec, "window": w, "quiet": ok, "noisy": len([x for x in addrs if n[x] > 3]), "unread": len(bad)}
        print(ch, "番地", len(addrs), "静か", len(ok), "多い", res[ch]["noisy"], "読めない", len(bad), "秒", sec)
        json.dump(res, open(out, "w", encoding="utf-8"))


def request(src, prefix, days):
    for ch, d in json.load(open(src, encoding="utf-8")).items():
        if not d["quiet"] or not d["sec"]:
            continue
        need = min(120, int(days * 86400 / d["sec"] / STEP) + 1)
        for k in range(0, need, 30):
            calls = [{"method": "eth_getLogs", "params": [{"address": d["quiet"], "fromBlock": hex(d["head"] - (i + 1) * STEP + 1), "toBlock": hex(d["head"] - i * STEP)}]}
                     for i in range(k, min(k + 30, need))]
            rid = f"{prefix}-{ch}-{k // 30 + 1}"
            json.dump({"id": rid, "by": "scout", "why": "調査の表で no_logs のプロトコルの、日に数件のイベントを数える", "chain": ch, "calls": calls},
                      open(f"requests/rpc/{rid}.json", "w", encoding="utf-8"), ensure_ascii=False)
            print(rid, len(d["quiet"]), "番地", len(calls), "区間")


def read(src, files):
    who = {(r["chain"], a): r for r in json.load(open(src, encoding="utf-8")) for a in r["addrs"]}
    for f in files:
        d = json.load(open(f, encoding="utf-8"))
        ev, bad = collections.defaultdict(list), 0
        for c in d.get("calls") or []:
            if not isinstance(c.get("result"), list):
                bad += 1
                continue
            for x in c["result"]:
                ev[x["address"].lower(), (x["topics"] or ["-"])[0]].append(x["transactionHash"])
        print("#", d.get("chain"), "区間", len(d.get("calls") or []), "読めない", bad, "組", len(ev))
        for (a, t), v in sorted(ev.items(), key=lambda kv: -len(set(kv[1]))):
            r = who.get((d.get("chain"), a), {})
            print("|", r.get("name"), "|", r.get("cat"), "|", int(r.get("tvl") or 0), "|", a, "|", t, "|", len(set(v)), "|", v[-1], "|")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "fresh":
        fresh(a[1], a[2])
    elif a[0] == "quiet":
        quiet(a[1], a[2], a[3:])
    elif a[0] == "request":
        request(a[1], a[2], float(a[a.index("--days") + 1]) if "--days" in a else 21)
    else:
        read(a[1], a[2:])

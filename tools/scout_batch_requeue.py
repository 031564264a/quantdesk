"""偵察役：答え待ちのまとめ依頼を、小さく・候補だけに組み直す（12-19 scout-pc）。

読むだけ。RPC は呼ばない。

なぜ：サーバーの答え係（tools/rpc_requests.py）は 1 回 780 秒で、時間切れの依頼は「済み」にせず次の回に
頭から読み直し、そこで列を止める（break）。Ethereum は 780 秒で約 1,700 取引しか読めなかった
（scout-20261219-1245-gather-ethereum-2：3,000 件のうち 1,269 件が budget_exhausted）ので、3,000 件の依頼は
何回やっても終わらず、後ろの依頼が全部待ちになる（12-19 13:28 の index.json：pending 142・calls_left 36,493）。

やること：
  1. wiki の index.json の pending のうち、偵察役のまとめ依頼（id が scout- で始まり gather か retry を含む、txs だけ）を集める。
  2. その取引のうち、どの答えでも成功していないものだけを残す。
  3. 流し見の当たり（status/scout_tx_hits）で (チェーン, 送り主, 呼び出し先) の判定が「深掘り候補」の組の取引だけにし、
     1 組 PER_PAIR 件まで（純益の大きい順）。当たりに無い取引（台帳・名簿・ノートの証拠から集めたもの）はそのまま残す。
  4. 古い依頼のファイルを消し、1 依頼 CHUNK 件までの新しい依頼を書く。遅いチェーン（SLOW）は id に zz を入れて
     並びの最後にする（答え係は id の順に読む）。

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_requeue.py --prefix scout-20261219-1400-rq [--dry]
"""
import argparse
import importlib.util
import json
import os
import subprocess
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
CHUNK = 300        # 1 依頼の取引の数（Ethereum で約 140 秒）
PER_PAIR = 6       # 候補の 1 組から受領書を読む数
SLOW = ("ethereum",)
OUTLIER_USD = 10000.0
MANY_CALLERS = 8


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8").stdout


def _mod(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def load_hits():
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
    return rows


def candidate_txs(rows, pub, led):
    """当たりの取引 → 判定。返り値：(候補の組から選んだ取引の集合, 当たりにある取引の集合, 候補の組の数)。"""
    g = defaultdict(list)
    callers = defaultdict(lambda: defaultdict(int))
    for h in rows:
        fr, to = (h.get("from") or "").lower(), (h.get("to") or "").lower()
        g[(h["chain"], fr, to)].append(h)
        callers[(h["chain"], to)][fr] += 1
    auto_pub = {k for k, v in callers.items() if (len(v) >= 5 and max(v.values()) <= 2) or len(v) >= MANY_CALLERS}
    keep, known, npairs = set(), set(), 0
    for (chain, fr, to), hs in g.items():
        for h in hs:
            known.add((chain, h["tx"]))
        ok = [h for h in hs if abs(h.get("net_usd") or 0) <= OUTLIER_USD]
        pnl = sum((h.get("net_usd") or 0) - (h.get("gas_usd") or 0) for h in ok)
        neg = sum(1 for h in ok if (h.get("net_usd") or 0) - (h.get("gas_usd") or 0) <= 0)
        ts = [h.get("t", 0) for h in hs]
        if fr[:10] in led or to[:10] in pub or (chain, to) in auto_pub:
            continue
        if len(ok) >= 3 and (max(ts) - min(ts)) / 3600.0 >= 2 and pnl > 1.0 and neg <= 0.2 * len(ok):
            npairs += 1
            for h in sorted(ok, key=lambda h: -(h.get("net_usd") or 0))[:PER_PAIR]:
                keep.add((chain, h["tx"]))
    return keep, known, npairs


def plan(pending_reqs, ok_txs, keep, known):
    """pending_reqs: [(id, chain, [tx…])]。返り値：チェーン → 残す取引（順番は依頼の順・重なり無し）と、落とした数の内訳。"""
    out = defaultdict(list)
    seen = set()
    drop = defaultdict(int)
    for _rid, chain, txs in pending_reqs:
        for t in txs:
            k = (chain, t)
            if k in seen:
                continue
            seen.add(k)
            if k in ok_txs:
                drop["answered"] += 1
            elif k in known and k not in keep:
                drop["not_candidate"] += 1
            else:
                out[chain].append(t)
    return out, drop


def chunks(prefix, by_chain):
    reqs = []
    for chain in sorted(by_chain):
        txs = by_chain[chain]
        for i in range(0, len(txs), CHUNK):
            rid = "%s-%s%s-%02d" % (prefix, "zz-" if chain in SLOW else "", chain, i // CHUNK + 1)
            reqs.append({"id": rid, "by": "scout", "chain": chain, "txs": txs[i:i + CHUNK],
                         "why": "答え待ちのまとめ依頼の組み直し（深掘り候補の組と、台帳・名簿から集めた取引だけ。1 依頼 %d 件まで）" % CHUNK})
    return reqs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", required=True)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()

    pending = set(json.loads(git("show", "origin/wiki:status/rpc_answers/index.json")).get("pending") or [])
    names = [n for n in git("ls-tree", "--name-only", "origin/wiki", "status/rpc_answers/").split()
             if n.endswith(".json") and not n.endswith("index.json")]
    answered = {os.path.basename(n)[:-5] for n in names}
    ok_txs = set()
    for n in names:
        try:
            d = json.loads(git("show", "origin/wiki:" + n))
        except Exception:
            continue
        for t in d.get("txs") or []:
            if t.get("tx") and not t.get("error"):
                ok_txs.add((d.get("chain"), t["tx"]))

    pend, files = [], []
    for f in sorted(os.listdir("requests/rpc")):
        if not f.endswith(".json"):
            continue
        rid = f[:-5]
        if not rid.startswith("scout-") or not ("gather" in rid or "retry" in rid):
            continue
        r = json.load(open(os.path.join("requests/rpc", f), encoding="utf-8"))
        if r.get("calls") or not r.get("txs"):
            continue
        # 答え待ち：index の pending にあるか、まだ wiki に答えが無い（push したばかり）
        if rid in pending or rid not in answered:
            pend.append((rid, r["chain"], r["txs"]))
            files.append(f)

    cl = _mod("scout_batch_classify")
    hi = _mod("scout_batch_hits")
    keep, known, npairs = candidate_txs(load_hits(), set(cl.PUBLIC_ENTRY), hi.ledger_text())
    by_chain, drop = plan(pend, ok_txs, keep, known)
    reqs = chunks(a.prefix, by_chain)

    n_before = sum(len(t) for _, _, t in pend)
    n_after = sum(len(r["txs"]) for r in reqs)
    print("答え待ちのまとめ依頼 %d 本・%d 取引 → %d 本・%d 取引（候補の組 %d、落とした：答え済み %d・候補でない %d）" % (
        len(pend), n_before, len(reqs), n_after, npairs, drop["answered"], drop["not_candidate"]))
    for ch in sorted(by_chain, key=lambda c: -len(by_chain[c])):
        print("  %s %d" % (ch, len(by_chain[ch])))
    if a.dry:
        return
    for f in files:
        os.remove(os.path.join("requests/rpc", f))
    for r in reqs:
        with open(os.path.join("requests/rpc", r["id"] + ".json"), "w", encoding="utf-8") as fp:
            json.dump(r, fp, ensure_ascii=False)


if __name__ == "__main__":
    main()

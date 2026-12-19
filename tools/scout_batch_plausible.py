"""偵察役：u_earner_verify が plausible と判定したのに notes/ledger に無い送り主をまとめて仕分ける（12-18 17:40 scout-pc）。

読むだけ。RPC は呼ばない。
1. wiki の status/runner.scoreboard.json の board.u_earner_verify.latest.cumulative.plausible（ノートの名前）から、
   --chains のチェーンで notes/ledger（ファイル名と batch-*.md の本文）にまだ無い送り主を選ぶ。
2. notes/earners/<ノート> の 1 行目のアドレス・手口・呼び出し先・証拠の取引を読む。
3. 証拠の取引を status/rpc_answers の成功した答え（受領書の要約）と突き合わせ、
   tools/scout_batch_classify.py の classify_tx で種類（gain・loop_pos・swap・pay・flat・fail）と
   値段の要らないトークン（KNOWN）の差し引きを出す。
4. 表を Markdown で出す。答えの無い証拠の取引は --request <prefix> でチェーンごとの依頼に書く。

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_plausible.py [--chains base,arbitrum,polygon,optimism] [--out x.md] [--request scout-...-plausible]
"""
import argparse
import glob
import importlib.util
import json
import os
import re
import subprocess
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("sbc", os.path.join(HERE, "scout_batch_classify.py"))
sbc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sbc)

# 測って公開のルーターと分かっている呼び出し先（先頭 10 文字）：Uniswap SwapRouter・SwapRouter02・UniversalRouter（Base）・
# Uniswap v2 Router（Base）・KyberSwap MetaAggregationRouterV2。scout_batch_classify.PUBLIC_ENTRY と合わせて使う。
KNOWN_ROUTERS = {"0xe592427a", "0x68b34658", "0x2626664c", "0x6ff5693b", "0x4752ba5d", "0x6131b5fa"}
HASH = re.compile(r"0x[0-9a-fA-F]{64}")
ADDR = re.compile(r"0x[0-9a-fA-F]{40}")


def note_info(path):
    txt = open(path, encoding="utf-8", errors="replace").read()
    first = txt.splitlines()[0] if txt else ""
    m = ADDR.search(first)
    sender = m.group(0).lower() if m else ""
    method = ""
    callee = ""
    claim = ""
    txs = []
    for line in txt.splitlines():
        if "手口" in line and not method:
            method = line.split("：", 1)[-1][:60]
            c = ADDR.search(line)
            callee = c.group(0).lower() if c else ""
        if "推定利益" in line and not claim:
            mm = re.search(r"(\d+) 回、推定利益 (-?[\d.]+)", line)
            if mm:
                claim = f"{mm.group(1)} 回 {mm.group(2)}$"
        if "証拠の取引" in line or "evidence" in line.lower():
            txs += [h.lower() for h in HASH.findall(line)]
    return sender, method, callee, claim, txs[:3]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chains", default="base,arbitrum,polygon,optimism")
    ap.add_argument("--out", default="")
    ap.add_argument("--request", default="")
    a = ap.parse_args()
    chains = set(a.chains.split(","))

    sb = json.loads(sbc.git_show("status/runner.scoreboard.json"))
    plaus = sb["board"]["u_earner_verify"]["latest"]["cumulative"]["plausible"]
    led = " ".join(os.listdir("notes/ledger")).lower()
    for f in glob.glob("notes/ledger/batch-*.md"):
        led += open(f, encoding="utf-8", errors="replace").read().lower()

    answers = {}
    for p in sbc.list_answers():
        try:
            d = json.loads(sbc.git_show(p))
        except Exception:
            continue
        for t in d.get("txs") or []:
            if isinstance(t, dict) and t.get("tx") and not t.get("error"):
                answers[(d.get("chain"), t["tx"].lower())] = t

    rows = []
    need = defaultdict(set)
    for n in plaus:
        m = re.search(r"(?:\d{4}-\d\d-\d\d-)?([a-z0-9-]+?)-(0x[0-9a-f]{8})", n)
        if not m:
            continue
        chain, a8 = m.groups()
        if chain not in chains or a8 in led:
            continue
        path = os.path.join("notes/earners", n)
        if not os.path.exists(path):
            continue
        sender, method, callee, claim, txs = note_info(path)
        kinds = defaultdict(int)
        known = defaultdict(float)
        other = set()
        gas = 0
        to = set()
        sel = set()
        for tx in txs:
            t = answers.get((chain, tx))
            if not t:
                need[chain].add(tx)
                continue
            k, net = sbc.classify_tx(t)
            kinds[k] += 1
            gas += int(t.get("gas_cost_wei") or 0)
            to.add((t.get("to") or "")[:10].lower())
            sel.add(t.get("selector") or "-")
            for tok, v in net.items():
                kk = sbc.fmt_known(chain, tok, v)
                if kk:
                    known[kk[0]] += kk[1]
                elif v > 0:
                    other.add(tok[:10])
        rows.append({"note": n, "chain": chain, "sender": sender[:10] or a8, "callee": (callee[:10] or ",".join(sorted(to))),
                     "method": method, "claim": claim, "n": len(txs), "kinds": dict(kinds), "known": dict(known),
                     "other": sorted(other), "gas": gas / 1e18, "sel": sorted(sel)})

    def score(r):
        return sum(v for v in r["known"].values() if v > 0)

    routers = sbc.PUBLIC_ENTRY | KNOWN_ROUTERS

    # 12-19 18:10：同じ呼び出し先に plausible の送り主が 5 人以上いれば、受領書を待たずに公開の入口の見込みとする
    # （scout_batch_classify の「5 者以上」と同じ考え。BSC の 0x10ed43c7 は 70 人）
    n_senders = Counter(r["callee"] for r in rows)

    def verdict(r):
        n_ans = sum(r["kinds"].values())
        if r["callee"][:10] in routers or n_senders[r["callee"]] >= 5:
            if not (r["kinds"].get("loop_pos") or r["kinds"].get("gain")) or r["callee"][:10] in routers:
                return f"まねない見込み（公開の入口：plausible の送り主 {n_senders[r['callee']]} 人）"
        if not n_ans:
            return "答え待ち"
        if r["kinds"].get("loop_pos") or r["kinds"].get("gain"):
            return "深掘り候補"
        if r["callee"][:10] in routers and set(r["kinds"]) <= {"swap", "fail"}:
            return "まねない（公開ルーターでの売買）"
        if set(r["kinds"]) <= {"swap", "fail"}:
            return "まねない見込み（片方向の売買・値動き持ち）"
        return "保留"

    for r in rows:
        r["verdict"] = verdict(r)
    rows.sort(key=lambda r: (r["verdict"] != "深掘り候補", -score(r), r["chain"]))
    out = ["| 判定 | チェーン | 送り主 | 呼び出し先 | 証拠 | 答え | 種類 | 差し引き（安定・WETH） | 他に増えた | ガス(native) | 関数 | ノートの手口・主張 |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        kn = " ".join(f"{k}{v:+.4g}" for k, v in r["known"].items()) or "-"
        ki = " ".join(f"{k}{v}" for k, v in r["kinds"].items()) or "-"
        out.append(f"| {r['verdict']} | {r['chain']} | {r['sender']} | {r['callee']} | {r['n']} | {sum(r['kinds'].values())} | {ki} | {kn} | "
                   f"{','.join(r['other']) or '-'} | {r['gas']:.2g} | {','.join(r['sel'])} | {r['method'][:40]} {r['claim']} |")
    s = "\n".join(out)
    print(dict(Counter(r["verdict"] for r in rows)))
    print(f"対象 {len(rows)} 送り主、答えのある証拠 {sum(sum(r['kinds'].values()) for r in rows)}、答えの無い証拠 {sum(len(v) for v in need.values())}")
    if a.out:
        open(a.out, "w", encoding="utf-8").write(s + "\n")
    else:
        print(s)
    if a.request:
        asked = set()
        for f in glob.glob("requests/rpc/*.json"):
            asked |= set(h.lower() for h in HASH.findall(open(f, encoding="utf-8").read()))
        for chain, txs in sorted(need.items()):
            txs = sorted(txs - asked)
            if not txs:
                continue
            rid = f"{a.request}-{chain}"
            json.dump({"id": rid, "by": "scout", "why": "plausible で台帳に無い送り主の証拠の取引（tools/scout_batch_plausible.py）",
                       "chain": chain, "txs": txs}, open(f"requests/rpc/{rid}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print(rid, len(txs))


if __name__ == "__main__":
    main()

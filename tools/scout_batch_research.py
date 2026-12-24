"""偵察役：調査専用の単位（research: 1）の結果から取引ハッシュを拾い、チェーンごとの依頼にまとめる（12-20 scout-pc）。

読むだけ。RPC は呼ばない。

wiki の status/runner_ds.scoreboard.json の board のうち research の印がある単位の latest を歩き、
0x＋64 桁の値を「いちばん近い chain の値」と一緒に拾う（辞書に chain が無ければ、単位の名前に入っている
チェーン名＝これまでの依頼の chain で決める。決まらないものは数えるだけで依頼しない）。
まだ requests/rpc/*.json に無いものを requests/rpc/<prefix>-<chain>.json（txs）に書く。
これは候補であって稼ぎ手ではない。答えは tools/scout_batch_classify.py --id-prefix <prefix> で仕分ける。

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_research.py --prefix scout-20261220-0340-research5 [--dry]
"""
import argparse
import glob
import json
import os
import re
import subprocess
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
H64 = re.compile(r"0x[0-9a-fA-F]{64}(?![0-9a-fA-F])")
ALIAS = {"bnb": "bsc", "eth": "ethereum", "poly": "polygon", "arb": "arbitrum", "op": "optimism", "avax": "avalanche"}
# 取引でない 64 桁（イベントの印・プールの id など）が入りやすいキー
SKIP_KEYS = ("topic", "sig", "market_id", "pool_id", "id_hash", "salt", "root", "blockhash", "block_hash")


def wiki(p):
    return json.loads(subprocess.run(["git", "show", "origin/wiki:status/" + p], capture_output=True, cwd=ROOT).stdout)


def chains():
    # 中継のチェーン名：これまでの依頼（requests/rpc/*.json）の chain（config/public_rpcs.json はサーバーにしか無い）
    out = set()
    for f in glob.glob(os.path.join(ROOT, "requests", "rpc", "*.json")):
        try:
            c = json.load(open(f, encoding="utf-8")).get("chain")
        except ValueError:
            continue
        if isinstance(c, str) and c:
            out.add(c.lower())
    return out


def name_chain(name, known):
    for tok in name.lower().split("_"):
        tok = ALIAS.get(tok, tok)
        if tok in known:
            return tok
    return ""


def walk(o, chain, known, out, key=""):
    if isinstance(o, dict):
        c = o.get("chain")
        if isinstance(c, str) and ALIAS.get(c.lower(), c.lower()) in known:
            chain = ALIAS.get(c.lower(), c.lower())
        for k, v in o.items():
            kc = ALIAS.get(str(k).lower(), str(k).lower())
            walk(v, kc if kc in known else chain, known, out, str(k).lower())
    elif isinstance(o, list):
        for v in o:
            walk(v, chain, known, out, key)
    elif isinstance(o, str):
        if any(s in key for s in SKIP_KEYS):
            return
        for h in H64.findall(o):
            out.append((chain, h.lower()))


PC_CLAIMS = os.environ.get("QD_PC_CLAIMS", r"C:\Users\kokor\qd-roles\claims")   # 同じ PC の調査役どうしの名札（git には無い）
RUNNING_SEC = 900


def pc_running(who, d=None, now=None):
    """同じ PC のほかの調査役が 15 分以内に research の取引を読み始めていれば、その名前を返す。いなければ自分の印を置いて None。

    12-25 01:09〜01:20：scout-pc と scout-fable-pc が同じ新しい取引 44 件を別々に読んだ（流し見の続きと同じむだ。
    tools/scout_batch_hits.py の pc_running と同じ作り。道具どうしで import しないので写してある）。フォルダが無い所では何もしない。"""
    import time
    d = PC_CLAIMS if d is None else d
    now = time.time() if now is None else now
    if not d or not os.path.isdir(d):
        return None
    p = os.path.join(d, "research-running.txt")
    for _ in range(2):
        try:
            w = open(p, encoding="utf-8").read().split()
            if len(w) >= 2 and w[0] != who and w[1].isdigit() and now - int(w[1]) < RUNNING_SEC:
                return w[0]
            os.remove(p)
        except FileNotFoundError:
            pass
        except OSError:
            return None
        try:
            fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            continue
        except OSError:
            return None
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write("%s %d\n" % (who, now))
        return None
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", required=True)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--who", default="", help="役の名前。同じ PC の相手が 15 分以内に読み始めていれば、この回は任せて飛ばす")
    a = ap.parse_args()
    if a.who:
        other = pc_running(a.who)
        if other:
            print("いま %s が research の新しい取引を読んでいる（15 分以内に始めた）。この回は任せて飛ばす。" % other)
            return
    known = chains()
    board = wiki("runner_ds.scoreboard.json")["board"]
    units = {k: v for k, v in board.items() if v.get("research")}
    asked = " ".join(open(f, encoding="utf-8", errors="replace").read().lower() for f in glob.glob(os.path.join(ROOT, "requests", "rpc", "*.json")))
    # 12-25：公開ノードで読んだ分（tools/scout_batch_quickrcpt.py）は依頼のファイルを消すので、次の回も「新しい」に戻っていた
    # （12-25 00:36 の 16 件 → 01:13 の 44 件 → 01:38 の 61 件と、同じ取引を読み直していた）。research の仕分けのノートに
    # 出ている取引（先頭 12 文字で書かれたものも）は済みに数える。
    noted = " ".join(open(f, encoding="utf-8").read().lower()
                     for f in glob.glob(os.path.join(ROOT, "notes", "ledger", "batch-*research*.md")))
    by = defaultdict(dict)
    empty, nochain, seen = [], 0, 0
    for name, v in sorted(units.items()):
        got = []
        walk(v.get("latest") or {}, name_chain(name, known), known, got)
        if not got:
            empty.append(name)
        for chain, h in got:
            seen += 1
            if h in asked or h[:12] in noted:
                continue
            if not chain:
                nochain += 1
                continue
            by[chain].setdefault(h, name)
    print("research の単位 %d 本（結果に取引なし %d 本）、拾った取引 %d 件、チェーン不明 %d 件" % (len(units), len(empty), seen, nochain))
    for chain, txs in sorted(by.items()):
        srcs = sorted(set(txs.values()))
        print("  %s: 新しい取引 %d 件（%s）" % (chain, len(txs), ", ".join(srcs)[:200]))
        if a.dry:
            continue
        rid = "%s-%s" % (a.prefix, chain)
        req = {"id": rid, "by": "scout", "why": "調査専用の単位（research: 1）の候補の証拠の取引の受領書（" + ", ".join(srcs)[:300] + "）",
               "chain": chain, "txs": sorted(txs)[:3000]}
        with open(os.path.join(ROOT, "requests", "rpc", rid + ".json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(req, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()

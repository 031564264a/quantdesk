"""偵察役のまとめ集め（12-18 16:10 オーナー指示「1 回あたり数千件」）。

読むだけ。RPC は呼ばない。次の所から取引ハッシュを集め、まだ requests/rpc/*.json に無いものを
チェーンごとに 1 依頼（txs 3,000 件まで）にまとめて requests/rpc/<prefix>-<chain>[-n].json に書く。
答えは tools/scout_batch_classify.py で仕分ける。

集める所:
  wiki status/tx_skim.json        earners[].evidence_tx
  wiki status/event_ledger.json   top[].top[].tx と flash_borrowers[].tx
  wiki status/scout_tx_hits/*.jsonl  流し見の当たり（scan-* は除く）
  wiki status/llama_survey/*.json 取引ハッシュの全部（chain はファイル名）
  notes/earners・notes/ledger・notes/protocols の <chain>-*.md（日付付きの名前も可）にある 64 桁の値
    （イベントの印 topic と思われる行＝"topic"・"sig"・"イベント" を含む行は除く）

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_gather.py --prefix scout-20261218-1700-batch [--dry]
"""
import argparse
import glob
import json
import os
import re
import subprocess
from collections import defaultdict

HASH = re.compile(r"0x[0-9a-f]{64}")
MAX_TXS = 3000


def wiki(path):
    try:
        return subprocess.run(["git", "show", "origin/wiki:" + path], capture_output=True,
                              check=True).stdout.decode("utf-8", "replace")
    except subprocess.CalledProcessError:
        return ""


def wiki_ls(path):
    out = subprocess.run(["git", "ls-tree", "--name-only", "origin/wiki", path + "/"],
                         capture_output=True).stdout.decode()
    return [l for l in out.splitlines() if l]


def chain_of_note(name, known):
    base = os.path.basename(name)[:-3]
    base = re.sub(r"^\d{4}-\d{2}-\d{2}-(\d{4}-)?", "", base)
    c = base.split("-")[0]
    return c if c in known else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", required=True)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--no-notes", action="store_true")
    ap.add_argument("--no-hits", action="store_true",
                    help="流し見の当たり（scout_tx_hits）を入れない（当たりは scout_batch_hits.py が受領書なしで仕分けるため。12-20 scout-pc）")
    a = ap.parse_args()

    asked = set()
    for f in glob.glob("requests/rpc/*.json"):
        asked |= set(HASH.findall(open(f, encoding="utf-8").read().lower()))

    by = defaultdict(dict)  # chain -> tx -> source

    def add(chain, tx, src):
        if not chain or not tx:
            return
        tx = tx.lower()
        if not HASH.fullmatch(tx) or tx in asked:
            return
        by[chain].setdefault(tx, src)

    skim = json.loads(wiki("status/tx_skim.json") or "{}")
    for e in skim.get("earners", []):
        for t in e.get("evidence_tx", []) or []:
            add(e.get("chain"), t, "skim")
    el = json.loads(wiki("status/event_ledger.json") or "{}")
    for r in el.get("top", []):
        for t in r.get("top", []) or []:
            add(r.get("chain"), t.get("tx"), "ledger_top")
    for r in el.get("flash_borrowers", []):
        add(r.get("chain"), r.get("tx"), "flash")
    for p in ([] if a.no_hits else wiki_ls("status/scout_tx_hits")):
        if os.path.basename(p).startswith("scan-"):
            continue
        for line in wiki(p).splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            add(r.get("chain"), r.get("tx"), "tx_hits")
    for p in wiki_ls("status/llama_survey"):
        c = os.path.basename(p)[:-5]
        for t in set(HASH.findall(wiki(p))):
            add(c, t, "llama")

    known = set(by) | {"ethereum", "base", "arbitrum", "optimism", "polygon", "bsc", "avalanche", "gnosis",
                       "sonic", "unichain", "scroll", "plasma", "mantle", "linea", "celo", "ink", "hyperevm",
                       "robinhood", "hemi", "fantom", "soneium", "metis", "manta", "abstract", "zksync",
                       "berachain", "katana", "monad", "sei", "morph", "fraxtal", "kava", "aurora", "blast",
                       "mode", "taiko", "zora", "cronos", "moonbeam", "ronin", "okb", "pls", "pulsechain",
                       "anubi", "doma", "tko", "rsk", "eni", "wan", "kub", "filecoin", "arc", "hyperliquid"}
    if not a.no_notes:
        for d in ("notes/earners", "notes/ledger", "notes/protocols"):
            for f in glob.glob(d + "/*.md"):
                c = chain_of_note(f, known)
                if not c:
                    continue
                for line in open(f, encoding="utf-8", errors="replace"):
                    low = line.lower()
                    if "topic" in low or "sig" in low or "イベント" in line or "selector" in low:
                        continue
                    for t in HASH.findall(low):
                        add(c, t, "notes")

    total = 0
    summary = []
    for chain in sorted(by, key=lambda c: -len(by[c])):
        txs = list(by[chain])
        total += len(txs)
        srcs = defaultdict(int)
        for s in by[chain].values():
            srcs[s] += 1
        parts = [txs[i:i + MAX_TXS] for i in range(0, len(txs), MAX_TXS)]
        for i, part in enumerate(parts):
            rid = f"{a.prefix}-{chain}" + (f"-{i + 1}" if len(parts) > 1 else "")
            summary.append((rid, len(part), dict(srcs)))
            if a.dry:
                continue
            with open(f"requests/rpc/{rid}.json", "w", encoding="utf-8") as fh:
                json.dump({"id": rid, "by": "scout",
                           "why": "まとめ仕分け：まだ依頼していない証拠の取引の受領書の要約（tools/scout_batch_gather.py）",
                           "chain": chain, "txs": part}, fh, ensure_ascii=False, indent=1)
                fh.write("\n")
    for rid, n, s in summary:
        print(rid, n, s)
    print("total", total, "requests", len(summary))


if __name__ == "__main__":
    main()

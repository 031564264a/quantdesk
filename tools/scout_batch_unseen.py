"""偵察役：台帳（wiki status/event_ledger.json）の行と借り手の名簿のうち、番地が notes・bots・requests に一度も出ないものを並べる（12-23 scout-fable-pc）。

なぜ：名前で「ノートに無い」と見ると、番地だけで書いた物を見落として読み直す（12-23 に 2 回むだにした）。番地の頭 10 文字（0x＋8 桁）の集合で引く。
読むだけ・RPC は呼ばない。受領書は、出てきた取引を tools/rpc_quick.py（30 件まで）か requests/rpc（tools/scout_batch_gather.py）で読む。

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_unseen.py [--kind liquidation,auction] [--top 40] [--txs-dir <フォルダ>]
  --txs-dir を付けると、チェーンごとの取引の一覧（<chain>.txt、, 区切り・28 件まで）を書く。rpc_quick の --tx にそのまま渡せる。
"""
import argparse
import collections
import json
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ADDR8 = re.compile(r"0x[0-9a-f]{8}")
TEXT_EXT = (".md", ".py", ".json", ".yaml", ".yml", ".sol", ".txt")


def seen_prefixes(root=ROOT, dirs=("notes", "bots", "requests")):
    """notes・bots・requests に出てくる 0x＋8 桁の集合。"""
    seen = set()
    for d in dirs:
        for dp, _dn, fn in os.walk(os.path.join(root, d)):
            for f in fn:
                if not f.endswith(TEXT_EXT):
                    continue
                try:
                    with open(os.path.join(dp, f), encoding="utf8", errors="ignore") as fh:
                        seen.update(ADDR8.findall(fh.read().lower()))
                except OSError:
                    pass
    return seen


def unseen_rows(ledger, seen, kinds=None):
    """台帳の top のうち、契約の番地がノートに無い行。"""
    out = []
    for r in ledger.get("top") or []:
        if kinds and r.get("kind") not in kinds:
            continue
        if (r.get("addr") or "").lower()[:10] in seen:
            continue
        out.append(r)
    return sorted(out, key=lambda r: (-(r.get("n_7d") or 0), -(r.get("n") or 0)))


def unseen_borrowers(ledger, seen):
    """借り手の名簿のうち、借り手の番地がノートに無いもの。"""
    out = [b for b in ledger.get("flash_borrowers") or [] if (b.get("borrower") or "").lower()[:10] not in seen]
    return sorted(out, key=lambda b: -(b.get("n") or 0))


def txs_by_chain(rows, borrowers, per_chain=28):
    by = collections.OrderedDict()
    for r in rows:
        for t in r.get("top") or []:
            if t.get("tx"):
                by.setdefault(r["chain"], []).append(t["tx"])
                break
    for b in borrowers:
        if b.get("tx"):
            by.setdefault(b["chain"], []).append(b["tx"])
    return {c: list(dict.fromkeys(v))[:per_chain] for c, v in by.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", default="", help="台帳の種類（, 区切り。空なら全部）")
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--txs-dir", default="")
    a = ap.parse_args()
    p = subprocess.run(["git", "-C", ROOT, "show", "origin/wiki:status/event_ledger.json"], capture_output=True)
    ledger = json.loads(p.stdout.decode("utf8")) if p.returncode == 0 else {}
    seen = seen_prefixes()
    kinds = set(k for k in a.kind.split(",") if k) or None
    rows = unseen_rows(ledger, seen, kinds)
    bor = unseen_borrowers(ledger, seen)
    cnt = collections.Counter(r.get("kind") for r in rows)
    print(f"台帳の行 {len(ledger.get('top') or [])} のうち番地がノートに無い行 {len(rows)}（{dict(cnt)}）、借り手 {len(ledger.get('flash_borrowers') or [])} のうち {len(bor)}")
    print("| チェーン | 契約 | 印 | 種類 | 回数 | 7 日 | 24 時間 | 取り手の数 | 例の取引 |\n|---|---|---|---|---|---|---|---|---|")
    for r in rows[: a.top]:
        t = (r.get("top") or [{}])[0]
        print(f"| {r['chain']} | {r['addr']} | {r.get('sig')} | {r.get('kind')} | {r.get('n')} | {r.get('n_7d')} | {r.get('n_24h')} | {r.get('actors')} | {t.get('tx') or '-'} |")
    print("\n| チェーン | 借り手 | 回数 | 24 時間 | 日数 | 貸し手 | 例の取引 |\n|---|---|---|---|---|---|---|")
    for b in bor[: a.top]:
        print(f"| {b['chain']} | {b['borrower']} | {b.get('n')} | {b.get('n_24h')} | {b.get('active_days')} | {b.get('via')} | {b.get('tx') or '-'} |")
    if a.txs_dir:
        os.makedirs(a.txs_dir, exist_ok=True)
        for c, v in txs_by_chain(rows, bor).items():
            with open(os.path.join(a.txs_dir, f"{c}.txt"), "w", encoding="utf8") as fh:
                fh.write(",".join(v))
        print(f"\n取引の一覧を書いた：{a.txs_dir}")


if __name__ == "__main__":
    main()

"""偵察役のまとめ依頼のやり直し（12-18 17:30 scout-pc）。

読むだけ。RPC は呼ばない。wiki の status/rpc_answers/*.json の txs のうち、中継につながらなかったもの
（URLError・Connection refused・RemoteDisconnected・ConnectionReset・budget_exhausted）で、
ほかのどの答えでも成功していず、まだ答えの無い依頼（requests/rpc/*.json で答えが未着のもの）にも入っていない
取引を、チェーンごとに 1 依頼（txs 3,000 件まで）にまとめて requests/rpc/<prefix>-<chain>[-n].json に書く。
同じ id は 1 回だけ答えられるので、やり直しは新しい id にする（requests/rpc/README.md）。
not_found（取引が無い）はやり直さない。

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_retry.py --prefix scout-20261218-1730-retry [--dry]
"""
import argparse
import glob
import json
import os
import subprocess
from collections import defaultdict

MAX_TXS = 3000
RETRY_ERR = ("URLError", "RemoteDisconnected", "ConnectionResetError", "budget_exhausted", "timeout", "Timeout")


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8").stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", required=True)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()

    names = [n for n in git("ls-tree", "--name-only", "origin/wiki", "status/rpc_answers/").split()
             if n.endswith(".json") and not n.endswith("index.json")]
    answered_ids = {os.path.basename(n)[:-5] for n in names}
    ok = set()
    failed = defaultdict(set)  # chain -> tx
    for n in names:
        try:
            d = json.loads(git("show", "origin/wiki:" + n))
        except Exception:
            continue
        chain = d.get("chain")
        for t in d.get("txs") or []:
            if not isinstance(t, dict) or not t.get("tx"):
                continue
            tx = t["tx"].lower()
            err = str(t.get("error") or "")
            if not err:
                ok.add((chain, tx))
            elif err.startswith(RETRY_ERR):
                failed[chain].add(tx)

    pending = set()
    for f in glob.glob("requests/rpc/*.json"):
        try:
            r = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        if r.get("id") in answered_ids:
            continue
        for tx in r.get("txs") or []:
            pending.add((r.get("chain"), str(tx).lower()))

    total = 0
    for chain in sorted(failed):
        txs = sorted(tx for tx in failed[chain] if (chain, tx) not in ok and (chain, tx) not in pending)
        if not txs:
            continue
        parts = [txs[i:i + MAX_TXS] for i in range(0, len(txs), MAX_TXS)]
        for i, part in enumerate(parts):
            rid = f"{a.prefix}-{chain}" + (f"-{i + 1}" if len(parts) > 1 else "")
            total += len(part)
            print(rid, len(part))
            if a.dry:
                continue
            with open(f"requests/rpc/{rid}.json", "w", encoding="utf-8") as fh:
                json.dump({"id": rid, "by": "scout",
                           "why": "やり直し：前の答えで中継につながらなかった取引の受領書の要約（tools/scout_batch_retry.py）",
                           "chain": chain, "txs": part}, fh, ensure_ascii=False, indent=1)
                fh.write("\n")
    print("total", total)


if __name__ == "__main__":
    main()

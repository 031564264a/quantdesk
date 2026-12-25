"""偵察役：scout_batch_quiet.py の表の「新しい例」の受領書を tools/rpc_quick.py（公開ノード）で読み、種類を付ける（12-25 scout-fable-pc）。

読むだけ。1 組 1 取引・1 回 25 件ずつ・チェーンごとに並べて読む。種類は tools/scout_batch_classify.py の classify_tx
（gain＝送り主＋宛先が増えただけ、loop_pos＝ほかの口座の払いなしで増えた、swap＝両替、pay＝払っただけ、flat、fail）。
gain・loop_pos だけが「元手なしで残した」候補。自分の預けの引き出し・報酬の受け取りも gain に出るので、必ず中身を読む。

使い方：PYTHONUTF8=1 python tools/scout_batch_quietcheck.py <quiet.md> --out <x.json> [--chains a,b] [--limit 300]
"""
import argparse, collections, io, json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, "tools")
from scout_batch_classify import classify_tx  # noqa: E402


def read_chain(chain, rows):
    out = []
    for i in range(0, len(rows), 25):
        part = rows[i:i + 25]
        p = subprocess.run([sys.executable, "tools/rpc_quick.py", chain, "--tx", ",".join(r["tx"] for r in part)],
                           capture_output=True, text=True, encoding="utf-8")
        try:
            got = {t.get("tx"): t for t in json.loads(p.stdout)["txs"]}
        except Exception:
            for r in part:
                out.append(dict(r, kind="unread", err=(p.stdout + p.stderr)[-120:]))
            continue
        for r in part:
            t = got.get(r["tx"])
            if not t or "from" not in t:
                out.append(dict(r, kind="unread", err=str(t)[:120]))
                continue
            try:
                kind, net = classify_tx(t)
            except Exception as e:  # 形の違う答え
                kind, net = "unread", {"err": str(e)[:80]}
            out.append(dict(r, kind=kind, net={k: str(v) for k, v in net.items()}, sender=t["from"], value_wei=t.get("value_wei"),
                            gas_cost_wei=t.get("gas_cost_wei"), n_logs=t.get("n_logs"), rcpt=t))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("table")
    ap.add_argument("--out", required=True)
    ap.add_argument("--chains", default="")
    ap.add_argument("--limit", type=int, default=300)
    a = ap.parse_args()
    by = collections.defaultdict(list)
    n = 0
    for line in io.open(a.table, encoding="utf8"):
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(c) < 10 or not c[2].startswith("0x"):
            continue
        if a.chains and c[1] not in a.chains.split(","):
            continue
        if n >= a.limit:
            break
        n += 1
        by[c[1]].append({"chain": c[1], "to": c[2], "sel": c[3], "n": int(c[4]), "senders": int(c[0]), "sum_usd": float(c[6]),
                         "median_usd": float(c[7]), "tx": c[9]})
    res = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        for part in ex.map(lambda kv: read_chain(*kv), by.items()):
            res.extend(part)
    json.dump(res, io.open(a.out, "w", encoding="utf8"), ensure_ascii=False, indent=1)
    print(collections.Counter(r["kind"] for r in res))


if __name__ == "__main__":
    main()

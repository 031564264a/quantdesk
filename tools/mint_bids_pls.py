"""fb_mint_steth_pls の見込みを、丸 1 日の標本で測り直す（12-25 earner-pc）。読むだけ・公開 RPC（tools/rpc_quick.py）。

単位の model は動き始めの 134 ブロックだけの計算だった。1 日をならした時刻で --blocks 個のブロックを選び、発行の印（Submitted）を出した取引の入札（ガス価格 ÷ 基本料）と、
空のブロック・発行の無いブロックを数え、単位と同じ決まり（outcome・net_pls）で倍率ごとの 1 日の額を出す。相手が値を変えないという仮定つき。
使い方（clone の根で）: PYTHONUTF8=1 python tools/mint_bids_pls.py [--shard 0 --shards 3] [--blocks 48] > 出力.json 、まとめは --merge a.json b.json …
"""
import argparse
import importlib.util
import json
import subprocess
import sys

spec = importlib.util.spec_from_file_location("u", "bots/fb_mint_steth_pls/unit.py")
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)
BIDS = (3, 5, 7, 9, 10, 12, 15, 20, 30, 50)


def quick(reqs):
    p = subprocess.run([sys.executable, "tools/rpc_quick.py", "pls", "--file", "-"], input=json.dumps({"calls": reqs}), capture_output=True, text=True, encoding="utf-8")
    try:
        return json.loads(p.stdout)["calls"]
    except ValueError:
        sys.exit("読めない " + (p.stdout + p.stderr)[-300:])


def read(a):
    head = int(quick([{"method": "eth_blockNumber", "params": []}])[0]["result"], 16) - 5
    step = u.DAY_BLOCKS / (a.blocks * a.shards)
    bs = [int(head - (i * a.shards + a.shard) * step) for i in range(a.blocks)]
    out, bad = [], 0
    for x in quick([{"method": "eth_getBlockByNumber", "params": [hex(b), True]} for b in bs]):
        h = x.get("result")
        if not h:
            bad += 1
            continue
        out.append({"b": int(h["number"], 16), "ts": int(h["timestamp"], 16), "base": int(h["baseFeePerGas"], 16), "miner": h["miner"], "txs": len(h["transactions"]),
                    "tx": [[t["hash"], t["from"], (t.get("to") or "").lower(), int(t["gasPrice"], 16), int(t["gas"], 16), i] for i, t in enumerate(h["transactions"])]})
    logs = []
    want = [r["b"] for r in out]
    for i in range(0, len(want), 48):
        for b, x in zip(want[i:i + 48], quick([{"method": "eth_getLogs", "params": [{"address": u.LIDO, "topics": [u.T_SUBMITTED], "fromBlock": hex(b), "toBlock": hex(b)}]} for b in want[i:i + 48]])):
            logs.append(x.get("result"))
    for r, lg in zip(out, logs):
        r["read"] = lg is not None
        by = {t[0]: t for t in r.pop("tx")}
        r["mints"] = [{"tx": g["transactionHash"], "from": by[g["transactionHash"]][1], "to": by[g["transactionHash"]][2], "i": by[g["transactionHash"]][5],
                       "bid": round(by[g["transactionHash"]][3] / r["base"], 2), "n": int(g["data"][2:66], 16) / 1e18} for g in lg or [] if g["transactionHash"] in by]
    print(json.dumps({"head": head, "bad": bad, "rows": out}))


def merge(files, gross, usd):
    rows = [r for f in files for r in json.load(open(f, encoding="utf-8"))["rows"] if r["read"]]
    rows.sort(key=lambda r: r["b"])
    n = len(rows)
    print(f"ブロック {n}（{rows[0]['b']}〜{rows[-1]['b']}、{(rows[-1]['ts'] - rows[0]['ts']) / 3600:.1f} 時間）・空 {sum(not r['txs'] for r in rows)}・取引があるのに発行なし {sum(bool(r['txs']) and not r['mints'] for r in rows)}")
    top = sorted((max(m["bid"] for m in r["mints"]) for r in rows if r["mints"]))
    if top:
        print("いちばん高い発行の入札（基本料の倍率）", {q: top[min(len(top) - 1, int(len(top) * q / 100))] for q in (10, 25, 50, 75, 90)}, "先頭（0 番）", sum(any(m["i"] == 0 for m in r["mints"]) for r in rows))
    third = [rows[i * n // 4:(i + 1) * n // 4] for i in range(4)]
    print("| 倍率 | 勝ち | 負け | 1 日のドル | 6 時間ごと（古い順） |\n|---|---|---|---|---|")
    for k in BIDS:
        o = [u.outcome(r, k) for r in rows]
        day = lambda rs: sum(u.net_pls(r, k, gross) for r in rs) / len(rs) * u.DAY_BLOCKS * usd
        print(f"| {k} | {o.count('win')} | {o.count('lose')} | {day(rows):+.2f} | " + "・".join(f"{day(q):+.1f}" for q in third) + " |")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--shards", type=int, default=3)
    ap.add_argument("--blocks", type=int, default=48)
    ap.add_argument("--merge", nargs="*")
    ap.add_argument("--gross", type=float, default=5441.31)
    ap.add_argument("--usd", type=float, default=5.0727e-06)
    a = ap.parse_args()
    merge(a.merge, a.gross, a.usd) if a.merge else read(a)


if __name__ == "__main__":
    main()

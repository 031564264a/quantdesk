"""偵察役：トークンの焼却（Transfer の宛先 0）を全部のトークンで読み、「同じ契約が何度も焼いて払い戻している」組を並べる（2026-12-25 scout-pc）。

なぜ：発行と償還の値段の差で稼ぐ相手は、窓口の残高（ブロックの終わりの状態）には見えないが、焼却のログには必ず出る
（rETH は「余り 1 wei」で 2 回閉じていたが、1 者が 7 日で +45 ETH を取っていた。notes/earners/2026-12-25-ethereum-reth-burn-arb）。
やり方：直近 --blocks ブロックを --step ずつ eth_getLogs（番地を絞らない）で読み、（トークン, 焼いた人）でまとめる。
LP（symbol に LP・UNI-V2・SLP など）・貸し借りの受け取り証（a…・variableDebt…）は落とす。利用者の引き出しも出るので、最後は受領書で確かめる。
読むだけ。tools/rpc_quick.py（公開ノード）を呼ぶ。読めなかった区間は failed に数える（0 件とは書かない）。
--mint：発行の側（中身を安く買って発行し、高く売る相手）を同じ形で読む（2026-12-25 scout-pc）。
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_burners.py ethereum --blocks 7200 --step 120 [--min 4] [--out x.json]
"""
import argparse
import collections
import json
import re
import subprocess
import sys

T = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
Z = "0x" + "0" * 64
ZERO = "0x" + "0" * 40
SKIP = re.compile(r"(?i)(\bLP\b|-LP|LP$|^LP|UNI-V2|SLP|AMM|BPT|crv.*-f$|^variableDebt|^stableDebt|^a(Eth|Bas|Arb|Opt|Pol|Bnb|Ava|Gno|Scr|Son|Lin)|^debt|^s?vAMM)")


def quick(chain, calls):
    p = subprocess.run([sys.executable, "tools/rpc_quick.py", chain, "--file", "-"], input=json.dumps({"calls": calls}),
                       capture_output=True, text=True, encoding="utf-8")
    try:
        return json.loads(p.stdout)["calls"]
    except Exception:  # noqa: BLE001
        return [{"error": (p.stderr or "no_output")[-160:]}] * len(calls)


def text(h):
    """symbol() の答え（string か bytes32）。"""
    try:
        b = bytes.fromhex(h[2:])
        if len(b) >= 96:
            n = int.from_bytes(b[32:64], "big")
            b = b[64:64 + min(n, 40)]
        return b.rstrip(b"\0").decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return "?"


def group(logs, side=1):
    """{(トークン, 焼いた人): {n, sum, txs}}。ERC721（topic が 4 つ）は入れない。side=2 は発行（受け取った人でまとめる）。"""
    g = collections.defaultdict(lambda: {"n": 0, "sum": 0, "txs": []})
    for x in logs:
        tp = x["topics"]
        if len(tp) != 3 or tp[side] == Z or len(x.get("data") or "0x") < 66:
            continue
        r = g[(x["address"].lower(), "0x" + tp[side][-40:].lower())]
        if x["transactionHash"] not in r["txs"]:
            r["txs"].append(x["transactionHash"])
            r["n"] += 1
        r["sum"] += int(x["data"][:66], 16)
    return g


def main():
    a = argparse.ArgumentParser()
    a.add_argument("chain")
    a.add_argument("--blocks", type=int, default=7200)
    a.add_argument("--step", type=int, default=120)
    a.add_argument("--min", type=int, default=4)
    a.add_argument("--skip", type=int, default=0, help="先頭から何ブロック手前で終えるか（ethereum は 1 本 420 秒で切れるので、3,600 ずつ分けて並べる）")
    a.add_argument("--top", type=int, default=60)
    a.add_argument("--mint", action="store_true", help="焼却でなく発行（Transfer の送り元 0）を、受け取った人でまとめる")
    a.add_argument("--out")
    o = a.parse_args()
    head = int(quick(o.chain, [{"method": "eth_blockNumber"}])[0]["result"], 16) - o.skip
    rng = [(x, min(x + o.step - 1, head)) for x in range(head - o.blocks + 1, head + 1, o.step)]
    logs, failed = [], 0
    for i in range(0, len(rng), 12):
        for r in quick(o.chain, [{"method": "eth_getLogs", "params": [{"fromBlock": hex(x), "toBlock": hex(y), "topics": [T, Z] if o.mint else [T, None, Z]}]} for x, y in rng[i:i + 12]]):
            if isinstance(r.get("result"), list) and not r.get("unconfirmed_empty"):
                logs += r["result"]
            else:
                failed += 1
    g = group(logs, 2 if o.mint else 1)
    word = "発行" if o.mint else "焼却"
    rows = [(k, v) for k, v in g.items() if v["n"] >= o.min]
    toks = sorted({k[0] for k, _ in rows})
    who = sorted({k[1] for k, _ in rows})
    sym, code = {}, {}
    for i in range(0, len(toks), 25):
        for t, r in zip(toks[i:i + 25], quick(o.chain, [{"method": "eth_call", "params": [{"to": t, "data": "0x95d89b41"}, "latest"]} for t in toks[i:i + 25]])):
            sym[t] = text(r.get("result") or "0x")
    for i in range(0, len(who), 25):
        for t, r in zip(who[i:i + 25], quick(o.chain, [{"method": "eth_getCode", "params": [t, "latest"]} for t in who[i:i + 25]])):
            code[t] = max(0, len(r.get("result") or "0x") // 2 - 1)
    rows = sorted(((k, v) for k, v in rows if not SKIP.search(sym[k[0]])), key=lambda x: -x[1]["n"])
    print(f"{o.chain} {head - o.blocks + 1}〜{head}：区間 {len(rng)}・読めない {failed}・{word} {len(logs)} 件・組 {len(g)}・{o.min} 回以上で LP を除いた組 {len(rows)}")
    for (t, w), v in rows[:o.top]:
        print(f"{sym[t][:22]:22} {t} {"受けた人" if o.mint else "焼いた人"} {w} code={code[w]} n={v['n']} sum={v['sum'] / 1e18:.4f}e18 {v['txs'][-1]}")
    if o.out:
        json.dump([{"chain": o.chain, "side": "mint" if o.mint else "burn", "token": t, "symbol": sym[t], "burner": w, "code": code[w], **v, "sum": str(v["sum"])} for (t, w), v in rows], open(o.out, "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    main()

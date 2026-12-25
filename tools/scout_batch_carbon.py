"""偵察役：Carbon DeFi（Bancor）の置かれた注文を埋めた人を数える（読むだけ。tools/rpc_quick.py 経由・1 回 60 呼び出しまで）。

Carbon の注文（strategy）は契約の中に置かれ、だれでも trade で埋められる。TokensTraded の trader を数えると、
取り手が何者いるか・どの契約（BancorArbitrage など）が埋めているかが分かる。
使い方: PYTHONUTF8=1 python tools/scout_batch_carbon.py <chain> <controller> --span 10000 --n 20 [--end <block>]
"""
import argparse
import collections
import json
import subprocess
import sys

TOPIC = "0x95f3b01351225fea0e69a46f68b164c9dea10284f12cd4a907ce66510ab7af6a"  # TokensTraded(address,address,address,uint256,uint256,uint128,bool)


def quick(chain, calls):
    p = subprocess.run([sys.executable, "tools/rpc_quick.py", chain, "--file", "-"],
                       input=json.dumps({"chain": chain, "calls": calls}), capture_output=True, text=True, encoding="utf-8")
    try:
        return json.loads(p.stdout)["calls"]
    except Exception:
        return []


def summarize(logs):
    """logs（eth_getLogs の結果）→ trader ごとの回数・取引の数・(売り, 買い) の組ごとの回数。"""
    by_trader, txs, pairs = collections.Counter(), {}, collections.Counter()
    for lg in logs:
        t = lg.get("topics") or []
        if len(t) < 4 or t[0] != TOPIC:
            continue
        tr = "0x" + t[1][-40:]
        by_trader[tr] += 1
        txs.setdefault(tr, set()).add(lg.get("transactionHash"))
        pairs[("0x" + t[2][-40:], "0x" + t[3][-40:])] += 1
    return by_trader, txs, pairs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chain")
    ap.add_argument("controller")
    ap.add_argument("--span", type=int, default=10000)
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--end", type=int, default=0)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    end = a.end or int(quick(a.chain, [{"method": "eth_blockNumber", "params": []}])[0]["result"], 16)
    calls = [{"method": "eth_getLogs", "params": [{"address": a.controller, "topics": [TOPIC],
                                                    "fromBlock": hex(end - (i + 1) * a.span + 1), "toBlock": hex(end - i * a.span)}]}
             for i in range(a.n)]
    got = quick(a.chain, calls)
    logs, ok = [], 0
    for c in got:
        r = c.get("result")
        if isinstance(r, list):
            ok += 1
            logs += r
        elif isinstance(c.get("result_so_far"), list):
            logs += c["result_so_far"]
    by_trader, txs, pairs = summarize(logs)
    print(f"{a.chain} {a.controller[:10]} 末尾 {end} から {a.span}×{a.n} ブロック：読めた区間 {ok}/{a.n}、TokensTraded {len(logs)} 件、trader {len(by_trader)} 者")
    for tr, n in by_trader.most_common(12):
        print(f"  {tr} {n} 件・{len(txs[tr])} 取引 例 {sorted(x for x in txs[tr] if x)[-1] if txs[tr] else ''}")
    if a.out:
        json.dump(logs, open(a.out, "w", encoding="utf-8"))


if __name__ == "__main__":
    main()

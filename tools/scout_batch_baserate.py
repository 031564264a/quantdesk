"""偵察役：Liquity 型（v1・v2 と分家）の償還を、番地を絞らず BaseRateUpdated(uint256) の印で探す（2026-12-25 scout-fable-pc）。

なぜ：台帳（event_ledger）は v1 の Redemption の印しか持たず、v2 と分家の償還が見えない。BaseRateUpdated は償還のたびに出る。
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_baserate.py base,arbitrum [--step 5000] [--n 12]
読むだけ。tools/rpc_quick.py（公開 RPC・1 回 60 呼び出しまで）を通す。出るのは「契約ごとの回数と取引」。読めなかった区間の数も出す。
"""
import argparse
import collections
import json
import subprocess
import sys
import tempfile
from pathlib import Path

TOPIC = "0xc454ee9b76c52f782a256af821b857ca6e125d1e3333bcede402fec2bed9600c"  # keccak("BaseRateUpdated(uint256)")


def build_calls(head, step, n):
    """先頭から後ろへ step ブロックずつ n 区間（重なりなし）。"""
    return [{"method": "eth_getLogs", "params": [{"topics": [TOPIC], "fromBlock": hex(head - (i + 1) * step + 1), "toBlock": hex(head - i * step)}]}
            for i in range(n)]


def summarize(calls):
    """rpc_quick の答え → (読めた区間, 確かめられなかった空, {契約: [(ブロック, 取引, 率)]})。"""
    ok, unconf, by = 0, 0, collections.defaultdict(list)
    for c in calls:
        if not isinstance(c.get("result"), list):
            continue
        ok += 1
        unconf += 1 if c.get("unconfirmed_empty") else 0
        for lg in c["result"]:
            by[lg["address"]].append((int(lg["blockNumber"], 16), lg["transactionHash"], int(lg["data"], 16) / 1e18))
    return ok, unconf, dict(by)


def quick(chain, args):
    p = subprocess.run([sys.executable, "tools/rpc_quick.py", chain, *args], capture_output=True, text=True, encoding="utf-8")
    return json.loads(p.stdout)["calls"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chains")
    ap.add_argument("--step", type=int, default=5000)
    ap.add_argument("--n", type=int, default=12)
    a = ap.parse_args()
    for ch in a.chains.split(","):
        try:
            head = int(quick(ch, ["--call", "eth_blockNumber", "[]"])[0]["result"], 16)
            f = Path(tempfile.gettempdir()) / f"scout_baserate_{ch}.json"
            f.write_text(json.dumps({"chain": ch, "calls": build_calls(head, a.step, a.n)}), encoding="utf-8")
            ok, unconf, by = summarize(quick(ch, ["--file", str(f)]))
        except Exception as e:  # 読めないチェーンは 1 行で残して次へ
            print(f"{ch}: 読めない（{str(e)[:80]}）")
            continue
        print(f"{ch}: 先頭 {head}、読めた区間 {ok}/{a.n}（確かめられない空 {unconf}）、契約 {len(by)}")
        for addr, rows in sorted(by.items(), key=lambda x: -len(x[1])):
            print(f"  {addr} {len(rows)} 回 例 {rows[0][1]}（ブロック {rows[0][0]}、率 {rows[0][2]:.6f}）")


if __name__ == "__main__":
    main()

"""偵察役：印（イベントの署名）を番地を絞らずに、いくつものチェーンで後ろへ読む（2026-12-25 scout-fable-pc）。

なぜ：台帳（event_ledger）に無い印（例：Ajna の準備金の競売 ReserveAuction）は、契約の番地を知らないと探せない。
印の名前だけで「どのチェーンのどの契約で、何回、だれの取引で」出たかを一度に出す。
使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_topicsweep.py ethereum,base --sig "ReserveAuction(uint256,uint256,uint256)" [--sig ...] [--step 5000] [--n 12] [--json 出力先]
広い範囲は --request <prefix> --head <先頭> --span <ブロック数> で requests/rpc に依頼を書く（チェーンは 1 つ）。
読むだけ。tools/rpc_quick.py（公開 RPC・1 回 60 呼び出しまで）を通す。読めなかった区間・確かめられない空の数も出す。
"""
import argparse
import collections
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def topic(sig):
    from eth_hash.auto import keccak
    return "0x" + keccak(sig.encode()).hex()


def build_calls(head, step, n, topics):
    """先頭から後ろへ step ブロックずつ n 区間（重なりなし）。topics は「どれか」で引く。"""
    return [{"method": "eth_getLogs", "params": [{"topics": [list(topics)], "fromBlock": hex(head - (i + 1) * step + 1), "toBlock": hex(head - i * step)}]}
            for i in range(n)]


def summarize(calls):
    """rpc_quick の答え → (読めた区間, 確かめられなかった空, {(契約, 印): [(ブロック, 取引, data)]})。"""
    ok, unconf, by = 0, 0, collections.defaultdict(list)
    for c in calls:
        if not isinstance(c.get("result"), list):
            continue
        ok += 1
        unconf += 1 if c.get("unconfirmed_empty") else 0
        for lg in c["result"]:
            by[(lg["address"], lg["topics"][0])].append((int(lg["blockNumber"], 16), lg["transactionHash"], lg.get("data", "0x")))
    return ok, unconf, dict(by)


def quick(chain, args):
    p = subprocess.run([sys.executable, "tools/rpc_quick.py", chain, *args], capture_output=True, text=True, encoding="utf-8")
    return json.loads(p.stdout)["calls"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chains")
    ap.add_argument("--sig", action="append", required=True)
    ap.add_argument("--step", type=int, default=5000)
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--json", default="")
    ap.add_argument("--request", default="", help="公開 RPC で読まず、requests/rpc/<prefix>-<chain>.json に依頼を書く（--head と --span が要る）")
    ap.add_argument("--head", type=int, default=0)
    ap.add_argument("--span", type=int, default=0, help="先頭から後ろへ読むブロック数（依頼のとき。30 万ブロックずつに分ける）")
    a = ap.parse_args()
    names = {topic(s): s for s in a.sig}
    out = {}
    if a.request:
        ch = a.chains
        n = -(-a.span // 300000)
        calls = build_calls(a.head, 300000, n, names)
        Path(f"requests/rpc/{a.request}-{ch}.json").write_text(json.dumps({"id": f"{a.request}-{ch}", "by": "scout", "why": "印を番地なしで読む：" + " / ".join(a.sig), "chain": ch, "calls": calls}, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{ch}: 依頼 {n} 区間（{a.head - n * 300000 + 1}〜{a.head}）")
        return
    for ch in a.chains.split(","):
        try:
            head = int(quick(ch, ["--call", "eth_blockNumber", "[]"])[0]["result"], 16)
            f = Path(tempfile.gettempdir()) / f"scout_topicsweep_{ch}.json"
            f.write_text(json.dumps({"chain": ch, "calls": build_calls(head, a.step, a.n, names)}), encoding="utf-8")
            ok, unconf, by = summarize(quick(ch, ["--file", str(f)]))
        except Exception as e:  # 読めないチェーンは 1 行で残して次へ
            print(f"{ch}: 読めない（{str(e)[:80]}）")
            continue
        print(f"{ch}: 先頭 {head}、読めた区間 {ok}/{a.n}（確かめられない空 {unconf}）、契約×印 {len(by)}")
        for (addr, t0), rows in sorted(by.items(), key=lambda x: -len(x[1])):
            print(f"  {addr} {names.get(t0, t0)[:28]} {len(rows)} 回 例 {rows[0][1]}（ブロック {rows[0][0]}）")
        out[ch] = {"head": head, "ok": ok, "unconfirmed_empty": unconf,
                   "hits": [{"addr": k[0], "sig": names.get(k[1], k[1]), "rows": v} for k, v in by.items()]}
    if a.json:
        Path(a.json).write_text(json.dumps(out), encoding="utf-8")


if __name__ == "__main__":
    main()

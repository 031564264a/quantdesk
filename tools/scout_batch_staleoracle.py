"""偵察役：台帳（wiki status/event_ledger.json）の Aave 型の Pool の値段の係に getAssetPrice を流し、取り消すものを並べる（12-24 scout-fable-pc）。

なぜ：Core の Colend は値段が Pyth の押し込み式で、だれも押さない間は清算が 0 件に見えていた（notes/protocols/core-colend.md）。
係が 0x19abf40e（StalePrice）などで取り消す市場は、「値段を押す＋清算」を 1 取引に入れる人が居なければ割れた借り手が残る。
読むだけ。RPC は tools/rpc_quick.py（公開ノード・1 回 60 呼び出しまで）を通す。チェーンごとに 3 回呼ぶ。

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_staleoracle.py [--chains core,mantle] [--pool core:0x…]
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SEL_PROVIDER_V3, SEL_PROVIDER_V2, SEL_ORACLE, SEL_LIST, SEL_PRICE = "0x0542975c", "0xfe65acfe", "0xfca513a8", "0xd1946dbc", "0xb3596f07"


def call(to, data):
    return {"method": "eth_call", "params": [{"to": to, "data": data}, "latest"]}


def addr_of(word):
    """32 バイトの戻り値から番地。番地でなければ None。"""
    if not isinstance(word, str) or len(word) != 66 or int(word, 16) == 0 or word[2:26] != "0" * 24:
        return None
    return "0x" + word[26:]


def first_reserves(listing, n=2):
    """getReservesList() の戻り値から先頭 n 個の番地。"""
    if not isinstance(listing, str) or len(listing) < 2 + 64 * 3:
        return []
    h = listing[2:]
    cnt = int(h[64:128], 16)
    return ["0x" + h[128 + 64 * i + 24:128 + 64 * (i + 1)] for i in range(min(cnt, n))]


def verdict(prices):
    """値段の読み取り結果（文字列か、エラーの dict）の並びから判定。"""
    errs = [p for p in prices if not isinstance(p, str)]
    if not prices:
        return "読めない", ""
    if not errs:
        return ("値段 0" if all(int(p, 16) == 0 for p in prices) else "動いている"), ""
    data = next((e.get("data") for e in errs if isinstance(e, dict) and e.get("data")), "") or ""
    if data.startswith("0x19abf40e"):
        return "止まっている（Pyth の StalePrice）", data[:10]
    return "取り消し", (data[:10] or json.dumps(errs[0], ensure_ascii=False)[:60])


def run(chain, calls):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf8") as fh:
        json.dump({"chain": chain, "calls": calls}, fh)
        path = fh.name
    try:
        out = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", path], capture_output=True, text=True, encoding="utf8", timeout=90).stdout
        return [c.get("result") if c.get("result") is not None else c.get("error") for c in json.loads(out)["calls"]]
    except Exception:  # noqa: BLE001  読めないチェーンは「読めない」と書く
        return [None] * len(calls)
    finally:
        os.unlink(path)


def scan_chain(chain, pools):
    o = run(chain, [c for p in pools for c in (call(p, SEL_PROVIDER_V3), call(p, SEL_PROVIDER_V2), call(p, SEL_LIST))])
    prov = [addr_of(o[3 * i]) or addr_of(o[3 * i + 1]) for i in range(len(pools))]
    res = [first_reserves(o[3 * i + 2]) for i in range(len(pools))]
    live = [i for i in range(len(pools)) if prov[i] and res[i]]
    o2 = run(chain, [call(prov[i], SEL_ORACLE) for i in live]) if live else []
    orc = {i: addr_of(x) for i, x in zip(live, o2)}
    calls, idx = [], []
    for i in live:
        if orc.get(i):
            for r in res[i]:
                calls.append(call(orc[i], SEL_PRICE + r[2:].rjust(64, "0")))
                idx.append(i)
    o3 = run(chain, calls) if calls else []
    rows = []
    for i, p in enumerate(pools):
        prices = [x for j, x in zip(idx, o3) if j == i and x is not None]
        v, why = verdict(prices) if orc.get(i) else ("読めない", "")
        rows.append((chain, p, orc.get(i) or "", v, why))
    return rows


def ledger_pools(ref="origin/wiki"):
    raw = subprocess.run(["git", "-C", ROOT, "show", ref + ":status/event_ledger.json"], capture_output=True).stdout
    out = {}
    for r in json.loads(raw.decode("utf8")).get("top", []):
        if str(r.get("sig", "")).startswith("aave"):
            out.setdefault(r["chain"], []).append(r["addr"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chains", default="")
    ap.add_argument("--pool", action="append", default=[], help="chain:0x…（台帳に無い Pool を足す）")
    a = ap.parse_args()
    pools = ledger_pools()
    for x in a.pool:
        c, p = x.split(":")
        pools.setdefault(c, []).append(p.lower())
    if a.chains:
        pools = {c: v for c, v in pools.items() if c in a.chains.split(",")}
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(lambda kv: scan_chain(kv[0], sorted(set(kv[1]))), pools.items()))
    print("| チェーン | Pool | 値段の係 | 判定 | 取り消しの中身 |\n|---|---|---|---|---|")
    for rows in res:
        for r in rows:
            print("| " + " | ".join(r) + " |")


if __name__ == "__main__":
    main()

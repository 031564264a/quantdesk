"""公開の接続先が断る古い記録を、サーバーの中継（research レーン）に頼む依頼ファイルを作る（2026-12-25 オーナー「サーバーの中継を調査に使っていい」）。

対象＝借り手が見つからない aave_v2・aave_v3。資産ごとに最後に動いた時刻（getReserveData の 7 番目）をブロックに直し、
その手前 SPAN ブロックの Borrow の記録だけを読む。使い方：python coverage/relay_ask.py <依頼の名前の頭>
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import Evm, addr_word, load, pad_addr, word
from liq_borrowers import T_V2, T_V3, block_at
from liq_scan import arr_addrs, u

SPAN = 100_000


def one(m, conn):
    e, v3 = Evm([h["url"] for h in conn[m["chain"]]["http_ok"]]), m["family"] == "aave_v3"
    top, out = e.block_number(), []
    ok, rl = u(e, m["contract"], "getReservesList()")
    for a in arr_addrs(rl) if ok is True else []:
        ok, rd = u(e, m["contract"], "getReserveData(address)", pad_addr(a))
        if ok is not True or not word(rd, 6):
            continue
        ok, ts = u(e, addr_word(rd, 10 if v3 else 9), "totalSupply()")
        if ok is not True or not word(ts, 0):
            continue
        b = block_at(e, word(rd, 6), top)
        out.append({"method": "eth_getLogs", "params": [{"address": m["contract"], "topics": [T_V3 if v3 else T_V2, "0x" + pad_addr(a)],
                                                         "fromBlock": hex(max(0, b - SPAN)), "toBlock": hex(b)}]})
    return m, out


def main(prefix):
    rel = {f"eip155:{x['chain_id']}": x["name"] for x in load("relay_public_rpcs.json", [])}
    conn = load("conn.json", {})
    todo = [m for m in load("liq_borrowers.round2.json")["markets"] if m["status"] == "unexplored" and not m.get("target") and m["family"].startswith("aave") and m["chain"] in rel]
    by = {}
    with ThreadPoolExecutor(8) as ex:
        for m, calls in ex.map(lambda x: one(x, conn), todo):
            print(m["chain_name"], m["contract"], len(calls))
            by.setdefault(rel[m["chain"]], []).extend(calls)
    for ch, calls in by.items():
        if calls:
            i = f"{prefix}-{ch}"
            Path("requests/rpc", i + ".json").write_text(json.dumps({"id": i, "by": "chat-pc", "why": "網羅調査：清算の試算の相手にする、借入のある実在の口座を Borrow の記録から探す（読むだけ）",
                                                                     "chain": ch, "calls": calls}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            print(i, len(calls))


if __name__ == "__main__":
    main(sys.argv[1])

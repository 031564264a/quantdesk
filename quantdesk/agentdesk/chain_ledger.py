"""チェーン台帳：「実際に稼いでいる主体」を探すための記録。

方針（参考記事）：0 から手法を発明せず、稼いでいる主体から吸収する。
まずは清算を対象に、Ethereum・Arbitrum・Base の主要な貸付プロトコルの清算イベントを
毎時取り込み、「誰が・どの市場で・何回・どれだけのガスで」清算しているかを記録する。

使い方:
  python -m quantdesk.agentdesk.chain_ledger ingest            # 毎時（systemd timer）
  python -m quantdesk.agentdesk.chain_ledger earners --days 7  # 稼いでいる主体の一覧
  python -m quantdesk.agentdesk.chain_ledger markets --days 7  # 市場ごとの競争の度合い

RPC は中継の research レーンだけを使う（本番・paper の邪魔をしない）。
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from collections import defaultdict
from pathlib import Path

import requests
from Crypto.Hash import keccak

RELAY = os.environ.get("RELAY", "http://127.0.0.1:8545")
DB = Path(os.environ.get("LEDGER_DB", "state/ledger.db"))
# チェーンごとの「1回で遡る最大ブロック数」と「1回の eth_getLogs の幅」。
# Ethereum の公開ノードは約1日より古い範囲を読めない（wiki「無料RPCの過去ログ制限」）ので 6000 に抑える。
CHAIN_LIMITS = {
    "ethereum": {"lookback": 6000, "chunk": 1000},
    "arbitrum": {"lookback": 20000, "chunk": 5000},
    "base": {"lookback": 20000, "chunk": 2000},
}


def topic(sig: str) -> str:
    h = keccak.new(digest_bits=256)
    h.update(sig.encode())
    return "0x" + h.hexdigest()


AAVE_LIQ = topic("LiquidationCall(address,address,address,uint256,uint256,address,bool)")
MORPHO_LIQ = topic("Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)")

# 監視する市場。アドレスは各プロトコルの公式ドキュメントに載っているもの。
SOURCES = [
    {"chain": "ethereum", "protocol": "aave_v3", "address": "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2", "topic": AAVE_LIQ},
    {"chain": "arbitrum", "protocol": "aave_v3", "address": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "topic": AAVE_LIQ},
    {"chain": "base", "protocol": "aave_v3", "address": "0xA238Dd80C259a72e81d7e4664a9801593F98d1c5", "topic": AAVE_LIQ},
    {"chain": "ethereum", "protocol": "morpho_blue", "address": "0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb", "topic": MORPHO_LIQ},
    {"chain": "base", "protocol": "morpho_blue", "address": "0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb", "topic": MORPHO_LIQ},
]

SCHEMA = """
create table if not exists events(
  chain text, protocol text, block integer, ts integer, tx text, log_index integer,
  market text, collateral text, debt text, borrower text,
  repaid integer, seized integer, liquidator text, sender text, to_addr text,
  gas_wei integer, primary key(chain, tx, log_index));
create table if not exists cursors(chain text, protocol text, address text, last_block integer,
  primary key(chain, protocol, address));
"""


class RPCError(RuntimeError):
    pass


def rpc(chain: str, method: str, params: list, tries: int = 6):
    url = f"{RELAY}/research/{chain}"
    for i in range(tries):
        r = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=60)
        j = r.json()
        if "error" not in j:
            return j["result"]
        if "no capacity" in str(j["error"]) and i < tries - 1:
            time.sleep(5 * (i + 1))
            continue
        raise RPCError(str(j["error"]))


def addr(word: str) -> str:
    return "0x" + word[-40:]


def words(data: str) -> list[str]:
    d = data[2:]
    return [d[i:i + 64] for i in range(0, len(d), 64)]


def parse(src: dict, lg: dict) -> dict:
    t = lg["topics"]
    w = words(lg["data"])
    if src["protocol"] == "aave_v3":
        return {"market": "", "collateral": addr(t[1]), "debt": addr(t[2]), "borrower": addr(t[3]),
                "repaid": int(w[0], 16), "seized": int(w[1], 16), "liquidator": addr(w[2])}
    # morpho_blue: id, caller, borrower が topics。data = repaidAssets, repaidShares, seizedAssets, badDebt...
    return {"market": t[1], "collateral": "", "debt": "", "borrower": addr(t[3]),
            "repaid": int(w[0], 16), "seized": int(w[2], 16), "liquidator": addr(t[2])}


def get_logs(src: dict, frm: int, to: int) -> list[dict]:
    """範囲が広すぎると断られるので、断られたら半分にして読み直す。"""
    out, start, step = [], frm, CHAIN_LIMITS[src["chain"]]["chunk"]
    while start <= to:
        end = min(to, start + step - 1)
        try:
            out += rpc(src["chain"], "eth_getLogs", [{"address": src["address"], "topics": [src["topic"]],
                                                     "fromBlock": hex(start), "toBlock": hex(end)}])
            start = end + 1
            time.sleep(0.3)
        except RPCError as e:
            if "Archive" in str(e):  # 古すぎる範囲は読めないので、その分は飛ばす
                start = end + 1
                continue
            if step <= 10:
                raise
            step = max(10, step // 2)
            print(f"  {src['chain']}/{src['protocol']}: 範囲を {step} に縮小（{str(e)[:80]}）", file=sys.stderr)
    return out


def ingest(con: sqlite3.Connection) -> dict:
    summary = {}
    heads = {}
    for src in SOURCES:
        key = f"{src['chain']}/{src['protocol']}"
        try:
            if src["chain"] not in heads:
                heads[src["chain"]] = int(rpc(src["chain"], "eth_blockNumber", []), 16)
            head = heads[src["chain"]]
            row = con.execute("select last_block from cursors where chain=? and protocol=? and address=?",
                              (src["chain"], src["protocol"], src["address"])).fetchone()
            # 初回は直近の範囲だけ（無料 RPC は古いログを読めない：wiki「無料RPCの過去ログ制限」）
            lookback = CHAIN_LIMITS[src["chain"]]["lookback"]
            frm = max((row[0] + 1) if row else 0, head - lookback)
            if frm > head:
                summary[key] = 0
                continue
            logs = get_logs(src, frm, head)
            ts_cache: dict[int, int] = {}
            for lg in logs:
                bn = int(lg["blockNumber"], 16)
                if bn not in ts_cache:
                    ts_cache[bn] = int(rpc(src["chain"], "eth_getBlockByNumber", [hex(bn), False])["timestamp"], 16)
                rc = rpc(src["chain"], "eth_getTransactionReceipt", [lg["transactionHash"]])
                gas = int(rc["gasUsed"], 16) * int(rc.get("effectiveGasPrice", "0x0"), 16)
                ev = parse(src, lg)
                con.execute("insert or ignore into events values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (src["chain"], src["protocol"], bn, ts_cache[bn], lg["transactionHash"],
                             int(lg["logIndex"], 16), ev["market"], ev["collateral"], ev["debt"], ev["borrower"],
                             str(ev["repaid"]), str(ev["seized"]), ev["liquidator"].lower(),
                             rc["from"].lower(), (rc.get("to") or "").lower(), str(gas)))
            con.execute("insert or replace into cursors values(?,?,?,?)",
                        (src["chain"], src["protocol"], src["address"], head))
            con.commit()
            summary[key] = len(logs)
        except Exception as e:  # 1つの市場の失敗で全体を止めない
            summary[key] = f"error: {str(e)[:120]}"
    return summary


def earners(con: sqlite3.Connection, days: float) -> list[dict]:
    since = int(time.time() - days * 86400)
    rows = con.execute("""select chain, protocol, sender, count(*), count(distinct to_addr),
                                 sum(cast(gas_wei as real))/1e18
                          from events where ts>=? group by chain, protocol, sender
                          order by count(*) desc""", (since,)).fetchall()
    return [{"chain": c, "protocol": p, "sender": s, "liquidations": n, "contracts": k, "gas_native": round(g, 6)}
            for c, p, s, n, k, g in rows]


def markets(con: sqlite3.Connection, days: float) -> list[dict]:
    """市場（チェーン×プロトコル×担保）ごとの競争の度合い。上位1者の占有率が高いほど独占、
    件数があるのに主体が少ない市場は「競争の少ない場所」の候補。"""
    since = int(time.time() - days * 86400)
    agg: dict[tuple, dict] = defaultdict(lambda: defaultdict(int))
    for c, p, m, col, s in con.execute(
            "select chain, protocol, market, collateral, sender from events where ts>=?", (since,)):
        agg[(c, p, m or col)][s] += 1
    out = []
    for (c, p, m), by in agg.items():
        n = sum(by.values())
        out.append({"chain": c, "protocol": p, "market": m, "liquidations": n, "senders": len(by),
                    "top_share": round(max(by.values()) / n, 2)})
    return sorted(out, key=lambda r: -r["liquidations"])


def main(argv=None):
    ap = argparse.ArgumentParser(prog="chain_ledger")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ingest")
    for name in ("earners", "markets"):
        s = sub.add_parser(name)
        s.add_argument("--days", type=float, default=7)
        s.add_argument("--limit", type=int, default=30)
    a = ap.parse_args(argv)
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    if a.cmd == "ingest":
        print(json.dumps(ingest(con), ensure_ascii=False))
    else:
        rows = (earners if a.cmd == "earners" else markets)(con, a.days)[:a.limit]
        print(json.dumps(rows, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

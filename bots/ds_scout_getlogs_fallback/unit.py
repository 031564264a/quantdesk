"""ds_scout_getlogs_fallback（scout）：広い範囲の eth_getLogs が失敗するチェーンでも、
直近の狭いブロック窓に落として Aave 系の清算（LiquidationCall）を拾い、
繰り返し清算しているアドレス（稼いでいる清算者）を見つける。自己完結。

- 読むのは中継の research レーンだけ（X-QD-Caller で名乗る）。
- 価格は coins.llama.fi の実価格、ガスは receipt の gasUsed × effectiveGasPrice × native 実価格。
- 外挿しない：観測できた窓の中の実測値だけを返す（過大評価を避ける）。
"""
import time

import requests

INTERVAL_SEC = 1200
ENABLED = True

RELAY = "http://127.0.0.1:8545/research"
CALLER = "ds_scout_getlogs_fallback"
HEADERS = {"X-QD-Caller": CALLER, "Content-Type": "application/json"}

# Aave v2/v3 共通の LiquidationCall(address,address,address,uint256,uint256,address,bool)
LIQ_TOPIC = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"

# 広い getLogs が失敗しやすい（または窓が制限される）チェーンをまず試す
CHAINS = ["bsc", "mantle", "polygon", "celo", "sonic", "linea", "gnosis", "scroll",
          "zksync", "metis", "fantom", "avalanche"]

LLAMA_CHAIN = {"bsc": "bsc", "mantle": "mantle", "polygon": "polygon", "celo": "celo",
               "sonic": "sonic", "linea": "linea", "gnosis": "gnosis", "scroll": "scroll",
               "zksync": "era", "metis": "metis", "fantom": "fantom", "avalanche": "avax"}

NATIVE_CG = {"bsc": "coingecko:binancecoin", "mantle": "coingecko:mantle",
             "polygon": "coingecko:matic-network", "celo": "coingecko:celo",
             "sonic": "coingecko:sonic-3", "linea": "coingecko:ethereum",
             "gnosis": "coingecko:xdai", "scroll": "coingecko:ethereum",
             "zksync": "coingecko:ethereum", "metis": "coingecko:metis-token",
             "fantom": "coingecko:fantom", "avalanche": "coingecko:avalanche-2"}

MAX_SPAN = 2000
MIN_SPAN = 100
MAX_LOGS_PER_CHAIN = 20
MAX_RECEIPTS_PER_CHAIN = 6
MAX_RECEIPTS_TOTAL = 24
MAX_EVENTS = 60
DEADLINE_SEC = 30


def rpc(chain, method, params, timeout=10):
    try:
        r = requests.post(f"{RELAY}/{chain}", headers=HEADERS, timeout=timeout,
                          json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        j = r.json()
    except Exception:
        raise RuntimeError("rpc_io")
    if not isinstance(j, dict) or "result" not in j:
        raise RuntimeError(str(j.get("error") if isinstance(j, dict) else j)[:180])
    return j["result"]


def llama_prices(keys):
    out = {}
    keys = list(dict.fromkeys(keys))
    for i in range(0, len(keys), 100):
        chunk = keys[i:i + 100]
        try:
            j = requests.get("https://coins.llama.fi/prices/current/" + ",".join(chunk), timeout=15).json()
        except Exception:
            continue
        for k, v in (j.get("coins") or {}).items():
            try:
                out[k] = float(v["price"])
            except Exception:
                pass
    return out


def token_decimals(chain, token):
    try:
        res = rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=6)
        if res and res != "0x":
            d = int(res, 16)
            if 0 <= d <= 36:
                return d
    except Exception:
        pass
    return 18


def step(state):
    t0 = time.time()
    errors = 0
    chains_ok = 0
    chains_err = 0
    blocks_scanned = 0
    logs_total = 0
    receipts_used = 0
    events = []

    for chain in CHAINS:
        if time.time() - t0 > DEADLINE_SEC or len(events) >= MAX_EVENTS:
            break
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception:
            chains_err += 1
            errors += 1
            continue

        span = MAX_SPAN
        logs = None
        for _ in range(5):
            frm = max(0, head - span + 1)
            try:
                logs = rpc(chain, "eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(head),
                                                   "topics": [LIQ_TOPIC]}])
                break
            except Exception:
                errors += 1
                span //= 2
                if span < MIN_SPAN:
                    logs = None
                    break
        if logs is None:
            chains_err += 1
            continue

        chains_ok += 1
        blocks_scanned += span
        logs_total += len(logs)
        logs = logs[:MAX_LOGS_PER_CHAIN]
        if not logs:
            continue

        rc_used_here = 0
        for lg in logs:
            if len(events) >= MAX_EVENTS:
                break
            try:
                topics = lg.get("topics") or []
                data = lg.get("data") or "0x"
                if data.startswith("0x"):
                    data = data[2:]
                if len(topics) < 3 or len(data) < 192:
                    continue
                ev = {
                    "chain": chain,
                    "tx": (lg.get("transactionHash") or "").lower(),
                    "pool": (lg.get("address") or "").lower(),
                    "coll": "0x" + topics[1][-40:].lower(),
                    "debt": "0x" + topics[2][-40:].lower(),
                    "debt_amt": int(data[0:64], 16),
                    "coll_amt": int(data[64:128], 16),
                    "liquidator": "0x" + data[152:192].lower(),
                    "from": None,
                    "gas_used": 0,
                    "gas_price_wei": 0,
                    "status": 1,
                }
            except Exception:
                errors += 1
                continue
            if ev["liquidator"] == "0x" + "0" * 40:
                ev["liquidator"] = None

            # receipt（ガスと from の実測）。上限つき。
            if ev["tx"] and rc_used_here < MAX_RECEIPTS_PER_CHAIN and receipts_used < MAX_RECEIPTS_TOTAL:
                rc_used_here += 1
                receipts_used += 1
                try:
                    rc = rpc(chain, "eth_getTransactionReceipt", [ev["tx"]])
                    ev["from"] = (rc.get("from") or "").lower()
                    ev["gas_used"] = int(rc.get("gasUsed") or "0x0", 16)
                    ev["gas_price_wei"] = int(rc.get("effectiveGasPrice") or rc.get("gasPrice") or "0x0", 16)
                    ev["status"] = int(rc.get("status") or "0x1", 16)
                except Exception:
                    errors += 1
            if ev["liquidator"] is None:
                ev["liquidator"] = ev["from"]
            if not ev["liquidator"] or len(ev["liquidator"]) != 42:
                continue
            if ev["status"] == 0:
                continue
            events.append(ev)

    # 実価格（担保・債務トークンと native）
    keys = []
    for ev in events:
        lc = LLAMA_CHAIN.get(ev["chain"], ev["chain"])
        keys.append(f"{lc}:{ev['coll']}")
        keys.append(f"{lc}:{ev['debt']}")
        cg = NATIVE_CG.get(ev["chain"])
        if cg:
            keys.append(cg)
    prices = llama_prices(keys)

    dec_cache = {}

    def dec(chain, tok):
        k = (chain, tok)
        if k not in dec_cache:
            dec_cache[k] = token_decimals(chain, tok)
        return dec_cache[k]

    opps = 0
    positive = 0
    est_net = 0.0
    unpriced = 0
    acc = {}

    for ev in events:
        if time.time() - t0 > DEADLINE_SEC + 10:
            break
        lc = LLAMA_CHAIN.get(ev["chain"], ev["chain"])
        pc = prices.get(f"{lc}:{ev['coll']}")
        pd = prices.get(f"{lc}:{ev['debt']}")
        cg = NATIVE_CG.get(ev["chain"])
        pn = prices.get(cg) if cg else None
        gas_usd = 0.0
        if pn and ev["gas_used"] and ev["gas_price_wei"]:
            gas_usd = ev["gas_used"] * ev["gas_price_wei"] / 1e18 * pn

        opps += 1
        if pc is None or pd is None:
            unpriced += 1
            profit = None
        else:
            coll_usd = ev["coll_amt"] / (10 ** dec(ev["chain"], ev["coll"])) * pc
            debt_usd = ev["debt_amt"] / (10 ** dec(ev["chain"], ev["debt"])) * pd
            profit = coll_usd - debt_usd - gas_usd
            est_net += profit
            if profit > 0:
                positive += 1

        key = (ev["chain"], ev["liquidator"])
        a = acc.get(key)
        if a is None:
            a = {"count": 0, "profit": 0.0, "gas_sum": 0.0, "gas_n": 0, "txs": [], "pools": {}}
            acc[key] = a
        a["count"] += 1
        if profit is not None:
            a["profit"] += profit
        if gas_usd > 0:
            a["gas_sum"] += gas_usd
            a["gas_n"] += 1
        a["pools"][ev["pool"]] = a["pools"].get(ev["pool"], 0) + 1
        if ev["tx"] and ev["tx"] not in a["txs"] and len(a["txs"]) < 3:
            a["txs"].append(ev["tx"])

    earners = []
    for (chain, addr), a in acc.items():
        pool = max(a["pools"], key=a["pools"].get) if a["pools"] else ""
        earners.append({
            "chain": chain,
            "address": addr,
            "contract": pool,
            "method": "Aave 系の清算（LiquidationCall）。狭い窓で観測した実測。利益＝担保受取×llama実価格−債務返済×同実価格−実測ガス",
            "count_24h": a["count"],
            "est_profit_usd_24h": round(a["profit"], 4),
            "gas_usd_avg": round(a["gas_sum"] / a["gas_n"], 6) if a["gas_n"] else 0.0,
            "speed_race": "unknown",
            "evidence_tx": a["txs"],
        })
    earners.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]

    return {"opportunities": opps, "est_net_usd": round(est_net, 4), "positive": positive,
            "errors": errors, "earners": earners, "earners_count": len(earners),
            "chains_ok": chains_ok, "chains_err": chains_err, "blocks_scanned": blocks_scanned,
            "logs_found": logs_total, "unpriced_events": unpriced, "sec": round(time.time() - t0, 2)}

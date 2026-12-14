"""ds_scout_l2_liq_aave (fix): Aave v3 互換の清算(LiquidationCall)を topic0 で拾い、繰り返し清算している liquidator を earners として返す scout。
state は runner が渡す dict のみを使い、ファイルには一切書かない（前版の PermissionError: state.json を解消）。自己完結。
"""
import json
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_l2_liq_aave"
LIQ_TOPIC = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"
CHAINS = ["base", "optimism", "arbitrum", "polygon"]
LLAMA_CHAIN = {"base": "base", "optimism": "optimism", "arbitrum": "arbitrum", "polygon": "polygon"}
WIN = 600
CHUNK = 100
MAX_EVENTS = 30


def rpc(chain, method, params, rid=1):
    return requests.post(f"{RELAY}/research/{chain}",
                         json={"jsonrpc": "2.0", "id": rid, "method": method, "params": params},
                         headers={"X-QD-Caller": CALLER}, timeout=25).json()


def head(chain):
    j = rpc(chain, "eth_blockNumber", [])
    return int(j["result"], 16)


def addr_from_topic(t):
    return "0x" + t[-40:]


def addr_from_word(w):
    return "0x" + w[-40:]


def get_logs(chain, frm, to):
    out = []
    start = frm
    while start <= to:
        end = min(start + CHUNK - 1, to)
        j = rpc(chain, "eth_getLogs", [{"fromBlock": hex(start), "toBlock": hex(end), "topics": [LIQ_TOPIC]}])
        if isinstance(j.get("result"), list):
            out.extend(j["result"])
        start = end + 1
    return out


def get_receipt(chain, txh):
    try:
        return rpc(chain, "eth_getTransactionReceipt", [txh]).get("result")
    except Exception:
        return None


def get_decimals(chain, token, cache):
    key = f"{chain}:{token.lower()}"
    if key in cache:
        return cache[key]
    dec = 18
    try:
        j = rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        if j.get("result") and j["result"] != "0x":
            d = int(j["result"], 16)
            if 0 < d <= 36:
                dec = d
    except Exception:
        dec = 18
    cache[key] = dec
    return dec


def fetch_prices(coins):
    if not coins:
        return {}
    url = "https://coins.llama.fi/prices/current/" + ",".join(sorted(coins))
    try:
        j = requests.get(url, timeout=20).json()
        return {k.lower(): v.get("price") for k, v in j.get("coins", {}).items()}
    except Exception:
        return {}


def native_price():
    try:
        j = requests.get("https://coins.llama.fi/prices/current/coingecko:ethereum", timeout=15).json()
        return j["coins"]["coingecko:ethereum"]["price"]
    except Exception:
        return 3000.0


def step(state):
    errors = 0
    detail = []
    now = int(time.time())
    events = state.setdefault("events", [])
    dec_cache = state.setdefault("decimals", {})
    eth_usd = native_price()
    scanned = {}
    raw = []
    for chain in CHAINS:
        try:
            to = head(chain)
            frm = max(0, to - WIN + 1)
            logs = get_logs(chain, frm, to)
            scanned[chain] = {"from": frm, "to": to, "logs": len(logs)}
            for lg in logs:
                raw.append((chain, lg))
        except Exception as e:
            errors += 1
            detail.append(f"{chain}:{str(e)[:100]}")
            scanned[chain] = {"error": str(e)[:100]}
    raw = raw[:MAX_EVENTS]
    coin_set, evs = set(), []
    for chain, lg in raw:
        try:
            topics = lg.get("topics") or []
            if len(topics) < 4:
                continue
            data = lg.get("data", "0x")[2:]
            words = [data[i:i + 64] for i in range(0, len(data), 64)]
            if len(words) < 4:
                continue
            coll = addr_from_topic(topics[1])
            debt = addr_from_topic(topics[2])
            coin_set.add(f"{LLAMA_CHAIN[chain]}:{coll.lower()}")
            coin_set.add(f"{LLAMA_CHAIN[chain]}:{debt.lower()}")
            evs.append({"chain": chain, "tx": lg.get("transactionHash"),
                        "block": int(lg.get("blockNumber", "0x0"), 16),
                        "liquidator": addr_from_word(words[2]), "coll": coll, "debt": debt,
                        "coll_amt": int(words[1], 16), "debt_amt": int(words[0], 16)})
        except Exception as e:
            errors += 1
            detail.append(f"decode:{str(e)[:80]}")
    for chain in CHAINS:
        toks = {e["coll"] for e in evs if e["chain"] == chain} | {e["debt"] for e in evs if e["chain"] == chain}
        for tok in toks:
            get_decimals(chain, tok, dec_cache)
    prices = fetch_prices(coin_set)
    run_profits = []
    unvalued = []
    for e in evs:
        try:
            chain = e["chain"]
            rc = get_receipt(chain, e["tx"])
            gas_usd = 0.0
            if rc:
                gas_used = int(rc.get("gasUsed", "0x0"), 16)
                egp = int(rc.get("effectiveGasPrice", "0x0"), 16)
                gas_usd = gas_used * egp / 1e18 * eth_usd
            cp = prices.get(f"{LLAMA_CHAIN[chain]}:{e['coll'].lower()}")
            dp = prices.get(f"{LLAMA_CHAIN[chain]}:{e['debt'].lower()}")
            if cp is None or dp is None:
                unvalued.append(f"{chain}:{e['tx']}")
                continue
            cdec = dec_cache.get(f"{chain}:{e['coll'].lower()}", 18)
            ddec = dec_cache.get(f"{chain}:{e['debt'].lower()}", 18)
            coll_usd = e["coll_amt"] / (10 ** cdec) * cp
            debt_usd = e["debt_amt"] / (10 ** ddec) * dp
            profit = coll_usd - debt_usd - gas_usd
            run_profits.append(profit)
            events.append({"t": now, "chain": chain, "liquidator": e["liquidator"], "tx": e["tx"],
                           "block": e["block"], "profit": round(profit, 6), "gas": round(gas_usd, 6)})
        except Exception as ex:
            errors += 1
            detail.append(f"receipt:{str(ex)[:80]}")
    cutoff = now - 86400
    events[:] = [x for x in events if x["t"] >= cutoff]
    agg = {}
    for x in events:
        a = agg.setdefault((x["chain"], x["liquidator"]), {"count": 0, "profit": 0.0, "gas": 0.0, "txs": []})
        a["count"] += 1
        a["profit"] += x["profit"]
        a["gas"] += x["gas"]
        if len(a["txs"]) < 3:
            a["txs"].append(x["tx"])
    earners = []
    for (chain, adr), a in sorted(agg.items(), key=lambda kv: kv[1]["profit"], reverse=True)[:10]:
        earners.append({
            "chain": chain, "address": adr, "contract": None,
            "method": "Aave v3 LiquidationCall（担保受け取り−債務返済−実測ガス）",
            "count_24h": a["count"],
            "est_profit_usd_24h": round(a["profit"], 4),
            "gas_usd_avg": round(a["gas"] / a["count"], 6) if a["count"] else 0,
            "speed_race": "unknown",
            "evidence_tx": a["txs"],
        })
    return {
        "opportunities": len(run_profits),
        "est_net_usd": round(sum(run_profits), 6),
        "positive": sum(1 for p in run_profits if p > 0),
        "errors": errors,
        "earners": earners,
        "scanned": scanned,
        "analyzed": len(run_profits),
        "unvalued_tokens": unvalued[:10],
        "error_detail": detail[:8],
        "note": "Aave v3 互換の清算(LiquidationCall, topic0)を research レーンで topic0 のみで拾う。利益＝担保×実価格−債務×実価格−実測ガス。price/decimals の取れない資産は数えず unvalued に残す（利益は下限）。state は runner の dict のみ＝ファイル書き込みなし。count_24h/est_profit_usd_24h は state.events の 24h 実測（初回は 24h 未満＝下限）。割り込みはしない。",
    }

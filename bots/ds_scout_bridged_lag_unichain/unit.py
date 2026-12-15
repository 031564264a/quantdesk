"""ds_scout_bridged_lag_unichain: unichain のブリッジ資産の mint と DEX 取引から稼ぎ手を探す scout。"""
import requests
from collections import defaultdict

INTERVAL_SEC = 600
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CHAIN = "unichain"
CALLER = "ds_scout_bridged_lag_unichain"
WINDOW_BLOCKS = 60
MAX_TXS = 20
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO = "0x0000000000000000000000000000000000000000000000000000000000000000"


def rpc(method, params, err):
    try:
        r = requests.post(
            f"{RELAY}/research/{CHAIN}",
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
            headers={"X-QD-Caller": CALLER},
            timeout=20,
        )
        j = r.json()
        if "error" in j:
            err[0] += 1
            return None
        return j.get("result")
    except Exception:
        err[0] += 1
        return None


def eth_usd(cache):
    key = "coingecko:ethereum"
    if key in cache:
        return cache[key]
    try:
        j = requests.get(f"https://coins.llama.fi/prices/current/{key}", timeout=10).json()
        p = j.get("coins", {}).get(key, {}).get("price")
        cache[key] = p
        return p
    except Exception:
        cache[key] = None
        return None


def fetch_prices(tokens, cache):
    need = []
    for t in tokens:
        k = f"{CHAIN}:{t}"
        if k not in cache:
            need.append(t)
    need = need[:50]
    if not need:
        return
    url = "https://coins.llama.fi/prices/current/" + ",".join(f"{CHAIN}:{t}" for t in need)
    try:
        j = requests.get(url, timeout=15).json()
        coins = j.get("coins", {})
        for t in need:
            k = f"{CHAIN}:{t}"
            cache[k] = coins.get(k, {}).get("price")
    except Exception:
        for t in need:
            cache[f"{CHAIN}:{t}"] = None


def token_decimals(token, cache, err):
    if token in cache:
        return cache[token]
    res = rpc("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], err)
    d = 18
    if res and res != "0x":
        try:
            d = int(res, 16)
        except Exception:
            d = 18
    cache[token] = d
    return d


def step(state):
    err = [0]
    price_cache = state.setdefault("price_cache", {})
    dec_cache = state.setdefault("dec_cache", {})
    bn = rpc("eth_blockNumber", [], err)
    if not bn:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": err[0], "reason": "no_block"}
    latest = int(bn, 16)
    start = max(0, latest - WINDOW_BLOCKS + 1)
    b1 = rpc("eth_getBlockByNumber", [hex(start), False], err)
    b2 = rpc("eth_getBlockByNumber", [hex(latest), False], err)
    window_sec = 60.0
    try:
        if b1 and b2 and b1.get("timestamp") and b2.get("timestamp"):
            t1 = int(b1["timestamp"], 16)
            t2 = int(b2["timestamp"], 16)
            window_sec = max(1.0, float(t2 - t1))
    except Exception:
        window_sec = 60.0
    scale = 86400.0 / window_sec

    mints = rpc("eth_getLogs", [{"fromBlock": hex(start), "toBlock": hex(latest), "topics": [TRANSFER, ZERO]}], err)
    tokens = []
    if mints:
        seen_t = set()
        for lg in mints[:200]:
            a = (lg.get("address") or "").lower()
            if a and a not in seen_t:
                seen_t.add(a)
                tokens.append(a)
            if len(tokens) >= 5:
                break

    tx_hashes = []
    if tokens:
        tlogs = rpc("eth_getLogs", [{"fromBlock": hex(start), "toBlock": hex(latest), "address": tokens, "topics": [TRANSFER]}], err)
        if tlogs:
            seen_h = set()
            for lg in tlogs:
                h = (lg.get("transactionHash") or "").lower()
                if h and h not in seen_h:
                    seen_h.add(h)
                    tx_hashes.append(h)
                if len(tx_hashes) >= MAX_TXS:
                    break

    if not tx_hashes:
        return {
            "opportunities": 0,
            "est_net_usd": 0.0,
            "positive": 0,
            "errors": err[0],
            "chain": CHAIN,
            "head_block": latest,
            "window_blocks": WINDOW_BLOCKS,
            "window_sec": round(window_sec, 1),
            "scale_to_24h": round(scale, 2),
            "bridged_tokens": tokens,
            "candidate_txs": 0,
            "priced_txs": 0,
            "earners": [],
            "exploration_only": True,
        }

    eth_p = eth_usd(price_cache) or 0.0
    rows = []
    all_tokens = set()
    for h in tx_hashes:
        rc = rpc("eth_getTransactionReceipt", [h], err)
        if not rc:
            continue
        tx = rpc("eth_getTransactionByHash", [h], err)
        if not tx:
            continue
        frm = (tx.get("from") or "").lower()
        to = (tx.get("to") or "").lower()
        if not frm:
            continue
        net = defaultdict(int)
        for lg in rc.get("logs", []):
            topics = lg.get("topics", [])
            if len(topics) < 3:
                continue
            if topics[0].lower() != TRANSFER:
                continue
            data = lg.get("data") or "0x"
            if data == "0x":
                continue
            try:
                val = int(data, 16)
            except Exception:
                continue
            from_t = "0x" + topics[1][-40:].lower()
            to_t = "0x" + topics[2][-40:].lower()
            token = (lg.get("address") or "").lower()
            if from_t == frm:
                net[token] -= val
            if to_t == frm:
                net[token] += val
        for t, v in net.items():
            if v:
                all_tokens.add(t)
        rows.append({"h": h, "rc": rc, "tx": tx, "frm": frm, "to": to, "net": dict(net)})

    fetch_prices(all_tokens, price_cache)

    per_addr = defaultdict(lambda: {"count": 0, "profit": 0.0, "positive": 0, "gas": [], "txs": [], "contract": None, "selector": None})
    priced = 0
    for row in rows:
        net_usd = 0.0
        for token, amt in row["net"].items():
            if amt == 0:
                continue
            p = price_cache.get(f"{CHAIN}:{token}")
            if p is None:
                continue
            d = token_decimals(token, dec_cache, err)
            net_usd += amt / (10 ** d) * p
        rc = row["rc"]
        try:
            gas_used = int(rc.get("gasUsed", "0x0"), 16)
            eff = int(rc.get("effectiveGasPrice", "0x0"), 16)
            gas_usd = gas_used * eff / 1e18 * eth_p
        except Exception:
            gas_usd = 0.0
        try:
            value = int(row["tx"].get("value", "0x0"), 16)
            native_usd = value / 1e18 * eth_p
        except Exception:
            native_usd = 0.0
        profit = net_usd - gas_usd - native_usd
        priced += 1
        a = per_addr[row["frm"]]
        a["count"] += 1
        a["profit"] += profit
        if profit > 0:
            a["positive"] += 1
        a["gas"].append(gas_usd)
        if len(a["txs"]) < 5:
            a["txs"].append(row["h"])
        if a["contract"] is None:
            a["contract"] = row["to"]
        if a["selector"] is None:
            inp = row["tx"].get("input") or "0x"
            a["selector"] = inp[:10]

    earners = []
    for addr, a in sorted(per_addr.items(), key=lambda kv: kv[1]["profit"], reverse=True)[:10]:
        if a["count"] < 1:
            continue
        gas_avg = sum(a["gas"]) / len(a["gas"]) if a["gas"] else 0.0
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": a["contract"] or "",
            "method": f"bridged-asset-lag: 0x0 mint のブリッジ資産を含む tx の送信者純益（ERC20 正味×DefiLlama 実価格 − ネイティブ送付 − 実測ガス）。selector {a['selector']}",
            "count_24h": round(a["count"] * scale, 2),
            "est_profit_usd_24h": round(a["profit"] * scale, 4),
            "gas_usd_avg": round(gas_avg, 6),
            "speed_race": "unknown",
            "evidence_tx": a["txs"][:3],
            "count_window": a["count"],
            "est_profit_usd_window": round(a["profit"], 4),
            "positive_share": round(a["positive"] / a["count"], 3) if a["count"] else 0.0,
        })

    opportunities = len(earners)
    est_window = sum(e["est_profit_usd_window"] for e in earners if e["est_profit_usd_window"] > 0)
    positive = sum(1 for e in earners if e["est_profit_usd_window"] > 0)

    return {
        "opportunities": opportunities,
        "est_net_usd": round(est_window, 4),
        "positive": positive,
        "errors": err[0],
        "chain": CHAIN,
        "head_block": latest,
        "window_blocks": WINDOW_BLOCKS,
        "window_sec": round(window_sec, 1),
        "scale_to_24h": round(scale, 2),
        "bridged_tokens": tokens,
        "candidate_txs": len(tx_hashes),
        "priced_txs": priced,
        "earners": earners,
        "exploration_only": True,
    }

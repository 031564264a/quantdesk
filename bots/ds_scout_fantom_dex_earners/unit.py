"""ds_scout_fantom_dex_earners: Fantom の DEX Swap ログと receipt から、繰り返し利益を出している送信者を探す scout。自己完結。"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545/research/fantom"
CALLER = "ds_scout_fantom_dex_earners"
HEADERS = {"Content-Type": "application/json", "X-QD-Caller": CALLER}
CHAIN = "fantom"
SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WFTM = "0x21be370d5312f44cb42ce377bc9b8a0cef1a4c83"
BLOCK_WINDOW = 60
MAX_TXS = 40


def rpc(method, params, timeout=15):
    j = requests.post(
        RELAY, headers=HEADERS,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        timeout=timeout,
    ).json()
    if "error" in j:
        raise RuntimeError(str(j["error"]))
    return j.get("result")


def block_ts(num):
    b = rpc("eth_getBlockByNumber", [hex(num), False])
    return int(b["timestamp"], 16)


def get_decimals(state, token):
    cache = state.setdefault("decimals", {})
    if token in cache:
        return cache[token]
    try:
        r = rpc("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        dec = int(r, 16) if r and r != "0x" else 18
    except Exception:
        dec = 18
    cache[token] = dec
    return dec


def get_price(state, token):
    cache = state.setdefault("prices", {})
    now = time.time()
    if token in cache and now - cache[token][1] < 3600:
        return cache[token][0]
    price = None
    try:
        key = f"{CHAIN}:{token}"
        j = requests.get(f"https://coins.llama.fi/prices/current/{key}", timeout=10).json()
        price = j.get("coins", {}).get(key, {}).get("price")
    except Exception:
        price = None
    if price is not None:
        cache[token] = (price, now)
    return price


def step(state):
    t0 = time.time()
    errors = 0
    head = int(rpc("eth_blockNumber", []), 16)
    window = BLOCK_WINDOW
    from_block = max(0, head - window)
    logs = []
    for _ in range(3):
        from_block = max(0, head - window)
        try:
            l2 = rpc("eth_getLogs", [{"fromBlock": hex(from_block), "toBlock": hex(head), "topics": [SWAP_V2]}])
            l3 = rpc("eth_getLogs", [{"fromBlock": hex(from_block), "toBlock": hex(head), "topics": [SWAP_V3]}])
            logs = (l2 or []) + (l3 or [])
            break
        except Exception:
            errors += 1
            window = max(10, window // 2)
    if not logs and errors >= 3:
        return {"errors": errors, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [], "chains": {CHAIN: {"head_block": head, "from_block": from_block,
                "swap_logs": 0, "tx_processed": 0, "scale_to_24h": 0, "elapsed_sec": round(time.time() - t0, 2)}}}

    tx_hashes = list(dict.fromkeys(
        (lg.get("transactionHash") or "").lower() for lg in logs if lg.get("transactionHash")
    ))[:MAX_TXS]

    try:
        elapsed = max(1.0, float(block_ts(head) - block_ts(from_block)))
    except Exception:
        elapsed = float(max(1, window)) * 1.0
    scale = 86400.0 / elapsed

    ftm_price = get_price(state, WFTM) or 0.0
    agg = {}
    total_profit = 0.0
    positive_txs = 0

    for h in tx_hashes:
        try:
            tx = rpc("eth_getTransactionByHash", [h])
            rc = rpc("eth_getTransactionReceipt", [h])
            if not tx or not rc or rc.get("status") == "0x0":
                continue
            sender = (tx.get("from") or "").lower()
            if not sender:
                continue

            token_net = {}
            for lg in rc.get("logs", []):
                topics = lg.get("topics") or []
                if len(topics) < 3 or topics[0].lower() != TRANSFER:
                    continue
                data = lg.get("data") or "0x"
                if data == "0x":
                    continue
                try:
                    amt = int(data, 16)
                except Exception:
                    continue
                token = (lg.get("address") or "").lower()
                from_a = "0x" + topics[1][-40:].lower()
                to_a = "0x" + topics[2][-40:].lower()
                if from_a == sender:
                    token_net[token] = token_net.get(token, 0) - amt
                if to_a == sender:
                    token_net[token] = token_net.get(token, 0) + amt

            usd = 0.0
            for token, raw in token_net.items():
                if raw == 0:
                    continue
                price = get_price(state, token)
                if price is None:
                    continue
                dec = get_decimals(state, token)
                usd += (raw / (10 ** dec)) * price

            try:
                native_sent = int(tx.get("value") or "0x0", 16) / 1e18
            except Exception:
                native_sent = 0.0
            usd -= native_sent * ftm_price

            try:
                gas_used = int(rc.get("gasUsed") or "0x0", 16)
                gp = rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
                gas_price = int(gp, 16)
                gas_usd = gas_used * gas_price / 1e18 * ftm_price
            except Exception:
                gas_usd = 0.0
            usd -= gas_usd

            total_profit += usd
            if usd > 0:
                positive_txs += 1

            a = agg.setdefault(sender, {
                "count": 0, "profit": 0.0, "positive": 0, "gas": 0.0,
                "contracts": {}, "selectors": {}, "txs": []
            })
            a["count"] += 1
            a["profit"] += usd
            a["positive"] += 1 if usd > 0 else 0
            a["gas"] += gas_usd
            to = (tx.get("to") or "0x0").lower()
            a["contracts"][to] = a["contracts"].get(to, 0) + 1
            inp = tx.get("input") or "0x"
            sel = inp[:10].lower() if len(inp) >= 10 else "0x"
            a["selectors"][sel] = a["selectors"].get(sel, 0) + 1
            if len(a["txs"]) < 3:
                a["txs"].append(h)
        except Exception:
            errors += 1

    earners = []
    for addr, a in agg.items():
        if a["count"] < 2:
            continue
        contract = max(a["contracts"].items(), key=lambda kv: kv[1])[0] if a["contracts"] else "0x0"
        sel = max(a["selectors"].items(), key=lambda kv: kv[1])[0] if a["selectors"] else "0x"
        cnt24 = a["count"] * scale
        prof24 = a["profit"] * scale
        gas_avg = a["gas"] / a["count"] if a["count"] else 0.0
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": contract,
            "method": f"DEX Swap (Swap ログ) selector {sel}（送信者のERC20純増×DefiLlama実価格−ネイティブ送付−実測ガス）",
            "count_24h": round(cnt24, 2),
            "est_profit_usd_24h": round(prof24, 6),
            "gas_usd_avg": round(gas_avg, 8),
            "speed_race": "unknown",
            "evidence_tx": a["txs"],
        })
    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)

    return {
        "opportunities": len(tx_hashes),
        "est_net_usd": round(total_profit, 6),
        "positive": positive_txs,
        "errors": errors,
        "earners": earners[:10],
        "chains": {CHAIN: {
            "head_block": head,
            "from_block": from_block,
            "swap_logs": len(logs),
            "tx_processed": len(tx_hashes),
            "scale_to_24h": round(scale, 2),
            "elapsed_sec": round(time.time() - t0, 2),
        }},
    }

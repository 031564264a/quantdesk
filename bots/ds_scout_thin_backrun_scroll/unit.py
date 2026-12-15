"""ds_scout_thin_backrun_scroll: Scroll の V2/V3 Swap ログから同一ブロック・同一プールの反対方向 Swap を探し、後続 tx の送信者の正味利益を推定する scout。自己完結。"""
import json
import time
import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545/research/scroll"
CALLER = "ds_scout_thin_backrun_scroll"
CHAIN = "scroll"
WINDOW_BLOCKS = 60
CHUNK_BLOCKS = 20
MAX_CANDIDATES = 15
MAX_LOGS = 2000
BLOCK_SEC = 3.0
MODEL_GAS_UNITS = 130000

V2_TOPIC = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
V3_TOPIC = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
DECIMALS_SELECTOR = "0x313ce567"

_id = 0

def rpc(method, params, timeout=15):
    global _id
    _id += 1
    body = {"jsonrpc": "2.0", "id": _id, "method": method, "params": params}
    r = requests.post(RELAY, json=body, headers={"X-QD-Caller": CALLER, "Content-Type": "application/json"}, timeout=timeout)
    r.raise_for_status()
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"]))
    return j.get("result")

def _addr(topic):
    return "0x" + topic[-40:].lower()

def _signed(v):
    return v - (1 << 256) if v >= (1 << 255) else v

def _parse_swap(log):
    topics = log.get("topics") or []
    if len(topics) < 3:
        return None
    t0 = topics[0].lower()
    data = (log.get("data") or "0x")[2:]
    parts = [data[i:i+64] for i in range(0, len(data), 64)]
    direction = None
    amt = 0
    kind = None
    if t0 == V2_TOPIC and len(parts) >= 4:
        a0in = int(parts[0], 16)
        a1in = int(parts[1], 16)
        a0out = int(parts[2], 16)
        a1out = int(parts[3], 16)
        if a0in > 0 and a1out > 0:
            direction = 0
            amt = a0in
        elif a1in > 0 and a0out > 0:
            direction = 1
            amt = a1in
        kind = "v2"
    elif t0 == V3_TOPIC and len(parts) >= 5:
        a0 = _signed(int(parts[0], 16))
        a1 = _signed(int(parts[1], 16))
        if a0 > 0 and a1 < 0:
            direction = 0
            amt = a0
        elif a0 < 0 and a1 > 0:
            direction = 1
            amt = a1
        kind = "v3"
    if direction is None:
        return None
    return {
        "block": int(log["blockNumber"], 16),
        "tx_index": int(log["transactionIndex"], 16),
        "log_index": int(log["logIndex"], 16),
        "tx_hash": log["transactionHash"].lower(),
        "pool": log["address"].lower(),
        "direction": direction,
        "kind": kind,
        "amount_in_raw": amt,
    }

def _fetch_prices(keys):
    if not keys:
        return {}
    url = "https://coins.llama.fi/prices/current/" + ",".join(keys)
    try:
        r = requests.get(url, timeout=15)
        r.raise_for_status()
        j = r.json()
        return j.get("coins", {})
    except Exception:
        return None

def step(state):
    t0 = time.time()
    errors = 0
    dec_cache = state.setdefault("token_decimals", {})
    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "earners": []}
    start = max(0, head - WINDOW_BLOCKS + 1)
    logs = []
    for topic in (V2_TOPIC, V3_TOPIC):
        b = start
        while b <= head and time.time() - t0 < 25:
            end = min(b + CHUNK_BLOCKS - 1, head)
            try:
                res = rpc("eth_getLogs", [{"fromBlock": hex(b), "toBlock": hex(end), "topics": [topic]}], timeout=20)
                if isinstance(res, list):
                    logs.extend(res)
                    if len(logs) > MAX_LOGS:
                        logs = logs[-MAX_LOGS:]
            except Exception:
                errors += 1
            b = end + 1
    swaps = []
    for lg in logs:
        try:
            rec = _parse_swap(lg)
            if rec:
                swaps.append(rec)
        except Exception:
            errors += 1
    groups = {}
    for rec in swaps:
        groups.setdefault((rec["block"], rec["pool"]), []).append(rec)
    candidates = []
    seen_tx = set()
    for (block, pool), arr in groups.items():
        arr.sort(key=lambda x: (x["tx_index"], x["log_index"]))
        prev = None
        for rec in arr:
            if prev is not None and rec["direction"] != prev["direction"] and rec["tx_hash"] != prev["tx_hash"]:
                txh = rec["tx_hash"]
                if txh not in seen_tx:
                    seen_tx.add(txh)
                    candidates.append({"tx_hash": txh, "block": block, "pool": pool, "direction": rec["direction"], "prior_tx": prev["tx_hash"], "amount_in_raw": rec["amount_in_raw"]})
            prev = rec
    candidates.sort(key=lambda x: (x["block"], x["amount_in_raw"]), reverse=True)
    candidates = candidates[:MAX_CANDIDATES]
    try:
        gas_price_wei = int(rpc("eth_gasPrice", []), 16)
    except Exception:
        gas_price_wei = 0
        errors += 1
    eth_key = "coingecko:ethereum"
    coins = _fetch_prices([eth_key])
    if coins is None:
        errors += 1
        eth_price = 0.0
    else:
        eth_price = coins.get(eth_key, {}).get("price") or 0.0
    observed = {}
    opportunities = 0
    est_net_sum = 0.0
    positive = 0
    for cand in candidates:
        if time.time() - t0 > 50:
            break
        txh = cand["tx_hash"]
        try:
            tx = rpc("eth_getTransactionByHash", [txh], timeout=15)
            if not tx:
                errors += 1
                continue
            receipt = rpc("eth_getTransactionReceipt", [txh], timeout=15)
            if not receipt:
                errors += 1
                continue
        except Exception:
            errors += 1
            continue
        sender = (tx.get("from") or "").lower()
        to = (tx.get("to") or "").lower()
        if not sender or not to:
            continue
        try:
            value_wei = int(tx.get("value", "0x0") or "0x0", 16)
        except Exception:
            value_wei = 0
        try:
            gas_used = int(receipt.get("gasUsed", "0x0"), 16)
            eff_gas_price = int(receipt.get("effectiveGasPrice", "0x0"), 16)
        except Exception:
            gas_used = 0
            eff_gas_price = 0
        gas_usd = gas_used * eff_gas_price / 1e18 * eth_price
        net = {}
        for lg in receipt.get("logs", []) or []:
            try:
                if not lg.get("topics") or lg["topics"][0].lower() != TRANSFER_TOPIC:
                    continue
                if len(lg["topics"]) < 3:
                    continue
                from_addr = _addr(lg["topics"][1])
                to_addr = _addr(lg["topics"][2])
                token = lg["address"].lower()
                val = int(lg.get("data", "0x0") or "0x0", 16)
                if from_addr == sender:
                    net[token] = net.get(token, 0) - val
                if to_addr == sender:
                    net[token] = net.get(token, 0) + val
            except Exception:
                errors += 1
        token_keys = []
        token_dec = {}
        for tok, amount in net.items():
            if amount == 0:
                continue
            if tok not in dec_cache:
                try:
                    res = rpc("eth_call", [{"to": tok, "data": DECIMALS_SELECTOR}, "latest"], timeout=10)
                    if res and res != "0x":
                        dec_cache[tok] = int(res, 16)
                    else:
                        dec_cache[tok] = None
                except Exception:
                    dec_cache[tok] = None
                    errors += 1
            d = dec_cache.get(tok)
            if d is not None:
                token_dec[tok] = d
                token_keys.append("scroll:" + tok)
        coins2 = _fetch_prices(token_keys) or {}
        token_usd = 0.0
        priced = False
        for tok, amount in net.items():
            if amount == 0:
                continue
            d = token_dec.get(tok)
            if d is None:
                continue
            p = coins2.get("scroll:" + tok, {}).get("price")
            if p is None:
                continue
            token_usd += amount / (10 ** d) * p
            priced = True
        if not priced and value_wei == 0:
            continue
        native_usd = value_wei / 1e18 * eth_price
        net_usd = token_usd - native_usd - gas_usd
        opportunities += 1
        est_net_sum += net_usd
        if net_usd > 0:
            positive += 1
        key = (sender, to)
        rec = observed.setdefault(key, {"address": sender, "contract": to, "count": 0, "positive": 0, "profit_sum": 0.0, "gas_sum": 0.0, "txs": [], "selectors": set()})
        rec["count"] += 1
        rec["profit_sum"] += net_usd
        rec["gas_sum"] += gas_usd
        if net_usd > 0:
            rec["positive"] += 1
        if len(rec["txs"]) < 3:
            rec["txs"].append(txh)
        inp = tx.get("input", "")
        if isinstance(inp, str) and len(inp) >= 10:
            rec["selectors"].add(inp[:10].lower())
    scale = min(1440.0, 86400.0 / max(1.0, WINDOW_BLOCKS * BLOCK_SEC))
    model_gas_usd = MODEL_GAS_UNITS * gas_price_wei / 1e18 * eth_price if gas_price_wei else 0.0
    earners = []
    for rec in observed.values():
        if rec["positive"] <= 0 or rec["profit_sum"] <= 0:
            continue
        count_24h = rec["count"] * scale
        profit_24h = rec["profit_sum"] * scale
        gas_avg = rec["gas_sum"] / max(1, rec["count"])
        sel = ",".join(sorted(rec["selectors"])) if rec["selectors"] else ""
        method = "thin-pool backrun: same block same pool opposite-direction Swap; sender ERC20 net × DefiLlama − native sent − actual gas; selector " + sel
        earners.append({
            "chain": CHAIN,
            "address": rec["address"],
            "contract": rec["contract"],
            "method": method,
            "count_24h": round(count_24h, 2),
            "est_profit_usd_24h": round(profit_24h, 4),
            "gas_usd_avg": round(gas_avg, 6),
            "speed_race": "yes",
            "evidence_tx": rec["txs"],
            "observed_count": rec["count"],
            "observed_profit_usd": round(rec["profit_sum"], 4),
            "positive_share": round(rec["positive"] / max(1, rec["count"]), 4),
            "actual_gas_usd_avg": round(gas_avg, 6),
            "model_gas_usd": round(model_gas_usd, 6),
        })
    earners.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]
    return {
        "opportunities": opportunities,
        "est_net_usd": round(est_net_sum, 4),
        "positive": positive,
        "errors": errors,
        "earners": earners,
        "chain": CHAIN,
        "head_block": head,
        "window_blocks": WINDOW_BLOCKS,
        "scale_to_24h": round(scale, 2),
        "candidate_txs": len(candidates),
        "processed_txs": opportunities,
        "priced_txs": opportunities,
        "swap_logs": len(swaps),
        "gas_model": {"gas_units": MODEL_GAS_UNITS, "gas_price_gwei": round(gas_price_wei/1e9, 4) if gas_price_wei else 0.0, "model_gas_usd": round(model_gas_usd, 6), "note": "model_only: 130k gas × 現在のガス価格。実測ガスは gas_usd_avg に分離"},
        "eth_price_usd": eth_price,
        "elapsed_sec": round(time.time() - t0, 2),
    }

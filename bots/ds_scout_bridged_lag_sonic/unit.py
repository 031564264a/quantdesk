import time
from collections import defaultdict

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545/research/sonic"
CALLER = "ds_scout_bridged_lag_sonic"
WINDOW_BLOCKS = 900
MAX_TXS = 80
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WS = "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38"
USDCE = "0x29219dd400f2bf60e5a23d13be72b486d4038894"
TOKENS = {
    WS: {"symbol": "wS", "decimals": 18},
    USDCE: {"symbol": "USDC.e", "decimals": 6},
}


def _rpc(method, params, timeout=20):
    r = requests.post(
        RELAY,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER, "Content-Type": "application/json"},
        timeout=timeout,
    )
    r.raise_for_status()
    j = r.json()
    if "error" in j:
        raise RuntimeError(j["error"].get("message", str(j["error"])))
    return j.get("result")


def _fetch_prices():
    ids = ",".join("sonic:" + a for a in TOKENS)
    r = requests.get("https://coins.llama.fi/prices/current/" + ids, timeout=15)
    r.raise_for_status()
    coins = (r.json() or {}).get("coins", {})
    out = {}
    for a in TOKENS:
        key = "sonic:" + a
        p = (coins.get(key) or {}).get("price")
        if p is None:
            raise ValueError("missing price " + key)
        out[a] = float(p)
    return out


def _addr_from_topic(t):
    return "0x" + t[-40:].lower()


def _fetch_logs(start, end):
    out = []
    cur = start
    chunk = 300
    while cur <= end:
        stop = min(end, cur + chunk - 1)
        try:
            got = _rpc(
                "eth_getLogs",
                [{
                    "address": list(TOKENS.keys()),
                    "topics": [TRANSFER_TOPIC],
                    "fromBlock": hex(cur),
                    "toBlock": hex(stop),
                }],
                timeout=30,
            )
        except Exception:
            if chunk > 50:
                chunk = max(50, chunk // 3)
                continue
            raise
        out.extend(got or [])
        cur = stop + 1
    return out


def _block_ts(n):
    b = _rpc("eth_getBlockByNumber", [hex(n), False], timeout=20)
    return int(b["timestamp"], 16)


def step(state):
    errors = 0
    started = time.time()
    price_cache = state.setdefault("price_cache", {})
    try:
        prices = _fetch_prices()
        price_cache["prices"] = prices
        price_cache["ts"] = int(time.time())
    except Exception:
        errors += 1
        cached = price_cache.get("prices")
        if not cached:
            return {
                "opportunities": 0,
                "est_net_usd": 0.0,
                "positive": 0,
                "errors": errors,
                "earners": [],
                "error": "price_unavailable",
            }
        prices = cached

    try:
        latest = int(_rpc("eth_blockNumber", []), 16)
    except Exception:
        return {
            "opportunities": 0,
            "est_net_usd": 0.0,
            "positive": 0,
            "errors": errors + 1,
            "earners": [],
        }

    start = max(0, latest - WINDOW_BLOCKS + 1)
    try:
        ts_latest = _block_ts(latest)
        ts_start = _block_ts(start)
        dt = max(1, ts_latest - ts_start)
        blocks_per_day = (WINDOW_BLOCKS * 86400.0) / dt
    except Exception:
        errors += 1
        dt = WINDOW_BLOCKS
        blocks_per_day = 86400.0

    try:
        logs = _fetch_logs(start, latest)
    except Exception:
        return {
            "opportunities": 0,
            "est_net_usd": 0.0,
            "positive": 0,
            "errors": errors + 1,
            "earners": [],
            "blocks_window": WINDOW_BLOCKS,
            "start_block": start,
            "latest_block": latest,
        }

    by_tx = defaultdict(list)
    for lg in logs:
        try:
            txh = lg["transactionHash"].lower()
            token = lg["address"].lower()
            if token not in TOKENS:
                continue
            topics = lg.get("topics") or []
            if len(topics) < 3:
                continue
            frm = _addr_from_topic(topics[1])
            to = _addr_from_topic(topics[2])
            val = int(lg.get("data", "0x0"), 16)
            blk = int(lg.get("blockNumber", "0x0"), 16)
            by_tx[txh].append((token, frm, to, val, blk))
        except Exception:
            errors += 1

    total_txs = len(by_tx)
    tx_items = list(by_tx.items())
    tx_items.sort(key=lambda kv: max(x[4] for x in kv[1]), reverse=True)
    truncated = len(tx_items) > MAX_TXS
    tx_items = tx_items[:MAX_TXS]

    ws_price = prices[WS]
    usdce_price = prices[USDCE]
    exec_agg = {}
    old_est_sum = 0.0
    old_positive = 0
    corrected_sum = 0.0
    pos_count = 0
    categories = defaultdict(int)
    processed = 0

    for txh, transfers in tx_items:
        if time.time() - started > 45:
            truncated = True
            break
        try:
            tx = _rpc("eth_getTransactionByHash", [txh], timeout=15)
            rc = _rpc("eth_getTransactionReceipt", [txh], timeout=15)
        except Exception:
            errors += 1
            continue
        if not tx or not rc:
            continue
        processed += 1
        if rc.get("status") not in (None, "0x1", 1):
            categories["failed_tx"] += 1
            continue

        exec_addr = (tx.get("from") or "").lower()
        called = (tx.get("to") or "").lower()
        if not exec_addr:
            errors += 1
            continue

        native_val = int(tx.get("value", "0x0"), 16) / 1e18 * ws_price
        gas_used = int(rc.get("gasUsed", "0x0"), 16)
        eff = int(rc.get("effectiveGasPrice") or rc.get("gasPrice") or "0x0", 16)
        gas_usd = gas_used * eff / 1e18 * ws_price

        net = defaultdict(float)
        in_usd = defaultdict(float)
        out_usd = defaultdict(float)

        for token, frm, to, val, _blk in transfers:
            meta = TOKENS[token]
            amt = val / (10 ** meta["decimals"])
            usd = amt * prices[token]
            net[frm] -= usd
            net[to] += usd
            out_usd[frm] += usd
            in_usd[to] += usd

        if native_val > 0:
            net[exec_addr] -= native_val
            out_usd[exec_addr] += native_val
            if called:
                net[called] += native_val
                in_usd[called] += native_val

        net[exec_addr] -= gas_usd

        old_max = max([v for v in net.values()] + [0.0])
        old_est_sum += old_max
        if old_max > 0:
            old_positive += 1

        e_in = in_usd.get(exec_addr, 0.0)
        e_out = out_usd.get(exec_addr, 0.0)
        e_net = net.get(exec_addr, 0.0)

        if e_in > 0 and e_out > 0 and e_net > 0:
            categories["two_sided_executor_profit"] += 1
            corrected_sum += e_net
            pos_count += 1
            agg = exec_agg.get(exec_addr)
            if agg is None:
                agg = {"count": 0, "profit": 0.0, "gas_sum": 0.0, "txs": [], "contracts": []}
                exec_agg[exec_addr] = agg
            agg["count"] += 1
            agg["profit"] += e_net
            agg["gas_sum"] += gas_usd
            if len(agg["txs"]) < 5:
                agg["txs"].append(txh)
            if called and called not in agg["contracts"]:
                agg["contracts"].append(called)
        elif e_in > 0 and e_out == 0:
            categories["one_sided_inflow"] += 1
        elif e_in == 0 and e_out > 0:
            categories["one_sided_outflow"] += 1
        elif e_net > 0:
            categories["other_positive"] += 1
        else:
            categories["no_executor_profit"] += 1

    factor = blocks_per_day / float(WINDOW_BLOCKS)
    earners = []
    for addr, agg in exec_agg.items():
        c = agg["count"]
        profit = agg["profit"]
        contract = agg["contracts"][0] if agg["contracts"] else ""
        earners.append({
            "chain": "sonic",
            "address": addr,
            "contract": contract,
            "method": "executor two-sided net: wS/USDC.e Transfer × DefiLlama − native − actual gas; beneficiary/pool/router one-sided flows excluded",
            "count_window": c,
            "est_profit_window_usd": round(profit, 4),
            "count_24h": int(round(c * factor)),
            "est_profit_usd_24h": round(profit * factor, 4),
            "gas_usd_avg": round(agg["gas_sum"] / c, 6) if c else 0.0,
            "speed_race": "unknown",
            "evidence_tx": agg["txs"][:5],
        })
    earners.sort(key=lambda e: e["est_profit_window_usd"], reverse=True)
    earners = earners[:10]

    return {
        "opportunities": pos_count,
        "est_net_usd": round(corrected_sum, 4),
        "positive": pos_count,
        "errors": errors,
        "earners": earners,
        "txs_total_transfer": total_txs,
        "txs_processed": processed,
        "truncated": truncated,
        "blocks_window": WINDOW_BLOCKS,
        "start_block": start,
        "latest_block": latest,
        "window_sec": dt,
        "blocks_per_day": round(blocks_per_day, 2),
        "old_method_net_usd_same_txs": round(old_est_sum, 4),
        "old_positive_txs": old_positive,
        "corrected_executor_net_usd_same_txs": round(corrected_sum, 4),
        "categories": dict(categories),
        "prices": {"wS": ws_price, "USDC.e": usdce_price},
    }

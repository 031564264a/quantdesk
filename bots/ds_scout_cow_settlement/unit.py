"""ds_scout_cow_settlement — CoW Protocol の Settlement ログから、バッチオークションを繰り返し解いている solver を洗い出す scout。

- research レーンの Ethereum で Settlement(address) を直近 LOOKBACK_BLOCKS ブロック読み、solver アドレスを集計。
- 利益は receipt 内の Trade feeAmount × llama.fi 実価格 − 実測ガス（gasUsed×effectiveGasPrice）の下限。
- 同じブロックは 2 度数えない（state.last_block）。割り込み・署名・送信はしない。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
CALLER = "ds_scout_cow_settlement"
RELAY = "http://127.0.0.1:8545/research/ethereum"
CHAIN = "ethereum"

COW_SETTLEMENT = "0x9008d19f58aabd9ed0d60971565aa8510560ab41"
TOPIC_SETTLEMENT = "0x40338ce1a7c49204f0099533b1e9a7ee0a3d261f84974ab7af36105b8c4e9db4"
TOPIC_TRADE = "0xa07a543ab8a018198e99ca0184c93fe9050a79400a0a723441f84de1d972cc17"
LOOKBACK_BLOCKS = 200
BLOCK_SEC_ETH = 12
MAX_RECEIPTS = 12

PRICE_TOKENS = [
    "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
    "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
    "0xdac17f958d2ee523a2206206994597c13d831ec7",
    "0x6b175474e89094c44da98b954eedeac495271d0f",
    "0xdef1ca1fb7fbcdc777520aa7f396b4e015f497ab",
    "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599",
]


def rpc(method, params, timeout=15):
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                     headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(j["error"].get("message") or str(j["error"]))
    return j["result"]


def fetch_prices():
    url = "https://coins.llama.fi/prices/current/" + ",".join(f"ethereum:{t}" for t in PRICE_TOKENS)
    try:
        r = requests.get(url, timeout=8)
        coins = r.json().get("coins", {})
        out = {}
        for k, v in coins.items():
            addr = k.split(":", 1)[1].lower()
            out[addr] = {"price": float(v.get("price", 0) or 0),
                         "decimals": int(v.get("decimals", 18) or 18)}
        return out
    except Exception:
        return {}


def decode_trade_fee_usd(log, prices):
    if not log.get("topics") or log["topics"][0].lower() != TOPIC_TRADE.lower():
        return 0.0
    data = log.get("data", "")
    if data.startswith("0x"):
        data = data[2:]
    if len(data) < 160:
        return 0.0
    sell_token = "0x" + data[0:64][-40:].lower()
    try:
        fee = int(data[128:160] or "0", 16)
    except Exception:
        return 0.0
    p = prices.get(sell_token)
    if not p or p["price"] <= 0:
        return 0.0
    return fee / (10 ** p["decimals"]) * p["price"]


def step(state):
    t0 = time.time()
    errors = []
    earners = []
    from_block = 0
    block = 0
    logs_count = 0
    sample_settlements = 0
    est_total = 0.0
    positive = 0

    try:
        block = int(rpc("eth_blockNumber", [], timeout=8), 16)
    except Exception as e:  # noqa: BLE001
        return {"errors": 1, "error_detail": [f"blockNumber: {e}"], "earners": [],
                "opportunities": 0, "est_net_usd": 0, "positive": 0}

    prev = int(state.get("last_block", 0) or 0)
    from_block = max(0, block - LOOKBACK_BLOCKS)
    if prev and prev + 1 > from_block:
        from_block = prev + 1
    if from_block > block:
        return {"errors": 0, "earners": [], "opportunities": 0, "est_net_usd": 0, "positive": 0,
                "scanned": {"chain": CHAIN, "from": from_block, "to": block, "logs": 0},
                "note": "同じブロックは 2 度数えない。"}

    try:
        logs = rpc("eth_getLogs", [{
            "address": COW_SETTLEMENT,
            "fromBlock": hex(from_block),
            "toBlock": hex(block),
            "topics": [TOPIC_SETTLEMENT],
        }], timeout=15)
        logs_count = len(logs)
    except Exception as e:  # noqa: BLE001
        errors.append(f"getLogs: {e}")
        logs = []

    if not logs:
        state["last_block"] = block
        return {"errors": len(errors), "error_detail": errors, "earners": [], "opportunities": 0,
                "est_net_usd": 0, "positive": 0,
                "scanned": {"chain": CHAIN, "from": from_block, "to": block, "logs": 0}}

    solver_txs = {}
    for log in logs:
        topics = log.get("topics") or []
        if len(topics) < 2:
            continue
        solver = "0x" + topics[1][-40:].lower()
        tx = log.get("transactionHash")
        if tx:
            solver_txs.setdefault(solver, []).append(tx)

    top = sorted(solver_txs.items(), key=lambda kv: -len(kv[1]))[:5]
    prices = fetch_prices()
    eth_usd = prices.get("0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", {}).get("price", 0.0)
    window_blocks = max(1, block - from_block + 1)
    window_sec = window_blocks * BLOCK_SEC_ETH
    scale_24h = 86400.0 / window_sec if window_sec > 0 else 0.0

    if not prices:
        for solver, txs in top:
            earners.append({
                "chain": CHAIN, "address": solver, "contract": COW_SETTLEMENT,
                "method": "CoW Settlement (unpriced: llama getprice 失敗)",
                "count_24h": int(round(len(txs) * scale_24h)),
                "est_profit_usd_24h": 0.0, "gas_usd_avg": 0.0,
                "speed_race": "unknown", "evidence_tx": txs[:2],
            })
        state["last_block"] = block
        return {"errors": len(errors), "error_detail": errors, "earners": earners,
                "opportunities": logs_count, "est_net_usd": 0, "positive": 0,
                "scanned": {"chain": CHAIN, "from": from_block, "to": block,
                            "logs": logs_count, "solvers": len(solver_txs), "sampled": 0},
                "note": "llama の価格が取れない回は利益を 0 に落として solver だけ記録する。"}

    receipts_used = 0
    for solver, txs in top:
        if time.time() - t0 > 40:
            errors.append("time budget reached (solver loop)")
            break
        sample = txs[:3]
        fee_usd_sum = 0.0
        gas_usd_sum = 0.0
        cnt_here = 0
        for tx_hash in sample:
            if receipts_used >= MAX_RECEIPTS or time.time() - t0 > 45:
                break
            try:
                rcpt = rpc("eth_getTransactionReceipt", [tx_hash], timeout=8)
            except Exception as e:  # noqa: BLE001
                errors.append(f"receipt {tx_hash[:10]}: {e}")
                continue
            receipts_used += 1
            cnt_here += 1
            try:
                gas_used = int(rcpt.get("gasUsed", "0x0"), 16)
                gas_price_wei = int(rcpt.get("effectiveGasPrice", "0x0"), 16)
                gas_usd_sum += gas_used * gas_price_wei / 1e18 * eth_usd
            except Exception:  # noqa: BLE001
                pass
            for lg in rcpt.get("logs", []):
                fee_usd_sum += decode_trade_fee_usd(lg, prices)
        if cnt_here == 0:
            continue
        sample_settlements += cnt_here
        avg_fee = fee_usd_sum / cnt_here
        avg_gas = gas_usd_sum / cnt_here
        per_settle = avg_fee - avg_gas
        count_24h = len(txs) * scale_24h
        est_24h = per_settle * count_24h
        earner = {
            "chain": CHAIN,
            "address": solver,
            "contract": COW_SETTLEMENT,
            "method": "CoW Settlement を解く（Trade feeAmount×実価格の合計−実測ガス、下限）",
            "count_24h": int(round(count_24h)),
            "est_profit_usd_24h": round(est_24h, 4),
            "gas_usd_avg": round(avg_gas, 6),
            "speed_race": "unknown",
            "evidence_tx": sample[:2],
        }
        earners.append(earner)
        if est_24h > 0:
            est_total += est_24h
            positive += 1

    state["last_block"] = block
    return {
        "errors": len(errors),
        "error_detail": errors,
        "earners": earners,
        "opportunities": logs_count,
        "est_net_usd": round(est_total, 4),
        "positive": positive,
        "scanned": {"chain": CHAIN, "from": from_block, "to": block,
                    "logs": logs_count, "solvers": len(solver_txs), "sampled": sample_settlements},
        "note": "CoW Protocol の Settlement(address) を research レーンの Ethereum で読み、solver を集計。"
                "利益は receipt 内の Trade feeAmount×llama 価格から実測ガス（gasUsed×effectiveGasPrice）を引いた下限。"
                "state.last_block で同じブロックは 2 度数えない。",
    }

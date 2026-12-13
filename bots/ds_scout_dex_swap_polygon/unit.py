"""ds_scout_dex_swap_polygon：Polygon の DEX（Uniswap V3 fork・QuickSwap など）で
同一 tx 内に複数スワップを行い、実測ガスを差し引いても WMATIC/WETH/USDC/USDT の
純増がプラスになる送信者を earners として記録する scout。自己完結。
"""
import time

import requests

INTERVAL_SEC = 300
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CHAIN = "polygon"
CALLER = "ds_scout_dex_swap_polygon"

SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

TOKENS = {
    "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270": (18, "matic"),  # WMATIC / WPOL
    "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619": (18, "eth"),    # WETH
    "0x2791bca1f2de4661ed88a30c99a7a9449aa84174": (6, "usd"),      # USDC.e
    "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359": (6, "usd"),      # USDC (native)
    "0xc2132d05d31c914a87c6611c10748aeb04b58e8f": (6, "usd"),      # USDT
}

WINDOW = 200
MAX_TX_PER_RUN = 40
POSITIVE_THRESHOLD = 0.02


def rpc(method, params):
    try:
        r = requests.post(
            f"{RELAY}/research/{CHAIN}",
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
            headers={"X-QD-Caller": CALLER},
            timeout=25,
        ).json()
        if "error" in r:
            return None, r["error"]
        return r.get("result"), None
    except Exception as e:  # noqa: BLE001
        return None, str(e)


def fetch_prices(ctx):
    prices = {"usd": 1.0, "matic": 0.0, "eth": 0.0}
    m_addr = "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"
    e_addr = "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619"
    for key, addr in [("matic", m_addr), ("eth", e_addr)]:
        try:
            r = requests.get(
                f"https://coins.llama.fi/prices/current/polygon:{addr}",
                timeout=15,
            ).json()
            coin = r["coins"][f"polygon:{addr}"]
            prices[key] = float(coin["price"])
        except Exception:  # noqa: BLE001
            ctx["errors"] += 1
    return prices


def analyze_tx(tx_hash, prices, ctx):
    rc, err = rpc("eth_getTransactionReceipt", [tx_hash])
    if err or not isinstance(rc, dict):
        ctx["errors"] += 1
        return None
    sender = (rc.get("from") or "").lower()
    if not sender:
        return None

    swap_count = 0
    net_native = {"matic": 0.0, "eth": 0.0, "usd": 0.0}
    for lg in rc.get("logs") or []:
        topics = lg.get("topics") or []
        if not topics:
            continue
        t0 = (topics[0] or "").lower()
        if t0 in (SWAP_V2, SWAP_V3):
            swap_count += 1
        elif t0 == TRANSFER and len(topics) >= 3:
            token = (lg.get("address") or "").lower()
            if token not in TOKENS:
                continue
            dec, kind = TOKENS[token]
            frm = "0x" + topics[1][-40:].lower()
            to = "0x" + topics[2][-40:].lower()
            try:
                value = int(lg.get("data", "0x0"), 16)
            except Exception:  # noqa: BLE001
                continue
            amt = value / (10 ** dec)
            if frm == sender:
                net_native[kind] -= amt
            if to == sender:
                net_native[kind] += amt

    if swap_count < 2:
        return None

    net_usd = (
        net_native["usd"]
        + net_native["matic"] * prices.get("matic", 0.0)
        + net_native["eth"] * prices.get("eth", 0.0)
    )

    try:
        gas_used = int(rc.get("gasUsed", "0x0"), 16)
        eff_gas = int(rc.get("effectiveGasPrice", "0x0"), 16)
    except Exception:  # noqa: BLE001
        gas_used = eff_gas = 0
    gas_usd = gas_used * eff_gas / 1e18 * prices.get("matic", 0.0)

    return {
        "sender": sender,
        "profit": net_usd - gas_usd,
        "gas_usd": gas_usd,
        "swap_count": swap_count,
        "tx": tx_hash,
    }


def top_earners(state):
    hist = state.get("hist", {})
    rows = []
    for addr, events in hist.items():
        if not events:
            continue
        profit = sum(e["profit"] for e in events)
        gas_avg = sum(e["gas_usd"] for e in events) / len(events)
        rows.append({
            "chain": CHAIN,
            "address": addr,
            "contract": None,
            "method": "Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）",
            "count_24h": len(events),
            "est_profit_usd_24h": round(profit, 4),
            "gas_usd_avg": round(gas_avg, 4),
            "speed_race": "unknown",
            "evidence_tx": [e["tx"] for e in events[-3:]],
        })
    rows.sort(key=lambda r: -r["est_profit_usd_24h"])
    return rows[:10]


def step(state):
    ctx = {"errors": 0}
    now = time.time()

    head_hex, err = rpc("eth_blockNumber", [])
    if err or not head_hex:
        return {"errors": 1, "earners": top_earners(state)}
    try:
        head = int(head_hex, 16)
    except Exception:  # noqa: BLE001
        return {"errors": 1, "earners": top_earners(state)}

    last = state.get("last_block")
    if last is None or head - last > 2000 or head < last:
        start = head - WINDOW
    else:
        start = max(last + 1, head - WINDOW)
    end = head
    if start < 0:
        start = 0
    if end <= start:
        return {
            "errors": 0,
            "earners": top_earners(state),
            "scanned": {"from": start, "to": end, "logs": 0, "txs": 0},
            "eth_usd": 0.0,
            "matic_usd": 0.0,
        }

    logs, logs_err = rpc("eth_getLogs", [{
        "fromBlock": hex(start),
        "toBlock": hex(end),
        "topics": [[SWAP_V2, SWAP_V3]],
    }])
    if logs_err:
        ctx["errors"] += 1
        logs = []

    tx_hashes = []
    seen = set()
    for lg in logs or []:
        h = (lg.get("transactionHash") or "").lower()
        if h and h not in seen:
            seen.add(h)
            tx_hashes.append(h)
    tx_hashes = tx_hashes[:MAX_TX_PER_RUN]

    prices = fetch_prices(ctx)
    if prices.get("matic", 0.0) < 0.001:
        state["last_block"] = end
        return {
            "errors": ctx["errors"] + 1,
            "earners": top_earners(state),
            "scanned": {"from": start, "to": end, "logs": len(logs or []), "txs": 0},
            "note": "MATIC 価格が取れないため、この回は採点しない（次回に回す）。",
        }

    hist = state.setdefault("hist", {})
    cutoff = now - 86400
    for addr in list(hist.keys()):
        hist[addr] = [e for e in hist[addr] if e["ts"] >= cutoff]
        if not hist[addr]:
            del hist[addr]

    opportunities = 0
    positive = 0
    est_net = 0.0
    for h in tx_hashes:
        result = analyze_tx(h, prices, ctx)
        if result is None:
            continue
        opportunities += 1
        if result["profit"] > POSITIVE_THRESHOLD:
            positive += 1
            est_net += result["profit"]
            hist.setdefault(result["sender"], []).append({
                "ts": now,
                "profit": round(result["profit"], 6),
                "gas_usd": round(result["gas_usd"], 6),
                "tx": h,
            })

    state["last_block"] = end

    return {
        "errors": ctx["errors"],
        "opportunities": opportunities,
        "est_net_usd": round(est_net, 6),
        "positive": positive,
        "earners": top_earners(state),
        "scanned": {
            "from": start,
            "to": end,
            "logs": len(logs or []),
            "txs": len(tx_hashes),
            "strong_txs": opportunities,
            "positive_txs": positive,
        },
        "eth_usd": prices.get("eth", 0.0),
        "matic_usd": prices.get("matic", 0.0),
        "note": "est_profit_usd_24h はその送信者の裁定 tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガス（gasUsed×effectiveGasPrice×MATIC 価格, DefiLlama）。プラスのみ earners。count_24h は 24h rolling。speed_race=yes は同じ block に他の仲裁送信者がいた場合（次の版で拡張）。割り込み・サンドイッチはしない。",
    }

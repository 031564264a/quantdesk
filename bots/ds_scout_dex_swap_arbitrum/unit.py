"""ds_scout_dex_swap_arbitrum：Arbitrum の DEX swap（multi-hop）で繰り返し利益確定しているアドレスを sender 単位で洗う scout。自己完結。

- research レーンの中継のみ（X-QD-Caller で名乗る）。外部は api.dexscreener.com だけ。
- 同じ tx に Swap が 2 件以上あるものだけ解析（= multi-hop/arber 候補、retail 単発 swap を除外）。
- receipt の Transfer ログを WETH/USDC(USDC.e) で合計し、tx.from の純増 − 実測ガス＝利益。
- state.hist に 24h 積み上げ（初回は 24h 未満 = 下限）。count_24h / est_profit_usd_24h は real observed。
- race は同 block の他裁定送信者との比較（won/lost/unknown）。サンドイッチ等はしない。
"""
import time
import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_dex_swap_arbitrum"

CHAIN = "arbitrum"
INITIAL_BLOCK_WINDOW = 3600
MAX_LOG_RANGE = 900
MAX_TX_ANALYZE = 30
HIST_CAP = 5000

SWAP_TOPIC = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

WETH_ARB = "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"
USDC_ARB = {
    "0xaf88d065e77c8cc2239327c5edb3a432268e5831",
    "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8",
}


def rpc(method, params, timeout=25):
    r = requests.post(
        f"{RELAY}/research/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    return r.json()


def eth_price():
    try:
        r = requests.get(
            "https://api.dexscreener.com/latest/dex/search",
            params={"q": "WETH USDC arbitrum"},
            timeout=10,
        )
        for p in r.json().get("pairs") or []:
            if p.get("chainId") == "arbitrum" and (p.get("baseToken") or {}).get("symbol") == "WETH":
                return float(p["priceUsd"])
    except Exception:
        pass
    return None


def step(state):
    errors = 0
    try:
        j = rpc("eth_blockNumber", [], 10)
        head = int(j["result"], 16)
    except Exception:
        return {"errors": 1, "earners": [], "note": "eth_blockNumber failed"}

    last = state.get("last_block", 0)
    analyzed = []
    swap_logs = []
    candidates = []

    if last and last >= head:
        lo = last
    else:
        lo = max(last + 1, head - INITIAL_BLOCK_WINDOW + 1) if last else (head - INITIAL_BLOCK_WINDOW + 1)
        cur = lo
        while cur <= head:
            hi = min(cur + MAX_LOG_RANGE - 1, head)
            try:
                jj = rpc("eth_getLogs", [{
                    "fromBlock": hex(cur),
                    "toBlock": hex(hi),
                    "topics": [SWAP_TOPIC],
                }])
                if "result" in jj and jj["result"]:
                    swap_logs.extend(jj["result"])
            except Exception:
                errors += 1
            cur = hi + 1

        swap_count = {}
        for lg in swap_logs:
            txh = lg.get("transactionHash")
            if txh:
                swap_count[txh] = swap_count.get(txh, 0) + 1
        candidates = [tx for tx, c in swap_count.items() if c >= 2]
        if len(candidates) > MAX_TX_ANALYZE:
            candidates = candidates[-MAX_TX_ANALYZE:]

        eth_usd = eth_price() or 1500.0

        for txh in candidates:
            try:
                rc = (rpc("eth_getTransactionReceipt", [txh], 15) or {}).get("result")
            except Exception:
                rc = None
                errors += 1
            if not rc:
                continue
            tx_from = (rc.get("from") or "").lower()
            if not tx_from:
                continue
            try:
                gas_used = int(rc.get("gasUsed", "0x0"), 16)
                gas_price = int(rc.get("effectiveGasPrice", "0x0"), 16)
                block = int(rc.get("blockNumber", "0x0"), 16)
                tx_idx = int(rc.get("transactionIndex", "0x0"), 16)
            except Exception:
                gas_used = gas_price = block = tx_idx = 0
            gas_wei = gas_used * gas_price
            net_weth = 0
            net_usdc = 0
            for lg in rc.get("logs", []) or []:
                addr = (lg.get("address") or "").lower()
                topics = lg.get("topics") or []
                if len(topics) < 3 or topics[0] != TRANSFER_TOPIC:
                    continue
                data = lg.get("data", "0x")
                if len(data) < 66:
                    continue
                try:
                    value = int(data[2:66], 16)
                except Exception:
                    continue
                t_from = "0x" + topics[1][-40:].lower()
                t_to = "0x" + topics[2][-40:].lower()
                if addr == WETH_ARB:
                    if t_to == tx_from:
                        net_weth += value
                    if t_from == tx_from:
                        net_weth -= value
                elif addr in USDC_ARB:
                    if t_to == tx_from:
                        net_usdc += value
                    if t_from == tx_from:
                        net_usdc -= value
            net_weth -= gas_wei
            usd = (net_weth / 1e18) * eth_usd + (net_usdc / 1e6)
            analyzed.append({
                "tx": txh, "from": tx_from, "block": block, "tx_index": tx_idx,
                "gas_usd": (gas_wei / 1e18) * eth_usd,
                "net_usd": usd,
            })

    # per-event race
    for a in analyzed:
        others = [o for o in analyzed if o["block"] == a["block"] and o["tx"] != a["tx"]]
        if not others:
            race_ev = "won"
        elif any(o["net_usd"] > a["net_usd"] for o in others):
            race_ev = "lost"
        else:
            race_ev = "won"
        a["race"] = race_ev

    now = int(time.time())
    cutoff = now - 86400
    hist = state.get("hist", [])
    hist = [h for h in hist if h.get("ts", 0) > cutoff]
    for a in analyzed:
        hist.append({
            "ts": now, "from": a["from"], "profit": a["net_usd"],
            "gas": a["gas_usd"], "tx": a["tx"], "block": a["block"],
            "tx_index": a["tx_index"], "race": a["race"],
        })
    if len(hist) > HIST_CAP:
        hist = hist[-HIST_CAP:]
    state["hist"] = hist
    state["last_block"] = head

    agg = {}
    for h in hist:
        k = h["from"]
        e = agg.setdefault(k, {"count": 0, "profit_usd": 0.0, "gas_usd": 0.0, "txs": [], "races": []})
        e["count"] += 1
        e["profit_usd"] += h["profit"]
        e["gas_usd"] += h["gas"]
        if len(e["txs"]) < 3:
            e["txs"].append(h["tx"])
        if h.get("race"):
            e["races"].append(h["race"])

    out = []
    for addr, e in agg.items():
        if e["profit_usd"] <= 0:
            continue
        best = None
        best_profit = -1e18
        for a in analyzed:
            if a["from"] == addr and a["net_usd"] > best_profit:
                best_profit = a["net_usd"]
                best = a
        block = best["block"] if best else 0
        tx_idx = best["tx_index"] if best else 0
        if not e["races"]:
            race = "unknown"
        elif "won" in e["races"]:
            race = "won"
        else:
            race = "lost"
        out.append({
            "chain": CHAIN,
            "address": addr,
            "contract": "",
            "method": "multi-hop DEX swap (Uniswap v3-style Swap + Transfer accounting)",
            "count_24h": e["count"],
            "est_profit_usd_24h": round(e["profit_usd"], 3),
            "gas_usd_avg": round(e["gas_usd"] / max(1, e["count"]), 5),
            "speed_race": race,
            "evidence_tx": e["txs"],
            "detect_block": block,
            "winner_block": block,
            "winner_tx_index": tx_idx,
        })

    out.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)
    out = out[:10]

    return {
        "errors": errors,
        "earners": out,
        "opportunities": len(out),
        "est_net_usd": round(sum(e["est_profit_usd_24h"] for e in out), 3),
        "positive": sum(1 for e in out if e["est_profit_usd_24h"] > 0),
        "scanned": {
            "from": lo, "to": head,
            "swap_logs": len(swap_logs),
            "candidate_txs": len(candidates),
            "analyzed": len(analyzed),
            "hist_len_24h": len(hist),
        },
        "eth_usd": eth_usd,
        "note": "count_24h/est_profit_usd_24h は state.hist の 24h 実測（初回は 24h 未満＝下限）。est = tx.from の WETH/USDC 純増（実 Transfer 集計）− 実測ガス。race は同 block の他裁定送信者との比較（won/lost/unknown）。割り込み・サンドイッチはしない。",
    }

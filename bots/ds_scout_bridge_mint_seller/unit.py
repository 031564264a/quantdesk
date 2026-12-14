"""ds_scout_bridge_mint_seller（scout）: ブリッジで 0x0 から mint されたトークンを、
同じ取引の中で DEX のプールに売っている送信者を数える。

型：bridged-asset-lag（notes/sources/nomipoyo.md）。ブリッジ資産は 1:1 に mint されるので
本来は本拠地と同じ価値。mint 直後に薄いプールで売る主体は「ずれ」を取っている候補。
自己完結。research レーンだけ読み、送信しない。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545/research"
CALLER = "ds_scout_bridge_mint_seller"

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO = "0x0000000000000000000000000000000000000000000000000000000000000000"
SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"

CHAINS = ["unichain", "sonic", "mantle", "abstract", "anubi", "katana", "ink", "soneium",
          "worldchain", "hyperevm"]

NATIVE_IDS = {
    "unichain": "coingecko:ethereum",
    "sonic": "coingecko:sonic-3",
    "mantle": "coingecko:mantle",
    "abstract": "coingecko:ethereum",
    "katana": "coingecko:ethereum",
    "ink": "coingecko:ethereum",
    "soneium": "coingecko:ethereum",
    "worldchain": "coingecko:ethereum",
    "hyperevm": "coingecko:hyperliquid",
}
WINDOW = 300
MAX_TX_PER_CHAIN = 6


def _rpc(chain, method, params, timeout=15):
    r = requests.post(
        f"{RELAY}/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:120])
    return j.get("result")


def _native_prices():
    ids = ",".join(sorted(set(NATIVE_IDS.values())))
    try:
        j = requests.get(f"https://coins.llama.fi/prices/current/{ids}", timeout=15).json()
        coins = j.get("coins", {})
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for chain, cid in NATIVE_IDS.items():
        p = (coins.get(cid) or {}).get("price")
        if p:
            out[chain] = float(p)
    return out


def step(state):
    t0 = time.time()
    errors = 0
    skipped = []
    prev_seen = list(state.get("seen_tx", []))
    seen = set(prev_seen)
    order = list(prev_seen)
    groups = {}
    mint_swap_txs = 0
    receipts = 0
    txs_checked = 0
    chains_ok = 0
    prices = _native_prices()

    for chain in CHAINS:
        try:
            bn = int(_rpc(chain, "eth_blockNumber", []), 16)
            frm = max(0, bn - WINDOW)
            logs = _rpc(chain, "eth_getLogs", [{
                "fromBlock": hex(frm), "toBlock": hex(bn), "topics": [TRANSFER, ZERO]
            }], timeout=20) or []
        except Exception:  # noqa: BLE001
            skipped.append(chain)
            continue
        chains_ok += 1
        tx_hashes = []
        for lg in logs:
            h = (lg.get("transactionHash") or "").lower()
            if h and h not in tx_hashes:
                tx_hashes.append(h)
        for h in tx_hashes[:MAX_TX_PER_CHAIN]:
            if h in seen:
                continue
            seen.add(h)
            order.append(h)
            txs_checked += 1
            try:
                tx = _rpc(chain, "eth_getTransactionByHash", [h], timeout=15)
                if not tx:
                    continue
                rc = _rpc(chain, "eth_getTransactionReceipt", [h], timeout=15)
                if not rc or int(rc.get("status", "0x1"), 16) != 1:
                    continue
                receipts += 1
            except Exception:  # noqa: BLE001
                errors += 1
                continue
            topics = {((lg.get("topics") or [""])[0] or "").lower() for lg in (rc.get("logs") or [])}
            if SWAP_V2 not in topics and SWAP_V3 not in topics:
                continue
            mint_swap_txs += 1
            frm_addr = (tx.get("from") or "").lower()
            to_addr = (tx.get("to") or "").lower()
            if not frm_addr:
                continue
            used = int(rc.get("gasUsed", "0x0"), 16)
            gprice = int(rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
            gas_usd = (used * gprice / 1e18) * prices.get(chain, 0.0)
            key = (chain, frm_addr, to_addr)
            g = groups.setdefault(key, {"count": 0, "gas_usd_sum": 0.0, "txs": []})
            g["count"] += 1
            g["gas_usd_sum"] += gas_usd
            if len(g["txs"]) < 5:
                g["txs"].append(h)

    state["seen_tx"] = order[-3000:]

    earners = []
    for (chain, sender, contract), g in groups.items():
        if g["count"] < 2 or len(g["txs"]) < 2:
            continue
        earners.append({
            "chain": chain,
            "address": sender,
            "contract": contract,
            "method": "bridge mint 直後の同一 tx 内 DEX Swap（薄いプールで売っている候補）",
            "count_24h": g["count"],
            "est_profit_usd_24h": 0.0,
            "gas_usd_avg": round(g["gas_usd_sum"] / g["count"], 6),
            "speed_race": "unknown",
            "evidence_tx": g["txs"][:3],
        })
    earners.sort(key=lambda e: -e["count_24h"])
    earners = earners[:10]

    return {
        "errors": errors,
        "opportunities": mint_swap_txs,
        "est_net_usd": 0.0,
        "positive": 0,
        "chains_ok": chains_ok,
        "skipped_chains": skipped,
        "txs_checked": txs_checked,
        "receipts": receipts,
        "mint_swap_txs": mint_swap_txs,
        "earners": earners,
        "earners_count": len(earners),
        "sec": round(time.time() - t0, 2),
    }

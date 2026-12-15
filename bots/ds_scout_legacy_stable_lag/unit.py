"""ds_scout_legacy_stable_lag（scout）：旧版ステーブルと native ステーブルの Uniswap V3 プールの Swap を調べ、
送信者のステーブル純増減 − 送付ネイティブ − 実測ガスがプラスの相手だけを返す。自己完結。"""
import json
import time
import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_legacy_stable_lag"
WINDOW_BLOCKS = 300
MAX_TX_PER_CHAIN = 20
SWAP_TOPIC = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
UNI_V3_FACTORY = "0x1f98431c8ad98523631ae4a59f267346ea31f984"
FEE_TIERS = (100, 500, 3000, 10000)

CHAINS = {
    "optimism": {
        "tokens": ["0x7f5c764cbc14f9669b88837ca1490cca17c31607", "0x0b2c639c533813f4aa9d7837caf62653d097ff85"],
        "block_sec": 2.0,
        "native_key": "coingecko:ethereum",
    },
    "polygon": {
        "tokens": ["0x2791bca1f2de4661ed88a30c99a7a9449aa84174", "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359"],
        "block_sec": 2.1,
        "native_key": "coingecko:matic-network",
    },
    "base": {
        "tokens": ["0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca", "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"],
        "block_sec": 2.0,
        "native_key": "coingecko:ethereum",
    },
}


def _rpc(chain, method, params):
    r = requests.post(f"{RELAY}/research/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=15)
    j = r.json()
    if "result" not in j:
        raise RuntimeError(str(j.get("error")))
    return j["result"]


def _pad_addr(a):
    return "0" * 24 + a.lower().replace("0x", "")


def _pad_uint(v):
    return hex(v)[2:].rjust(64, "0")


def _get_pool(chain, a, b, fee):
    data = "0x1698ee82" + _pad_addr(a) + _pad_addr(b) + _pad_uint(fee)
    res = _rpc(chain, "eth_call", [{"to": UNI_V3_FACTORY, "data": data}, "latest"])
    if not res or res == "0x" or len(res) < 42:
        return None
    addr = "0x" + res[-40:]
    if int(addr, 16) == 0:
        return None
    return addr.lower()


def _native_prices():
    out = {}
    for key in ("coingecko:ethereum", "coingecko:matic-network"):
        try:
            r = requests.get(f"https://coins.llama.fi/prices/current/{key}", timeout=10)
            j = r.json()
            out[key] = float(j["coins"][key]["price"])
        except Exception:
            out[key] = 3000.0 if "ethereum" in key else 0.5
    return out


def _scan_chain(chain, cfg, native_price, pools_cache):
    tokens = [t.lower() for t in cfg["tokens"]]
    pools = pools_cache.get(chain)
    if not pools:
        found = []
        for fee in FEE_TIERS:
            try:
                p = _get_pool(chain, tokens[0], tokens[1], fee)
            except Exception:
                p = None
            if p:
                found.append(p)
        pools = sorted(set(found))
        if pools:
            pools_cache[chain] = pools
    if not pools:
        return {"chain": chain, "pools": 0, "logs": 0, "processed": 0, "errors": 1, "earners": []}
    head = int(_rpc(chain, "eth_blockNumber", []), 16)
    frm = max(0, head - WINDOW_BLOCKS)
    logs = _rpc(chain, "eth_getLogs", [{
        "fromBlock": hex(frm), "toBlock": hex(head),
        "address": pools, "topics": [SWAP_TOPIC],
    }])
    if not isinstance(logs, list):
        logs = []
    tx_hashes = []
    seen = set()
    for lg in logs[-MAX_TX_PER_CHAIN:]:
        h = lg.get("transactionHash")
        if h and h not in seen:
            seen.add(h)
            tx_hashes.append(h)
    agg = {}
    errors = 0
    processed = 0
    for h in tx_hashes:
        try:
            receipt = _rpc(chain, "eth_getTransactionReceipt", [h])
            tx = _rpc(chain, "eth_getTransactionByHash", [h])
            if not receipt or not tx:
                errors += 1
                continue
            sender = (tx.get("from") or "").lower()
            to = (tx.get("to") or "").lower()
            if not sender or not to:
                continue
            gas_used = int(receipt.get("gasUsed", "0x0"), 16)
            gp = receipt.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
            gas_price = int(gp, 16)
            gas_usd = gas_used * gas_price / 1e18 * native_price
            value_wei = int(tx.get("value", "0x0"), 16)
            native_sent_usd = value_wei / 1e18 * native_price
            delta = {tokens[0]: 0.0, tokens[1]: 0.0}
            for lg in receipt.get("logs", []):
                addr = (lg.get("address") or "").lower()
                if addr not in delta:
                    continue
                topics = lg.get("topics") or []
                if len(topics) < 3 or topics[0].lower() != TRANSFER_TOPIC:
                    continue
                raw = lg.get("data") or "0x0"
                if raw in ("0x", ""):
                    continue
                frm_a = ("0x" + topics[1][-40:]).lower()
                to_a = ("0x" + topics[2][-40:]).lower()
                val = int(raw, 16) / 1e6
                if frm_a == sender:
                    delta[addr] -= val
                if to_a == sender:
                    delta[addr] += val
            net_usd = delta[tokens[0]] + delta[tokens[1]] - gas_usd - native_sent_usd
            processed += 1
            rec = agg.setdefault(sender, {"count": 0, "net": 0.0, "gas": 0.0, "txs": [], "contracts": {}})
            rec["count"] += 1
            rec["net"] += net_usd
            rec["gas"] += gas_usd
            if len(rec["txs"]) < 5:
                rec["txs"].append(h)
            rec["contracts"][to] = rec["contracts"].get(to, 0) + 1
        except Exception:
            errors += 1
    scale = 86400.0 / max(1.0, (head - frm) * cfg["block_sec"])
    earners = []
    for addr, rec in agg.items():
        if rec["net"] <= 0.0 or rec["count"] <= 0:
            continue
        contract = sorted(rec["contracts"].items(), key=lambda kv: kv[1], reverse=True)[0][0]
        est24 = rec["net"] * scale
        if est24 <= 0.01:
            continue
        earners.append({
            "chain": chain,
            "address": addr,
            "contract": contract,
            "method": "legacy-stable lag: 旧版ステーブル（USDC.e/USDbC）と native USDC の Uniswap V3 プールの Swap で、送信者のステーブル純増減×$1 − 送付ネイティブ − 実測ガス（正の相手のみ）",
            "count_24h": round(rec["count"] * scale, 1),
            "est_profit_usd_24h": round(est24, 4),
            "gas_usd_avg": round(rec["gas"] / rec["count"], 6),
            "speed_race": "unknown",
            "evidence_tx": rec["txs"],
        })
    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)
    return {"chain": chain, "pools": len(pools), "logs": len(logs), "processed": processed,
            "errors": errors, "earners": earners[:10], "scale": round(scale, 2)}


def step(state):
    prices = _native_prices()
    pools_cache = state.setdefault("pools", {})
    all_earners = []
    errors = 0
    processed = 0
    details = {}
    for chain, cfg in CHAINS.items():
        try:
            res = _scan_chain(chain, cfg, prices.get(cfg["native_key"], 0.0), pools_cache)
            errors += res.get("errors", 0)
            processed += res.get("processed", 0)
            all_earners.extend(res.get("earners", []))
            details[chain] = {k: v for k, v in res.items() if k != "earners"}
        except Exception:
            errors += 1
            details[chain] = {"error": True}
    all_earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)
    top = all_earners[:10]
    est_net = sum(e["est_profit_usd_24h"] for e in top)
    positive = sum(1 for e in top if e["est_profit_usd_24h"] > 0)
    return {
        "opportunities": processed,
        "est_net_usd": round(est_net, 6),
        "positive": positive,
        "errors": errors,
        "earners": top,
        "chains": details,
    }

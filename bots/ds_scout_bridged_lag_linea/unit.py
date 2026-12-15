"""ds_scout_bridged_lag_linea（scout）：Linea の 0x0 mint ブリッジ資産を含む tx の送信者の純益を測る。

型 bridged-asset-lag（notes/sources/nomipoyo.md）。既存の bridged_lag scout は unichain・scroll・sonic・
mantle・ink・soneium・celo・gnosis を見ており、Linea は未調査。research レーンのみ。署名・送金しない。
"""
import json
from collections import defaultdict

import requests

INTERVAL_SEC = 600
ENABLED = True
CALLER = "ds_scout_bridged_lag_linea"
RELAY = "http://127.0.0.1:8545/research/linea"
HEADERS = {"X-QD-Caller": CALLER}
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO32 = "0x" + "0" * 64
WINDOW_BLOCKS = 100
MAX_TXS = 30


def _rpc(method, params):
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=HEADERS, timeout=20)
    j = r.json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def _get_logs(address, topics, from_block, to_block):
    f = {"topics": topics, "fromBlock": hex(from_block), "toBlock": hex(to_block)}
    if address:
        f["address"] = address
    return _rpc("eth_getLogs", [f])


def _decimals(state, token):
    cache = state.setdefault("decimals", {})
    if token in cache:
        return cache[token]
    d = 18
    try:
        res = _rpc("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        if res and res != "0x":
            v = int(res, 16)
            if 0 <= v <= 30:
                d = v
    except Exception:
        pass
    cache[token] = d
    return d


def _prices(ids):
    out = {}
    if not ids:
        return out
    for i in range(0, len(ids), 80):
        chunk = ids[i:i + 80]
        try:
            j = requests.get("https://coins.llama.fi/prices/current/" + ",".join(chunk), timeout=15).json()
            for k, v in j.get("coins", {}).items():
                if v.get("price") is not None:
                    out[k] = float(v["price"])
        except Exception:
            pass
    return out


def step(state):
    errors = 0
    earners = []
    head_block = 0
    minted_tokens = []
    candidate_txs = 0
    priced_txs = 0
    try:
        head_block = int(_rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "earners": [], "head_block": 0}
    from_block = max(0, head_block - WINDOW_BLOCKS)

    mint_logs = []
    try:
        mint_logs = _get_logs(None, [TRANSFER, ZERO32], from_block, head_block)
    except Exception:
        errors += 1
    minted = {}
    for lg in mint_logs:
        if lg.get("data") in ("0x", "", None):
            continue
        tok = lg["address"].lower()
        if tok not in minted:
            minted[tok] = lg["transactionHash"]
        if len(minted) >= 10:
            break
    minted_tokens = list(minted.keys())

    if minted_tokens:
        transfer_logs = []
        try:
            transfer_logs = _get_logs(minted_tokens, [TRANSFER], from_block, head_block)
        except Exception:
            errors += 1
        tx_hashes = []
        seen = set()
        for lg in transfer_logs:
            h = lg["transactionHash"]
            if h not in seen:
                seen.add(h)
                tx_hashes.append(h)
        tx_hashes = tx_hashes[:MAX_TXS]
        candidate_txs = len(tx_hashes)

        records = []
        all_tokens = set()
        for txh in tx_hashes:
            try:
                tx = _rpc("eth_getTransactionByHash", [txh])
                rc = _rpc("eth_getTransactionReceipt", [txh])
            except Exception:
                errors += 1
                continue
            if not tx or not rc:
                continue
            sender = tx["from"].lower()
            value_wei = int(tx.get("value", "0x0"), 16)
            gas_used = int(rc.get("gasUsed", "0x0"), 16)
            gp = rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
            gas_price = int(gp, 16)
            net = defaultdict(int)
            for lg in rc.get("logs", []):
                topics = lg.get("topics", [])
                if len(topics) < 3 or topics[0].lower() != TRANSFER:
                    continue
                frm = "0x" + topics[1][-40:].lower()
                to = "0x" + topics[2][-40:].lower()
                data = lg.get("data", "0x")
                if data in ("0x", "", None):
                    continue
                val = int(data, 16)
                if val == 0:
                    continue
                tok = lg["address"].lower()
                if frm == sender:
                    net[tok] -= val
                if to == sender:
                    net[tok] += val
            if not net:
                continue
            records.append((txh, sender, net, value_wei, gas_used, gas_price,
                            (tx.get("to") or "").lower(), (tx.get("input") or "")[:10]))
            all_tokens.update(net.keys())

        ids = [f"linea:{t}" for t in all_tokens] + ["coingecko:ethereum"]
        prices = _prices(ids)
        eth_price = prices.get("coingecko:ethereum")
        state.setdefault("decimals", {})
        for tok in all_tokens:
            _decimals(state, tok)

        agg = defaultdict(lambda: {"profit": 0.0, "count": 0, "gas": 0.0, "txs": [], "contract": None,
                                   "selector": None, "tokens": set()})
        for txh, sender, net, value_wei, gas_used, gas_price, to, selector in records:
            token_usd = 0.0
            priced = 0
            for tok, amt in net.items():
                px = prices.get(f"linea:{tok}")
                if px is None:
                    continue
                dec = state["decimals"].get(tok, 18)
                token_usd += (amt / (10 ** dec)) * px
                priced += 1
            if priced == 0:
                continue
            priced_txs += 1
            native_usd = (value_wei / 1e18) * eth_price if eth_price else 0.0
            gas_usd = (gas_used * gas_price / 1e18) * eth_price if eth_price else 0.0
            profit = token_usd - native_usd - gas_usd
            a = agg[sender]
            a["profit"] += profit
            a["count"] += 1
            a["gas"] += gas_usd
            if len(a["txs"]) < 3:
                a["txs"].append(txh)
            if a["contract"] is None:
                a["contract"] = to
            if a["selector"] is None:
                a["selector"] = selector
            a["tokens"].update(net.keys())

        window_sec = WINDOW_BLOCKS * 2.0
        scale = 86400.0 / window_sec if window_sec > 0 else 0.0
        for sender, a in agg.items():
            if a["count"] <= 0:
                continue
            p24 = a["profit"] * scale
            if p24 <= 0:
                continue
            earners.append({
                "chain": "linea",
                "address": sender,
                "contract": a["contract"] or "",
                "method": "bridged-asset-lag: 0x0 mint のブリッジ資産を含む tx の送信者純益"
                          "（ERC20 正味×DefiLlama 実価格 − 送付ネイティブ − 実測ガス）。selector "
                          + (a["selector"] or "0x"),
                "count_24h": round(a["count"] * scale, 2),
                "est_profit_usd_24h": round(p24, 4),
                "gas_usd_avg": round(a["gas"] / a["count"], 6),
                "speed_race": "unknown",
                "evidence_tx": a["txs"],
            })
        earners.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)
        earners = earners[:10]

    return {
        "opportunities": len(earners),
        "est_net_usd": round(sum(e["est_profit_usd_24h"] for e in earners), 4),
        "positive": len(earners),
        "errors": errors,
        "head_block": head_block,
        "window_blocks": WINDOW_BLOCKS,
        "minted_tokens": len(minted_tokens),
        "candidate_txs": candidate_txs,
        "priced_txs": priced_txs,
        "earners": earners,
    }

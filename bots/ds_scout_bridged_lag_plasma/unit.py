"""ds_scout_bridged_lag_plasma: bridged-asset-lag 型の scout（notes/sources/nomipoyo.md）。

research レーンで plasma のログを読み、0x0 からの Transfer（mint）で最近作られた
ブリッジ資産を拾い、Swap V2/V3 ログの tx を receipt つきで調べて、
送信者の ERC20 正味増減 × 実価格 − 送付ネイティブ − 実測ガス を数える。
自己完結。取引の送信・署名・鍵・ファイル操作はしない。
"""
import json
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

CHAIN = "plasma"
CHAIN_ID = "9745"
RELAY = "http://127.0.0.1:8545/research/plasma"
CALLER = "ds_scout_bridged_lag_plasma"
HEADERS = {"X-QD-Caller": CALLER, "Content-Type": "application/json"}

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO_TOPIC = "0x0000000000000000000000000000000000000000000000000000000000000000"
SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"

LLAMA = "https://coins.llama.fi/prices/current/"
DEXSCREENER = "https://api.dexscreener.com/latest/dex/tokens/"
NATIVE_PSEUDO = ("0x0000000000000000000000000000000000000000",
                 "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee")

MAX_TXS = 6
MAX_PRICE_TOKENS = 12
MAX_DECIMALS_CALLS = 6
RPC_TIMEOUT = 12


def rpc(method, params, timeout=RPC_TIMEOUT):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    r = requests.post(RELAY, data=body, headers=HEADERS, timeout=timeout)
    j = r.json()
    if not isinstance(j, dict):
        raise RuntimeError("bad_rpc_response")
    if j.get("error"):
        raise RuntimeError(str(j.get("error"))[:160])
    return j.get("result")


def logs_chunked(topics, from_b, to_b, base_chunk=500, min_chunk=100, max_requests=6, deadline=None):
    logs, errors, reqs = [], 0, 0
    b, chunk = from_b, base_chunk
    while b <= to_b and reqs < max_requests:
        if deadline is not None and time.time() > deadline:
            break
        end = min(to_b, b + chunk - 1)
        reqs += 1
        try:
            res = rpc("eth_getLogs", [{"fromBlock": hex(b), "toBlock": hex(end), "topics": topics}])
            logs.extend(res or [])
            b = end + 1
            if chunk < base_chunk:
                chunk = min(base_chunk, chunk * 2)
        except Exception:
            errors += 1
            if chunk > min_chunk:
                chunk = max(min_chunk, chunk // 2)
            else:
                b = end + 1
        if len(logs) > 4000:
            break
    return logs, errors, reqs


def step(state):
    t_start = time.time()
    errors = 0

    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "chain": CHAIN, "template": "bridged-asset-lag", "head_block": None,
                "error": "head_failed", "earners": [],
                "elapsed_sec": round(time.time() - t_start, 2)}

    block_sec = 1.0
    try:
        back = min(100, head)
        if back > 0:
            t_a = int(rpc("eth_getBlockByNumber", [hex(head - back), False])["timestamp"], 16)
            t_b = int(rpc("eth_getBlockByNumber", [hex(head), False])["timestamp"], 16)
            if t_b > t_a:
                block_sec = (t_b - t_a) / back
    except Exception:
        errors += 1
    block_sec = max(0.1, block_sec)

    span_blocks = int(max(50, min(1200, round(600.0 / block_sec))))
    span_from = max(0, head - span_blocks + 1)
    window_sec = round(span_blocks * block_sec, 1)
    scale = 86400.0 / window_sec if window_sec > 0 else 0.0

    mint_blocks = min(4000, max(1200, span_blocks * 4))
    mint_from = max(0, head - mint_blocks + 1)
    logs_deadline = t_start + 30

    mint_logs, e_mint, _ = logs_chunked([TRANSFER, ZERO_TOPIC], mint_from, head,
                                        base_chunk=500, min_chunk=100, max_requests=6,
                                        deadline=logs_deadline)
    errors += e_mint

    mint_count = {}
    for lg in mint_logs:
        a = (lg.get("address") or "").lower()
        if a:
            mint_count[a] = mint_count.get(a, 0) + 1
    minted = [a for a, c in sorted(mint_count.items(), key=lambda kv: -kv[1]) if c <= 300][:10]
    minted_set = set(minted)

    swap_logs, e_swap, _ = logs_chunked([[SWAP_V2, SWAP_V3]], span_from, head,
                                        base_chunk=300, min_chunk=50, max_requests=5,
                                        deadline=logs_deadline)
    errors += e_swap
    if e_swap > 0 and not swap_logs:
        for tp in (SWAP_V2, SWAP_V3):
            if time.time() > logs_deadline:
                break
            more, e2, _ = logs_chunked([tp], span_from, head, base_chunk=300, min_chunk=50,
                                       max_requests=2, deadline=logs_deadline)
            errors += e2
            swap_logs.extend(more)

    tx_order, seen = [], set()
    for lg in swap_logs:
        h = (lg.get("transactionHash") or "").lower()
        if h and h not in seen:
            seen.add(h)
            tx_order.append(h)
        if len(tx_order) >= 40:
            break

    dec_cache = state.setdefault("dec", {})
    px_cache = state.setdefault("px", {})
    dec_calls = [0]

    def try_decimals(tok):
        if tok in dec_cache:
            return dec_cache[tok]
        if dec_calls[0] >= MAX_DECIMALS_CALLS:
            return None
        dec_calls[0] += 1
        try:
            r = rpc("eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"])
            if r and r != "0x":
                d = int(r, 16)
                if 0 <= d <= 36:
                    dec_cache[tok] = d
                    return d
        except Exception:
            return None
        return None

    def price_decimals(tokens):
        out = {}
        now = time.time()
        fresh = []
        for tok in tokens:
            c = px_cache.get(tok)
            if c and (now - c[0]) < 600 and c[1] and c[2] is not None:
                out[tok] = (float(c[1]), int(c[2]))
            else:
                fresh.append(tok)
        fresh = list(dict.fromkeys(fresh))[:MAX_PRICE_TOKENS]
        if fresh:
            coins = {}
            try:
                url = LLAMA + ",".join([f"{CHAIN}:{t}" for t in fresh] +
                                       [f"{CHAIN}:{p}" for p in NATIVE_PSEUDO])
                j = requests.get(url, timeout=15).json()
                coins = (j or {}).get("coins") or {}
            except Exception:
                coins = {}
            for p in NATIVE_PSEUDO:
                c = coins.get(f"{CHAIN}:{p}")
                if c and c.get("price"):
                    try:
                        state["native_price"] = float(c["price"])
                        break
                    except Exception:
                        pass
            for tok in fresh:
                c = coins.get(f"{CHAIN}:{tok}")
                price, dec = None, dec_cache.get(tok)
                if c and c.get("price") is not None:
                    try:
                        price = float(c["price"])
                    except Exception:
                        price = None
                    if c.get("decimals") is not None and dec is None:
                        try:
                            dec = int(c["decimals"])
                        except Exception:
                            pass
                if price is None or price <= 0:
                    try:
                        dj = requests.get(DEXSCREENER + tok, timeout=12).json()
                        best = None
                        for pr_ in (dj.get("pairs") or []):
                            if str(pr_.get("chainId")) != CHAIN_ID:
                                continue
                            try:
                                px = float(pr_.get("priceUsd"))
                            except Exception:
                                continue
                            liq = 0.0
                            try:
                                liq = float(((pr_.get("liquidity") or {}).get("usd")) or 0)
                            except Exception:
                                liq = 0.0
                            if px > 0 and (best is None or liq > best[1]):
                                best = (px, liq)
                        if best:
                            price = best[0]
                    except Exception:
                        price = None
                if price is None or price <= 0:
                    continue
                if dec is None:
                    dec = try_decimals(tok)
                if dec is None:
                    continue
                out[tok] = (price, int(dec))
                px_cache[tok] = [now, price, int(dec)]
                dec_cache[tok] = int(dec)
        return out

    processed = priced = unpriced = non_bridged = failed = 0
    native_missing_value = 0
    agg = {}
    loop_deadline = t_start + 34

    for h in tx_order[:MAX_TXS]:
        if time.time() > loop_deadline:
            break
        try:
            rc = rpc("eth_getTransactionReceipt", [h])
            tx = rpc("eth_getTransactionByHash", [h])
            if not rc or not tx:
                failed += 1
                continue
            sender = (tx.get("from") or "").lower()
            to_addr = (tx.get("to") or "").lower()
            processed += 1
            net = {}
            touched = set()
            for lg in (rc.get("logs") or []):
                tp = lg.get("topics") or []
                if len(tp) < 3 or (tp[0] or "").lower() != TRANSFER:
                    continue
                tok = (lg.get("address") or "").lower()
                if not tok:
                    continue
                touched.add(tok)
                try:
                    amt = int(lg.get("data") or "0x0", 16)
                except Exception:
                    continue
                if amt == 0:
                    continue
                frm = "0x" + tp[1][-40:].lower()
                to_ = "0x" + tp[2][-40:].lower()
                if to_ == sender:
                    net[tok] = net.get(tok, 0) + amt
                if frm == sender:
                    net[tok] = net.get(tok, 0) - amt
            if not (touched & minted_set):
                non_bridged += 1
                continue
            nonzero = {tok: v for tok, v in net.items() if v != 0}
            if not nonzero:
                unpriced += 1
                continue
            pd_ = price_decimals(list(nonzero.keys()) + list(touched & minted_set))
            if any(tok not in pd_ for tok in nonzero):
                unpriced += 1
                continue
            usd = 0.0
            for tok, v in nonzero.items():
                px, dec = pd_[tok]
                usd += (v / (10 ** dec)) * px
            try:
                val = int(tx.get("value") or "0x0", 16)
            except Exception:
                val = 0
            np_now = state.get("native_price")
            if val > 0 and not np_now:
                native_missing_value += 1
                unpriced += 1
                continue
            native_usd = (val / 1e18) * (np_now or 0.0)
            try:
                gas_used = int(rc.get("gasUsed") or "0x0", 16)
                gas_price = int(rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
            except Exception:
                gas_used, gas_price = 0, 0
            gas_usd = (gas_used * gas_price / 1e18) * (np_now or 0.0)
            profit = usd - native_usd - gas_usd
            priced += 1
            a = agg.setdefault(sender, {"count": 0, "profit": 0.0, "gas": 0.0,
                                        "to": {}, "tokens": {}, "txs": []})
            a["count"] += 1
            a["profit"] += profit
            a["gas"] += gas_usd
            a["to"][to_addr] = a["to"].get(to_addr, 0) + 1
            for tok in nonzero:
                a["tokens"][tok] = a["tokens"].get(tok, 0) + 1
            a["txs"].append(h)
        except Exception:
            failed += 1
            continue

    earners = []
    for sender, a in sorted(agg.items(), key=lambda kv: -kv[1]["profit"]):
        if a["profit"] <= 0 or a["count"] < 1:
            continue
        to_top = sorted(a["to"].items(), key=lambda kv: -kv[1])
        contract = to_top[0][0] if to_top else ""
        earners.append({
            "chain": CHAIN,
            "address": sender,
            "contract": contract,
            "method": ("bridged-asset-lag: mint されたブリッジ資産を含む Swap 送信者。"
                       "receipt の Transfer から送信者の ERC20 正味 × DefiLlama/Dexscreener 実価格 "
                       "− 送付ネイティブ − 実測ガス"
                       f"（window {span_blocks} blocks・{window_sec}s、×{round(scale, 2)} で 24 時間換算）"),
            "count_24h": round(a["count"] * scale, 2),
            "est_profit_usd_24h": round(a["profit"] * scale, 4),
            "gas_usd_avg": round(a["gas"] / a["count"], 6),
            "speed_race": "unknown",
            "evidence_tx": a["txs"][:3],
            "count_window": a["count"],
            "est_profit_usd_window": round(a["profit"], 6),
            "top_tokens": [t for t, _ in sorted(a["tokens"].items(), key=lambda kv: -kv[1])][:5],
            "window_blocks": span_blocks,
            "window_sec": window_sec,
        })
        if len(earners) >= 10:
            break

    total_usd = sum(e["est_profit_usd_window"] for e in earners)

    if len(px_cache) > 300:
        for k in list(px_cache.keys())[:len(px_cache) - 300]:
            px_cache.pop(k, None)
    if len(dec_cache) > 400:
        for k in list(dec_cache.keys())[:len(dec_cache) - 400]:
            dec_cache.pop(k, None)

    return {
        "opportunities": len(earners),
        "est_net_usd": round(total_usd, 6),
        "positive": sum(1 for e in earners if e["est_profit_usd_window"] > 0),
        "errors": errors,
        "chain": CHAIN,
        "template": "bridged-asset-lag",
        "head_block": head,
        "block_sec": round(block_sec, 3),
        "window_blocks": span_blocks,
        "window_sec": window_sec,
        "scale_to_24h": round(scale, 2),
        "mint_window_blocks": mint_blocks,
        "mint_logs": len(mint_logs),
        "minted_tokens": len(minted),
        "swap_logs": len(swap_logs),
        "candidate_txs": len(tx_order),
        "processed_txs": processed,
        "priced_txs": priced,
        "unpriced_txs": unpriced,
        "non_bridged_txs": non_bridged,
        "failed_txs": failed,
        "native_price_found": bool(state.get("native_price")),
        "native_missing_value_txs": native_missing_value,
        "earners": earners,
        "elapsed_sec": round(time.time() - t_start, 2),
    }

"""ds_thin_backrun_bsc_measure: BSC の薄い PancakeSwap V2 プールで大口スワップ後の逆張りバックランの機会を測る。

根拠: notes/earners/bsc-0x306cd1b6.md（0x306cd1b67f53b3ec51dabe461c1b7c219a951a3c。
呼び出し先 0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc の PancakeSwap V2 プールで同一ブロック逆方向スワップ）。
自己完結。中継 paper/bsc のみ。
"""
import json
import math
import time

import requests

INTERVAL_SEC = 300
ENABLED = True
RELAY = "http://127.0.0.1:8545/paper/bsc"
CALLER = "ds_thin_backrun_bsc_measure"
POOL = "0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc"
V2_SWAP = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
V3_SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
WBNB = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"
USDT = "0x55d398326f99059ff775485246999027b3197955"
THRESHOLD = 0.02
GAS_USED = 180000
FEE = 0.003


def _rpc(method, params, timeout=20):
    r = requests.post(
        RELAY,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER, "Content-Type": "application/json"},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise Exception(str(j["error"]))
    return j["result"]


def _eth_call(to, data, block="latest", timeout=20):
    return _rpc("eth_call", [{"to": to, "data": data}, block], timeout)


def _decode_uint(hexstr, idx):
    s = hexstr[2:] if hexstr.startswith("0x") else hexstr
    return int(s[idx * 64:(idx + 1) * 64], 16)


def _get_token_info(state):
    if not state.get("token0") or not state.get("token1"):
        t0 = _eth_call(POOL, "0x0dfe1681")
        t1 = _eth_call(POOL, "0xd21220a7")
        state["token0"] = ("0x" + t0[-40:]).lower()
        state["token1"] = ("0x" + t1[-40:]).lower()
    return state["token0"], state["token1"]


def _get_decimals(state, token):
    dec = state.setdefault("decimals", {})
    if token not in dec:
        res = _eth_call(token, "0x313ce567")
        dec[token] = _decode_uint(res, 0)
    return dec[token]


def _llama_price(token):
    try:
        url = "https://coins.llama.fi/prices/current/bsc:" + token
        j = requests.get(url, timeout=10).json()
        c = j.get("coins", {}).get("bsc:" + token, {})
        p = float(c.get("price", 0.0))
        return p if p > 0 else None
    except Exception:
        return None


def _get_price_usd(token, bnb_price):
    token = token.lower()
    if token == USDT:
        return 1.0
    if token == WBNB:
        return bnb_price
    return _llama_price(token)


def _get_reserves(block):
    res = _eth_call(POOL, "0x0902f1ac", hex(block))
    return _decode_uint(res, 0), _decode_uint(res, 1)


def _decode_v2_swap(data):
    s = data[2:] if data.startswith("0x") else data
    return [int(s[i * 64:(i + 1) * 64], 16) for i in range(4)]


def _estimate_profit(base_post, quote_post, fair_price, quote_dec, quote_price, fee, gas_usd):
    x = base_post
    y = quote_post
    if x <= 0 or y <= 0:
        return 0.0
    P = y / x
    k = x * y
    if P > fair_price:
        target_x = math.sqrt(k / fair_price)
        dx = target_x - x
        if dx <= 0:
            return 0.0
        dy = y - k / target_x
        profit_raw = dy - dx * fair_price
        input_quote_raw = dx * fair_price
    else:
        target_x = math.sqrt(k / fair_price)
        dx = x - target_x
        if dx <= 0:
            return 0.0
        dy = math.sqrt(k * fair_price) - y
        profit_raw = dx * fair_price - dy
        input_quote_raw = dy
    if profit_raw <= 0:
        return 0.0
    profit_human = profit_raw / (10 ** quote_dec)
    profit_usd = profit_human * quote_price
    input_value_usd = (input_quote_raw / (10 ** quote_dec)) * quote_price
    return profit_usd - input_value_usd * fee - gas_usd


def step(state):
    errors = 0
    try:
        latest = int(_rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "latest": {"error": "blockNumber"}}

    last = int(state.get("last_block", latest - 200))
    start = last + 1
    if start > latest:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0,
                "latest": {"last_block": last, "latest_block": latest, "note": "no new blocks"}}
    if latest - start > 500:
        start = latest - 500

    try:
        token0, token1 = _get_token_info(state)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "latest": {"error": "token_info"}}

    if token0 == USDT or token1 == USDT:
        quote = USDT
        base = token1 if token0 == USDT else token0
    elif token0 == WBNB or token1 == WBNB:
        quote = WBNB
        base = token1 if token0 == WBNB else token0
    else:
        quote = token1
        base = token0

    bnb_price = _llama_price(WBNB)
    if bnb_price is None:
        bnb_price = 600.0
        errors += 1

    quote_price = _get_price_usd(quote, bnb_price)
    if quote_price is None:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": errors + 1,
                "latest": {"error": "no_quote_price", "quote": quote}}

    try:
        quote_dec = _get_decimals(state, quote)
    except Exception:
        quote_dec = 18
        errors += 1

    try:
        gas_wei = int(_rpc("eth_gasPrice", []), 16)
        gas_usd = gas_wei * GAS_USED / 1e18 * bnb_price
    except Exception:
        gas_usd = 0.0
        errors += 1

    try:
        logs = _rpc("eth_getLogs", [{
            "address": POOL,
            "fromBlock": hex(start),
            "toBlock": hex(latest),
            "topics": [[V2_SWAP, V3_SWAP]],
        }], timeout=30)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": errors + 1,
                "latest": {"error": "getLogs", "start": start, "latest": latest}}

    v2logs = [l for l in logs if l.get("topics") and l["topics"][0].lower() == V2_SWAP]
    v2logs.sort(key=lambda l: (int(l["blockNumber"], 16), int(l["logIndex"], 16)))

    by_block = {}
    for l in v2logs:
        b = int(l["blockNumber"], 16)
        by_block.setdefault(b, []).append(l)

    base_idx = 0 if token0 == base else 1
    quote_idx = 1 - base_idx

    races = []
    total_net = 0.0
    positive = 0
    opp_count = 0

    for b in sorted(by_block.keys()):
        if b == 0:
            continue
        try:
            r0, r1 = _get_reserves(b - 1)
        except Exception:
            errors += 1
            continue
        logs_b = by_block[b]
        for idx, log in enumerate(logs_b):
            try:
                amt0In, amt1In, amt0Out, amt1Out = _decode_v2_swap(log["data"])
            except Exception:
                errors += 1
                continue
            pre0, pre1 = r0, r1
            post0 = pre0 + amt0In - amt0Out
            post1 = pre1 + amt1In - amt1Out
            r0, r1 = post0, post1
            if base_idx == 0:
                base_pre, quote_pre = pre0, pre1
                base_post, quote_post = post0, post1
                base_in, base_out = amt0In, amt0Out
                quote_in, quote_out = amt1In, amt1Out
            else:
                base_pre, quote_pre = pre1, pre0
                base_post, quote_post = post1, post0
                base_in, base_out = amt1In, amt1Out
                quote_in, quote_out = amt0In, amt0Out
            if base_pre <= 0 or quote_pre <= 0 or base_post <= 0 or quote_post <= 0:
                continue
            pre_price = quote_pre / base_pre
            post_price = quote_post / base_post
            impact = abs(post_price / pre_price - 1.0) if pre_price > 0 else 0.0
            if impact < THRESHOLD:
                continue
            trade_quote_raw = abs(quote_in - quote_out)
            trade_usd = (trade_quote_raw / (10 ** quote_dec)) * quote_price
            if trade_usd < 50:
                continue
            opp_count += 1
            potential_net = _estimate_profit(base_post, quote_post, pre_price, quote_dec, quote_price, FEE, gas_usd)
            large_dir = 1 if base_in > base_out else -1
            winner_tx = None
            winner_block = None
            tx_hash = log["transactionHash"]
            log_idx = int(log["logIndex"], 16)
            for other in logs_b[idx + 1:]:
                if int(other["logIndex"], 16) <= log_idx:
                    continue
                if other["transactionHash"] == tx_hash:
                    continue
                try:
                    o0In, o1In, o0Out, o1Out = _decode_v2_swap(other["data"])
                except Exception:
                    continue
                if base_idx == 0:
                    o_base_in, o_base_out = o0In, o0Out
                else:
                    o_base_in, o_base_out = o1In, o1Out
                o_dir = 1 if o_base_in > o_base_out else -1
                if o_dir == -large_dir:
                    winner_tx = other["transactionHash"]
                    winner_block = b
                    break
            if winner_tx is None:
                for other in by_block.get(b + 1, []):
                    try:
                        o0In, o1In, o0Out, o1Out = _decode_v2_swap(other["data"])
                    except Exception:
                        continue
                    if base_idx == 0:
                        o_base_in, o_base_out = o0In, o0Out
                    else:
                        o_base_in, o_base_out = o1In, o1Out
                    o_dir = 1 if o_base_in > o_base_out else -1
                    if o_dir == -large_dir:
                        winner_tx = other["transactionHash"]
                        winner_block = b + 1
                        break
            race = "lost" if winner_tx else "unknown"
            est_net = 0.0 if winner_tx else potential_net
            if est_net > 0:
                positive += 1
            total_net += est_net
            races.append({
                "tx": tx_hash,
                "block": b,
                "impact": round(impact, 4),
                "trade_usd": round(trade_usd, 2),
                "potential_net_usd": round(potential_net, 4),
                "est_net_usd": round(est_net, 4),
                "race": race,
                "detect_block": b,
                "winner_block": winner_block,
                "winner_tx": winner_tx,
            })

    state["last_block"] = latest
    return {
        "opportunities": opp_count,
        "est_net_usd": round(total_net, 4),
        "positive": positive,
        "errors": errors,
        "latest": {
            "pool": POOL,
            "token0": token0,
            "token1": token1,
            "base": base,
            "quote": quote,
            "quote_price_usd": quote_price,
            "gas_usd": round(gas_usd, 6),
            "last_block": latest,
            "scanned_from": start,
            "races": races[-10:],
            "race_counts": {
                "lost": sum(1 for r in races if r["race"] == "lost"),
                "unknown": sum(1 for r in races if r["race"] == "unknown"),
                "won": 0,
            },
        },
    }

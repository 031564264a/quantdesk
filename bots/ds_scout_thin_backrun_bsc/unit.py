"""ds_scout_thin_backrun_bsc（scout）：BSC の PancakeSwap V2 系プールで、同じブロック内に
反対方向の Swap が続けて入った「歪み直後のバックラン」を行ったアドレスを拾う。

型：thin-pool-backrun（notes/sources/nomipoyo.md、オーナー共有 2026-12-14）。
成果は earners（送信者・推定利益・ガス・証拠 tx）で、サーバーが notes/earners/ に記録する。
自己完結。research レーンの中継だけを読み、署名・送金はしない。
"""
import time

import requests

INTERVAL_SEC = 600
ENABLED = True
RELAY = "http://127.0.0.1:8545/research/bsc"
CALLER = "ds_scout_thin_backrun_bsc"
SWAP_TOPIC = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
WBNB = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"
DEXSCREENER = "https://api.dexscreener.com/latest/dex/tokens/"
HEADERS = {"X-QD-Caller": CALLER, "Content-Type": "application/json"}
BLOCK_WINDOW = 15
FALLBACK_WINDOWS = (8, 4)
GAS_UNITS = 150000
TX_FETCH_CAP = 80


def rpc(method, params):
    r = requests.post(RELAY, headers=HEADERS,
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      timeout=30)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j.get("error"))[:200])
    return j.get("result")


def eth_call(to, data):
    try:
        return rpc("eth_call", [{"to": to, "data": data}, "latest"])
    except Exception:
        return None


def hex_to_int(s):
    if not s or s == "0x":
        return 0
    try:
        return int(s, 16)
    except Exception:
        return 0


def parse_swap(log):
    topics = log.get("topics") or []
    if len(topics) < 3:
        return None
    data = log.get("data") or "0x"
    if data.startswith("0x"):
        data = data[2:]
    if len(data) < 256:
        return None
    try:
        a0in = int(data[0:64], 16)
        a1in = int(data[64:128], 16)
        a0out = int(data[128:192], 16)
        a1out = int(data[192:256], 16)
    except Exception:
        return None
    if a0in == 0 and a1in == 0 and a0out == 0 and a1out == 0:
        return None
    if a0in > 0 or a1out > 0:
        direction = 0
        amt_in, amt_out = a0in, a1out
    else:
        direction = 1
        amt_in, amt_out = a1in, a0out
    return {
        "pool": (log.get("address") or "").lower(),
        "tx": (log.get("transactionHash") or "").lower(),
        "block": hex_to_int(log.get("blockNumber")),
        "log_index": hex_to_int(log.get("logIndex")),
        "sender": "0x" + topics[1][-40:].lower(),
        "to": "0x" + topics[2][-40:].lower(),
        "direction": direction,
        "amt_in": amt_in,
        "amt_out": amt_out,
    }


def pool_tokens(pool, state):
    store = state.setdefault("pool_tokens", {})
    if pool in store:
        return store[pool]
    t0 = eth_call(pool, "0x0dfe1681")
    t1 = eth_call(pool, "0xd21220a7")
    if not t0 or not t1 or t0 == "0x" or t1 == "0x" or len(t0) < 42 or len(t1) < 42:
        store[pool] = None
        return None
    toks = ["0x" + t0[-40:].lower(), "0x" + t1[-40:].lower()]
    store[pool] = toks
    return toks


def token_decimals(addr, cache):
    if addr in cache:
        return cache[addr]
    d = eth_call(addr, "0x313ce567")
    dec = hex_to_int(d) if d and d != "0x" else 18
    if dec <= 0 or dec > 36:
        dec = 18
    cache[addr] = dec
    return dec


def token_price(addr, cache):
    if addr in cache:
        return cache[addr]
    cache[addr] = None
    try:
        r = requests.get(DEXSCREENER + addr, timeout=10).json()
    except Exception:
        return None
    best = None
    for p in (r.get("pairs") or []):
        try:
            base = ((p.get("baseToken") or {}).get("address") or "").lower()
            quote = ((p.get("quoteToken") or {}).get("address") or "").lower()
            pu = float(p.get("priceUsd") or 0)
            if pu <= 0:
                continue
            if base == addr:
                cand = pu
            elif quote == addr:
                pn = float(p.get("priceNative") or 0)
                if pn <= 0:
                    continue
                cand = pu / pn
            else:
                continue
            liq = float(((p.get("liquidity") or {}).get("usd") or 0))
            if cand > 0 and (best is None or liq > best[0]):
                best = (liq, cand)
        except Exception:
            continue
    cache[addr] = best[1] if best else None
    return cache[addr]


def step(state):
    t0 = time.time()
    errors = 0
    earners_out = []
    try:
        head = hex_to_int(rpc("eth_blockNumber", []))
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "earners": [], "note": "eth_blockNumber failed"}
    logs = None
    used = 0
    for w in (BLOCK_WINDOW,) + FALLBACK_WINDOWS:
        fb = max(0, head - w + 1)
        try:
            res = rpc("eth_getLogs", [{"fromBlock": hex(fb), "toBlock": hex(head),
                                       "topics": [SWAP_TOPIC]}])
        except Exception:
            errors += 1
            continue
        if res is not None:
            logs = res
            used = w
            break
    if logs is None:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": errors or 1,
                "earners": [], "window_blocks": 0, "swaps_scanned": 0}

    parsed = []
    for lg in logs:
        p = parse_swap(lg)
        if p:
            parsed.append(p)

    groups = {}
    for p in parsed:
        groups.setdefault((p["block"], p["pool"]), []).append(p)
    candidates = []
    for items in groups.values():
        if len(items) < 2:
            continue
        items.sort(key=lambda x: x["log_index"])
        seen = set()
        for it in items:
            if (1 - it["direction"]) in seen:
                candidates.append(it)
            seen.add(it["direction"])

    try:
        gp = hex_to_int(rpc("eth_gasPrice", []))
    except Exception:
        gp = 0
        errors += 1

    price_cache = {}
    dec_cache = {}
    bnb = token_price(WBNB, price_cache) or 0.0
    gas_usd = (gp * 1e-18) * GAS_UNITS * bnb if bnb else 0.0

    tx_cache = {}
    agg = {}
    opps = 0
    est = 0.0
    pos = 0
    for it in candidates:
        toks = pool_tokens(it["pool"], state)
        if not toks:
            continue
        if it["direction"] == 0:
            tin, tout = toks[0], toks[1]
        else:
            tin, tout = toks[1], toks[0]
        din = token_decimals(tin, dec_cache)
        dout = token_decimals(tout, dec_cache)
        pin = token_price(tin, price_cache)
        pout = token_price(tout, price_cache)
        if not pin or not pout:
            continue
        in_usd = (it["amt_in"] / (10 ** din)) * pin
        out_usd = (it["amt_out"] / (10 ** dout)) * pout
        if in_usd <= 0:
            continue
        profit = out_usd - in_usd - gas_usd
        tx = it["tx"]
        frm, to_addr = None, None
        if tx:
            if tx not in tx_cache and len(tx_cache) < TX_FETCH_CAP:
                try:
                    t = rpc("eth_getTransactionByHash", [tx]) or {}
                    tx_cache[tx] = ((t.get("from") or "").lower() or None,
                                    (t.get("to") or "").lower() or None)
                except Exception:
                    tx_cache[tx] = (None, None)
            frm, to_addr = tx_cache.get(tx, (None, None))
        addr = frm or it["to"]
        if not addr:
            continue
        opps += 1
        est += profit
        if profit > 0:
            pos += 1
        e = agg.setdefault(addr, {"count": 0, "profit": 0.0, "gas": [], "txs": [],
                                  "pool": it["pool"], "contract": to_addr or it["pool"]})
        e["count"] += 1
        e["profit"] += profit
        e["gas"].append(gas_usd)
        if to_addr and e["contract"] == it["pool"]:
            e["contract"] = to_addr
        if tx and tx not in e["txs"] and len(e["txs"]) < 3:
            e["txs"].append(tx)

    for addr, e in agg.items():
        earners_out.append({
            "chain": "bsc",
            "address": addr,
            "contract": e.get("contract") or e["pool"],
            "method": "thin-pool backrun: 同一ブロック内で同じ PancakeSwap V2 系プールに反対方向の Swap（歪み直後の逆張り）",
            "count_24h": e["count"],
            "est_profit_usd_24h": round(e["profit"], 4),
            "gas_usd_avg": round(sum(e["gas"]) / len(e["gas"]), 6) if e["gas"] else 0.0,
            "speed_race": "yes",
            "evidence_tx": e["txs"],
        })
    earners_out.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)
    earners_out = earners_out[:10]

    return {
        "opportunities": opps,
        "est_net_usd": round(est, 4),
        "positive": pos,
        "errors": errors,
        "earners": earners_out,
        "earners_count": len(earners_out),
        "swaps_scanned": len(parsed),
        "candidates": len(candidates),
        "window_blocks": used,
        "head_block": head,
        "gas_usd_sample": round(gas_usd, 6),
        "sec": round(time.time() - t0, 2),
    }

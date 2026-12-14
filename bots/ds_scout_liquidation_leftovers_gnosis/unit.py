"""ds_scout_liquidation_leftovers_gnosis: Aave v3（Gnosis）の清算イベントを約24時間分読み、
清算者ごとの実測純益（担保評価額 − 返済負債額 − 実測ガス）を出す scout。
template: liquidation-leftovers（notes/sources/nomipoyo.md）。自己完結。
"""
import json
import time
from collections import defaultdict

import requests
from eth_abi import decode
from Crypto.Hash import keccak

INTERVAL_SEC = 3600
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_liquidation_leftovers_gnosis"
CHAIN = "gnosis"
LLAMA_CHAIN = "xdai"
POOL = "0xb50201558B00496A145fE76f7424749556E000e8"
WXDAI = "0xe91d153e0b41518a2ce8dd3d7944fa863463a97d"
LOOKBACK_BLOCKS = 17000
CHUNK = 1000
MAX_EVENTS = 400
MAX_RECEIPTS = 40


def _rpc(method, params, timeout=20):
    r = requests.post(
        "%s/research/%s" % (RELAY, CHAIN),
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"]))
    return j["result"]


def _topic0():
    k = keccak.new(digest_bits=256)
    k.update(b"LiquidationCall(address,address,address,uint256,uint256,address,bool)")
    return "0x" + k.hexdigest()


def _topic_addr(t):
    return "0x" + t[-40:].lower()


def _to_int(h, default=0):
    try:
        return int(h, 16)
    except Exception:
        return default


def _decimals(tok, cache):
    t = tok.lower()
    if t in cache:
        return cache[t]
    try:
        res = _rpc("eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"], timeout=15)
        d = _to_int(res, -1)
        if d < 0 or d > 36:
            d = -1
    except Exception:
        d = -1
    cache[t] = d
    return d


def _fetch_prices(tokens):
    out = {}
    if not tokens:
        return out
    for prefix in (LLAMA_CHAIN, "gnosis"):
        keys = [prefix + ":" + t for t in sorted(tokens)]
        try:
            url = "https://coins.llama.fi/prices/current/" + ",".join(keys)
            j = requests.get(url, timeout=20).json()
            coins = j.get("coins", {})
        except Exception:
            continue
        for t in tokens:
            c = coins.get(prefix + ":" + t)
            if c and c.get("price") is not None:
                out[t] = float(c["price"])
        if out:
            break
    return out


def step(state):
    t0 = time.time()
    errors = 0
    try:
        latest = _to_int(_rpc("eth_blockNumber", []), -1)
    except Exception:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "chain": CHAIN, "pool": POOL}
    if latest < 0:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "chain": CHAIN, "pool": POOL}
    try:
        code = _rpc("eth_getCode", [POOL, "latest"], timeout=15)
        if not code or code in ("0x", "0x0"):
            return {"errors": 2, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                    "chain": CHAIN, "pool": POOL, "pool_has_code": False,
                    "latest_block": latest}
    except Exception:
        errors += 1

    start_block = max(0, latest - LOOKBACK_BLOCKS + 1)
    topic0 = _topic0()
    logs = []
    seen = set()
    chunk = CHUNK
    b = latest
    rpc_calls = 0
    blocks_scanned = 0
    while b >= start_block and rpc_calls < 60 and (time.time() - t0) < 30:
        lo = max(start_block, b - chunk + 1)
        try:
            res = _rpc("eth_getLogs", [{
                "address": POOL,
                "fromBlock": hex(lo),
                "toBlock": hex(b),
                "topics": [topic0],
            }], timeout=25)
            rpc_calls += 1
            if res:
                for lg in res:
                    key = (lg.get("transactionHash"), lg.get("logIndex"))
                    if key not in seen:
                        seen.add(key)
                        logs.append(lg)
            blocks_scanned += (b - lo + 1)
            b = lo - 1
        except Exception:
            rpc_calls += 1
            if chunk > 100:
                chunk = max(100, chunk // 2)
            else:
                errors += 1
                b = lo - 1

    events = []
    token_counts = defaultdict(int)
    for lg in logs[:MAX_EVENTS]:
        try:
            topics = lg.get("topics") or []
            if len(topics) < 4:
                continue
            coll = _topic_addr(topics[1])
            debt = _topic_addr(topics[2])
            data = lg.get("data") or "0x"
            debt_amt, coll_amt, liquidator, _recv = decode(
                ["uint256", "uint256", "address", "bool"], bytes.fromhex(data[2:])
            )
            tx = (lg.get("transactionHash") or "").lower()
            events.append({
                "tx": tx,
                "block": _to_int(lg.get("blockNumber"), 0),
                "coll": coll,
                "debt": debt,
                "debt_amt": int(debt_amt),
                "coll_amt": int(coll_amt),
                "liquidator": str(liquidator).lower(),
            })
            token_counts[coll] += 1
            token_counts[debt] += 1
        except Exception:
            errors += 1

    tokens = set([WXDAI.lower()])
    for t, _cnt in sorted(token_counts.items(), key=lambda x: x[1], reverse=True)[:30]:
        tokens.add(t)
    dec_cache = {}
    for t in sorted(tokens):
        _decimals(t, dec_cache)
    prices = _fetch_prices(tokens)
    if not prices:
        errors += 1
    native_price = prices.get(WXDAI.lower())
    if native_price is None:
        native_price = 1.0

    priced = []
    unpriced = 0
    for ev in events:
        pc = prices.get(ev["coll"])
        pd = prices.get(ev["debt"])
        dc = dec_cache.get(ev["coll"], -1)
        dd = dec_cache.get(ev["debt"], -1)
        if pc is None or pd is None or dc < 0 or dd < 0:
            unpriced += 1
            continue
        gross = (ev["coll_amt"] / (10 ** dc)) * pc - (ev["debt_amt"] / (10 ** dd)) * pd
        ev["gross"] = gross
        priced.append(ev)

    gas_price_wei = 0
    try:
        gas_price_wei = _to_int(_rpc("eth_gasPrice", [], timeout=15), 0)
    except Exception:
        errors += 1

    tx_order = []
    for ev in sorted(priced, key=lambda x: x.get("gross", 0.0), reverse=True):
        if ev["tx"] and ev["tx"] not in tx_order:
            tx_order.append(ev["tx"])

    tx_gas = {}
    for tx in tx_order[:MAX_RECEIPTS]:
        if (time.time() - t0) > 48:
            break
        try:
            rc = _rpc("eth_getTransactionReceipt", [tx], timeout=20)
            if not rc:
                continue
            gu = _to_int(rc.get("gasUsed"), 0)
            gp = _to_int(rc.get("effectiveGasPrice"), 0)
            if gp <= 0:
                gp = gas_price_wei
            if gu > 0 and gp > 0:
                tx_gas[tx] = (gu * gp / 1e18) * native_price
        except Exception:
            errors += 1

    gas_vals = [v for v in tx_gas.values() if v > 0]
    if gas_vals:
        gs = sorted(gas_vals)
        fallback_gas = gs[len(gs) // 2]
    elif gas_price_wei > 0:
        fallback_gas = (250000 * gas_price_wei / 1e18) * native_price
    else:
        fallback_gas = 0.0

    groups = {}
    for ev in priced:
        tx = ev["tx"]
        gas = tx_gas.get(tx)
        if gas is None:
            gas = fallback_gas
        net = ev.get("gross", 0.0) - gas
        liq = ev["liquidator"]
        d = groups.get(liq)
        if d is None:
            d = {"count": 0, "net": 0.0, "gas": 0.0, "txs": [], "colls": set()}
            groups[liq] = d
        d["count"] += 1
        d["net"] += net
        d["gas"] += gas
        if tx and tx not in d["txs"]:
            d["txs"].append(tx)
        d["colls"].add(ev["coll"])

    earners = []
    for addr, d in groups.items():
        net = round(d["net"], 4)
        if net <= 0:
            continue
        colls = ",".join(sorted(d["colls"])[:3])
        method = (
            "Aave v3 LiquidationCall（担保 %s 等）の清算者。観測 %d ブロック"
            "（約 %.1f 時間、窓内実測・24時間換算なし）。担保評価額−返済負債額−実測ガス"
            "（担保売却の価格影響は未計上）"
        ) % (colls, blocks_scanned, blocks_scanned * 5.0 / 3600.0)
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": POOL,
            "method": method,
            "count_24h": d["count"],
            "est_profit_usd_24h": net,
            "gas_usd_avg": round(d["gas"] / max(1, d["count"]), 6),
            "speed_race": "unknown",
            "evidence_tx": d["txs"][:5],
        })
    earners.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]
    total_net = round(sum(e["est_profit_usd_24h"] for e in earners), 4)

    return {
        "errors": errors,
        "opportunities": len(priced),
        "est_net_usd": total_net,
        "positive": len(earners),
        "chain": CHAIN,
        "pool": POOL,
        "latest_block": latest,
        "start_block": start_block,
        "blocks_scanned": blocks_scanned,
        "window_hours_est": round(blocks_scanned * 5.0 / 3600.0, 2),
        "logs_found": len(logs),
        "events": len(events),
        "events_capped": len(logs) > MAX_EVENTS,
        "priced_events": len(priced),
        "unpriced_events": unpriced,
        "liquidators": len(groups),
        "rpc_calls": rpc_calls,
        "receipts_ok": len(tx_gas),
        "tokens_priced": len(prices),
        "earners": earners,
    }

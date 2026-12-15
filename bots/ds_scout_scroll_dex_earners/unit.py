"""ds_scout_scroll_dex_earners: Scroll の DEX Swap 送信者から反復して純プラスの主体を探す scout。

research レーンで GeckoTerminal 出来高上位プールの Swap ログを読み、receipt の Transfer ログから
送信者(tx.from)の ERC20 純増減を DefiLlama 実価格で USD 化し、送付ネイティブと実測ガスを引いて集計する。
自己完結（他の bot / quantdesk は import しない）。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "scroll"
GECKO_NET = "scroll"
CALLER = "ds_scout_scroll_dex_earners"
RPC = f"{RELAY}/research/{CHAIN}"

GECKO_URL = f"https://api.geckoterminal.com/api/v2/networks/{GECKO_NET}/pools"
LLAMA_URL = "https://coins.llama.fi/prices/current/"
NATIVE_KEY = "coingecko:ethereum"

SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

BLOCK_WINDOW = 120
BLOCK_TIME_SEC = 3.0
MAX_POOLS = 8
MAX_TXS = 15
LOG_CHUNK = 60
STEP_BUDGET_SEC = 45.0

KNOWN_DECIMALS = {
    "0x5300000000000000000000000000000000000004": 18,
    "0x06efdbff2a14a7c8e15944d1f4a48f9f95f663a4": 6,
}


def _left(deadline):
    return deadline - time.time()


def _rpc(method, params, deadline, timeout=12.0):
    t = min(timeout, max(1.0, _left(deadline)))
    r = requests.post(
        RPC,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER, "Content-Type": "application/json"},
        timeout=t,
    )
    r.raise_for_status()
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def _get_json(url, params, deadline, timeout=12.0):
    t = min(timeout, max(1.0, _left(deadline)))
    r = requests.get(url, params=params, headers={"User-Agent": CALLER}, timeout=t)
    r.raise_for_status()
    return r.json()


def _hex_int(x, default=0):
    if x is None:
        return default
    if isinstance(x, int):
        return x
    try:
        return int(x, 16)
    except Exception:
        return default


def _topic_addr(t):
    if not t:
        return ""
    s = str(t).lower()
    return "0x" + s[-40:]


def _pools(deadline, errors):
    j = None
    for params in ({"page": 1, "sort": "h24_volume_usd_desc"}, {"page": 1}):
        try:
            cand = _get_json(GECKO_URL, params, deadline)
            if cand and cand.get("data"):
                j = cand
                break
        except Exception:
            errors += 1
    if not j:
        return [], errors
    out = []
    for item in j.get("data") or []:
        a = item.get("attributes") or {}
        addr = str(a.get("address") or "").lower()
        if len(addr) == 42 and addr.startswith("0x"):
            out.append({"address": addr})
        if len(out) >= MAX_POOLS:
            break
    return out, errors


def _swap_logs(pool_addrs, head, deadline, errors):
    logs = []
    if not pool_addrs:
        return logs, errors
    from_block = max(0, head - BLOCK_WINDOW + 1)
    b = from_block
    while b <= head and _left(deadline) > 3.0:
        e = min(head, b + LOG_CHUNK - 1)
        try:
            res = _rpc(
                "eth_getLogs",
                [{
                    "fromBlock": hex(b),
                    "toBlock": hex(e),
                    "address": pool_addrs,
                    "topics": [[SWAP_V2, SWAP_V3]],
                }],
                deadline,
                timeout=15.0,
            )
            if isinstance(res, list):
                logs.extend(res)
        except Exception:
            errors += 1
        b = e + 1
    return logs, errors


def _select_txs(logs, max_txs):
    best = {}
    for lg in logs:
        h = str(lg.get("transactionHash") or "").lower()
        if not h or not h.startswith("0x"):
            continue
        bn = _hex_int(lg.get("blockNumber"))
        if h not in best or bn > best[h]:
            best[h] = bn
    ordered = [h for h, _ in sorted(best.items(), key=lambda kv: kv[1])]
    total = len(ordered)
    if total <= max_txs:
        return ordered, total
    step = total / float(max_txs)
    picked = [ordered[int(i * step)] for i in range(max_txs)]
    return picked, total


def _fetch_txs(tx_hashes, deadline, errors):
    rows = []
    for h in tx_hashes:
        if _left(deadline) < 4.0:
            break
        rc = None
        try:
            rc = _rpc("eth_getTransactionReceipt", [h], deadline, timeout=15.0)
        except Exception:
            errors += 1
        if rc is None:
            continue
        if _hex_int(rc.get("status"), 1) == 0:
            continue
        tx = None
        if _left(deadline) < 3.0:
            break
        try:
            tx = _rpc("eth_getTransactionByHash", [h], deadline, timeout=12.0)
        except Exception:
            errors += 1
            tx = None
        if tx is None:
            # 送付ネイティブが分からないと利益を過大にするので、この tx は使わない
            continue
        rows.append({"tx_hash": h, "receipt": rc, "tx": tx})
    return rows, errors


def _sender_net_tokens(rc):
    sender = str(rc.get("from") or "").lower()
    net = {}
    for lg in rc.get("logs") or []:
        topics = lg.get("topics") or []
        if len(topics) < 3:
            continue
        if str(topics[0]).lower() != TRANSFER:
            continue
        token = str(lg.get("address") or "").lower()
        if not token:
            continue
        frm = _topic_addr(topics[1])
        to = _topic_addr(topics[2])
        val = _hex_int(lg.get("data"))
        if val <= 0:
            continue
        if frm == sender:
            net[token] = net.get(token, 0) - val
        if to == sender:
            net[token] = net.get(token, 0) + val
    return sender, {k: v for k, v in net.items() if v != 0}


def _fetch_decimals(tokens, cache, deadline, errors):
    out = {}
    for t in tokens:
        if t in cache:
            out[t] = cache[t]
            continue
        if _left(deadline) < 3.0:
            out[t] = None
            continue
        try:
            res = _rpc("eth_call", [{"to": t, "data": "0x313ce567"}, "latest"], deadline, timeout=10.0)
            d = _hex_int(res, -1)
            if d <= 0 or d > 36:
                out[t] = None
                errors += 1
                continue
            cache[t] = d
            out[t] = d
        except Exception:
            errors += 1
            out[t] = None
    return out, errors


def _fetch_prices(tokens, deadline, errors):
    prices = {}
    queries = [NATIVE_KEY] + [f"{CHAIN}:{t}" for t in tokens]
    for i in range(0, len(queries), 50):
        chunk = queries[i:i + 50]
        if _left(deadline) < 3.0:
            break
        url = LLAMA_URL + ",".join(chunk)
        try:
            j = _get_json(url, None, deadline, timeout=15.0)
        except Exception:
            errors += 1
            continue
        coins = j.get("coins") or {}
        for k, v in coins.items():
            kl = str(k).lower()
            p = (v or {}).get("price")
            if not isinstance(p, (int, float)) or p <= 0:
                continue
            if kl.startswith("coingecko:"):
                prices[NATIVE_KEY] = float(p)
            else:
                prices[kl.split(":")[-1]] = float(p)
    if NATIVE_KEY not in prices:
        errors += 1
    return prices, errors


def _compute_rows(rows, decimals, prices):
    eth_price = prices.get(NATIVE_KEY, 0.0)
    items = []
    for row in rows:
        rc = row["receipt"]
        tx = row["tx"]
        sender, net = _sender_net_tokens(rc)
        if not sender:
            continue
        usd = 0.0
        tok_usd = {}
        missing = []
        for token, raw in net.items():
            p = prices.get(token)
            dec = decimals.get(token)
            if p is None or p <= 0 or dec is None:
                missing.append(token)
                continue
            v = raw / float(10 ** dec) * p
            usd += v
            tok_usd[token] = v
        if missing or eth_price <= 0:
            items.append({
                "sender": sender,
                "priced": False,
                "unpriced": missing,
                "tx_hash": row["tx_hash"],
                "to": str(rc.get("to") or "").lower(),
            })
            continue
        gas_wei = (_hex_int(rc.get("gasUsed")) * _hex_int(rc.get("effectiveGasPrice"), 0)
                   + _hex_int(rc.get("l1Fee"), 0))
        gas_usd = gas_wei / 1e18 * eth_price
        val_wei = _hex_int(tx.get("value"), 0)
        native_usd = val_wei / 1e18 * eth_price
        net_usd = usd - gas_usd - native_usd
        sel = str(tx.get("input") or "")[:10].lower()
        items.append({
            "sender": sender,
            "priced": True,
            "net_usd": net_usd,
            "gas_usd": gas_usd,
            "tokens": tok_usd,
            "tx_hash": row["tx_hash"],
            "to": str(rc.get("to") or "").lower(),
            "selector": sel,
        })
    return items


def _aggregate(items, scale):
    agg = {}
    for it in items:
        if not it.get("priced"):
            continue
        s = it["sender"]
        a = agg.setdefault(s, {
            "net_usd": 0.0, "count": 0, "gas_sum": 0.0,
            "tokens": {}, "txs": [], "tos": {}, "selectors": {},
        })
        a["net_usd"] += it["net_usd"]
        a["count"] += 1
        a["gas_sum"] += it["gas_usd"]
        for t, v in it.get("tokens", {}).items():
            a["tokens"][t] = a["tokens"].get(t, 0.0) + v
        a["txs"].append(it["tx_hash"])
        if it.get("to"):
            a["tos"][it["to"]] = a["tos"].get(it["to"], 0) + 1
        if it.get("selector"):
            a["selectors"][it["selector"]] = a["selectors"].get(it["selector"], 0) + 1
    earners = []
    for addr, a in agg.items():
        if a["count"] <= 0:
            continue
        top_tokens = sorted(a["tokens"].items(), key=lambda kv: abs(kv[1]), reverse=True)[:3]
        top_to = sorted(a["tos"].items(), key=lambda kv: kv[1], reverse=True)
        top_sel = sorted(a["selectors"].items(), key=lambda kv: kv[1], reverse=True)
        contract = top_to[0][0] if top_to else ""
        sel = top_sel[0][0] if top_sel else ""
        method = (
            "DEX Swap 送信者（tx.from の ERC20 純増×DefiLlama 実価格 − 送付ネイティブ − 実測ガス; "
            f"selector {sel}; top_tokens {','.join(t for t, _ in top_tokens)}）"
        )
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": contract,
            "method": method,
            "count_24h": round(a["count"] * scale, 2),
            "est_profit_usd_24h": round(a["net_usd"] * scale, 4),
            "gas_usd_avg": round(a["gas_sum"] / a["count"], 8),
            "speed_race": "unknown",
            "evidence_tx": a["txs"][:3],
            "_raw_usd": a["net_usd"],
            "_count": a["count"],
        })
    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)
    return earners


def step(state):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    errors = 0
    state = state if isinstance(state, dict) else {}
    dec_cache = state.setdefault("decimals", {})
    for k, v in KNOWN_DECIMALS.items():
        dec_cache.setdefault(k, v)

    pools, errors = _pools(deadline, errors)
    pool_addrs = [p["address"] for p in pools]

    head = None
    try:
        bn = _rpc("eth_blockNumber", [], deadline, timeout=12.0)
        head = _hex_int(bn, -1)
        if head is not None and head < 0:
            head = None
    except Exception:
        errors += 1

    logs = []
    if head is not None and pool_addrs:
        logs, errors = _swap_logs(pool_addrs, head, deadline, errors)

    tx_hashes, unique_n = _select_txs(logs, MAX_TXS)
    rows, errors = _fetch_txs(tx_hashes, deadline, errors)

    tokens = set()
    for row in rows:
        _, net = _sender_net_tokens(row["receipt"])
        for t in net:
            tokens.add(t)
    token_list = sorted(tokens)

    decimals, errors = _fetch_decimals(token_list, dec_cache, deadline, errors)
    prices, errors = _fetch_prices(token_list, deadline, errors)
    items = _compute_rows(rows, decimals, prices)

    if head is None:
        from_block = 0
        blocks_used = 1
    else:
        from_block = max(0, head - BLOCK_WINDOW + 1)
        blocks_used = max(1, head - from_block + 1)
    scale = 86400.0 / (blocks_used * BLOCK_TIME_SEC)

    earners_all = _aggregate(items, scale)
    earners = []
    for e in earners_all[:10]:
        earners.append({
            "chain": e["chain"],
            "address": e["address"],
            "contract": e["contract"],
            "method": e["method"],
            "count_24h": e["count_24h"],
            "est_profit_usd_24h": e["est_profit_usd_24h"],
            "gas_usd_avg": e["gas_usd_avg"],
            "speed_race": e["speed_race"],
            "evidence_tx": e["evidence_tx"],
        })

    priced_items = [it for it in items if it.get("priced")]
    unpriced_n = len([it for it in items if not it.get("priced")])
    est_obs = sum(it["net_usd"] for it in priced_items)
    positive_addr = len([e for e in earners_all if e["_raw_usd"] > 0])

    return {
        "opportunities": unique_n,
        "est_net_usd": round(est_obs, 6),
        "positive": positive_addr,
        "errors": errors,
        "earners": earners,
        "chains": {
            CHAIN: {
                "pools": len(pool_addrs),
                "head_block": head,
                "from_block": from_block,
                "swap_logs": len(logs),
                "tx_unique": unique_n,
                "tx_processed": len(rows),
                "priced_txs": len(priced_items),
                "unpriced_txs": unpriced_n,
                "scale_to_24h": round(scale, 2),
            }
        },
        "elapsed_sec": round(time.time() - t0, 2),
    }

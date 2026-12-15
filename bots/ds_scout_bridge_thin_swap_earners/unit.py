"""ds_scout_bridge_thin_swap_earners：bridged-asset-lag 型の scout。

research レーンで Swap ログ（V2/V3）を読み、tx 送信者の ERC20 正味増減を receipt の
Transfer から計算し、DefiLlama の実価格・decimals で USD 化して「送付ネイティブ＋実測ガス」
を引く。繰り返しプラスになる送信者を earners に返す。自己完結・署名なし・送金なし。
"""
import time

import requests

INTERVAL_SEC = 3600
ENABLED = True

NAME = "ds_scout_bridge_thin_swap_earners"
RELAY = "http://127.0.0.1:8545"
HEAD = {"X-QD-Caller": NAME, "Content-Type": "application/json"}

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
V2_SWAP = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
V3_SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"

# (中継のチェーン名, DefiLlama のチェーン名, ネイティブ価格のキー)
CHAINS = [
    ("linea", "linea", "coingecko:ethereum"),
    ("scroll", "scroll", "coingecko:ethereum"),
    ("gnosis", "gnosis", "coingecko:xdai"),
    ("celo", "celo", "coingecko:celo"),
    ("metis", "metis", "coingecko:metis-token"),
]

SCAN_BLOCKS = 900
CHUNK = 300
MAX_TX_PER_CHAIN = 6
METHOD = ("bridged-asset-lag scout: V2/V3 Swap ログの tx 送信者の ERC20 正味増減"
          "×DefiLlama 実価格 − 送付ネイティブ − 実測ガス（送信者のみ・窓内実測）")


def rpc(chain, method, params, timeout=15):
    try:
        r = requests.post(f"{RELAY}/research/{chain}",
                          json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                          headers=HEAD, timeout=timeout)
        j = r.json()
        if isinstance(j, dict) and "result" in j:
            return j["result"], False
        return None, True
    except Exception:  # noqa: BLE001
        return None, True


def get_logs_range(chain, start, end, deadline, depth=0):
    errs = 0
    if start > end or time.time() > deadline:
        return [], errs
    res, err = rpc(chain, "eth_getLogs", [{"fromBlock": hex(start), "toBlock": hex(end),
                                          "topics": [[V2_SWAP, V3_SWAP]]}])
    if not err and res is not None:
        return res, 0
    errs += 1
    out, ok = [], False
    for t in (V2_SWAP, V3_SWAP):
        res2, err2 = rpc(chain, "eth_getLogs", [{"fromBlock": hex(start), "toBlock": hex(end),
                                                 "topics": [t]}])
        if not err2 and res2 is not None:
            out.extend(res2)
            ok = True
        else:
            errs += 1
    if ok:
        return out, errs
    if depth < 2 and (end - start) >= 60 and time.time() < deadline:
        mid = (start + end) // 2
        a, e1 = get_logs_range(chain, start, mid, deadline, depth + 1)
        b, e2 = get_logs_range(chain, mid + 1, end, deadline, depth + 1)
        return a + b, errs + e1 + e2
    return [], errs


def collect_chain(chain, deadline):
    errors = 0
    res, err = rpc(chain, "eth_blockNumber", [])
    if err or not res:
        return [], 1
    try:
        latest = int(res, 16)
    except Exception:  # noqa: BLE001
        return [], 1
    txs = {}
    logs_seen = 0
    end = latest
    low = max(0, latest - SCAN_BLOCKS)
    while end > low and len(txs) < 24 and logs_seen < 1200 and time.time() < deadline:
        start = max(low, end - CHUNK + 1)
        logs, e = get_logs_range(chain, start, end, deadline)
        errors += e
        for lg in logs or []:
            txh = (lg.get("transactionHash") or "").lower()
            if not txh or len(txh) < 10:
                continue
            try:
                blk = int(lg.get("blockNumber") or "0x0", 16)
            except Exception:  # noqa: BLE001
                blk = 0
            if txh not in txs:
                txs[txh] = {"block": blk}
            logs_seen += 1
            if logs_seen >= 1200:
                break
        end = start - 1
    ordered = sorted(txs.items(), key=lambda kv: kv[1]["block"], reverse=True)
    return ordered[:MAX_TX_PER_CHAIN], errors


def tx_details(chain, txh):
    tx, err = rpc(chain, "eth_getTransactionByHash", [txh])
    if err or not tx:
        return None, 1
    rcpt, err = rpc(chain, "eth_getTransactionReceipt", [txh])
    if err or not rcpt:
        return None, 1
    try:
        status = int(rcpt.get("status") or "0x1", 16)
    except Exception:  # noqa: BLE001
        status = 1
    if status != 1:
        return None, 0
    sender = (rcpt.get("from") or tx.get("from") or "").lower()
    if not sender or len(sender) != 42:
        return None, 0
    contract = (rcpt.get("to") or tx.get("to") or "").lower()
    try:
        value = int(tx.get("value") or "0x0", 16)
    except Exception:  # noqa: BLE001
        value = 0
    try:
        gas_used = int(rcpt.get("gasUsed") or "0x0", 16)
        egp_hex = rcpt.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
        gas_cost_wei = gas_used * int(egp_hex, 16)
    except Exception:  # noqa: BLE001
        gas_cost_wei = 0
    deltas = {}
    for lg in rcpt.get("logs") or []:
        topics = lg.get("topics") or []
        if len(topics) < 3 or (topics[0] or "").lower() != TRANSFER:
            continue
        try:
            val = int(lg.get("data") or "0x0", 16)
        except Exception:  # noqa: BLE001
            continue
        if val == 0:
            continue
        t1 = (topics[1] or "").lower()
        t2 = (topics[2] or "").lower()
        frm = "0x" + t1[-40:]
        to = "0x" + t2[-40:]
        tok = (lg.get("address") or "").lower()
        if not tok or len(tok) != 42:
            continue
        if frm == sender:
            deltas[tok] = deltas.get(tok, 0) - val
        if to == sender:
            deltas[tok] = deltas.get(tok, 0) + val
    deltas = {k: v for k, v in deltas.items() if v != 0}
    if not deltas and value == 0:
        return None, 0
    return {"tx": txh, "sender": sender, "contract": contract, "value": value,
            "gas_cost_wei": gas_cost_wei, "deltas": deltas}, 0


def fetch_prices(keys):
    prices = {}
    keys = list(dict.fromkeys(keys))
    for i in range(0, len(keys), 40):
        chunk = keys[i:i + 40]
        try:
            r = requests.get("https://coins.llama.fi/prices/current/" + ",".join(chunk), timeout=20)
            j = r.json()
            coins = j.get("coins") or {}
            for k, v in coins.items():
                if isinstance(v, dict) and v.get("price") is not None:
                    prices[str(k).lower()] = v
        except Exception:  # noqa: BLE001
            pass
    return prices


def step(state):
    t0 = time.time()
    deadline = t0 + 44
    errors = 0
    chains_ok = 0
    items = []
    for chain, slug, native_key in CHAINS:
        if time.time() > deadline:
            break
        ordered, e = collect_chain(chain, deadline)
        errors += e
        if ordered or e == 0:
            chains_ok += 1
        for txh, _info in ordered:
            if time.time() > deadline + 3:
                break
            det, e2 = tx_details(chain, txh)
            errors += e2
            if det:
                items.append((chain, slug, native_key, det))
    keys = []
    for _chain, slug, native_key, det in items:
        keys.append(native_key)
        for tok in det["deltas"]:
            keys.append(f"{slug}:{tok}")
    prices = fetch_prices(keys) if keys else {}
    agg = {}
    tx_checked = 0
    for chain, slug, native_key, det in items:
        net = 0.0
        priced_any = False
        for tok, delta in det["deltas"].items():
            p = prices.get(f"{slug}:{tok}") or {}
            price = p.get("price")
            dec = p.get("decimals")
            if price is None or dec is None:
                continue
            try:
                net += delta / (10 ** int(dec)) * float(price)
            except Exception:  # noqa: BLE001
                continue
            priced_any = True
        nprice = (prices.get(native_key) or {}).get("price")
        gas_usd = 0.0
        if nprice is not None:
            nprice = float(nprice)
            net -= det["value"] / 1e18 * nprice
            gas_usd = det["gas_cost_wei"] / 1e18 * nprice
            net -= gas_usd
        if not priced_any:
            continue
        tx_checked += 1
        key = (chain, det["sender"])
        rec = agg.get(key)
        if rec is None:
            rec = {"count": 0, "positive": 0, "net": 0.0, "gas_usd": 0.0,
                   "evidence": [], "contracts": {}}
            agg[key] = rec
        rec["count"] += 1
        rec["net"] += net
        rec["gas_usd"] += gas_usd
        c = det["contract"]
        rec["contracts"][c] = rec["contracts"].get(c, 0) + 1
        if net > 0:
            rec["positive"] += 1
            if len(rec["evidence"]) < 3:
                rec["evidence"].append(det["tx"])
    earners = []
    for (chain, addr), rec in agg.items():
        if rec["positive"] < 1 or rec["net"] <= 0:
            continue
        contract = max(rec["contracts"].items(), key=lambda kv: kv[1])[0] if rec["contracts"] else ""
        earners.append({
            "chain": chain,
            "address": addr,
            "contract": contract,
            "method": METHOD,
            "count_24h": rec["count"],
            "est_profit_usd_24h": round(rec["net"], 4),
            "gas_usd_avg": round(rec["gas_usd"] / max(rec["count"], 1), 6),
            "speed_race": "unknown",
            "evidence_tx": rec["evidence"],
        })
    earners.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]
    tot = round(sum(x["est_profit_usd_24h"] for x in earners), 4)
    return {
        "opportunities": len(earners),
        "est_net_usd": tot,
        "positive": sum(1 for x in earners if x["est_profit_usd_24h"] > 0),
        "errors": errors,
        "chains_ok": chains_ok,
        "tx_checked": tx_checked,
        "elapsed_sec": round(time.time() - t0, 2),
        "earners": earners,
    }

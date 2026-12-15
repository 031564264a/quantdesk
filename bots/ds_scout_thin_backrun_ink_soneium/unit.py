"""ds_scout_thin_backrun_ink_soneium（scout）：Ink・Soneium の薄いプールで、同一ブロック内の逆方向 Swap（2本目以降）を送る稼ぎ手を探す。

型：thin-pool-backrun（notes/sources/nomipoyo.md、試験中）。research レーンの Swap ログ（V2/V3）を読み、
同じブロック・同じプールで 2 本目以降の Swap tx を候補にし、その送信者の ERC20 正味増減 × DefiLlama 実価格
− 送付ネイティブ − 実測ガス で推定利益を出して earners（上位 10 件）に返す。自己完結・鍵なし・送信なし。
"""
import time

import requests

INTERVAL_SEC = 600
ENABLED = True
RELAY = "http://127.0.0.1:8545/research"
CALLER = "ds_scout_thin_backrun_ink_soneium"
CHAINS = ["ink", "soneium"]

V2_SWAP = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
V3_SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
LLAMA = "https://coins.llama.fi/prices/current/"
NATIVE_COIN = "coingecko:ethereum"
WINDOW_BLOCKS = 300
FALLBACK_WINDOWS = (100, 30)
MAX_TXS_PER_CHAIN = 12


def rpc(chain, method, params, timeout=20):
    r = requests.post(
        f"{RELAY}/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER, "Content-Type": "application/json"},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j or "result" not in j:
        raise RuntimeError(str(j.get("error"))[:160])
    return j["result"]


def hexint(v, default=0):
    try:
        if isinstance(v, int):
            return v
        return int(v, 16)
    except Exception:
        return default


def block_sec(chain, latest):
    try:
        if latest > 200:
            a = rpc(chain, "eth_getBlockByNumber", [hex(latest), False])
            b = rpc(chain, "eth_getBlockByNumber", [hex(latest - 200), False])
            ta = hexint(a["timestamp"])
            tb = hexint(b["timestamp"])
            s = (ta - tb) / 200.0
            if 0.2 <= s <= 20.0:
                return s
    except Exception:
        pass
    return 2.0


def get_swaps(chain, lo, hi):
    try:
        return rpc(chain, "eth_getLogs",
                   [{"fromBlock": hex(lo), "toBlock": hex(hi), "topics": [[V2_SWAP, V3_SWAP]]}],
                   timeout=25)
    except Exception:
        return None


def llama_prices(coins):
    out = {}
    if not coins:
        return out
    try:
        j = requests.get(LLAMA + ",".join(coins), timeout=20).json()
        for k, v in (j.get("coins") or {}).items():
            p = v.get("price") if isinstance(v, dict) else None
            if isinstance(p, (int, float)) and p > 0:
                out[k.lower()] = float(p)
    except Exception:
        pass
    return out


def token_decimals(state, chain, token):
    cache = state.setdefault("decimals", {})
    key = chain + ":" + token
    if key in cache:
        return cache[key]
    try:
        res = rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=15)
        d = int(res, 16)
        if 0 <= d <= 36:
            cache[key] = d
            return d
    except Exception:
        pass
    return None


def process_chain(chain, state):
    info = {"chain": chain}
    errors = 0
    earners = []
    try:
        latest = hexint(rpc(chain, "eth_blockNumber", []))
    except Exception:
        info["error"] = "blockNumber_failed"
        return errors + 1, [], info, 0.0, 0
    bsec = block_sec(chain, latest)
    window, logs = 0, None
    for w in (WINDOW_BLOCKS,) + FALLBACK_WINDOWS:
        lo = max(0, latest - w + 1)
        logs = get_swaps(chain, lo, latest)
        if logs is not None:
            window = w
            break
    if logs is None:
        info.update({"head_block": latest, "error": "getLogs_failed"})
        return errors + 1, [], info, 0.0, 0
    info.update({"head_block": latest, "window_blocks": window, "block_sec": round(bsec, 3)})

    groups = {}
    for lg in logs or []:
        try:
            blk = hexint(lg["blockNumber"])
            pool = lg["address"].lower()
            li = hexint(lg.get("logIndex", "0x0"))
            txh = lg["transactionHash"].lower()
        except Exception:
            continue
        groups.setdefault((blk, pool), []).append((li, txh))

    pairs = 0
    seen, cands = set(), []
    for (blk, pool), items in sorted(groups.items()):
        if len(items) < 2:
            continue
        items.sort()
        pairs += 1
        for li, txh in items[1:]:
            if txh in seen:
                continue
            seen.add(txh)
            cands.append((blk, pool, txh))
    cands = cands[:MAX_TXS_PER_CHAIN]

    processed = []
    for blk, pool, txh in cands:
        try:
            tx = rpc(chain, "eth_getTransactionByHash", [txh])
            rc = rpc(chain, "eth_getTransactionReceipt", [txh])
        except Exception:
            errors += 1
            continue
        if not tx or not rc:
            continue
        if rc.get("status") not in (None, "0x1", 1):
            continue
        frm = (tx.get("from") or "").lower()
        if not frm:
            continue
        to = (tx.get("to") or pool).lower()
        net = {}
        for lg in rc.get("logs") or []:
            topics = lg.get("topics") or []
            if len(topics) < 3 or str(topics[0]).lower() != TRANSFER:
                continue
            data = lg.get("data") or "0x"
            val = hexint(data) if data not in ("0x", "") else 0
            if val == 0:
                continue
            a_from = "0x" + str(topics[1])[-40:].lower()
            a_to = "0x" + str(topics[2])[-40:].lower()
            tok = str(lg.get("address", "")).lower()
            if not tok:
                continue
            if a_to == frm:
                net[tok] = net.get(tok, 0) + val
            if a_from == frm:
                net[tok] = net.get(tok, 0) - val
        gas_wei = hexint(rc.get("gasUsed", "0x0")) * hexint(rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0")
        val_wei = hexint(tx.get("value", "0x0"))
        processed.append({"tx": txh, "pool": pool, "from": frm, "to": to, "net": net,
                          "gas_wei": gas_wei, "val_wei": val_wei})

    tokens = sorted({t for p in processed for t, a in p["net"].items() if a != 0})
    coins = [f"{chain}:{t}" for t in tokens] + [NATIVE_COIN]
    prices = llama_prices(coins)
    native_usd = prices.get(NATIVE_COIN.lower())

    agg = {}
    priced, unpriced, window_profit_sum, positive = 0, 0, 0.0, 0
    scale = 86400.0 / max(1.0, window * bsec) if window else 0.0
    for p in processed:
        if native_usd is None:
            unpriced += 1
            continue
        net_usd, ok = 0.0, True
        for tok, amt in p["net"].items():
            if amt == 0:
                continue
            d = token_decimals(state, chain, tok)
            pr = prices.get(f"{chain}:{tok}".lower())
            if d is None or pr is None:
                ok = False
                break
            net_usd += (amt / (10 ** d)) * pr
        if not ok:
            unpriced += 1
            continue
        priced += 1
        val_usd = (p["val_wei"] / 1e18) * native_usd
        gas_usd = (p["gas_wei"] / 1e18) * native_usd
        profit = net_usd - val_usd - gas_usd
        window_profit_sum += profit
        if profit > 0:
            positive += 1
        a = agg.setdefault(p["from"], {"profit": 0.0, "count": 0, "pos": 0, "gas": [],
                                       "contract": p["to"], "txs": []})
        a["profit"] += profit
        a["count"] += 1
        if profit > 0:
            a["pos"] += 1
        a["gas"].append(gas_usd)
        if len(a["txs"]) < 5:
            a["txs"].append(p["tx"])

    method = ("thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目以降）を送る。"
              "送信者の ERC20 正味増減 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス"
              f"（window {window} blocks・{round(window * bsec, 1)} 秒、×{round(scale, 1)} で 24 時間換算）")
    for addr, a in agg.items():
        if a["pos"] < 1 or a["profit"] <= 0:
            continue
        earners.append({
            "chain": chain,
            "address": addr,
            "contract": a["contract"],
            "method": method,
            "count_24h": round(a["count"] * scale, 2),
            "est_profit_usd_24h": round(a["profit"] * scale, 4),
            "gas_usd_avg": round(sum(a["gas"]) / max(1, len(a["gas"])), 6),
            "speed_race": "yes",
            "evidence_tx": a["txs"],
            "count_window": a["count"],
            "positive_window": a["pos"],
            "est_profit_usd_window": round(a["profit"], 6),
            "window_blocks": window,
            "window_sec": round(window * bsec, 1),
            "_window_profit": a["profit"],
        })
    earners.sort(key=lambda e: -e["est_profit_usd_24h"])
    info.update({"swap_logs": len(logs or []), "backrun_pairs": pairs,
                 "candidate_txs": len(cands), "processed_txs": len(processed),
                 "priced_txs": priced, "unpriced_txs": unpriced,
                 "scale_to_24h": round(scale, 2)})
    return errors, earners, info, window_profit_sum, positive


def step(state):
    t0 = time.time()
    errors = 0
    all_earners = []
    chains = {}
    for chain in CHAINS:
        try:
            e, earners, info, _ws, _pos = process_chain(chain, state)
        except Exception:
            e, earners, info = 1, [], {"chain": chain, "error": "exception"}
        errors += e
        all_earners.extend(earners)
        chains[chain] = info
    all_earners.sort(key=lambda x: -x.get("est_profit_usd_24h", 0.0))
    top = all_earners[:10]
    clean = [{k: v for k, v in e.items() if not k.startswith("_")} for e in top]
    win_sum = sum(e.get("_window_profit", 0.0) for e in top)
    pos = sum(1 for e in top if e.get("_window_profit", 0.0) > 0)
    return {
        "errors": errors,
        "opportunities": len(top),
        "est_net_usd": round(win_sum, 6),
        "positive": pos,
        "earners": clean,
        "chains": chains,
        "elapsed_sec": round(time.time() - t0, 2),
    }

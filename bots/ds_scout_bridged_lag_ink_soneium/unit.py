"""ds_scout_bridged_lag_ink_soneium: Ink/Soneium の 0x0 mint（ブリッジ資産）プールの Swap から
反復してプラスになっている送信者を探す scout（template: bridged-asset-lag）。自己完結。"""
import json
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
CALLER = "ds_scout_bridged_lag_ink_soneium"
RELAY = "http://127.0.0.1:8545/research/"
CHAINS = [
    {"name": "ink", "chain_id": 57073, "native_key": "coingecko:ethereum"},
    {"name": "soneium", "chain_id": 1868, "native_key": "coingecko:ethereum"},
]
WINDOW_BLOCKS = 600
MAX_TXS_PER_CHAIN = 8
MAX_MINT_TOKENS = 3
MAX_DECIMALS_CALLS = 25

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO = "0x" + "0" * 64
SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"


def rpc(chain, method, params, timeout=20):
    try:
        r = requests.post(
            RELAY + chain,
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
            headers={"X-QD-Caller": CALLER, "Content-Type": "application/json"},
            timeout=timeout,
        )
        j = r.json()
    except Exception:  # noqa: BLE001
        return None
    if isinstance(j, dict) and j.get("result") is not None:
        return j["result"]
    return None


def llama_prices(keys, timeout=15):
    out = {}
    if not keys:
        return out
    try:
        r = requests.get("https://coins.llama.fi/prices/current/" + ",".join(keys), timeout=timeout)
        j = r.json()
        coins = j.get("coins") or {}
        for k, v in coins.items():
            try:
                p = float(v.get("price"))
            except Exception:  # noqa: BLE001
                continue
            if p > 0:
                out[str(k).lower()] = p
    except Exception:  # noqa: BLE001
        return out
    return out


def dex_pairs(token, timeout=12):
    try:
        r = requests.get(
            "https://api.dexscreener.com/latest/dex/tokens/" + token,
            timeout=timeout,
        )
        j = r.json()
        return j.get("pairs") or []
    except Exception:  # noqa: BLE001
        return []


def dex_price(token, chain, chain_id, timeout=12):
    for p in dex_pairs(token, timeout=timeout):
        try:
            cid = str(p.get("chainId", "")).lower()
            if cid != chain.lower() and cid != str(chain_id):
                continue
            px = float(p.get("priceUsd"))
            if px > 0:
                return px
        except Exception:  # noqa: BLE001
            continue
    return None


def _decimals(chain, token, cache):
    if token in cache:
        return cache[token]
    res = rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=12)
    dec = None
    try:
        if res and res != "0x":
            d = int(res, 16)
            if 0 <= d <= 36:
                dec = d
    except Exception:  # noqa: BLE001
        dec = None
    cache[token] = dec
    return dec


def step(state):
    t0 = time.time()
    last_block = state.setdefault("last_block", {})
    dec_cache = state.setdefault("dec", {})
    price_cache = state.setdefault("px", {})
    by_sender = {}
    errors = 0
    priced_total = 0
    positive_total = 0
    observed_total = 0
    dbg = {}

    for ch in CHAINS:
        cname = ch["name"]
        cid = ch["chain_id"]
        bn_hex = rpc(cname, "eth_blockNumber", [])
        if not bn_hex:
            errors += 1
            continue
        try:
            to_blk = int(bn_hex, 16)
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        last = int(last_block.get(cname, 0))
        if last and to_blk <= last:
            dbg[cname] = {"blocks": [to_blk, to_blk], "skipped": "no_new_blocks"}
            continue
        from_blk = max(0, to_blk - WINDOW_BLOCKS + 1)
        if last:
            from_blk = max(from_blk, last + 1)

        nkey = ch["native_key"]
        native_px = price_cache.get(nkey)
        if native_px is None:
            lp = llama_prices([nkey])
            native_px = lp.get(nkey.lower())
            if native_px:
                price_cache[nkey] = native_px
        if not native_px:
            errors += 1
            continue

        logs = rpc(
            cname,
            "eth_getLogs",
            [{"fromBlock": hex(from_blk), "toBlock": hex(to_blk), "topics": [TRANSFER, ZERO]}],
            timeout=25,
        )
        if logs is None:
            errors += 1
            continue
        last_block[cname] = to_blk

        mint_counts = {}
        for lg in logs:
            try:
                a = (lg.get("address") or "").lower()
                if a:
                    mint_counts[a] = mint_counts.get(a, 0) + 1
            except Exception:  # noqa: BLE001
                continue
        top_tokens = sorted(mint_counts.items(), key=lambda kv: -kv[1])[:MAX_MINT_TOKENS]
        dbg[cname] = {
            "blocks": [from_blk, to_blk],
            "mint_logs": len(logs),
            "mint_tokens": len(mint_counts),
            "top_tokens": [t for t, _ in top_tokens],
        }
        if not top_tokens:
            dbg[cname]["pools"] = 0
            continue

        pools = {}
        for tok, _ in top_tokens:
            for p in dex_pairs(tok):
                try:
                    pcid = str(p.get("chainId", "")).lower()
                    if pcid != cname.lower() and pcid != str(cid):
                        continue
                    pa = p.get("pairAddress")
                    liq = float((p.get("liquidity") or {}).get("usd") or 0)
                    if pa and liq >= 5000:
                        pools[pa.lower()] = liq
                except Exception:  # noqa: BLE001
                    continue
        dbg[cname]["pools"] = len(pools)
        if not pools:
            continue
        pool_addrs = list(pools.keys())[:20]
        sw_logs = rpc(
            cname,
            "eth_getLogs",
            [{
                "fromBlock": hex(from_blk),
                "toBlock": hex(to_blk),
                "address": pool_addrs,
                "topics": [[SWAP_V2, SWAP_V3]],
            }],
            timeout=25,
        )
        if sw_logs is None:
            errors += 1
            continue
        tx_hashes = []
        seen = set()
        for lg in sw_logs:
            h = lg.get("transactionHash")
            if h and h not in seen:
                seen.add(h)
                tx_hashes.append(h)
        tx_hashes = tx_hashes[-MAX_TXS_PER_CHAIN:]
        dbg[cname]["swap_logs"] = len(sw_logs)
        dbg[cname]["txs"] = len(tx_hashes)

        recs = []
        dec_calls = 0
        for h in tx_hashes:
            tx = rpc(cname, "eth_getTransactionByHash", [h], timeout=15)
            rc = rpc(cname, "eth_getTransactionReceipt", [h], timeout=15)
            if not tx or not rc:
                errors += 1
                continue
            frm = (tx.get("from") or "").lower()
            if not frm:
                continue
            net = {}
            for lg in (rc.get("logs") or []):
                try:
                    tp = lg.get("topics") or []
                    if len(tp) < 3 or str(tp[0]).lower() != TRANSFER:
                        continue
                    tok = (lg.get("address") or "").lower()
                    f = "0x" + str(tp[1])[-40:].lower()
                    t = "0x" + str(tp[2])[-40:].lower()
                    data = lg.get("data") or "0x"
                    if len(data) <= 2:
                        continue
                    val = int(data, 16)
                    if val == 0:
                        continue
                    if f == frm:
                        net[tok] = net.get(tok, 0) - val
                    if t == frm:
                        net[tok] = net.get(tok, 0) + val
                except Exception:  # noqa: BLE001
                    continue
            net = {k: v for k, v in net.items() if v != 0}
            if not net:
                continue
            for tok in list(net.keys()):
                if tok not in dec_cache:
                    if dec_calls < MAX_DECIMALS_CALLS:
                        _decimals(cname, tok, dec_cache)
                        dec_calls += 1
            try:
                gas_used = int(rc.get("gasUsed") or "0x0", 16)
            except Exception:  # noqa: BLE001
                gas_used = 0
            eff = None
            try:
                if rc.get("effectiveGasPrice"):
                    eff = int(rc["effectiveGasPrice"], 16)
            except Exception:  # noqa: BLE001
                eff = None
            try:
                val_wei = int(tx.get("value") or "0x0", 16)
            except Exception:  # noqa: BLE001
                val_wei = 0
            recs.append({
                "hash": h,
                "from": frm,
                "to": (tx.get("to") or "").lower(),
                "value_wei": val_wei,
                "input": tx.get("input") or "0x",
                "net": net,
                "gas_used": gas_used,
                "eff": eff,
            })
        observed_total += len(recs)

        tokens = set()
        for r in recs:
            tokens.update(r["net"].keys())
        keys = []
        for tok in tokens:
            k = (cname + ":" + tok).lower()
            if price_cache.get(k) is None:
                keys.append(k)
        if keys:
            lp = llama_prices(keys[:50])
            for k in keys:
                v = lp.get(k.lower())
                if v:
                    price_cache[k] = v
        missing = [tok for tok in tokens if price_cache.get((cname + ":" + tok).lower()) is None]
        for tok in missing[:8]:
            px = dex_price(tok, cname, cid)
            if px:
                price_cache[(cname + ":" + tok).lower()] = px

        gp_cache = None
        for r in recs:
            frm = r["from"]
            usd = 0.0
            ok = True
            for tok, amt in r["net"].items():
                dec = dec_cache.get(tok)
                px = price_cache.get((cname + ":" + tok).lower())
                if dec is None or px is None:
                    ok = False
                    break
                try:
                    usd += (amt / (10 ** int(dec))) * float(px)
                except Exception:  # noqa: BLE001
                    ok = False
                    break
            if not ok:
                continue
            native_sent = (r["value_wei"] / 1e18) * native_px
            eff = r["eff"]
            if eff is None:
                if gp_cache is None:
                    gp = rpc(cname, "eth_gasPrice", [])
                    try:
                        gp_cache = int(gp, 16) if gp else 0
                    except Exception:  # noqa: BLE001
                        gp_cache = 0
                eff = gp_cache
            gas_usd = (r["gas_used"] * (eff or 0) / 1e18) * native_px
            net_usd = usd - native_sent - gas_usd
            priced_total += 1
            if net_usd > 0:
                positive_total += 1
            key = (cname, frm)
            a = by_sender.get(key)
            if a is None:
                a = {
                    "chain": cname,
                    "address": frm,
                    "contract": r["to"],
                    "count": 0,
                    "sum": 0.0,
                    "pos": 0,
                    "gas_sum": 0.0,
                    "txs": [],
                    "selector": r["input"][:10] if len(r["input"]) >= 10 else "0x",
                }
                by_sender[key] = a
            a["count"] += 1
            a["sum"] += net_usd
            if net_usd > 0:
                a["pos"] += 1
            a["gas_sum"] += gas_usd
            if len(a["txs"]) < 3:
                a["txs"].append(r["hash"])
            if not a["contract"] and r["to"]:
                a["contract"] = r["to"]
            if a["selector"] in ("0x", "") and len(r["input"]) >= 10:
                a["selector"] = r["input"][:10]

    cands = []
    for a in by_sender.values():
        if a["count"] >= 2 or a["sum"] > 0:
            cands.append(a)
    cands.sort(key=lambda a: (1 if a["count"] >= 2 else 0, a["sum"]), reverse=True)
    earners = []
    for a in cands[:10]:
        avg_gas = a["gas_sum"] / a["count"] if a["count"] else 0.0
        earners.append({
            "chain": a["chain"],
            "address": a["address"],
            "contract": a["contract"],
            "method": (
                "bridged-asset thin-pool swap: 0x0 mint トークンのプール Swap、送信者のトークン正味×実価格−送付ネイティブ−実測ガス"
                " (selector " + str(a["selector"]) + ", window " + str(WINDOW_BLOCKS) + " blocks, no 24h scaling)"
            ),
            "count_24h": a["count"],
            "est_profit_usd_24h": round(a["sum"], 4),
            "gas_usd_avg": round(avg_gas, 6),
            "speed_race": "unknown",
            "evidence_tx": a["txs"][:3],
        })

    if len(dec_cache) > 600:
        for k in list(dec_cache.keys())[:200]:
            dec_cache.pop(k, None)
    if len(price_cache) > 600:
        for k in list(price_cache.keys())[:200]:
            price_cache.pop(k, None)

    sum_claim = sum(e["est_profit_usd_24h"] for e in earners)
    pos_earners = sum(1 for e in earners if e["est_profit_usd_24h"] > 0)
    return {
        "earners": earners,
        "opportunities": len(earners),
        "est_net_usd": round(sum_claim, 4),
        "positive": pos_earners,
        "errors": errors,
        "priced_txs": priced_total,
        "observed_txs": observed_total,
        "positive_txs": positive_total,
        "window_blocks": WINDOW_BLOCKS,
        "debug": dbg,
        "elapsed_sec": round(time.time() - t0, 2),
    }

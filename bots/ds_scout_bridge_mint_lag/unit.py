"""ds_scout_bridge_mint_lag（scout）：新しい L2 で 0x0 から mint された資産（ブリッジ・wrap）の薄いプール価格を
本拠地 ethereum の同名トークンと比べて、ずれているプールと、そのプールで Swap し続けている送信者を記録する。
型 bridged-asset-lag（notes/sources/nomipoyo.md）。研究レーン、読み取りのみ。送金・署名・割り込みはしない。
"""
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545/research"
CALLER = "ds_scout_bridge_mint_lag"
CHAINS = ["unichain", "sonic", "mantle"]
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO_TOPIC = "0x" + "00" * 32
SWAP_TOPICS = [
    "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822",
    "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67",
]
LOOKBACK = 300
MAX_TOKENS = 4
MAX_POOLS = 3
MAX_TXS = 6
DEV_THRESHOLD_PCT = 1.0
BRIDGE_COST_PCT = 0.5
STABLES = {"USDC", "USDT", "DAI", "USDC.E", "USDT.E", "USDBC"}


def rpc(chain, method, params, timeout=15):
    try:
        r = requests.post(f"{RELAY}/{chain}",
                          json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                          headers={"X-QD-Caller": CALLER}, timeout=timeout)
        return r.json().get("result")
    except Exception:
        return None


def dex(path, timeout=12):
    try:
        return requests.get(f"https://api.dexscreener.com/latest/dex/{path}", timeout=timeout).json()
    except Exception:
        return {}


def dex_search(sym, timeout=12):
    try:
        return requests.get("https://api.dexscreener.com/latest/dex/search",
                            params={"q": sym}, timeout=timeout).json()
    except Exception:
        return {}


def get_decimals(chain, token, cache):
    if token in cache:
        return cache[token]
    res = rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
    d = 18
    try:
        if res and res != "0x":
            d = int(res, 16)
    except Exception:
        d = 18
    cache[token] = d
    return d


def price_map(pair):
    out, native_price = {}, None
    bt = pair.get("baseToken") or {}
    qt = pair.get("quoteToken") or {}
    b_addr = (bt.get("address") or "").lower()
    q_addr = (qt.get("address") or "").lower()
    b_sym = (bt.get("symbol") or "").upper()
    q_sym = (qt.get("symbol") or "").upper()
    try:
        base_usd = float(pair.get("priceUsd") or 0)
    except Exception:
        base_usd = 0.0
    try:
        native = float(pair.get("priceNative") or 0)
    except Exception:
        native = 0.0
    if base_usd > 0 and b_addr:
        out[b_addr] = base_usd
        if b_sym in ("WETH", "ETH"):
            native_price = base_usd
    if q_addr:
        if q_sym in STABLES:
            out[q_addr] = 1.0
        elif native > 0 and base_usd > 0:
            out[q_addr] = base_usd / native
        if q_sym in ("WETH", "ETH"):
            native_price = out.get(q_addr)
    return out, native_price


def liq_usd(pair):
    try:
        return float((pair.get("liquidity") or {}).get("usd") or 0)
    except Exception:
        return 0.0


def step(state):
    t0 = time.time()
    errors = 0
    pools = []
    minted_seen = 0

    for chain in CHAINS:
        head_hex = rpc(chain, "eth_blockNumber", [])
        if not head_hex:
            errors += 1
            continue
        try:
            head = int(head_hex, 16)
        except Exception:
            errors += 1
            continue
        start = max(0, head - LOOKBACK)
        logs = rpc(chain, "eth_getLogs", [{"fromBlock": hex(start), "toBlock": hex(head),
                                            "topics": [TRANSFER, ZERO_TOPIC]}]) or []
        tok_counts = {}
        for lg in logs:
            tok = (lg.get("address") or "").lower()
            if tok:
                tok_counts[tok] = tok_counts.get(tok, 0) + 1
        minted_seen += len(tok_counts)
        top_tokens = sorted(tok_counts.items(), key=lambda kv: -kv[1])[:MAX_TOKENS]

        for tok, cnt in top_tokens:
            d = dex(f"tokens/{tok}")
            cand = []
            for p in (d.get("pairs") or []):
                try:
                    if (p.get("chainId") or "").lower() != chain:
                        continue
                    if ((p.get("baseToken") or {}).get("address") or "").lower() != tok:
                        continue
                    cand.append(p)
                except Exception:
                    continue
            if not cand:
                continue
            cand.sort(key=liq_usd, reverse=True)
            pair = cand[0]
            sym = ((pair.get("baseToken") or {}).get("symbol") or "")
            if not sym:
                continue

            sr = dex_search(sym)
            eth_pairs = []
            for p in (sr.get("pairs") or []):
                try:
                    if (p.get("chainId") or "").lower() != "ethereum":
                        continue
                    if ((p.get("baseToken") or {}).get("symbol") or "").upper() != sym.upper():
                        continue
                    eth_pairs.append(p)
                except Exception:
                    continue
            if not eth_pairs:
                continue
            eth_pairs.sort(key=liq_usd, reverse=True)
            try:
                price_chain = float(pair.get("priceUsd") or 0)
                price_eth = float(eth_pairs[0].get("priceUsd") or 0)
            except Exception:
                continue
            if price_chain <= 0 or price_eth <= 0:
                continue

            dev_pct = (price_chain - price_eth) / price_eth * 100.0
            if abs(dev_pct) < DEV_THRESHOLD_PCT:
                continue
            pm, nat = price_map(pair)
            pools.append({
                "chain": chain, "token": tok, "symbol": sym,
                "pair": (pair.get("pairAddress") or "").lower(),
                "dex": pair.get("dexId"),
                "price_chain": price_chain, "price_eth": price_eth,
                "dev_pct": round(dev_pct, 3),
                "net_pct": round(abs(dev_pct) - BRIDGE_COST_PCT, 3),
                "liquidity_usd": liq_usd(pair),
                "mint_count": cnt,
                "_prices": pm, "_native_price": nat,
            })

    pools.sort(key=lambda p: -abs(p["dev_pct"]))
    selected = pools[:MAX_POOLS]

    earners = {}
    unpriced_total = 0
    for pool in selected:
        chain = pool["chain"]
        head_hex = rpc(chain, "eth_blockNumber", [])
        if not head_hex:
            errors += 1
            continue
        try:
            head = int(head_hex, 16)
        except Exception:
            errors += 1
            continue
        start = max(0, head - LOOKBACK)
        swaps = rpc(chain, "eth_getLogs", [{"address": pool["pair"],
                                             "fromBlock": hex(start), "toBlock": hex(head),
                                             "topics": [SWAP_TOPICS]}]) or []
        txhashes = []
        for lg in swaps:
            h = lg.get("transactionHash")
            if h and h not in txhashes:
                txhashes.append(h)
            if len(txhashes) >= MAX_TXS:
                break
        prices = pool.get("_prices") or {}
        native_price = pool.get("_native_price")
        dec_cache = {}

        for h in txhashes:
            tx = rpc(chain, "eth_getTransactionByHash", [h])
            rc = rpc(chain, "eth_getTransactionReceipt", [h])
            if not tx or not rc:
                errors += 1
                continue
            sender = (tx.get("from") or "").lower()
            to = (tx.get("to") or "").lower()
            if not sender:
                continue
            inflow = outflow = 0.0
            unpriced = 0
            for lg in (rc.get("logs") or []):
                tp = lg.get("topics") or []
                if len(tp) < 3 or str(tp[0]).lower() != TRANSFER:
                    continue
                frm = ("0x" + str(tp[1])[-40:]).lower()
                dst = ("0x" + str(tp[2])[-40:]).lower()
                if frm != sender and dst != sender:
                    continue
                tok = (lg.get("address") or "").lower()
                usd = prices.get(tok)
                if usd is None:
                    unpriced += 1
                    continue
                data = lg.get("data") or "0x"
                if data in ("0x", "0x0"):
                    continue
                try:
                    amt = int(data, 16)
                except Exception:
                    continue
                dec = get_decimals(chain, tok, dec_cache)
                val = amt / (10 ** dec) * usd
                if dst == sender:
                    inflow += val
                if frm == sender:
                    outflow += val
            try:
                gas_used = int(rc.get("gasUsed") or "0x0", 16)
                eff = int(rc.get("effectiveGasPrice") or "0x0", 16)
            except Exception:
                gas_used, eff = 0, 0
            gas_usd = gas_used * eff / 1e18 * (native_price or 0.0)
            net = inflow - outflow - gas_usd
            unpriced_total += unpriced
            key = (chain, sender)
            e = earners.get(key)
            if e is None:
                e = {"chain": chain, "address": sender, "contract": to,
                     "pair": pool["pair"], "symbol": pool["symbol"],
                     "count": 0, "net": 0.0, "gas": 0.0, "evidence": []}
                earners[key] = e
            e["count"] += 1
            e["net"] += net
            e["gas"] += gas_usd
            if h not in e["evidence"]:
                e["evidence"].append(h)

    earners_list = []
    for e in earners.values():
        earners_list.append({
            "chain": e["chain"], "address": e["address"], "contract": e["contract"],
            "method": f"bridged-asset lag swap（ずれプール {e['pair']} / {e['symbol']}）",
            "count_24h": e["count"],
            "est_profit_usd_24h": round(e["net"], 6),
            "gas_usd_avg": round(e["gas"] / max(1, e["count"]), 6),
            "speed_race": "unknown",
            "evidence_tx": e["evidence"][:3],
        })
    earners_list.sort(key=lambda x: -x["est_profit_usd_24h"])
    earners_list = earners_list[:10]
    positive = sum(1 for x in earners_list if x["est_profit_usd_24h"] > 0)
    est_net = sum(x["est_profit_usd_24h"] for x in earners_list)

    pools_out = [{k: v for k, v in p.items() if not str(k).startswith("_")} for p in selected]

    return {
        "opportunities": len(selected),
        "est_net_usd": round(est_net, 6),
        "positive": positive,
        "errors": errors,
        "pools": pools_out,
        "pools_total": len(pools),
        "minted_tokens": minted_seen,
        "unpriced": unpriced_total,
        "earners": earners_list,
        "earners_count": len(earners_list),
        "chains": CHAINS,
        "sec": round(time.time() - t0, 2),
    }

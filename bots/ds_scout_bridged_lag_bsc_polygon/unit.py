"""ds_scout_bridged_lag_bsc_polygon（fix: swap_log_error）

前版は Swap ログをチェーン全体の eth_getLogs で取ろうとして失敗し（swap_log_error=true）、
ずれているプールがあっても candidate_txs が 0 のままだった。
今回は (a) ずれているプールのアドレスに絞って eth_getLogs、(b) ブロック窓を実測のブロック間隔から算出、
(c) 送信者の ERC-20 正味増減を DefiLlama 実価格で評価し、送付ネイティブと実測ガスを引く、
という手順にする。scout なので当方の est_net_usd は 0、earners[] のみ返す。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_bridged_lag_bsc_polygon"
GECKO = "https://api.geckoterminal.com/api/v2"
LLAMA = "https://coins.llama.fi"

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"

GAP_MIN = 0.01
LIQ_MIN = 5000.0
LIQ_MAX = 300000.0
WINDOW_SEC = 300
MAX_POOLS_PER_CHAIN = 6
MAX_CANDIDATE_TXS = 60

CHAINS = {
    "bsc": {
        "gecko": "bsc",
        "llama": "bsc",
        "native_cg": "coingecko:binancecoin",
        "default_block_sec": 0.75,
        "tokens": [
            ("0x2170ed0880ac9a755fd29b2688956bd959f933f8", "ETH", "coingecko:ethereum"),
            ("0x7130d2a12b9bcbfae4f2634d864a1ee1ce3ead9c", "BTCB", "coingecko:bitcoin"),
            ("0x55d398326f99059ff775485246999027b3197955", "USDT", "coingecko:tether"),
        ],
    },
    "polygon": {
        "gecko": "polygon_pos",
        "llama": "polygon",
        "native_cg": "coingecko:polygon-ecosystem-token",
        "default_block_sec": 2.0,
        "tokens": [
            ("0x2791bca1f2de4661ed88a30c99a7a9449aa84174", "USDC.e", "coingecko:usd-coin"),
            ("0x7ceb23fd6bc0add59e62ac25578270cff1b9f619", "WETH", "coingecko:ethereum"),
            ("0x1bfd67037b42cf73acf2047067bd4f2c47d9bfd6", "WBTC", "coingecko:wrapped-bitcoin"),
        ],
    },
}


def rpc(chain, method, params):
    r = requests.post(
        f"{RELAY}/research/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=30,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"]))
    return j.get("result")


def llama_price(keys):
    if not keys:
        return {}
    r = requests.get(f"{LLAMA}/prices/current/{keys}", timeout=25)
    j = r.json()
    return j.get("coins", {}) or {}


def gecko_token_pools(gecko_net, token):
    url = f"{GECKO}/networks/{gecko_net}/tokens/{token}/pools?page=1"
    r = requests.get(url, headers={"Accept": "application/json"}, timeout=25)
    j = r.json()
    out = []
    for it in (j.get("data") or []):
        a = it.get("attributes") or {}
        rel = it.get("relationships") or {}
        base_id = ((rel.get("base_token") or {}).get("data") or {}).get("id") or ""
        quote_id = ((rel.get("quote_token") or {}).get("data") or {}).get("id") or ""
        dex = ((rel.get("dex") or {}).get("data") or {}).get("id") or ""
        addr = (a.get("address") or "").lower()
        try:
            liq = float(a.get("reserve_in_usd") or 0)
        except Exception:
            liq = 0.0
        t_low = token.lower()
        if base_id.lower().endswith(t_low):
            raw = a.get("base_token_price_usd")
        elif quote_id.lower().endswith(t_low):
            raw = a.get("quote_token_price_usd")
        else:
            continue
        try:
            price = float(raw)
        except Exception:
            continue
        if price <= 0:
            continue
        out.append({"addr": addr, "liq": liq, "price": price, "dex": dex})
    return out


def block_and_window(chain, cfg):
    head = int(rpc(chain, "eth_blockNumber", []) or "0x0", 16)
    try:
        a = rpc(chain, "eth_getBlockByNumber", [hex(head), False])
        bnum = max(0, head - 100)
        b = rpc(chain, "eth_getBlockByNumber", [hex(bnum), False])
        ta = int(a["timestamp"], 16)
        tb = int(b["timestamp"], 16)
        span = max(1, head - bnum)
        block_sec = max(0.1, (ta - tb) / float(span))
    except Exception:
        block_sec = float(cfg.get("default_block_sec") or 1.0)
    n = max(20, int(WINDOW_SEC / block_sec))
    return head, n, block_sec


def get_swap_logs(chain, pool, from_block, to_block):
    body = {
        "jsonrpc": "2.0", "id": 1, "method": "eth_getLogs",
        "params": [{
            "address": pool,
            "fromBlock": hex(from_block),
            "toBlock": hex(to_block),
            "topics": [[SWAP_V2, SWAP_V3]],
        }],
    }
    r = requests.post(f"{RELAY}/research/{chain}", json=body,
                      headers={"X-QD-Caller": CALLER}, timeout=30)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"]))
    return j.get("result") or []


def gas_usd(rc, native_price):
    try:
        gu = int(rc.get("gasUsed") or "0x0", 16)
        gp = int(rc.get("effectiveGasPrice") or "0x0", 16)
        return (gu * gp / 1e18) * native_price
    except Exception:
        return 0.0


def sender_net_usd(llama_chain, tx, rc, native_price):
    sender = (tx.get("from") or "").lower()
    if not sender:
        return None
    deltas = {}
    for lg in (rc.get("logs") or []):
        topics = lg.get("topics") or []
        if len(topics) < 3 or (topics[0] or "").lower() != TRANSFER:
            continue
        try:
            frm = "0x" + topics[1][-40:].lower()
            to = "0x" + topics[2][-40:].lower()
            val = int(lg.get("data") or "0x0", 16)
        except Exception:
            continue
        if val == 0:
            continue
        addr = (lg.get("address") or "").lower()
        if frm == sender:
            deltas[addr] = deltas.get(addr, 0) - val
        if to == sender:
            deltas[addr] = deltas.get(addr, 0) + val
    nonzero = [(a, d) for a, d in deltas.items() if d != 0]
    if not nonzero:
        return None
    keys = ",".join(f"{llama_chain}:{a}" for a, _ in nonzero)
    try:
        coins = llama_price(keys)
    except Exception:
        return None
    total = 0.0
    priced_any = False
    for addr, d in nonzero:
        c = coins.get(f"{llama_chain}:{addr}")
        if not c:
            continue
        try:
            dec = int(c.get("decimals") or 18)
            pr = float(c.get("price") or 0)
        except Exception:
            continue
        if pr <= 0:
            continue
        total += (d / float(10 ** dec)) * pr
        priced_any = True
    if not priced_any:
        return None
    try:
        wv = int(tx.get("value") or "0x0", 16)
    except Exception:
        wv = 0
    total -= (wv / 1e18) * native_price
    total -= gas_usd(rc, native_price)
    return total


def step(state):
    t0 = time.time()
    errors = 0
    earners = []
    total_lag = 0
    chains_out = {}
    scale = 86400.0 / WINDOW_SEC

    home_keys = []
    for _c, cfg in CHAINS.items():
        for _t, _s, cg in cfg["tokens"]:
            home_keys.append(cg)
    try:
        home_coins = llama_price(",".join(sorted(set(home_keys))))
    except Exception:
        home_coins = {}
        errors += 1

    nat_keys = ",".join(sorted(set(cfg["native_cg"] for cfg in CHAINS.values())))
    try:
        native_coins = llama_price(nat_keys)
    except Exception:
        native_coins = {}
        errors += 1

    for chain, cfg in CHAINS.items():
        chain_out = {"chain": chain}
        try:
            head, nblocks, block_sec = block_and_window(chain, cfg)
        except Exception:
            errors += 1
            chains_out[chain] = {"chain": chain, "error": "head_failed"}
            continue
        from_block = max(0, head - nblocks + 1)
        chain_out["head_block"] = head
        chain_out["window_blocks"] = nblocks
        chain_out["window_sec"] = WINDOW_SEC
        chain_out["block_sec"] = round(block_sec, 3)
        chain_out["scale_to_24h"] = round(scale, 2)

        native_price = 0.0
        try:
            native_price = float((native_coins.get(cfg["native_cg"]) or {}).get("price") or 0)
        except Exception:
            native_price = 0.0

        lag_pools = []
        for token, sym, cg in cfg["tokens"]:
            try:
                home = float((home_coins.get(cg) or {}).get("price") or 0)
            except Exception:
                home = 0.0
            if home <= 0:
                continue
            try:
                pools = gecko_token_pools(cfg["gecko"], token)
            except Exception:
                errors += 1
                continue
            for p in pools:
                if not (LIQ_MIN <= p["liq"] <= LIQ_MAX):
                    continue
                gap = abs(p["price"] - home) / home
                if gap < GAP_MIN:
                    continue
                lag_pools.append({
                    "symbol": sym, "token": token, "pair": p["addr"], "dex": p["dex"],
                    "liquidity_usd": round(p["liq"], 1),
                    "pool_price_usd": p["price"],
                    "home_price_usd": home,
                    "gap": round(gap, 5),
                })
            time.sleep(0.05)

        lag_pools.sort(key=lambda x: -x["gap"])
        lag_pools = lag_pools[:MAX_POOLS_PER_CHAIN]
        chain_out["lag_pool_count"] = len(lag_pools)
        chain_out["pairs_seen"] = len(lag_pools)
        if lag_pools:
            chain_out["top_gap"] = lag_pools[0]
        chain_out["lag_pools"] = lag_pools
        total_lag += len(lag_pools)

        swap_logs = 0
        swap_log_error = False
        candidate_txs = 0
        processed_txs = 0
        seen_txs = set()
        senders = {}

        for p in lag_pools:
            if candidate_txs >= MAX_CANDIDATE_TXS:
                break
            try:
                logs = get_swap_logs(chain, p["pair"], from_block, head)
            except Exception:
                swap_log_error = True
                errors += 1
                continue
            swap_logs += len(logs)
            for lg in logs:
                txh = (lg.get("transactionHash") or "").lower()
                if not txh or txh in seen_txs:
                    continue
                if candidate_txs >= MAX_CANDIDATE_TXS:
                    break
                seen_txs.add(txh)
                candidate_txs += 1
                try:
                    tx = rpc(chain, "eth_getTransactionByHash", [txh])
                    rc = rpc(chain, "eth_getTransactionReceipt", [txh])
                except Exception:
                    errors += 1
                    continue
                if not tx or not rc:
                    continue
                sender = (tx.get("from") or "").lower()
                if not sender:
                    continue
                net = sender_net_usd(cfg["llama"], tx, rc, native_price)
                if net is None:
                    continue
                processed_txs += 1
                s = senders.setdefault(sender, {
                    "count": 0, "sum": 0.0, "gas_sum": 0.0, "txs": [],
                    "tos": {}, "sels": {},
                })
                s["count"] += 1
                s["sum"] += net
                s["gas_sum"] += gas_usd(rc, native_price)
                to = (tx.get("to") or "").lower()
                if to:
                    s["tos"][to] = s["tos"].get(to, 0) + 1
                inp = (tx.get("input") or "").lower()
                if inp.startswith("0x") and len(inp) >= 10:
                    sel = inp[:10]
                    s["sels"][sel] = s["sels"].get(sel, 0) + 1
                if len(s["txs"]) < 3:
                    s["txs"].append(txh)
                time.sleep(0.02)

        chain_out["swap_logs"] = swap_logs
        chain_out["swap_log_error"] = swap_log_error
        chain_out["candidate_txs"] = candidate_txs
        chain_out["processed_txs"] = processed_txs
        chain_out["earners"] = len([1 for v in senders.values() if v["sum"] > 0])
        chains_out[chain] = chain_out

        for sender, s in senders.items():
            if s["count"] <= 0:
                continue
            top_to = max(s["tos"], key=s["tos"].get) if s["tos"] else ""
            top_sel = max(s["sels"], key=s["sels"].get) if s["sels"] else ""
            earners.append({
                "chain": chain,
                "address": sender,
                "contract": top_to,
                "method": f"bridged-asset-lag swap（selector {top_sel} → {top_to}）。送信者の ERC-20 正味増減×DefiLlama 実価格 − 送付ネイティブ − 実測ガス",
                "count_24h": round(s["count"] * scale, 2),
                "est_profit_usd_24h": round(s["sum"] * scale, 4),
                "gas_usd_avg": round(s["gas_sum"] / s["count"], 6),
                "speed_race": "unknown",
                "evidence_tx": s["txs"],
            })

    earners.sort(key=lambda x: x.get("est_profit_usd_24h", 0), reverse=True)
    earners = earners[:10]

    return {
        "errors": errors,
        "opportunities": total_lag,
        "est_net_usd": 0.0,
        "positive": 0,
        "est_net_usd_scope": "0（earners の推定利益は earners[] のみ。当方の収益として計上しない）",
        "earners": earners,
        "chains": chains_out,
        "elapsed_sec": round(time.time() - t0, 2),
    }

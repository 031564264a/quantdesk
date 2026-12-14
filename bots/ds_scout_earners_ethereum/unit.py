"""ds_scout_earners_ethereum（scout）：Ethereum mainnet の Uniswap V2/V3 Swap から反復して利益を出す相手を探す。

bot-tx-forensics 型。research/ethereum の中継だけで読み、署名・送金・ファイル操作はしない。
"""
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True

CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545"
URL = f"{RELAY}/research/{CHAIN}"
HEADERS = {"Content-Type": "application/json", "X-QD-Caller": "ds_scout_earners_ethereum"}

WINDOW_BLOCKS = 1200
SCALE = 6  # 1200 blocks * 12s = 4h; 24h / 4h = 6
MIN_TXS_WINDOW = 4
MIN_EVAL = 4
MIN_POS_SHARE = 0.75
MIN_NET_WINDOW = 0.5

V2_SWAP_TOPIC = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
V3_SWAP_TOPIC = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

POOLS = [
    "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640",
    "0x11b815efb8f581194ae79006d24e0d814b7697f6",
    "0xb4e16d0168e52d35cacd2c6185b44281ec28c9dc",
    "0xcbcdf9626bc03e24f779434178a73a0b4bad62ed",
]
ROUTERS = [
    "0xe592427a0aece92de3edee1f18e0157c05861564",
    "0x68b3465833fb72a70ecdf485e0e4c7bd8665fc45",
    "0x3fc91a3afd70395cd496c647d5a6cc9d4b2b7fad",
    "0x7a250d5630b4cf539739df2c5dacb4c659f2488d",
    "0x1111111254eeb25477b68fb85ed929f73a960582",
    "0xdef1c0ded9bec7f1a1670819833240f027b25eff",
    "0x881d40237659c251811cec9c364ef91dc08d300c",
]
BLACKLIST = set(POOLS + ROUTERS + ["0x0000000000000000000000000000000000000000", "0x000000000000000000000000000000000000dead"])

WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
KNOWN_DECIMALS = {
    WETH: 18,
    "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48": 6,
    "0xdac17f958d2ee523a2206206994597c13d831ec7": 6,
    "0x6b175474e89094c44da98b954eedeac495271d0f": 18,
    "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599": 8,
    "0x514910771af9ca656af840dff83e8264ecf986ca": 18,
    "0x1f9840a85d5af5bf1d1762f925bdaddc4201f984": 18,
    "0x7fc66500c84a76ad7e9c93437bfc5ac33e2ddae9": 18,
}


def rpc(method, params, timeout=15):
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    r = requests.post(URL, json=payload, headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j.get("error")))
    return j.get("result")


def get_decimals(token, state):
    token = token.lower()
    if token in KNOWN_DECIMALS:
        return KNOWN_DECIMALS[token]
    cache = state.setdefault("token_decimals", {})
    if token in cache:
        return cache[token]
    try:
        res = rpc("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=10)
        if res and res != "0x":
            d = int(res, 16)
            if 0 <= d <= 36:
                cache[token] = d
                return d
    except Exception:
        pass
    cache[token] = None
    return None


def fetch_prices(tokens):
    out = {}
    keys = ["ethereum:" + t for t in tokens]
    for i in range(0, len(keys), 10):
        chunk = keys[i:i + 10]
        url = "https://coins.llama.fi/prices/current/" + ",".join(chunk)
        last_exc = None
        for _ in range(2):
            try:
                r = requests.get(url, timeout=12)
                j = r.json()
                for k, v in (j.get("coins") or {}).items():
                    parts = k.split(":")
                    if len(parts) >= 2:
                        tok = parts[1].lower()
                        p = v.get("price")
                        if isinstance(p, (int, float)):
                            out[tok] = float(p)
                last_exc = None
                break
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
        if last_exc is not None:
            raise last_exc
    return out


def step(state):
    t0 = time.time()
    errors = 0
    try:
        latest_hex = rpc("eth_blockNumber", [])
        latest = int(latest_hex, 16)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "earners": []}

    start_block = max(0, latest - WINDOW_BLOCKS + 1)
    all_logs = []
    chunk_start = start_block
    chunk_size = 200
    while chunk_start <= latest and time.time() - t0 < 35:
        chunk_end = min(chunk_start + chunk_size - 1, latest)
        flt = {
            "fromBlock": hex(chunk_start),
            "toBlock": hex(chunk_end),
            "address": POOLS,
            "topics": [[V2_SWAP_TOPIC, V3_SWAP_TOPIC]],
        }
        try:
            logs = rpc("eth_getLogs", [flt], timeout=25) or []
            all_logs.extend(logs)
            chunk_start = chunk_end + 1
        except Exception:
            errors += 1
            if chunk_size > 25:
                chunk_size = max(25, chunk_size // 2)
            else:
                chunk_start = chunk_end + 1

    groups = {}
    for log in all_logs:
        topics = log.get("topics") or []
        if len(topics) < 3:
            continue
        t0topic = (topics[0] or "").lower()
        if t0topic not in (V2_SWAP_TOPIC, V3_SWAP_TOPIC):
            continue
        rec = "0x" + (topics[2] or "")[-40:].lower()
        if not rec or rec in BLACKLIST:
            continue
        txh = (log.get("transactionHash") or "").lower()
        if not txh:
            continue
        blk_hex = log.get("blockNumber") or "0x0"
        try:
            blk = int(blk_hex, 16)
        except Exception:
            blk = 0
        pool = (log.get("address") or "").lower()
        g = groups.get(rec)
        if g is None:
            g = {"txs": {}, "pools": {}}
            groups[rec] = g
        if txh not in g["txs"]:
            g["txs"][txh] = blk
        g["pools"][pool] = g["pools"].get(pool, 0) + 1

    cand = [(r, g) for r, g in groups.items() if len(g["txs"]) >= MIN_TXS_WINDOW]
    cand.sort(key=lambda x: len(x[1]["txs"]), reverse=True)
    cand = cand[:12]

    records = []
    tokens = set()
    eval_count = 0
    max_eval = 80
    for rec, g in cand:
        if time.time() - t0 > 48 or eval_count >= max_eval:
            break
        tx_items = sorted(g["txs"].items(), key=lambda kv: kv[1], reverse=True)[:20]
        for txh, blk in tx_items:
            if time.time() - t0 > 48 or eval_count >= max_eval:
                break
            try:
                receipt = rpc("eth_getTransactionReceipt", [txh], timeout=12)
            except Exception:
                errors += 1
                continue
            if not receipt:
                continue
            if (receipt.get("status") or "0x1") != "0x1":
                continue
            net_raw = {}
            for lg in receipt.get("logs") or []:
                tps = lg.get("topics") or []
                if len(tps) < 3:
                    continue
                if (tps[0] or "").lower() != TRANSFER_TOPIC:
                    continue
                frm = "0x" + (tps[1] or "")[-40:].lower()
                to = "0x" + (tps[2] or "")[-40:].lower()
                data = lg.get("data") or "0x"
                try:
                    val = int(data, 16) if data != "0x" else 0
                except Exception:
                    continue
                if val == 0:
                    continue
                token = (lg.get("address") or "").lower()
                if to == rec:
                    net_raw[token] = net_raw.get(token, 0) + val
                elif frm == rec:
                    net_raw[token] = net_raw.get(token, 0) - val
            net_raw = {k: v for k, v in net_raw.items() if v != 0}
            for tk in net_raw:
                tokens.add(tk)
            try:
                gas_used = int(receipt.get("gasUsed") or "0x0", 16)
            except Exception:
                gas_used = 0
            gas_price_hex = receipt.get("effectiveGasPrice") or receipt.get("gasPrice") or "0x0"
            try:
                gas_price = int(gas_price_hex, 16)
            except Exception:
                gas_price = 0
            records.append({
                "recipient": rec,
                "tx": txh,
                "net_raw": net_raw,
                "gas_used": gas_used,
                "gas_price": gas_price,
            })
            eval_count += 1

    tokens.add(WETH)
    dec_map = {}
    for tk in list(tokens)[:60]:
        d = get_decimals(tk, state)
        if d is not None:
            dec_map[tk] = d

    prices = {}
    try:
        prices = fetch_prices(list(dec_map.keys()))
    except Exception:
        errors += 1
    eth_price = prices.get(WETH)

    agg = {}
    global_net = 0.0
    global_pos = 0
    for r in records:
        usd = 0.0
        for tk, raw in r["net_raw"].items():
            d = dec_map.get(tk)
            p = prices.get(tk)
            if d is None or p is None:
                continue
            try:
                usd += (raw / (10 ** d)) * p
            except Exception:
                pass
        gas_usd = 0.0
        if eth_price is not None and r["gas_price"] > 0:
            gas_usd = (r["gas_used"] * r["gas_price"] / 1e18) * eth_price
        net_usd = usd - gas_usd
        global_net += net_usd
        if net_usd > 0:
            global_pos += 1
        a = agg.get(r["recipient"])
        if a is None:
            a = {"sum": 0.0, "count": 0, "pos": 0, "gas_sum": 0.0, "txs": [], "pos_txs": []}
            agg[r["recipient"]] = a
        a["sum"] += net_usd
        a["count"] += 1
        a["gas_sum"] += gas_usd
        a["txs"].append(r["tx"])
        if net_usd > 0:
            a["pos"] += 1
            a["pos_txs"].append(r["tx"])

    earners = []
    for rec, a in agg.items():
        if a["count"] < MIN_EVAL:
            continue
        pos_share = a["pos"] / a["count"]
        if pos_share < MIN_POS_SHARE:
            continue
        if a["sum"] <= MIN_NET_WINDOW:
            continue
        g = groups.get(rec) or {"txs": {}, "pools": {}}
        tx_total = len(g["txs"])
        count_24h = int(round(tx_total * SCALE))
        if count_24h < 20:
            continue
        est_24 = a["sum"] * SCALE
        if est_24 < 1.0:
            continue
        pools = g.get("pools") or {}
        contract = max(pools.items(), key=lambda kv: kv[1])[0] if pools else ""
        gas_avg = a["gas_sum"] / a["count"]
        evidence = (a["pos_txs"] or a["txs"])[:3]
        method = (
            "Uniswap V2/V3 Swap の recipient として反復スワップ"
            f"（プール {contract}）。receipt の ERC20 純増×llama 実価格 − 実測ガス。"
            f"評価 {a['count']} 件中プラス {a['pos']} 件（{pos_share:.2f}）、"
            f"窓 {WINDOW_BLOCKS} ブロック・24h 換算 ×{SCALE}"
        )
        earners.append({
            "chain": CHAIN,
            "address": rec,
            "contract": contract,
            "method": method,
            "count_24h": count_24h,
            "est_profit_usd_24h": round(est_24, 4),
            "gas_usd_avg": round(gas_avg, 6),
            "speed_race": "unknown",
            "positive_share": round(pos_share, 3),
            "evidence_tx": evidence,
        })
    earners.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]

    return {
        "opportunities": len(cand),
        "est_net_usd": round(global_net, 4),
        "positive": global_pos,
        "errors": errors,
        "earners": earners,
        "chains_ok": 1,
        "blocks_scanned": WINDOW_BLOCKS,
        "recipients_seen": len(groups),
        "candidates": len(cand),
        "evaluated_txs": eval_count,
        "sec": round(time.time() - t0, 2),
    }

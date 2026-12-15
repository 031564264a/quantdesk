import json, time, math
import requests

INTERVAL_SEC = 1800
ENABLED = True
CHAIN = "zksync"
RELAY = "http://127.0.0.1:8545/research/" + CHAIN
CALLER = "ds_scout_thin_backrun_zksync"
HEADERS = {"Content-Type": "application/json", "X-QD-Caller": CALLER}

TOPIC_V2_SWAP = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
TOPIC_V3_SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TOPIC_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WETH_ZKSYNC = "0x5aea5775959fbc2557cc8789bc1bf90a239d9a91"
WINDOW_BLOCKS = 300
MAX_TXS = 15
MAX_PRICE_TOKENS = 60


def rpc(method, params, timeout=20):
    r = requests.post(RELAY, headers=HEADERS,
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def hex_to_int(h):
    if h is None:
        return 0
    if isinstance(h, int):
        return h
    return int(h, 16)


def signed_int(h):
    x = hex_to_int(h)
    if x >= (1 << 255):
        x -= (1 << 256)
    return x


def get_prices(chain, tokens):
    if not tokens:
        return {}
    parts = []
    for t in list(dict.fromkeys(tokens))[:MAX_PRICE_TOKENS]:
        parts.append(f"{chain}:{t.lower()}")
    url = "https://coins.llama.fi/prices/current/" + ",".join(parts)
    try:
        r = requests.get(url, timeout=15)
        j = r.json()
        coins = j.get("coins", {})
        out = {}
        for k, v in coins.items():
            addr = k.split(":", 1)[-1].lower()
            out[addr] = float(v.get("price", 0) or 0)
        return out
    except Exception:
        return {}


def step(state):
    errors = 0
    t0 = time.time()
    try:
        head = hex_to_int(rpc("eth_blockNumber", []))
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "earners": []}
    start = max(0, head - WINDOW_BLOCKS + 1)

    try:
        logs = rpc("eth_getLogs", [{
            "fromBlock": hex(start),
            "toBlock": hex(head),
            "topics": [[TOPIC_V2_SWAP, TOPIC_V3_SWAP]],
        }], timeout=25)
    except Exception:
        errors += 1
        logs = []

    try:
        b1 = rpc("eth_getBlockByNumber", [hex(start), False], timeout=10)
        b2 = rpc("eth_getBlockByNumber", [hex(head), False], timeout=10)
        window_sec = max(1, hex_to_int(b2["timestamp"]) - hex_to_int(b1["timestamp"]))
    except Exception:
        window_sec = float(WINDOW_BLOCKS)
    scale = max(1.0, min(1000.0, 86400.0 / window_sec))

    swaps_by_pool_block = {}
    for lg in logs:
        try:
            pool = lg["address"].lower()
            block = hex_to_int(lg["blockNumber"])
            txh = lg["transactionHash"]
            log_index = hex_to_int(lg.get("logIndex", "0x0"))
            topic0 = lg["topics"][0].lower()
            data = lg.get("data", "0x")
            raw = data[2:] if data.startswith("0x") else data
            if topic0 == TOPIC_V2_SWAP:
                if len(raw) < 256:
                    continue
                a0in = int(raw[0:64], 16)
                a1in = int(raw[64:128], 16)
                a0out = int(raw[128:192], 16)
                a1out = int(raw[192:256], 16)
                if a0in > 0 and a1out > 0:
                    direction = 0
                elif a1in > 0 and a0out > 0:
                    direction = 1
                else:
                    continue
            else:
                if len(raw) < 128:
                    continue
                amt0 = signed_int("0x" + raw[0:64])
                amt1 = signed_int("0x" + raw[64:128])
                if amt0 > 0 and amt1 < 0:
                    direction = 0
                elif amt0 < 0 and amt1 > 0:
                    direction = 1
                else:
                    continue
            key = (pool, block)
            swaps_by_pool_block.setdefault(key, []).append((log_index, direction, txh, pool))
        except Exception:
            errors += 1

    candidate_txs = []
    signals = 0
    for key, arr in swaps_by_pool_block.items():
        if len(arr) < 2:
            continue
        dirs = set(d for _, d, _, _ in arr)
        if len(dirs) < 2:
            continue
        signals += 1
        arr.sort()
        for i in range(1, len(arr)):
            if any(arr[j][1] != arr[i][1] for j in range(i)):
                candidate_txs.append({"tx": arr[i][2], "pool": arr[i][3], "block": key[1], "log_index": arr[i][0]})

    seen = set()
    txs = []
    for c in candidate_txs:
        if c["tx"] in seen:
            continue
        seen.add(c["tx"])
        txs.append(c)
        if len(txs) >= MAX_TXS:
            break

    txinfos = {}
    receipts = {}
    transfers_by_tx = {}
    token_set = set()

    for c in txs:
        try:
            tx = rpc("eth_getTransactionByHash", [c["tx"]], timeout=10)
            rc = rpc("eth_getTransactionReceipt", [c["tx"]], timeout=10)
            if not tx or not rc:
                continue
            txinfos[c["tx"]] = tx
            receipts[c["tx"]] = rc
            trs = []
            for lg in rc.get("logs", []):
                tops = lg.get("topics", [])
                if len(tops) >= 3 and tops[0].lower() == TOPIC_TRANSFER:
                    token = lg["address"].lower()
                    from_addr = "0x" + tops[1][-40:].lower()
                    to_addr = "0x" + tops[2][-40:].lower()
                    amount = hex_to_int(lg.get("data", "0x0"))
                    trs.append((token, from_addr, to_addr, amount))
                    token_set.add(token)
            transfers_by_tx[c["tx"]] = trs
        except Exception:
            errors += 1

    tokens = list(token_set)[:MAX_PRICE_TOKENS - 1]
    tokens.append(WETH_ZKSYNC)
    prices = get_prices(CHAIN, tokens)
    native_price = prices.get(WETH_ZKSYNC.lower(), 0.0)

    try:
        gas_price = hex_to_int(rpc("eth_gasPrice", []))
    except Exception:
        gas_price = 0
        errors += 1

    earners = {}
    total_net = 0.0
    positive = 0
    priced_txs = 0

    for txh, tx in txinfos.items():
        rc = receipts[txh]
        sender = (tx.get("from") or "").lower()
        to_addr = (tx.get("to") or "").lower()
        trs = transfers_by_tx.get(txh, [])
        net = 0.0
        unpriced = False
        for token, frm, to, amt in trs:
            p = prices.get(token)
            if p is None or p <= 0:
                if token == WETH_ZKSYNC.lower() and native_price > 0:
                    p = native_price
                else:
                    unpriced = True
                    continue
            if frm == sender:
                net -= amt * p
            if to == sender:
                net += amt * p
        cnet = 0.0
        for token, frm, to, amt in trs:
            p = prices.get(token)
            if p is None or p <= 0:
                if token == WETH_ZKSYNC.lower() and native_price > 0:
                    p = native_price
                else:
                    continue
            if frm == to_addr:
                cnet -= amt * p
            if to == to_addr:
                cnet += amt * p
        if cnet > net:
            use_net = cnet
            use_addr = to_addr
        else:
            use_net = net
            use_addr = sender
        try:
            value = hex_to_int(tx.get("value", "0x0"))
        except Exception:
            value = 0
        if value and native_price > 0:
            use_net -= (value / 1e18) * native_price
        gas_used = hex_to_int(rc.get("gasUsed", "0x0"))
        gas_usd = (gas_used * max(gas_price, 0) / 1e18) * (native_price if native_price > 0 else 0.0)
        use_net -= gas_usd
        if not use_addr or unpriced:
            continue
        total_net += use_net
        priced_txs += 1
        if use_net > 0:
            positive += 1
        e = earners.setdefault(use_addr, {
            "chain": CHAIN,
            "address": use_addr,
            "contract": to_addr or use_addr,
            "method": "thin-pool backrun 候補（同一ブロック内で同一プールに反対方向の Swap。送信者/呼び出し先の ERC20 正味×DefiLlama 実価格 − 送付ネイティブ − 実測ガス）",
            "count": 0,
            "profit": 0.0,
            "gas_sum": 0.0,
            "evidence": [],
            "speed": "unknown",
        })
        e["count"] += 1
        e["profit"] += use_net
        e["gas_sum"] += gas_usd
        if len(e["evidence"]) < 3:
            e["evidence"].append(txh)
        e["speed"] = "yes"

    out = []
    for addr, e in earners.items():
        if e["profit"] <= 0:
            continue
        out.append({
            "chain": CHAIN,
            "address": addr,
            "contract": e["contract"],
            "method": e["method"],
            "count_24h": int(round(e["count"] * scale)),
            "est_profit_usd_24h": round(e["profit"] * scale, 4),
            "gas_usd_avg": round(e["gas_sum"] / max(1, e["count"]), 6),
            "speed_race": e["speed"],
            "evidence_tx": e["evidence"],
        })
    out.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)
    out = out[:10]

    return {
        "opportunities": signals,
        "est_net_usd": round(total_net, 6),
        "positive": positive,
        "errors": errors,
        "earners": out,
        "observed_swaps": len(logs),
        "candidate_txs": len(txs),
        "priced_txs": priced_txs,
        "window_blocks": WINDOW_BLOCKS,
        "window_sec": window_sec,
        "scale_to_24h": round(scale, 3),
        "native_price_usd": native_price,
        "elapsed_sec": round(time.time() - t0, 2),
    }

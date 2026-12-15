"""ds_scout_thin_backrun_optimism (scout): Optimism の薄いプールの backrun 稼ぎ手を探す。自己完結。"""
import json
import time

import eth_abi
import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545/research/optimism"
CALLER = "ds_scout_thin_backrun_optimism"
CHAIN = "optimism"
WINDOW_BLOCKS = 300
CHUNK = 100
MAX_TXS = 60
V2_SWAP = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
V3_SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64b3f1ab5c7bc5f5c5b"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WETH = "0x4200000000000000000000000000000000000006"
HEADERS = {"Content-Type": "application/json", "X-QD-Caller": CALLER}


def rpc(method, params, timeout=20):
    r = requests.post(RELAY, headers=HEADERS, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"]))
    return j.get("result")


def get_swap_logs(s, e):
    try:
        res = rpc("eth_getLogs", [{"fromBlock": hex(s), "toBlock": hex(e), "topics": [[V2_SWAP, V3_SWAP]]}])
        if isinstance(res, list):
            return res
    except Exception:
        pass
    out = []
    for topic in (V2_SWAP, V3_SWAP):
        try:
            res = rpc("eth_getLogs", [{"fromBlock": hex(s), "toBlock": hex(e), "topics": [topic]}])
            if isinstance(res, list):
                out.extend(res)
        except Exception:
            pass
    return out


def swap_dir(log):
    t0 = (log.get("topics") or [""])[0].lower()
    data = log.get("data") or "0x"
    if data == "0x":
        return None
    try:
        raw = bytes.fromhex(data[2:])
        if t0 == V2_SWAP:
            a0in, a1in, a0out, a1out = eth_abi.decode(["uint256", "uint256", "uint256", "uint256"], raw)
            if a0in > 0:
                return 0
            if a1in > 0:
                return 1
        elif t0 == V3_SWAP:
            a0, a1, sq, liq, tick = eth_abi.decode(["int256", "int256", "uint160", "uint128", "int24"], raw)
            if a0 > 0:
                return 0
            if a1 > 0:
                return 1
    except Exception:
        return None
    return None


def fetch_prices(tokens):
    addrs = list(dict.fromkeys([a.lower() for a in tokens] + [WETH]))
    out = {}
    for i in range(0, len(addrs), 20):
        chunk = addrs[i:i + 20]
        keys = ",".join("optimism:" + a for a in chunk)
        try:
            r = requests.get("https://coins.llama.fi/prices/current/" + keys, timeout=15)
            j = r.json()
            for k, v in (j.get("coins") or {}).items():
                addr = k.split(":")[-1].lower()
                if "price" in v:
                    out[addr] = float(v["price"])
        except Exception:
            pass
    return out


def token_decimals(token, state):
    cache = state.setdefault("decimals", {})
    if token in cache:
        return cache[token]
    dec = 18
    try:
        res = rpc("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        if res and res != "0x":
            dec = int(eth_abi.decode(["uint256"], bytes.fromhex(res[2:]))[0])
            if dec < 0 or dec > 36:
                dec = 18
    except Exception:
        dec = 18
    cache[token] = dec
    return dec


def step(state):
    t0 = time.time()
    errors = 0
    earners = []
    try:
        latest = int(rpc("eth_blockNumber", []), 16)
        start = max(0, latest - WINDOW_BLOCKS + 1)
        logs = []
        for s in range(start, latest + 1, CHUNK):
            if time.time() - t0 > 40:
                break
            e = min(latest, s + CHUNK - 1)
            try:
                logs.extend(get_swap_logs(s, e))
            except Exception:
                errors += 1

        block_pool_dirs = {}
        tx_blocks = {}
        tx_pools = {}
        for log in logs:
            try:
                block = int(log["blockNumber"], 16)
                pool = log["address"].lower()
                tx = log["transactionHash"].lower()
                d = swap_dir(log)
                if d is None:
                    continue
                key = (block, pool)
                block_pool_dirs.setdefault(key, set()).add(d)
                tx_blocks[tx] = block
                tx_pools.setdefault(tx, set()).add((block, pool))
            except Exception:
                errors += 1

        tx_opposite = {}
        for tx, items in tx_pools.items():
            for b, p in items:
                if len(block_pool_dirs.get((b, p), set())) >= 2:
                    tx_opposite[tx] = True
                    break

        tx_list = sorted(tx_blocks.items(), key=lambda kv: (0 if tx_opposite.get(kv[0]) else 1, -kv[1]))[:MAX_TXS]

        eth_price = fetch_prices([WETH]).get(WETH, 0.0)
        records = []
        all_tokens = set()
        for tx, block in tx_list:
            if time.time() - t0 > 50:
                break
            try:
                txr = rpc("eth_getTransactionByHash", [tx])
                if not txr:
                    continue
                rc = rpc("eth_getTransactionReceipt", [tx])
                if not rc or rc.get("status") != "0x1":
                    continue
                sender = (txr.get("from") or "").lower()
                if not sender:
                    continue
                to = (txr.get("to") or "").lower()
                inp = txr.get("input") or "0x"
                selector = inp[:10] if len(inp) >= 10 else "0x"
                gas_used = int(rc.get("gasUsed") or "0x0", 16)
                gp = rc.get("effectiveGasPrice") or txr.get("gasPrice") or "0x0"
                gas_price = int(gp, 16)
                gas_eth = gas_used * gas_price / 1e18
                native_eth = int(txr.get("value") or "0x0", 16) / 1e18

                net = {}
                for lg in (rc.get("logs") or []):
                    tps = lg.get("topics") or []
                    if not tps or tps[0].lower() != TRANSFER or len(tps) < 3:
                        continue
                    token = lg.get("address", "").lower()
                    frm = "0x" + tps[1][-40:].lower()
                    to_addr = "0x" + tps[2][-40:].lower()
                    data = lg.get("data") or "0x"
                    if data == "0x":
                        continue
                    val = int(data, 16)
                    if frm == sender:
                        net[token] = net.get(token, 0) - val
                    if to_addr == sender:
                        net[token] = net.get(token, 0) + val
                for t in net:
                    if net[t] != 0:
                        all_tokens.add(t)
                records.append({"sender": sender, "to": to, "selector": selector, "tx": tx,
                                "gas_eth": gas_eth, "native_eth": native_eth, "net": net,
                                "opposite": bool(tx_opposite.get(tx))})
            except Exception:
                errors += 1

        prices = fetch_prices(list(all_tokens))
        if eth_price == 0.0:
            eth_price = prices.get(WETH, 0.0)

        agg = {}
        priced_txs = 0
        for rec in records:
            net_usd = 0.0
            priced = False
            for token, amt in rec["net"].items():
                if amt == 0:
                    continue
                price = prices.get(token, 0.0)
                if price <= 0:
                    continue
                dec = token_decimals(token, state)
                net_usd += (amt / (10 ** dec)) * price
                priced = True
            if priced:
                priced_txs += 1
            gas_usd = rec["gas_eth"] * eth_price
            native_usd = rec["native_eth"] * eth_price
            profit = net_usd - native_usd - gas_usd
            d = agg.setdefault(rec["sender"], {"count": 0, "profit": 0.0, "gas": 0.0,
                                               "evidence": [], "selectors": set(),
                                               "contracts": {}, "opposite": False})
            d["count"] += 1
            d["profit"] += profit
            d["gas"] += gas_usd
            d["evidence"].append(rec["tx"])
            d["selectors"].add(rec["selector"])
            d["contracts"][rec["to"]] = d["contracts"].get(rec["to"], 0) + 1
            if rec["opposite"]:
                d["opposite"] = True

        for addr, d in agg.items():
            if d["profit"] <= 0:
                continue
            contract = max(d["contracts"].items(), key=lambda kv: kv[1])[0] if d["contracts"] else ""
            sels = ",".join(sorted(d["selectors"]))
            earners.append({
                "chain": CHAIN,
                "address": addr,
                "contract": contract,
                "method": "thin-pool backrun: 同一ブロック内で同じプールに反対方向の Swap を含む tx の送信者のトークン正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（selector " + sels + "）",
                "count_24h": d["count"],
                "est_profit_usd_24h": round(d["profit"], 6),
                "gas_usd_avg": round(d["gas"] / max(1, d["count"]), 6),
                "speed_race": "yes" if d["opposite"] else "unknown",
                "evidence_tx": d["evidence"][-5:],
            })
        earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)
        earners = earners[:10]
        return {"opportunities": len(earners),
                "est_net_usd": round(sum(e["est_profit_usd_24h"] for e in earners), 6),
                "positive": sum(1 for e in earners if e["est_profit_usd_24h"] > 0),
                "errors": errors,
                "earners": earners,
                "observed_txs": len(records),
                "priced_txs": priced_txs,
                "window_blocks": WINDOW_BLOCKS,
                "scan": [start, latest]}
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": errors + 1,
                "earners": earners}

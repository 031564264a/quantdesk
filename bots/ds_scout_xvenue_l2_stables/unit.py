import json
import time
import math
import requests

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_xvenue_l2_stables"

TOPIC_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
TOPIC_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
SWAP_TOPICS = [TOPIC_V2, TOPIC_V3]

CHAINS = {
    "base": {
        "block_time": 2.0,
        "blocks": 150,
        "usdc": "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913",
        "weth": "0x4200000000000000000000000000000000000006",
    },
    "arbitrum": {
        "block_time": 0.25,
        "blocks": 1200,
        "usdc": "0xaf88d065e77c8cc2239327c5edb3a432268e5831",
        "weth": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
    },
    "optimism": {
        "block_time": 2.0,
        "blocks": 150,
        "usdc": "0x0b2c639c533813f4aa9d7837caf62653d097ff85",
        "weth": "0x4200000000000000000000000000000000000006",
    },
}


def rpc(chain, method, params, timeout=12):
    url = f"{RELAY}/research/{chain}"
    headers = {"X-QD-Caller": CALLER, "Content-Type": "application/json"}
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    r = requests.post(url, json=payload, headers=headers, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"]))
    return j.get("result")


def dex_token_pairs(token):
    r = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{token}", timeout=15)
    r.raise_for_status()
    return (r.json().get("pairs") or [])


def select_usdc_pools(chain, cfg):
    usdc = cfg["usdc"].lower()
    pairs = dex_token_pairs(cfg["usdc"])
    out = []
    for p in pairs:
        if str(p.get("chainId", "")).lower() != chain:
            continue
        base = ((p.get("baseToken") or {}).get("address") or "").lower()
        if base != usdc:
            continue
        liq = (p.get("liquidity") or {}).get("usd") or 0
        try:
            liq = float(liq)
        except Exception:
            liq = 0.0
        if liq < 50000:
            continue
        try:
            price = float(p.get("priceUsd") or 0)
        except Exception:
            price = 0.0
        if price <= 0:
            continue
        addr = p.get("pairAddress")
        if not addr:
            continue
        out.append({"pair": addr.lower(), "dex": p.get("dexId") or "", "price": price, "liquidity": liq})
    out.sort(key=lambda x: x["liquidity"], reverse=True)
    return out[:2]


def native_price(chain, cfg):
    weth = cfg["weth"].lower()
    pairs = dex_token_pairs(cfg["weth"])
    best = None
    for p in pairs:
        if str(p.get("chainId", "")).lower() != chain:
            continue
        base = ((p.get("baseToken") or {}).get("address") or "").lower()
        if base != weth:
            continue
        try:
            price = float(p.get("priceUsd") or 0)
        except Exception:
            price = 0.0
        liq = (p.get("liquidity") or {}).get("usd") or 0
        try:
            liq = float(liq)
        except Exception:
            liq = 0.0
        if price > 0 and (best is None or liq > best[1]):
            best = (price, liq)
    return best[0] if best else 0.0


def call_addr(chain, to, data):
    res = rpc(chain, "eth_call", [{"to": to, "data": data}, "latest"])
    if not res or len(res) < 42:
        raise RuntimeError("eth_call empty")
    return "0x" + res[-40:].lower()


def decode_v3(data):
    raw = data[2:] if data.startswith("0x") else data
    if len(raw) < 128:
        return None
    a0 = int.from_bytes(bytes.fromhex(raw[0:64]), "big", signed=True)
    a1 = int.from_bytes(bytes.fromhex(raw[64:128]), "big", signed=True)
    return a0, a1


def decode_v2(data):
    raw = data[2:] if data.startswith("0x") else data
    if len(raw) < 256:
        return None
    vals = [int(raw[i * 64:(i + 1) * 64], 16) for i in range(4)]
    return vals[0], vals[1], vals[2], vals[3]


def step(state):
    errors = 0
    earners = {}
    positive_txs = 0
    observed_profit = 0.0
    logs_total = 0
    pools_total = 0
    window = {}
    scale_by_chain = {}
    deadline = time.time() + 50

    for chain, cfg in CHAINS.items():
        if time.time() > deadline:
            break
        try:
            usdc = cfg["usdc"].lower()
            pools = select_usdc_pools(chain, cfg)
            if not pools:
                continue
            pools_total += len(pools)
            native_p = native_price(chain, cfg)
            latest = int(rpc(chain, "eth_blockNumber", []), 16)
            blocks = cfg["blocks"]
            from_block = max(0, latest - blocks + 1)
            pool_info = {}
            for p in pools:
                t0 = call_addr(chain, p["pair"], "0x0dfe1681")
                t1 = call_addr(chain, p["pair"], "0xd21220a7")
                pool_info[p["pair"]] = {"token0": t0, "token1": t1, "dex": p["dex"]}
            flt = {
                "fromBlock": hex(from_block),
                "toBlock": hex(latest),
                "address": [p["pair"] for p in pools],
                "topics": [SWAP_TOPICS],
            }
            try:
                logs = rpc(chain, "eth_getLogs", [flt], timeout=15) or []
            except Exception:
                errors += 1
                blocks = 50
                from_block = max(0, latest - blocks + 1)
                flt["fromBlock"] = hex(from_block)
                logs = rpc(chain, "eth_getLogs", [flt], timeout=15) or []
            window[chain] = max(1, int(blocks * cfg["block_time"]))
            scale_by_chain[chain] = 86400.0 / float(window[chain])
            logs_total += len(logs)

            tx_flows = {}
            for log in logs:
                try:
                    tx = (log.get("transactionHash") or "").lower()
                    pool = (log.get("address") or "").lower()
                    if not tx or pool not in pool_info:
                        continue
                    topics = log.get("topics") or []
                    if not topics:
                        continue
                    topic0 = topics[0].lower()
                    info = pool_info[pool]
                    t0, t1 = info["token0"], info["token1"]
                    data = log.get("data") or "0x"
                    rec = tx_flows.setdefault(tx, {"net": 0.0, "pools": set(), "logs": 0})
                    rec["logs"] += 1
                    rec["pools"].add(pool)
                    if topic0 == TOPIC_V3:
                        dec = decode_v3(data)
                        if not dec:
                            continue
                        a0, a1 = dec
                        if t0 == usdc:
                            if a0 > 0:
                                rec["net"] -= a0 / 1e6
                            else:
                                rec["net"] += (-a0) / 1e6
                        elif t1 == usdc:
                            if a1 > 0:
                                rec["net"] -= a1 / 1e6
                            else:
                                rec["net"] += (-a1) / 1e6
                    elif topic0 == TOPIC_V2:
                        dec = decode_v2(data)
                        if not dec:
                            continue
                        in0, in1, out0, out1 = dec
                        if t0 == usdc:
                            rec["net"] += (out0 - in0) / 1e6
                        elif t1 == usdc:
                            rec["net"] += (out1 - in1) / 1e6
                except Exception:
                    errors += 1
                    continue

            pos = [(tx, rec) for tx, rec in tx_flows.items() if rec["net"] > 0.01]
            pos.sort(key=lambda x: x[1]["net"], reverse=True)
            for tx, rec in pos[:8]:
                if time.time() > deadline:
                    break
                try:
                    receipt = rpc(chain, "eth_getTransactionReceipt", [tx], timeout=10)
                    if not receipt:
                        continue
                    frm = (receipt.get("from") or "").lower()
                    if not frm:
                        continue
                    gas_used = int(receipt.get("gasUsed") or "0x0", 16)
                    gas_price = int(
                        receipt.get("effectiveGasPrice") or receipt.get("gasPrice") or "0x0", 16
                    )
                    gas_usd = gas_used * gas_price * native_p / 1e18
                    net_usd = rec["net"] - gas_usd
                    if net_usd <= 0:
                        continue
                    positive_txs += 1
                    observed_profit += net_usd
                    key = (chain, frm)
                    e = earners.setdefault(
                        key,
                        {
                            "chain": chain,
                            "address": frm,
                            "contract": (receipt.get("to") or "").lower(),
                            "count": 0,
                            "profit": 0.0,
                            "gas": 0.0,
                            "txs": [],
                            "pools": set(),
                        },
                    )
                    e["count"] += 1
                    e["profit"] += net_usd
                    e["gas"] += gas_usd
                    if len(e["txs"]) < 3:
                        e["txs"].append(tx)
                    e["pools"].update(rec["pools"])
                    if not e["contract"]:
                        e["contract"] = next(iter(rec["pools"]))
                except Exception:
                    errors += 1
                    continue
        except Exception:
            errors += 1
            continue

    out = []
    for (chain, frm), e in earners.items():
        scale = max(1.0, min(288.0, scale_by_chain.get(chain, 1.0)))
        cnt = max(1, int(round(e["count"] * scale)))
        profit_24h = e["profit"] * scale
        gas_avg = e["gas"] / max(1, e["count"])
        out.append(
            {
                "chain": chain,
                "address": frm,
                "contract": e["contract"],
                "method": "cross-venue USDC swap: multiple DEX pools; net USDC flow minus measured gas (5min window, 24h scaled cap 288x)",
                "count_24h": cnt,
                "est_profit_usd_24h": round(profit_24h, 4),
                "gas_usd_avg": round(gas_avg, 6),
                "speed_race": "no",
                "evidence_tx": e["txs"],
            }
        )
    out.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)
    out = out[:10]

    return {
        "errors": errors,
        "opportunities": positive_txs,
        "positive": positive_txs,
        "est_net_usd": round(observed_profit, 4),
        "earners": out,
        "logs": logs_total,
        "pools_scanned": pools_total,
        "window_sec_by_chain": window,
    }

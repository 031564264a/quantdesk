"""ds_scout_beefy_harvest_keepers（scout）：Beefy の harvest を呼んだ keeper の報酬を実測する。

StratHarvest(address,uint256,uint256) のログを 4 チェーンで拾い、その取引の receipt から
送信者（keeper）への Transfer（call fee）と送信者からの Transfer、実測ガスを集めて純益を出す。
同じアドレスで 2 件以上・1 件 0.05 ドル以上なら earners に載せる。
自己完結。読み取り（research レーン）と公開 API（DefiLlama・Dexscreener）の価格だけを使う。
"""
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 3600
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_beefy_harvest_keepers"
HEADERS = {"X-QD-Caller": CALLER}
LLAMA = "https://coins.llama.fi/prices/current/"
DEXSCREENER = "https://api.dexscreener.com/latest/dex/tokens/"

CHAINS = ["arbitrum", "base", "optimism", "bsc"]
LLAMA_CHAIN = {"arbitrum": "arbitrum", "base": "base", "optimism": "optimism", "bsc": "bsc"}
NATIVE_KEY = {"arbitrum": "coingecko:ethereum", "base": "coingecko:ethereum",
              "optimism": "coingecko:ethereum", "bsc": "coingecko:binancecoin"}
NATIVE_FALLBACK = {"arbitrum": 2500.0, "base": 2500.0, "optimism": 2500.0, "bsc": 600.0}
SPAN = 5000
CHUNK = 1000
MAX_RECEIPTS = 140
MIN_NET_USD = 0.05
DECIMALS_ABI = "0x313ce567"


def _topic(sig: str) -> str:
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


STRAT_HARVEST = _topic("StratHarvest(address,uint256,uint256)")
TRANSFER = _topic("Transfer(address,address,uint256)")


def _rpc(chain, method, params, timeout=15):
    r = requests.post(f"{RELAY}/research/{chain}", headers=HEADERS,
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      timeout=timeout)
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def step(state):
    t0 = time.time()
    errors = 0
    chains_ok = 0
    logs_seen = 0
    log_refs = []

    for chain in CHAINS:
        if time.time() - t0 > 25:
            break
        try:
            head = int(_rpc(chain, "eth_blockNumber", []), 16)
        except Exception:
            errors += 1
            continue
        chain_logs = 0
        for i in range(SPAN // CHUNK):
            if time.time() - t0 > 30:
                break
            to_b = head - i * CHUNK
            from_b = to_b - CHUNK + 1
            if from_b < 0:
                break
            try:
                res = _rpc(chain, "eth_getLogs", [{"fromBlock": hex(from_b), "toBlock": hex(to_b),
                                                   "topics": [STRAT_HARVEST]}])
            except Exception:
                errors += 1
                continue
            if res:
                for lg in res:
                    h = lg.get("transactionHash")
                    if h:
                        log_refs.append((chain, h))
                        chain_logs += 1
        logs_seen += chain_logs
        chains_ok += 1

    seen = set()
    tx_refs = []
    for chain, h in log_refs:
        key = (chain, h.lower())
        if key in seen:
            continue
        seen.add(key)
        tx_refs.append((chain, h))
    tx_refs = tx_refs[:MAX_RECEIPTS]

    decimals_cache = state.setdefault("decimals", {})
    tx_data = []
    containers = {}
    receipts = 0

    for chain, h in tx_refs:
        if time.time() - t0 > 45:
            break
        try:
            r = _rpc(chain, "eth_getTransactionReceipt", [h])
        except Exception:
            errors += 1
            continue
        if not r:
            continue
        receipts += 1
        frm = (r.get("from") or "").lower()
        if not frm:
            continue
        to_addr = (r.get("to") or "").lower()
        try:
            gas_used = int(r.get("gasUsed") or "0x0", 16)
            gas_price = int(r.get("effectiveGasPrice") or r.get("gasPrice") or "0x0", 16)
        except Exception:
            gas_used, gas_price = 0, 0
        flows = []
        for lg in r.get("logs") or []:
            tp = lg.get("topics") or []
            if len(tp) < 3 or str(tp[0]).lower() != TRANSFER:
                continue
            f = "0x" + str(tp[1])[-40:].lower()
            t = "0x" + str(tp[2])[-40:].lower()
            if f != frm and t != frm:
                continue
            try:
                val = int(lg.get("data") or "0x0", 16)
            except Exception:
                continue
            token = (lg.get("address") or "").lower()
            if not token or val <= 0:
                continue
            flows.append((token, f, t, val))
            containers[chain + ":" + token] = (chain, token)
        tx_data.append({"chain": chain, "hash": h, "from": frm, "to": to_addr,
                        "gas_native": gas_used * gas_price / 1e18, "flows": flows})

    missing = [k for k in containers if k not in decimals_cache]
    for k in missing[:60]:
        if time.time() - t0 > 50:
            break
        chain, token = containers[k]
        try:
            res = _rpc(chain, "eth_call", [{"to": token, "data": DECIMALS_ABI}, "latest"], timeout=10)
            d = int(res, 16) if res and res != "0x" else 18
            if d < 0 or d > 36:
                d = 18
        except Exception:
            d = 18
            errors += 1
        decimals_cache[k] = d

    price_keys = set()
    for k, (chain, token) in containers.items():
        price_keys.add(f"{LLAMA_CHAIN[chain]}:{token}".lower())
    for chain in CHAINS:
        price_keys.add(NATIVE_KEY[chain].lower())
    prices = {}
    keys = sorted(price_keys)
    for i in range(0, len(keys), 80):
        if time.time() - t0 > 55:
            break
        try:
            j = requests.get(LLAMA + ",".join(keys[i:i + 80]), timeout=20).json()
            for kk, vv in (j.get("coins") or {}).items():
                p = vv.get("price") if isinstance(vv, dict) else None
                if isinstance(p, (int, float)) and p > 0:
                    prices[kk.lower()] = float(p)
        except Exception:
            errors += 1

    need = []
    for k, (chain, token) in containers.items():
        if f"{LLAMA_CHAIN[chain]}:{token}".lower() not in prices:
            need.append((chain, token))
    for chain, token in need[:8]:
        if time.time() - t0 > 57:
            break
        try:
            j = requests.get(DEXSCREENER + token, timeout=10).json()
            best = None
            for p in j.get("pairs") or []:
                try:
                    usd = float(p.get("priceUsd") or 0)
                    liq = float(((p.get("liquidity") or {}).get("usd")) or 0)
                except Exception:
                    continue
                if usd > 0 and (best is None or liq > best[1]):
                    best = (usd, liq)
            if best:
                prices["dex:" + token] = best[0]
        except Exception:
            errors += 1

    def _price(chain, token):
        k = f"{LLAMA_CHAIN[chain]}:{token}".lower()
        if k in prices:
            return prices[k]
        return prices.get("dex:" + token)

    agg = {}
    qualifying = []
    unpriced_txs = 0
    for tx in tx_data:
        chain = tx["chain"]
        frm = tx["from"]
        inflow = 0.0
        outflow = 0.0
        unpriced = 0
        for token, f, t, val in tx["flows"]:
            p = _price(chain, token)
            dec = decimals_cache.get(chain + ":" + token)
            if p is None or dec is None:
                unpriced += 1
                continue
            usd = val / (10 ** dec) * p
            if t == frm:
                inflow += usd
            if f == frm:
                outflow += usd
        if unpriced > 0:
            unpriced_txs += 1
            continue
        if inflow <= 0:
            continue
        native = prices.get(NATIVE_KEY[chain].lower(), NATIVE_FALLBACK[chain])
        gas_usd = tx["gas_native"] * native
        net = inflow - outflow - gas_usd
        if net < MIN_NET_USD:
            continue
        qualifying.append(tx)
        key = chain + ":" + frm
        a = agg.get(key)
        if a is None:
            a = {"chain": chain, "address": frm, "count": 0, "net_sum": 0.0,
                 "gas_sum": 0.0, "txs": [], "tos": {}}
            agg[key] = a
        a["count"] += 1
        a["net_sum"] += net
        a["gas_sum"] += gas_usd
        if len(a["txs"]) < 5:
            a["txs"].append(tx["hash"])
        if tx["to"]:
            a["tos"][tx["to"]] = a["tos"].get(tx["to"], 0) + 1

    earners = []
    cands = [a for a in agg.values() if a["count"] >= 2]
    cands.sort(key=lambda x: -x["net_sum"])
    for a in cands[:10]:
        contract = ""
        if a["tos"]:
            contract = max(a["tos"].items(), key=lambda kv: kv[1])[0]
        earners.append({
            "chain": a["chain"],
            "address": a["address"],
            "contract": contract,
            "method": "Beefy harvest の keeper 報酬（StratHarvest の取引で送信者へ Transfer される call fee）",
            "count_24h": a["count"],
            "est_profit_usd_24h": round(a["net_sum"], 4),
            "gas_usd_avg": round(a["gas_sum"] / a["count"], 6) if a["count"] else 0.0,
            "speed_race": "unknown",
            "evidence_tx": a["txs"],
        })

    est_sum = round(sum(e["est_profit_usd_24h"] for e in earners), 4)
    return {
        "earners": earners,
        "earners_count": len(earners),
        "chains_ok": chains_ok,
        "logs_seen": logs_seen,
        "receipts": receipts,
        "txs_seen": len(tx_data),
        "qualifying_txs": len(qualifying),
        "unpriced_txs": unpriced_txs,
        "window_blocks": SPAN,
        "errors": errors,
        "opportunities": len(earners),
        "est_net_usd": est_sum,
        "positive": sum(1 for e in earners if e["est_profit_usd_24h"] > 0),
    }

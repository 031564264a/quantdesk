"""ds_scout_leftover_cfork：Compound v2 フォーク（Benqi/Sonne/Moonwell 等）の清算人を探す scout。

liquidation-leftovers 型（notes/sources/nomipoyo.md）。research レーンで LiquidateBorrow ログを読み、
同じ liquidator が繰り返し清算しているものの receipt から ERC20 純増×llama 実価格−実測ガスを推定する。
自己完結。署名・送信なし。
"""
import json
import time
from collections import defaultdict

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_leftover_cfork"
LLAMA = "https://coins.llama.fi"


def _topic(sig):
    h = keccak.new(digest_bits=256)
    h.update(sig.encode())
    return "0x" + h.hexdigest()


TOPIC_LIQ = _topic("LiquidateBorrow(address,address,uint256,address,uint256)")
TOPIC_TRANSFER = _topic("Transfer(address,address,uint256)")

CHAINS = [
    {"chain": "avalanche", "llama": "avax", "blocks": 2000, "bt": 2.0},
    {"chain": "optimism", "llama": "optimism", "blocks": 2000, "bt": 2.0},
    {"chain": "base", "llama": "base", "blocks": 2000, "bt": 2.0},
]

NATIVE_KEY = {
    "avalanche": "coingecko:avalanche-2",
    "optimism": "coingecko:ethereum",
    "base": "coingecko:ethereum",
}

KNOWN_DEC = {
    "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7": 18,
    "0xa7d7079b0fead91f3e65f86e8915cb59c1a4c664": 6,
    "0x9702230a8ea53601f5cd2dc00fdbc13d4df4a8c7": 6,
    "0x4200000000000000000000000000000000000006": 18,
    "0x0b2c639c533813f4aa9d7837caf62653d097ff85": 6,
    "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913": 6,
    "0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca": 6,
}


def rpc(chain, method, params, timeout=25):
    r = requests.post(
        f"{RELAY}/research/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    r.raise_for_status()
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def extract_liquidator(lg):
    data = lg.get("data") or "0x"
    if len(data) >= 2 + 64:
        return "0x" + data[2:66][-40:].lower()
    topics = lg.get("topics") or []
    if len(topics) >= 2:
        return "0x" + topics[1][-40:].lower()
    return None


def llama_prices(keys):
    if not keys:
        return {}
    out = {}
    try:
        r = requests.get(f"{LLAMA}/prices/current/" + ",".join(keys), timeout=20)
        j = r.json()
        for k, v in (j.get("coins") or {}).items():
            p = v.get("price")
            if p is not None:
                out[k.lower()] = float(p)
    except Exception:
        pass
    return out


def decimals_of(chain, token, cache):
    t = token.lower()
    if t in KNOWN_DEC:
        return KNOWN_DEC[t]
    if t in cache:
        return cache[t]
    try:
        res = rpc(chain, "eth_call", [{"to": t, "data": "0x313ce567"}, "latest"])
        d = int(res, 16) if res and res != "0x" else 18
        d = d if 0 <= d <= 36 else 18
    except Exception:
        d = 18
    cache[t] = d
    return d


def get_logs_safe(chain, latest, blocks):
    for b in (blocks, blocks // 2, blocks // 4):
        if b <= 0:
            continue
        try:
            frm = max(0, latest - b)
            logs = rpc(chain, "eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(latest), "topics": [TOPIC_LIQ]}])
            return frm, logs or []
        except Exception:
            continue
    return None, None


def analyze(chain, cfg, tx, who, dec_cache, native_usd, prices):
    try:
        rcpt = rpc(chain, "eth_getTransactionReceipt", [tx])
    except Exception:
        return None
    if not rcpt:
        return None
    deltas = {}
    tokens = set()
    for lg in rcpt.get("logs") or []:
        tp = lg.get("topics") or []
        if len(tp) < 3 or tp[0].lower() != TOPIC_TRANSFER:
            continue
        frm = "0x" + tp[1][-40:].lower()
        to = "0x" + tp[2][-40:].lower()
        tok = (lg.get("address") or "").lower()
        data = lg.get("data") or "0x"
        if data == "0x":
            continue
        try:
            val = int(data, 16)
        except Exception:
            continue
        if to == who:
            deltas[tok] = deltas.get(tok, 0) + val
            tokens.add(tok)
        if frm == who:
            deltas[tok] = deltas.get(tok, 0) - val
            tokens.add(tok)
    keys = []
    for t in tokens:
        key = f"{cfg['llama']}:{t}".lower()
        if key not in prices:
            keys.append(f"{cfg['llama']}:{t}")
    if keys:
        got = llama_prices(keys)
        for k, v in got.items():
            prices[k.lower()] = v
    gross = 0.0
    for t, v in deltas.items():
        p = prices.get(f"{cfg['llama']}:{t}".lower())
        if p is None:
            continue
        d = decimals_of(chain, t, dec_cache)
        gross += v / (10 ** d) * p
    try:
        gas_used = int(rcpt.get("gasUsed") or "0x0", 16)
        egp = int(rcpt.get("effectiveGasPrice") or "0x0", 16)
    except Exception:
        gas_used, egp = 0, 0
    gas_usd = gas_used * egp / 1e18 * native_usd
    return {"net": gross - gas_usd, "gas_usd": gas_usd}


def step(state):
    dec_cache = state.setdefault("dec", {})
    price_cache = state.setdefault("px", {})
    errors = 0
    events = []
    windows = {}
    for cfg in CHAINS:
        c = cfg["chain"]
        try:
            latest = int(rpc(c, "eth_blockNumber", []), 16)
        except Exception:
            errors += 1
            continue
        frm, logs = get_logs_safe(c, latest, cfg["blocks"])
        if logs is None:
            errors += 1
            continue
        windows[c] = max(1.0, (latest - frm) * cfg["bt"])
        for lg in logs:
            try:
                tx = (lg.get("transactionHash") or "").lower()
                if not tx:
                    continue
                liq = extract_liquidator(lg)
                if not liq or liq == "0x" + "0" * 40:
                    continue
                events.append({"chain": c, "tx": tx, "contract": (lg.get("address") or "").lower(), "who": liq})
            except Exception:
                errors += 1
    nkeys = list(NATIVE_KEY.values())
    np = llama_prices(nkeys)
    native_usd = {}
    for c, k in NATIVE_KEY.items():
        native_usd[c] = np.get(k.lower(), 0.0)
    agg = {}
    tx_seen = set()
    for e in events:
        key = (e["chain"], e["who"])
        tx_seen.add((e["chain"], e["tx"]))
        d = agg.setdefault(key, {"count": 0, "txs": [], "contracts": []})
        d["count"] += 1
        if e["tx"] not in d["txs"] and len(d["txs"]) < 3:
            d["txs"].append(e["tx"])
        if e["contract"] not in d["contracts"] and len(d["contracts"]) < 2:
            d["contracts"].append(e["contract"])
    ranked = sorted(agg.items(), key=lambda kv: kv[1]["count"], reverse=True)[:8]
    earners = []
    est_total = 0.0
    positive = 0
    for (chain, who), info in ranked:
        cfg = next(x for x in CHAINS if x["chain"] == chain)
        window = windows.get(chain, 4000.0)
        count_24h = max(1, int(round(info["count"] * 86400.0 / window)))
        nets = []
        gas = []
        for tx in info["txs"][:2]:
            res = analyze(chain, cfg, tx, who, dec_cache, native_usd.get(chain, 0.0), price_cache)
            if res is not None:
                nets.append(res["net"])
                gas.append(res["gas_usd"])
        if nets:
            avg_net = sum(nets) / len(nets)
            avg_gas = sum(gas) / len(gas) if gas else 0.0
        else:
            avg_net = 0.0
            avg_gas = 0.0
        est_profit = avg_net * count_24h
        est_total += est_profit
        if est_profit > 0:
            positive += 1
        contract = info["contracts"][0] if info["contracts"] else ""
        earners.append({
            "chain": chain,
            "address": who,
            "contract": contract,
            "method": "LiquidateBorrow（Compound v2 フォーク）を繰り返す清算人。利益=清算人宛 ERC20 純増×llama 実価格−実測ガス（receipt の gasUsed×effectiveGasPrice）",
            "count_24h": count_24h,
            "est_profit_usd_24h": round(est_profit, 4),
            "gas_usd_avg": round(avg_gas, 6),
            "speed_race": "unknown",
            "evidence_tx": info["txs"][:3],
        })
    if len(dec_cache) > 1000:
        for k in list(dec_cache.keys())[:500]:
            dec_cache.pop(k, None)
    if len(price_cache) > 1000:
        for k in list(price_cache.keys())[:500]:
            price_cache.pop(k, None)
    return {
        "opportunities": len(tx_seen),
        "est_net_usd": round(est_total, 4),
        "positive": positive,
        "errors": errors,
        "events_window": len(events),
        "chains_ok": len(windows),
        "earners": earners,
    }

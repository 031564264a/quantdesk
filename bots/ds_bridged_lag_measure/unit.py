"""ds_bridged_lag_measure — ブリッジ資産の薄いプールの価格遅れ（bridged-asset-lag）を測る paper 単位。

根拠: notes/sources/nomipoyo.md（bridged-asset-lag 型）、notes/earners/sonic-0x63b7028a.md。
測り方: GeckoTerminal で対象トークンのプールを取り、リレーの balanceOf で実残高、
llama の実価格とリレーの eth_gasPrice で費用を出し、本拠地 USDC=$1 との乖離が往復費用を超えるかを見る。
取引の送信・署名はしない。自己完結。
"""
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_bridged_lag_measure"
HEADERS = {"X-QD-Caller": CALLER}

TARGETS = [
    ("sonic", "sonic", "0x29219dd400f2bf60e5a23d13be72b486d4038894", "USDC.e"),
    ("optimism", "optimism", "0x7f5c764cbc14f9669b88837ca1490cca17c31607", "USDC.e"),
    ("arbitrum", "arbitrum", "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8", "USDC.e"),
    ("polygon", "polygon_pos", "0x2791bca1f2de4661ed88a30c99a7a9449aa84174", "USDC.e"),
    ("avalanche", "avax", "0xa7d7079b0fead91f3e65f86e8915cb59c1a4c664", "USDC.e"),
    ("base", "base", "0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca", "USDbC"),
]

LLAMA_CHAIN = {"sonic": "sonic", "optimism": "optimism", "arbitrum": "arbitrum",
               "polygon": "polygon", "avalanche": "avax", "base": "base"}

NATIVE = {
    "sonic": "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38",
    "optimism": "0x4200000000000000000000000000000000000006",
    "arbitrum": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
    "polygon": "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270",
    "avalanche": "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7",
    "base": "0x4200000000000000000000000000000000000006",
}

HOME_USDC = "base:0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"

SWAP_FEE = 0.003
BRIDGE_BPS = 10.0
BRIDGE_FIXED_USD = 0.10
GAS_UNITS = 250000
CAP_USD = 300.0


def _rpc(chain, method, params, timeout=20):
    r = requests.post(RELAY + "/paper/" + chain,
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=HEADERS, timeout=timeout)
    j = r.json()
    if "result" not in j:
        raise RuntimeError("rpc " + chain + " " + method)
    return j["result"]


def _llama_prices(coins, timeout=20):
    url = "https://coins.llama.fi/prices/current/" + ",".join(coins)
    r = requests.get(url, timeout=timeout)
    j = r.json()
    out = {}
    for k, v in (j.get("coins") or {}).items():
        if isinstance(v, dict) and v.get("price") is not None:
            out[k.lower()] = float(v["price"])
    return out


def _gecko_pools(net, token, timeout=20):
    url = "https://api.geckoterminal.com/api/v2/networks/" + net + "/tokens/" + token + "/pools?page=1"
    r = requests.get(url, headers={"Accept": "application/json"}, timeout=timeout)
    j = r.json()
    return j.get("data") or []


def _balance_of(chain, token, holder):
    data = "0x70a08231" + "0" * 24 + holder.lower().replace("0x", "")
    res = _rpc(chain, "eth_call", [{"to": token, "data": data}, "latest"])
    return int(res, 16) if res and res != "0x" else 0


def _decimals(chain, token, cache):
    key = chain + ":" + token.lower()
    if key in cache:
        return cache[key]
    res = _rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
    d = int(res, 16) if res and res != "0x" else 18
    if d <= 0 or d > 36:
        d = 18
    cache[key] = d
    return d


def _gas_price_wei(chain):
    return int(_rpc(chain, "eth_gasPrice", []), 16)


def step(state):
    t0 = time.time()
    errors = 0
    dec_cache = state.setdefault("decimals", {})
    gas_cache = {}

    cands = []
    for chain, net, token, label in TARGETS:
        try:
            pools = _gecko_pools(net, token)
        except Exception:
            errors += 1
            continue
        got = 0
        for p in pools:
            try:
                attr = p.get("attributes") or {}
                addr = (attr.get("address") or "").lower()
                if not addr.startswith("0x"):
                    continue
                reserve_usd = float(attr.get("reserve_in_usd") or 0)
                if reserve_usd < 10000:
                    continue
                rel = p.get("relationships") or {}
                b_id = ((rel.get("base_token") or {}).get("data") or {}).get("id") or ""
                q_id = ((rel.get("quote_token") or {}).get("data") or {}).get("id") or ""
                b_addr = b_id.lower().split("_")[-1]
                q_addr = q_id.lower().split("_")[-1]
                if b_addr == token:
                    quote = q_addr
                elif q_addr == token:
                    quote = b_addr
                else:
                    continue
                cands.append({"chain": chain, "label": label, "token": token, "pool": addr,
                              "quote": quote, "reserve_usd": reserve_usd,
                              "name": attr.get("name") or ""})
                got += 1
                if got >= 2:
                    break
            except Exception:
                continue

    coin_set = {HOME_USDC}
    for c in cands:
        lc = LLAMA_CHAIN[c["chain"]]
        coin_set.add(lc + ":" + c["quote"])
        coin_set.add(lc + ":" + NATIVE[c["chain"]])
    prices = {}
    if coin_set:
        try:
            prices = _llama_prices(sorted(coin_set))
        except Exception:
            errors += 1
    home = prices.get(HOME_USDC) or 1.0

    opportunities = 0
    positive = 0
    net_total = 0.0
    best_gap_bps = 0.0
    details = []

    for c in sorted(cands, key=lambda x: -x["reserve_usd"])[:12]:
        chain = c["chain"]
        lc = LLAMA_CHAIN[chain]
        try:
            p_quote = prices.get(lc + ":" + c["quote"])
            p_native = prices.get(lc + ":" + NATIVE[chain])
            if not p_quote or not p_native:
                continue
            dec_b = _decimals(chain, c["token"], dec_cache)
            dec_q = _decimals(chain, c["quote"], dec_cache)
            rb = _balance_of(chain, c["token"], c["pool"]) / (10 ** dec_b)
            rq = _balance_of(chain, c["quote"], c["pool"]) / (10 ** dec_q)
            if rb <= 0 or rq <= 0:
                continue
            if chain not in gas_cache:
                gas_cache[chain] = _gas_price_wei(chain)
            gas_usd = gas_cache[chain] / 1e18 * GAS_UNITS * p_native
            implied = (rq * p_quote) / rb
            gap_frac = (implied / home) - 1.0
            gap_bps = abs(gap_frac) * 10000.0
            if gap_bps > best_gap_bps:
                best_gap_bps = gap_bps
            size = min(CAP_USD, max(0.0, 0.01 * c["reserve_usd"]))
            if size < 10:
                continue
            if gap_frac < 0:
                dx = size / p_quote
                out_b = rb * dx * (1 - SWAP_FEE) / (rq + dx * (1 - SWAP_FEE))
                value = out_b * home
            else:
                db = size / home
                out_q = rq * db * (1 - SWAP_FEE) / (rb + db * (1 - SWAP_FEE))
                value = out_q * p_quote
            gross = value - size
            if gross <= 0:
                continue
            costs = size * (BRIDGE_BPS / 10000.0) + BRIDGE_FIXED_USD + gas_usd
            net = gross - costs
            opportunities += 1
            net_total += net
            if net > 0:
                positive += 1
            details.append({"chain": chain, "pool": c["pool"], "name": c["name"],
                            "gap_bps": round(gap_bps, 1), "size_usd": round(size, 2),
                            "gross_usd": round(gross, 4), "net_usd": round(net, 4)})
        except Exception:
            errors += 1
            continue

    details.sort(key=lambda x: -x["net_usd"])
    return {
        "errors": errors,
        "opportunities": opportunities,
        "est_net_usd": round(net_total, 6),
        "positive": positive,
        "pools_scanned": len(cands),
        "best_gap_bps": round(best_gap_bps, 1),
        "home_usdc_usd": round(home, 4),
        "opportunities_detail": details[:8],
        "elapsed_sec": round(time.time() - t0, 2),
    }

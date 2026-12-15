"""ds_bridged_lag_dexscan: bridged-asset-lag 型の機会を測る。

ETH ガスチェーンの Dexscreener 検索で bridged シンボル（USDC.e / USDT.e / WETH.e / USDbC 等）の
DEX 価格を集め、基準価格（ステーブルは 1 ドル、WETH は DefiLlama の ETH 価格）とのずれから
スワップ手数料・ブリッジ往復費・中継で読んだ実測ガス代を引いた推定純益を出す。
自己完結。外部 API は api.dexscreener.com と coins.llama.fi のみ。
"""
import json
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_bridged_lag_dexscan"
DEX_SEARCH = "https://api.dexscreener.com/latest/dex/search?q="
LLAMA_PRICES = "https://coins.llama.fi/prices/current/"

# ETH をガスに使うチェーンだけを見る（ガス代を ETH 価格で換算できる）。
ETH_GAS_CHAINS = {
    "ethereum", "arbitrum", "optimism", "base", "linea", "scroll", "zksync",
    "unichain", "ink", "soneium", "blast", "mode", "lisk", "zora", "worldchain",
}
QUERIES = ["USDC.e", "USDT.e", "WETH.e", "USDbC", "ETH.e"]
MIN_LIQ_USD = 1000.0
MAX_NOTIONAL_USD = 50.0
MAX_PAIRS = 200
SWAP_FEE_RATE = 0.003      # 片側スワップの想定手数料（0.3%）
BRIDGE_FEE_RATE = 0.001    # ブリッジ往復の想定手数料（0.1%）
GAS_UNITS_SWAP = 180000    # 1 スワップあたりの想定ガス


def _get_json(url, timeout=8):
    r = requests.get(url, timeout=timeout, headers={"X-QD-Caller": CALLER, "Accept": "application/json"})
    r.raise_for_status()
    return r.json()


def _relay(chain, method, params, timeout=5):
    r = requests.post(
        f"{RELAY}/paper/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if "result" not in j:
        raise RuntimeError(j.get("error") or "no result")
    return j["result"]


def _eth_price_usd():
    try:
        j = _get_json(LLAMA_PRICES + "coingecko:ethereum", timeout=10)
        return float(j["coins"]["coingecko:ethereum"]["price"])
    except Exception:
        return None


def _gas_price_wei(chain):
    return int(_relay(chain, "eth_gasPrice", []), 16)


def _gas_usd(chain, eth_usd, cache):
    if chain in cache:
        return cache[chain]
    try:
        wei = _gas_price_wei(chain)
        usd = wei * GAS_UNITS_SWAP / 1e18 * eth_usd
    except Exception:
        usd = None
    cache[chain] = usd
    return usd


def _is_bridged_symbol(sym):
    s = (sym or "").upper()
    if not s:
        return False
    if ".E" in s or "USDB" in s or "BRIDGED" in s:
        return True
    return False


def _reference_usd(sym, eth_usd):
    s = (sym or "").upper()
    if s.startswith(("USDC", "USDT", "USDB", "DAI", "USD")):
        return 1.0
    if "WETH" in s or s == "ETH" or s.startswith("ETH."):
        return eth_usd
    return None


def step(state):
    errors = 0
    opportunities = 0
    positive = 0
    est_net_usd = 0.0
    pairs_checked = 0
    best = None
    seen = set()
    now = int(time.time())
    t0 = time.time()

    eth_usd = _eth_price_usd()
    if not eth_usd:
        errors += 1
        eth_usd = 0.0

    gas_cache = {}
    home_gas_usd = _gas_usd("ethereum", eth_usd, gas_cache) if eth_usd else None
    if eth_usd and home_gas_usd is None:
        errors += 1

    for q in QUERIES:
        if time.time() - t0 > 45:
            break
        try:
            data = _get_json(DEX_SEARCH + q, timeout=8)
        except Exception:
            errors += 1
            continue
        for p in (data.get("pairs") or [])[:MAX_PAIRS]:
            if time.time() - t0 > 45:
                break
            chain = (p.get("chainId") or "").lower()
            if chain not in ETH_GAS_CHAINS:
                continue
            base = p.get("baseToken") or {}
            sym = base.get("symbol") or ""
            if not _is_bridged_symbol(sym):
                continue
            try:
                price = float(p.get("priceUsd"))
            except Exception:
                continue
            liq = float((p.get("liquidity") or {}).get("usd") or 0.0)
            if liq < MIN_LIQ_USD:
                continue
            ref = _reference_usd(sym, eth_usd if eth_usd else None)
            if not ref or ref <= 0:
                continue
            pair = p.get("pairAddress") or base.get("address")
            key = (chain, pair)
            if key in seen:
                continue
            seen.add(key)
            pairs_checked += 1

            dev = (price - ref) / ref
            adev = abs(dev)
            # 1% 未満は手数料・ノイズに埋もれるので機会として数えない。
            if adev < 0.01:
                continue

            notional = min(MAX_NOTIONAL_USD, liq * 0.005)
            if notional < 5.0:
                continue

            chain_gas = _gas_usd(chain, eth_usd, gas_cache) if eth_usd else None
            if chain_gas is None:
                errors += 1
                continue
            gas_total = chain_gas + (home_gas_usd or 0.0)

            cost_rate = SWAP_FEE_RATE * 2.0 + BRIDGE_FEE_RATE
            net = adev * notional - cost_rate * notional - gas_total
            opportunities += 1
            est_net_usd += net
            if net > 0:
                positive += 1
                if best is None or net > best["net_usd"]:
                    best = {
                        "chain": chain,
                        "symbol": sym,
                        "pair": pair,
                        "dex": p.get("dexId"),
                        "price_usd": price,
                        "ref_usd": ref,
                        "deviation": round(dev, 6),
                        "liquidity_usd": round(liq, 2),
                        "notional_usd": round(notional, 2),
                        "gas_usd": round(gas_total, 4),
                        "net_usd": round(net, 4),
                    }

    hist = state.setdefault("hist", [])
    hist.append({
        "ts": now,
        "pairs_checked": pairs_checked,
        "opportunities": opportunities,
        "positive": positive,
        "est_net_usd": round(est_net_usd, 4),
    })
    state["hist"] = hist[-96:]

    return {
        "errors": errors,
        "opportunities": opportunities,
        "est_net_usd": round(est_net_usd, 4),
        "positive": positive,
        "pairs_checked": pairs_checked,
        "best": best,
        "eth_usd": round(eth_usd, 2) if eth_usd else None,
        "home_gas_usd": round(home_gas_usd, 4) if home_gas_usd is not None else None,
    }

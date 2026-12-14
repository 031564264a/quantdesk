"""ds_xvenue_split_multichain: 同一資産の DEX 間・チェーン間の価格の割れを測る（cross-venue-split 型）。

- 出典: notes/sources/nomipoyo.md（ノミぽよ「まだ稼げる」の型スキル）。0->1 ではなく実在の稼ぎ手の型。
- 価格・流動性: api.dexscreener.com（実測の priceUsd / priceNative / liquidity.usd / volume.h24）。
- ガス: 中継 http://127.0.0.1:8545/paper/<chain> の eth_gasPrice（X-QD-Caller を名乗る）。
- 同一チェーンの DEX プール間の割れだけを推定純益に数える（チェーン間はブリッジ費の実測が無いので記録のみ）。
- 自己完結。署名・送金・ファイル操作なし。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_xvenue_split_multichain"
DS_TOKEN_URL = "https://api.dexscreener.com/latest/dex/tokens/"

# 同じ資産として比べる正規トークン（チェーン -> アドレス、すべて小文字）
ASSETS = {
    "USDC": {
        "ethereum": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
        "arbitrum": "0xaf88d065e77c8cc2239327c5edb3a432268e5831",
        "base": "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913",
        "optimism": "0x0b2c639c533813f4aa9d7837caf62653d097ff85",
        "polygon": "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359",
        "sonic": "0x29219dd400f2bf60e5a23d13be72b486d4038894",
        "unichain": "0x078d782b760474a361dda0af3839290b0ef57ad6",
        "avalanche": "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e",
    },
    "USDT": {
        "ethereum": "0xdac17f958d2ee523a2206206994597c13d831ec7",
        "arbitrum": "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9",
        "bsc": "0x55d398326f99059ff775485246999027b3197955",
        "polygon": "0xc2132d05d31c914a87c6611c10748aeb04b58e8f",
        "avalanche": "0x9702230a8ea53601f5cd2dc00fdbc13d4df4a8c7",
    },
    "WETH": {
        "ethereum": "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
        "arbitrum": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
        "base": "0x4200000000000000000000000000000000000006",
        "optimism": "0x4200000000000000000000000000000000000006",
        "unichain": "0x4200000000000000000000000000000000000006",
        "polygon": "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619",
    },
    "WS": {
        "sonic": "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38",
    },
    "WPOL": {
        "polygon": "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270",
    },
    "WAVAX": {
        "avalanche": "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7",
    },
    "WBNB": {
        "bsc": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c",
    },
}

# ガス代を USD に直すためのネイティブ（ラップ）資産
NATIVE_ASSET = {
    "ethereum": "WETH", "arbitrum": "WETH", "base": "WETH", "optimism": "WETH",
    "unichain": "WETH", "polygon": "WPOL", "sonic": "WS", "avalanche": "WAVAX", "bsc": "WBNB",
}

MIN_LIQ_USD = 50000.0       # これ未満のプールは使わない
MIN_VOL24_USD = 1000.0      # 24h 出来高がこれ未満のプールは使わない
MIN_SPREAD_PCT = 0.05       # 0.05% 以上の割れを「機会」として数える
MAX_SPREAD_PCT = 50.0       # これを超える割れは壊れたデータとして捨てる
MAX_POOLS_PER_KEY = 6       # 1 資産×1 チェーンで比べる最大プール数
MAX_TRADE_USD = 200.0       # 試算する取引サイズの上限（少額で本番の方針に合わせる）
DEPTH_FRACTION = 0.001      # プール流動性の 0.1% までに抑える（価格インパクトを小さく）
FEE_PER_LEG = 0.002         # 片道手数料の仮定（0.2%、保守的）
GAS_PER_SWAP = 200000       # 1 swap のガス上限見積もり
MAX_GAS_CHAINS = 6


def _addr_map():
    """アドレス -> [(asset, chain), ...]（同じアドレスが複数チェーンで使われるため）"""
    m = {}
    for asset, per_chain in ASSETS.items():
        for chain, addr in per_chain.items():
            m.setdefault(addr.lower(), []).append((asset, chain))
    return m


def _all_addresses():
    seen = []
    for per_chain in ASSETS.values():
        for addr in per_chain.values():
            a = addr.lower()
            if a not in seen:
                seen.append(a)
    return seen


def _pair_price(pair, is_base):
    try:
        pusd = float(pair.get("priceUsd"))
        pnat = float(pair.get("priceNative"))
    except (TypeError, ValueError):
        return None
    if pusd <= 0:
        return None
    if is_base:
        return pusd
    if pnat > 0:
        return pusd / pnat
    return None


def _fetch_pools():
    addrs = _all_addresses()
    url = DS_TOKEN_URL + ",".join(addrs)
    r = requests.get(url, timeout=20, headers={"User-Agent": "quantdesk-ds-xvenue/1.0"})
    r.raise_for_status()
    j = r.json()
    pairs = j.get("pairs") or []
    amap = _addr_map()
    pools = {}  # (asset, chain) -> {pair_address: {price, liq, vol, dex}}
    for p in pairs:
        if not isinstance(p, dict):
            continue
        chain = str(p.get("chainId") or "").lower()
        base = str((p.get("baseToken") or {}).get("address") or "").lower()
        quote = str((p.get("quoteToken") or {}).get("address") or "").lower()
        pa = str(p.get("pairAddress") or "").lower()
        if not pa:
            continue
        try:
            liq = float((p.get("liquidity") or {}).get("usd") or 0)
        except (TypeError, ValueError):
            liq = 0.0
        try:
            vol = float((p.get("volume") or {}).get("h24") or 0)
        except (TypeError, ValueError):
            vol = 0.0
        dex = str(p.get("dexId") or "")
        for is_base, addr in ((True, base), (False, quote)):
            for asset, exp_chain in amap.get(addr, []):
                if exp_chain != chain:
                    continue
                price = _pair_price(p, is_base)
                if price is None:
                    continue
                d = pools.setdefault((asset, chain), {})
                prev = d.get(pa)
                if prev is None or liq > prev["liq"]:
                    d[pa] = {"price": price, "liq": liq, "vol": vol, "dex": dex}
    return pools, len(pairs)


def _gas_price_wei(chain, cache):
    if chain in cache:
        return cache[chain]
    val = None
    try:
        j = requests.post(
            f"{RELAY}/paper/{chain}",
            json={"jsonrpc": "2.0", "id": 1, "method": "eth_gasPrice", "params": []},
            headers={"X-QD-Caller": CALLER},
            timeout=10,
        ).json()
        val = int(j["result"], 16)
    except Exception:  # noqa: BLE001
        val = None
    cache[chain] = val
    return val


def _best_price(pools, asset, chain):
    d = pools.get((asset, chain)) or {}
    best = None
    for pa, info in d.items():
        if info["liq"] < MIN_LIQ_USD or info["vol"] < MIN_VOL24_USD:
            continue
        if info["price"] <= 0:
            continue
        if best is None or info["liq"] > best["liq"]:
            best = {"price": info["price"], "liq": info["liq"], "dex": info["dex"], "pair": pa}
    return best


def _fmt_usd(x):
    try:
        return round(float(x), 4)
    except (TypeError, ValueError):
        return None


def step(state):
    if not isinstance(state, dict):
        state = {}
    t0 = time.time()
    errors = 0
    opportunities = 0
    positive = 0
    net_sum = 0.0
    splits = []
    max_spread = 0.0

    try:
        pools, pairs_seen = _fetch_pools()
    except Exception:  # noqa: BLE001
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "reason": "dexscreener_fetch_failed"}

    gas_cache = {}
    relayed_chains = 0

    for (asset, chain), d in sorted(pools.items()):
        items = [(pa, i) for pa, i in d.items()
                 if i["liq"] >= MIN_LIQ_USD and i["vol"] >= MIN_VOL24_USD and i["price"] > 0]
        if len(items) < 2:
            continue
        items.sort(key=lambda kv: -kv[1]["liq"])
        cand = items[:MAX_POOLS_PER_KEY]
        lo = min(cand, key=lambda kv: kv[1]["price"])
        hi = max(cand, key=lambda kv: kv[1]["price"])
        if lo[0] == hi[0]:
            continue
        p_lo, p_hi = lo[1]["price"], hi[1]["price"]
        if p_lo <= 0:
            continue
        spread_pct = (p_hi / p_lo - 1.0) * 100.0
        if spread_pct > MAX_SPREAD_PCT:
            continue
        if spread_pct > max_spread:
            max_spread = spread_pct
        if spread_pct < MIN_SPREAD_PCT:
            continue

        size = min(MAX_TRADE_USD, DEPTH_FRACTION * min(lo[1]["liq"], hi[1]["liq"]))
        if size < 10.0:
            continue

        nat_asset = NATIVE_ASSET.get(chain)
        nat = _best_price(pools, nat_asset, chain) if nat_asset else None
        if nat is None:
            errors += 1
            continue
        if chain not in gas_cache:
            if relayed_chains >= MAX_GAS_CHAINS:
                continue
            relayed_chains += 1
        gas_wei = _gas_price_wei(chain, gas_cache)
        if gas_wei is None:
            errors += 1
            continue
        gas_usd = 2.0 * GAS_PER_SWAP * gas_wei / 1e18 * nat["price"]

        gross = size * (spread_pct / 100.0)
        fee = 2.0 * FEE_PER_LEG * size
        net = gross - fee - gas_usd
        opportunities += 1
        net_sum += net
        if net > 0:
            positive += 1
        splits.append({
            "asset": asset, "chain": chain, "spread_pct": round(spread_pct, 4),
            "low": {"dex": lo[1]["dex"], "pair": lo[0], "price": round(p_lo, 6),
                    "liq_usd": round(lo[1]["liq"], 1)},
            "high": {"dex": hi[1]["dex"], "pair": hi[0], "price": round(p_hi, 6),
                     "liq_usd": round(hi[1]["liq"], 1)},
            "size_usd": round(size, 2), "gross_usd": _fmt_usd(gross), "fee_usd": _fmt_usd(fee),
            "gas_usd": _fmt_usd(gas_usd), "est_net_usd": _fmt_usd(net),
        })

    # チェーン間の割れ（ブリッジ費の実測が無いので純益には入れず記録だけ）
    cross = []
    for asset in ("USDC", "USDT", "WETH"):
        per_chain = {}
        for chain in ASSETS[asset]:
            b = _best_price(pools, asset, chain)
            if b:
                per_chain[chain] = b["price"]
        if len(per_chain) < 2:
            continue
        lo_c = min(per_chain, key=per_chain.get)
        hi_c = max(per_chain, key=per_chain.get)
        if per_chain[lo_c] > 0:
            sp = (per_chain[hi_c] / per_chain[lo_c] - 1.0) * 100.0
            if sp >= MIN_SPREAD_PCT:
                cross.append({"asset": asset, "low_chain": lo_c, "high_chain": hi_c,
                              "spread_pct": round(sp, 4),
                              "low_price": round(per_chain[lo_c], 6),
                              "high_price": round(per_chain[hi_c], 6)})
    cross.sort(key=lambda x: -x["spread_pct"])

    splits.sort(key=lambda x: -float(x.get("est_net_usd") or 0.0))
    hist = state.setdefault("max_spread_hist", [])
    hist.append(round(max_spread, 4))
    del hist[:-96]

    return {
        "opportunities": opportunities,
        "est_net_usd": _fmt_usd(net_sum),
        "positive": positive,
        "errors": errors,
        "pairs_seen": pairs_seen,
        "splits": splits[:5],
        "cross_chain": cross[:6],
        "max_spread_pct": round(max_spread, 4),
        "max_spread_pct_24h": max(hist) if hist else None,
        "elapsed_sec": round(time.time() - t0, 2),
    }

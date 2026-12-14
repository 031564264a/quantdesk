"""ds_cross_venue_split（runner の単位。試験中の型 cross-venue-split）：
同じトークンがチェーン間・DEX 間でどれだけ値段が割れているかを、実際の価格（dexscreener）、
実際のガス価格（中継の eth_gasPrice）、プールの実手数料（fee()）で測り、$100 の在庫回しで
往復手数料・ガス・ブリッジ費を引いた推定純益を出す。署名・送金はしない。自己完結。
型の出典：notes/sources/nomipoyo.md（実在の稼ぎ手の記事）。CEX は使える API に無いため対象外。
"""
import time

import requests

INTERVAL_SEC = 600
ENABLED = True
RELAY = "http://127.0.0.1:8545"
LANE = "paper"
CALLER = "ds_cross_venue_split"
SIZE_USD = 100.0
GAS_PER_SWAP = 150000
BRIDGE_FEE_USD = 0.50
MIN_LIQ_USD = 250000.0
MIN_VOL24_USD = 100000.0
MIN_TX24 = 10
MIN_SPREAD = 0.0010
DEXSCREENER = "https://api.dexscreener.com/latest/dex/tokens/"
LLAMA_PRICES = "https://coins.llama.fi/prices/current/"

TOKENS = [
    ("USDC", "ethereum", "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"),
    ("USDC", "arbitrum", "0xaf88d065e77c8cC2239327C5EDb3A432268e5831"),
    ("USDC", "base", "0x833589fCD6eDb6E08f4c7C32D4f71b54bda02913"),
    ("USDC", "optimism", "0x0b2C639c533813f4Aa9D7837CAf62653d097Ff85"),
    ("USDC", "polygon", "0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359"),
    ("USDC", "avalanche", "0xB97EF9Ef8734C71904D8002F8b6Bc66Dd9c48a6E"),
    ("USDC", "linea", "0x176211869cA2b568f2A7D4EE941E073a821EE1ff"),
    ("USDC", "scroll", "0x06eFdBFf2a14a7c8E15944D1F4A48F9F95F663A4"),
    ("USDC", "unichain", "0x078D782b760474a361dDA0AF3839290b0EF57AD6"),
    ("USDC", "sonic", "0x29219dd400f2Bf60E5a23d13Be72B486D4038894"),
    ("USDT", "ethereum", "0xdAC17F958D2ee523a2206206994597C13D831ec7"),
    ("USDT", "arbitrum", "0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9"),
    ("USDT", "optimism", "0x94b008aA00579c1307B0EF2c499aD98a8ce58e58"),
    ("USDT", "polygon", "0xc2132D05D31c914a87C6611C10748AEb04B58e8F"),
    ("USDT", "bsc", "0x55d398326f99059fF775485246999027B3197955"),
    ("USDT", "avalanche", "0x9702230A8Ea53601f5cD2dc00fDBc13d4dF4A8c7"),
    ("USDT", "linea", "0xA219439258ca9da29E9Cc4cE5596924745e12B93"),
    ("DAI", "ethereum", "0x6B175474E89094C44Da98b954EedeAC495271d0F"),
    ("DAI", "arbitrum", "0xDA10009cBd5D07dd0CeCc66161FC93D7c9000da1"),
    ("DAI", "optimism", "0xDA10009cBd5D07dd0CeCc66161FC93D7c9000da1"),
    ("DAI", "polygon", "0x8f3Cf7ad23Cd3CaDbD9735AFf958023239c6A063"),
    ("DAI", "base", "0x50c5725949A6F0c72E6C4a641F24049A917DB0Cb"),
    ("WETH", "ethereum", "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"),
    ("WETH", "arbitrum", "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1"),
    ("WETH", "base", "0x4200000000000000000000000000000000000006"),
    ("WETH", "optimism", "0x4200000000000000000000000000000000000006"),
    ("WETH", "unichain", "0x4200000000000000000000000000000000000006"),
    ("WETH", "scroll", "0x5300000000000000000000000000000000000004"),
    ("WETH", "linea", "0xe5D7C2a44FfDDf6b295D4381D2Fc2D301d2eA5C9"),
    ("WETH", "polygon", "0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619"),
    ("WETH", "avalanche", "0x49D5c2BdFfac6CE2BFdB6640F4F80f226bc10bAB"),
]

TOKEN_INDEX = {(c, a.lower()): sym for sym, c, a in TOKENS}

NATIVE = {
    "ethereum": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2",
    "arbitrum": "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1",
    "base": "0x4200000000000000000000000000000000000006",
    "optimism": "0x4200000000000000000000000000000000000006",
    "unichain": "0x4200000000000000000000000000000000000006",
    "polygon": "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270",
    "bsc": "0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c",
    "avalanche": "0xB31f66AA3C1e785363F0875A1B74E27b85FD66c7",
    "linea": "0xe5D7C2a44FfDDf6b295D4381D2Fc2D301d2eA5C9",
    "scroll": "0x5300000000000000000000000000000000000004",
    "sonic": "0x039e2fB66102314Ce7b64Ce5Ce3E5183bc94aD38",
}
LLAMA_CHAIN = {"avalanche": "avax"}


def _get_json(url, timeout=20):
    return requests.get(url, timeout=timeout).json()


def _rpc(chain, method, params, timeout=12):
    r = requests.post(f"{RELAY}/{LANE}/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if j.get("result") is None:
        raise RuntimeError(str(j.get("error"))[:160])
    return j["result"]


def fetch_pairs():
    addrs = sorted({a.lower() for _, _, a in TOKENS})
    out, errors = [], 0
    for i in range(0, len(addrs), 20):
        try:
            j = _get_json(DEXSCREENER + ",".join(addrs[i:i + 20]), timeout=25)
            out.extend(j.get("pairs") or [])
        except Exception:
            errors += 1
    return out, errors


def parse_pair(p):
    try:
        chain = (p.get("chainId") or "").lower()
        if chain not in NATIVE:
            return None
        usd = p.get("priceUsd")
        if usd in (None, ""):
            return None
        price_usd = float(usd)
        if price_usd <= 0:
            return None
        liq = float((p.get("liquidity") or {}).get("usd") or 0)
        vol24 = float((p.get("volume") or {}).get("h24") or 0)
        tx = (p.get("txns") or {}).get("h24") or {}
        n_tx = int(tx.get("buys") or 0) + int(tx.get("sells") or 0)
        if liq < MIN_LIQ_USD or vol24 < MIN_VOL24_USD or n_tx < MIN_TX24:
            return None
        base = ((p.get("baseToken") or {}).get("address") or "").lower()
        quote = ((p.get("quoteToken") or {}).get("address") or "").lower()
        if (chain, base) in TOKEN_INDEX:
            sym = TOKEN_INDEX[(chain, base)]
            tok_price = price_usd
        elif (chain, quote) in TOKEN_INDEX:
            sym = TOKEN_INDEX[(chain, quote)]
            pn = p.get("priceNative")
            if pn in (None, "") or float(pn) <= 0:
                return None
            tok_price = price_usd / float(pn)
        else:
            return None
        pair = (p.get("pairAddress") or "").lower()
        if not pair:
            return None
        return {"symbol": sym, "chain": chain, "price": tok_price, "pair": pair,
                "dex": p.get("dexId") or "", "liq": liq, "vol24": vol24}
    except Exception:
        return None


def fetch_native_prices():
    keys = [f"{LLAMA_CHAIN.get(c, c)}:{a}" for c, a in NATIVE.items()]
    out = {}
    try:
        coins = _get_json(f"{LLAMA_PRICES}{','.join(keys)}", timeout=25).get("coins") or {}
    except Exception:
        return out
    low = {str(k).lower(): v for k, v in coins.items()}
    for c, a in NATIVE.items():
        k = f"{LLAMA_CHAIN.get(c, c)}:{a}".lower()
        try:
            pr = float((low.get(k) or {}).get("price"))
            if pr > 0:
                out[c] = pr
        except Exception:
            pass
    return out


def get_fee(chain, pair, cache):
    key = f"{chain}:{pair}"
    if key in cache:
        return cache[key]
    fee = 0.003
    try:
        res = _rpc(chain, "eth_call", [{"to": pair, "data": "0xddca3f43"}, "latest"], timeout=10)
        if isinstance(res, str) and res.startswith("0x") and len(res) > 2:
            v = int(res, 16)
            if 0 < v <= 20000:
                fee = v / 1000000.0
    except Exception:
        pass
    cache[key] = fee
    return fee


def _gas_usd(chain, gas_cache, native_prices, err_box):
    rec = gas_cache.get(chain)
    now = time.time()
    if rec is None or now - rec.get("t", 0) > 1800:
        wei = None
        try:
            wei = int(_rpc(chain, "eth_gasPrice", [], timeout=10), 16)
        except Exception:
            err_box[0] += 1
        rec = {"t": now, "wei": wei}
        gas_cache[chain] = rec
    wei = rec.get("wei")
    np = native_prices.get(chain)
    if wei is None or not np:
        return None, None
    return GAS_PER_SWAP * wei / 1e18 * np, wei / 1e9


def step(state):
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0,
           "spreads": [], "pairs_used": 0, "unpriced": 0, "gwei": {}}
    pairs, err = fetch_pairs()
    res["errors"] += err
    venues, seen = {}, set()
    for p in pairs:
        v = parse_pair(p)
        if not v:
            continue
        key = (v["symbol"], v["chain"], v["pair"])
        if key in seen:
            continue
        seen.add(key)
        venues.setdefault(v["symbol"], {}).setdefault(v["chain"], []).append(v)
    for sym, bychain in venues.items():
        for c in list(bychain.keys()):
            bychain[c].sort(key=lambda x: -x["liq"])
            bychain[c] = bychain[c][:3]
            res["pairs_used"] += len(bychain[c])
    comps = []
    for sym, bychain in venues.items():
        best = [(c, bychain[c][0]) for c in sorted(bychain.keys())]
        for i in range(len(best)):
            for j in range(i + 1, len(best)):
                c1, v1 = best[i]
                c2, v2 = best[j]
                if v1["price"] <= v2["price"]:
                    low, high, cl, ch = v1, v2, c1, c2
                else:
                    low, high, cl, ch = v2, v1, c2, c1
                sp = high["price"] / low["price"] - 1.0
                if sp >= MIN_SPREAD:
                    comps.append({"symbol": sym, "low": low, "high": high, "cl": cl, "ch": ch,
                                  "spread": sp, "cross_chain": True})
        for c, vs in bychain.items():
            for i in range(len(vs)):
                for j in range(i + 1, len(vs)):
                    v1, v2 = vs[i], vs[j]
                    if v1["pair"] == v2["pair"]:
                        continue
                    if v1["price"] <= v2["price"]:
                        low, high = v1, v2
                    else:
                        low, high = v2, v1
                    sp = high["price"] / low["price"] - 1.0
                    if sp >= MIN_SPREAD:
                        comps.append({"symbol": sym, "low": low, "high": high, "cl": c, "ch": c,
                                      "spread": sp, "cross_chain": False})
    comps.sort(key=lambda x: -x["spread"])
    max_spread_bps = 0.0
    if comps:
        native_prices = fetch_native_prices()
        gas_cache = state.setdefault("gas_cache", {})
        fee_cache = state.setdefault("fee_cache", {})
        if len(fee_cache) > 800:
            fee_cache.clear()
        err_box = [0]
        gas_usd = {}
        for c in sorted({x["cl"] for x in comps} | {x["ch"] for x in comps}):
            g, gwei = _gas_usd(c, gas_cache, native_prices, err_box)
            if g is not None:
                gas_usd[c] = g
                res["gwei"][c] = round(gwei, 5)
        res["errors"] += err_box[0]
        best_per_symbol = {}
        for cp in comps:
            f_low = get_fee(cp["cl"], cp["low"]["pair"], fee_cache)
            f_high = get_fee(cp["ch"], cp["high"]["pair"], fee_cache)
            gross = SIZE_USD * cp["spread"]
            fees = SIZE_USD * (f_low + f_high)
            if cp["cross_chain"]:
                g1, g2 = gas_usd.get(cp["cl"]), gas_usd.get(cp["ch"])
                gas = (2 * g1 + 2 * g2 + BRIDGE_FEE_USD) if (g1 is not None and g2 is not None) else None
            else:
                g = gas_usd.get(cp["cl"])
                gas = (2 * g) if g is not None else None
            net = (gross - fees - gas) if gas is not None else None
            rec = {"symbol": cp["symbol"], "cross_chain": cp["cross_chain"],
                   "buy_chain": cp["cl"], "buy_dex": cp["low"]["dex"],
                   "buy_price": round(cp["low"]["price"], 8),
                   "sell_chain": cp["ch"], "sell_dex": cp["high"]["dex"],
                   "sell_price": round(cp["high"]["price"], 8),
                   "spread_bps": round(cp["spread"] * 10000, 2),
                   "fee_bps": round((f_low + f_high) * 10000, 2),
                   "gas_usd": None if gas is None else round(gas, 4),
                   "net_usd": None if net is None else round(net, 4)}
            prev = best_per_symbol.get(cp["symbol"])
            if prev is None or (rec["net_usd"] is not None and
                                (prev["net_usd"] is None or rec["net_usd"] > prev["net_usd"])):
                best_per_symbol[cp["symbol"]] = rec
        rows = list(best_per_symbol.values())
        max_spread_bps = max([r["spread_bps"] for r in rows], default=0.0)
        total, pos, unpriced = 0.0, 0, 0
        for r in rows:
            res["opportunities"] += 1
            if r["net_usd"] is None:
                unpriced += 1
                continue
            total += r["net_usd"]
            if r["net_usd"] > 0:
                pos += 1
        rows.sort(key=lambda r: (r["net_usd"] is None,
                                 -(r["net_usd"] if r["net_usd"] is not None else -1e9)))
        res["est_net_usd"] = round(total, 4)
        res["positive"] = pos
        res["unpriced"] = unpriced
        res["spreads"] = rows[:10]
    hist = state.setdefault("hist", [])
    hist.append({"t": int(time.time()), "max_spread_bps": max_spread_bps,
                 "positive": res["positive"], "net": res["est_net_usd"]})
    state["hist"] = hist[-288:]
    return res

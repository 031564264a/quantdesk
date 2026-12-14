"""ds_arb_paper_polygon（runner の単位）：Polygon の A→B→A 循環裁定を paper で測る。

まねた相手：notes/earners/polygon-0xff63b2d7.md の 0xff63b2d73b0a30b55a3122b60ee5076a0d1043f1
（同一 tx で 2 回以上スワップし WMATIC/WETH/USDC/USDT の純増を出した裁定、1 回 3.85 ドル・ガス 0.0135 ドル）。
QuickSwap v2 と SushiSwap v2 の実リザーブ・実手数料（0.30%）・実測ガス価格だけで純益を出し、送信はしない。自己完結。
"""
import time

import requests

INTERVAL_SEC = 300
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "polygon"
HEADERS = {"X-QD-Caller": "ds_arb_paper_polygon"}

GAS_UNITS = 260000        # フラッシュローン + 2 スワップの目安
FLASH_FEE = 0.0005        # Aave v3 のフラッシュローン手数料
MIN_LEG_USD = 1000.0      # 片側の厚みがこれ未満のプールは見ない
MIN_NOTIONAL_USD = 10.0
MAX_NOTIONAL_USD = 100000.0
FRACS = (0.0002, 0.0005, 0.001, 0.002, 0.005, 0.01, 0.02, 0.05)

TOKENS = {
    "WMATIC": ("0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270", 18),
    "WETH": ("0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619", 18),
    "USDC": ("0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359", 6),
    "USDCe": ("0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174", 6),
    "USDT": ("0xc2132D05D31c914a87C6611C10748AEb04B58e8F", 6),
    "DAI": ("0x8f3Cf7ad23Cd3CaDbD9735AFf958023239c6A063", 18),
    "WBTC": ("0x1BFD67037B42Cf73acF2047067bd4F2C47D9BfD6", 8),
    "LINK": ("0x53E0bca35eC356BD5ddDFebbD1Fc0fD03FaBad39", 18),
}

PAIRS = [
    ("WETH", "USDC"), ("WETH", "USDT"), ("WETH", "USDCe"), ("WETH", "WMATIC"),
    ("WMATIC", "USDC"), ("WMATIC", "USDT"), ("WMATIC", "USDCe"),
    ("USDC", "USDT"), ("USDC", "DAI"), ("WBTC", "WETH"), ("WBTC", "USDC"),
    ("LINK", "WETH"),
]

VENUES = [
    ("quickswap_v2", "0x5757371414417b8C6CAad45bAeF941aBc7d3Ab32", 0.0030),
    ("sushiswap_v2", "0xc35DADB65012eC5796536bD9864eD8773aBc74C4", 0.0030),
]
STABLES = ("USDC", "USDCe", "USDT", "DAI")


def rpc(method, params):
    r = requests.post(f"{RELAY}/paper/{CHAIN}", headers=HEADERS,
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      timeout=15)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:100])
    return j["result"]


def eth_call(to, data):
    return rpc("eth_call", [{"to": to, "data": data}, "latest"])


def get_pair(factory, a, b):
    data = "0xe6a43905" + a[2:].lower().rjust(64, "0") + b[2:].lower().rjust(64, "0")
    res = eth_call(factory, data)[2:]
    if len(res) < 64:
        return None
    addr = "0x" + res[-40:]
    return None if int(addr, 16) == 0 else addr


def get_reserves(pair):
    res = eth_call(pair, "0x0902f1ac")[2:]
    if len(res) < 128:
        return None
    return int(res[0:64], 16), int(res[64:128], 16)


def pair_amounts(pair, a_sym, b_sym):
    r = get_reserves(pair)
    if not r:
        return None
    if int(TOKENS[a_sym][0], 16) < int(TOKENS[b_sym][0], 16):
        ra, rb = r
    else:
        ra, rb = r[1], r[0]
    return ra / 10 ** TOKENS[a_sym][1], rb / 10 ** TOKENS[b_sym][1]


def price_usd(sym, cache):
    if sym in cache:
        return cache[sym]
    if sym in STABLES:
        cache[sym] = 1.0
        return 1.0
    factory = VENUES[0][1]
    for q in ("USDC", "USDCe", "USDT", "WETH"):
        if q == sym:
            continue
        p = get_pair(factory, TOKENS[sym][0], TOKENS[q][0])
        if not p:
            continue
        am = pair_amounts(p, sym, q)
        if not am or am[0] <= 0 or am[1] <= 0:
            continue
        base = price_usd(q, cache)
        if not base or base <= 0:
            continue
        v = (am[1] / am[0]) * base
        if v > 0:
            cache[sym] = v
            return v
    return None


def best_profit(buy, sell, pa, gas_usd):
    ra_b, rb_b, fee_b = buy
    ra_s, rb_s, fee_s = sell
    best = None
    for frac in FRACS:
        a = ra_b * frac
        notional = a * pa
        if notional < MIN_NOTIONAL_USD or notional > MAX_NOTIONAL_USD:
            continue
        eff = a * (1 - fee_b)
        out_b = eff * rb_b / (ra_b + eff)
        eff2 = out_b * (1 - fee_s)
        out_a = eff2 * ra_s / (rb_s + eff2)
        gross = (out_a - a) * pa
        net = gross - gas_usd - FLASH_FEE * notional
        if best is None or net > best["net_usd"]:
            best = {"net_usd": net, "gross_usd": gross, "size_usd": notional,
                    "flash_usd": FLASH_FEE * notional}
    return best


def step(state):
    t0 = time.time()
    errors = 0
    prices = {}
    block = None
    try:
        block = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        errors += 1
    try:
        gwei = int(rpc("eth_gasPrice", []), 16) / 1e9
    except Exception:
        gwei = 30.0
        errors += 1
    native = None
    try:
        native = price_usd("WMATIC", prices)
    except Exception:
        errors += 1
    if not native or native <= 0:
        native = 0.35
        errors += 1
    gas_usd = gwei * 1e-9 * GAS_UNITS * native

    opps = []
    pairs_ok = 0
    gaps = 0
    best_net = 0.0
    for a_sym, b_sym in PAIRS:
        try:
            pool = {}
            for name, factory, fee in VENUES:
                p = get_pair(factory, TOKENS[a_sym][0], TOKENS[b_sym][0])
                if not p:
                    continue
                am = pair_amounts(p, a_sym, b_sym)
                if not am or am[0] <= 0 or am[1] <= 0:
                    continue
                pool[name] = (am[0], am[1], fee)
            if len(pool) < 2:
                continue
            pa = price_usd(a_sym, prices)
            if not pa or pa <= 0:
                continue
            if min(v[0] for v in pool.values()) * pa < MIN_LEG_USD:
                continue
            pairs_ok += 1
            names = list(pool)
            for bname in names:
                for sname in names:
                    if bname == sname:
                        continue
                    buy = pool[bname]
                    sell = pool[sname]
                    pb = buy[1] / buy[0]
                    psa = sell[0] / sell[1]
                    if pb * psa <= 1.0:
                        continue
                    gaps += 1
                    r = best_profit(buy, sell, pa, gas_usd)
                    if not r:
                        continue
                    if r["net_usd"] > best_net:
                        best_net = r["net_usd"]
                    if r["net_usd"] > 0:
                        opps.append({
                            "pair": f"{a_sym}/{b_sym}", "buy": bname, "sell": sname,
                            "gap_bps": round((pb * psa - 1.0) * 10000, 1),
                            "size_usd": round(r["size_usd"], 2),
                            "gross_usd": round(r["gross_usd"], 6),
                            "flash_usd": round(r["flash_usd"], 6),
                            "gas_usd": round(gas_usd, 6),
                            "net_usd": round(r["net_usd"], 6),
                            "race": "unknown", "detect_block": block, "winner_block": None,
                        })
        except Exception:
            errors += 1
    total = sum(o["net_usd"] for o in opps)
    state["last_block"] = block
    state["gas_gwei"] = round(gwei, 3)
    return {
        "opportunities": len(opps),
        "est_net_usd": round(total, 6),
        "positive": sum(1 for o in opps if o["net_usd"] > 0),
        "errors": errors,
        "block": block,
        "gas_gwei": round(gwei, 3),
        "gas_usd_per_arb": round(gas_usd, 6),
        "native_usd": round(native, 4),
        "pairs_ok": pairs_ok,
        "gaps_over_fees": gaps,
        "best_net_usd": round(best_net, 6),
        "opps": opps[:10],
        "sec": round(time.time() - t0, 2),
    }

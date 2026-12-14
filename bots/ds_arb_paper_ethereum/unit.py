"""ds_arb_paper_ethereum：Ethereum 本体の Uniswap V2 / Sushi V2 間アトミック裁定（paper）。"""
import requests

INTERVAL_SEC = 600
ENABLED = True
RELAY = "http://127.0.0.1:8545/paper/ethereum"
CALLER = "ds_arb_paper_ethereum"

USDC = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"
USDT = "0xdAC17F958D2ee523a2206206994597C13D831ec7"
WETH = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
WBTC = "0x2260FAC5E5542a773Aa44fBCfeDf7C193bc2C599"
LINK = "0x514910771AF9Ca656af840dff83E8264EcF986CA"

FACTORIES = {
    "uniswap_v2": "0x5C69bEe701ef814a2B6a3EDD4B1652CB9cc5aA6f",
    "sushi_v2": "0xC0AEe478e3658e2610c5F7A4A2E1777cE9e4f2Ac",
}

PAIRS = [
    (WETH, 18, USDC, 6, "WETH/USDC"),
    (WBTC, 8, USDC, 6, "WBTC/USDC"),
    (LINK, 18, USDC, 6, "LINK/USDC"),
    (WETH, 18, USDT, 6, "WETH/USDT"),
]

GAS_LIMIT = 320000
MIN_LIQ_USD = 10000


def rpc(method, params, timeout=15):
    r = requests.post(
        RELAY,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    return r.json()


def eth_call(to, data):
    try:
        j = rpc("eth_call", [{"to": to, "data": data}, "latest"])
        return j.get("result", "0x") or "0x"
    except Exception:  # noqa: BLE001
        return "0x"


def addr_int(a):
    return int(a[2:], 16)


def pair_address(factory, ta, tb):
    data = "0xe6a43905" + ta[2:].lower().rjust(64, "0") + tb[2:].lower().rjust(64, "0")
    res = eth_call(factory, data)
    if len(res) < 66:
        return None
    addr = "0x" + res[-40:]
    if int(addr, 16) == 0:
        return None
    return addr


def reserves(pair):
    res = eth_call(pair, "0x0902f1ac")
    if len(res) < 130:
        return None
    h = res[2:]
    return int(h[0:64], 16), int(h[64:128], 16)


def arb_profit(xB, ra_c, rb_c, ra_e, rb_e):
    if rb_c == 0 or ra_e == 0:
        return 0
    num = xB * 997
    a_out = (ra_c * num) // (rb_c * 1000 + num)
    if a_out == 0:
        return 0
    num2 = a_out * 997
    b_out = (rb_e * num2) // (ra_e * 1000 + num2)
    return b_out - xB


def optimal_arb(ra_c, rb_c, ra_e, rb_e, decB):
    best_usd = 0.0
    best_x = 0
    for usd in [0.5, 1.0, 2.0, 3.0, 5.0, 7.5, 10.0]:
        xB = int(usd * 10 ** decB)
        if xB * 5 > rb_c or xB * 5 > rb_e:
            continue
        p = arb_profit(xB, ra_c, rb_c, ra_e, rb_e)
        if p > 0 and p / 10 ** decB > best_usd:
            best_usd = p / 10 ** decB
            best_x = xB
    return best_x, best_usd


def get_eth_usd():
    pair = pair_address(FACTORIES["uniswap_v2"], WETH, USDC)
    if not pair:
        return 3000.0
    res = reserves(pair)
    if not res:
        return 3000.0
    r0, r1 = res
    if addr_int(USDC) < addr_int(WETH):
        ur, wr = r0, r1
    else:
        ur, wr = r1, r0
    if wr == 0:
        return 3000.0
    return (ur / 1e6) / (wr / 1e18)


def step(state):
    errors = 0
    block = 0
    try:
        j = rpc("eth_blockNumber", [])
        block = int(j["result"], 16)
    except Exception:  # noqa: BLE001
        errors += 1
    try:
        j = rpc("eth_gasPrice", [])
        gas_wei = int(j["result"], 16)
    except Exception:  # noqa: BLE001
        errors += 1
        gas_wei = 20 * 10 ** 9
    eth_usd = get_eth_usd()
    gas_usd = gas_wei * GAS_LIMIT / 1e18 * eth_usd

    found = []
    for t_a, d_a, t_b, d_b, label in PAIRS:
        norm = {}
        for dex, factory in FACTORIES.items():
            pa = pair_address(factory, t_a, t_b)
            if not pa:
                continue
            res = reserves(pa)
            if not res:
                continue
            r0, r1 = res
            if addr_int(t_a) < addr_int(t_b):
                rA, rB = r0, r1
            else:
                rA, rB = r1, r0
            norm[dex] = (rA, rB)
        if len(norm) < 2:
            continue
        names = list(norm.keys())
        ra1, rb1 = norm[names[0]]
        ra2, rb2 = norm[names[1]]
        if ra1 == 0 or rb1 == 0 or ra2 == 0 or rb2 == 0:
            continue
        min_rb = MIN_LIQ_USD * 10 ** d_b
        if rb1 < min_rb or rb2 < min_rb:
            continue
        p1 = (rb1 / 10 ** d_b) / (ra1 / 10 ** d_a)
        p2 = (rb2 / 10 ** d_b) / (ra2 / 10 ** d_a)
        if p1 < p2:
            ra_c, rb_c, ra_e, rb_e = ra1, rb1, ra2, rb2
            cheap, exp = names[0], names[1]
        else:
            ra_c, rb_c, ra_e, rb_e = ra2, rb2, ra1, rb1
            cheap, exp = names[1], names[0]
        xB, gross_usd = optimal_arb(ra_c, rb_c, ra_e, rb_e, d_b)
        if gross_usd <= 0:
            continue
        net_usd = gross_usd - gas_usd
        found.append({
            "pair": label,
            "buy_on": cheap,
            "sell_on": exp,
            "input_usd": round(xB / 10 ** d_b, 4),
            "gross_usd": round(gross_usd, 6),
            "gas_usd": round(gas_usd, 6),
            "net_usd": round(net_usd, 6),
            "price_a1": round(p1, 6),
            "price_a2": round(p2, 6),
            "detect_block": block,
            "race": "unknown",
            "winner_block": None,
        })
    positive = [o for o in found if o["net_usd"] > 0]
    return {
        "errors": errors,
        "opportunities": len(positive),
        "est_net_usd": round(sum(o["net_usd"] for o in positive), 6),
        "positive": len(positive),
        "gaps_over_fees": len(found),
        "gas_usd": round(gas_usd, 6),
        "eth_usd": round(eth_usd, 2),
        "block": block,
        "opps": found[:10],
    }

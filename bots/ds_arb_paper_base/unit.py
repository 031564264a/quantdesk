"""ds_arb_paper_base: Base の Uniswap v3 で同一ペアの fee tier 間の価格差（アトミック裁定）を paper で測る。

手口は既存の atomic_arb_arb1（アトミック裁定）を Base の Uniswap v3 に広げたもの（objective 2a）。
プールは factory.getPool(tokenA, tokenB, fee) で発見し、slot0 の sqrtPriceX96 から実際の価格を出す。
利益 = 0.5ドル取引 × 価格差 − 往復スワップ手数料 − 実測ガス。送信・署名はしない（paper）。
自己完結。import は json, requests, eth_abi, Crypto.Hash のみ。
"""
import json

import requests
from eth_abi import encode
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "base"
CALLER = "ds_arb_paper_base"
FACTORY = "0x33128a8fc17869897dce68ed026d694621f6fdfd"

# アドレスは小文字（eth_abi の checksum 依存を避けるため bytes に直して使う）
TOKENS = {
    "WETH": ("0x4200000000000000000000000000000000000006", 18),
    "USDC": ("0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", 6),
    "USDbC": ("0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca", 6),
    "cbETH": ("0x2ae3f1ec7f1f5012cfeab0185bfc7aa3cf0dec22", 18),
    "wstETH": ("0xc1cba3fcea344f92d9239c08c0568f6f2f0ee452", 18),
    "cbBTC": ("0xcbb7c000ab88b473b1f5afd9ef808440eed33bf", 8),
    "DAI": ("0x50c5725949a6f0c72e6c4a641f24049a917db0cb", 18),
}
PAIRS = [
    ("WETH", "USDC", [100, 500, 3000]),
    ("WETH", "USDbC", [100, 500, 3000]),
    ("cbETH", "WETH", [500, 3000]),
    ("wstETH", "WETH", [100, 500]),
    ("cbBTC", "WETH", [500, 3000]),
]


def _sel(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return k.digest()[:4].hex()


def _rpc(method, params):
    r = requests.post(
        f"{RELAY}/paper/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=20,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"]))
    return j["result"]


def _h(x):
    return x[2:] if isinstance(x, str) and x.startswith("0x") else x


def _eth_call(to, data_hex):
    return _rpc("eth_call", [{"to": to, "data": "0x" + data_hex}, "latest"])


def _call_addr(to, sig):
    r = _eth_call(to, _sel(sig))
    return "0x" + _h(r)[-40:]


def _call_uint(to, sig, idx=0):
    r = _eth_call(to, _sel(sig))
    h = _h(r)
    return int(h[idx * 64:(idx + 1) * 64], 16)


def _get_pool(a_sym, b_sym, fee):
    a_addr, _ = TOKENS[a_sym]
    b_addr, _ = TOKENS[b_sym]
    enc = encode(
        ["address", "address", "uint24"],
        [bytes.fromhex(a_addr[2:]), bytes.fromhex(b_addr[2:]), fee],
    ).hex()
    data = _sel("getPool(address,address,uint24)") + enc
    r = _eth_call(FACTORY, data)
    return "0x" + _h(r)[-40:]


def _price_a_in_b(pool, a_sym, b_sym):
    a_addr, a_dec = TOKENS[a_sym]
    b_addr, b_dec = TOKENS[b_sym]
    t0 = _call_addr(pool, "token0()").lower()
    sqrtp = _call_uint(pool, "slot0()", 0)
    pr = (sqrtp / (2 ** 96)) ** 2  # raw token1 per token0
    if t0 == a_addr.lower():
        dec0, dec1 = a_dec, b_dec
        p0in1 = pr * 10 ** (dec0 - dec1)  # A が token0 のとき = A の B 建て価格
        return p0in1
    dec0, dec1 = b_dec, a_dec
    p0in1 = pr * 10 ** (dec0 - dec1)  # B が token0 のとき = B の A 建て価格
    return 1.0 / p0in1


def step(state):
    errors = 0
    try:
        gas_price = int(_rpc("eth_gasPrice", []), 16)
    except Exception:
        gas_price = 0
        errors += 1

    pools = {}
    for a, b, fees in PAIRS:
        for fee in fees:
            try:
                p = _get_pool(a, b, fee)
                if int(p, 16) != 0:
                    pools[(a, b, fee)] = p
            except Exception:
                errors += 1

    prices = {}
    for (a, b, fee), pool in pools.items():
        try:
            prices[(a, b, fee)] = _price_a_in_b(pool, a, b)
        except Exception:
            errors += 1

    eth_usd = None
    for (a, b, fee), p in prices.items():
        if a == "WETH" and b in ("USDC", "USDbC") and p > 0:
            eth_usd = p
            break
    if not eth_usd or eth_usd <= 0:
        eth_usd = 3000.0

    gas_usd = gas_price * 220000 * eth_usd / 1e18
    trade = 0.5  # live/limits.yaml の 1 回 0.50 ドルに合わせる

    opps = []
    gaps_over_fees = 0
    for a, b, fees in PAIRS:
        ps = [(fee, prices[(a, b, fee)]) for fee in fees if (a, b, fee) in prices]
        if len(ps) < 2:
            continue
        ps.sort(key=lambda x: x[1])
        lo_fee, lo = ps[0]
        hi_fee, hi = ps[-1]
        if lo <= 0:
            continue
        gap = (hi - lo) / lo
        fee_sum = (lo_fee + hi_fee) / 1e6
        if gap <= fee_sum:
            continue
        gaps_over_fees += 1
        gross = trade * gap
        fees_usd = trade * fee_sum
        net = gross - fees_usd - gas_usd
        opps.append({
            "pair": f"{a}/{b}",
            "buy_fee": lo_fee,
            "sell_fee": hi_fee,
            "gap_pct": round(gap * 100, 4),
            "gross_usd": round(gross, 6),
            "fees_usd": round(fees_usd, 6),
            "gas_usd": round(gas_usd, 6),
            "net_usd": round(net, 6),
        })

    real = [o for o in opps if o["net_usd"] > 0]
    return {
        "errors": errors,
        "opportunities": len(real),
        "est_net_usd": round(sum(o["net_usd"] for o in real), 6),
        "positive": len(real),
        "gaps_over_fees": gaps_over_fees,
        "opps": opps[:20],
        "pools_seen": len(pools),
        "eth_usd": round(eth_usd, 2),
        "gas_gwei": round(gas_price / 1e9, 5),
        "gas_usd_per_arb": round(gas_usd, 6),
        "trade_usd": trade,
    }

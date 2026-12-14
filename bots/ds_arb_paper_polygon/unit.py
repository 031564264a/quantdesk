"""ds_arb_paper_polygon：Polygon の v2 DEX（QuickSwap / SushiSwap）で同一ペアの往復価格を読み、
本番の 1 回上限と同じ 0.5 ドルで gross（プール手数料込み）・fees・実測ガス・net を機会ごとに出します。
送信・署名・鍵は一切しません。自己完結（他の bot / quantdesk を import しない）。"""

import time

import requests

INTERVAL_SEC = 300
ENABLED = True
CALLER = "ds_arb_paper_polygon"
RELAY = "http://127.0.0.1:8545"
CHAIN = "polygon"

TRADE_USD = 0.5            # 本番上限（1 回 0.50 ドル）と同じ額で測る
FEE_BPS_PER_SWAP = 30      # v2 の 0.30%
GAS_UNITS = 260000         # v2 swap 2 回分の目安
DEADLINE_SEC = 45          # step は 60 秒以内に終える

WETH = "0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619"
WPOL = "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270"
WBTC = "0x1BFD67037B42Cf73acF2047067bd4F2C47D9BfD6"
USDC = "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174"  # USDC.e（6 桁、v2 の主軸）

PAIRS = [
    {"name": "WETH/USDC", "base": WETH, "quote": USDC, "base_dec": 18, "quote_dec": 6},
    {"name": "WPOL/USDC", "base": WPOL, "quote": USDC, "base_dec": 18, "quote_dec": 6},
    {"name": "WBTC/USDC", "base": WBTC, "quote": USDC, "base_dec": 8, "quote_dec": 6},
]

ROUTERS = {
    "quickswap": "0xa5E0829CaCEd8fFDD4De3c43696c57F7D7A678ff",
    "sushi": "0x1b02dA8Cb0d097eB8D57A175b88c7D8b47997506",
}

POL_PRICE_KEYS = [
    "polygon:0x0000000000000000000000000000000000001010",
    "coingecko:polygon-ecosystem-token",
    "coingecko:matic-network",
]


def _enc_uint(v):
    return format(int(v), "064x")


def _enc_addr(a):
    a = a.lower()
    if a.startswith("0x"):
        a = a[2:]
    return a.rjust(64, "0")


def _data_amounts_out(amount_in, path):
    # getAmountsOut(uint256,address[]) = 0xd06ca61f
    head = _enc_uint(amount_in) + _enc_uint(64)
    tail = _enc_uint(len(path)) + "".join(_enc_addr(p) for p in path)
    return "0xd06ca61f" + head + tail


def _dec_uint_array(h):
    if not isinstance(h, str):
        return []
    if h.startswith("0x"):
        h = h[2:]
    if len(h) < 128:
        return []
    off = int(h[0:64], 16) * 2
    if off + 64 > len(h):
        return []
    n = int(h[off:off + 64], 16)
    out, p = [], off + 64
    while len(out) < n and p + 64 <= len(h):
        out.append(int(h[p:p + 64], 16))
        p += 64
    return out


def _rpc(sess, method, params, timeout=8):
    r = sess.post(f"{RELAY}/paper/{CHAIN}",
                  json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                  headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if not isinstance(j, dict) or "result" not in j:
        detail = j.get("error") if isinstance(j, dict) else j
        raise RuntimeError(str(detail)[:160])
    return j["result"]


def _get_amounts_out(sess, router, amount_in, path, timeout=8):
    res = _rpc(sess, "eth_call", [{"to": router, "data": _data_amounts_out(amount_in, path)}, "latest"], timeout)
    return _dec_uint_array(res)


def _price_usd(sess, key):
    try:
        j = sess.get(f"https://coins.llama.fi/prices/current/{key}", timeout=8).json()
        for v in (j.get("coins") or {}).values():
            p = float(v.get("price") or 0)
            if p > 0:
                return p
    except Exception:  # noqa: BLE001
        pass
    return 0.0


def step(state):
    t0 = time.time()
    errors = 0
    missing = 0
    sess = requests.Session()

    # ガス：実測（eth_gasPrice）
    try:
        gas_wei = int(_rpc(sess, "eth_gasPrice", []), 16)
        gas_gwei = round(gas_wei / 1e9, 4)
    except Exception:  # noqa: BLE001
        gas_wei, gas_gwei = 30 * 10**9, 30.0
        errors += 1

    pol_usd = 0.0
    for key in POL_PRICE_KEYS:
        pol_usd = _price_usd(sess, key)
        if pol_usd > 0:
            break
    if pol_usd <= 0:
        errors += 1
        pol_usd = 0.35
    gas_usd = gas_wei / 1e18 * GAS_UNITS * pol_usd

    opps, evaluated, seen = [], 0, {}
    for pair in PAIRS:
        if time.time() - t0 > DEADLINE_SEC:
            break
        qd = pair["quote_dec"]
        amount_in = int(round(TRADE_USD * 10 ** qd))
        base_out = {}
        for rname, raddr in ROUTERS.items():
            if time.time() - t0 > DEADLINE_SEC:
                break
            try:
                out = _get_amounts_out(sess, raddr, amount_in, [pair["quote"], pair["base"]])
                if out and out[-1] > 0:
                    base_out[rname] = out[-1]
            except Exception:  # noqa: BLE001
                missing += 1
        if len(base_out) < 2:
            continue
        buy = max(base_out, key=base_out.get)
        amount_base = base_out[buy]

        back = {}
        for rname, raddr in ROUTERS.items():
            if rname == buy or time.time() - t0 > DEADLINE_SEC:
                continue
            try:
                out = _get_amounts_out(sess, raddr, amount_base, [pair["base"], pair["quote"]])
                if out and out[-1] > 0:
                    back[rname] = out[-1]
            except Exception:  # noqa: BLE001
                missing += 1
        if not back:
            continue
        sell = max(back, key=back.get)
        quote_back = back[sell]
        evaluated += 1

        # gross は getAmountsOut の結果なのでプール手数料 0.30%×2 は既に引かれている。
        # fees_usd は「その手数料が何ドルか」の参考値で、net では二重に引かない。
        gross = (quote_back - amount_in) / 10 ** qd
        fees = TRADE_USD * (FEE_BPS_PER_SWAP / 10000.0) * 2
        net = gross - gas_usd
        gap_pct = round(gross / TRADE_USD * 100, 4)
        seen[pair["name"]] = max(seen.get(pair["name"], -99.0), gap_pct)
        if gross <= 0:
            continue
        opps.append({
            "pair": pair["name"],
            "buy_dex": buy,
            "sell_dex": sell,
            "gap_pct": gap_pct,
            "gross_usd": round(gross, 6),
            "fees_usd": round(fees, 6),
            "gas_usd": round(gas_usd, 6),
            "net_usd": round(net, 6),
        })

    opps.sort(key=lambda o: o["net_usd"], reverse=True)
    hist = state.setdefault("best_gap_pct", {})
    for k, v in seen.items():
        hist[k] = (hist.get(k, []) + [v])[-96:]

    return {
        "errors": errors,
        "opportunities": len(opps),
        "est_net_usd": round(sum(o["net_usd"] for o in opps), 6),
        "positive": sum(1 for o in opps if o["net_usd"] > 0),
        "pools_seen": evaluated,
        "trade_usd": TRADE_USD,
        "gas_gwei": gas_gwei,
        "pol_usd": round(pol_usd, 5),
        "gas_usd_per_arb": round(gas_usd, 6),
        "needed_gap_pct": round(gas_usd / TRADE_USD * 100, 4),
        "best_gap_pct": {k: round(v, 4) for k, v in seen.items()},
        "best_gap_pct_24h": {k: round(max(v), 4) for k, v in hist.items() if v},
        "pool_quote_failures": missing,
        "opps": opps[:5],
        "sec": round(time.time() - t0, 2),
    }

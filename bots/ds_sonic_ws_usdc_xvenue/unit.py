"""ds_sonic_ws_usdc_xvenue（runner の単位）：Sonic の wS/USDC を会場間で比べ、arb の純益を測る（paper）。

まねる相手：notes/earners/sonic-0x63b7028a.md（u_earner_follow: plausible・21 件・+4.83 USD・プラス 71.4%・平均ガス 0.0002 USD）。
この稼ぎ手は Sonic の wS（0x039e2fb6…）と USDC（0x29219dd4…）を、0x5543c617…（swap 0xa026383e）と
0xe4ba0871…（swap 0xc67fe489）の 2 会場で売買している。本人のアドレスで再生はせず（P35）、
同じペアの全会場（dexscreener で列挙）の wS の USD 価格差から、こちらの 50 USD サイズの純益を
実測の手数料（pool の fee()）・ガス（eth_gasPrice）で見積もる。自己完結。
"""
import requests

INTERVAL_SEC = 300
ENABLED = True
RELAY = "http://127.0.0.1:8545/research/sonic"
CALLER = "ds_sonic_ws_usdc_xvenue"
WS = "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38"
USDC = "0x29219dd400f2bf60e5a23d13be72b486d4038894"
EARNER = "0x63b7028a28b04f5aedd1406718880177e695b220"
SIZE_USD = 50.0
GAS_UNITS = 250000
MIN_LIQ_USD = 10000.0
MIN_GAP_PCT = 0.10
SLIPPAGE_PER_LEG = 0.0005
KNOWN_FEES = {100: 0.0001, 500: 0.0005, 2500: 0.0025, 3000: 0.003, 10000: 0.01}
DEFAULT_FEE = 0.003
DEXSCREENER = "https://api.dexscreener.com/latest/dex/tokens/"


def rpc(method, params):
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=20)
    j = r.json()
    if "result" not in j:
        raise RuntimeError(str(j.get("error"))[:120])
    return j["result"]


def pool_fee(pair):
    """v3 の fee()（0xddca3f43）を読む。読めない会場は 0.3% とみなす。"""
    try:
        res = rpc("eth_call", [{"to": pair, "data": "0xddca3f43"}, "latest"])
        v = int(res, 16) if res and res != "0x" else 0
        if v in KNOWN_FEES:
            return KNOWN_FEES[v], v
    except Exception:  # noqa: BLE001
        pass
    return DEFAULT_FEE, None


def fetch_pairs():
    out, seen = [], set()
    for tok in (WS, USDC):
        try:
            r = requests.get(DEXSCREENER + tok, timeout=20).json()
        except Exception:  # noqa: BLE001
            continue
        for p in (r.get("pairs") or []):
            if (p.get("chainId") or "").lower() != "sonic":
                continue
            base = ((p.get("baseToken") or {}).get("address") or "").lower()
            quote = ((p.get("quoteToken") or {}).get("address") or "").lower()
            if not ((base == WS and quote == USDC) or (base == USDC and quote == WS)):
                continue
            addr = (p.get("pairAddress") or "").lower()
            if not addr or addr in seen:
                continue
            try:
                liq = float((p.get("liquidity") or {}).get("usd") or 0)
                price_usd = float(p.get("priceUsd") or 0)
                price_native = float(p.get("priceNative") or 0)
            except (TypeError, ValueError):
                continue
            if liq < MIN_LIQ_USD or price_usd <= 0:
                continue
            if base == WS:
                ws_usd = price_usd
            else:
                if price_native <= 0:
                    continue
                ws_usd = price_usd / price_native
            seen.add(addr)
            out.append({"pair": addr, "dex": p.get("dexId") or "?", "ws_usd": ws_usd, "liq_usd": liq})
    return out


def step(state):
    errors = 0
    block, gwei = None, None
    try:
        block = int(rpc("eth_blockNumber", []), 16)
        gwei = int(rpc("eth_gasPrice", []), 16) / 1e9
    except Exception:  # noqa: BLE001
        errors += 1
    try:
        ps = fetch_pairs()
    except Exception:  # noqa: BLE001
        ps = []
        errors += 1
    for p in ps:
        f, raw = pool_fee(p["pair"])
        p["fee"] = f
        p["fee_raw"] = raw
    ps = [p for p in ps if p["ws_usd"] > 0]
    if len(ps) < 2 or gwei is None:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": errors,
                "pairs": len(ps), "reason": "pools<2 or relay failed", "race": "unknown"}
    ps.sort(key=lambda x: x["ws_usd"])
    buy, sell = ps[0], ps[-1]
    gap_pct = (sell["ws_usd"] - buy["ws_usd"]) / buy["ws_usd"] * 100.0
    s_price = sorted(p["ws_usd"] for p in ps)[len(ps) // 2]
    gas_usd = gwei * 1e-9 * GAS_UNITS * s_price
    gross = SIZE_USD * gap_pct / 100.0
    fees = SIZE_USD * (buy["fee"] + sell["fee"])
    slip = SIZE_USD * SLIPPAGE_PER_LEG * 2.0
    net = gross - fees - slip - gas_usd
    opp = 1 if gap_pct >= MIN_GAP_PCT else 0
    hist = state.setdefault("gap_hist", [])
    hist.append(round(gap_pct, 4))
    del hist[:-576]
    gap_med = sorted(hist)[len(hist) // 2]
    latest = {
        "block": block, "detect_block": block, "winner_block": None, "race": "unknown",
        "gap_pct": round(gap_pct, 4), "gap_pct_median_24h": gap_med,
        "buy": {"dex": buy["dex"], "pair": buy["pair"], "ws_usd": round(buy["ws_usd"], 6),
                "fee_pct": round(buy["fee"] * 100, 4), "fee_raw": buy["fee_raw"], "liq_usd": round(buy["liq_usd"])},
        "sell": {"dex": sell["dex"], "pair": sell["pair"], "ws_usd": round(sell["ws_usd"], 6),
                 "fee_pct": round(sell["fee"] * 100, 4), "fee_raw": sell["fee_raw"], "liq_usd": round(sell["liq_usd"])},
        "size_usd": SIZE_USD, "gross_usd": round(gross, 6), "fees_usd": round(fees, 6),
        "slippage_usd": round(slip, 6), "gas_usd": round(gas_usd, 6), "net_usd": round(net, 6),
        "pools": [{"dex": p["dex"], "pair": p["pair"], "ws_usd": round(p["ws_usd"], 6),
                   "fee_pct": round(p["fee"] * 100, 4), "fee_raw": p["fee_raw"],
                   "liq_usd": round(p["liq_usd"])} for p in ps],
        "earner": EARNER,
    }
    return {"opportunities": opp, "est_net_usd": round(net, 6) if opp else 0.0,
            "positive": 1 if (opp and net > 0) else 0, "errors": errors, "latest": latest}

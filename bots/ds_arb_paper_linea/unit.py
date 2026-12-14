"""ds_arb_paper_linea：Linea の WETH/stable を複数 DEX 間で比べ、手数料・ガスを引いた推定純益を出す（paper）。

まねた相手：notes/earners/linea-0xffffc97b.md の 0xffffc97b34a9bc688bba64a0f56b63494a4e235e
（Linea で同一 tx 内に複数 DEX の swap をまとめ、USDC/USDT の実 Transfer 純増で利益を出している）。
価格は api.dexscreener.com の各プールの実 priceUsd（プールのリザーブから算出）を使い、
2 つの DEX の WETH 価格差からアトミック裁定の機会を推定する。送信・署名はしない。自己完結。
"""
import requests

INTERVAL_SEC = 600
ENABLED = True
RELAY = "http://127.0.0.1:8545/paper/linea"
CALLER = "ds_arb_paper_linea"
DEXSCREENER = "https://api.dexscreener.com/latest/dex/tokens/"
WETH = "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f"
STABLE_SYMBOLS = {"USDC", "USDC.E", "USDT", "USDT.E", "DAI", "USD+"}
TRADE_USD = 0.5          # 1 回の上限（live/limits.yaml の 0.50 ドルに合わせる）
TOTAL_FEE_PCT = 0.5      # 往復の手数料の控えめな見積もり（0.25% x 2）
GAS_USED = 220000        # 2 回の swap + 台帳処理の概算


def _get(url, timeout=20):
    return requests.get(url, headers={"X-QD-Caller": CALLER}, timeout=timeout).json()


def _rpc(method, params):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    return requests.post(RELAY, json=body, headers={"X-QD-Caller": CALLER}, timeout=20).json()


def _is_stable(sym):
    return str(sym).upper().replace(" ", "") in STABLE_SYMBOLS


def _pools():
    """WETH を基準に、Linea の stable ペアを dexId ごとに 1 つ（流動性最大）に絞って返す。"""
    j = _get(DEXSCREENER + WETH)
    pairs = j.get("pairs") or []
    best = {}
    for p in pairs:
        if p.get("chainId") != "linea":
            continue
        base = p.get("baseToken") or {}
        quote = p.get("quoteToken") or {}
        base_is_weth = str(base.get("address", "")).lower() == WETH
        quote_is_weth = str(quote.get("address", "")).lower() == WETH
        try:
            if base_is_weth and _is_stable(quote.get("symbol")):
                price = float(p.get("priceUsd"))          # WETH の USD 価格
            elif quote_is_weth and _is_stable(base.get("symbol")):
                pn = float(p.get("priceNative"))          # base(=stable) を quote(=WETH) 建て
                pu = float(p.get("priceUsd"))             # base(=stable) の USD 価格
                if pn <= 0:
                    continue
                price = pu / pn                           # WETH の USD 価格に直す
            else:
                continue
        except (TypeError, ValueError):
            continue
        if price <= 0:
            continue
        try:
            liq = float((p.get("liquidity") or {}).get("usd") or 0)
        except (TypeError, ValueError):
            liq = 0.0
        dex = p.get("dexId") or "unknown"
        cur = best.get(dex)
        if cur is None or liq > cur["liq"]:
            best[dex] = {"dex": dex, "price_usd": price, "liq": liq,
                         "pair": p.get("pairAddress"), "url": p.get("url")}
    return list(best.values())


def _eth_usd(pools):
    vals = [p["price_usd"] for p in pools if p["price_usd"] > 100]
    if not vals:
        return 3000.0
    return sum(vals) / len(vals)


def step(state):
    errors = 0
    try:
        pools = _pools()
    except Exception:  # noqa: BLE001
        pools = []
        errors += 1

    eth_usd = _eth_usd(pools) if pools else 3000.0

    gas_usd = 0.0009
    try:
        g = _rpc("eth_gasPrice", [])
        gas_wei = int(g["result"], 16)
        gas_usd = gas_wei * GAS_USED / 1e18 * eth_usd
    except Exception:  # noqa: BLE001
        errors += 1

    opps = []
    if len(pools) >= 2:
        prices = sorted(pools, key=lambda x: x["price_usd"])
        lo = prices[0]
        hi = prices[-1]
        gap_pct = (hi["price_usd"] - lo["price_usd"]) / lo["price_usd"] * 100.0
        fees_usd = TRADE_USD * TOTAL_FEE_PCT / 100.0
        gross_usd = TRADE_USD * gap_pct / 100.0
        net_usd = gross_usd - fees_usd - gas_usd
        opps.append({
            "pair": "WETH/stable",
            "buy_dex": lo["dex"], "buy_price": round(lo["price_usd"], 2),
            "sell_dex": hi["dex"], "sell_price": round(hi["price_usd"], 2),
            "gap_pct": round(gap_pct, 4),
            "gross_usd": round(gross_usd, 6),
            "fees_usd": round(fees_usd, 6),
            "gas_usd": round(gas_usd, 6),
            "net_usd": round(net_usd, 6),
        })

    taken = [o for o in opps if o["gap_pct"] > TOTAL_FEE_PCT]
    opportunities = len(taken)
    positive = sum(1 for o in taken if o["net_usd"] > 0)
    est_net = sum(o["net_usd"] for o in taken)

    tail = state.setdefault("tail", [])
    tail.extend(taken)
    state["tail"] = tail[-20:]

    return {
        "errors": errors,
        "pools_seen": len(pools),
        "eth_usd": round(eth_usd, 2),
        "gas_usd_per_arb": round(gas_usd, 6),
        "trade_usd": TRADE_USD,
        "opportunities": opportunities,
        "est_net_usd": round(est_net, 6),
        "positive": positive,
        "opps": opps,
    }

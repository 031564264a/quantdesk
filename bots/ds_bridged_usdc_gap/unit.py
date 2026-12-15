"""ds_bridged_usdc_gap：ブリッジ版（旧版）USDC と正規 USDC の価格差を L2 5 チェーンで測る。

型：bridged-asset-lag（notes/sources/nomipoyo.md、オーナー共有 2026-12-14 19:53）。
1:1 で交換できるはずの旧版 USDC（USDC.e）と正規 USDC が同じチェーンで別々のプールにあり、
値段がずれることがある。安い側で買い、1:1 で戻す（またはプールで反対売りする）想定で、
差額 × 取れる額 − 往復の手数料 − 実測ガス − L1 データ代の見積もり を推定純益にする。
署名・送金・割り込みはしない（paper の測定のみ）。
価格は DexScreener（各トークンのいちばん深いプールの priceUsd / priceNative）、
ガスは中継の eth_gasPrice、ネイティブの USD 価格は DefiLlama の実価格（coins.llama.fi）。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_bridged_usdc_gap"
RELAY_HDR = {"X-QD-Caller": CALLER}
EXT_HDR = {"User-Agent": "quantdesk-ds-bot/1.0"}

FEE_SIDE = 0.0001        # 安定ペアの V3 0.01% ティア相当（片道 1bp）。両側で 2bp
GAS_UNITS = 260000       # swap 2 回（130k × 2）
L1_DATA_FEE_USD = 0.02   # L2 の L1 データ代（実測できないので固定的な控えめの見積もり）
CAP_USD = 500.0          # 1 回に取る上限
LIQ_FRACTION = 0.002     # 浅い方のプールの 0.2% まで（価格影響を抑える）
MIN_USD = 10.0           # これ未満の額は取らない
MIN_POOL_LIQ = 5000.0    # これ未満の薄いプールの価格は使わない
OPP_BPS = 1.0            # 機会として数える最小のずれ（bps）
BUDGET_SEC = 45.0        # step の残り時間で打ち切る

# 1:1 のはずの USDC（legacy = ブリッジ版 / canonical = 正規）。アドレスは各チェーンの公式発表。
MARKETS = [
    {"chain": "arbitrum", "dex_chain": "arbitrum", "native_ids": ["coingecko:ethereum"],
     "legacy": "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8",
     "canonical": "0xaf88d065e77c8cc2239327c5edb3a432268e5831"},
    {"chain": "optimism", "dex_chain": "optimism", "native_ids": ["coingecko:ethereum"],
     "legacy": "0x7f5c764cbc14f9669b88837ca1490cca17c31607",
     "canonical": "0x0b2c639c533813f4aa9d7837caf62653d097ff85"},
    {"chain": "polygon", "dex_chain": "polygon",
     "native_ids": ["coingecko:polygon-ecosystem-token", "coingecko:matic-network"],
     "legacy": "0x2791bca1f2de4661ed88a30c99a7a9449aa84174",
     "canonical": "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359"},
    {"chain": "base", "dex_chain": "base", "native_ids": ["coingecko:ethereum"],
     "legacy": "0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca",
     "canonical": "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"},
    {"chain": "avalanche", "dex_chain": "avalanche", "native_ids": ["coingecko:avalanche-2"],
     "legacy": "0xa7d7079b0fead91f3e65f86e8915cb59c1a4c664",
     "canonical": "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e"},
]


def _relay(chain, method, params, timeout=10):
    r = requests.post(f"{RELAY}/paper/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=RELAY_HDR, timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and "error" in j:
        raise RuntimeError(str(j["error"])[:100])
    return j["result"]


def _native_prices(ids):
    r = requests.get("https://coins.llama.fi/prices/current/" + ",".join(ids),
                     headers=EXT_HDR, timeout=12)
    coins = ((r.json() or {}).get("coins")) or {}
    out = {}
    for k, v in coins.items():
        try:
            p = float((v or {}).get("price"))
        except (TypeError, ValueError):
            continue
        if p > 0:
            out[str(k).lower()] = p
    return out


def _token_prices(dex_chain, legacy, canonical):
    """2 トークンそれぞれの、いちばん深いプールからの USD 価格と、直接ペアの有無を返す。"""
    url = "https://api.dexscreener.com/latest/dex/tokens/%s,%s" % (legacy, canonical)
    r = requests.get(url, headers=EXT_HDR, timeout=12)
    pairs = ((r.json() or {}).get("pairs")) or []
    want = {legacy, canonical}
    best, direct = {}, None
    for p in pairs:
        if str(p.get("chainId", "")).lower() != dex_chain.lower():
            continue
        base = str((p.get("baseToken") or {}).get("address", "")).lower()
        quote = str((p.get("quoteToken") or {}).get("address", "")).lower()
        try:
            price = float(p.get("priceUsd"))
            liq = float((p.get("liquidity") or {}).get("usd") or 0)
        except (TypeError, ValueError):
            continue
        if price <= 0 or liq < MIN_POOL_LIQ:
            continue
        try:
            pn = float(p.get("priceNative"))
        except (TypeError, ValueError):
            pn = None
        for a in (base, quote):
            if a not in want:
                continue
            usd = None
            if a == base:
                usd = price
            elif pn and pn > 0:
                usd = price / pn  # priceNative = base 1 個あたりの quote 量
            if not usd or usd <= 0:
                continue
            cur = best.get(a)
            if cur is None or liq > cur["liquidity_usd"]:
                best[a] = {"usd": usd, "liquidity_usd": liq,
                           "dex": p.get("dexId"), "pair": p.get("pairAddress")}
        if {base, quote} == want:
            if direct is None or liq > direct["liquidity_usd"]:
                direct = {"liquidity_usd": liq, "pair": p.get("pairAddress"),
                          "dex": p.get("dexId"), "base": base}
    return best, direct


def step(state):
    t0 = time.monotonic()
    errors = 0
    opportunities = 0
    positive = 0
    evaluated = 0
    est_net_usd = 0.0
    rows = []

    ids = sorted({i for m in MARKETS for i in m["native_ids"]})
    try:
        nprices = _native_prices(ids)
    except Exception:  # noqa: BLE001
        nprices = {}
        errors += 1

    for m in MARKETS:
        if time.monotonic() - t0 > BUDGET_SEC:
            errors += 1
            rows.append({"chain": m["chain"], "error": "budget"})
            continue
        row = {"chain": m["chain"]}
        try:
            gas_price_wei = int(_relay(m["chain"], "eth_gasPrice", []), 16)
        except Exception:  # noqa: BLE001
            errors += 1
            row["error"] = "gas_price"
            rows.append(row)
            continue
        native_usd = None
        for i in m["native_ids"]:
            if nprices.get(i.lower()):
                native_usd = nprices[i.lower()]
                break
        if not native_usd:
            errors += 1
            row["error"] = "native_price"
            rows.append(row)
            continue
        try:
            best, direct = _token_prices(m["dex_chain"], m["legacy"], m["canonical"])
        except Exception:  # noqa: BLE001
            errors += 1
            row["error"] = "dex_prices"
            rows.append(row)
            continue
        lg, cn = best.get(m["legacy"]), best.get(m["canonical"])
        if not lg or not cn:
            errors += 1
            row["error"] = "no_pool"
            rows.append(row)
            continue

        gas_usd = gas_price_wei * GAS_UNITS / 1e18 * native_usd
        gap = lg["usd"] / cn["usd"] - 1.0
        pool_liq = min(lg["liquidity_usd"], cn["liquidity_usd"])
        size = min(CAP_USD, pool_liq * LIQ_FRACTION)
        fees_usd = FEE_SIDE * 2 * size
        gross_usd = abs(gap) * size
        net_usd = gross_usd - fees_usd - gas_usd - L1_DATA_FEE_USD
        row.update({
            "legacy_usd": round(lg["usd"], 6), "canonical_usd": round(cn["usd"], 6),
            "gap_bps": round(gap * 1e4, 3), "pool_liquidity_usd": round(pool_liq, 1),
            "size_usd": round(size, 2), "gross_usd": round(gross_usd, 5),
            "fees_usd": round(fees_usd, 5), "gas_usd": round(gas_usd, 5),
            "net_usd": round(net_usd, 5),
            "cheap": "legacy" if gap < 0 else "canonical",
            "dex_legacy": lg.get("dex"), "dex_canonical": cn.get("dex"),
            "direct_pool": bool(direct),
            "direct_pool_liquidity_usd": round(direct["liquidity_usd"], 1) if direct else 0.0,
        })
        if size >= MIN_USD:
            evaluated += 1
            if abs(gap) * 1e4 >= OPP_BPS:
                opportunities += 1
            if net_usd > 0:
                positive += 1
                est_net_usd += net_usd
                row["take"] = True
        rows.append(row)

    hist = state.setdefault("gap_bps", {})
    for r in rows:
        if "gap_bps" in r:
            hist[r["chain"]] = (hist.get(r["chain"], []) + [r["gap_bps"]])[-96:]

    gaps = [abs(r["gap_bps"]) for r in rows if "gap_bps" in r]
    return {
        "errors": errors,
        "opportunities": opportunities,
        "est_net_usd": round(est_net_usd, 6),
        "positive": positive,
        "evaluated": evaluated,
        "best_gap_bps": max(gaps) if gaps else None,
        "rows": rows,
        "note": "est_net = |gap|×size − 2bp 手数料 − 実測ガス − L1 データ代 0.02 USD。"
                "size は浅い方のプールの 0.2%（上限 500 USD）。取引は送らない。"
                "opportunities は |gap| 1bp 以上の回数、positive は net>0 の回数。",
    }

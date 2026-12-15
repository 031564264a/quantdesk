"""ds_xvenue_dex_dex_bsc: BSC の DEX 同士で同じトークンの価格が割れているかを見る（cross-venue-split 型）。

- 価格・流動性は api.dexscreener.com（許可された API）の実値。
- ガス価格は中継 http://127.0.0.1:8545/paper/bsc の eth_gasPrice、BNB のドル価格は同じ API の WBNB/ステーブル ペアの中央値。
- 推定純益 = サイズ × 割れ率 − 往復の LP 手数料（30bps×2）− 実測ガス（2 スワップ 18 万ガス）。
取引の送信・署名・鍵・ファイル操作はしない。自己完結。
"""
import statistics
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
CALLER = "ds_xvenue_dex_dex_bsc"
RELAY = "http://127.0.0.1:8545"
CHAIN = "bsc"
DEX_API = "https://api.dexscreener.com/latest/dex/tokens/"

TOKENS = {
    "WBNB": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c",
    "CAKE": "0x0e09fabb73bd3ade0a17ecc321fd13a19e81ce82",
    "ETH": "0x2170ed0880ac9a755fd29b2688956bd959f933f8",
    "BTCB": "0x7130d2a12b9bcbfae4f2634d864a1ee1ce3ead9c",
    "XRP": "0x1d2f0da169ceb9fc7b3144628fbad6d799b16082",
    "ADA": "0x3ee2200efb3400fabb9aacf31297cbdd1d435d47",
}
TOKENS_LOWER = {v.lower(): k for k, v in TOKENS.items()}
STABLES = {
    "0x55d398326f99059ff775485246999027b3197955",  # USDT
    "0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d",  # USDC
    "0xe9e7cea3dedca5984780bafc599bd69add087d56",  # BUSD
    "0x1af3f329e8be154074d8769d1ffa4ee058b1dbc3",  # DAI
}
FEE_LEG = 0.003          # 片道の LP 手数料の控えめな見積もり（30bps）
GAS_UNITS = 180000       # 2 回のスワップの合計ガス
SIZE_CAP_USD = 100.0     # 1 回の想定サイズの上限（少額で試す前提）
LIQ_MIN_USD = 50000.0    # 流動性が薄すぎるペアは除く


def _rpc(method, params):
    j = requests.post(
        f"{RELAY}/paper/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER, "Content-Type": "application/json"},
        timeout=20,
    ).json()
    return j["result"]


def _get(url, timeout=15):
    r = requests.get(url, timeout=timeout, headers={"User-Agent": "quantdesk-paper/1.0"})
    r.raise_for_status()
    return r.json()


def step(state):
    errors = 0
    block = None
    gwei_price = 0
    try:
        block = int(_rpc("eth_blockNumber", []), 16)
        gwei_price = int(_rpc("eth_gasPrice", []), 16)
    except Exception:  # noqa: BLE001
        errors += 1

    pairs = []
    try:
        j = _get(DEX_API + ",".join(TOKENS.values()))
        pairs = j.get("pairs") or []
    except Exception:  # noqa: BLE001
        errors += 1

    if not pairs:
        return {
            "opportunities": 0,
            "est_net_usd": 0.0,
            "positive": 0,
            "errors": errors + (0 if errors else 1),
            "block": block,
            "pairs_seen": 0,
            "since": int(time.time()),
        }

    # BNB のドル価格（ガス代のドル換算に使う）
    wbnb = TOKENS["WBNB"]
    bnb_px = []
    for p in pairs:
        try:
            if str(p.get("chainId", "")).lower() != CHAIN:
                continue
            b = p["baseToken"]["address"].lower()
            q = p["quoteToken"]["address"].lower()
            if b == wbnb and q in STABLES and p.get("priceUsd"):
                bnb_px.append(float(p["priceUsd"]))
        except Exception:  # noqa: BLE001
            continue
    native_usd = statistics.median(bnb_px) if bnb_px else 0.0
    gas_usd = GAS_UNITS * gwei_price / 1e18 * native_usd

    # トークン × DEX ごとに、いちばん流動性の大きいステーブル建てペアの価格を採用
    best = {}
    for p in pairs:
        try:
            if str(p.get("chainId", "")).lower() != CHAIN:
                continue
            base = p["baseToken"]["address"].lower()
            quote = p["quoteToken"]["address"].lower()
            if base not in TOKENS_LOWER or quote not in STABLES:
                continue
            price = float(p["priceUsd"])
            liq = float((p.get("liquidity") or {}).get("usd") or 0)
            if price <= 0 or liq < LIQ_MIN_USD:
                continue
            dex = str(p.get("dexId") or "")
            if not dex:
                continue
            key = (base, dex)
            if key not in best or liq > best[key][1]:
                best[key] = (price, liq, p.get("pairAddress"))
        except Exception:  # noqa: BLE001
            continue

    by_token = {}
    for (base, dex), v in best.items():
        by_token.setdefault(base, []).append((dex, v[0], v[1], v[2]))

    opportunities = 0
    positive = 0
    total_net = 0.0
    rows = []
    for base, items in by_token.items():
        if len(items) < 2:
            continue
        items.sort(key=lambda x: x[1])
        lo = items[0]
        hi = items[-1]
        if lo[1] <= 0 or hi[1] <= lo[1]:
            continue
        gap = (hi[1] - lo[1]) / lo[1]
        if gap <= 2 * FEE_LEG:  # 往復の手数料に届かない
            continue
        opportunities += 1
        size = min(SIZE_CAP_USD, 0.005 * min(lo[2], hi[2]))
        net = size * gap - 2 * FEE_LEG * size - gas_usd
        total_net += net
        if net > 0:
            positive += 1
        rows.append({
            "token": TOKENS_LOWER.get(base, base),
            "token_address": base,
            "dex_lo": lo[0], "dex_hi": hi[0],
            "price_lo_usd": round(lo[1], 8), "price_hi_usd": round(hi[1], 8),
            "gap_bps": round(gap * 10000, 1),
            "size_usd": round(size, 2),
            "gas_usd": round(gas_usd, 5),
            "net_usd": round(net, 4),
            "pair_lo": lo[3], "pair_hi": hi[3],
        })
    rows.sort(key=lambda r: r["net_usd"], reverse=True)

    hist = state.setdefault("hist", [])
    hist.append([block, opportunities, round(total_net, 4)])
    del hist[:-96]

    return {
        "opportunities": opportunities,
        "est_net_usd": round(total_net, 4),
        "positive": positive,
        "errors": errors,
        "block": block,
        "gas_gwei": round(gwei_price / 1e9, 3) if gwei_price else None,
        "gas_usd_two_swaps": round(gas_usd, 5),
        "native_usd": round(native_usd, 2),
        "tokens_seen": len(by_token),
        "pairs_seen": len(pairs),
        "gaps": rows[:10],
        "since": int(time.time()),
    }

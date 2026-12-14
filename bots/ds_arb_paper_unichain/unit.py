"""ds_arb_paper_unichain（runner の単位）：Unichain の DEX 間アービトラージを実価格で paper 評価する。

まねた相手：notes/earners/unichain-0x962e81ef.md（0x962e81ef457246d1d1bdc9460f6aca64443942a4、
multi-hop DEX swap を 24h に 4 回、推定 268.2 USD、平均ガス 0.002 USD。scout の自動記録で未確認）。
同じ通貨ペアの別プールの実価格（GeckoTerminal 公開 API）を突き合わせ、1 回 0.50 ドル（live/limits.yaml の
上限）で往復したときの純益を、実測ガス（中継 eth_gasPrice）と往復 2 回分の手数料で引いて出す。
送信・署名・鍵・ファイル操作・OS 操作はしない。自己完結。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "unichain"
CALLER = "ds_arb_paper_unichain"
GT = "https://api.geckoterminal.com/api/v2"
GT_HEADERS = {"Accept": "application/json;version=20230302", "User-Agent": CALLER}

TRADE_USD = 0.50          # live/limits.yaml の 1 回上限（本番は 0.50 ドル）
FEE_PER_SWAP = 0.0035     # 買い・売り各 1 回の DEX 手数料（V2 0.30% を上限側で見る）
GAS_UNITS = 260000        # 2 回 swap の実測目安
MIN_RESERVE_USD = 5000.0
MIN_VOL24_USD = 5000.0
MIN_GAP_PCT = 0.25        # これ未満の差は「機会」に数えない
MAX_PAGES = 2


def rpc(method, params):
    """中継（paper レーン）経由の読み取りだけ。"""
    r = requests.post(f"{RELAY}/paper/{CHAIN}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=20)
    j = r.json()
    if not isinstance(j, dict) or "result" not in j:
        raise RuntimeError(str(j)[:160])
    return j["result"]


def eth_usd():
    try:
        j = requests.get("https://coins.llama.fi/prices/current/coingecko:ethereum", timeout=20).json()
        return float(j["coins"]["coingecko:ethereum"]["price"])
    except Exception:  # noqa: BLE001
        return 0.0


def fetch_pools():
    out = []
    for page in range(1, MAX_PAGES + 1):
        j = requests.get(f"{GT}/networks/{CHAIN}/pools",
                         params={"page": page, "sort": "h24_volume_usd_desc"},
                         headers=GT_HEADERS, timeout=25).json()
        data = (j or {}).get("data") or []
        if not data:
            break
        out.extend(data)
    return out


def parse_pool(p):
    a = p.get("attributes") or {}
    rel = p.get("relationships") or {}
    base = (((rel.get("base_token") or {}).get("data")) or {}).get("id") or ""
    quote = (((rel.get("quote_token") or {}).get("data")) or {}).get("id") or ""
    dex = (((rel.get("dex") or {}).get("data")) or {}).get("id") or ""
    try:
        pb = float(a.get("base_token_price_usd"))
        pq = float(a.get("quote_token_price_usd"))
        res = float(a.get("reserve_in_usd") or 0.0)
        vol = float(((a.get("volume_usd") or {}).get("h24")) or 0.0)
    except (TypeError, ValueError):
        return None
    if not base or not quote or base == quote or pb <= 0 or pq <= 0:
        return None
    return {"addr": a.get("address") or "", "name": a.get("name") or "", "dex": dex,
            "base": base, "quote": quote, "pb": pb, "pq": pq, "res": res, "vol": vol}


def step(state):
    t0 = time.time()
    errors, err_detail = 0, []

    # 1) ガス代（中継の実測）と ETH 実価格
    gp = None
    try:
        gp = int(rpc("eth_gasPrice", []), 16) / 1e9
    except Exception as e:  # noqa: BLE001
        errors += 1
        err_detail.append("gasPrice:" + str(e)[:120])

    ethp = eth_usd()
    if gp is None:
        gas_usd = 0.005                    # Unichain の実測中央値で仮置き
    elif ethp > 0:
        gas_usd = gp * 1e-9 * GAS_UNITS * ethp
    else:
        gas_usd = gp * 1e-9 * GAS_UNITS * 3000.0
        err_detail.append("eth_usd:0 (3000 で仮置き)")

    # 2) プールの実価格（GeckoTerminal 公開 API）
    raw = []
    try:
        raw = fetch_pools()
    except Exception as e:  # noqa: BLE001
        errors += 1
        err_detail.append("geckoterminal:" + str(e)[:120])

    pools = []
    for p in raw:
        d = parse_pool(p)
        if d is not None:
            pools.append(d)
    if not pools:
        errors += 1
        err_detail.append("no pools")

    # 3) 同じ通貨ペアごとに「lo を hi で買う価格」へ揃えて突き合わせる
    groups = {}
    for d in pools:
        if d["res"] < MIN_RESERVE_USD or d["vol"] < MIN_VOL24_USD:
            continue
        lo, hi = sorted([d["base"], d["quote"]])
        px = d["pb"] / d["pq"] if d["base"] == lo else d["pq"] / d["pb"]
        if px <= 0:
            continue
        groups.setdefault((lo, hi), []).append({"pool": d, "px": px})

    opps, gaps = [], []
    for (lo, hi), g in groups.items():
        if len(g) < 2:
            continue
        g2 = sorted(g, key=lambda x: x["px"])
        b, s = g2[0], g2[-1]
        if b["pool"]["addr"] == s["pool"]["addr"] or b["px"] <= 0:
            continue
        gap = s["px"] / b["px"] - 1.0
        gaps.append(gap)
        if gap * 100.0 < MIN_GAP_PCT:
            continue
        gross = TRADE_USD * gap
        fees = TRADE_USD * 2 * FEE_PER_SWAP
        net = gross - fees - gas_usd
        opps.append({"pair": b["pool"]["name"] + " | " + s["pool"]["name"],
                     "token_lo": lo, "token_hi": hi,
                     "buy_pool": b["pool"]["addr"], "buy_dex": b["pool"]["dex"],
                     "sell_pool": s["pool"]["addr"], "sell_dex": s["pool"]["dex"],
                     "gap_pct": round(gap * 100, 4),
                     "gross_usd": round(gross, 6), "fees_usd": round(fees, 6),
                     "gas_usd": round(gas_usd, 6), "net_usd": round(net, 6),
                     "reserve_usd": round(min(b["pool"]["res"], s["pool"]["res"]), 2)})

    opps.sort(key=lambda o: -o["net_usd"])
    positive = [o for o in opps if o["net_usd"] > 0]
    total = sum(o["net_usd"] for o in positive)

    hist = state.setdefault("gap_hist", [])
    hist.append(round(max(gaps) * 100, 4) if gaps else 0.0)
    del hist[:-96]

    return {"errors": errors,
            "error_detail": err_detail[:5],
            "opportunities": len(opps),
            "est_net_usd": round(total, 6),
            "positive": len(positive),
            "opps": opps[:10],
            "chain": CHAIN,
            "pools_seen": len(pools),
            "pairs": len(groups),
            "gap_max_pct": round(max(gaps) * 100, 4) if gaps else 0.0,
            "gap_max_pct_median_24h": sorted(hist)[len(hist) // 2] if hist else 0.0,
            "gas_usd_per_arb": round(gas_usd, 6),
            "gas_gwei": round(gp, 4) if gp is not None else None,
            "eth_usd": round(ethp, 2),
            "trade_usd": TRADE_USD,
            "sec": round(time.time() - t0, 2)}

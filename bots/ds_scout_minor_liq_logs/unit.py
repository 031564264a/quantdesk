"""ds_scout_minor_liq_logs（runner の単位）：マイナーなチェーンで Aave v2/v3 系の
LiquidationCall を拾い、清算者ごとに回数・推定純益・平均ガス代を集計する scout。

型：liquidation-leftovers（notes/sources/nomipoyo.md、2026-12-15 20:00 まで試験中）。
- 読むもの：research レーンの中継で、8 チェーンの LiquidationCall ログ（topic0 固定）と、
  その tx の receipt（実測ガス）と、DefiLlama の実価格（coins.llama.fi）。
- 推定純益＝担保受取量×実価格 − 債務返済量×実価格 − 実測ガス（USD）。
  スワップの価格影響・フラッシュローン手数料は含まない（上振れ側の推定）。
- 24 時間換算はしない（短い窓の倍率で数字が膨らむのを避ける）。実測の回数と利益をそのまま返す。
署名・送信・ファイル操作はしない。自己完結（他の bot や quantdesk を import しない）。
"""
import json
import time

import requests

INTERVAL_SEC = 1200
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_minor_liq_logs"
HEADERS = {"X-QD-Caller": CALLER, "Content-Type": "application/json"}

# Aave v2/v3 系 LiquidationCall(address indexed collateralAsset, address indexed debtAsset,
#   address indexed user, uint256 debtToCover, uint256 liquidatedCollateralAmount,
#   address liquidator, bool receiveAToken)
LIQ_TOPIC = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"

# 巡回するチェーンと、ガス代を USD にするネイティブ（ラップ）トークン。
CHAINS = [
    {"chain": "scroll", "native": "0x5300000000000000000000000000000000000006"},
    {"chain": "linea", "native": "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f"},
    {"chain": "celo", "native": "0x471ece3750da237f93b8e339c536989b8978a438"},
    {"chain": "soneium", "native": "0x4200000000000000000000000000000000000006"},
    {"chain": "ink", "native": "0x4200000000000000000000000000000000000006"},
    {"chain": "unichain", "native": "0x4200000000000000000000000000000000000006"},
    {"chain": "metis", "native": "0xdeaddeaddeaddeaddeaddeaddeaddeaddead0000"},
    {"chain": "fantom", "native": "0x21be370d5312f44cb42ce377bc9b8a0cef1a4c83"},
]

MAX_CHUNKS = 10
MAX_CHUNK_BLOCKS = 2000
WINDOW_SEC = 21600
MAX_LOGS = 40
TIME_BUDGET = 45.0


def _hexint(x, default=None):
    try:
        if isinstance(x, str):
            return int(x, 16) if x else default
        return int(x)
    except Exception:
        return default


def rpc(chain, method, params, timeout=8):
    r = requests.post(
        "%s/research/%s" % (RELAY, chain),
        headers=HEADERS,
        data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}),
        timeout=timeout,
    )
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    if not isinstance(j, dict) or "result" not in j:
        raise RuntimeError("bad response")
    return j["result"]


def avg_block_sec(chain, latest):
    try:
        back = 500 if latest > 500 else latest
        if back <= 0:
            return 12.0
        b1 = rpc(chain, "eth_getBlockByNumber", [hex(latest), False])
        b0 = rpc(chain, "eth_getBlockByNumber", [hex(latest - back), False])
        t1 = _hexint((b1 or {}).get("timestamp"))
        t0 = _hexint((b0 or {}).get("timestamp"))
        if t1 and t0 and t1 > t0:
            v = (t1 - t0) / float(back)
            if 0.05 <= v <= 120.0:
                return v
    except Exception:
        pass
    return 12.0


def llama_prices(chain, addrs):
    keys = sorted({"%s:%s" % (chain, a.lower()) for a in addrs if a})
    out = {}
    if not keys:
        return out
    try:
        r = requests.get("https://coins.llama.fi/prices/current/" + ",".join(keys), timeout=15)
        j = r.json()
        for k, v in (j.get("coins") or {}).items():
            p = (v or {}).get("price")
            if isinstance(p, (int, float)) and p > 0:
                out[str(k).split(":", 1)[1].lower()] = float(p)
    except Exception:
        pass
    return out


def token_decimals(chain, token, cache):
    key = "%s:%s" % (chain, token.lower())
    if key in cache:
        try:
            return int(cache[key])
        except Exception:
            return None
    try:
        res = rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=8)
        if isinstance(res, str) and res not in ("0x", ""):
            d = int(res, 16)
            if 0 <= d <= 36:
                cache[key] = d
                return d
    except Exception:
        pass
    return None


def step(state):
    t0 = time.time()
    errors = 0
    idx = int(state.get("idx", 0) or 0)
    c = CHAINS[idx % len(CHAINS)]
    state["idx"] = idx + 1
    chain = c["chain"]
    native = c["native"].lower()

    dec_cache = state.setdefault("dec", {})
    seen = state.setdefault("seen", {})
    last_blocks = state.setdefault("last_block", {})

    try:
        latest = _hexint(rpc(chain, "eth_blockNumber", []))
        if latest is None:
            raise RuntimeError("blockNumber")
    except Exception:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "chain": chain, "stage": "eth_blockNumber"}

    avg = avg_block_sec(chain, latest)
    span = int(WINDOW_SEC / max(avg, 0.05))
    span = max(300, min(span, MAX_CHUNKS * MAX_CHUNK_BLOCKS))
    floor = max(0, latest - span + 1)
    prev = int(last_blocks.get(chain, 0) or 0)
    start = max(floor, prev + 1) if prev else floor
    if start > latest:
        return {"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "chain": chain, "latest_block": latest, "scanned_blocks": 0}

    remaining = latest - start + 1
    chunk = min(MAX_CHUNK_BLOCKS, max(100, (remaining + MAX_CHUNKS - 1) // MAX_CHUNKS))
    if chunk > remaining:
        chunk = remaining

    logs = []
    scanned_to = start - 1
    b = start
    n = 0
    while b <= latest and n < MAX_CHUNKS:
        if time.time() - t0 > 30.0:
            break
        e = min(latest, b + chunk - 1)
        try:
            res = rpc(chain, "eth_getLogs",
                      [{"fromBlock": hex(b), "toBlock": hex(e), "topics": [LIQ_TOPIC]}], timeout=8)
            if not isinstance(res, list):
                raise RuntimeError("logs not list")
            logs.extend(res)
            scanned_to = e
        except Exception:
            errors += 1
            if e - b >= 200 and time.time() - t0 < 35.0:
                mid = (b + e) // 2
                for bb, ee in ((b, mid), (mid + 1, e)):
                    if time.time() - t0 > 35.0:
                        break
                    try:
                        res2 = rpc(chain, "eth_getLogs",
                                   [{"fromBlock": hex(bb), "toBlock": hex(ee), "topics": [LIQ_TOPIC]}],
                                   timeout=8)
                        if isinstance(res2, list):
                            logs.extend(res2)
                            scanned_to = ee
                    except Exception:
                        errors += 1
        b = e + 1
        n += 1

    if scanned_to >= start:
        last_blocks[chain] = scanned_to

    records = []
    bad_logs = 0
    for lg in logs:
        try:
            topics = lg.get("topics") or []
            data = (lg.get("data") or "").lower()
            tx = (lg.get("transactionHash") or "").lower()
            if len(topics) < 4 or not tx or not data.startswith("0x"):
                bad_logs += 1
                continue
            hx = data[2:]
            if len(hx) < 256:
                bad_logs += 1
                continue
            if tx in seen:
                continue
            coll_asset = "0x" + topics[1][-40:].lower()
            debt_asset = "0x" + topics[2][-40:].lower()
            debt_amt = int(hx[0:64], 16)
            coll_amt = int(hx[64:128], 16)
            liquidator = "0x" + hx[152:192].lower()
            records.append({
                "tx": tx,
                "block": _hexint(lg.get("blockNumber"), 0),
                "liquidator": liquidator,
                "coll_asset": coll_asset,
                "debt_asset": debt_asset,
                "coll_amt": coll_amt,
                "debt_amt": debt_amt,
            })
        except Exception:
            bad_logs += 1

    if len(seen) > 4000:
        for k in list(seen.keys())[: len(seen) - 2000]:
            seen.pop(k, None)
    if len(dec_cache) > 2000:
        for k in list(dec_cache.keys())[: len(dec_cache) - 1000]:
            dec_cache.pop(k, None)

    prices = {}
    if records:
        assets = {native}
        for r in records:
            assets.add(r["coll_asset"])
            assets.add(r["debt_asset"])
        prices = llama_prices(chain, assets)
    native_price = prices.get(native)

    tx_count = {}
    for r in records:
        tx_count[r["tx"]] = tx_count.get(r["tx"], 0) + 1

    tx_gas = {}
    earners = {}
    priced_logs = 0
    unpriced = 0
    skipped = 0
    gas_unpriced = 0

    for r in records:
        if time.time() - t0 > TIME_BUDGET or (priced_logs + unpriced) >= MAX_LOGS:
            skipped += 1
            continue
        seen[r["tx"]] = 1
        pc = prices.get(r["coll_asset"])
        pd = prices.get(r["debt_asset"])
        dc = token_decimals(chain, r["coll_asset"], dec_cache)
        dd = token_decimals(chain, r["debt_asset"], dec_cache)
        if pc is None or pd is None or dc is None or dd is None:
            unpriced += 1
            continue
        gross = r["coll_amt"] / (10.0 ** dc) * pc - r["debt_amt"] / (10.0 ** dd) * pd
        tx = r["tx"]
        if tx not in tx_gas:
            g_usd = 0.0
            try:
                rc = rpc(chain, "eth_getTransactionReceipt", [tx], timeout=8)
                if isinstance(rc, dict):
                    gu = _hexint(rc.get("gasUsed"), 0) or 0
                    egp = _hexint(rc.get("effectiveGasPrice"), 0) or 0
                    if gu and egp:
                        if native_price:
                            g_usd = gu * egp / 1e18 * native_price
                        else:
                            gas_unpriced += 1
            except Exception:
                errors += 1
            tx_gas[tx] = g_usd
        gas_usd = tx_gas[tx] / max(1, tx_count.get(tx, 1))
        net = gross - gas_usd
        priced_logs += 1
        k = r["liquidator"]
        e = earners.setdefault(k, {"count": 0, "net": 0.0, "gas": 0.0, "txs": []})
        e["count"] += 1
        e["net"] += net
        e["gas"] += gas_usd
        if len(e["txs"]) < 5 and tx not in e["txs"]:
            e["txs"].append(tx)

    scanned_blocks = max(0, scanned_to - start + 1)
    positive_items = [(a, v) for a, v in earners.items() if v["net"] > 0]
    positive_items.sort(key=lambda kv: kv[1]["net"], reverse=True)
    dropped_nonpositive = sum(1 for a, v in earners.items() if v["net"] <= 0)

    out = []
    for addr, v in positive_items[:10]:
        out.append({
            "chain": chain,
            "address": addr,
            "contract": addr,
            "method": ("Aave v2/v3 系 LiquidationCall(topic0 %s) の清算者。"
                       "利益＝担保受取量×DefiLlama実価格−債務返済量×同実価格−実測ガス。"
                       "実測 %d 件・窓 %d ブロック・24時間換算なし" % (LIQ_TOPIC[:10], v["count"], scanned_blocks)),
            "count_24h": v["count"],
            "est_profit_usd_24h": round(v["net"], 4),
            "gas_usd_avg": round(v["gas"] / v["count"], 6) if v["count"] else 0.0,
            "speed_race": "unknown",
            "evidence_tx": v["txs"],
            "count_window": v["count"],
            "profit_window_usd": round(v["net"], 4),
            "window_blocks": scanned_blocks,
        })

    total = round(sum(x["est_profit_usd_24h"] for x in out), 4)
    return {
        "errors": errors,
        "opportunities": len(out),
        "est_net_usd": total,
        "positive": len(out),
        "chain": chain,
        "latest_block": latest,
        "block_from": start,
        "block_to": scanned_to if scanned_to >= start else None,
        "scanned_blocks": scanned_blocks,
        "avg_block_sec": round(avg, 3),
        "logs_found": len(logs),
        "logs_new": len(records),
        "bad_logs": bad_logs,
        "priced_logs": priced_logs,
        "unpriced_logs": unpriced,
        "skipped_logs": skipped,
        "dropped_nonpositive": dropped_nonpositive,
        "gas_unpriced_txs": gas_unpriced,
        "native_price_usd": native_price,
        "earners": out,
    }

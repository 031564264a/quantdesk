"""ds_scout_crash_liq_leftovers（scout）：マイナー L2 の清算ログを過去ウィンドウから拾い、
清算者ごとの件数・取り分・推定利益を集計する。

型：liquidation-leftovers（notes/sources/nomipoyo.md）。急落時に大手が取りこぼす
マイナーなレンディング市場を、チェーンごとの窓を少しずつさかのぼって探す。
自己完結。署名・送金はしない。中継の research レーンのみ読む。
"""
import time

import requests
from eth_abi import decode

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_crash_liq_leftovers"

# Aave v3 系 LiquidationCall(address indexed collateral, address indexed debt, address indexed user,
#   uint256 debtToCover, uint256 liquidatedCollateralAmount, address liquidator, bool receiveAToken)
LIQ_TOPIC = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"

# 既存 scout（ds_scout_liq_* / ds_scout_l2_liq_*）と重ならないマイナー L2
CHAINS = ["katana", "unichain", "worldchain", "ink", "soneium", "linea", "scroll", "zksync", "sonic", "celo"]
WINDOW = 1500
MAX_PRICE_TOKENS = 30
PRICE_TTL = 600
CURSOR_MAX_AGE = 400000

NATIVE_CG = {
    "katana": "ethereum", "unichain": "ethereum", "worldchain": "ethereum", "ink": "ethereum",
    "soneium": "ethereum", "linea": "ethereum", "scroll": "ethereum", "zksync": "ethereum",
    "sonic": "sonic-3", "celo": "celo",
}


def _rpc(chain, method, params, timeout=25):
    r = requests.post(
        f"{RELAY}/research/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def _chains_to_scan(state):
    now = int(time.time())
    c = state.get("chains_avail")
    avail = set()
    if c and now - int(c.get("ts", 0)) < 3600 and c.get("list"):
        avail = set(c.get("list"))
    else:
        try:
            j = requests.get(RELAY + "/", headers={"X-QD-Caller": CALLER}, timeout=10).json()
            avail = set(str(x).lower() for x in (j.get("chains") or []))
            if avail:
                state["chains_avail"] = {"ts": now, "list": sorted(avail)}
        except Exception:
            avail = set()
    if not avail:
        return list(CHAINS)
    chosen = [c for c in CHAINS if c in avail]
    return chosen if chosen else list(CHAINS)


def _decode_log(log):
    try:
        topics = log["topics"]
        coll = ("0x" + topics[1][-40:]).lower()
        debt = ("0x" + topics[2][-40:]).lower()
        data = bytes.fromhex(log["data"][2:])
        debt_amt, coll_amt, liquidator, _recv = decode(
            ["uint256", "uint256", "address", "bool"], data
        )
        return coll, debt, int(debt_amt), int(coll_amt), liquidator.lower()
    except Exception:
        return None


def _llama_prices(keys):
    out = {}
    if not keys:
        return out
    try:
        r = requests.get(
            "https://coins.llama.fi/prices/current/" + ",".join(keys),
            headers={"X-QD-Caller": CALLER},
            timeout=20,
        )
        j = r.json()
        for k, v in (j.get("coins") or {}).items():
            p = v.get("price")
            if p:
                out[k.lower()] = float(p)
    except Exception:
        pass
    return out


def _decimals(chain, token, cache):
    if token in cache:
        return int(cache[token])
    try:
        res = _rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=10)
        d = int(res, 16) if isinstance(res, str) and res not in ("0x", "") else 18
        if d < 0 or d > 36:
            d = 18
    except Exception:
        d = 18
    cache[token] = d
    return d


def _gas_usd(chain, tx_hash, native_usd):
    try:
        rec = _rpc(chain, "eth_getTransactionReceipt", [tx_hash], timeout=15)
        if not rec:
            return None
        used = int(rec.get("gasUsed") or "0x0", 16)
        price = int(rec.get("effectiveGasPrice") or rec.get("gasPrice") or "0x0", 16)
        if used <= 0 or price <= 0 or native_usd <= 0:
            return None
        return used * price / 1e18 * native_usd
    except Exception:
        return None


def step(state):
    t0 = time.time()
    now = int(time.time())
    errors = 0
    cursors = state.setdefault("cursor", {})
    price_cache = state.setdefault("prices", {})
    dec_cache = state.setdefault("decimals", {})
    nat_cache = state.setdefault("native", {})

    chains = _chains_to_scan(state)
    liqs = []
    chains_ok = 0
    for chain in chains:
        try:
            head = int(_rpc(chain, "eth_blockNumber", []), 16)
            cur = int(cursors.get(chain) or 0)
            if cur <= 0 or cur > head or head - cur > CURSOR_MAX_AGE:
                cur = head
            frm = max(0, cur - WINDOW)
            logs = _rpc(
                chain,
                "eth_getLogs",
                [{"fromBlock": hex(frm), "toBlock": hex(cur), "topics": [LIQ_TOPIC]}],
                timeout=30,
            ) or []
            cursors[chain] = frm
            chains_ok += 1
            for log in logs:
                dec = _decode_log(log)
                if dec is not None:
                    liqs.append((chain, log, dec))
        except Exception:
            errors += 1

    per = {}
    token_use = {}
    for chain, log, (coll, debt, d_amt, c_amt, liq) in liqs:
        k = (chain, liq)
        d = per.setdefault(k, {"count": 0, "coll": {}, "debt": {}, "txs": [], "contract": {}})
        d["count"] += 1
        d["coll"][(chain, coll)] = d["coll"].get((chain, coll), 0) + c_amt
        d["debt"][(chain, debt)] = d["debt"].get((chain, debt), 0) + d_amt
        tx = log.get("transactionHash")
        if tx and tx not in d["txs"] and len(d["txs"]) < 5:
            d["txs"].append(tx)
        addr = (log.get("address") or "").lower()
        if addr:
            d["contract"][addr] = d["contract"].get(addr, 0) + 1
        token_use[f"{chain}:{coll}"] = token_use.get(f"{chain}:{coll}", 0) + 1
        token_use[f"{chain}:{debt}"] = token_use.get(f"{chain}:{debt}", 0) + 1

    top_keys = [k for k, _ in sorted(token_use.items(), key=lambda x: -x[1])[:MAX_PRICE_TOKENS]]
    need = [k for k in top_keys if k not in price_cache or now - int(price_cache[k][1]) > PRICE_TTL]
    if need:
        got = _llama_prices(need)
        for k in need:
            price_cache[k] = [got.get(k, 0.0), now]
    prices = {k: float(price_cache[k][0]) for k in top_keys if k in price_cache}

    cg_ids = sorted(set(NATIVE_CG.values()))
    nat_keys = [f"coingecko:{c}" for c in cg_ids]
    need_nat = [k for k in nat_keys if k not in nat_cache or now - int(nat_cache[k][1]) > PRICE_TTL]
    if need_nat:
        got = _llama_prices(need_nat)
        for k in need_nat:
            nat_cache[k] = [got.get(k, 0.0), now]
    native_price = {c: float(nat_cache.get(f"coingecko:{c}", [0.0, 0])[0]) for c in cg_ids}

    def tok_value(chain, token, amt):
        p = prices.get(f"{chain}:{token}")
        if not p:
            return None
        d = _decimals(chain, token, dec_cache)
        return amt / (10 ** d) * p

    rows = []
    for (chain, liq), d in per.items():
        profit = 0.0
        unpriced = 0
        for (c, tok), amt in d["coll"].items():
            v = tok_value(c, tok, amt)
            if v is None:
                unpriced += 1
            else:
                profit += v
        for (c, tok), amt in d["debt"].items():
            v = tok_value(c, tok, amt)
            if v is None:
                unpriced += 1
            else:
                profit -= v
        top_contract = max(d["contract"].items(), key=lambda x: x[1])[0] if d["contract"] else ""
        rows.append({
            "chain": chain, "address": liq, "count": d["count"], "profit": profit,
            "unpriced": unpriced, "txs": d["txs"], "contract": top_contract,
        })

    # 判定役の指示：証拠の取引を 2 件以上（count>=2）だけ earners に載せる
    cand = [r for r in rows if r["count"] >= 2]
    cand.sort(key=lambda r: -r["profit"])
    cand = cand[:12]

    earners = []
    for r in cand:
        chain = r["chain"]
        npu = native_price.get(NATIVE_CG.get(chain, "ethereum"), 0.0)
        gvals = []
        for tx in r["txs"][:3]:
            g = _gas_usd(chain, tx, npu)
            if g is not None:
                gvals.append(g)
        gas_avg = sum(gvals) / len(gvals) if gvals else 0.0
        net = r["profit"] - gas_avg * r["count"]
        earners.append({
            "chain": chain,
            "address": r["address"],
            "contract": r["contract"],
            "method": "Aave系の清算（LiquidationCall）・マイナーL2の急落取りこぼし窓",
            "count_24h": r["count"],
            "est_profit_usd_24h": round(net, 4),
            "gas_usd_avg": round(gas_avg, 6),
            "speed_race": "unknown",
            "evidence_tx": r["txs"][:5],
            "unpriced_tokens": r["unpriced"],
        })
        if len(earners) >= 10:
            break

    share = 0.0
    if per:
        tot = sum(d["count"] for d in per.values())
        topc = max(d["count"] for d in per.values())
        share = round(topc / tot, 3) if tot else 0.0

    if len(price_cache) > 600:
        for k in list(price_cache.keys())[: len(price_cache) - 600]:
            del price_cache[k]
    if len(dec_cache) > 800:
        for k in list(dec_cache.keys())[: len(dec_cache) - 800]:
            del dec_cache[k]

    return {
        "errors": errors,
        "chains_ok": chains_ok,
        "logs": len(liqs),
        "liquidators": len(per),
        "earners": earners,
        "earners_count": len(earners),
        "top_liquidator_share": share,
        "window_blocks": WINDOW,
        "unpriced_keys": len([k for k in top_keys if not prices.get(k)]),
        "sec": round(time.time() - t0, 2),
    }

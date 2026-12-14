"""ds_scout_leftover_share: Aave v3 の清算を担保アセット別に集計し、
清算者のシェアが低い（大手が取っていない）担保市場を探す scout。
型: liquidation-leftovers。research レーンの公開ログだけを読む。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_leftover_share"
LLAMA = "https://coins.llama.fi"
TOPIC = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"
# chain: (Aave v3 Pool, llama のチェーン名, ネイティブの価格キー)
POOLS = {
    "ethereum": ("0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2", "ethereum", "coingecko:ethereum"),
    "arbitrum": ("0x794a61358d6845594f94dc1db02a252b5b4814ad", "arbitrum", "coingecko:ethereum"),
    "optimism": ("0x794a61358d6845594f94dc1db02a252b5b4814ad", "optimism", "coingecko:ethereum"),
    "polygon": ("0x794a61358d6845594f94dc1db02a252b5b4814ad", "polygon", "coingecko:matic-network"),
    "avalanche": ("0x794a61358d6845594f94dc1db02a252b5b4814ad", "avax", "coingecko:avalanche-2"),
    "base": ("0xa238dd80c259a72e81d7e4664a9801593f98d1c5", "base", "coingecko:ethereum"),
    "bsc": ("0x6807dc923806fe8fd134338eabca509979a7e0cb", "bsc", "coingecko:binancecoin"),
}
RANGE = 10000
CHUNK = 2000
GAS_UNITS = 280000
DEADLINE = 45


def _rpc(chain, method, params, timeout=15):
    r = requests.post(f"{RELAY}/research/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:120])
    return j.get("result")


def _w(data, i):
    h = data[2:] if data.startswith("0x") else data
    return h[i * 64:(i + 1) * 64]


def _addr(w):
    w = (w or "").lower()
    if len(w) < 40:
        return ""
    return "0x" + w[-40:]


def _int(w):
    return int(w, 16) if w else 0


def _decimals(chain, token, cache):
    key = chain + ":" + token
    if key in cache:
        return cache[key]
    var = None
    try:
        res = _rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        v = int(res, 16)
        if 0 < v <= 36:
            var = v
    except Exception:
        pass
    cache[key] = var
    return var


def _prices(keys):
    out = {}
    keys = [k for k in keys if k]
    for i in range(0, len(keys), 80):
        try:
            j = requests.get(LLAMA + "/prices/current/" + ",".join(keys[i:i + 80]), timeout=20).json()
            for k, v in (j.get("coins") or {}).items():
                out[k] = (v or {}).get("price")
        except Exception:
            pass
    return out


def step(state):
    t0 = time.monotonic()
    errors = 0
    chains_ok = 0
    recs = []
    last_head = state.setdefault("last_head", {})
    dec_cache = state.setdefault("decimals", {})

    for chain, (pool, llama_chain, native_key) in POOLS.items():
        if time.monotonic() - t0 > DEADLINE:
            break
        try:
            head = int(_rpc(chain, "eth_blockNumber", []), 16)
        except Exception:
            errors += 1
            continue
        prev = last_head.get(chain)
        if prev is None or prev > head:
            start = max(0, head - RANGE)
        else:
            start = max(prev + 1, head - RANGE)
        last_head[chain] = head
        ok = True
        cur = start
        while cur <= head:
            if time.monotonic() - t0 > DEADLINE:
                break
            hi = min(cur + CHUNK - 1, head)
            try:
                logs = _rpc(chain, "eth_getLogs", [{"address": pool, "topics": [TOPIC],
                                                    "fromBlock": hex(cur), "toBlock": hex(hi)}])
            except Exception:
                errors += 1
                ok = False
                cur = hi + 1
                continue
            for lg in logs or []:
                try:
                    topics = lg.get("topics") or []
                    if len(topics) < 3:
                        continue
                    coll = _addr(topics[1])
                    debt = _addr(topics[2])
                    data = lg.get("data", "0x")
                    amt_debt = _int(_w(data, 0))
                    amt_coll = _int(_w(data, 1))
                    liq = _addr(_w(data, 2))
                    if not liq or not coll or not debt:
                        continue
                    recs.append({"chain": chain, "pool": pool, "llama": llama_chain,
                                 "native": native_key, "coll": coll, "debt": debt,
                                 "amt_debt": amt_debt, "amt_coll": amt_coll,
                                 "liq": liq, "tx": lg.get("transactionHash", "")})
                except Exception:
                    errors += 1
            cur = hi + 1
        if ok:
            chains_ok += 1

    token_dec = {}
    price_keys = set()
    for r in recs:
        if r["amt_coll"]:
            token_dec[(r["chain"], r["coll"])] = _decimals(r["chain"], r["coll"], dec_cache)
            price_keys.add(r["llama"] + ":" + r["coll"])
        if r["amt_debt"]:
            token_dec[(r["chain"], r["debt"])] = _decimals(r["chain"], r["debt"], dec_cache)
            price_keys.add(r["llama"] + ":" + r["debt"])
    for info in POOLS.values():
        price_keys.add(info[2])
    prices = _prices(sorted(price_keys))

    gas_price = {}
    for chain in POOLS:
        try:
            gas_price[chain] = int(_rpc(chain, "eth_gasPrice", []), 16)
        except Exception:
            gas_price[chain] = 0

    liqs = {}
    shares = {}
    unpriced = 0
    for r in recs:
        dc = token_dec.get((r["chain"], r["coll"]))
        dd = token_dec.get((r["chain"], r["debt"]))
        pc = prices.get(r["llama"] + ":" + r["coll"])
        pd = prices.get(r["llama"] + ":" + r["debt"])
        np_ = prices.get(r["native"]) or 0
        g = gas_price.get(r["chain"], 0) * GAS_UNITS / 1e18 * np_
        trade = None
        if dc is not None and dd is not None and pc is not None and pd is not None:
            trade = r["amt_coll"] / (10 ** dc) * pc - r["amt_debt"] / (10 ** dd) * pd
        else:
            unpriced += 1
        key = (r["chain"], r["liq"])
        e = liqs.setdefault(key, {"pool": r["pool"], "count": 0, "profit": 0.0, "gas": 0.0, "txs": []})
        e["count"] += 1
        e["gas"] += g
        if trade is not None:
            e["profit"] += trade - g
        if r["tx"] and len(e["txs"]) < 3:
            e["txs"].append(r["tx"])
        mkey = (r["chain"], r["pool"], r["coll"])
        m = shares.setdefault(mkey, {})
        m[r["liq"]] = m.get(r["liq"], 0) + 1

    markets = []
    for (ch, pool, coll), counts in shares.items():
        total = sum(counts.values())
        if total <= 0:
            continue
        top_liq, top_n = max(counts.items(), key=lambda kv: kv[1])
        markets.append({"chain": ch, "protocol": "aave_v3", "collateral": coll,
                        "n_liq": total, "n_liquidators": len(counts),
                        "top1_share": round(top_n / total, 3), "top1": top_liq})
    markets.sort(key=lambda m: (m["top1_share"], -m["n_liq"]))
    markets = markets[:12]

    earners = []
    for (ch, liq), e in sorted(liqs.items(), key=lambda kv: -kv[1]["profit"])[:10]:
        earners.append({
            "chain": ch,
            "address": liq,
            "contract": e["pool"],
            "method": "Aave v3 LiquidationCall の清算者（担保別シェア scout）",
            "count_24h": e["count"],
            "est_profit_usd_24h": round(e["profit"], 4),
            "gas_usd_avg": round(e["gas"] / max(1, e["count"]), 6),
            "speed_race": "unknown",
            "evidence_tx": e["txs"],
        })

    total_profit = sum(e["profit"] for e in liqs.values())
    return {
        "errors": errors,
        "opportunities": len(recs),
        "est_net_usd": round(total_profit, 4),
        "positive": sum(1 for e in liqs.values() if e["profit"] > 0),
        "earners": earners,
        "earners_count": len(earners),
        "markets": markets,
        "logs_seen": len(recs),
        "liquidators": len(liqs),
        "unpriced": unpriced,
        "chains_ok": chains_ok,
    }

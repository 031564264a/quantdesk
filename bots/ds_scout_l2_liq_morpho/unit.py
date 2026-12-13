"""ds_scout_l2_liq_morpho：Morpho Blue の Liquidate イベントを読み、呼び出し元（caller）ごとに
繰り返し利益を出している主体を探す（research レーン・読み取りのみ）。自己完結。"""
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 300
ENABLED = True
RELAY = "http://127.0.0.1:8545"
NAME = "ds_scout_l2_liq_morpho"

MORPHO = "0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb"
CHUNK = 800
WINDOW = 800
CHAINS = ["base", "arbitrum", "optimism"]

KNOWN_DECIMALS = {
    "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913": 6,   # USDC base
    "0x4200000000000000000000000000000000000006": 18,  # WETH base/optimism predeploy
    "0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca": 6,   # USDbC base
    "0x50c5725949a6f0c72e6c4a641f24049a917db0cb": 18,  # DAI base
    "0xcbB7C0000aB88B473b1f5aFd9ef808440eed33Bf": 8,   # cbBTC base
    "0xaf88d065e77c8cc2239327c5edb3a432268e5831": 6,   # USDC arbitrum
    "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8": 6,   # USDC.e arbitrum
    "0x82af49447d8a07e3bd95bd0d56f35241523fbab1": 18,  # WETH arbitrum
    "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9": 6,   # USDT arbitrum
    "0x2f2a2543b76a4166549f7aab2e75bef0aefc5b0f": 8,   # WBTC arbitrum
    "0x0b2c639c533813f4aa9d7837caf62653d097ff85": 6,   # USDC optimism
    "0x7f5c764cbc14f9669b88837ca1490cca17c31607": 6,   # USDC.e optimism
    "0xda10009cbd5d07dd0cecc66161fc93d7c9000da1": 18,  # DAI optimism
    "0x68f180fcce6836688e9084f035309e29bf0a2095": 8,   # WBTC optimism
}


def _sig_hash(sig: str) -> str:
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return k.hexdigest()


LIQ_TOPIC = "0x" + _sig_hash("Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256,uint256)")
IDM_SEL = "0x" + _sig_hash("idToMarketParams(bytes32)")[:8]
DEC_SEL = "0x" + _sig_hash("decimals()")[:8]


def _rpc(chain, method, params, timeout=25):
    r = requests.post(f"{RELAY}/research/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j["result"]


def _addr(topic):
    return "0x" + topic[-40:].lower()


def _decode_data(data_hex):
    raw = data_hex[2:] if data_hex.startswith("0x") else data_hex
    if len(raw) < 6 * 64:
        return None
    return [int(raw[i * 64:(i + 1) * 64], 16) for i in range(6)]


def _decimals(chain, token, cache):
    t = token.lower()
    if t in KNOWN_DECIMALS:
        return KNOWN_DECIMALS[t]
    if t in cache:
        return cache[t]
    try:
        res = _rpc(chain, "eth_call", [{"to": t, "data": DEC_SEL}, "latest"])
        if not res or res == "0x":
            cache[t] = 18
            return 18
        d = int(res, 16)
        cache[t] = d
        return d
    except Exception:
        cache[t] = 18
        return 18


def _market_params(chain, mid, cache):
    k = mid.lower()
    if k in cache:
        return cache[k]
    try:
        res = _rpc(chain, "eth_call", [{"to": MORPHO, "data": IDM_SEL + k[2:]}, "latest"])
        raw = res[2:] if res.startswith("0x") else res
        if len(raw) < 5 * 64:
            cache[k] = None
            return None
        loan = "0x" + raw[24:64]
        coll = "0x" + raw[64 + 24:128]
        v = (loan, coll)
        cache[k] = v
        return v
    except Exception:
        cache[k] = None
        return None


def _price_usd(token, cache):
    t = token.lower()
    if t in cache:
        return cache[t]
    price = None
    try:
        r = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{token}", timeout=10).json()
        best = None
        for p in (r.get("pairs") or []):
            try:
                pp = float(p["priceUsd"])
                liq = float((p.get("liquidity") or {}).get("usd") or 0)
            except Exception:
                continue
            if best is None or liq > best[1]:
                best = (pp, liq)
        if best:
            price = best[0]
    except Exception:
        pass
    cache[t] = price
    return price


def step(state):
    t0 = time.time()
    price_cache = state.setdefault("prices", {})
    dec_cache = state.setdefault("decimals", {})
    mkt_cache = state.setdefault("markets", {})
    last_block = state.setdefault("last_block", {})
    events = state.setdefault("events", [])

    errors = 0
    logs_errors = {}
    scanned = {}
    now = int(time.time())
    seen_new = 0

    for chain in CHAINS:
        if time.time() - t0 > 45:
            break
        try:
            head = int(_rpc(chain, "eth_blockNumber", [], timeout=15), 16)
        except Exception as e:
            logs_errors[chain] = "head: " + str(e)[:100]
            errors += 1
            continue
        start = max(int(last_block.get(chain, head - WINDOW)), head - WINDOW)
        if start > head:
            start = max(0, head - WINDOW)
        scanned[chain] = {"from": start, "to": head}
        advanced = start
        lo = start
        chain_logs = []
        while lo <= head:
            hi = min(lo + CHUNK - 1, head)
            try:
                got = _rpc(chain, "eth_getLogs", [{
                    "fromBlock": hex(lo), "toBlock": hex(hi),
                    "address": MORPHO, "topics": [LIQ_TOPIC],
                }], timeout=25)
                chain_logs.extend(got or [])
                advanced = hi + 1
            except Exception as e:
                msg = str(e).lower()
                if "archive" in msg:
                    kind = "archive"
                elif "range" in msg or "limit" in msg:
                    kind = "range"
                else:
                    kind = "other"
                logs_errors[chain] = kind + ": " + str(e)[:100]
                errors += 1
                break
            lo = hi + 1
        last_block[chain] = advanced
        scanned[chain]["advanced"] = advanced

        for lg in chain_logs:
            try:
                topics = lg.get("topics") or []
                if len(topics) < 4:
                    continue
                mid = topics[1].lower()
                caller = _addr(topics[2])
                borrower = _addr(topics[3])
                fields = _decode_data(lg.get("data", "0x"))
                if not fields:
                    continue
                assets_repaid, shares_repaid, assets_seized, shares_seized, bd_a, bd_s = fields
                loan_usd = None
                seized_usd = None
                mp = _market_params(chain, mid, mkt_cache)
                if mp:
                    loan_t, coll_t = mp
                    if assets_repaid > 0:
                        p = _price_usd(loan_t, price_cache)
                        if p is not None:
                            d = _decimals(chain, loan_t, dec_cache)
                            loan_usd = assets_repaid / (10 ** d) * p
                    if assets_seized > 0:
                        p2 = _price_usd(coll_t, price_cache)
                        if p2 is not None:
                            d2 = _decimals(chain, coll_t, dec_cache)
                            seized_usd = assets_seized / (10 ** d2) * p2
                profit = None
                if loan_usd is not None and seized_usd is not None:
                    profit = seized_usd - loan_usd
                events.append({
                    "ts": now, "chain": chain, "caller": caller, "id": mid,
                    "borrower": borrower, "loan_usd": loan_usd, "seized_usd": seized_usd,
                    "profit": profit, "tx": lg.get("transactionHash"),
                    "block": int(lg.get("blockNumber", "0x0"), 16),
                    "tx_index": int(lg["transactionIndex"], 16) if lg.get("transactionIndex") else None,
                })
                seen_new += 1
            except Exception:
                errors += 1

    cutoff = now - 86400
    events[:] = [e for e in events if cutoff <= e.get("ts", 0) <= now]
    if len(events) > 3000:
        events[:] = events[-3000:]

    agg = {}
    for e in events:
        key = (e["chain"], e["caller"])
        a = agg.setdefault(key, {"count": 0, "profit_sum": 0.0, "priced": 0, "evidence": []})
        a["count"] += 1
        if e.get("profit") is not None:
            a["profit_sum"] += e["profit"]
            a["priced"] += 1
        if len(a["evidence"]) < 5 and e.get("tx"):
            a["evidence"].append(e["tx"])

    earners = []
    for (chain, caller), a in agg.items():
        if a["count"] < 2:
            continue
        est = a["profit_sum"] if a["priced"] > 0 else None
        earners.append({
            "chain": chain,
            "address": caller,
            "contract": MORPHO,
            "method": "Morpho Blue liquidate()（Liquidate イベントの caller）",
            "count_24h": a["count"],
            "est_profit_usd_24h": round(est, 2) if est is not None else None,
            "gas_usd_avg": 0.03,
            "speed_race": "unknown",
            "evidence_tx": a["evidence"],
        })
    earners.sort(key=lambda x: (x["est_profit_usd_24h"] if x["est_profit_usd_24h"] is not None else -1e9), reverse=True)
    earners = earners[:10]

    priced_total = sum(1 for e in events if e.get("profit") is not None)
    price_cov = round(priced_total / len(events), 3) if events else 0.0
    est_net = sum((e["est_profit_usd_24h"] or 0) for e in earners)

    return {
        "errors": errors,
        "opportunities": len(earners),
        "est_net_usd": round(est_net, 2),
        "positive": sum(1 for e in earners if (e["est_profit_usd_24h"] or 0) > 0),
        "earners": earners,
        "events_24h": len(events),
        "events_new": seen_new,
        "price_coverage": price_cov,
        "logs_errors": logs_errors,
        "scanned": scanned,
        "elapsed_sec": round(time.time() - t0, 1),
        "note": "est_profit_usd_24h は seized_usd - loan_usd（dexscreener の最新価格、担保売却の滑り・ガス未控除）。None は価格が取れなかった分。count_24h は state に積んだ直近24hの Liquidate 件数。",
    }

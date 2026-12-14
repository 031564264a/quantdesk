import json
import math
import requests

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_bridge_ce_swaps"
INTERVAL_SEC = 1800
ENABLED = True

BRIDGED = {
    "sonic": ["0x29219dd400f2bf60e5a23d13be72b486d4038894"],
    "avalanche": ["0xa7d7079b0fead91f3e65f86e8915cb59c1a4c664", "0xc7198437980c041c805a1edcba50c1ce5db95118"],
    "optimism": ["0x7f5c764cbc14f9669b88837ca1490cca17c31607"],
    "base": ["0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca"],
}
BLOCK_TIME = {"sonic": 1.0, "avalanche": 2.0, "optimism": 2.0, "base": 2.0}
GAS = {"sonic": 0.0003, "avalanche": 0.01, "optimism": 0.0005, "base": 0.0005}
SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
MAX_PAIRS_PER_CHAIN = 3
MAX_LOGS = 400
MAX_TX_FROM = 60


def rpc(chain, method, params):
    r = requests.post(
        f"{RELAY}/research/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=20,
    )
    j = r.json()
    if "result" not in j:
        raise RuntimeError(str(j)[:200])
    return j["result"]


def eth_call(chain, to, data):
    return rpc(chain, "eth_call", [{"to": to, "data": data}, "latest"])


def s256(h):
    v = int(h, 16)
    return v - (1 << 256) if v >= (1 << 255) else v


def dex_pairs(tokens):
    try:
        r = requests.get(
            "https://api.dexscreener.com/latest/dex/tokens/" + ",".join(tokens),
            timeout=20,
        )
        return (r.json() or {}).get("pairs") or []
    except Exception:
        return []


def main():
    errors = 0
    all_tokens = sorted({t for v in BRIDGED.values() for t in v})
    pairs = dex_pairs(all_tokens)
    by_chain = {}
    for p in pairs:
        try:
            chain = p.get("chainId")
            if chain not in BRIDGED:
                continue
            base = ((p.get("baseToken") or {}).get("address") or "").lower()
            quote = ((p.get("quoteToken") or {}).get("address") or "").lower()
            if base not in BRIDGED[chain] and quote not in BRIDGED[chain]:
                continue
            liq = float((p.get("liquidity") or {}).get("usd") or 0)
            if liq < 2000 or liq > 300000:
                continue
            pu = float(p.get("priceUsd") or 0)
            pn = float(p.get("priceNative") or 0)
            if pu <= 0 or pn <= 0:
                continue
            addr = (p.get("pairAddress") or "").lower()
            if not addr:
                continue
            by_chain.setdefault(chain, []).append({
                "addr": addr, "liq": liq, "pu": pu, "pn": pn, "base": base, "quote": quote,
            })
        except Exception:
            continue
    for chain in list(by_chain.keys()):
        by_chain[chain].sort(key=lambda x: x["liq"])
        by_chain[chain] = by_chain[chain][:MAX_PAIRS_PER_CHAIN]

    agg = {}
    scales = {}
    scanned = 0
    for chain in BRIDGED:
        plist = by_chain.get(chain) or []
        if not plist:
            continue
        try:
            latest = int(rpc(chain, "eth_blockNumber", []), 16)
            window = max(200, int(3600 / BLOCK_TIME.get(chain, 2.0)))
            frm = max(0, latest - window)
            addrs = [x["addr"] for x in plist]
            logs = rpc(chain, "eth_getLogs", [{
                "fromBlock": hex(frm), "toBlock": hex(latest),
                "address": addrs, "topics": [[SWAP_V2, SWAP_V3]],
            }])
        except Exception:
            errors += 1
            continue
        if not logs:
            continue
        k = max(1, math.ceil(len(logs) / MAX_LOGS))
        sampled = logs[::k]
        scale = 24.0 * k
        scales[chain] = scale
        pinfo = {x["addr"]: x for x in plist}
        dcache = {}
        for addr in addrs:
            x = pinfo[addr]
            x["ok"] = False
            try:
                t0 = "0x" + eth_call(chain, addr, "0x0dfe1681")[-40:].lower()
                t1 = "0x" + eth_call(chain, addr, "0xd21220a7")[-40:].lower()
            except Exception:
                errors += 1
                continue
            for t in (t0, t1):
                if t in dcache:
                    continue
                try:
                    dcache[t] = int(eth_call(chain, t, "0x313ce567"), 16)
                except Exception:
                    dcache[t] = 18
            if t0 == x["base"]:
                p0, p1 = x["pu"], x["pu"] / x["pn"]
            else:
                p1, p0 = x["pu"], x["pu"] / x["pn"]
            x["p0"], x["p1"] = p0, p1
            x["d0"], x["d1"] = dcache[t0], dcache[t1]
            x["ok"] = True
        tx_seen = {}
        for log in sampled:
            try:
                paddr = (log.get("address") or "").lower()
                x = pinfo.get(paddr)
                if not x or not x.get("ok"):
                    continue
                topics = log.get("topics") or []
                topic0 = (topics[0] if topics else "").lower()
                w = (log.get("data") or "0x")[2:]
                d0, d1 = x["d0"], x["d1"]
                p0, p1 = x["p0"], x["p1"]
                if topic0 == SWAP_V2 and len(w) >= 256:
                    a0in = int(w[0:64], 16)
                    a1in = int(w[64:128], 16)
                    a0out = int(w[128:192], 16)
                    a1out = int(w[192:256], 16)
                    paid = a0in / 10 ** d0 * p0 + a1in / 10 ** d1 * p1
                    got = a0out / 10 ** d0 * p0 + a1out / 10 ** d1 * p1
                    profit = got - paid
                elif topic0 == SWAP_V3 and len(w) >= 320:
                    a0 = s256(w[0:64])
                    a1 = s256(w[64:128])
                    profit = -(a0 / 10 ** d0 * p0 + a1 / 10 ** d1 * p1)
                else:
                    continue
                txh = (log.get("transactionHash") or "").lower()
                if not txh:
                    continue
                sender = "0x" + topics[1][-40:].lower() if len(topics) > 1 else ""
                if txh in tx_seen:
                    frm_addr = tx_seen[txh]
                elif len(tx_seen) < MAX_TX_FROM:
                    try:
                        tj = rpc(chain, "eth_getTransactionByHash", [txh])
                        frm_addr = (tj.get("from") or "").lower() or sender
                    except Exception:
                        frm_addr = sender
                    tx_seen[txh] = frm_addr
                else:
                    frm_addr = sender
                if not frm_addr:
                    continue
                net = profit - GAS.get(chain, 0.0005)
                key = (chain, frm_addr)
                a = agg.setdefault(key, {
                    "profit": 0.0, "count": 0, "pairs": {}, "txs": [], "sender": sender,
                })
                a["profit"] += net
                a["count"] += 1
                a["pairs"][paddr] = a["pairs"].get(paddr, 0) + 1
                if len(a["txs"]) < 5:
                    a["txs"].append(txh)
            except Exception:
                errors += 1
        scanned += len(sampled)

    earners = []
    for (chain, addr), a in agg.items():
        sc = scales.get(chain, 24.0)
        est = a["profit"] * sc
        cnt = int(round(a["count"] * sc))
        top_pair = max(a["pairs"].items(), key=lambda kv: kv[1])[0] if a["pairs"] else ""
        earners.append({
            "chain": chain,
            "address": addr,
            "contract": top_pair,
            "method": "bridged-asset thin-pool swap（V2/V3 Swap ログ、%d プール、sender=%s）" % (len(a["pairs"]), a["sender"][:10]),
            "count_24h": cnt,
            "est_profit_usd_24h": round(est, 4),
            "gas_usd_avg": GAS.get(chain, 0.0005),
            "speed_race": "unknown",
            "evidence_tx": a["txs"],
        })
    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)
    top = earners[:10]
    pos = [e for e in earners if e["est_profit_usd_24h"] > 0]
    return {
        "errors": errors,
        "opportunities": len(pos),
        "est_net_usd": round(sum(e["est_profit_usd_24h"] for e in pos), 4),
        "positive": len([e for e in top if e["est_profit_usd_24h"] > 0]),
        "earners": top,
        "scanned_swaps": scanned,
        "pairs_checked": sum(len(v) for v in by_chain.values()),
        "chains_ok": len(scales),
    }


def step(state):
    try:
        return main()
    except Exception:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "earners": []}

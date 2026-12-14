"""ds_scout_unichain_2ab6_flow: unichain の Uniswap v4 系ルーター（0x1f9840...0004 / 0x5d3e7f5d...）を
呼ぶ署名者を拾い、receipt の Transfer から本人のトークン正味 − ガスを実測して 24h 換算する scout。

根拠: notes/earners/unichain-0x2ab62fc2.md（plausible・150 tx・+16.65 USD・selectors 0x44852024 / 0x3df04d71・
peers 0x1f98400000000000000000000000000000000004 / 0x5d3e7f5da38fbf476e8b36e3b90d02fc4c1a08c3）。
型: thin-pool-backrun（notes/sources/nomipoyo.md）。自己完結。
"""
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
RELAY = "http://127.0.0.1:8545/research/unichain"
CALLER = "ds_scout_unichain_2ab6_flow"
CHAIN = "unichain"
ROUTERS = {
    "0x1f98400000000000000000000000000000000004",
    "0x5d3e7f5da38fbf476e8b36e3b90d02fc4c1a08c3",
}
WINDOW = 20
MAX_SENDERS = 8
MAX_TX_PER_SENDER = 4


def _topic(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


TRANSFER_TOPIC = _topic("Transfer(address,address,uint256)")


def rpc(method, params):
    r = requests.post(
        RELAY,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=12,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def decimals_of(token, cache):
    t = token.lower()
    if t in cache:
        return cache[t]
    d = 18
    try:
        r = rpc("eth_call", [{"to": t, "data": "0x313ce567"}, "latest"])
        if r and r != "0x":
            d = int(r, 16)
    except Exception:
        pass
    cache[t] = d
    return d


def llama_prices(tokens):
    out = {}
    if not tokens:
        return out
    keys = ",".join(f"{CHAIN}:{t}" for t in sorted(tokens)[:90])
    try:
        j = requests.get(f"https://coins.llama.fi/prices/current/{keys}", timeout=20).json()
    except Exception:
        return out
    for k, v in (j.get("coins") or {}).items():
        a = k.split(":", 1)[1].lower() if ":" in k else ""
        p = v.get("price")
        if a and p is not None:
            out[a] = float(p)
    return out


def eth_price_usd():
    try:
        j = requests.get("https://coins.llama.fi/prices/current/coingecko:ethereum", timeout=15).json()
        for v in (j.get("coins") or {}).values():
            if v.get("price") is not None:
                return float(v["price"])
    except Exception:
        pass
    return 0.0


def step(state):
    t0 = time.time()
    errors = 0
    dec_cache = state.setdefault("decimals", {})

    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "chain": CHAIN, "note": "head_failed"}

    b0 = max(1, head - WINDOW + 1)
    stamps = []
    scanned_txs = 0
    cands = []
    for bn in range(b0, head + 1):
        try:
            b = rpc("eth_getBlockByNumber", [hex(bn), True])
        except Exception:
            errors += 1
            continue
        if not b:
            continue
        try:
            stamps.append(int(b.get("timestamp", "0x0"), 16))
        except Exception:
            pass
        for tx in b.get("transactions") or []:
            scanned_txs += 1
            to = (tx.get("to") or "").lower()
            if to in ROUTERS:
                cands.append(tx)

    by_sender = {}
    for tx in cands:
        frm = (tx.get("from") or "").lower()
        if not frm:
            continue
        to = (tx.get("to") or "").lower()
        inp = tx.get("input") or "0x"
        sel = inp[:10] if len(inp) >= 10 else "0x"
        d = by_sender.setdefault(frm, {"txs": [], "tos": {}, "selectors": {}, "count": 0})
        d["count"] += 1
        d["tos"][to] = d["tos"].get(to, 0) + 1
        d["selectors"][sel] = d["selectors"].get(sel, 0) + 1
        h = tx.get("hash")
        if h and h not in d["txs"] and len(d["txs"]) < MAX_TX_PER_SENDER:
            d["txs"].append(h)

    if len(stamps) >= 2 and stamps[-1] > stamps[0]:
        block_sec = (stamps[-1] - stamps[0]) / (len(stamps) - 1)
    else:
        block_sec = 1.0
    window_sec = max(1.0, WINDOW * block_sec)
    scale = 86400.0 / window_sec
    eth_usd = eth_price_usd()

    per_sender = {}
    for sender, d in sorted(by_sender.items(), key=lambda kv: -kv[1]["count"])[:MAX_SENDERS]:
        rows = []
        for txh in d["txs"]:
            try:
                rc = rpc("eth_getTransactionReceipt", [txh])
            except Exception:
                errors += 1
                continue
            if not rc:
                continue
            net = {}
            for lg in rc.get("logs") or []:
                topics = lg.get("topics") or []
                if len(topics) < 3 or topics[0] != TRANSFER_TOPIC:
                    continue
                try:
                    frm = ("0x" + topics[1][-40:]).lower()
                    to = ("0x" + topics[2][-40:]).lower()
                    val = int(lg.get("data") or "0x0", 16)
                except Exception:
                    continue
                tok = (lg.get("address") or "").lower()
                if frm == sender:
                    net[tok] = net.get(tok, 0) - val
                elif to == sender:
                    net[tok] = net.get(tok, 0) + val
            try:
                gas = int(rc.get("gasUsed", "0x0"), 16) * int(rc.get("effectiveGasPrice", "0x0"), 16)
            except Exception:
                gas = 0
            rows.append((txh, net, gas / 1e18 * eth_usd))
        if rows:
            per_sender[sender] = (d, rows)

    all_tokens = set()
    for _d, rows in per_sender.values():
        for _txh, net, _g in rows:
            all_tokens.update(net.keys())
    prices = llama_prices(all_tokens)

    earners = []
    obs_txs = 0
    pos_txs = 0
    sum_usd = 0.0
    for sender, (d, rows) in per_sender.items():
        usd_sum = 0.0
        gas_sum = 0.0
        for _txh, net, gas_usd in rows:
            usd = -gas_usd
            for tok, raw in net.items():
                p = prices.get(tok)
                if p is None:
                    continue
                dec = decimals_of(tok, dec_cache)
                usd += raw / (10 ** dec) * p
            usd_sum += usd
            gas_sum += gas_usd
            if usd > 0:
                pos_txs += 1
            obs_txs += 1
        sum_usd += usd_sum
        top_to = max(d["tos"], key=d["tos"].get) if d["tos"] else ""
        top_sel = max(d["selectors"], key=d["selectors"].get) if d["selectors"] else ""
        n = len(rows)
        earners.append({
            "chain": CHAIN,
            "address": sender,
            "contract": top_to,
            "method": f"v4 router call to {top_to} selector {top_sel}（観測 {n} tx の Transfer 正味 − ガス）",
            "count_24h": round(d["count"] * scale, 1),
            "est_profit_usd_24h": round(usd_sum * scale, 4),
            "gas_usd_avg": round(gas_sum / n, 6) if n else 0.0,
            "speed_race": "unknown",
            "evidence_tx": d["txs"][:3],
        })

    earners.sort(key=lambda e: -e["est_profit_usd_24h"])
    earners = earners[:10]

    state["last_block"] = head
    if len(dec_cache) > 600:
        for k in list(dec_cache.keys())[:300]:
            dec_cache.pop(k, None)

    return {
        "errors": errors,
        "opportunities": obs_txs,
        "est_net_usd": round(sum_usd, 6),
        "positive": pos_txs,
        "chain": CHAIN,
        "latest_block": head,
        "blocks_scanned": len(stamps),
        "scanned_txs": scanned_txs,
        "router_txs": len(cands),
        "senders": len(by_sender),
        "block_sec": round(block_sec, 3),
        "scale_to_24h": round(scale, 1),
        "eth_price_usd": eth_usd,
        "tokens_seen": len(all_tokens),
        "tokens_priced": sum(1 for t in all_tokens if t in prices),
        "earners": earners,
        "sec": round(time.time() - t0, 2),
    }

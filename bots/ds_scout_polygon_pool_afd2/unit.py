"""ds_scout_polygon_pool_afd2 — polygon の router 0x25a4b842… を反復して叩く送信者を洗い出す。

ねらい：plausible と確認済みの稼ぎ手 2 人（0xafd2e429…, 0x131a714d…）は同じ router
0x25a4b842cb200e9148ff5a11babf80488c8d8b07 に selector 0xd9f0f7f5 などで反復スワップしている。
同じ手口の送信者が他にもいるかを、receipt の ERC20 純増 × llama 実価格 − 送ったネイティブ − 実測ガス
で測る（推定は実測値のみ。価格が取れない取引は unpriced に分離）。自己完結。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

CALLER = "ds_scout_polygon_pool_afd2"
RELAY = "http://127.0.0.1:8545/research/polygon"
ROUTER = "0x25a4b842cb200e9148ff5a11babf80488c8d8b07"
SELECTORS = {"0xd9f0f7f5", "0xd286f3cf", "0x5c11d795"}
KNOWN = ["0xafd2e429262bc62dbecd7f497a003944533383fc",
         "0x131a714d9c4170a6cd94ae8ff51e8066adca81d4"]
WINDOW_BLOCKS = 30
MAX_SENDERS = 10
MAX_TX_PER_SENDER = 3
SCALE_CAP = 720.0
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
NATIVE_KEY = "polygon:0x0000000000000000000000000000000000001010"


def rpc(method, params, timeout=20):
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def llama(keys):
    """llama の実価格と小数桁（api.llama.fi のみ）。"""
    out = {}
    keys = [k.lower() for k in keys]
    for i in range(0, len(keys), 20):
        part = keys[i:i + 20]
        try:
            r = requests.get("https://coins.llama.fi/prices/current/" + ",".join(part), timeout=8)
            for k, v in (r.json().get("coins") or {}).items():
                out[k.lower()] = {"price": float(v.get("price") or 0.0), "decimals": v.get("decimals")}
        except Exception:  # noqa: BLE001
            continue
    return out


def step(state):
    t0 = time.time()
    errors = 0
    dec_cache = state.setdefault("decimals", {})
    cum = state.setdefault("cum", {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0})

    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        cum["errors"] += 1
        return {"errors": 1, "earners": [], "note": "head_failed", "cum": cum}

    lo = max(head - WINDOW_BLOCKS + 1, 0)
    txs, stamps = [], []
    for bn in range(lo, head + 1):
        if time.time() - t0 > 18:
            break
        try:
            blk = rpc("eth_getBlockByNumber", [hex(bn), True])
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not blk:
            continue
        try:
            stamps.append(int(blk["timestamp"], 16))
        except Exception:  # noqa: BLE001
            pass
        for tx in (blk.get("transactions") or []):
            to = (tx.get("to") or "").lower()
            sel = (tx.get("input") or "0x")[:10].lower()
            if to == ROUTER or sel in SELECTORS:
                txs.append({"hash": tx["hash"], "from": (tx.get("from") or "").lower(), "to": to,
                            "sel": sel, "value": int(tx.get("value") or "0x0", 16), "block": bn})

    by = {}
    for t in txs:
        by.setdefault(t["from"], []).append(t)

    picked = []
    for addr, lst in sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        if len(lst) >= 2 and len(picked) < MAX_SENDERS:
            picked.append((addr, lst))
    seen = {a for a, _ in picked}
    for k in KNOWN:
        if k in by and k not in seen:
            picked.append((k, by[k]))
            seen.add(k)

    measured = []
    tok_keys = set()
    for addr, lst in picked:
        for t in lst[:MAX_TX_PER_SENDER]:
            if time.time() - t0 > 36:
                break
            try:
                rc = rpc("eth_getTransactionReceipt", [t["hash"]])
            except Exception:  # noqa: BLE001
                errors += 1
                continue
            if not rc:
                errors += 1
                continue
            flows = {}
            for log in (rc.get("logs") or []):
                tp = log.get("topics") or []
                if len(tp) != 3 or (tp[0] or "").lower() != TRANSFER:
                    continue
                data = log.get("data") or "0x"
                if len(data) != 66:
                    continue
                amt = int(data, 16)
                if not amt:
                    continue
                tok = (log.get("address") or "").lower()
                frm = "0x" + tp[1][-40:]
                dst = "0x" + tp[2][-40:]
                if frm == addr:
                    flows[tok] = flows.get(tok, 0) - amt
                if dst == addr:
                    flows[tok] = flows.get(tok, 0) + amt
            gas_price = rc.get("effectiveGasPrice") or rc.get("gasPrice") or "0x0"
            gas_wei = int(rc.get("gasUsed") or "0x0", 16) * int(gas_price, 16)
            measured.append({"addr": addr, "hash": t["hash"], "flows": flows, "value_wei": t["value"],
                             "gas_wei": gas_wei, "sel": t["sel"], "to": t["to"]})
            for tok in flows:
                tok_keys.add("polygon:" + tok)

    px = llama(sorted(tok_keys) + [NATIVE_KEY])
    native = float((px.get(NATIVE_KEY) or {}).get("price") or 0.0)
    if native <= 0 and time.time() - t0 < 45:
        alt = llama(["coingecko:matic-network"])
        native = float((alt.get("coingecko:matic-network") or {}).get("price") or 0.0)

    extra = [0]

    def token_dec(tok, info):
        d = info.get("decimals") if info else None
        if d:
            return int(d)
        if tok in dec_cache:
            return int(dec_cache[tok])
        if extra[0] >= 6:
            return 18
        extra[0] += 1
        try:
            r = rpc("eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"], timeout=12)
            d = int(r, 16) if r and r != "0x" else 18
        except Exception:  # noqa: BLE001
            d = 18
        if not 0 < d <= 36:
            d = 18
        dec_cache[tok] = d
        return d

    agg = {}
    unpriced = 0
    for m in measured:
        infos = {}
        ok = True
        for tok in m["flows"]:
            info = px.get("polygon:" + tok)
            if not info or float(info.get("price") or 0.0) <= 0:
                ok = False
                break
            infos[tok] = info
        if not ok:
            unpriced += 1
            continue
        val = 0.0
        for tok, amt in m["flows"].items():
            dec = token_dec(tok, infos[tok])
            val += amt / float(10 ** dec) * float(infos[tok]["price"])
        gas_usd = m["gas_wei"] / 1e18 * native
        net = val - m["value_wei"] / 1e18 * native - gas_usd
        a = agg.setdefault(m["addr"], {"net": 0.0, "gas": [], "hashes": [], "sel": {}, "to": {}, "n": 0})
        a["net"] += net
        a["gas"].append(gas_usd)
        a["hashes"].append(m["hash"])
        a["n"] += 1
        a["sel"][m["sel"]] = a["sel"].get(m["sel"], 0) + 1
        a["to"][m["to"]] = a["to"].get(m["to"], 0) + 1

    if len(stamps) > 1:
        window = max(max(stamps) - min(stamps), 60)
    else:
        window = WINDOW_BLOCKS * 2
    scale = min(86400.0 / window, SCALE_CAP)

    earners = []
    neg = 0
    for addr, a in agg.items():
        if a["n"] <= 0:
            continue
        est = a["net"] * scale
        if est <= 0:
            neg += 1
            continue
        top_to = max(a["to"].items(), key=lambda kv: kv[1])[0] if a["to"] else ""
        top_sel = max(a["sel"].items(), key=lambda kv: kv[1])[0] if a["sel"] else "0x"
        earners.append({
            "chain": "polygon",
            "address": addr,
            "contract": top_to,
            "method": ("selector %s（router %s への反復スワップ。送信者の ERC20 純増×llama 実価格"
                       " − 送ったネイティブ − 実測ガス）" % (top_sel, ROUTER)),
            "count_24h": int(round(a["n"] * scale)),
            "est_profit_usd_24h": round(est, 4),
            "gas_usd_avg": round(sum(a["gas"]) / len(a["gas"]), 6) if a["gas"] else 0.0,
            "speed_race": "unknown",
            "evidence_tx": a["hashes"][:5],
        })
    earners.sort(key=lambda e: -e["est_profit_usd_24h"])
    earners = earners[:10]
    total = round(sum(e["est_profit_usd_24h"] for e in earners), 6)

    cum["opportunities"] += len(earners)
    cum["est_net_usd"] = round(cum["est_net_usd"] + total, 6)
    cum["positive"] += len(earners)
    cum["errors"] += errors

    return {
        "errors": errors,
        "chain": "polygon",
        "blocks": [lo, head],
        "window_sec": window,
        "scale_24h": round(scale, 2),
        "txs_seen": len(txs),
        "senders": len(by),
        "receipts": len(measured),
        "native_price_usd": native,
        "earners": earners,
        "opportunities": len(earners),
        "est_net_usd": total,
        "positive": len(earners),
        "excluded": {"unpriced": unpriced, "negative": neg, "errors": errors},
        "cum": cum,
        "sec": round(time.time() - t0, 2),
    }

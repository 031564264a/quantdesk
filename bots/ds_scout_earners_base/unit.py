"""ds_scout_earners_base（scout）：Base を research レーンで流し見し、
同じアドレスが「両側（出した Token と受け取った Token の両方）」で純増プラスを繰り返しているものだけを拾う。

前の版の症状（notes/earners の 16:50 更新で確認）：
- 0xdeaddead…dead0001（Base のシステムアドレス）を稼ぎ手として 0 ドルで載せていた
- selector 0xa9059cbb（ただの ERC20 transfer）を「利益 -8434 ドル」として載せていた
＝片側入金・システム・単純 transfer を利益と取り違えていた。
直し：one_sided を除外、システムアドレスと predeploy を除外、1 取引 2,000 ドル超を除外、
入と出の両方が priced でプラスのときだけ利益に数える。利益＝両替の純増 − 実測ガス（coins.llama.fi の実価格）。
自己完結。
"""
import time

import requests

INTERVAL_SEC = 600
ENABLED = True
NAME = "ds_scout_earners_base"
RELAY = "http://127.0.0.1:8545"
CHAIN = "base"
CHAIN_TAG = "base"
LOOKBACK = 20
MAX_RECEIPTS = 150
CAP_USD = 2000.0
MIN_CONF = 0.9
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WETH = "0x4200000000000000000000000000000000000006"


def rpc(method, params, timeout=20):
    r = requests.post(f"{RELAY}/research/{CHAIN}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"]))
    return j["result"]


def is_system(addr):
    a = (addr or "").lower()
    if not a or a == "0x0000000000000000000000000000000000000000":
        return True
    if a.startswith("0xdeaddead"):
        return True
    if a.startswith("0x42000000000000000000000000000000000000"):
        return True
    return False


def eth_usd(state):
    c = float(state.get("eth_usd", 0.0) or 0.0)
    if c and time.time() - float(state.get("eth_usd_at", 0) or 0) < 1800:
        return c
    try:
        j = requests.get("https://coins.llama.fi/prices/current/coingecko:ethereum", timeout=15).json()
        p = float(j["coins"]["coingecko:ethereum"]["price"])
        if p > 0:
            state["eth_usd"] = p
            state["eth_usd_at"] = time.time()
            return p
    except Exception:
        pass
    return c


def prices_for(tokens, state):
    cache = state.setdefault("prices", {})
    if len(cache) > 3000:
        cache.clear()
    need = [t for t in tokens if t not in cache]
    for i in range(0, len(need), 20):
        chunk = need[i:i + 20]
        q = ",".join(f"{CHAIN_TAG}:{t}" for t in chunk)
        try:
            j = requests.get(f"https://coins.llama.fi/prices/current/{q}", timeout=15).json()
            got = {}
            for k, v in (j.get("coins") or {}).items():
                addr = k.split(":", 1)[1].lower()
                if float(v.get("confidence", 0) or 0) >= MIN_CONF:
                    got[addr] = (float(v["price"]), int(v.get("decimals", 18)))
                else:
                    got[addr] = None
            for t in chunk:
                cache[t] = got.get(t)
        except Exception:
            for t in chunk:
                cache.setdefault(t, None)
    return cache


def step(state):
    t0 = time.time()
    errors = 0
    e_usd = eth_usd(state)
    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [], "latest": {"status": "no_head"}}
    frm = max(0, head - LOOKBACK + 1)
    txs_seen = 0
    pending = []
    for bn in range(frm, head + 1):
        try:
            blk = rpc("eth_getBlockByNumber", [hex(bn), True])
        except Exception:
            errors += 1
            continue
        if not blk:
            continue
        for tx in blk.get("transactions") or []:
            if not isinstance(tx, dict):
                continue
            txs_seen += 1
            if tx.get("to") is None:
                continue
            try:
                nval = int(tx.get("value", "0x0"), 16)
            except Exception:
                nval = 0
            inp = tx.get("input") or "0x"
            if len(inp) <= 2 and nval == 0:
                continue
            pending.append(tx)
    pending = pending[:MAX_RECEIPTS]

    rows = []
    price_tokens = {WETH}
    for tx in pending:
        sender = (tx.get("from") or "").lower()
        if is_system(sender):
            continue
        try:
            rc = rpc("eth_getTransactionReceipt", [tx["hash"]])
        except Exception:
            errors += 1
            continue
        if not rc:
            continue
        inflow, outflow = {}, {}
        for lg in rc.get("logs") or []:
            tp = lg.get("topics") or []
            if len(tp) < 3 or (tp[0] or "").lower() != TRANSFER:
                continue
            try:
                a_from = "0x" + tp[1][-40:].lower()
                a_to = "0x" + tp[2][-40:].lower()
                data = lg.get("data") or "0x"
                amt = int(data[:66], 16) if len(data) >= 66 else 0
            except Exception:
                continue
            if amt <= 0:
                continue
            tok = (lg.get("address") or "").lower()
            if a_to == sender:
                inflow[tok] = inflow.get(tok, 0) + amt
                price_tokens.add(tok)
            if a_from == sender:
                outflow[tok] = outflow.get(tok, 0) + amt
                price_tokens.add(tok)
        try:
            gp = int(tx.get("gasPrice") or "0x0", 16)
        except Exception:
            gp = 0
        if gp == 0 and rc.get("effectiveGasPrice"):
            try:
                gp = int(rc["effectiveGasPrice"], 16)
            except Exception:
                gp = 0
        try:
            gu = int(rc.get("gasUsed") or "0x0", 16)
        except Exception:
            gu = 0
        gas_usd = (gp * gu) / 1e18 * e_usd
        try:
            nval = int(tx.get("value", "0x0"), 16)
        except Exception:
            nval = 0
        to = (tx.get("to") or "").lower()
        rows.append((sender, to, inflow, outflow, nval, tx["hash"], gas_usd))

    prices = prices_for(price_tokens, state)

    agg = {}
    for sender, to, inflow, outflow, nval, txh, gas_usd in rows:
        in_usd = 0.0
        for tok, amt in inflow.items():
            p = prices.get(tok)
            if p:
                in_usd += amt / (10 ** p[1]) * p[0]
        out_usd = 0.0
        for tok, amt in outflow.items():
            p = prices.get(tok)
            if p:
                out_usd += amt / (10 ** p[1]) * p[0]
        out_usd += (nval / 1e18) * e_usd
        if in_usd <= 0 or out_usd <= 0:
            continue
        if in_usd > CAP_USD:
            continue
        profit = in_usd - out_usd - gas_usd
        a = agg.setdefault(sender, {"count": 0, "profit": 0.0, "gas": 0.0, "ev": [], "tos": {}})
        a["count"] += 1
        a["profit"] += profit
        a["gas"] += gas_usd
        a["tos"][to] = a["tos"].get(to, 0) + 1
        if len(a["ev"]) < 3:
            a["ev"].append(txh)

    obs_sec = max(2, (head - frm + 1) * 2)
    factor = min(60.0, 86400.0 / obs_sec)
    earners = []
    for addr, a in agg.items():
        if a["count"] < 2 or a["profit"] <= 0:
            continue
        contract = max(a["tos"].items(), key=lambda kv: kv[1])[0] if a["tos"] else None
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": contract,
            "method": "two-sided ERC20 純増 − 実測ガス（片側・システム・大型は除外）",
            "count_24h": int(round(a["count"] * factor)),
            "est_profit_usd_24h": round(a["profit"] * factor, 4),
            "gas_usd_avg": round(a["gas"] / a["count"], 6),
            "speed_race": "unknown",
            "evidence_tx": a["ev"],
        })
    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]
    return {
        "errors": errors,
        "opportunities": len(earners),
        "est_net_usd": round(sum(e["est_profit_usd_24h"] for e in earners), 4),
        "positive": sum(1 for e in earners if e["est_profit_usd_24h"] > 0),
        "earners": earners,
        "latest": {
            "head": head, "from_block": frm, "to_block": head,
            "txs_seen": txs_seen, "txs_priced": len(rows),
            "subjects": len(agg), "earners_listed": len(earners),
            "eth_usd": round(e_usd, 2), "obs_sec": round(time.time() - t0, 2),
        },
    }

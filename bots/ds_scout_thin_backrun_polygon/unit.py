"""ds_scout_thin_backrun_polygon（runner の単位）：Polygon の Uniswap V2 系プールで、
価格が大きく歪んだ直後（同じ〜5 ブロック以内）に同じプールで逆方向に Swap して戻している
送信者を探す scout（型：thin-pool-backrun、notes/sources/nomipoyo.md）。

観測だけで、割り込み（フロントラン・サンドイッチ）や取引の送信はしない。自己完結。
"""
import time

import requests

INTERVAL_SEC = 600
ENABLED = True

NAME = "ds_scout_thin_backrun_polygon"
CHAIN = "polygon"
RELAY = "http://127.0.0.1:8545"
URL = f"{RELAY}/research/{CHAIN}"
HEADERS = {"Content-Type": "application/json", "X-QD-Caller": NAME}

SYNC_TOPIC = "0x1c411e9a96e071241c2f21f7726b17ae89e3cab4c78be50e062b03a9fffbbad1"
SWAP_TOPIC = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SEL_TOKEN0 = "0x0dfe1681"
SEL_TOKEN1 = "0xd21220a7"
SEL_DECIMALS = "0x313ce567"

MATIC = "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"
DISTORTION_PCT = 2.0
REVERSION_HORIZON = 5
MAX_STEP_BLOCKS = 300
LOG_CHUNK = 100
MAX_LOGS = 8000
MAX_CANDIDATES = 12
MAX_POOL_CACHE = 2000
MAX_EVENTS = 2000
MAX_AGE_SEC = 86400
MIN_EVENT_USD = 0.05
MIN_EVENTS = 2

_rpc_id = [0]


def rpc(method, params=None, timeout=30):
    _rpc_id[0] += 1
    r = requests.post(
        URL,
        json={"jsonrpc": "2.0", "id": _rpc_id[0], "method": method, "params": params or []},
        headers=HEADERS,
        timeout=timeout,
    )
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def eth_call(to, data, block="latest"):
    res = rpc("eth_call", [{"to": to, "data": data}, block])
    if not res or not isinstance(res, str) or not res.startswith("0x"):
        raise ValueError("bad eth_call result")
    return res


def token_info(pool, tokens, err):
    t = tokens.get(pool)
    if t:
        return t
    try:
        raw0 = eth_call(pool, SEL_TOKEN0)
        raw1 = eth_call(pool, SEL_TOKEN1)
        t0 = "0x" + raw0.replace("0x", "")[-40:].lower()
        t1 = "0x" + raw1.replace("0x", "")[-40:].lower()
        d0 = int(eth_call(t0, SEL_DECIMALS), 16)
        d1 = int(eth_call(t1, SEL_DECIMALS), 16)
        t = [t0, t1, d0, d1]
        tokens[pool] = t
        return t
    except Exception:
        err[0] += 1
        return None


def llama_prices(addrs):
    keys = sorted({a.lower() for a in addrs if a})
    if not keys:
        return {}
    url = "https://coins.llama.fi/prices/current/" + ",".join("polygon:" + a for a in keys)
    try:
        j = requests.get(url, timeout=20).json()
    except Exception:
        return {}
    out = {}
    for k, v in (j.get("coins") or {}).items():
        try:
            out[k.split(":", 1)[1].lower()] = float(v["price"])
        except Exception:
            continue
    return out


def step(state):
    err = [0]
    now = time.time()
    out = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "earners": []}

    try:
        head = int(rpc("eth_blockNumber"), 16)
    except Exception:
        out["errors"] = 1
        return out

    last = state.get("last") if isinstance(state.get("last"), dict) else {}
    tokens = state.get("tokens") if isinstance(state.get("tokens"), dict) else {}
    pending = state.get("pending") if isinstance(state.get("pending"), list) else []
    hist = [e for e in (state.get("hist") or []) if isinstance(e, dict) and e.get("ts", 0) >= now - MAX_AGE_SEC]

    nxt = state.get("next_block")
    if not isinstance(nxt, int):
        nxt = max(0, head - MAX_STEP_BLOCKS + 1)
    if nxt > head:
        out["head"] = head
        out["next_block"] = nxt
        out["idle"] = True
        return out
    if head - nxt > 200000:
        nxt = head - 999
    end = min(head, nxt + MAX_STEP_BLOCKS - 1)

    logs = []
    scanned_end = nxt - 1
    a = nxt
    getlogs_failed = False
    while a <= end:
        b = min(end, a + LOG_CHUNK - 1)
        try:
            part = rpc("eth_getLogs", [{"fromBlock": hex(a), "toBlock": hex(b), "topics": [SYNC_TOPIC]}]) or []
        except Exception:
            err[0] += 1
            getlogs_failed = True
            break
        logs.extend(part)
        scanned_end = b
        a = b + 1
        if len(logs) >= MAX_LOGS:
            break

    if getlogs_failed and not logs:
        out["errors"] = err[0]
        out["head"] = head
        out["next_block"] = nxt
        return out

    truncated = len(logs) > MAX_LOGS
    if truncated:
        logs = logs[:MAX_LOGS]

    by_pool = {}
    for lg in logs:
        try:
            p = (lg.get("address") or "").lower()
            data = lg.get("data") or ""
            if not p or len(data) < 130:
                continue
            blk = int(lg["blockNumber"], 16)
            li = int(lg.get("logIndex", "0x0"), 16)
            r0 = int(data[2:66], 16)
            r1 = int(data[66:130], 16)
            tx = (lg.get("transactionHash") or "").lower()
            by_pool.setdefault(p, []).append((blk, li, tx, r0, r1))
        except Exception:
            err[0] += 1

    pend_by_pool = {}
    for pd in pending:
        try:
            if int(pd.get("expire", 0)) >= nxt:
                pend_by_pool.setdefault(pd.get("pool"), []).append(pd)
        except Exception:
            continue

    candidates = []
    distortions = 0
    new_pending = []
    for pool, evs in by_pool.items():
        evs.sort()
        lp = last.get(pool)
        prev = (lp[0], lp[1]) if isinstance(lp, (list, tuple)) and len(lp) >= 2 else None
        plist = list(pend_by_pool.get(pool, []))
        for blk, li, tx, r0, r1 in evs:
            if plist and r0 > 0:
                keep = []
                for pd in plist:
                    if blk > int(pd.get("expire", 0)):
                        continue
                    if tx and tx == pd.get("tx"):
                        keep.append(pd)
                        continue
                    r = r1 / r0
                    fair = float(pd.get("fair", 0.0))
                    dist = float(pd.get("dist", 0.0))
                    move = dist - fair
                    back = r - fair
                    ok = (move > 0 and back <= move * 0.5) or (move < 0 and back >= move * 0.5)
                    if ok:
                        candidates.append({
                            "pool": pool, "block": blk, "tx": tx, "fair": fair,
                            "dist_block": int(pd.get("block", blk)),
                        })
                    else:
                        keep.append(pd)
                plist = keep
            if prev and prev[0] > 0 and prev[1] > 0 and r0 > 0:
                p0 = prev[1] / prev[0]
                p1 = r1 / r0
                chg = (p1 - p0) / p0 * 100.0
                if abs(chg) >= DISTORTION_PCT:
                    distortions += 1
                    if len(plist) < 20:
                        plist.append({
                            "pool": pool, "block": blk, "tx": tx, "fair": p0, "dist": p1,
                            "expire": blk + REVERSION_HORIZON,
                        })
            prev = (r0, r1)
        if prev:
            last[pool] = [prev[0], prev[1], scanned_end]
        for pd in plist:
            new_pending.append(pd)

    for pool, pl in pend_by_pool.items():
        if pool not in by_pool:
            for pd in pl:
                new_pending.append(pd)

    state["pending"] = new_pending[-1500:]
    if len(last) > MAX_POOL_CACHE:
        cut = scanned_end - 5000
        pruned = {k: v for k, v in last.items() if isinstance(v, (list, tuple)) and len(v) >= 3 and v[2] >= cut}
        if not pruned:
            pruned = dict(list(last.items())[-MAX_POOL_CACHE:])
        last = pruned if len(pruned) <= MAX_POOL_CACHE else dict(list(pruned.items())[-MAX_POOL_CACHE:])
    state["last"] = last

    seen = set()
    cand_info = []
    tokens_needed = {MATIC}
    for c in candidates:
        key = (c["pool"], c["tx"])
        if key in seen:
            continue
        seen.add(key)
        if len(cand_info) >= MAX_CANDIDATES:
            break
        ti = token_info(c["pool"], tokens, err)
        if not ti:
            continue
        c["ti"] = ti
        tokens_needed.add(ti[0])
        tokens_needed.add(ti[1])
        cand_info.append(c)

    prices = llama_prices(tokens_needed)

    opportunities = 0
    net_sum = 0.0
    positive = 0
    priced = 0
    for c in cand_info:
        try:
            t0, t1, d0, d1 = c["ti"]
            block_hex = hex(int(c["block"]))
            sw = rpc("eth_getLogs", [{"address": c["pool"], "fromBlock": block_hex, "toBlock": block_hex,
                                      "topics": [SWAP_TOPIC]}]) or []
            match = None
            for lg in sw:
                if (lg.get("transactionHash") or "").lower() == c["tx"]:
                    match = lg
                    break
            if match is None:
                continue
            data = match.get("data") or ""
            if len(data) < 258:
                continue
            a0in = int(data[2:66], 16)
            a1in = int(data[66:130], 16)
            a0out = int(data[130:194], 16)
            a1out = int(data[194:258], 16)
            if not ((a0in > 0 and a1out > 0) or (a1in > 0 and a0out > 0)):
                continue
            fair_raw = float(c.get("fair", 0.0))
            if fair_raw <= 0:
                continue
            f_human = fair_raw * (10 ** (d0 - d1))
            if f_human <= 0:
                continue
            a0in_h = a0in / (10 ** d0)
            a1in_h = a1in / (10 ** d1)
            a0out_h = a0out / (10 ** d0)
            a1out_h = a1out / (10 ** d1)
            if a0in > 0 and a1out > 0:
                profit_t1 = a1out_h - a0in_h * f_human
            else:
                profit_t1 = a0out_h * f_human - a1in_h
            profit_t0 = profit_t1 / f_human
            p0 = prices.get(t0)
            p1 = prices.get(t1)
            if p1 is not None:
                profit_usd = profit_t1 * p1
            elif p0 is not None:
                profit_usd = profit_t0 * p0
            else:
                continue
            txj = rpc("eth_getTransactionByHash", [c["tx"]]) or {}
            sender = (txj.get("from") or "").lower()
            if not sender:
                continue
            gas_usd = 0.0
            try:
                rcpt = rpc("eth_getTransactionReceipt", [c["tx"]]) or {}
                gu = int(rcpt.get("gasUsed", "0x0"), 16)
                egp = int(rcpt.get("effectiveGasPrice", "0x0"), 16)
                mp = prices.get(MATIC)
                if mp:
                    gas_usd = (gu * egp / 1e18) * mp
            except Exception:
                err[0] += 1
            net = profit_usd - gas_usd
            priced += 1
            opportunities += 1
            net_sum += net
            if net > 0:
                positive += 1
            if net >= MIN_EVENT_USD:
                hist.append({
                    "ts": now,
                    "a": sender,
                    "p": c["pool"],
                    "pr": round(net, 4),
                    "g": round(gas_usd, 6),
                    "tx": c["tx"],
                    "gap": int(c["block"]) - int(c.get("dist_block", c["block"])),
                })
        except Exception:
            err[0] += 1
            continue

    if len(hist) > MAX_EVENTS:
        hist = hist[-MAX_EVENTS:]
    state["hist"] = hist
    if len(tokens) > 600:
        tokens = dict(list(tokens.items())[-600:])
    state["tokens"] = tokens

    agg = {}
    for e in hist:
        a = e.get("a")
        if not a:
            continue
        d = agg.setdefault(a, {"count": 0, "profit": 0.0, "gas": 0.0, "txs": [], "pool": None, "gaps": []})
        d["count"] += 1
        d["profit"] += float(e.get("pr", 0.0))
        d["gas"] += float(e.get("g", 0.0))
        if len(d["txs"]) < 5:
            d["txs"].append(e.get("tx"))
        if e.get("p"):
            d["pool"] = e.get("p")
        if len(d["gaps"]) < 20:
            d["gaps"].append(int(e.get("gap", 9)))
    earners = []
    for a, d in agg.items():
        if d["count"] < MIN_EVENTS:
            continue
        earners.append({
            "chain": CHAIN,
            "address": a,
            "contract": d["pool"],
            "method": ("thin-pool backrun: V2 Sync の %.1f%% 以上の価格歪み直後に同一プールで逆方向 Swap"
                       "（歪み前価格を fair にして推定）" % DISTORTION_PCT),
            "count_24h": d["count"],
            "est_profit_usd_24h": round(d["profit"], 4),
            "gas_usd_avg": round(d["gas"] / max(1, d["count"]), 6),
            "speed_race": "yes" if any(g <= 1 for g in d["gaps"]) else "no",
            "evidence_tx": d["txs"],
        })
    earners.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]

    if scanned_end >= nxt:
        state["next_block"] = scanned_end + 1

    out.update({
        "errors": err[0],
        "head": head,
        "blocks_scanned": max(0, scanned_end - nxt + 1),
        "logs_seen": len(logs),
        "truncated": truncated,
        "pools_seen": len(by_pool),
        "distortions": distortions,
        "reversion_candidates": len(candidates),
        "priced": priced,
        "unpriced": max(0, len(cand_info) - priced),
        "opportunities": opportunities,
        "est_net_usd": round(net_sum, 4),
        "positive": positive,
        "earners_count": len(earners),
        "earners": earners,
        "next_block": state.get("next_block", nxt),
    })
    return out

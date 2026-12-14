"""ds_scout_thin_backrun_unichain（scout）

型：thin-pool-backrun（notes/sources/nomipoyo.md、試験中）。
Unichain の Uniswap V2/V3 系 Swap ログを research レーンの中継から読み、同じ (ブロック, プール) で
逆向きの別取引が続くものを「大口の直後のバックラン」候補とする。候補の tx を receipt で確かめ、
トークン価格（DexScreener）と実測ガス（gasUsed × effectiveGasPrice）で純益を出し、
1 件 0.05 ドル以上が同じ送信者で 2 回以上あるものだけを earners に載せる。
送信・署名はしない。自己完結。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

CHAIN = "unichain"
RELAY = "http://127.0.0.1:8545/research/unichain"
CALLER = "ds_scout_thin_backrun_unichain"

V2_SWAP = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
V3_SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
WETH = "0x4200000000000000000000000000000000000006"

SCAN_BLOCKS = 600
CHUNK = 100
MAX_LOGS = 4000
MAX_TXS = 20
MIN_PROFIT_USD = 0.05
MIN_COUNT = 2
DAY_SEC = 86400
PRICE_TTL = 900
NEW_POOL_LIMIT = 15
NEW_PRICE_LIMIT = 12
TIME_BUDGET = 42.0

_id = [0]


def rpc(method, params):
    _id[0] += 1
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": _id[0], "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=20)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:140])
    return j.get("result")


def swap_logs(frm, to):
    p = {"fromBlock": hex(frm), "toBlock": hex(to), "topics": [[V2_SWAP, V3_SWAP]]}
    try:
        return rpc("eth_getLogs", [p]) or []
    except Exception:
        out = []
        for t in (V2_SWAP, V3_SWAP):
            out.extend(rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "topics": [t]}]) or [])
        return out


def _words(data, n):
    h = data[2:] if data.startswith("0x") else data
    if len(h) < 64 * n:
        return None
    try:
        return [int(h[64 * i:64 * (i + 1)], 16) for i in range(n)]
    except ValueError:
        return None


def _s256(x):
    return x - (1 << 256) if x >= (1 << 255) else x


def parse_swap(log):
    topics = log.get("topics") or []
    if not topics:
        return None
    t0 = (topics[0] or "").lower()
    data = log.get("data") or "0x"
    if t0 == V2_SWAP:
        w = _words(data, 4)
        if not w:
            return None
        d0, d1 = w[2] - w[0], w[3] - w[1]
        ver = 2
    elif t0 == V3_SWAP:
        w = _words(data, 5)
        if not w:
            return None
        d0, d1 = -_s256(w[0]), -_s256(w[1])
        ver = 3
    else:
        return None
    try:
        block = int(log["blockNumber"], 16)
        idx = int(log.get("logIndex") or "0x0", 16)
    except Exception:
        return None
    pool = (log.get("address") or "").lower()
    tx = (log.get("transactionHash") or "").lower()
    if not pool or not tx:
        return None
    return {"pool": pool, "block": block, "tx": tx, "idx": idx, "d0": d0, "d1": d1, "v": ver}


def fetch_price(token, cache):
    c = cache.get(token)
    if c and time.time() - c.get("ts", 0) < PRICE_TTL:
        return c.get("usd")
    try:
        j = requests.get("https://api.dexscreener.com/latest/dex/tokens/" + token, timeout=12).json()
    except Exception:
        return None
    pairs = j.get("pairs") or []
    same = [p for p in pairs if str(p.get("chainId")) == "130"]
    use = same if same else pairs
    best, best_liq = None, -1.0
    for p in use:
        try:
            liq = float(((p.get("liquidity") or {}).get("usd")) or 0)
        except Exception:
            liq = 0.0
        if liq <= 0:
            continue
        base = ((p.get("baseToken") or {}).get("address") or "").lower()
        quote = ((p.get("quoteToken") or {}).get("address") or "").lower()
        usd = None
        try:
            if base == token:
                usd = float(p.get("priceUsd"))
            elif quote == token:
                pn = float(p.get("priceNative") or 0)
                if pn > 0:
                    usd = float(p.get("priceUsd")) / pn
        except Exception:
            usd = None
        if usd and usd > 0 and liq > best_liq:
            best, best_liq = usd, liq
    if best is None:
        return None
    cache[token] = {"usd": best, "ts": time.time()}
    return best


def get_price(token, st, budget):
    c = st["prices"].get(token)
    if c and time.time() - c.get("ts", 0) < PRICE_TTL:
        return c.get("usd")
    if budget[0] <= 0:
        return None
    budget[0] -= 1
    return fetch_price(token, st["prices"])


def eth_call_data(to, data):
    res = rpc("eth_call", [{"to": to, "data": data}, "latest"])
    if not res or len(res) < 42:
        raise RuntimeError("short eth_call")
    return res


def call_addr(to, data):
    return ("0x" + eth_call_data(to, data)[-40:]).lower()


def call_int(to, data):
    return int(eth_call_data(to, data), 16)


def pool_tokens(pool, st, budget):
    p = st["pools"].get(pool)
    if p:
        return p
    if budget[0] <= 0:
        return None
    budget[0] -= 1
    try:
        t0 = call_addr(pool, "0x0dfe1681")
        t1 = call_addr(pool, "0xd21220a7")
    except Exception:
        return None
    if t0 == t1:
        return None
    st["pools"][pool] = [t0, t1]
    return [t0, t1]


def token_decimals(token, st):
    d = st["decimals"].get(token)
    if d is not None:
        return d
    try:
        d = call_int(token, "0x313ce567")
    except Exception:
        return None
    if d is None or d < 0 or d > 36:
        return None
    st["decimals"][token] = d
    return d


def _dir(s):
    if s["d0"] > 0:
        return 1
    if s["d0"] < 0:
        return -1
    if s["d1"] > 0:
        return 1
    if s["d1"] < 0:
        return -1
    return 0


def step(state):
    t_start = time.time()
    st = state
    st.setdefault("pools", {})
    st.setdefault("decimals", {})
    st.setdefault("prices", {})
    st.setdefault("events", [])

    errors = 0
    now = time.time()
    st["events"] = [e for e in st["events"] if now - float(e.get("ts", 0)) < DAY_SEC][-2000:]

    out = {"chain": CHAIN, "earners": [], "earners_count": 0, "blocks_scanned": 0, "logs_seen": 0,
           "pools_seen": 0, "distortions": 0, "backruns": 0, "unpriced": 0,
           "excluded_single": 0, "excluded_small": 0, "native_price_usd": None, "skipped_blocks": 0}

    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [], "earners_count": 0, "chain": CHAIN}

    start = max(0, head - SCAN_BLOCKS + 1)
    prev = st.get("last_block")
    if isinstance(prev, int) and prev < head:
        if prev + 1 > start:
            start = prev + 1
        else:
            out["skipped_blocks"] = start - (prev + 1)
    st["last_block"] = head

    logs = []
    frm = start
    while frm <= head and len(logs) < MAX_LOGS:
        to = min(head, frm + CHUNK - 1)
        try:
            logs.extend(swap_logs(frm, to))
            out["blocks_scanned"] += to - frm + 1
        except Exception:
            errors += 1
        frm = to + 1
        if time.time() - t_start > 25:
            break
    out["logs_seen"] = len(logs)

    swaps = []
    for lg in logs:
        p = parse_swap(lg)
        if p:
            swaps.append(p)
    out["pools_seen"] = len({s["pool"] for s in swaps})

    groups = {}
    for s in swaps:
        groups.setdefault((s["block"], s["pool"]), []).append(s)

    candidates = []
    for g in groups.values():
        g.sort(key=lambda x: x["idx"])
        for i in range(1, len(g)):
            a, b = g[i - 1], g[i]
            da, db = _dir(a), _dir(b)
            if da == 0 or db == 0 or da == db:
                continue
            if a["tx"] == b["tx"]:
                continue
            candidates.append(b)
    out["distortions"] = len(candidates)

    cand = []
    seen = set()
    for c in sorted(candidates, key=lambda x: (-x["block"], -x["idx"])):
        k = (c["tx"], c["pool"], c["block"])
        if k in seen:
            continue
        seen.add(k)
        cand.append(c)

    native_px = fetch_price(WETH, st["prices"])
    out["native_price_usd"] = native_px

    pool_budget = [NEW_POOL_LIMIT]
    price_budget = [NEW_PRICE_LIMIT]
    run_backruns = 0
    run_net = 0.0
    run_pos = 0
    processed = 0

    for c in cand:
        if processed >= MAX_TXS or time.time() - t_start > TIME_BUDGET:
            break
        dup = False
        for e in st["events"]:
            if e.get("tx") == c["tx"] and e.get("pool") == c["pool"] and e.get("block") == c["block"]:
                dup = True
                break
        if dup:
            continue
        toks = pool_tokens(c["pool"], st, pool_budget)
        if not toks:
            errors += 1
            continue
        t0, t1 = toks
        d0 = token_decimals(t0, st)
        d1 = token_decimals(t1, st)
        p0 = get_price(t0, st, price_budget)
        p1 = get_price(t1, st, price_budget)
        processed += 1

        usd = None
        if d0 is not None and d1 is not None and p0 and p1:
            usd = c["d0"] * p0 / (10 ** d0) + c["d1"] * p1 / (10 ** d1)

        sender, contract, gas_usd = None, "", None
        try:
            tx = rpc("eth_getTransactionByHash", [c["tx"]])
            if tx:
                sender = (tx.get("from") or "").lower()
                contract = (tx.get("to") or "").lower()
            rc = rpc("eth_getTransactionReceipt", [c["tx"]])
            if rc and sender:
                gu = int(rc.get("gasUsed") or "0x0", 16)
                gp = rc.get("effectiveGasPrice") or (tx or {}).get("gasPrice") or "0x0"
                if native_px:
                    gas_usd = gu * int(gp, 16) / 1e18 * native_px
        except Exception:
            errors += 1

        if not sender:
            continue
        if usd is None or gas_usd is None:
            out["unpriced"] += 1
            continue

        net = usd - gas_usd
        good = net >= MIN_PROFIT_USD
        if not good:
            out["excluded_small"] += 1
        out["backruns"] += 1
        run_backruns += 1
        run_net += net
        if net > 0:
            run_pos += 1
        st["events"].append({"a": sender, "c": contract, "tx": c["tx"], "pool": c["pool"],
                             "block": c["block"], "usd": round(net, 6), "gas": round(gas_usd, 6),
                             "good": bool(good), "ts": time.time()})

    agg = {}
    for e in st["events"]:
        a = agg.setdefault(e["a"], {"count": 0, "profit": 0.0, "gas": [], "tx": [], "contract": ""})
        a["profit"] += float(e.get("usd") or 0.0)
        if e.get("gas") is not None:
            a["gas"].append(float(e["gas"]))
        if e.get("good"):
            a["count"] += 1
            if len(a["tx"]) < 3 and e["tx"] not in a["tx"]:
                a["tx"].append(e["tx"])
            if e.get("c"):
                a["contract"] = e["c"]

    earners = []
    for addr, a in agg.items():
        if a["count"] < MIN_COUNT:
            if a["count"] >= 1:
                out["excluded_single"] += 1
            continue
        avg_gas = sum(a["gas"]) / len(a["gas"]) if a["gas"] else None
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": a["contract"],
            "method": "thin-pool backrun: 同じブロック・同じプールで直前の逆向き Swap の直後に逆方向の Swap（Uniswap V2/V3 系、実測ガス控除）",
            "count_24h": a["count"],
            "est_profit_usd_24h": round(a["profit"], 4),
            "gas_usd_avg": round(avg_gas, 6) if avg_gas is not None else None,
            "speed_race": "yes",
            "evidence_tx": a["tx"],
        })
    earners.sort(key=lambda x: -x["est_profit_usd_24h"])
    out["earners"] = earners[:10]
    out["earners_count"] = len(earners)

    res = dict(out)
    res["errors"] = errors
    res["opportunities"] = run_backruns
    res["est_net_usd"] = round(run_net, 6)
    res["positive"] = run_pos
    return res

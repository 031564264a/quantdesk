"""ds_scout_thin_backrun_plasma（scout）：Plasma の薄いプールで、同一ブロック内に逆方向の Swap（バックラン）を
送る tx 送信者を探す。型は thin-pool-backrun（notes/sources/nomipoyo.md）。自己完結。
"""
import time

import requests

INTERVAL_SEC = 600
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_thin_backrun_plasma"
CHAIN = "plasma"
WINDOW_BLOCKS = 300
BLOCK_SEC = 1.0
MAX_BLOCKS_PER_GETLOGS = 150
MAX_CANDS = 40

V2_TOPIC = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
V3_TOPIC = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
# plasma の WXPL 候補（ds_scout_bridged_lag_plasma の top_tokens にあったアドレス）。取れなければガス換算は 0。
NATIVE_WRAPPED = "0x6100e367285b01f48d07953803a2d8dca5d19873"


def rpc(method, params, timeout=20):
    r = requests.post(
        f"{RELAY}/research/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:120])
    return j["result"]


def get_logs(topic, from_b, to_b, err_counter):
    out = []
    start = from_b
    while start <= to_b:
        end = min(to_b, start + MAX_BLOCKS_PER_GETLOGS - 1)
        got = None
        for _ in range(2):
            try:
                got = rpc("eth_getLogs", [{"fromBlock": hex(start), "toBlock": hex(end), "topics": [topic]}])
                break
            except Exception:
                got = None
        if got is not None:
            out.extend(got)
        elif end > start:
            mid = (start + end) // 2
            for a, b in ((start, mid), (mid + 1, end)):
                try:
                    out.extend(rpc("eth_getLogs", [{"fromBlock": hex(a), "toBlock": hex(b), "topics": [topic]}]))
                except Exception:
                    err_counter[0] += 1
        else:
            err_counter[0] += 1
        start = end + 1
    return out


def _words(data):
    if not data:
        return []
    h = data[2:] if data.startswith("0x") else data
    return [int(h[i:i + 64], 16) for i in range(0, len(h) - 63, 64)]


def _signed(x):
    return x - (1 << 256) if x >= (1 << 255) else x


def _addr(result):
    h = result[2:] if result.startswith("0x") else result
    return "0x" + h[-40:].lower()


def _uint(result):
    h = result[2:] if result.startswith("0x") else result
    return int(h, 16) if h else 0


def parse_log(lg, kind):
    try:
        blk = int(lg["blockNumber"], 16)
        idx = int(lg["logIndex"], 16)
        pool = lg["address"].lower()
        txh = lg["transactionHash"].lower()
        w = _words(lg.get("data", ""))
    except Exception:
        return None
    if kind == "v2":
        if len(w) < 4:
            return None
        a0in, a1in, a0out, a1out = w[0], w[1], w[2], w[3]
        if a0out > 0 and a0in == 0:
            d = 1
        elif a0in > 0 and a0out == 0:
            d = -1
        else:
            return None
        return {"type": "v2", "block": blk, "idx": idx, "pool": pool, "tx": txh, "dir": d,
                "v2": (a0in, a1in, a0out, a1out)}
    if len(w) < 5:
        return None
    a0 = _signed(w[0])
    a1 = _signed(w[1])
    if a0 < 0:
        d = 1
    elif a0 > 0:
        d = -1
    else:
        return None
    return {"type": "v3", "block": blk, "idx": idx, "pool": pool, "tx": txh, "dir": d, "v3": (a0, a1)}


def fetch_pool_meta(pool):
    try:
        t0 = _addr(rpc("eth_call", [{"to": pool, "data": "0x0dfe1681"}, "latest"]))
        t1 = _addr(rpc("eth_call", [{"to": pool, "data": "0xd21220a7"}, "latest"]))
    except Exception:
        return None
    d0 = d1 = 18
    try:
        d0 = _uint(rpc("eth_call", [{"to": t0, "data": "0x313ce567"}, "latest"])) or 18
    except Exception:
        pass
    try:
        d1 = _uint(rpc("eth_call", [{"to": t1, "data": "0x313ce567"}, "latest"])) or 18
    except Exception:
        pass
    return {"t0": t0, "t1": t1, "d0": d0, "d1": d1}


def fetch_prices(tokens):
    out = {}
    lst = sorted(t for t in tokens if t)
    for i in range(0, len(lst), 50):
        chunk = lst[i:i + 50]
        q = ",".join(f"plasma:{t}" for t in chunk)
        try:
            r = requests.get("https://coins.llama.fi/prices/current/" + q, timeout=20).json()
            for k, v in (r.get("coins") or {}).items():
                a = k.split(":", 1)[-1].lower()
                if isinstance(v, dict) and v.get("price"):
                    out[a] = float(v["price"])
        except Exception:
            continue
    return out


def compute_gross(entry, meta, prices):
    if entry["type"] == "v2":
        a0in, a1in, a0out, a1out = entry["v2"]
        if entry["dir"] == 1:
            got = a0out / (10 ** meta["d0"])
            paid = a1in / (10 ** meta["d1"])
            p_got, p_paid = prices.get(meta["t0"]), prices.get(meta["t1"])
        else:
            got = a1out / (10 ** meta["d1"])
            paid = a0in / (10 ** meta["d0"])
            p_got, p_paid = prices.get(meta["t1"]), prices.get(meta["t0"])
    else:
        a0, a1 = entry["v3"]
        if entry["dir"] == 1:
            got = (-a0) / (10 ** meta["d0"])
            paid = a1 / (10 ** meta["d1"])
            p_got, p_paid = prices.get(meta["t0"]), prices.get(meta["t1"])
        else:
            got = (-a1) / (10 ** meta["d1"])
            paid = a0 / (10 ** meta["d0"])
            p_got, p_paid = prices.get(meta["t1"]), prices.get(meta["t0"])
    if not p_got or not p_paid:
        return None
    return got * p_got - paid * p_paid


def step(state):
    t_start = time.time()
    err = [0]
    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "head_block": state.get("last_head"), "elapsed_sec": round(time.time() - t_start, 2)}
    state["last_head"] = head

    from_b = max(0, head - WINDOW_BLOCKS + 1)
    to_b = head
    window_sec = float((to_b - from_b + 1) * BLOCK_SEC)
    if window_sec <= 0:
        window_sec = float(WINDOW_BLOCKS * BLOCK_SEC)
    scale = 86400.0 / window_sec

    v2 = get_logs(V2_TOPIC, from_b, to_b, err)
    v3 = get_logs(V3_TOPIC, from_b, to_b, err)

    entries = []
    for lg in v2:
        e = parse_log(lg, "v2")
        if e:
            entries.append(e)
    for lg in v3:
        e = parse_log(lg, "v3")
        if e:
            entries.append(e)

    groups = {}
    for e in entries:
        groups.setdefault((e["block"], e["pool"]), []).append(e)
    cands = []
    for _, lst in groups.items():
        if len(lst) < 2:
            continue
        lst.sort(key=lambda x: x["idx"])
        for i in range(1, len(lst)):
            if lst[i]["dir"] != lst[i - 1]["dir"]:
                cands.append((lst[i - 1], lst[i]))
    cands.sort(key=lambda p: (p[1]["block"], p[1]["idx"]), reverse=True)
    if len(cands) > MAX_CANDS:
        cands = cands[:MAX_CANDS]

    pool_meta = state.setdefault("pool_meta", {})
    if len(pool_meta) > 400:
        pool_meta.clear()
    pools_needed = set(c[1]["pool"] for c in cands)
    for p in pools_needed:
        if p not in pool_meta:
            m = fetch_pool_meta(p)
            if m:
                pool_meta[p] = m

    tokens = set()
    for p in pools_needed:
        m = pool_meta.get(p)
        if m:
            tokens.add(m["t0"])
            tokens.add(m["t1"])
    if NATIVE_WRAPPED:
        tokens.add(NATIVE_WRAPPED)
    prices = fetch_prices(tokens)
    native_price = prices.get(NATIVE_WRAPPED) if NATIVE_WRAPPED else None

    tx_from_cache = {}

    def get_from(h):
        if h in tx_from_cache:
            return tx_from_cache[h]
        frm = ""
        try:
            tx = rpc("eth_getTransactionByHash", [h])
            if tx:
                frm = (tx.get("from") or "").lower()
        except Exception:
            frm = ""
        tx_from_cache[h] = frm
        return frm

    results = []
    stopped = False
    for prev, cur in cands:
        if time.time() - t_start > 50:
            stopped = True
            break
        pool = cur["pool"]
        meta = pool_meta.get(pool)
        if not meta:
            continue
        fp = get_from(prev["tx"])
        fc = get_from(cur["tx"])
        if not fp or not fc or fp == fc:
            continue
        try:
            receipt = rpc("eth_getTransactionReceipt", [cur["tx"]])
        except Exception:
            err[0] += 1
            continue
        if not receipt:
            continue
        try:
            if int(receipt.get("status", "0x1"), 16) == 0:
                continue
            gas_used = int(receipt.get("gasUsed") or "0x0", 16)
            gp_s = receipt.get("effectiveGasPrice") or receipt.get("gasPrice") or "0x0"
            gp = int(gp_s, 16)
        except Exception:
            continue
        gas_usd = (gas_used * gp / 1e18) * native_price if (native_price and gp) else 0.0
        gross = compute_gross(cur, meta, prices)
        if gross is None:
            continue
        net = gross - gas_usd
        results.append({"from": fc, "pool": pool, "tx": cur["tx"], "net": net, "gas": gas_usd})

    agg = {}
    for r in results:
        a = agg.setdefault(r["from"], {"count": 0, "net": 0.0, "gas": [], "txs": [], "pools": {}})
        a["count"] += 1
        a["net"] += r["net"]
        a["gas"].append(r["gas"])
        a["txs"].append(r["tx"])
        a["pools"][r["pool"]] = a["pools"].get(r["pool"], 0) + 1

    earners = []
    for addr, a in agg.items():
        top_pool = max(a["pools"].items(), key=lambda kv: kv[1])[0]
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": top_pool,
            "method": "thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window " + str(WINDOW_BLOCKS) + " blocks・" + str(int(window_sec)) + " 秒、×" + str(round(scale, 1)) + " で 24 時間換算）",
            "count_24h": round(a["count"] * scale, 2),
            "est_profit_usd_24h": round(a["net"] * scale, 4),
            "gas_usd_avg": round(sum(a["gas"]) / len(a["gas"]), 6) if a["gas"] else 0.0,
            "speed_race": "yes",
            "evidence_tx": a["txs"][:3],
            "count_window": a["count"],
            "est_profit_usd_window": round(a["net"], 6),
            "window_blocks": WINDOW_BLOCKS,
            "window_sec": window_sec,
        })
    earners.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]

    total_net = sum(r["net"] for r in results)
    n_pos = sum(1 for r in results if r["net"] > 0)
    return {
        "opportunities": len(results),
        "est_net_usd": round(total_net, 6),
        "positive": n_pos,
        "errors": err[0],
        "earners": earners,
        "head_block": head,
        "window_blocks": WINDOW_BLOCKS,
        "window_sec": window_sec,
        "scale_to_24h": round(scale, 2),
        "v2_logs": len(v2),
        "v3_logs": len(v3),
        "swap_entries": len(entries),
        "backrun_pairs": len(cands),
        "processed_txs": len(results),
        "stopped_early": stopped,
        "native_price_found": bool(native_price),
        "elapsed_sec": round(time.time() - t_start, 2),
    }

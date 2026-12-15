"""ds_scout_thin_backrun_ethereum: Ethereum 本体の Uniswap V2 系 Swap ログから
同一ブロック・同一プールで逆方向の 2 本目の Swap（thin-pool backrun）を拾い、
送信者または呼び出し先の契約が繰り返しプラスになっている相手を notes/earners 用に返す scout。

- 読むのは中継 http://127.0.0.1:8545/research/ethereum だけ（X-QD-Caller で名乗る）。
- 価格は coins.llama.fi（DefiLlama）の実価格。ガスは receipt の実測（gasUsed × effectiveGasPrice）。
- 本人（earner）の推定利益は earners にだけ入れ、est_net_usd（当方の成績）には入れない。
- 署名・送信・ファイル操作はしない。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/research/ethereum"
CALLER = "ds_scout_thin_backrun_ethereum"

SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"

INIT_BLOCKS = 30
MAX_BLOCKS = 100
CHUNK = 25
MAX_CANDIDATES = 40
DAY = 86400
TIME_BUDGET = 48.0
PRICE_TTL = 900


def _rpc(method, params):
    r = requests.post(
        RELAY,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=25,
    )
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def _to_int(x):
    if isinstance(x, int):
        return x
    if isinstance(x, str):
        return int(x, 16) if x.startswith("0x") else int(x)
    return 0


def _addr_from_topic(t):
    return "0x" + t[-40:].lower()


def _price(state, token):
    cache = state.setdefault("price_cache", {})
    now = time.time()
    rec = cache.get(token)
    if rec and now - rec[0] < PRICE_TTL:
        return rec[1] if rec[1] > 0 else None
    addrs = [token] if token == WETH else [token, WETH]
    url = "https://coins.llama.fi/prices/current/" + ",".join("ethereum:" + a for a in addrs)
    r = requests.get(url, timeout=20)
    coins = (r.json() or {}).get("coins", {})
    found = {}
    for k, v in coins.items():
        a = k.split(":")[-1].lower()
        p = v.get("price")
        if p:
            found[a] = float(p)
            cache[a] = [now, float(p)]
    for a in addrs:
        if a not in found:
            cache[a] = [now, 0.0]
    p = found.get(token)
    return p if p and p > 0 else None


def _decimals(state, token):
    dec = state.setdefault("decimals", {})
    if token in dec:
        return dec[token]
    d = 18
    try:
        res = _rpc("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        if res and res != "0x":
            v = _to_int(res)
            if 0 <= v <= 36:
                d = v
    except Exception:
        d = 18
    dec[token] = d
    return d


def _pool_tokens(state, pool):
    pc = state.setdefault("pool_tokens", {})
    if pool in pc:
        return pc[pool]
    r0 = _rpc("eth_call", [{"to": pool, "data": "0x0dfe1681"}, "latest"])
    r1 = _rpc("eth_call", [{"to": pool, "data": "0xd21220a7"}, "latest"])
    if not r0 or not r1 or len(r0) < 42 or len(r1) < 42:
        return None
    pair = [_addr_from_topic(r0[-40:]), _addr_from_topic(r1[-40:])]
    pc[pool] = pair
    return pair


def _eval(state, cand):
    errors = 0
    txh = cand["tx"]
    try:
        tx = _rpc("eth_getTransactionByHash", [txh])
    except Exception:
        return None, 1, "tx_error"
    if not tx or not tx.get("to") or not tx.get("from"):
        return None, 0, "no_to"
    try:
        rc = _rpc("eth_getTransactionReceipt", [txh])
    except Exception:
        return None, 1, "rc_error"
    if not rc or rc.get("status") != "0x1":
        return None, 0, "reverted"
    try:
        toks = _pool_tokens(state, cand["pool"])
    except Exception:
        return None, 1, "pool_error"
    if not toks:
        return None, 0, "pool_error"
    t0a, t1a = toks
    from_a = tx["from"].lower()
    to_a = tx["to"].lower()
    delta = {}
    for who in (from_a, to_a):
        delta.setdefault(who, {t0a: 0, t1a: 0})
    for lg in rc.get("logs", []):
        try:
            tps = lg.get("topics") or []
            if len(tps) < 3 or tps[0].lower() != TRANSFER:
                continue
            token = lg["address"].lower()
            if token != t0a and token != t1a:
                continue
            a_from = _addr_from_topic(tps[1])
            a_to = _addr_from_topic(tps[2])
            raw = lg.get("data", "0x")
            val = int(raw, 16) if raw and raw != "0x" else 0
        except Exception:
            errors += 1
            continue
        if a_from in delta:
            delta[a_from][token] -= val
        if a_to in delta:
            delta[a_to][token] += val
    prices = {}
    for t in (t0a, t1a, WETH):
        try:
            p = _price(state, t)
        except Exception:
            p = None
        if p:
            prices[t] = p
    if t0a not in prices or t1a not in prices or WETH not in prices:
        return None, errors, "unpriced"
    dec0 = _decimals(state, t0a)
    dec1 = _decimals(state, t1a)

    def usd_of(who):
        d = delta.get(who) or {}
        return (d.get(t0a, 0) / (10 ** dec0) * prices[t0a]
                + d.get(t1a, 0) / (10 ** dec1) * prices[t1a])

    from_usd = usd_of(from_a)
    to_usd = usd_of(to_a) if to_a != from_a else from_usd
    eth_p = prices[WETH]
    val_eth = _to_int(tx.get("value", "0x0")) / 1e18
    gas_used = _to_int(rc.get("gasUsed", "0x0"))
    gp = rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
    gas_eth = gas_used * _to_int(gp) / 1e18
    net_from = from_usd - val_eth * eth_p - gas_eth * eth_p
    net_to = to_usd
    if to_a != from_a and net_to > net_from and net_to > 0:
        who, contract, net = to_a, to_a, net_to
    elif net_from > 0:
        who, contract, net = from_a, to_a, net_from
    else:
        return None, errors, "no_profit"
    return {
        "address": who,
        "contract": contract,
        "usd": net,
        "gas_usd": gas_eth * eth_p,
        "tx": txh,
        "block": cand["block"],
    }, errors, "profit"


def _block_ts(state, bn, head, cache):
    if bn in cache:
        return cache[bn]
    ts = None
    try:
        b = _rpc("eth_getBlockByNumber", [hex(bn), False])
        if b and b.get("timestamp"):
            ts = _to_int(b["timestamp"])
    except Exception:
        ts = None
    if ts is None:
        ts = int(time.time()) - max(0, head - bn) * 12
    cache[bn] = ts
    return ts


def step(state):
    t0 = time.time()
    errors = 0
    try:
        head = _to_int(_rpc("eth_blockNumber", []))
    except Exception:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [], "note": "head_failed"}

    cursor = state.get("cursor")
    if not isinstance(cursor, int) or cursor <= 0 or cursor > head:
        bfrom = max(0, head - INIT_BLOCKS)
    else:
        bfrom = cursor
    skipped = 0
    if head - bfrom > MAX_BLOCKS:
        skipped = head - MAX_BLOCKS - bfrom
        bfrom = head - MAX_BLOCKS

    logs = []
    scanned_to = bfrom
    cur = bfrom + 1
    while cur <= head and (time.time() - t0) < TIME_BUDGET:
        end = min(head, cur + CHUNK - 1)
        try:
            got = _rpc("eth_getLogs", [{"fromBlock": hex(cur), "toBlock": hex(end), "topics": [SWAP_V2]}])
            logs.extend(got or [])
        except Exception:
            errors += 1
            end2 = min(end, cur + 4)
            try:
                got = _rpc("eth_getLogs", [{"fromBlock": hex(cur), "toBlock": hex(end2), "topics": [SWAP_V2]}])
                logs.extend(got or [])
                end = end2
            except Exception:
                errors += 1
        scanned_to = end
        cur = end + 1
    state["cursor"] = scanned_to

    groups = {}
    swaps = 0
    for lg in logs:
        try:
            data = lg.get("data") or ""
            if len(data) < 258:
                continue
            h = data[2:]
            a0in = int(h[0:64], 16)
            a1in = int(h[64:128], 16)
            a0out = int(h[128:192], 16)
            a1out = int(h[192:256], 16)
            if a0in > 0 and a0out == 0:
                d = -1
            elif a0out > 0 and a0in == 0:
                d = 1
            else:
                continue
            tps = lg.get("topics") or []
            sender = _addr_from_topic(tps[1]) if len(tps) > 1 else ""
            pool = lg["address"].lower()
            bn = _to_int(lg["blockNumber"])
            txh = lg["transactionHash"].lower()
            li = _to_int(lg.get("logIndex", "0x0"))
            ti = _to_int(lg.get("transactionIndex", "0x0"))
        except Exception:
            errors += 1
            continue
        swaps += 1
        groups.setdefault((bn, pool), []).append(
            {"tx": txh, "dir": d, "sender": sender, "log_index": li, "tx_index": ti, "block": bn, "pool": pool}
        )

    cands = []
    seen = set()
    for _, arr in groups.items():
        arr.sort(key=lambda x: (x["tx_index"], x["log_index"]))
        n = len(arr)
        if n < 2:
            continue
        for j in range(1, n):
            opp = False
            for i in range(j):
                if arr[i]["dir"] != arr[j]["dir"] and arr[i]["tx"] != arr[j]["tx"]:
                    opp = True
                    break
            if opp:
                k = (arr[j]["tx"], arr[j]["pool"])
                if k not in seen:
                    seen.add(k)
                    cands.append({"tx": arr[j]["tx"], "pool": arr[j]["pool"], "block": arr[j]["block"]})
    cands = cands[:MAX_CANDIDATES]

    ts_cache = {}
    profited = 0
    unpriced = 0
    other = {}
    obs = state.setdefault("obs", {})
    for cand in cands:
        if time.time() - t0 > TIME_BUDGET:
            break
        entry, err, st = _eval(state, cand)
        errors += err
        if st == "profit" and entry:
            profited += 1
            ts = _block_ts(state, entry["block"], head, ts_cache)
            key = entry["address"] + "|" + entry["contract"]
            lst = obs.setdefault(key, [])
            if not any(o.get("tx") == entry["tx"] for o in lst[-100:]):
                lst.append({"t": ts, "usd": round(entry["usd"], 4), "gas": round(entry["gas_usd"], 6),
                            "tx": entry["tx"], "block": entry["block"]})
        elif st == "unpriced":
            unpriced += 1
        else:
            other[st] = other.get(st, 0) + 1

    now = time.time()
    kept = {}
    for k in list(obs.keys()):
        arr = [o for o in obs[k] if now - o.get("t", 0) <= DAY]
        if arr:
            kept[k] = arr[-200:]
        else:
            obs.pop(k, None)
    if len(kept) > 150:
        topk = sorted(kept.keys(), key=lambda k: kept[k][-1]["t"], reverse=True)[:150]
        kept = {k: kept[k] for k in topk}
    state["obs"] = kept

    earners = []
    for k, arr in kept.items():
        addr, contract = k.split("|", 1)
        tot = sum(o["usd"] for o in arr)
        if tot <= 0:
            continue
        gas_avg = sum(o["gas"] for o in arr) / max(1, len(arr))
        best = sorted(arr, key=lambda o: o["usd"], reverse=True)[:3]
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": contract,
            "method": "Uniswap V2 系プールで同一ブロック内の逆方向 Swap（2 本目）による thin-pool backrun。本人のトークン正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス",
            "count_24h": len(arr),
            "est_profit_usd_24h": round(tot, 4),
            "gas_usd_avg": round(gas_avg, 6),
            "speed_race": "yes",
            "evidence_tx": [o["tx"] for o in best],
        })
    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]

    return {
        "errors": errors,
        "opportunities": len(cands),
        "est_net_usd": 0.0,
        "positive": 0,
        "earners": earners,
        "head": head,
        "blocks_scanned": max(0, scanned_to - bfrom),
        "skipped_blocks": skipped,
        "swaps_seen": swaps,
        "pools_with_backrun": len(set((c["pool"], c["block"]) for c in cands)),
        "candidates": len(cands),
        "observed_profit_txs": profited,
        "unpriced": unpriced,
        "other": other,
        "earners_count": len(earners),
        "observed_profit_usd_24h_total": round(sum(e["est_profit_usd_24h"] for e in earners), 4),
        "note": "earner profits are observed (not our score); est_net_usd stays 0; rolling 24h from state",
        "elapsed_sec": round(time.time() - t0, 2),
    }

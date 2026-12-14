"""ds_scout_thin_backrun_sonic（scout）: Sonic の薄いプールで大口スワップの直後に逆方向スワップを入れて
稼いでいるアドレスを Swap ログと receipt から探す（型: thin-pool-backrun）。読み取り専用・自己完結。
"""
import time

import requests
from eth_abi import decode

INTERVAL_SEC = 600
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "sonic"
CALLER = "ds_scout_thin_backrun_sonic"

GECKO = "https://api.geckoterminal.com/api/v2/networks/sonic"
DEXSCREENER = "https://api.dexscreener.com/latest/dex/tokens/"

TOPIC_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
TOPIC_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TOPIC_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

S_TOKEN = "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38"

MIN_RESERVE_USD = 2000.0
MAX_RESERVE_USD = 400000.0
MAX_POOLS = 16
MIN_SWAP_USD = 100.0
BIG_RATIO = 0.05
WINDOW_BLOCKS = 6
MAX_SPAN = 1200
CHUNK = 400
MAX_LOGS = 3000
MAX_RECEIPTS = 6

_CALLS = {"n": 0}


def _rpc(method, params, timeout=25):
    _CALLS["n"] += 1
    r = requests.post(f"{RELAY}/research/{CHAIN}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER, "Content-Type": "application/json"},
                      timeout=timeout)
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def _pool_from_gecko(p, pools):
    a = p.get("attributes") or {}
    addr = (a.get("address") or "").lower()
    if len(addr) != 42 or not addr.startswith("0x"):
        return
    reserve = float(a.get("reserve_in_usd") or 0)
    if not (MIN_RESERVE_USD <= reserve <= MAX_RESERVE_USD):
        return
    rel = p.get("relationships") or {}
    bt = ((rel.get("base_token") or {}).get("data") or {}).get("id", "")
    qt = ((rel.get("quote_token") or {}).get("data") or {}).get("id", "")
    bt = bt.split("_", 1)[1].lower() if "_" in bt else ""
    qt = qt.split("_", 1)[1].lower() if "_" in qt else ""
    if len(bt) != 42 or len(qt) != 42:
        return
    prices = {}
    bp = float(a.get("base_token_price_usd") or 0)
    qp = float(a.get("quote_token_price_usd") or 0)
    if bp > 0:
        prices[bt] = bp
    if qp > 0:
        prices[qt] = qp
    if len(prices) < 2:
        return
    vol = float(((a.get("volume_usd") or {}).get("h24")) or 0)
    t0, t1 = sorted([bt, qt])
    old = pools.get(addr)
    if old is None or vol > old["volume"]:
        pools[addr] = {"reserve": reserve, "volume": vol, "prices": prices, "t0": t0, "t1": t1}


def _fetch_pools(errors):
    pools = {}
    for path in ("/pools?page=1", "/pools?page=2", "/trending_pools?page=1"):
        try:
            r = requests.get(GECKO + path, headers={"Accept": "application/json"}, timeout=20)
            if r.status_code != 200:
                errors[0] += 1
                continue
            data = (r.json() or {}).get("data") or []
        except Exception:  # noqa: BLE001
            errors[0] += 1
            continue
        for p in data:
            try:
                _pool_from_gecko(p, pools)
            except Exception:  # noqa: BLE001
                errors[0] += 1
    if not pools:
        try:
            r = requests.get(DEXSCREENER + S_TOKEN, timeout=20)
            for p in (r.json() or {}).get("pairs") or []:
                try:
                    if (p.get("chainId") or "").lower() != "sonic":
                        continue
                    addr = (p.get("pairAddress") or "").lower()
                    if len(addr) != 42:
                        continue
                    liq = float(((p.get("liquidity") or {}).get("usd")) or 0)
                    if not (MIN_RESERVE_USD <= liq <= MAX_RESERVE_USD):
                        continue
                    ba = ((p.get("baseToken") or {}).get("address") or "").lower()
                    qa = ((p.get("quoteToken") or {}).get("address") or "").lower()
                    if len(ba) != 42 or len(qa) != 42:
                        continue
                    pu = float(p.get("priceUsd") or 0)
                    pn = float(p.get("priceNative") or 0)
                    prices = {}
                    if pu > 0:
                        prices[ba] = pu
                        if pn > 0:
                            prices[qa] = pu / pn
                    if len(prices) < 2:
                        continue
                    vol = float(((p.get("volume") or {}).get("h24")) or 0)
                    t0, t1 = sorted([ba, qa])
                    pools[addr] = {"reserve": liq, "volume": vol, "prices": prices, "t0": t0, "t1": t1}
                except Exception:  # noqa: BLE001
                    errors[0] += 1
        except Exception:  # noqa: BLE001
            errors[0] += 1
    top = sorted(pools.items(), key=lambda kv: kv[1]["volume"], reverse=True)[:MAX_POOLS]
    return dict(top)


def _s_price(state, errors):
    c = state.get("s_price") or {}
    if c.get("p") and time.time() - c.get("t", 0) < 3600:
        return float(c["p"])
    try:
        r = requests.get(DEXSCREENER + S_TOKEN, timeout=20)
        best_v, best_p = 0.0, 0.0
        for p in (r.json() or {}).get("pairs") or []:
            try:
                if (p.get("chainId") or "").lower() != "sonic":
                    continue
                v = float(((p.get("liquidity") or {}).get("usd")) or 0)
                pr = float(p.get("priceUsd") or 0)
                if pr > 0 and v > best_v:
                    best_v, best_p = v, pr
            except Exception:  # noqa: BLE001
                continue
        if best_p > 0:
            state["s_price"] = {"p": best_p, "t": time.time()}
            return best_p
    except Exception:  # noqa: BLE001
        errors[0] += 1
    return float(c.get("p") or 0.0)


def _decimals(state, token, errors):
    dec = state.setdefault("decimals", {})
    if token in dec:
        return int(dec[token])
    d = 18
    try:
        res = _rpc("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        if res and res != "0x":
            v = int(res, 16)
            if 0 < v <= 36:
                d = v
    except Exception:  # noqa: BLE001
        errors[0] += 1
    dec[token] = d
    if len(dec) > 300:
        for k in list(dec.keys())[:-300]:
            dec.pop(k, None)
    return d


def _collect_swaps(pools, start, end, errors):
    logs = []
    addrs = list(pools.keys())
    ok = 0
    total = 0
    b = start
    while b <= end and len(logs) < MAX_LOGS:
        to = min(end, b + CHUNK - 1)
        total += 1
        try:
            res = _rpc("eth_getLogs", [{"fromBlock": hex(b), "toBlock": hex(to),
                                        "address": addrs, "topics": [[TOPIC_V2, TOPIC_V3]]}])
            ok += 1
            if res:
                logs.extend(res)
        except Exception:  # noqa: BLE001
            errors[0] += 1
        b = to + 1
    logs = logs[:MAX_LOGS]
    swaps = []
    for lg in logs:
        try:
            tps = lg.get("topics") or []
            if not tps:
                continue
            t0 = (tps[0] or "").lower()
            pool = (lg.get("address") or "").lower()
            if pool not in pools:
                continue
            blk = int(lg.get("blockNumber") or "0x0", 16)
            idx = int(lg.get("logIndex") or "0x0", 16)
            tx = (lg.get("transactionHash") or "").lower()
            data = bytes.fromhex((lg.get("data") or "0x")[2:])
            if t0 == TOPIC_V2:
                a0i, a1i, a0o, a1o = decode(["uint256", "uint256", "uint256", "uint256"], data)
                net0, net1 = int(a0i) - int(a0o), int(a1i) - int(a1o)
            elif t0 == TOPIC_V3:
                a0, a1 = decode(["int256", "int256", "uint160", "uint128", "int24"], data)[:2]
                net0, net1 = int(a0), int(a1)
            else:
                continue
            if net0 > 0 and net1 < 0:
                direction = "0to1"
            elif net1 > 0 and net0 < 0:
                direction = "1to0"
            else:
                continue
            recipient = ("0x" + tps[2][-40:].lower()) if len(tps) > 2 else ""
            swaps.append({"pool": pool, "block": blk, "log_index": idx, "tx": tx,
                          "direction": direction, "net0": net0, "net1": net1,
                          "recipient": recipient})
        except Exception:  # noqa: BLE001
            errors[0] += 1
    swaps.sort(key=lambda s: (s["block"], s["log_index"]))
    return swaps, ok, total


def _inspect(tx_hash, recipient, state, errors, s_usd, prices):
    try:
        tx = _rpc("eth_getTransactionByHash", [tx_hash])
        rc = _rpc("eth_getTransactionReceipt", [tx_hash])
    except Exception:  # noqa: BLE001
        errors[0] += 1
        return None
    if not tx or not rc:
        return None
    frm = (tx.get("from") or "").lower()
    to = (tx.get("to") or "").lower()
    try:
        gas_used = int(rc.get("gasUsed") or "0x0", 16)
        gp = rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
        gas_usd = gas_used * int(gp, 16) / 1e18 * s_usd
    except Exception:  # noqa: BLE001
        gas_usd = 0.0
    cache = state.get("prices_cache") or {}
    targets = [frm]
    if recipient and recipient != frm:
        targets.append(recipient)
    for tgt in targets:
        net = {}
        for lg in (rc.get("logs") or []):
            try:
                tps = lg.get("topics") or []
                if len(tps) < 3 or (tps[0] or "").lower() != TOPIC_TRANSFER:
                    continue
                token = (lg.get("address") or "").lower()
                f = "0x" + tps[1][-40:].lower()
                t = "0x" + tps[2][-40:].lower()
                v = int(lg.get("data") or "0x0", 16)
                if f == tgt:
                    net[token] = net.get(token, 0) - v
                if t == tgt:
                    net[token] = net.get(token, 0) + v
            except Exception:  # noqa: BLE001
                continue
        if not net or all(v == 0 for v in net.values()):
            continue
        inflow, outflow, okp = 0.0, 0.0, True
        for token, delta in net.items():
            if delta == 0:
                continue
            pr = prices.get(token) or cache.get(token) or 0.0
            if pr <= 0:
                okp = False
                break
            dec = _decimals(state, token, errors)
            usd = delta / (10 ** dec) * pr
            if usd > 0:
                inflow += usd
            else:
                outflow += -usd
        if not okp:
            continue
        return {"address": tgt, "contract": to, "profit_usd": inflow - outflow - gas_usd,
                "gas_usd": gas_usd}
    return None


def step(state):
    _CALLS["n"] = 0
    errors = [0]
    out = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0,
           "earners": [], "big_swaps": 0, "backruns": 0, "swaps": 0, "pools": 0,
           "blocks_scanned": 0, "chunks_ok": 0, "rpc_calls": 0}
    try:
        head = int(_rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        errors[0] += 1
        out["errors"] = errors[0]
        out["rpc_calls"] = _CALLS["n"]
        return out
    last = int(state.get("last_block") or 0)
    if last <= 0 or last >= head:
        start, end = max(0, head - 400), head
    else:
        start, end = max(last + 1 - 4, head - MAX_SPAN, 0), head

    pools = _fetch_pools(errors)
    out["pools"] = len(pools)
    if not pools:
        out["errors"] = errors[0]
        out["rpc_calls"] = _CALLS["n"]
        return out

    swaps, ok_chunks, total_chunks = _collect_swaps(pools, start, end, errors)
    out["blocks_scanned"] = end - start + 1
    out["chunks_ok"] = ok_chunks
    out["swaps"] = len(swaps)

    all_prices = {}
    for info in pools.values():
        all_prices.update(info["prices"])
    pc = state.setdefault("prices_cache", {})
    for k, v in all_prices.items():
        if v > 0:
            pc[k] = v
    if len(pc) > 300:
        for k in list(pc.keys())[:-300]:
            pc.pop(k, None)

    s_usd = _s_price(state, errors)

    def swap_usd(sw):
        info = pools[sw["pool"]]
        vals = []
        for qty, tok in ((abs(sw["net0"]), info["t0"]), (abs(sw["net1"]), info["t1"])):
            pr = all_prices.get(tok) or pc.get(tok) or 0.0
            if pr > 0 and qty > 0:
                dec = _decimals(state, tok, errors)
                vals.append(qty / (10 ** dec) * pr)
        return max(vals) if vals else -1.0

    seen = set(state.get("seen_tx") or [])
    seen_list = list(state.get("seen_tx") or [])[-400:]
    ew = state.setdefault("earners", {})
    receipts_used = 0
    step_profit = 0.0
    step_pos = 0
    big = 0

    for i, sw in enumerate(swaps):
        info = pools[sw["pool"]]
        if info["reserve"] <= 0:
            continue
        usd = swap_usd(sw)
        if usd < MIN_SWAP_USD:
            continue
        ratio = usd / info["reserve"]
        if ratio < BIG_RATIO:
            continue
        big += 1
        for j in range(i + 1, len(swaps)):
            nxt = swaps[j]
            if nxt["block"] - sw["block"] > WINDOW_BLOCKS:
                break
            if nxt["pool"] != sw["pool"] or nxt["tx"] == sw["tx"]:
                continue
            if nxt["direction"] == sw["direction"]:
                continue
            if nxt["tx"] in seen:
                continue
            nusd = swap_usd(nxt)
            if nusd < 0.2 * usd:
                continue
            if receipts_used >= MAX_RECEIPTS:
                break
            receipts_used += 1
            seen.add(nxt["tx"])
            seen_list.append(nxt["tx"])
            res = _inspect(nxt["tx"], nxt["recipient"], state, errors, s_usd, all_prices)
            if res is None:
                break
            profit = res["profit_usd"]
            race = "yes" if (nxt["block"] - sw["block"]) <= 1 else "unknown"
            addr = res["address"]
            rec = ew.setdefault(addr, {"contract": res["contract"], "method": "", "obs": []})
            rec["contract"] = res["contract"]
            rec["method"] = ("thin-pool backrun: pool %s で reserve の約 %d%% のスワップの %d ブロック後に逆方向スワップ"
                             % (sw["pool"], round(ratio * 100), nxt["block"] - sw["block"]))
            rec.setdefault("obs", []).append([time.time(), round(profit, 6), round(res["gas_usd"], 6),
                                              nxt["tx"], nxt["block"], race])
            step_profit += profit
            if profit > 0:
                step_pos += 1
            break

    now = time.time()
    earners_out = []
    for addr in list(ew.keys()):
        rec = ew[addr]
        obs = [o for o in (rec.get("obs") or []) if now - o[0] <= 86400]
        rec["obs"] = obs[-300:]
        if not rec["obs"]:
            ew.pop(addr, None)
            continue
        obs = rec["obs"]
        cnt = len(obs)
        tot = sum(o[1] for o in obs)
        gas = sum(o[2] for o in obs) / cnt
        races = [o[5] for o in obs]
        race = "yes" if races.count("yes") >= max(1, (len(races) + 1) // 2) else "unknown"
        earners_out.append({
            "chain": CHAIN,
            "address": addr,
            "contract": rec.get("contract", ""),
            "method": rec.get("method", ""),
            "count_24h": cnt,
            "est_profit_usd_24h": round(tot, 4),
            "gas_usd_avg": round(gas, 6),
            "speed_race": race,
            "evidence_tx": [o[3] for o in obs[-3:]][::-1],
        })
    earners_out.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)

    if total_chunks == 0 or ok_chunks > 0:
        state["last_block"] = end
    state["seen_tx"] = seen_list[-400:]

    out["earners"] = earners_out[:10]
    out["big_swaps"] = big
    out["backruns"] = receipts_used
    out["opportunities"] = big
    out["est_net_usd"] = round(step_profit, 4)
    out["positive"] = step_pos
    out["errors"] = errors[0]
    out["rpc_calls"] = _CALLS["n"]
    return out

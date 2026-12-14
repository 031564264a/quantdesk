"""ds_scout_forensics_optimism（scout）: Optimism の Swap を含む取引を bot-tx-forensics の手順で分解し、
送信者（または呼び出し先の契約）のトークン正味増減を実価格で評価して「繰り返し利益を出している主体」を探す。

型の出典: notes/sources/nomipoyo.md（bot-tx-forensics、試験中）。
読み取り専用: research レーンの中継と *.llama.fi / api.dexscreener.com の価格だけ。署名・送金・ファイル操作なし。
"""
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True

RELAY = "http://127.0.0.1:8545"
LANE = "research"
CHAIN = "optimism"
CALLER = "ds_scout_forensics_optimism"
HEADERS = {"X-QD-Caller": CALLER, "Content-Type": "application/json"}

SWAP_TOPICS = [
    "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822",
    "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67",
]
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WETH = "0x4200000000000000000000000000000000000006"
ETH_WETH_MAINNET = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"

SPAN_BLOCKS = 150
CHUNK_BLOCKS = 50
MAX_TXS = 60
MAX_TOKENS_PRICED = 60
SECONDS_PER_BLOCK = 2.0
RPC_TIMEOUT = 25


def _rpc(method, params):
    r = requests.post(f"{RELAY}/{LANE}/{CHAIN}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=HEADERS, timeout=RPC_TIMEOUT)
    j = r.json()
    if "result" not in j or j.get("error") is not None:
        raise RuntimeError(str(j.get("error"))[:160])
    return j["result"]


def _decimals(token):
    try:
        res = _rpc("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        if res and res != "0x":
            d = int(res, 16)
            if 0 <= d <= 36:
                return d
    except Exception:
        pass
    return None


def _dexscreener(token):
    try:
        j = requests.get("https://api.dexscreener.com/latest/dex/tokens/" + token, timeout=20).json()
    except Exception:
        return None
    best = None
    for p in (j or {}).get("pairs") or []:
        if (p.get("chainId") or "").lower() != "optimism":
            continue
        try:
            pr = float(p.get("priceUsd"))
            liq = float((p.get("liquidity") or {}).get("usd") or 0)
        except Exception:
            continue
        if pr > 0 and (best is None or liq > best[1]):
            best = (pr, liq)
    return best[0] if best else None


def _get_prices(state, tokens):
    cache = state.setdefault("px", {})
    now = time.time()
    got = {}
    need = []
    for t in tokens:
        c = cache.get(t)
        if c and now - float(c[2]) < 3600:
            got[t] = (float(c[0]), int(c[1]))
        else:
            need.append(t)
    if not need:
        return got
    for i in range(0, len(need), 20):
        chunk = need[i:i + 20]
        cs = set(chunk)
        try:
            url = "https://coins.llama.fi/prices/current/" + ",".join("optimism:" + t for t in chunk)
            j = requests.get(url, timeout=20).json()
        except Exception:
            continue
        for k, v in ((j or {}).get("coins") or {}).items():
            addr = k.split(":", 1)[-1].lower()
            if addr not in cs:
                continue
            try:
                p = float(v.get("price"))
                dec = v.get("decimals")
                dec = int(dec) if dec is not None else None
            except Exception:
                continue
            if p > 0 and dec is not None and 0 <= dec <= 36:
                cache[addr] = [p, dec, now]
                got[addr] = (p, dec)
    left = [t for t in need if t not in got]
    for t in left[:10]:
        p = _dexscreener(t)
        if p is None:
            continue
        dec = _decimals(t)
        if dec is None:
            continue
        cache[t] = [p, dec, now]
        got[t] = (p, dec)
    if len(cache) > 200:
        old = sorted(cache, key=lambda x: float(cache[x][2]))[:len(cache) - 200]
        for k in old:
            cache.pop(k, None)
    return got


def _nonzero(d):
    for v in d.values():
        if v:
            return True
    return False


def _usd_of(net, prices):
    total = 0.0
    for tk, raw in net.items():
        if raw == 0:
            continue
        p = prices.get(tk)
        if p is None:
            return None
        price, dec = p
        total += (raw / (10.0 ** dec)) * price
    return total


def _eth_price(state):
    prices = _get_prices(state, [WETH])
    if WETH in prices:
        return prices[WETH][0]
    try:
        url = "https://coins.llama.fi/prices/current/ethereum:" + ETH_WETH_MAINNET
        j = requests.get(url, timeout=15).json()
        for _, v in ((j or {}).get("coins") or {}).items():
            p = float(v.get("price"))
            if p > 0:
                return p
    except Exception:
        pass
    return None


def step(state):
    t0 = time.time()
    errors = 0
    try:
        latest = int(_rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "mode": "scout_only", "earners": [], "error_type": "eth_blockNumber"}

    start_block = max(0, latest - SPAN_BLOCKS)
    tx_hashes = []
    seen = set()
    pools = {}
    total_logs = 0
    for s in range(start_block, latest + 1, CHUNK_BLOCKS):
        e = min(latest, s + CHUNK_BLOCKS - 1)
        try:
            logs = _rpc("eth_getLogs", [{"fromBlock": hex(s), "toBlock": hex(e),
                                         "topics": [SWAP_TOPICS]}])
        except Exception:
            errors += 1
            continue
        for lg in logs or []:
            total_logs += 1
            th = (lg.get("transactionHash") or "").lower()
            if not th:
                continue
            if th not in seen:
                seen.add(th)
                tx_hashes.append(th)
            a = (lg.get("address") or "").lower()
            if a:
                pl = pools.setdefault(th, [])
                if a not in pl and len(pl) < 5:
                    pl.append(a)

    if len(tx_hashes) > MAX_TXS:
        n = len(tx_hashes)
        idxs = sorted(set(int(round(i * (n - 1) / float(MAX_TXS - 1))) for i in range(MAX_TXS)))
        tx_hashes = [tx_hashes[i] for i in idxs]

    recs = []
    for th in tx_hashes:
        if time.time() - t0 > 35:
            break
        try:
            tx = _rpc("eth_getTransactionByHash", [th])
        except Exception:
            errors += 1
            continue
        if not tx or not tx.get("from"):
            continue
        try:
            rc = _rpc("eth_getTransactionReceipt", [th])
        except Exception:
            errors += 1
            continue
        if not rc:
            continue
        try:
            if int(rc.get("status", "0x1"), 16) != 1:
                continue
        except Exception:
            pass
        frm = tx["from"].lower()
        to = (tx.get("to") or "").lower()
        net_from = {}
        net_to = {}
        for lg in rc.get("logs") or []:
            tps = lg.get("topics") or []
            if len(tps) < 3 or (tps[0] or "").lower() != TRANSFER_TOPIC:
                continue
            try:
                val = int(lg.get("data") or "0x0", 16)
            except Exception:
                continue
            if val == 0:
                continue
            token = (lg.get("address") or "").lower()
            f = "0x" + (tps[1] or "")[-40:].lower()
            t = "0x" + (tps[2] or "")[-40:].lower()
            if f == frm:
                net_from[token] = net_from.get(token, 0) - val
            if t == frm:
                net_from[token] = net_from.get(token, 0) + val
            if to and to != frm:
                if f == to:
                    net_to[token] = net_to.get(token, 0) - val
                if t == to:
                    net_to[token] = net_to.get(token, 0) + val
        try:
            gas_used = int(rc.get("gasUsed") or "0x0", 16)
            egp = int(rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
            gas_wei = gas_used * egp
        except Exception:
            gas_wei = 0
        try:
            l1 = rc.get("l1Fee")
            if l1:
                gas_wei += int(l1, 16)
        except Exception:
            pass
        try:
            value_wei = int(tx.get("value") or "0x0", 16)
        except Exception:
            value_wei = 0
        try:
            blk = int(rc.get("blockNumber") or "0x0", 16)
        except Exception:
            blk = 0
        sel = (tx.get("input") or "")[:10].lower()
        recs.append({"hash": th, "from": frm, "to": to, "sel": sel,
                     "net_from": net_from, "net_to": net_to,
                     "gas_wei": gas_wei, "value_wei": value_wei,
                     "block": blk, "pools": pools.get(th) or []})

    toks = set([WETH])
    freq = {}
    for r in recs:
        for d in (r["net_from"], r["net_to"]):
            for tk, v in d.items():
                if v != 0:
                    toks.add(tk)
                    freq[tk] = freq.get(tk, 0) + 1
    if len(toks) > MAX_TOKENS_PRICED:
        keep = set(tk for tk, _ in sorted(freq.items(), key=lambda x: -x[1])[:MAX_TOKENS_PRICED - 1])
        keep.add(WETH)
        toks = keep
    prices = _get_prices(state, sorted(toks))
    eth_px = prices[WETH][0] if WETH in prices else _eth_price(state)

    groups = {}
    priced_txs = 0
    unpriced_txs = 0
    for r in recs:
        if eth_px is None:
            unpriced_txs += 1
            continue
        gas_usd = (r["gas_wei"] / 1e18) * eth_px
        val_usd = (r["value_wei"] / 1e18) * eth_px
        cand = []
        u_f = _usd_of(r["net_from"], prices)
        if u_f is not None:
            cand.append((r["from"], r["to"], u_f - val_usd - gas_usd))
        if r["to"] and r["to"] != r["from"] and _nonzero(r["net_to"]):
            u_t = _usd_of(r["net_to"], prices)
            if u_t is not None:
                cand.append((r["to"], r["to"], u_t - gas_usd))
        if not cand:
            unpriced_txs += 1
            continue
        priced_txs += 1
        cand.sort(key=lambda x: -x[2])
        actor, contract, profit = cand[0]
        key = (actor, contract)
        g = groups.setdefault(key, {"count": 0, "profit": 0.0, "gas": 0.0,
                                     "pools": {}, "sels": {}, "evidence": []})
        g["count"] += 1
        g["profit"] += profit
        g["gas"] += gas_usd
        for pl in r["pools"]:
            g["pools"][pl] = g["pools"].get(pl, 0) + 1
        if r["sel"]:
            g["sels"][r["sel"]] = g["sels"].get(r["sel"], 0) + 1
        g["evidence"].append((profit, r["hash"]))

    blocks = [r["block"] for r in recs if r["block"]]
    span_b = (max(blocks) - min(blocks) + 1) if blocks else SPAN_BLOCKS
    span_sec = max(60.0, span_b * SECONDS_PER_BLOCK)
    scale = 86400.0 / span_sec

    qualifying = 0
    earners = []
    for (actor, contract), g in groups.items():
        if g["count"] < 2 or g["profit"] <= 0:
            continue
        qualifying += 1
        ev = sorted(g["evidence"], key=lambda x: -x[0])[:5]
        top_pool = sorted(g["pools"].items(), key=lambda x: -x[1])[0][0] if g["pools"] else ""
        top_sel = sorted(g["sels"].items(), key=lambda x: -x[1])[0][0] if g["sels"] else ""
        who = "呼び出し先" if actor == contract else "送信者"
        method = ("Swap tx の%sトークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス"
                  "。selector %s → 呼び出し先 %s%s" % (
                      who, top_sel or "unknown", contract or actor,
                      ("（pool " + top_pool + "）") if top_pool else ""))
        earners.append({
            "chain": CHAIN,
            "address": actor,
            "contract": contract,
            "method": method,
            "count_24h": int(round(g["count"] * scale)),
            "est_profit_usd_24h": round(g["profit"] * scale, 4),
            "gas_usd_avg": round(g["gas"] / max(1, g["count"]), 6),
            "speed_race": "unknown",
            "evidence_tx": [h for _, h in ev],
        })
    earners.sort(key=lambda x: -x["est_profit_usd_24h"])
    earners = earners[:10]

    state["last"] = {"at": int(time.time()), "latest_block": latest, "from_block": start_block}
    return {
        "opportunities": qualifying,
        "est_net_usd": round(sum(e["est_profit_usd_24h"] for e in earners), 4),
        "positive": len(earners),
        "errors": errors,
        "mode": "scout_only",
        "template": "bot-tx-forensics",
        "blocks_scanned": latest - start_block,
        "swap_logs": total_logs,
        "txs_inspected": len(recs),
        "priced_txs": priced_txs,
        "unpriced_txs": unpriced_txs,
        "tokens_priced": len(prices),
        "scale_to_24h": round(scale, 2),
        "earners_count_ge2": qualifying,
        "earners": earners,
        "elapsed_sec": round(time.time() - t0, 2),
    }

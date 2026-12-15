"""ds_scout_forensics_ethereum（scout・計測の修正）：Ethereum の稼ぎ手候補を取引ごとに全額照合して出す。

notes/judge/latest.md の DeepSeek への指示 3 の修正：
- 以前は狭い窓で 1 件しか見えていない取引を 24 時間に日換算し、est_net_usd 92,184 ドルを書いていた。
- 今は「窓で同じ送信者が 2 回以上取引」かつ「各取引の収支が Transfer ログ×decimals 照合済みの
  DefiLlama 実価格 − 送付ネイティブ − 実ガス（+ WETH Withdrawal のネイティブ受取）で全部照合できる」
  ものだけを earners に出す。未価格トークンを含む取引の日換算は候補に書かない。
- 読み取り専用・自己完結。中継の research/ethereum と coins.llama.fi だけを使う。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
LANE = "research"
CHAIN = "ethereum"
CALLER = "ds_scout_forensics_ethereum"
HEADERS = {"X-QD-Caller": CALLER, "Content-Type": "application/json"}

WINDOW_BLOCKS = 10
BLOCK_SEC = 12.0
MAX_SENDERS = 6
TX_PER_SENDER = 3
MAX_SENDER_COUNT = 200
MIN_WINDOW_COUNT = 2
T_BLOCK_CUT = 15
T_RECV_CUT = 35
T_DEC_CUT = 42
MAX_DEC_FETCH = 40
MAX_DEC_CACHE = 4000
MAX_DAY_USD = 1000000.0

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WITHDRAWAL = "0x7fcf532c15f0a6db0bd6d0e038bea71d30d808c7d98cb3bf7268a95bf5081b65"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
SEL_DECIMALS = "0x313ce567"
ZERO = "0x0000000000000000000000000000000000000000"


def rpc(method, params, timeout=10):
    r = requests.post(
        f"{RELAY}/{LANE}/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers=HEADERS,
        timeout=timeout,
    )
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:120])
    return j.get("result")


def get_prices(addrs):
    keys = sorted({a.lower() for a in addrs} | {WETH})
    out = {}
    for i in range(0, len(keys), 40):
        chunk = keys[i:i + 40]
        url = "https://coins.llama.fi/prices/current/" + ",".join("ethereum:" + a for a in chunk)
        try:
            j = requests.get(url, timeout=8).json()
        except Exception:
            continue
        for k, v in (j.get("coins") or {}).items():
            try:
                out[k.split(":")[-1].lower()] = float(v["price"])
            except Exception:
                continue
    return out


def step(state):
    t0 = time.time()
    err = 0
    dec = state.setdefault("decimals", {})
    if len(dec) > MAX_DEC_CACHE:
        dec.clear()
        dec[WETH] = 18

    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "earners": [], "note": "head_failed"}

    start = max(0, head - WINDOW_BLOCKS + 1)
    txmap = {}
    ts_first = None
    ts_last = None
    for n in range(start, head + 1):
        if time.time() - t0 > T_BLOCK_CUT:
            break
        try:
            b = rpc("eth_getBlockByNumber", [hex(n), True], timeout=10)
        except Exception:
            err += 1
            continue
        if not isinstance(b, dict):
            continue
        try:
            ts = int(b.get("timestamp") or "0x0", 16)
        except Exception:
            ts = 0
        if ts:
            if ts_first is None:
                ts_first = ts
            ts_last = ts
        for tx in b.get("transactions") or []:
            if not isinstance(tx, dict):
                continue
            to = tx.get("to")
            inp = tx.get("input") or tx.get("data") or "0x"
            frm = (tx.get("from") or "").lower()
            h = (tx.get("hash") or "").lower()
            if not to or not h or not frm or frm == ZERO:
                continue
            if not isinstance(inp, str) or len(inp) < 10:
                continue
            txmap[h] = tx

    by_sender = {}
    for h, tx in txmap.items():
        by_sender.setdefault((tx.get("from") or "").lower(), []).append(h)

    cands = []
    for frm, hs in by_sender.items():
        c = len(hs)
        if c < MIN_WINDOW_COUNT or c > MAX_SENDER_COUNT:
            continue
        cands.append((c, frm, hs))
    cands.sort(key=lambda x: (-x[0], x[1]))
    cands = cands[:MAX_SENDERS]

    sampled = []
    for c, frm, hs in cands:
        for h in hs[:TX_PER_SENDER]:
            sampled.append((c, frm, h))

    receipts = {}
    for c, frm, h in sampled:
        if time.time() - t0 > T_RECV_CUT:
            break
        try:
            rc = rpc("eth_getTransactionReceipt", [h], timeout=8)
        except Exception:
            err += 1
            continue
        if isinstance(rc, dict):
            receipts[h] = rc

    per_sender = {}
    for c, frm, h in sampled:
        rc = receipts.get(h)
        tx = txmap.get(h)
        if not rc or not tx:
            continue
        deltas = {}
        native_in = 0
        for lg in rc.get("logs") or []:
            tp = lg.get("topics") or []
            if len(tp) < 3:
                continue
            topic = (tp[0] or "").lower()
            token = (lg.get("address") or "").lower()
            if topic == TRANSFER:
                f = "0x" + (tp[1] or "")[-40:].lower()
                t = "0x" + (tp[2] or "")[-40:].lower()
                try:
                    val = int(lg.get("data") or "0x0", 16)
                except Exception:
                    continue
                if val == 0:
                    continue
                if f == frm:
                    deltas[token] = deltas.get(token, 0) - val
                if t == frm:
                    deltas[token] = deltas.get(token, 0) + val
            elif topic == WITHDRAWAL and token == WETH:
                f = "0x" + (tp[1] or "")[-40:].lower()
                if f == frm:
                    try:
                        native_in += int(lg.get("data") or "0x0", 16)
                    except Exception:
                        pass
        rec = per_sender.setdefault(frm, {"window_count": c, "items": [], "to": {}, "sel": {}})
        to = (tx.get("to") or "").lower()
        sel = ((tx.get("input") or tx.get("data") or "0x")[:10]).lower()
        rec["to"][to] = rec["to"].get(to, 0) + 1
        rec["sel"][sel] = rec["sel"].get(sel, 0) + 1
        try:
            value_wei = int(tx.get("value") or "0x0", 16)
            gas_used = int(rc.get("gasUsed") or "0x0", 16)
            gas_price = int(rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
        except Exception:
            value_wei = gas_used = gas_price = 0
        rec["items"].append({"hash": h, "deltas": deltas, "native_in": native_in,
                             "value_wei": value_wei, "gas_used": gas_used, "gas_price": gas_price})

    tokens_needed = set()
    for rec in per_sender.values():
        for it in rec["items"]:
            tokens_needed.update(t for t, v in it["deltas"].items() if v != 0)

    fetched = 0
    for tok in sorted(tokens_needed) + [WETH]:
        if tok in dec:
            continue
        if fetched >= MAX_DEC_FETCH or time.time() - t0 > T_DEC_CUT:
            break
        fetched += 1
        try:
            res = rpc("eth_call", [{"to": tok, "data": SEL_DECIMALS}, "latest"], timeout=5)
            d = int(res, 16) if res and res != "0x" else -1
            if not (0 <= d <= 36):
                d = -1
        except Exception:
            err += 1
            d = -1
        dec[tok] = d

    prices = get_prices(tokens_needed | {WETH})
    eth_usd = prices.get(WETH)
    if not eth_usd:
        err += 1
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": err,
                "earners": [],
                "latest": {"chain": CHAIN, "head": head, "block_from": start,
                           "note": "no_eth_price", "elapsed_sec": round(time.time() - t0, 2)}}

    if ts_first and ts_last and ts_last > ts_first:
        window_sec = float(ts_last - ts_first)
    else:
        window_sec = WINDOW_BLOCKS * BLOCK_SEC
    if window_sec < 1.0:
        window_sec = WINDOW_BLOCKS * BLOCK_SEC

    earners = []
    measured_txs = 0
    unpriced_txs = 0
    unmeasured_senders = 0
    dropped_over_cap = 0
    for frm, rec in per_sender.items():
        if rec["window_count"] < MIN_WINDOW_COUNT:
            continue
        profits = []
        gas_usds = []
        bad = 0
        for it in rec["items"]:
            usd = 0.0
            bad_tx = False
            for tok, raw in it["deltas"].items():
                if raw == 0:
                    continue
                d = dec.get(tok, -1)
                p = prices.get(tok)
                if d is None or d < 0 or p is None:
                    bad_tx = True
                    continue
                usd += (raw / float(10 ** d)) * p
            if bad_tx:
                bad += 1
                continue
            gas_usd = (it["gas_used"] * it["gas_price"] / 1e18) * eth_usd
            usd -= (it["value_wei"] / 1e18) * eth_usd
            usd += (it["native_in"] / 1e18) * eth_usd
            usd -= gas_usd
            profits.append(usd)
            gas_usds.append(gas_usd)
        if bad or not profits or len(profits) != len(rec["items"]):
            unpriced_txs += bad
            unmeasured_senders += 1
            continue
        measured_txs += len(profits)
        sum_profit = sum(profits)
        if sum_profit <= 0:
            continue
        mean_profit = sum_profit / len(profits)
        count_24h = int(round(rec["window_count"] * 86400.0 / window_sec))
        est_24h = mean_profit * count_24h
        if est_24h > MAX_DAY_USD:
            dropped_over_cap += 1
            unmeasured_senders += 1
            continue
        top_to = max(rec["to"].items(), key=lambda kv: (kv[1], kv[0]))[0]
        top_sel = max(rec["sel"].items(), key=lambda kv: (kv[1], kv[0]))[0]
        earners.append({
            "chain": CHAIN,
            "address": frm,
            "contract": top_to,
            "method": ("selector %s を %s に送る。収支＝receipt の Transfer ログ×decimals 照合済みの DefiLlama "
                       "実価格 − 送付ネイティブ − 実ガス（+ WETH Withdrawal のネイティブ受取）。窓 %d ブロックで %d 回"
                       % (top_sel, top_to, WINDOW_BLOCKS, rec["window_count"])),
            "count_24h": count_24h,
            "est_profit_usd_24h": round(est_24h, 4),
            "gas_usd_avg": round(sum(gas_usds) / len(gas_usds), 8),
            "speed_race": "unknown",
            "evidence_tx": [it["hash"] for it in rec["items"]][:5],
            "role": "from",
            "selector": top_sel,
            "count_window": len(profits),
            "window_txs": rec["window_count"],
            "positive_window": sum(1 for p in profits if p > 0),
            "profit_window_usd": round(sum_profit, 4),
            "window_blocks": WINDOW_BLOCKS,
            "window_sec": round(window_sec, 1),
        })

    earners.sort(key=lambda e: (-e["est_profit_usd_24h"], e["address"]))
    earners = earners[:10]
    est_sum = round(sum(e["est_profit_usd_24h"] for e in earners), 4)
    return {
        "opportunities": len(earners),
        "est_net_usd": est_sum,
        "positive": sum(1 for e in earners if e["est_profit_usd_24h"] > 0),
        "errors": err,
        "earners": earners,
        "latest": {
            "chain": CHAIN,
            "head": head,
            "block_from": start,
            "blocks_scanned": head - start + 1,
            "window_sec": round(window_sec, 1),
            "scanned_txs": len(txmap),
            "senders_seen": len(by_sender),
            "repeat_senders": len(cands),
            "receipts_read": len(receipts),
            "measured_txs": measured_txs,
            "unpriced_txs": unpriced_txs,
            "unmeasured_senders": unmeasured_senders,
            "dropped_over_day_cap": dropped_over_cap,
            "earners_found": len(earners),
            "decimals_cached": len(dec),
            "elapsed_sec": round(time.time() - t0, 2),
        },
    }

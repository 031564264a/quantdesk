"""ds_scout_sonic_dex_earners（scout）：sonic の DEX Swap を送信者ごとに集計し、繰り返し利益を出しているアドレスを探す。

根拠：notes/earners/sonic-0x63b7028a.md（copyable, selector 0xa026383e, 呼び出し先 0x5543c617...）の
「送信者の ERC20 正味増減×DefiLlama 実価格 − 送付ネイティブ − 実測ガス」を、特定ルーターに限らず sonic の
V2/V3 Swap ログ全体へ広げて探す scout。送信・署名・割り込みはしない。自己完結。
"""
import json
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True

NAME = "ds_scout_sonic_dex_earners"
RELAY = "http://127.0.0.1:8545"
LANE = "research"
CHAIN = "sonic"
HEADERS = {"X-QD-Caller": NAME, "Content-Type": "application/json"}

SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WS = "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38"

WINDOW_BLOCKS = 3600
CHUNK = 600
MAX_TXS = 60
TIME_BUDGET = 42.0
LLAMA = "https://coins.llama.fi/prices/current/"


def _rpc(method, params, timeout=15):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    r = requests.post(f"{RELAY}/{LANE}/{CHAIN}", headers=HEADERS, json=body, timeout=timeout)
    j = r.json()
    if "result" in j and j["result"] is not None:
        return j["result"]
    raise RuntimeError(str(j.get("error"))[:200] if j.get("error") is not None else "no result")


def step(state):
    t0 = time.time()
    errors = 0
    dec_cache = state.setdefault("decimals", {})
    if not isinstance(dec_cache, dict):
        dec_cache = {}
        state["decimals"] = dec_cache

    def safe(method, params, timeout=15):
        nonlocal errors
        try:
            return _rpc(method, params, timeout)
        except Exception:  # noqa: BLE001
            errors += 1
            return None

    head_hex = safe("eth_blockNumber", [])
    if head_hex is None:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": errors,
                "earners": [], "status": "head_error"}

    head = int(head_hex, 16)

    def ts_of(n):
        b = safe("eth_getBlockByNumber", [hex(n), False])
        if not b:
            return None
        try:
            return int(b["timestamp"], 16)
        except Exception:  # noqa: BLE001
            return None

    ts_head = ts_of(head)
    span = 1000 if head > 1000 else max(1, head - 1)
    ts_prev = ts_of(head - span)
    if ts_head and ts_prev and ts_head > ts_prev and span > 0:
        bps = (ts_head - ts_prev) / float(span)
    else:
        bps = 2.0
    blocks_per_day = 86400.0 / max(bps, 0.1)

    start = max(1, head - WINDOW_BLOCKS + 1)
    window_blocks = head - start + 1
    scale_blocks = blocks_per_day / float(window_blocks)

    def scan_topic(topic):
        logs = []
        b = start
        chunk = CHUNK
        while b <= head:
            if time.time() - t0 > TIME_BUDGET:
                break
            e = min(head, b + chunk - 1)
            got = safe("eth_getLogs", [{"fromBlock": hex(b), "toBlock": hex(e), "topics": [topic]}], timeout=20)
            if got is None:
                if chunk > 50:
                    chunk = max(50, chunk // 2)
                    continue
                b = e + 1
                continue
            logs.extend(got)
            b = e + 1
        return logs

    swap_logs = scan_topic(SWAP_V2) + scan_topic(SWAP_V3)

    tx_info = {}
    for lg in swap_logs:
        try:
            h = lg["transactionHash"].lower()
            bn = int(lg["blockNumber"], 16)
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        router = ""
        tps = lg.get("topics") or []
        if len(tps) > 1 and isinstance(tps[1], str) and len(tps[1]) >= 42:
            router = "0x" + tps[1][-40:].lower()
        d = tx_info.setdefault(h, {"block": bn, "router": router})
        if not d["router"] and router:
            d["router"] = router

    total_txs = len(tx_info)
    if total_txs == 0:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": errors,
                "earners": [], "observed_txs": 0, "processed_txs": 0, "priced_txs": 0,
                "window_blocks": window_blocks, "blocks_per_day": round(blocks_per_day, 1),
                "scale_to_24h": round(scale_blocks, 3), "elapsed_sec": round(time.time() - t0, 2)}

    ordered = sorted(tx_info.items(), key=lambda kv: kv[1]["block"])
    if len(ordered) > MAX_TXS:
        k = len(ordered) / float(MAX_TXS)
        picked = []
        seen = set()
        for i in range(MAX_TXS):
            idx = min(len(ordered) - 1, int(i * k))
            h = ordered[idx][0]
            if h not in seen:
                seen.add(h)
                picked.append(ordered[idx])
        ordered = picked
        tx_scale = total_txs / float(len(ordered))
    else:
        tx_scale = 1.0

    per_tx = []
    processed = 0
    timed_out = False
    for h, meta in ordered:
        if time.time() - t0 > TIME_BUDGET:
            timed_out = True
            break
        tx = safe("eth_getTransactionByHash", [h])
        if not tx or not tx.get("from"):
            continue
        rc = safe("eth_getTransactionReceipt", [h])
        if not rc:
            continue
        processed += 1
        sender = tx["from"].lower()
        to = (tx.get("to") or "").lower()
        try:
            native_wei = int(tx.get("value", "0x0"), 16)
        except Exception:  # noqa: BLE001
            native_wei = 0
        try:
            gas_wei = int(rc.get("gasUsed", "0x0"), 16) * int(rc.get("effectiveGasPrice", "0x0"), 16)
        except Exception:  # noqa: BLE001
            gas_wei = 0
        row = {"sender": sender, "hash": h, "to": to, "native": native_wei, "gas_wei": gas_wei,
               "deltas": {}, "failed": False, "block": meta["block"]}
        st = rc.get("status")
        if st is not None and st not in ("0x1", 1):
            row["failed"] = True
            per_tx.append(row)
            continue
        deltas = {}
        for lg in rc.get("logs") or []:
            tps = lg.get("topics") or []
            if len(tps) != 3:
                continue
            if not isinstance(tps[0], str) or tps[0].lower() != TRANSFER:
                continue
            frm = "0x" + tps[1][-40:].lower()
            to_ = "0x" + tps[2][-40:].lower()
            try:
                val = int(lg.get("data", "0x0"), 16)
            except Exception:  # noqa: BLE001
                continue
            tok = (lg.get("address") or "").lower()
            if not tok:
                continue
            if frm == sender:
                deltas[tok] = deltas.get(tok, 0) - val
            if to_ == sender:
                deltas[tok] = deltas.get(tok, 0) + val
        row["deltas"] = deltas
        per_tx.append(row)

    tokens = set()
    for t in per_tx:
        for tok, v in t["deltas"].items():
            if v != 0:
                tokens.add(tok)
    tokens.add(WS)
    prices = {}
    coin_keys = [f"{CHAIN}:{tok}" for tok in sorted(tokens)]
    for i in range(0, len(coin_keys), 30):
        part = coin_keys[i:i + 30]
        try:
            r = requests.get(LLAMA + ",".join(part), timeout=20)
            j = r.json()
            for k, v in (j.get("coins") or {}).items():
                addr = k.split(":", 1)[-1].lower()
                if v.get("price") is not None:
                    try:
                        prices[addr] = float(v["price"])
                    except Exception:  # noqa: BLE001
                        pass
                if v.get("decimals") is not None:
                    try:
                        dec_cache[addr] = int(v["decimals"])
                    except Exception:  # noqa: BLE001
                        pass
        except Exception:  # noqa: BLE001
            errors += 1

    dec_calls = [0]

    def decimals_of(tok):
        if tok in dec_cache:
            try:
                return int(dec_cache[tok])
            except Exception:  # noqa: BLE001
                pass
        d = 18
        if dec_calls[0] < 15:
            dec_calls[0] += 1
            res = safe("eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"], timeout=10)
            if isinstance(res, str) and len(res) > 2:
                try:
                    d = int(res, 16)
                except Exception:  # noqa: BLE001
                    d = 18
        dec_cache[tok] = d
        return d

    native_price = float(prices.get(WS, 0.0))
    for t in per_tx:
        gas_usd = (t["gas_wei"] / 1e18) * native_price
        native_usd = (t["native"] / 1e18) * native_price
        if t["failed"]:
            t["net_usd"] = round(-gas_usd, 6)
            t["priced"] = native_price > 0
            continue
        net_usd = 0.0
        any_price = False
        for tok, val in t["deltas"].items():
            if val == 0:
                continue
            p = prices.get(tok)
            if p is None:
                continue
            dec = decimals_of(tok)
            net_usd += (val / float(10 ** dec)) * p
            any_price = True
        if not any_price and native_price <= 0:
            t["priced"] = False
            t["net_usd"] = 0.0
            continue
        t["priced"] = True
        t["net_usd"] = round(net_usd - native_usd - gas_usd, 6)

    senders = {}
    for t in per_tx:
        s = t["sender"]
        d = senders.setdefault(s, {"txs": [], "n_all": 0, "n": 0, "net_sum": 0.0,
                                   "gas_sum": 0.0, "pos": 0, "to": ""})
        d["txs"].append(t["hash"])
        d["n_all"] += 1
        if t.get("priced"):
            d["n"] += 1
            d["net_sum"] += t["net_usd"]
            d["gas_sum"] += (t["gas_wei"] / 1e18) * native_price
            if t["net_usd"] > 0:
                d["pos"] += 1
        if not d["to"] and t["to"]:
            d["to"] = t["to"]

    earners = []
    for s, d in senders.items():
        if d["n_all"] < 2 or d["n"] == 0:
            continue
        count_24h = d["n_all"] * tx_scale * scale_blocks
        if count_24h < 2:
            continue
        avg_net = d["net_sum"] / float(d["n"])
        est24 = avg_net * count_24h
        earners.append({
            "chain": CHAIN,
            "address": s,
            "contract": d["to"],
            "method": "DEX Swap 送信者（Swap V2/V3 ログの router へ tx。送信者の ERC20 正味増減×DefiLlama 実価格 − 送付ネイティブ − 実測ガス）",
            "count_24h": int(round(count_24h)),
            "est_profit_usd_24h": round(est24, 4),
            "gas_usd_avg": round(d["gas_sum"] / float(d["n"]), 6),
            "positive_share": round(d["pos"] / float(d["n"]), 3),
            "speed_race": "unknown",
            "evidence_tx": d["txs"][:3],
        })
    earners.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]

    priced_positive = sum(1 for t in per_tx if t.get("priced") and t["net_usd"] > 0)
    est_sum = round(sum(e["est_profit_usd_24h"] for e in earners), 4)

    return {
        "opportunities": total_txs,
        "est_net_usd": est_sum,
        "positive": priced_positive,
        "errors": errors,
        "earners": earners,
        "observed_txs": total_txs,
        "processed_txs": processed,
        "priced_txs": sum(1 for t in per_tx if t.get("priced")),
        "senders": len(senders),
        "window_blocks": window_blocks,
        "blocks_per_day": round(blocks_per_day, 1),
        "scale_to_24h": round(scale_blocks * tx_scale, 3),
        "native_price_usd": round(native_price, 8),
        "timed_out": timed_out,
        "elapsed_sec": round(time.time() - t0, 2),
    }

"""ds_scout_forensics_scroll: scroll の DEX Swap ログ（V2/V3 型）を走査し、tx 送信者の
トークン正味増減 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス で「同じアドレスが
繰り返しプラスを出している」ものを拾う scout（research レーンの読み取りのみ）。自己完結。
"""
import time
from collections import Counter

import requests

INTERVAL_SEC = 1800
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "scroll"
CALLER = "ds_scout_forensics_scroll"
WINDOW_BLOCKS = 600
CHUNK = 120
MAX_TX = 40
MIN_REPEAT = 2
TIME_BUDGET = 42.0

SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
LLAMA = "https://coins.llama.fi/prices/current/"
ZERO = "0x" + "0" * 40


def _rpc(method, params, timeout=15):
    r = requests.post(
        f"{RELAY}/research/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def _get_logs(lo, hi, topics):
    try:
        return _rpc("eth_getLogs", [{"fromBlock": hex(lo), "toBlock": hex(hi), "topics": topics}]) or []
    except Exception:
        if hi - lo <= 8:
            raise
        mid = (lo + hi) // 2
        return _get_logs(lo, mid, topics) + _get_logs(mid + 1, hi, topics)


def _prices(pairs):
    out = {}
    for i in range(0, len(pairs), 50):
        try:
            j = requests.get(LLAMA + ",".join(pairs[i:i + 50]), timeout=15).json()
        except Exception:
            continue
        for k, v in (j.get("coins") or {}).items():
            try:
                out[k.lower()] = (float(v["price"]), int(v.get("decimals", 18)))
            except Exception:
                pass
    return out


def _lookup(pr, tok):
    k = f"{CHAIN}:{tok}"
    if k in pr:
        return pr[k]
    for kk, vv in pr.items():
        if kk.endswith(":" + tok):
            return vv
    return None


def _addr(topic):
    return ("0x" + topic[-40:]).lower()


def _uint(data, i=0):
    h = (data or "0x")[2:]
    part = h[64 * i:64 * (i + 1)]
    return int(part, 16) if part else 0


def step(state):
    t0 = time.time()
    errors = 0
    out = {"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "earners": []}

    try:
        head = int(_rpc("eth_blockNumber", []), 16)
    except Exception:
        out["errors"] = 1
        return out
    lo = max(0, head - WINDOW_BLOCKS + 1)

    logs, b = [], lo
    while b <= head and time.time() - t0 < TIME_BUDGET:
        hi = min(head, b + CHUNK - 1)
        for topic in (SWAP_V2, SWAP_V3):
            try:
                logs += _get_logs(b, hi, [topic])
            except Exception:
                errors += 1
        b = hi + 1

    try:
        bh = _rpc("eth_getBlockByNumber", [hex(head), False]) or {}
        bl = _rpc("eth_getBlockByNumber", [hex(lo), False]) or {}
        win_sec = max(60.0, float(int(bh["timestamp"], 16) - int(bl["timestamp"], 16)))
    except Exception:
        errors += 1
        win_sec = WINDOW_BLOCKS * 3.0
    scale = min(86400.0 / win_sec, 48.0)

    by_tx, pool_block = {}, Counter()
    for lg in logs:
        try:
            txh = lg["transactionHash"].lower()
            blk = int(lg["blockNumber"], 16)
            pool = lg["address"].lower()
        except Exception:
            continue
        by_tx.setdefault(txh, []).append(lg)
        pool_block[(blk, pool)] += 1

    if not by_tx:
        out.update({"errors": errors, "swap_logs": len(logs), "swap_txs": 0, "window_blocks": WINDOW_BLOCKS,
                    "window_sec": round(win_sec, 1), "scale_to_24h": round(scale, 2),
                    "elapsed_sec": round(time.time() - t0, 2)})
        return out

    order = sorted(by_tx.keys(), key=lambda h: int(by_tx[h][0]["blockNumber"], 16))
    if len(order) > MAX_TX:
        stepn = len(order) / float(MAX_TX)
        order = list(dict.fromkeys(order[int(i * stepn)] for i in range(MAX_TX)))

    senders, tokens = {}, set()
    for txh in order:
        if time.time() - t0 > TIME_BUDGET:
            break
        try:
            tx = _rpc("eth_getTransactionByHash", [txh]) or {}
            rc = _rpc("eth_getTransactionReceipt", [txh]) or {}
        except Exception:
            errors += 1
            continue
        if not tx or not rc or int(rc.get("status", "0x1"), 16) == 0:
            continue
        sender = (tx.get("from") or "").lower()
        if not sender:
            continue
        deltas = {}
        for lg in rc.get("logs") or []:
            tps = lg.get("topics") or []
            if len(tps) < 3 or (tps[0] or "").lower() != TRANSFER:
                continue
            frm, to = _addr(tps[1]), _addr(tps[2])
            if frm == ZERO or to == ZERO:
                continue
            v = _uint(lg.get("data"))
            tok = (lg.get("address") or "").lower()
            if frm == sender:
                deltas[tok] = deltas.get(tok, 0) - v
            if to == sender:
                deltas[tok] = deltas.get(tok, 0) + v
        if not deltas:
            continue
        try:
            gas_wei = int(rc.get("gasUsed") or "0x0", 16) * int(
                rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
        except Exception:
            gas_wei = 0
        rep = senders.setdefault(sender, {"txs": [], "targets": Counter(), "sels": Counter(), "shared": 0})
        rep["txs"].append((txh, deltas, int(tx.get("value") or "0x0", 16), gas_wei))
        tgt = (tx.get("to") or "").lower()
        if tgt:
            rep["targets"][tgt] += 1
        rep["sels"][(tx.get("input") or "0x")[:10]] += 1
        if any(pool_block.get((int(lg["blockNumber"], 16), lg["address"].lower()), 0) >= 2
               for lg in by_tx.get(txh, [])):
            rep["shared"] += 1
        tokens.update(deltas.keys())

    pr = _prices([f"{CHAIN}:{t}" for t in tokens] + ["coingecko:ethereum"])
    eth_p = (pr.get("coingecko:ethereum") or (0.0, 18))[0]

    earners, total_net, positives, priced_txs = [], 0.0, 0, 0
    for addr, rep in senders.items():
        net_sum, gas_sum, n_priced, n_pos = 0.0, 0.0, 0, 0
        for txh, deltas, val_wei, gas_wei in rep["txs"]:
            tx_net, any_p = 0.0, False
            for tok, raw in deltas.items():
                p = _lookup(pr, tok)
                if not p:
                    continue
                tx_net += (raw / float(10 ** p[1])) * p[0]
                any_p = True
            if not any_p:
                continue
            gas_usd = (gas_wei / 1e18) * eth_p
            tx_net -= (val_wei / 1e18) * eth_p + gas_usd
            net_sum += tx_net
            gas_sum += gas_usd
            n_priced += 1
            if tx_net > 0:
                n_pos += 1
        priced_txs += n_priced
        total_net += net_sum
        positives += n_pos
        if n_priced < MIN_REPEAT:
            continue
        tgt = rep["targets"].most_common(1)[0][0] if rep["targets"] else ""
        sel = rep["sels"].most_common(1)[0][0] if rep["sels"] else ""
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": tgt,
            "method": ("Swap ログ（V2/V3）の tx 送信者のトークン正味 × DefiLlama 実価格 − 送付ネイティブ − "
                       f"実測ガス（selector {sel}、呼び出し先 {tgt}）"),
            "count_24h": int(round(n_priced * scale)),
            "est_profit_usd_24h": round(net_sum * scale, 4),
            "gas_usd_avg": round(gas_sum / n_priced, 6) if n_priced else 0.0,
            "speed_race": "yes" if rep["shared"] else "unknown",
            "evidence_tx": [t[0] for t in rep["txs"][:3]],
            "count_window": n_priced,
            "positive_share": round(n_pos / float(n_priced), 3) if n_priced else 0.0,
        })
    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)

    state["last_head"] = head
    out.update({
        "errors": errors,
        "opportunities": priced_txs,
        "est_net_usd": round(total_net, 4),
        "positive": positives,
        "earners": earners[:10],
        "swap_logs": len(logs),
        "swap_txs": len(by_tx),
        "sampled_txs": len(order),
        "txs_priced": priced_txs,
        "window_blocks": WINDOW_BLOCKS,
        "window_sec": round(win_sec, 1),
        "scale_to_24h": round(scale, 2),
        "native_price_usd": eth_p,
        "elapsed_sec": round(time.time() - t0, 2),
    })
    return out

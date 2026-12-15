"""ds_scout_thin_backrun_arbitrum（scout）：Arbitrum の薄いプールで同一ブロック内に
反対方向の Swap が続くバックラン tx を拾い、2 本目の送信者の正味利益を実測して
notes/earners 用の稼ぎ手候補として返す。型: thin-pool-backrun（notes/sources/nomipoyo.md）。
自己完結・読み取りのみ・署名/送金/割り込み（フロントラン・サンドイッチ）なし。
"""
import time

import requests
from eth_abi import decode

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545/research/arbitrum"
CALLER = "ds_scout_thin_backrun_arbitrum"
CHAIN = "arbitrum"
NATIVE = "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"   # WETH（ネイティブ ETH の実価格）
SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
CHUNK = 250
MAX_CHUNKS = 4
MAX_TXS = 16
SCAN_BUDGET_SEC = 30.0
TOTAL_BUDGET_SEC = 52.0


def rpc(method, params, timeout=15):
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j.get("error"))[:200])
    return j.get("result")


def fetch_swap_logs(frm, to, topic, depth=0):
    try:
        res = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "topics": [topic]}])
        return (res or []), 0
    except Exception:
        if to - frm >= 50 and depth < 3:
            mid = (frm + to) // 2
            a, e1 = fetch_swap_logs(frm, mid, topic, depth + 1)
            b, e2 = fetch_swap_logs(mid + 1, to, topic, depth + 1)
            return a + b, e1 + e2
        return [], 1


def swap_dir(log):
    """プールに token0 が入った（売り）= +1、出た（買い）= -1。None は解釈不能。"""
    try:
        ev0 = (log.get("topics") or [""])[0].lower()
        data = bytes.fromhex((log.get("data") or "0x")[2:])
        if ev0 == SWAP_V2:
            a0in, a1in, a0out, a1out = decode(["uint256", "uint256", "uint256", "uint256"], data)
            net0 = int(a0in) - int(a0out)
        elif ev0 == SWAP_V3:
            a0, a1, sp, liq, tick = decode(["int256", "int256", "uint160", "uint128", "int24"], data)
            net0 = int(a0)
        else:
            return None
    except Exception:
        return None
    if net0 == 0:
        return None
    return 1 if net0 > 0 else -1


def llama_prices(addrs):
    out = {}
    lst = sorted(set(a.lower() for a in addrs if a))
    for i in range(0, len(lst), 40):
        key = ",".join(f"{CHAIN}:{a}" for a in lst[i:i + 40])
        try:
            j = requests.get(f"https://coins.llama.fi/prices/current/{key}", timeout=10).json()
            for k, v in (j.get("coins") or {}).items():
                p = v.get("price")
                if p and float(p) > 0:
                    addr = k.split(":")[-1].lower()
                    out[addr] = (float(p), int(v.get("decimals") or 18))
        except Exception:
            continue
    return out


def step(state):
    t0 = time.time()
    errors = 0
    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [], "exploration_only": True, "error": "eth_blockNumber failed"}
    start = max(0, head - CHUNK * MAX_CHUNKS + 1)
    scanned_blocks = max(1, head - start + 1)
    logs = []
    timed_out = False
    for k in range(MAX_CHUNKS):
        frm = start + k * CHUNK
        to = min(head, frm + CHUNK - 1)
        if frm > to:
            break
        for topic in (SWAP_V2, SWAP_V3):
            if time.time() - t0 > SCAN_BUDGET_SEC:
                timed_out = True
                break
            got, e = fetch_swap_logs(frm, to, topic)
            errors += e
            logs.extend(got)
            if len(logs) >= 30000:
                timed_out = True
                break
        if timed_out:
            break

    # 同じブロック・同じプールで方向が反転した 2 本目の Swap をバックラン候補にする
    by_block_pool = {}
    for lg in logs:
        try:
            bn = int(lg["blockNumber"], 16)
            pool = lg["address"].lower()
            li = int(lg["logIndex"], 16)
            d = swap_dir(lg)
            txh = (lg.get("transactionHash") or "").lower()
        except Exception:
            continue
        if d is None or not txh:
            continue
        by_block_pool.setdefault((bn, pool), []).append((li, d, txh))

    cand = {}
    signals = 0
    for (bn, pool), arr in by_block_pool.items():
        arr.sort(key=lambda x: x[0])
        for i in range(1, len(arr)):
            if arr[i][1] * arr[i - 1][1] < 0 and arr[i][2] != arr[i - 1][2]:
                signals += 1
                txh = arr[i][2]
                if txh not in cand:
                    cand[txh] = {"block": bn, "pool": pool, "peer_tx": arr[i - 1][2]}

    tx_list = sorted(cand.items(), key=lambda kv: -kv[1]["block"])[:MAX_TXS]
    raw = []
    token_addrs = {NATIVE}
    for txh, meta in tx_list:
        if time.time() - t0 > TOTAL_BUDGET_SEC:
            timed_out = True
            break
        try:
            tx = rpc("eth_getTransactionByHash", [txh])
            rc = rpc("eth_getTransactionReceipt", [txh])
            if not tx or not rc or rc.get("status") != "0x1":
                continue
            frm = (tx.get("from") or "").lower()
            cto = (tx.get("to") or "").lower()
            if not frm or not cto:
                continue
            val = int(tx.get("value") or "0x0", 16)
            gprice = int(tx.get("gasPrice") or rc.get("effectiveGasPrice") or "0x0", 16)
            gused = int(rc.get("gasUsed") or "0x0", 16)
            deltas = {}
            for lg in rc.get("logs") or []:
                tp = lg.get("topics") or []
                if len(tp) < 3 or tp[0].lower() != TRANSFER:
                    continue
                f = "0x" + tp[1][-40:].lower()
                t = "0x" + tp[2][-40:].lower()
                if f != frm and t != frm:
                    continue
                try:
                    amt = int(lg.get("data") or "0x0", 16)
                except Exception:
                    continue
                tok = (lg.get("address") or "").lower()
                if not tok or amt == 0:
                    continue
                if f == frm:
                    deltas[tok] = deltas.get(tok, 0) - amt
                if t == frm:
                    deltas[tok] = deltas.get(tok, 0) + amt
            token_addrs.update(deltas.keys())
            raw.append({"tx": txh, "from": frm, "to": cto, "block": meta["block"],
                        "pool": meta["pool"], "value": val, "gas_price": gprice,
                        "gas_used": gused, "deltas": deltas,
                        "selector": (tx.get("input") or "0x")[:10].lower()})
        except Exception:
            errors += 1
            continue

    prices = llama_prices(token_addrs)
    nat = prices.get(NATIVE)
    native_price = nat[0] if nat else 0.0

    priced_txs = 0
    unpriced_txs = 0
    net_window_total = 0.0
    positive = 0
    per_sender = {}
    for r in raw:
        if not native_price:
            unpriced_txs += 1
            continue
        net = 0.0
        missing = False
        for tok, amt in r["deltas"].items():
            if amt == 0:
                continue
            pr = prices.get(tok)
            if not pr:
                if tok == NATIVE:
                    pr = (native_price, 18)
                else:
                    missing = True
                    break
            net += (amt / (10 ** pr[1])) * pr[0]
        if missing:
            unpriced_txs += 1
            continue
        net -= (r["value"] / 1e18) * native_price
        gas_usd = (r["gas_used"] * r["gas_price"] / 1e18) * native_price
        net -= gas_usd
        priced_txs += 1
        net_window_total += net
        if net > 0:
            positive += 1
        s = per_sender.setdefault(r["from"], {"count": 0, "net": 0.0, "gas": [], "sels": {},
                                                  "to": {}, "txs": [], "pos": 0})
        s["count"] += 1
        s["net"] += net
        s["gas"].append(gas_usd)
        s["sels"][r["selector"]] = s["sels"].get(r["selector"], 0) + 1
        s["to"][r["to"]] = s["to"].get(r["to"], 0) + 1
        if net > 0:
            s["pos"] += 1
        if len(s["txs"]) < 5:
            s["txs"].append(r["tx"])

    window_sec = 0.0
    try:
        b_to = rpc("eth_getBlockByNumber", [hex(head), False])
        b_fr = rpc("eth_getBlockByNumber", [hex(start), False])
        ts_to = int(b_to["timestamp"], 16)
        ts_fr = int(b_fr["timestamp"], 16)
        if ts_to > ts_fr:
            window_sec = float(ts_to - ts_fr)
    except Exception:
        errors += 1
    if window_sec <= 0:
        window_sec = float(scanned_blocks) * 0.25
    scale = 86400.0 / window_sec if window_sec > 0 else 0.0

    earners = []
    for addr, s in per_sender.items():
        if s["count"] <= 0:
            continue
        top_to = max(s["to"].items(), key=lambda kv: kv[1])[0]
        top_sels = sorted(s["sels"].items(), key=lambda kv: -kv[1])
        sel_txt = ",".join(k for k, _ in top_sels[:4])
        gas_avg = sum(s["gas"]) / len(s["gas"])
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": top_to,
            "method": ("thin-pool backrun: 同一ブロック内で同じプールに反対方向の Swap を含む tx の送信者の"
                       "トークン正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス"
                       f"（selector {sel_txt}）"),
            "count_24h": round(s["count"] * scale, 2),
            "est_profit_usd_24h": round(s["net"] * scale, 4),
            "gas_usd_avg": round(gas_avg, 6),
            "speed_race": "yes",
            "evidence_tx": s["txs"],
            "count_window": s["count"],
            "est_profit_usd_window": round(s["net"], 4),
            "positive_share": round(s["pos"] / s["count"], 3),
        })
    earners.sort(key=lambda e: -e["est_profit_usd_24h"])
    earners = earners[:10]

    return {
        "errors": errors,
        "opportunities": priced_txs,
        "est_net_usd": round(net_window_total, 4),
        "positive": positive,
        "earners": earners,
        "exploration_only": True,
        "chain": CHAIN,
        "head_block": head,
        "window_blocks": scanned_blocks,
        "window_sec": round(window_sec, 1),
        "scale_to_24h": round(scale, 2),
        "swap_logs": len(logs),
        "backrun_signals": signals,
        "candidate_txs": len(tx_list),
        "processed_txs": len(raw),
        "priced_txs": priced_txs,
        "missing_price_txs": unpriced_txs,
        "native_price_usd": native_price,
        "timed_out": timed_out,
        "elapsed_sec": round(time.time() - t0, 2),
    }

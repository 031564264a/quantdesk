"""ds_scout_dex_earners_zksync（scout）：zkSync Era の Swap ログから、同じ送信者が繰り返し
プラスの純増（ERC20 正味増減×DefiLlama 実価格 − 送付ネイティブ + WETH 引出 − 実測ガス）を
出しているアドレスを探す。research レーンの公開ログと receipt だけを読む。自己完結。

判定役の指示（notes/judge/latest.md）に合わせ、探索結果（earners・explored）は当方の
opportunities / est_net_usd / positive に混ぜず 0 のまま返す。24h 換算は実測と分けて記録する。
"""
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_dex_earners_zksync"
LANE = "research"
CHAIN = "zksync"
HEADERS = {"X-QD-Caller": CALLER}

TOPIC_SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
TOPIC_SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TOPIC_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
TOPIC_WITHDRAWAL = "0x7fcf532c15f0a6db0bd6d0e038bea71d30d808c7d98cb3bf7268a95bf5081b65"

WINDOW_BLOCKS = 300
MAX_TXS = 40
DEADLINE_SEC = 45.0
SCALE_CAP = 288.0


def _rpc(method, params, timeout=12):
    r = requests.post(
        f"{RELAY}/{LANE}/{CHAIN}",
        headers=HEADERS,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        timeout=timeout,
    )
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result") if isinstance(j, dict) else None


def _int_hex(x, default=0):
    try:
        return int(x, 16)
    except Exception:  # noqa: BLE001
        return default


def _fetch_swap_logs(frm, to, topic, errors, deadline):
    try:
        res = _rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "topics": [topic]}], timeout=10)
        return res or []
    except Exception:  # noqa: BLE001
        errors[0] += 1
    out = []
    cur = frm
    fails = 0
    while cur <= to and fails < 2 and time.time() < deadline:
        end = min(cur + 49, to)
        try:
            res = _rpc("eth_getLogs", [{"fromBlock": hex(cur), "toBlock": hex(end), "topics": [topic]}], timeout=10)
            if res:
                out.extend(res)
            fails = 0
        except Exception:  # noqa: BLE001
            errors[0] += 1
            fails += 1
        cur = end + 1
    return out


def _prices(keys, errors, deadline):
    out = {}
    ks = sorted({str(k).lower() for k in keys if k})
    for i in range(0, len(ks), 25):
        if time.time() > deadline:
            break
        part = ks[i:i + 25]
        try:
            j = requests.get("https://coins.llama.fi/prices/current/" + ",".join(part), timeout=8).json()
        except Exception:  # noqa: BLE001
            errors[0] += 1
            continue
        for k, v in (j.get("coins") or {}).items():
            p = v.get("price")
            if isinstance(p, (int, float)) and p > 0:
                d = v.get("decimals")
                dec = int(d) if isinstance(d, int) and 0 <= d <= 36 else 18
                out[str(k).lower()] = {"price": float(p), "decimals": dec}
    return out


def step(state):
    t0 = time.time()
    deadline = t0 + DEADLINE_SEC
    errors = [0]
    try:
        head = int(_rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        errors[0] += 1
        return {"errors": errors[0], "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [], "explored": {"processed_txs": 0, "priced_txs": 0}}

    frm = max(0, head - WINDOW_BLOCKS + 1)

    window_sec = float(WINDOW_BLOCKS)
    try:
        bh = _rpc("eth_getBlockByNumber", [hex(head), False])
        bf = _rpc("eth_getBlockByNumber", [hex(frm), False])
        diff = _int_hex(bh.get("timestamp")) - _int_hex(bf.get("timestamp"))
        if diff > 0:
            window_sec = float(diff)
    except Exception:  # noqa: BLE001
        errors[0] += 1

    logs = []
    for tp in (TOPIC_SWAP_V2, TOPIC_SWAP_V3):
        logs.extend(_fetch_swap_logs(frm, head, tp, errors, deadline))

    tx_hashes, seen = [], set()
    for lg in logs:
        h = str(lg.get("transactionHash") or "").lower()
        if h and h not in seen:
            seen.add(h)
            tx_hashes.append(h)
    observed_txs = len(tx_hashes)
    sample = tx_hashes[:MAX_TXS]

    processed = 0
    failed_txs = 0
    timed_out = False
    records = []

    for h in sample:
        if time.time() > deadline:
            timed_out = True
            break
        try:
            tx = _rpc("eth_getTransactionByHash", [h])
            rc = _rpc("eth_getTransactionReceipt", [h])
        except Exception:  # noqa: BLE001
            errors[0] += 1
            continue
        if not tx or not rc:
            errors[0] += 1
            continue
        processed += 1
        if _int_hex(rc.get("status"), 1) != 1:
            failed_txs += 1
            continue
        sender = str(tx.get("from") or "").lower()
        if not sender:
            continue
        to = str(tx.get("to") or "").lower()
        value_wei = _int_hex(tx.get("value"))
        gas_price = _int_hex(rc.get("effectiveGasPrice"), _int_hex(tx.get("gasPrice")))
        gas_wei = _int_hex(rc.get("gasUsed")) * gas_price
        deltas = {}
        native_in = 0
        for lg in rc.get("logs") or []:
            topics = lg.get("topics") or []
            if not topics:
                continue
            tp0 = str(topics[0]).lower()
            if tp0 == TOPIC_TRANSFER and len(topics) >= 3:
                f = ("0x" + str(topics[1])[-40:]).lower()
                t = ("0x" + str(topics[2])[-40:]).lower()
                val = _int_hex(lg.get("data"))
                tok = str(lg.get("address") or "").lower()
                if f == sender:
                    deltas[tok] = deltas.get(tok, 0) - val
                if t == sender:
                    deltas[tok] = deltas.get(tok, 0) + val
            elif tp0 == TOPIC_WITHDRAWAL and len(topics) >= 2:
                src = ("0x" + str(topics[1])[-40:]).lower()
                if src == sender:
                    native_in += _int_hex(lg.get("data"))
        deltas = {k: v for k, v in deltas.items() if v != 0}
        sel = str(tx.get("input") or "")[:10].lower()
        records.append({"tx": h, "sender": sender, "to": to, "value_wei": value_wei,
                        "gas_wei": gas_wei, "deltas": deltas, "native_in": native_in, "sel": sel})

    keys = ["coingecko:ethereum"]
    for rec in records:
        for tok in rec["deltas"]:
            keys.append(f"{CHAIN}:" + tok)
    pmap = _prices(keys, errors, deadline + 8.0)
    eth = pmap.get("coingecko:ethereum")
    eth_usd = eth["price"] if eth else None
    if eth_usd is None and records:
        errors[0] += 1

    priced_txs = 0
    unpriced_txs = 0
    senders = {}
    measured_sum = 0.0

    for rec in records:
        if eth_usd is None:
            unpriced_txs += 1
            continue
        tok_usd = 0.0
        ok = True
        for tok, amt in rec["deltas"].items():
            pr = pmap.get(f"{CHAIN}:{tok}")
            if not pr:
                ok = False
                break
            tok_usd += (amt / (10 ** pr["decimals"])) * pr["price"]
        if not ok:
            unpriced_txs += 1
            continue
        native_usd = ((rec["native_in"] - rec["value_wei"]) / 1e18) * eth_usd
        gas_usd = (rec["gas_wei"] / 1e18) * eth_usd
        net = tok_usd + native_usd - gas_usd
        priced_txs += 1
        measured_sum += net
        st = senders.setdefault(rec["sender"], {"count": 0, "net": 0.0, "pos": 0, "gas": 0.0,
                                                "tos": {}, "sel": {}, "txs": []})
        st["count"] += 1
        st["net"] += net
        if net > 0:
            st["pos"] += 1
        st["gas"] += gas_usd
        st["tos"][rec["to"]] = st["tos"].get(rec["to"], 0) + 1
        st["sel"][rec["sel"]] = st["sel"].get(rec["sel"], 0) + 1
        st["txs"].append((net, rec["tx"]))

    scale = min(86400.0 / window_sec, SCALE_CAP)
    earners = []
    for addr, st in senders.items():
        if st["count"] < 2 or st["net"] <= 0:
            continue
        top_to = max(st["tos"].items(), key=lambda kv: kv[1])[0]
        top_sel = max(st["sel"].items(), key=lambda kv: kv[1])[0]
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": top_to,
            "method": ("Swap V2/V3 ログの tx 送信者。送信者の ERC20 正味増減×DefiLlama 実価格 − 送付ネイティブ"
                       f" + WETH 引出 − 実測ガス（selector {top_sel}、{WINDOW_BLOCKS} ブロック"
                       f" {window_sec:.0f} 秒窓で実測 {st['count']} 件、24h 換算は上限 {scale:.0f} 倍）"),
            "count_24h": int(round(st["count"] * scale)),
            "est_profit_usd_24h": round(st["net"] * scale, 4),
            "gas_usd_avg": round(st["gas"] / st["count"], 6),
            "speed_race": "unknown",
            "evidence_tx": [t for _, t in sorted(st["txs"], key=lambda x: x[0], reverse=True)[:3]],
            "count_window": st["count"],
            "measured_profit_usd": round(st["net"], 6),
            "positive_share": round(st["pos"] / st["count"], 3),
        })
    earners.sort(key=lambda e: e["measured_profit_usd"], reverse=True)

    return {
        "errors": errors[0],
        "opportunities": 0,
        "est_net_usd": 0.0,
        "positive": 0,
        "earners": earners[:10],
        "explored": {
            "chain": CHAIN,
            "head_block": head,
            "window_blocks": WINDOW_BLOCKS,
            "window_sec": round(window_sec, 1),
            "scale_to_24h": round(scale, 2),
            "swap_logs": len(logs),
            "observed_txs": observed_txs,
            "sampled_txs": len(sample),
            "processed_txs": processed,
            "priced_txs": priced_txs,
            "failed_txs": failed_txs,
            "unpriced_txs": unpriced_txs,
            "senders": len(senders),
            "measured_profit_usd": round(measured_sum, 6),
            "native_price_usd": eth_usd,
            "timed_out": timed_out,
            "elapsed_sec": round(time.time() - t0, 1),
        },
    }

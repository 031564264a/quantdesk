"""ds_scout_bridged_lag_zksync: zkSync のブリッジ資産（0x0 mint）で反復して稼ぐ送信者を探す scout。

型: notes/sources/nomipoyo.md の bridged-asset-lag。research レーンの公開ログと receipt だけを読む。自己完結。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "zksync"
CALLER = "ds_scout_bridged_lag_zksync"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO_TOPIC = "0x" + "0" * 64

WINDOW_BLOCKS = 300
MAX_MINT_LOGS = 2000
MAX_TOKENS = 4
MAX_TXS = 8
TIME_BUDGET = 45.0


def _rpc(method, params, timeout=15):
    r = requests.post(
        f"{RELAY}/research/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    r.raise_for_status()
    j = r.json()
    if "error" in j:
        raise ValueError(str(j["error"])[:200])
    return j.get("result")


def _logs(topics, start, end, address=None, max_chunk=50, cap=MAX_MINT_LOGS, deadline=None):
    out, errors, chunk, b = [], 0, max_chunk, start
    while b <= end:
        if deadline is not None and time.time() > deadline:
            break
        e = min(end, b + chunk - 1)
        flt = {"fromBlock": hex(b), "toBlock": hex(e), "topics": topics}
        if address:
            flt["address"] = address
        try:
            res = _rpc("eth_getLogs", [flt]) or []
            out.extend(res)
            if len(out) >= cap:
                out = out[:cap]
                break
            b = e + 1
        except Exception:
            errors += 1
            if chunk > 10:
                chunk //= 2
            else:
                b = e + 1
    return out, errors


def _prices(coins):
    if not coins:
        return {}
    try:
        r = requests.get("https://coins.llama.fi/prices/current/" + ",".join(coins), timeout=12)
        r.raise_for_status()
        return (r.json() or {}).get("coins", {}) or {}
    except Exception:
        return {}


def _f(x, default=0.0):
    try:
        return float(x)
    except Exception:
        return default


def step(state):
    t0 = time.time()
    deadline = t0 + TIME_BUDGET
    errors = 0
    res = {
        "chain": CHAIN, "head_block": None, "window_blocks": WINDOW_BLOCKS,
        "window_sec": None, "scale_to_24h": None,
        "mint_logs": 0, "minted_tokens": 0, "candidate_txs": 0,
        "processed_txs": 0, "priced_txs": 0, "unpriced_txs": 0, "failed_txs": 0,
        "earners": [], "exploration_only": True,
        "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0,
        "elapsed_sec": 0.0,
    }
    try:
        head = int(_rpc("eth_blockNumber", []), 16)
    except Exception:
        res["errors"] = 1
        res["elapsed_sec"] = round(time.time() - t0, 2)
        return res
    res["head_block"] = head
    start = max(0, head - WINDOW_BLOCKS + 1)

    window_sec = None
    try:
        b0 = _rpc("eth_getBlockByNumber", [hex(start), False])
        b1 = _rpc("eth_getBlockByNumber", [hex(head), False])
        if b0 and b1:
            window_sec = int(b1["timestamp"], 16) - int(b0["timestamp"], 16)
    except Exception:
        errors += 1
    if not window_sec or window_sec <= 0:
        window_sec = WINDOW_BLOCKS
    scale = min(86400.0 / float(window_sec), 288.0)
    res["window_sec"] = window_sec
    res["scale_to_24h"] = round(scale, 2)

    mint_logs, e1 = _logs([TRANSFER, ZERO_TOPIC], start, head, deadline=deadline)
    errors += e1
    res["mint_logs"] = len(mint_logs)
    counts = {}
    for lg in mint_logs:
        tok = (lg.get("address") or "").lower()
        if tok:
            counts[tok] = counts.get(tok, 0) + 1
    res["minted_tokens"] = len(counts)
    if not counts:
        res["errors"] = errors
        res["elapsed_sec"] = round(time.time() - t0, 2)
        state["last_head"] = head
        return res

    tokens = [t for t, _ in sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:MAX_TOKENS]]

    tx_hashes, seen = [], set()
    for tok in tokens:
        if time.time() > deadline:
            break
        logs, e2 = _logs([TRANSFER], start, head, address=tok, max_chunk=100, cap=500, deadline=deadline)
        errors += e2
        for lg in logs:
            h = lg.get("transactionHash")
            if h and h not in seen:
                seen.add(h)
                tx_hashes.append(h)
    res["candidate_txs"] = len(tx_hashes)
    if not tx_hashes:
        res["errors"] = errors
        res["elapsed_sec"] = round(time.time() - t0, 2)
        state["last_head"] = head
        return res

    txs = []
    for h in tx_hashes[:MAX_TXS]:
        if time.time() > deadline:
            break
        try:
            tx = _rpc("eth_getTransactionByHash", [h])
            rc = _rpc("eth_getTransactionReceipt", [h])
        except Exception:
            errors += 1
            res["failed_txs"] += 1
            continue
        if not tx or not rc or (rc.get("status") not in (None, "0x1", 1)):
            res["failed_txs"] += 1
            continue
        txs.append((h, tx, rc))

    tok_addrs = []
    for _, _, rc in txs:
        for lg in rc.get("logs", []):
            if (lg.get("topics") or [None])[0] == TRANSFER:
                a = (lg.get("address") or "").lower()
                if a and a not in tok_addrs:
                    tok_addrs.append(a)
    tok_addrs = tok_addrs[:12]
    px = _prices(["coingecko:ethereum"] + [f"era:{a}" for a in tok_addrs])
    if not any(k.startswith("era:") for k in px):
        px.update(_prices(["coingecko:ethereum"] + [f"zksync:{a}" for a in tok_addrs]))
    if not px:
        errors += 1
    eth_px = None
    for k in ("coingecko:ethereum", "ethereum:0x0000000000000000000000000000000000000000"):
        if k in px:
            eth_px = _f(px[k].get("price"))
            if eth_px:
                break

    prof = {}
    for h, tx, rc in txs:
        res["processed_txs"] += 1
        sender = (tx.get("from") or "").lower()
        to = (tx.get("to") or "").lower()
        inp = tx.get("input") or "0x"
        selector = inp[:10] if len(inp) >= 10 else "0x"
        net_usd = 0.0
        priced_any = False
        for lg in rc.get("logs", []):
            topics = lg.get("topics") or []
            if not topics or topics[0] != TRANSFER or len(topics) < 3:
                continue
            a = (lg.get("address") or "").lower()
            p = None
            for k in (f"era:{a}", f"zksync:{a}"):
                if k in px and px[k].get("price") is not None:
                    p = px[k]
                    break
            if p is None:
                continue
            dec = int(p.get("decimals", 18))
            try:
                amt = int(lg.get("data", "0x0"), 16)
            except Exception:
                continue
            val = amt / (10 ** dec) * _f(p.get("price"))
            frm = "0x" + topics[1][-40:].lower()
            to_ = "0x" + topics[2][-40:].lower()
            if to_ == sender:
                net_usd += val
                priced_any = True
            if frm == sender:
                net_usd -= val
                priced_any = True
        if not priced_any or eth_px is None:
            res["unpriced_txs"] += 1
            continue
        try:
            native = int(tx.get("value", "0x0"), 16) / 1e18
        except Exception:
            native = 0.0
        gas_cost_eth = 0.0
        try:
            gas_used = int(rc.get("gasUsed", "0x0"), 16)
            gp = rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
            gas_cost_eth = gas_used * int(gp, 16) / 1e18
        except Exception:
            gas_cost_eth = 0.0
        gas_usd = gas_cost_eth * eth_px
        native_usd = native * eth_px
        profit = net_usd - native_usd - gas_usd
        res["priced_txs"] += 1
        key = (sender, to, selector)
        d = prof.setdefault(key, {"count": 0, "profit": 0.0, "positive": 0, "gas": 0.0,
                                  "txs": [], "tokens": {}})
        d["count"] += 1
        d["profit"] += profit
        if profit > 0:
            d["positive"] += 1
            if len(d["txs"]) < 3:
                d["txs"].append(h)
        d["gas"] += gas_usd
        for lg in rc.get("logs", []):
            if (lg.get("topics") or [None])[0] == TRANSFER:
                a = (lg.get("address") or "").lower()
                d["tokens"][a] = d["tokens"].get(a, 0) + 1

    earners = []
    for (sender, to, selector), d in prof.items():
        if d["count"] < 2 or d["profit"] <= 0:
            continue
        earners.append({
            "chain": CHAIN,
            "address": sender,
            "contract": to,
            "method": ("bridged-asset-lag: 0x0 mint のブリッジ資産を含む tx の送信者純益"
                       "（ERC20 正味×DefiLlama 実価格 − ネイティブ送付 − 実測ガス）。"
                       f"selector {selector}"),
            "count_24h": round(d["count"] * scale, 2),
            "est_profit_usd_24h": round(d["profit"] * scale, 4),
            "gas_usd_avg": round(d["gas"] / max(d["count"], 1), 6),
            "speed_race": "unknown",
            "evidence_tx": d["txs"],
            "count_window": d["count"],
            "est_profit_usd_window": round(d["profit"], 4),
            "positive_share": round(d["positive"] / max(d["count"], 1), 3),
            "top_tokens": list(d["tokens"].keys())[:5],
        })
    earners.sort(key=lambda x: x["est_profit_usd_window"], reverse=True)
    earners = earners[:10]
    res["earners"] = earners
    res["opportunities"] = len(earners)
    res["est_net_usd"] = round(sum(e["est_profit_usd_window"] for e in earners), 4)
    res["positive"] = sum(1 for e in earners if e["est_profit_usd_window"] > 0)
    res["errors"] = errors
    res["elapsed_sec"] = round(time.time() - t0, 2)
    state["last_head"] = head
    return res

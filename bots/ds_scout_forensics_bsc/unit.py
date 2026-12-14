"""ds_scout_forensics_bsc（scout）：bot-tx-forensics の手順で BSC の取引を
(送信者, 呼び出し先) ごとに束ね、receipt の ERC20 Transfer から送信者の純増を実価格−実測ガスで評価して
「同じアドレスが繰り返し利益を出している」ものを探す。中継 research レーン専用・自己完結。
"""
import time

import requests

INTERVAL_SEC = 600
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "bsc"
CALLER = "ds_scout_forensics_bsc"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WBNB = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"
MAX_BLOCKS = 30
MAX_PAIRS = 12
MAX_RECEIPTS = 5
TIME_BUDGET = 42.0
MAX_DECIMALS = 25


def _rpc(method, params):
    j = requests.post(
        f"{RELAY}/research/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=20,
    ).json()
    if "result" not in j:
        raise RuntimeError(f"{method}: {str(j.get('error'))[:160]}")
    return j["result"]


def _decimals(state, token, budget):
    cache = state.setdefault("decimals", {})
    if token in cache:
        return cache[token]
    if budget[0] <= 0:
        return None
    budget[0] -= 1
    d = None
    try:
        r = _rpc("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        if isinstance(r, str) and r not in ("0x", ""):
            d = int(r, 16)
    except Exception:  # noqa: BLE001
        d = None
    if d is None:
        d = 18
    if not (0 <= d <= 36):
        d = 18
    cache[token] = d
    return d


def _prices(tokens):
    out = {}
    need = sorted(tokens)
    for i in range(0, len(need), 20):
        chunk = need[i:i + 20]
        keys = ",".join(f"{CHAIN}:{t}" for t in chunk)
        try:
            j = requests.get(f"https://coins.llama.fi/prices/current/{keys}", timeout=20).json()
            coins = j.get("coins") or {}
        except Exception:  # noqa: BLE001
            coins = {}
        for t in chunk:
            c = coins.get(f"{CHAIN}:{t}") or {}
            p = c.get("price")
            if isinstance(p, (int, float)) and p > 0:
                out[t] = float(p)
    return out


def step(state):
    t0 = time.time()
    errors = 0
    try:
        latest = int(_rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "earners": []}

    last = state.get("last_block")
    if isinstance(last, int) and 0 < latest - last <= 400:
        start = last + 1
    else:
        start = max(0, latest - MAX_BLOCKS + 1)
    end = min(latest, start + MAX_BLOCKS - 1)

    pairs = {}
    txs_seen = 0
    blocks_ok = 0
    for bn in range(start, end + 1):
        if time.time() - t0 > TIME_BUDGET * 0.45:
            break
        try:
            blk = _rpc("eth_getBlockByNumber", [hex(bn), True])
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not blk:
            continue
        blocks_ok += 1
        for tx in blk.get("transactions") or []:
            if not isinstance(tx, dict):
                continue
            txs_seen += 1
            frm = (tx.get("from") or "").lower()
            to = (tx.get("to") or "").lower()
            inp = tx.get("input") or "0x"
            if not frm or not to or len(inp) < 10:
                continue
            pairs.setdefault((frm, to), []).append(tx)

    state["last_block"] = end

    cand = sorted(pairs.items(), key=lambda kv: -len(kv[1]))[:MAX_PAIRS]

    samples = []
    tokens_needed = set()
    skipped_unpriced = 0
    for (frm, to), txs in cand:
        if time.time() - t0 > TIME_BUDGET * 0.72:
            break
        for tx in txs[:MAX_RECEIPTS]:
            if time.time() - t0 > TIME_BUDGET * 0.72:
                break
            try:
                rc = _rpc("eth_getTransactionReceipt", [tx["hash"]])
            except Exception:  # noqa: BLE001
                errors += 1
                continue
            if not rc or rc.get("status") not in ("0x1", 1):
                continue
            deltas = {}
            for lg in rc.get("logs") or []:
                tp = lg.get("topics") or []
                if len(tp) < 3 or (tp[0] or "").lower() != TRANSFER:
                    continue
                tok = (lg.get("address") or "").lower()
                src = "0x" + tp[1][-40:].lower()
                dst = "0x" + tp[2][-40:].lower()
                try:
                    v = int(lg.get("data") or "0x0", 16)
                except Exception:  # noqa: BLE001
                    continue
                if dst == frm:
                    deltas[tok] = deltas.get(tok, 0) + v
                elif src == frm:
                    deltas[tok] = deltas.get(tok, 0) - v
            if not deltas:
                skipped_unpriced += 1
                continue
            tokens_needed.update(deltas.keys())
            try:
                gused = int(rc.get("gasUsed") or "0x0", 16)
                gprice = int(rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
                gas_wei = gused * gprice
            except Exception:  # noqa: BLE001
                gas_wei = 0
            try:
                val_wei = int(tx.get("value") or "0x0", 16)
            except Exception:  # noqa: BLE001
                val_wei = 0
            samples.append({
                "frm": frm, "to": to, "hash": tx["hash"], "input": tx.get("input") or "0x",
                "deltas": deltas, "gas_wei": gas_wei, "val_wei": val_wei,
            })

    if not samples:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": errors,
                "earners": [], "blocks_scanned": blocks_ok, "txs_seen": txs_seen,
                "pairs": len(pairs), "latest_block": latest,
                "elapsed_sec": round(time.time() - t0, 2)}

    prices = _prices(set(tokens_needed) | {WBNB})
    native_usd = prices.get(WBNB)
    if not native_usd:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": errors + 1,
                "earners": [], "blocks_scanned": blocks_ok, "txs_seen": txs_seen,
                "latest_block": latest, "elapsed_sec": round(time.time() - t0, 2)}

    budget = [MAX_DECIMALS]
    agg = {}
    evaluated = 0
    total_net = 0.0
    pos_txs = 0
    for s in samples:
        if time.time() - t0 > TIME_BUDGET:
            break
        net = 0.0
        ok = True
        for tok, raw in s["deltas"].items():
            p = prices.get(tok)
            if not p:
                ok = False
                break
            dec = _decimals(state, tok, budget)
            if dec is None:
                ok = False
                break
            net += raw / (10 ** dec) * p
        if not ok:
            skipped_unpriced += 1
            continue
        gas_usd = (s["gas_wei"] + s["val_wei"]) / 1e18 * native_usd
        net -= gas_usd
        evaluated += 1
        total_net += net
        if net > 0:
            pos_txs += 1
        a = agg.setdefault((s["frm"], s["to"]), {"n": 0, "net": 0.0, "gas": 0.0, "txs": [], "sels": {}})
        a["n"] += 1
        a["net"] += net
        a["gas"] += gas_usd
        sel = s["input"][:10].lower()
        a["sels"][sel] = a["sels"].get(sel, 0) + 1
        a["txs"].append((net, s["hash"]))

    earners = []
    for (frm, to), a in agg.items():
        if a["n"] < 2 or a["net"] <= 0:
            continue
        sel = max(a["sels"].items(), key=lambda kv: kv[1])[0]
        top = [h for _, h in sorted(a["txs"], key=lambda x: -x[0])][:5]
        earners.append({
            "chain": CHAIN,
            "address": frm,
            "contract": to,
            "method": f"bot-tx-forensics: selector {sel} を呼ぶ手口（送信者の ERC20 純増−実測ガス）",
            "count_24h": a["n"],
            "est_profit_usd_24h": round(a["net"], 6),
            "gas_usd_avg": round(a["gas"] / a["n"], 6),
            "speed_race": "unknown",
            "evidence_tx": top,
        })
    earners.sort(key=lambda e: -e["est_profit_usd_24h"])
    earners = earners[:10]

    return {
        "opportunities": evaluated,
        "est_net_usd": round(total_net, 6),
        "positive": pos_txs,
        "errors": errors,
        "blocks_scanned": blocks_ok,
        "txs_seen": txs_seen,
        "pairs": len(pairs),
        "pairs_tested": len(cand),
        "evaluated": evaluated,
        "skipped_unpriced": skipped_unpriced,
        "latest_block": latest,
        "scanned_from": start,
        "scanned_to": end,
        "elapsed_sec": round(time.time() - t0, 2),
        "earners": earners,
    }

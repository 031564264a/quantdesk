"""ds_scout_bridge_ce_swaps（scout、optimism）：bridged-asset の薄いプールの Swap を拾い、
同じアドレスが 24 時間に繰り返し利益を出しているかを見つける。自己完結。

- 中継の research レーンだけを読む（X-QD-Caller で名乗る）。
- 手口は変えず、数え方と出力だけ直した（2026-12-15 fix_unit）：
  1) count_24h が全アドレスで同じ値（スキャンした Swap の総数 24）になっていた → アドレスごとに数える。
  2) 推定利益がマイナスの行を 10 件中 9 件 notes/earners に書いていた → プラスだけを上位 10 件に書く。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

CHAIN = "optimism"
CALLER = "ds_scout_bridge_ce_swaps"
RELAY = "http://127.0.0.1:8545/research/optimism"
LLAMA = "https://coins.llama.fi/prices/current/"

V2_SWAP = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
V3_SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ETH_PROXY = "0x4200000000000000000000000000000000000006"  # OP の WETH（ガスと送付ネイティブの価格に使う）

WINDOW_BLOCKS = 300
MAX_TXS = 60
KEEP_SEC = 86400
MAX_STATE_TXS = 4000
RPC_TIMEOUT = 20


def _rpc(method, params, timeout=RPC_TIMEOUT):
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if "result" not in j:
        raise RuntimeError(str(j.get("error"))[:160])
    return j["result"]


def _prices(addrs):
    """DefiLlama の実価格（optimism:<addr>）。"""
    keys = sorted({f"{CHAIN}:{a.lower()}" for a in addrs if a})
    out = {}
    for i in range(0, len(keys), 40):
        try:
            j = requests.get(LLAMA + ",".join(keys[i:i + 40]), timeout=20).json()
        except Exception:  # noqa: BLE001
            continue
        for k, v in (j.get("coins") or {}).items():
            try:
                out[k.split(":", 1)[1].lower()] = float(v.get("price") or 0.0)
            except Exception:  # noqa: BLE001
                continue
    return out


def _decimals(tok, cache):
    if tok in cache:
        return cache[tok]
    d = 18
    try:
        d = int(_rpc("eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"], timeout=10), 16)
        if d < 0 or d > 36:
            d = 18
    except Exception:  # noqa: BLE001
        d = 18
    cache[tok] = d
    return d


def step(state):
    now = int(time.time())
    errors = 0
    seen = state.get("txs") or {}
    dec_cache = state.get("decimals") or {}

    for h in [h for h, v in list(seen.items()) if now - int(v.get("ts") or 0) > KEEP_SEC]:
        seen.pop(h, None)

    logs = []
    try:
        head = int(_rpc("eth_blockNumber", []), 16)
        frm = max(0, head - WINDOW_BLOCKS)
    except Exception:  # noqa: BLE001
        state["txs"] = seen
        state["decimals"] = dec_cache
        return {"errors": errors + 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [], "chains_ok": 0}

    for topic in (V2_SWAP, V3_SWAP):
        try:
            logs += _rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(head),
                                           "topics": [topic]}], timeout=25) or []
        except Exception:  # noqa: BLE001
            errors += 1

    pools = {}
    for lg in logs:
        a = (lg.get("address") or "").lower()
        pools[a] = pools.get(a, 0) + 1

    hashes = []
    for lg in reversed(logs):
        h = lg.get("transactionHash") or ""
        if h and h not in seen and h not in hashes:
            hashes.append(h)
        if len(hashes) >= MAX_TXS:
            break

    rows = {}
    for h in hashes:
        try:
            tx = _rpc("eth_getTransactionByHash", [h])
            rc = _rpc("eth_getTransactionReceipt", [h])
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not tx or not rc:
            continue
        if str(rc.get("status") or "").lower() not in ("0x1", "1"):
            continue
        sender = (tx.get("from") or "").lower()
        if not sender:
            continue
        net = {}
        for lg in rc.get("logs") or []:
            t = lg.get("topics") or []
            if len(t) < 3 or (t[0] or "").lower() != TRANSFER:
                continue
            tok = (lg.get("address") or "").lower()
            try:
                val = int(lg.get("data") or "0x0", 16)
            except Exception:  # noqa: BLE001
                continue
            f = "0x" + t[1][-40:].lower()
            to = "0x" + t[2][-40:].lower()
            if f == sender:
                net[tok] = net.get(tok, 0) - val
            if to == sender:
                net[tok] = net.get(tok, 0) + val
        net = {k: v for k, v in net.items() if v != 0}
        try:
            gas_wei = int(rc.get("gasUsed") or "0x0", 16) * int(
                rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
        except Exception:  # noqa: BLE001
            gas_wei = 0
        rows[h] = {"sender": sender, "to": (tx.get("to") or "").lower(), "net": net,
                   "value": int(tx.get("value") or "0x0", 16), "gas_wei": gas_wei}

    toks = {ETH_PROXY}
    for r in rows.values():
        toks.update(r["net"].keys())
    pr = _prices(toks)
    eth_usd = pr.get(ETH_PROXY.lower(), 0.0)

    for h, r in rows.items():
        profit = 0.0
        for tok, amt in r["net"].items():
            p = pr.get(tok, 0.0)
            if p <= 0:
                continue
            d = _decimals(tok, dec_cache)
            profit += (amt / float(10 ** d)) * p
        profit -= (r["value"] / 1e18) * eth_usd
        gas_usd = (r["gas_wei"] / 1e18) * eth_usd
        profit -= gas_usd
        seen[h] = {"ts": now, "sender": r["sender"], "to": r["to"],
                   "profit": round(profit, 6), "gas": round(gas_usd, 6)}

    if len(seen) > MAX_STATE_TXS:
        keep = sorted(seen.items(), key=lambda kv: int(kv[1].get("ts") or 0),
                      reverse=True)[:MAX_STATE_TXS]
        seen = dict(keep)

    agg = {}
    for h, v in seen.items():
        s = v.get("sender") or ""
        if not s:
            continue
        a = agg.setdefault(s, {"n": 0, "profit": 0.0, "gas": 0.0, "to": {}, "txs": []})
        a["n"] += 1
        a["profit"] += float(v.get("profit") or 0.0)
        a["gas"] += float(v.get("gas") or 0.0)
        to = v.get("to") or ""
        if to:
            a["to"][to] = a["to"].get(to, 0) + 1
        if len(a["txs"]) < 3:
            a["txs"].append(h)

    earners = []
    for s, a in agg.items():
        if a["n"] < 2 or a["profit"] <= 0:
            continue
        contract = max(a["to"], key=a["to"].get) if a["to"] else ""
        earners.append({
            "chain": CHAIN,
            "address": s,
            "contract": contract,
            "method": "bridged-asset thin-pool swap（V2/V3 Swap ログ、送信者のトークン正味増減 × llama 実価格 − 送付ネイティブ − ガス）",
            "count_24h": a["n"],
            "est_profit_usd_24h": round(a["profit"], 4),
            "gas_usd_avg": round(a["gas"] / a["n"], 6),
            "speed_race": "unknown",
            "evidence_tx": a["txs"],
        })
    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]

    state["txs"] = seen
    state["decimals"] = dec_cache
    positive = sum(1 for a in agg.values() if a["profit"] > 0)
    return {
        "errors": errors,
        "opportunities": len(agg),
        "est_net_usd": round(sum(e["est_profit_usd_24h"] for e in earners), 4),
        "positive": positive,
        "earners": earners,
        "scanned_swaps": len(logs),
        "pairs_checked": sum(1 for v in pools.values() if v >= 2),
        "txs_priced": len(rows),
        "chains_ok": 1,
    }

"""ds_scout_block_earners（scout）：ブロックを歩いて、同じ送信者が繰り返し利益を出しているか調べる。

2026-12-14 22:52 の修正（判定役 ChatGPT の DeepSeek(C)-2）：
- Mantle のシステム取引（0xdeaddeaddeaddeaddeaddeaddeaddeaddead0001 を含む）を識別して除外
- 自己資金移動・片側だけの入金・価格不明の支払いを分離
- 純益 0 以下を earners に載せない
- 除外理由別件数とチェーン別の取得状況を返す
自己完結。
"""
import time
from collections import defaultdict

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_block_earners"
CHAINS = ["mantle", "base", "bsc", "arbitrum", "optimism"]
BLOCKS_PER_CHAIN = 2
MAX_TX = 20

# ネイティブ資産の価格を取るための wrapped トークン（ガス・value の円換算用）
NATIVE = {
    "mantle": "0x78c1b0c915c4faa5fffa6cabf0219da63d7f4cb8",
    "base": "0x4200000000000000000000000000000000000006",
    "optimism": "0x4200000000000000000000000000000000000006",
    "arbitrum": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
    "bsc": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c",
}

# システム取引（Mantle の L1 属性 predeploy など）
SYSTEM = {
    "0xdeaddeaddeaddeaddeaddeaddeaddeaddead0001",
    "0x0000000000000000000000000000000000000000",
}
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
MIN_NET_USD = 0.05


def _rpc(chain, method, params, timeout=25):
    r = requests.post(
        f"{RELAY}/research/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j and j["error"]:
        raise RuntimeError(str(j["error"].get("message"))[:200])
    return j.get("result")


def _prices(keys):
    if not keys:
        return {}
    r = requests.get(
        "https://coins.llama.fi/prices/current/" + ",".join(keys),
        params={"searchWidth": "4h"},
        timeout=25,
    )
    coins = (r.json() or {}).get("coins") or {}
    out = {}
    for k, v in coins.items():
        p = (v or {}).get("price")
        if p is not None:
            out[k.lower()] = float(p)
    return out


def _decimals(chain, token, cache):
    k = f"{chain}:{token}"
    if k in cache:
        v = cache[k]
        return None if v is None else int(v)
    try:
        res = _rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        d = int(res, 16)
        if d > 36:
            d = 18
    except Exception:  # noqa: BLE001
        d = None
    cache[k] = d
    return d


def _is_system(frm, to):
    return frm in SYSTEM or to in SYSTEM


def _flow(rec, sender):
    """receipt の Transfer ログから sender の token 収支と自己資金移動フラグを返す。"""
    inflow = defaultdict(int)
    outflow = defaultdict(int)
    own = False
    for log in rec.get("logs") or []:
        topics = log.get("topics") or []
        if len(topics) < 3 or (topics[0] or "").lower() != TRANSFER:
            continue
        lf = "0x" + topics[1][-40:].lower()
        lt = "0x" + topics[2][-40:].lower()
        if lf == sender and lt == sender:
            own = True
        if lf != sender and lt != sender:
            continue
        try:
            amt = int(log.get("data") or "0x0", 16)
        except Exception:  # noqa: BLE001
            continue
        tok = (log.get("address") or "").lower()
        if not tok or amt <= 0:
            continue
        if lt == sender:
            inflow[tok] += amt
        else:
            outflow[tok] += amt
    return dict(inflow), dict(outflow), own


def step(state):
    t0 = time.time()
    dec_cache = state.setdefault("decimals", {})
    counts = defaultdict(int)
    errors = 0
    chains_ok = 0
    txs_seen = 0
    raw = []

    for chain in CHAINS:
        try:
            head = int(_rpc(chain, "eth_blockNumber", []), 16)
        except Exception:  # noqa: BLE001
            errors += 1
            counts["head_fail"] += 1
            continue
        chains_ok += 1
        block_nums = [b for b in range(head - 1, head - 1 - BLOCKS_PER_CHAIN, -1) if b >= 0]
        for bn in block_nums:
            try:
                blk = _rpc(chain, "eth_getBlockByNumber", [hex(bn), True])
            except Exception:  # noqa: BLE001
                errors += 1
                counts["block_fail"] += 1
                continue
            if not blk:
                counts["block_fail"] += 1
                continue
            for tx in (blk.get("transactions") or [])[:MAX_TX]:
                txs_seen += 1
                frm = (tx.get("from") or "").lower()
                to = (tx.get("to") or "").lower()
                if _is_system(frm, to):
                    counts["system"] += 1
                    continue
                txh = tx.get("hash")
                if not txh:
                    counts["no_hash"] += 1
                    continue
                try:
                    rec = _rpc(chain, "eth_getTransactionReceipt", [txh])
                except Exception:  # noqa: BLE001
                    errors += 1
                    counts["receipt_fail"] += 1
                    continue
                if not rec:
                    counts["receipt_fail"] += 1
                    continue
                status = rec.get("status")
                if status not in ("0x1", 1):
                    counts["reverted"] += 1
                    continue
                try:
                    gas_used = int(rec.get("gasUsed") or "0x0", 16)
                    egp = int(rec.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
                except Exception:  # noqa: BLE001
                    gas_used, egp = 0, 0
                gas_native = gas_used * egp / 1e18
                try:
                    value_native = int(tx.get("value") or "0x0", 16) / 1e18
                except Exception:  # noqa: BLE001
                    value_native = 0.0
                flow_in, flow_out, own = _flow(rec, frm)
                if own:
                    counts["own_funds"] += 1
                    continue
                raw.append({
                    "chain": chain, "sender": frm, "to": to, "block": bn, "tx": txh,
                    "gas_native": gas_native, "value_native": value_native,
                    "flow_in": flow_in, "flow_out": flow_out,
                })

    # 価格をまとめて取る
    price_keys = set()
    for t in raw:
        for tok in list(t["flow_in"]) + list(t["flow_out"]):
            price_keys.add(f"{t['chain']}:{tok}")
        nat = NATIVE.get(t["chain"])
        if nat and (t["gas_native"] > 0 or t["value_native"] > 0):
            price_keys.add(f"{t['chain']}:{nat}")
    prices = {}
    keys = sorted(price_keys)
    for i in range(0, len(keys), 100):
        batch = keys[i:i + 100]
        try:
            prices.update(_prices(batch))
        except Exception:  # noqa: BLE001
            errors += 1
            counts["price_fail"] += 1

    aggs = {}
    positive = 0
    for t in raw:
        chain = t["chain"]
        nat = NATIVE.get(chain)
        nprice = prices.get(f"{chain}:{nat}".lower()) if nat else None
        inflow = 0.0
        outflow = 0.0
        unpriced = False
        for tok, amt in t["flow_in"].items():
            p = prices.get(f"{chain}:{tok}".lower())
            d = _decimals(chain, tok, dec_cache)
            if p is None or d is None:
                unpriced = True
                break
            inflow += amt / (10 ** d) * p
        if not unpriced:
            for tok, amt in t["flow_out"].items():
                p = prices.get(f"{chain}:{tok}".lower())
                d = _decimals(chain, tok, dec_cache)
                if p is None or d is None:
                    unpriced = True
                    break
                outflow += amt / (10 ** d) * p
        if nprice is None and (t["gas_native"] > 0 or t["value_native"] > 0):
            unpriced = True
        if unpriced:
            counts["unpriced"] += 1
            continue
        np0 = nprice or 0.0
        gas_usd = t["gas_native"] * np0
        outflow += t["value_native"] * np0
        both_sides = bool(t["flow_in"]) and (bool(t["flow_out"]) or t["value_native"] > 0)
        if not both_sides:
            counts["one_sided"] += 1
            continue
        net = inflow - outflow - gas_usd
        if net <= 0:
            counts["non_profit"] += 1
            continue
        if net < MIN_NET_USD:
            counts["too_small"] += 1
            continue
        positive += 1
        key = (chain, t["sender"])
        a = aggs.get(key)
        if a is None:
            a = {"chain": chain, "address": t["sender"], "count": 0, "net": 0.0,
                 "gas": 0.0, "contracts": defaultdict(int), "txs": []}
            aggs[key] = a
        a["count"] += 1
        a["net"] += net
        a["gas"] += gas_usd
        if t["to"]:
            a["contracts"][t["to"]] += 1
        if len(a["txs"]) < 3:
            a["txs"].append(t["tx"])

    earners = []
    repeat_hits = 0
    for _, a in sorted(aggs.items(), key=lambda kv: kv[1]["net"], reverse=True)[:10]:
        if a["count"] >= 2:
            repeat_hits += 1
        contract = max(a["contracts"].items(), key=lambda kv: kv[1])[0] if a["contracts"] else ""
        earners.append({
            "chain": a["chain"],
            "address": a["address"],
            "contract": contract,
            "method": "block-walk: 同じ送信者が両側フローでプラスの取引を繰り返す（純益 > 0.05 ドルのみ）",
            "count_24h": a["count"],
            "est_profit_usd_24h": round(a["net"], 6),
            "gas_usd_avg": round(a["gas"] / max(a["count"], 1), 6),
            "speed_race": "unknown",
            "evidence_tx": a["txs"],
        })

    est = round(sum(e["est_profit_usd_24h"] for e in earners), 6)
    state["decimals"] = dec_cache
    return {
        "opportunities": len(earners),
        "est_net_usd": est,
        "positive": positive,
        "errors": errors,
        "earners": earners,
        "earners_count": len(earners),
        "repeat_hits": repeat_hits,
        "counts": dict(counts),
        "chains_ok": chains_ok,
        "txs_seen": txs_seen,
        "elapsed_sec": round(time.time() - t0, 2),
    }

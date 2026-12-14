"""ds_scout_blockwalk_blocked（scout）：eth_getLogs が使えないチェーンを
eth_getBlockByNumber(..., True) で歩き、同じ送信者が繰り返し利益を出している (送信者, 契約) を探す。

利益＝receipt の ERC20 Transfer の純増（両側）を llama の実価格で評価し、実測ガスと送ったネイティブを引く。
判定役の指示（両側の取引で 1 件 0.05 ドル以上・2 回以上）で絞る。自己完結。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545/research"
CALLER = "ds_scout_blockwalk_blocked"
LLAMA = "https://coins.llama.fi/prices/current/"

# getLogs が method_not_supported・応答形式で取れないチェーン（中継の research レーンで読む）
CHAINS = ["unichain", "blast", "scroll"]
WRAPPED = {
    "unichain": "0x4200000000000000000000000000000000000006",
    "blast": "0x4300000000000000000000000000000000000004",
    "scroll": "0x5300000000000000000000000000000000000004",
}

SAMPLES = 48
STRIDE = 25
MAX_TX_PER_CHAIN = 300
MAX_RECEIPTS_PER_CHAIN = 24
MIN_NET_USD = 0.05
MIN_COUNT = 2
DEADLINE_SEC = 35
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def rpc(chain, method, params, timeout=12):
    r = requests.post(
        f"{RELAY}/{chain}",
        headers={"X-QD-Caller": CALLER, "Content-Type": "application/json"},
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j or "result" not in j:
        raise RuntimeError(str(j.get("error", "no result"))[:120])
    return j["result"]


def llama_prices(keys):
    out = {}
    for i in range(0, len(keys), 40):
        chunk = keys[i:i + 40]
        try:
            r = requests.get(
                LLAMA + ",".join(chunk),
                headers={"User-Agent": "quantdesk-scout"},
                timeout=10,
            )
            j = r.json()
        except Exception:  # noqa: BLE001
            continue
        for k, v in (j.get("coins") or {}).items():
            if isinstance(v, dict) and v.get("price") is not None:
                try:
                    out[k.lower()] = (float(v["price"]), int(v.get("decimals") or 18))
                except Exception:  # noqa: BLE001
                    continue
    return out


def parse_receipt(receipt, sender):
    """sender から見た ERC20 の純増（raw）。to なら＋、from なら−。"""
    deltas = {}
    for lg in (receipt.get("logs") or []):
        topics = lg.get("topics") or []
        if len(topics) < 3 or (topics[0] or "").lower() != TRANSFER:
            continue
        try:
            frm = "0x" + topics[1][-40:].lower()
            to = "0x" + topics[2][-40:].lower()
            raw = lg.get("data") or "0x"
            val = int(raw, 16) if raw not in ("0x", "") else 0
        except Exception:  # noqa: BLE001
            continue
        if val == 0:
            continue
        token = (lg.get("address") or "").lower()
        if not token:
            continue
        cur = deltas.get(token, 0)
        if to == sender:
            cur += val
        if frm == sender:
            cur -= val
        deltas[token] = cur
    return {k: v for k, v in deltas.items() if v != 0}


def step(state):
    deadline = time.time() + DEADLINE_SEC
    errors = 0
    chains_ok = 0
    blocks_scanned = 0
    txs_seen = 0
    pending = []
    token_keys = set()

    for chain in CHAINS:
        if time.time() > deadline:
            break
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        chains_ok += 1
        base = head - (SAMPLES - 1) * STRIDE
        pairs = {}
        txmap = {}
        for i in range(SAMPLES):
            if time.time() > deadline:
                break
            n = base + i * STRIDE
            if n < 0:
                continue
            try:
                b = rpc(chain, "eth_getBlockByNumber", [hex(n), True])
            except Exception:  # noqa: BLE001
                errors += 1
                continue
            if not b:
                continue
            blocks_scanned += 1
            for tx in (b.get("transactions") or []):
                to = (tx.get("to") or "").lower()
                frm = (tx.get("from") or "").lower()
                h = tx.get("hash")
                if not frm or not to or not h:
                    continue
                if len(txmap) >= MAX_TX_PER_CHAIN:
                    break
                txs_seen += 1
                pairs[(frm, to)] = pairs.get((frm, to), 0) + 1
                txmap[h] = (frm, to, tx.get("value") or "0x0")
        cands = []
        for h, (frm, to, val) in txmap.items():
            c = pairs.get((frm, to), 0)
            if c >= MIN_COUNT:
                cands.append((c, h, frm, to, val))
        cands.sort(key=lambda x: -x[0])
        w = WRAPPED.get(chain)
        for _c, h, frm, to, val in cands[:MAX_RECEIPTS_PER_CHAIN]:
            if time.time() > deadline:
                break
            try:
                rec = rpc(chain, "eth_getTransactionReceipt", [h])
            except Exception:  # noqa: BLE001
                errors += 1
                continue
            if not rec or rec.get("status") not in (None, "0x1"):
                continue
            deltas = parse_receipt(rec, frm)
            if not deltas:
                continue
            try:
                gas_wei = int(rec.get("gasUsed") or "0x0", 16) * int(rec.get("effectiveGasPrice") or "0x0", 16)
            except Exception:  # noqa: BLE001
                gas_wei = 0
            try:
                value_wei = int(val, 16)
            except Exception:  # noqa: BLE001
                value_wei = 0
            pending.append({"chain": chain, "sender": frm, "contract": to, "hash": h,
                            "deltas": deltas, "value_wei": value_wei, "gas_wei": gas_wei})
            for tok in deltas:
                token_keys.add(f"{chain}:{tok}")
            if w:
                token_keys.add(f"{chain}:{w.lower()}")

    prices = llama_prices(sorted(token_keys))
    agg = {}
    priced_txs = 0
    unpriced_txs = 0
    for p in pending:
        chain = p["chain"]
        w = WRAPPED.get(chain)
        nat = prices.get(f"{chain}:{w.lower()}") if w else None
        nat_price = nat[0] if nat else None
        inflow = 0.0
        outflow = 0.0
        unpriced = 0
        for tok, raw in p["deltas"].items():
            pr = prices.get(f"{chain}:{tok}")
            if not pr:
                unpriced += 1
                continue
            usd = raw / (10 ** pr[1]) * pr[0]
            if usd > 0:
                inflow += usd
            else:
                outflow += -usd
        if p["value_wei"] > 0:
            if nat_price:
                outflow += p["value_wei"] / 1e18 * nat_price
            else:
                unpriced += 1
        gas_usd = (p["gas_wei"] / 1e18 * nat_price) if nat_price else 0.0
        if unpriced > 0:
            unpriced_txs += 1
            continue
        if inflow <= 0 or outflow <= 0:
            continue
        net = inflow - outflow - gas_usd
        if net < MIN_NET_USD:
            continue
        priced_txs += 1
        key = (chain, p["sender"], p["contract"])
        a = agg.setdefault(key, {"count": 0, "net": 0.0, "gas": 0.0, "txs": []})
        a["count"] += 1
        a["net"] += net
        a["gas"] += gas_usd
        if len(a["txs"]) < 3:
            a["txs"].append(p["hash"])

    earners = []
    for (chain, sender, contract), a in agg.items():
        if a["count"] < MIN_COUNT:
            continue
        earners.append({
            "chain": chain,
            "address": sender,
            "contract": contract,
            "method": "blockwalk: receipt の ERC20 Transfer 純増（両側）−実測ガス（Swap/清算などの呼び出し）",
            "count_24h": a["count"],
            "est_profit_usd_24h": round(a["net"], 4),
            "gas_usd_avg": round(a["gas"] / a["count"], 6),
            "speed_race": "unknown",
            "evidence_tx": a["txs"],
        })
    earners.sort(key=lambda e: -e["est_profit_usd_24h"])
    earners = earners[:10]
    return {
        "errors": errors,
        "earners": earners,
        "earners_count": len(earners),
        "chains_ok": chains_ok,
        "blocks_scanned": blocks_scanned,
        "txs_seen": txs_seen,
        "receipts": len(pending),
        "priced_txs": priced_txs,
        "unpriced_txs": unpriced_txs,
        "opportunities": len(earners),
        "est_net_usd": round(sum(e["est_profit_usd_24h"] for e in earners), 4),
        "positive": sum(1 for e in earners if e["est_profit_usd_24h"] > 0),
    }

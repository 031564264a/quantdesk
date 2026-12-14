"""ds_repeat_call_polygon_afd2: polygon の稼ぎ手 0xafd2e429 の手口を paper でまねる。

根拠: notes/earners/polygon-0xafd2e429.md（本物と確認済み）。
送信者 0xafd2e429262bc62dbecd7f497a003944533383fc が呼び出し先
0x25a4b842cb200e9148ff5a11babf80488c8d8b07（selector 0xd9f0f7f5）を 24 時間に 450 回呼び、
推定 +299.9975 ドル（平均ガス 0.003754 ドル）。同じ呼び出しのログから送信者がその住所の取引を拾い、
receipt の ERC20 純増を llama の実価格・小数桁でドルに直し、実測ガスとネイティブ支払いを引いて
1 回あたりの純益を測る。取引は送らない。自己完結。
"""
import time

import requests

INTERVAL_SEC = 300
ENABLED = True
RELAY = "http://127.0.0.1:8545/paper/polygon"
CALLER = "ds_repeat_call_polygon_afd2"
CHAIN = "polygon"
EARNER = "0xafd2e429262bc62dbecd7f497a003944533383fc"
TARGET = "0x25a4b842cb200e9148ff5a11babf80488c8d8b07"
SELECTOR = "0xd9f0f7f5"
LOOKBACK = 600
MAX_TX = 40
DEADLINE_SEC = 45.0
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
NATIVE_KEYS = ("coingecko:matic-network", "coingecko:polygon-ecosystem-token",
               "polygon:0x0000000000000000000000000000000000001010")


def rpc(method, params, timeout=10):
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"].get("message", ""))[:200])
    return j.get("result")


def llama(keys):
    if not keys:
        return {}
    try:
        j = requests.get("https://coins.llama.fi/prices/current/" + ",".join(keys), timeout=20).json()
    except Exception:
        return {}
    return {k.lower(): v for k, v in (j.get("coins") or {}).items()}


def decimals_of(token, cache):
    if token in cache:
        return cache[token]
    d = 18
    try:
        res = rpc("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        if res and res != "0x":
            d = int(res, 16)
    except Exception:
        pass
    cache[token] = d
    return d


def step(state):
    t0 = time.time()
    errors = 0
    excl = state.setdefault("excluded", {})
    seen = set(state.get("seen", []))
    tok_dec = state.setdefault("token_decimals", {})
    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "reason": "no_block"}
    frm = max(0, head - LOOKBACK)
    logs = []
    try:
        logs = rpc("eth_getLogs", [{"address": TARGET, "fromBlock": hex(frm), "toBlock": hex(head)}]) or []
    except Exception:
        errors += 1
    hashes = []
    for lg in logs:
        h = (lg.get("transactionHash") or "").lower()
        if h and h not in seen and h not in hashes:
            hashes.append(h)
    receipts = []
    for h in hashes[:MAX_TX]:
        if time.time() - t0 > DEADLINE_SEC:
            break
        try:
            tx = rpc("eth_getTransactionByHash", [h])
        except Exception:
            errors += 1
            continue
        if not tx:
            continue
        if (tx.get("from") or "").lower() != EARNER:
            excl["sender_not_earner"] = excl.get("sender_not_earner", 0) + 1
            seen.add(h)
            continue
        if (tx.get("input") or "")[:10].lower() != SELECTOR:
            excl["other_selector"] = excl.get("other_selector", 0) + 1
            seen.add(h)
            continue
        try:
            rc = rpc("eth_getTransactionReceipt", [h])
        except Exception:
            errors += 1
            continue
        if not rc or int(rc.get("status", "0x0"), 16) != 1:
            excl["receipt_failed"] = excl.get("receipt_failed", 0) + 1
            seen.add(h)
            continue
        receipts.append((h, tx, rc))
        seen.add(h)
    tokens = set()
    parsed = []
    for h, tx, rc in receipts:
        d = {}
        for lg in rc.get("logs", []):
            tp = [t.lower() for t in lg.get("topics", [])]
            if len(tp) < 3 or tp[0] != TRANSFER:
                continue
            tok = (lg.get("address") or "").lower()
            src = "0x" + tp[1][-40:]
            dst = "0x" + tp[2][-40:]
            data = lg.get("data") or "0x"
            raw = int(data, 16) if data != "0x" else 0
            if src == EARNER:
                d[tok] = d.get(tok, 0) - raw
                tokens.add(tok)
            if dst == EARNER:
                d[tok] = d.get(tok, 0) + raw
                tokens.add(tok)
        parsed.append((h, tx, rc, d))
    prices = llama([CHAIN + ":" + t for t in sorted(tokens)] + list(NATIVE_KEYS))
    nat = None
    for k in NATIVE_KEYS:
        v = prices.get(k)
        if v and v.get("price") and float(v.get("confidence", 0)) >= 0.9:
            nat = float(v["price"])
            break
    controls, nets = [], []
    for h, tx, rc, d in parsed:
        if time.time() - t0 > DEADLINE_SEC + 8:
            break
        gas_usd = int(rc.get("gasUsed", "0x0"), 16) * int(rc.get("effectiveGasPrice", "0x0"), 16) / 1e18 * (nat or 0.0)
        value_usd = int(tx.get("value", "0x0"), 16) / 1e18 * (nat or 0.0)
        in_usd = out_usd = 0.0
        missing = False
        for tok, raw in d.items():
            v = prices.get(CHAIN + ":" + tok)
            if not v or not v.get("price") or float(v.get("confidence", 0)) < 0.9:
                if raw:
                    missing = True
                continue
            dec = decimals_of(tok, tok_dec)
            usd = abs(raw) / (10 ** dec) * float(v["price"])
            if raw > 0:
                in_usd += usd
            else:
                out_usd += usd
        if missing or nat is None:
            excl["unpriced"] = excl.get("unpriced", 0) + 1
            controls.append({"tx": h, "block": int(rc.get("blockNumber", "0x0"), 16),
                             "net_usd": None, "stage": "unpriced"})
            continue
        net = in_usd - out_usd - gas_usd - value_usd
        nets.append(net)
        controls.append({"tx": h, "block": int(rc.get("blockNumber", "0x0"), 16),
                         "to": TARGET, "in_usd": round(in_usd, 6), "out_usd": round(out_usd, 6),
                         "gas_usd": round(gas_usd, 6), "value_usd": round(value_usd, 6),
                         "net_usd": round(net, 6),
                         "stage": "net_positive" if net > 0 else "net_not_positive"})
    state["seen"] = list(seen)[-3000:]
    pos = [n for n in nets if n > 0]
    controls.sort(key=lambda c: (c.get("net_usd") is None, -(c.get("net_usd") or 0.0)))
    return {"opportunities": len(nets), "est_net_usd": round(sum(pos), 6), "positive": len(pos),
            "errors": errors, "chain": CHAIN, "earner": EARNER, "target": TARGET,
            "controls": controls[:6], "head": head, "range": [frm, head], "logs": len(logs),
            "txs_checked": len(receipts), "priced_txs": len(nets),
            "tokens_seen": len(tokens), "native_price_usd": nat,
            "excluded": dict(excl), "sec": round(time.time() - t0, 2)}

"""ds_scout_forensics_ethereum（runner の単位・research レーン／Ethereum 本体）:
直近ブロックの取引を標本に、送信者（tx.from）のトークン正味増減を receipt の ERC20 Transfer ログ ×
DefiLlama 実価格で測り、「同じアドレスが繰り返しプラスを出している」相手を earners として返す scout。
自己完結（他 bot・quantdesk を import しない）。読み取りのみで、署名・送金・ファイル操作はしない。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/research/ethereum"
CALLER = "ds_scout_forensics_ethereum"
HEADERS = {"Content-Type": "application/json", "X-QD-Caller": CALLER}

BLOCKS = 5          # 見るブロック数（Ethereum は約 12 秒/ブロック）
MAX_TXS = 20        # receipt を引く標本の上限
TIME_BUDGET = 45.0  # step を 60 秒以内に終えるための打ち切り
PRICE_TTL = 900
BLOCK_SEC = 12.0
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"  # ネイティブ価格の代理
SKIP_SELECTORS = ("0xa9059cbb", "0x095ea7b3")  # 素の transfer / approve は利益の出所ではない


def rpc(method, params, timeout=20):
    r = requests.post(RELAY, headers=HEADERS,
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def llama(keys):
    """coins.llama.fi から実価格と decimals をまとめて取る。"""
    out = {}
    for i in range(0, len(keys), 60):
        url = "https://coins.llama.fi/prices/current/" + ",".join(keys[i:i + 60])
        try:
            j = requests.get(url, timeout=20).json()
        except Exception:  # noqa: BLE001
            continue
        for k, v in (j.get("coins") or {}).items():
            p = v.get("price")
            if p is None:
                continue
            out[k.lower()] = {"price": float(p), "decimals": v.get("decimals")}
    return out


def get_prices(state, tokens):
    cache = state.setdefault("price_cache", {})
    now = time.time()
    res, need = {}, []
    for t in tokens:
        key = f"{CHAIN}:{t}"
        c = cache.get(key)
        if c and now - c.get("ts", 0) < PRICE_TTL:
            if c.get("price") is not None:
                res[t] = c
        else:
            need.append(key)
    if need:
        got = llama(need)
        for key, v in got.items():
            v["ts"] = now
            cache[key] = v
            res[key.split(":", 1)[1]] = v
        for key in need:
            if key not in got:
                cache[key] = {"price": None, "ts": now - PRICE_TTL + 180}
    return res


def token_decimals(state, token):
    meta = state.setdefault("token_meta", {})
    if token in meta:
        return meta[token]
    d = 18
    try:
        r = rpc("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=10)
        if r and r != "0x":
            v = int(r, 16)
            if 0 < v <= 36:
                d = v
    except Exception:  # noqa: BLE001
        pass
    meta[token] = d
    return d


def step(state):
    t0 = time.time()
    errors = 0

    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception as e:  # noqa: BLE001
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [], "latest": {"chain": CHAIN, "error": str(e)[:160]}}

    blocks = []
    for h in range(head, max(0, head - BLOCKS), -1):
        try:
            b = rpc("eth_getBlockByNumber", [hex(h), True], timeout=25)
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if b:
            blocks.append(b)
    if not blocks:
        return {"errors": max(1, errors), "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [],
                "latest": {"chain": CHAIN, "latest_block": head, "error": "no_blocks"}}

    scanned = 0
    txs = []
    for b in blocks:
        txl = b.get("transactions") or []
        scanned += len(txl)
        for tx in txl:
            to = (tx.get("to") or "").lower()
            inp = (tx.get("input") or "0x").lower()
            if not to or len(inp) < 10:
                continue
            sel = inp[:10]
            if sel in SKIP_SELECTORS:
                continue
            txs.append({"hash": tx.get("hash"), "from": (tx.get("from") or "").lower(), "to": to,
                        "sel": sel, "value": int(tx.get("value") or "0x0", 16),
                        "gas_price": int(tx.get("gasPrice") or "0x0", 16)})

    if not txs:
        return {"errors": errors, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [],
                "latest": {"chain": CHAIN, "latest_block": head, "blocks_scanned": len(blocks),
                           "scanned_txs": scanned, "sampled_txs": 0}}

    n = len(txs)
    pick = [txs[(i * n) // MAX_TXS] for i in range(MAX_TXS)] if n > MAX_TXS else txs

    rows, tokens = [], {}
    for tx in pick:
        if time.time() - t0 > TIME_BUDGET:
            break
        try:
            rc = rpc("eth_getTransactionReceipt", [tx["hash"]], timeout=20)
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not rc or (rc.get("status") or "0x1") != "0x1":
            continue
        gas_used = int(rc.get("gasUsed") or "0x0", 16)
        egp = int(rc.get("effectiveGasPrice") or hex(tx["gas_price"]), 16)
        delta = {}
        for lg in (rc.get("logs") or []):
            topics = lg.get("topics") or []
            if len(topics) != 3 or str(topics[0]).lower() != TRANSFER_TOPIC:
                continue
            data = lg.get("data") or "0x"
            if len(data) < 3:
                continue
            try:
                amt = int(data, 16)
            except Exception:  # noqa: BLE001
                continue
            if amt <= 0:
                continue
            frm = "0x" + str(topics[1])[-40:].lower()
            to = "0x" + str(topics[2])[-40:].lower()
            tok = (lg.get("address") or "").lower()
            if frm == tx["from"]:
                delta[tok] = delta.get(tok, 0) - amt
            if to == tx["from"]:
                delta[tok] = delta.get(tok, 0) + amt
        for tok in delta:
            tokens[tok] = True
        rows.append({"tx": tx, "delta": delta, "gas_wei": gas_used * egp})

    prices = get_prices(state, sorted(tokens)) if tokens else {}
    nat = get_prices(state, [WETH]).get(WETH) or {}
    native_price = nat.get("price")

    priced_txs = 0
    agg = {}
    if native_price:
        for row in rows:
            tx = row["tx"]
            gas_usd = row["gas_wei"] / 1e18 * native_price
            value_usd = tx["value"] / 1e18 * native_price
            tok_usd = 0.0
            any_priced = False
            for tok, amt in row["delta"].items():
                p = prices.get(tok)
                if not p or p.get("price") is None:
                    continue
                dec = p.get("decimals")
                dec = int(dec) if isinstance(dec, (int, float)) else token_decimals(state, tok)
                if dec <= 0 or dec > 36:
                    dec = 18
                tok_usd += amt / (10 ** dec) * float(p["price"])
                any_priced = True
            if not any_priced and tx["value"] == 0:
                continue
            net = tok_usd - value_usd - gas_usd
            priced_txs += 1
            key = (tx["from"], tx["to"])
            a = agg.setdefault(key, {"count": 0, "pos": 0, "sum": 0.0, "gas": [], "txs": [], "sels": {}})
            a["count"] += 1
            a["sum"] += net
            if net > 0:
                a["pos"] += 1
            a["gas"].append(gas_usd)
            if len(a["txs"]) < 5:
                a["txs"].append(tx["hash"])
            a["sels"][tx["sel"]] = a["sels"].get(tx["sel"], 0) + 1

    span_sec = max(BLOCK_SEC, len(blocks) * BLOCK_SEC)
    scale = 86400.0 / span_sec
    earners = []
    for (frm, to), a in agg.items():
        if a["sum"] <= 0:
            continue
        sel_top = max(a["sels"].items(), key=lambda kv: kv[1])[0]
        earners.append({
            "chain": CHAIN,
            "address": frm,
            "contract": to,
            "method": ("swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）"
                       f"−送付ネイティブ−ガス。selector {sel_top} → 呼び出し先 {to}。"
                       f"実測 {a['count']} 件・窓 {len(blocks)} ブロック（約 {int(span_sec)} 秒）の標本"),
            "count_24h": int(round(a["count"] * scale)),
            "est_profit_usd_24h": round(a["sum"] * scale, 4),
            "gas_usd_avg": round(sum(a["gas"]) / len(a["gas"]), 6) if a["gas"] else 0.0,
            "speed_race": "unknown",
            "evidence_tx": a["txs"],
            "role": "from",
            "selector": sel_top,
            "count_window": a["count"],
            "positive_window": a["pos"],
            "profit_window_usd": round(a["sum"], 4),
            "window_blocks": len(blocks),
        })
    earners.sort(key=lambda e: -e["est_profit_usd_24h"])
    earners = earners[:10]
    tokens_priced = sum(1 for t in tokens if (prices.get(t) or {}).get("price") is not None)

    latest = {
        "chain": CHAIN,
        "latest_block": head,
        "blocks_scanned": len(blocks),
        "blocks_span_sec": round(span_sec, 1),
        "avg_block_sec": BLOCK_SEC,
        "scanned_txs": scanned,
        "sampled_txs": len(rows),
        "priced_txs": priced_txs,
        "tokens_seen": len(tokens),
        "tokens_priced": tokens_priced,
        "native_price_usd": native_price,
        "scale_to_24h": round(scale, 2),
        "earners_found": len(earners),
        "window_blocks": len(blocks),
        "elapsed_sec": round(time.time() - t0, 2),
    }
    return {"errors": errors, "opportunities": len(earners),
            "est_net_usd": round(sum(e["est_profit_usd_24h"] for e in earners), 4),
            "positive": sum(1 for e in earners if e["est_profit_usd_24h"] > 0),
            "earners": earners, "latest": latest}

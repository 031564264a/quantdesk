"""ds_scout_polygon_earners（scout / Polygon）：同じ (送信者, 呼び出し先, selector) が繰り返し利益を出しているかを receipt で確かめる。

判定役の指示（notes/judge/latest.md の DeepSeek への指示5）に従う：
- 優先 selector 0x80556d63・0xef5a2992 の既存証拠取引を先に receipt で確かめる
- 観測値（receipt 実測）と 24h 外挿を分ける（observed と extrapolated を別欄に）
- 主体は (送信者, 呼び出し先, selector) の組ごとに出し、全送信者の合計を代表値にしない
- 価格が取れないトークンは unpriced として除く（過小評価側に倒す）

自己完結。research レーンだけを読み、送信・署名・ファイル操作はしない。
"""

import time

import requests

INTERVAL_SEC = 600
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "polygon"
CALLER = "ds_scout_polygon_earners"
HEADERS = {"X-QD-Caller": CALLER}

WINDOW_BLOCKS = 20
BLOCK_SEC = 2.0
DEADLINE_SEC = 45.0
MAX_RECEIPTS = 14
MAX_PRIORITY_RECEIPTS = 6
RECEIPTS_PER_SUBJECT = 2
EXTRAP_CAP = 60.0

PRIORITY_SELECTORS = ("0x80556d63", "0xef5a2992")

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WITHDRAWAL = "0x7fcf532c15f0a6db0bd6d0e038bea71d30d808c7d98cb3bf7268a95bf5081b65"
DEPOSIT = "0xe1fffcc4923d04b559f4d29a8bfc6cda04eb5b0d3c460751c2402c5c5cc9109c"

POL = "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"

# token -> (symbol, decimals, 固定価格 or None)
KNOWN = {
    "0x2791bca1f2de4661ed88a30c99a7a9449aa84174": ("USDC", 6, 1.0),
    "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359": ("USDC.n", 6, 1.0),
    "0xc2132d05d31c914a87c6611c10748aeb04b58e8f": ("USDT", 6, 1.0),
    "0x8f3cf7ad23cd3cadbd9735aff958023239c6a063": ("DAI", 18, 1.0),
    "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270": ("WPOL", 18, None),
    "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619": ("WETH", 18, None),
    "0x1bfd67037b42cf73acf2047067bd4f2c47d9bfd6": ("WBTC", 8, None),
}


def rpc(method, params, timeout=15):
    r = requests.post(f"{RELAY}/research/{CHAIN}", headers=HEADERS,
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:120])
    return j.get("result")


def price_usd(addr, prices, now):
    """dexscreener の実価格（流動性がいちばん大きいペア）。取れなければ None。"""
    hit = prices.get(addr)
    if hit and now - hit[0] < 900 and hit[1] > 0:
        return hit[1]
    try:
        j = requests.get("https://api.dexscreener.com/latest/dex/tokens/" + addr, timeout=10).json()
    except Exception:
        return None
    best, best_liq = None, -1.0
    for p in (j.get("pairs") or []):
        try:
            v = float(p.get("priceUsd") or 0)
        except (TypeError, ValueError):
            continue
        liq = float(((p.get("liquidity") or {}).get("usd") or 0))
        if v > 0 and liq > best_liq:
            best, best_liq = v, liq
    if best is None:
        return None
    prices[addr] = [now, best]
    return best


def decimals_of(addr, cache):
    if addr in KNOWN:
        return KNOWN[addr][1]
    if addr in cache:
        return cache[addr]
    try:
        res = rpc("eth_call", [{"to": addr, "data": "0x313ce567"}, "latest"], timeout=8)
        d = int(res, 16)
        if 0 <= d <= 36:
            cache[addr] = d
            return d
    except Exception:
        pass
    return None


def receipt_net(receipt, sender, pol_usd, prices, dec_cache, now):
    """送信者から見た ERC20 純増（+POL の unwrap/wrap 補正）− 実測ガス。"""
    delta = {}
    pol_raw = 0
    for lg in (receipt.get("logs") or []):
        topics = lg.get("topics") or []
        if not topics:
            continue
        t0 = (topics[0] or "").lower()
        data = lg.get("data") or "0x"
        if t0 == TRANSFER and len(topics) >= 3 and len(data) >= 66:
            try:
                val = int(data, 16)
            except ValueError:
                continue
            frm = "0x" + topics[1][-40:].lower()
            to = "0x" + topics[2][-40:].lower()
            tok = (lg.get("address") or "").lower()
            if frm == sender:
                delta[tok] = delta.get(tok, 0) - val
            if to == sender:
                delta[tok] = delta.get(tok, 0) + val
        elif t0 == WITHDRAWAL and len(topics) >= 2 and len(data) >= 66:
            if "0x" + topics[1][-40:].lower() == sender:
                try:
                    pol_raw += int(data, 16)
                except ValueError:
                    pass
        elif t0 == DEPOSIT and len(topics) >= 2 and len(data) >= 66:
            if "0x" + topics[1][-40:].lower() == sender:
                try:
                    pol_raw -= int(data, 16)
                except ValueError:
                    pass

    gross = 0.0
    unpriced = []
    tokens = []
    for tok, raw in delta.items():
        if raw == 0:
            continue
        dec = decimals_of(tok, dec_cache)
        px = KNOWN[tok][2] if (tok in KNOWN and KNOWN[tok][2] is not None) else price_usd(tok, prices, now)
        if dec is None or px is None:
            unpriced.append(tok)
            continue
        usd = raw / (10 ** dec) * px
        gross += usd
        tokens.append({"token": tok, "usd": round(usd, 6)})
    if pol_raw:
        if pol_usd is None:
            unpriced.append("POL")
        else:
            gross += pol_raw / 1e18 * pol_usd
            tokens.append({"token": "POL", "usd": round(pol_raw / 1e18 * pol_usd, 6)})

    try:
        gas_used = int(receipt.get("gasUsed") or "0x0", 16)
        egp = receipt.get("effectiveGasPrice")
        if egp is None:
            egp = rpc("eth_gasPrice", [], timeout=10)
        gas_wei = gas_used * int(egp, 16)
    except Exception:
        return {"priced": False, "net_usd": None, "gas_usd": None, "unpriced_tokens": unpriced, "tokens": tokens}

    if pol_usd is None:
        return {"priced": False, "net_usd": None, "gas_usd": None, "unpriced_tokens": unpriced + ["gas(POL)"], "tokens": tokens}
    gas_usd = gas_wei / 1e18 * pol_usd
    ok = (not unpriced)
    return {
        "priced": ok,
        "net_usd": round(gross - gas_usd, 6) if ok else None,
        "gross_usd": round(gross, 6),
        "gas_usd": round(gas_usd, 8),
        "unpriced_tokens": unpriced,
        "tokens": tokens,
    }



def step(state):
    now = int(time.time())
    t_start = time.time()
    prices = state.setdefault("prices", {})
    dec_cache = state.setdefault("decimals", {})
    errors = 0

    try:
        pol_usd = price_usd(POL, prices, now)
        head = int(rpc("eth_blockNumber", [], timeout=15), 16)
    except Exception:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [], "priority_checked": [], "note": "head または POL 価格が取れない"}

    start = max(1, head - WINDOW_BLOCKS + 1)
    subjects = {}
    blocks_ok = 0
    blocks_fail = 0
    txs_seen = 0
    for n in range(start, head + 1):
        if time.time() - t_start > 25:
            break
        try:
            b = rpc("eth_getBlockByNumber", [hex(n), True], timeout=20)
        except Exception:
            blocks_fail += 1
            errors += 1
            continue
        if not b:
            blocks_fail += 1
            errors += 1
            continue
        blocks_ok += 1
        for tx in (b.get("transactions") or []):
            txs_seen += 1
            to = (tx.get("to") or "").lower()
            frm = (tx.get("from") or "").lower()
            if not to or frm.startswith("0x0000000000000000"):
                continue
            inp = tx.get("input") or "0x"
            sel = inp[:10].lower() if len(inp) >= 10 else "0x"
            key = frm + "|" + to + "|" + sel
            s = subjects.get(key)
            if s is None:
                s = {"from": frm, "to": to, "selector": sel, "txs": [], "count": 0, "blocks": []}
                subjects[key] = s
            s["count"] += 1
            if len(s["txs"]) < RECEIPTS_PER_SUBJECT:
                s["txs"].append(tx.get("hash"))
            if len(s["blocks"]) < 5:
                s["blocks"].append(n)

    prio = [s for s in subjects.values() if s["selector"] in PRIORITY_SELECTORS]
    prio.sort(key=lambda s: -s["count"])
    rest = [s for s in subjects.values() if s["selector"] not in PRIORITY_SELECTORS and s["count"] >= 2]
    rest.sort(key=lambda s: -s["count"])

    chosen = []
    budget = MAX_RECEIPTS
    prio_budget = MAX_PRIORITY_RECEIPTS
    for s in prio:
        if prio_budget <= 0 or budget <= 0:
            break
        chosen.append(s)
        prio_budget -= min(len(s["txs"]), RECEIPTS_PER_SUBJECT)
        budget -= min(len(s["txs"]), RECEIPTS_PER_SUBJECT)
    for s in rest:
        if budget <= 0 or len(chosen) >= 10:
            break
        chosen.append(s)
        budget -= min(len(s["txs"]), RECEIPTS_PER_SUBJECT)

    window_sec = max(1.0, blocks_ok * BLOCK_SEC)
    factor = min(EXTRAP_CAP, 86400.0 / window_sec)

    earners = []
    priority_checked = []
    seen_receipts = 0
    positive_txs = 0
    priced_txs = 0
    observed_total = 0.0
    unpriced_txs = 0

    for s in chosen:
        nets = []
        gases = []
        unpriced = []
        used_tx = []
        for txh in s["txs"]:
            if not txh or seen_receipts >= MAX_RECEIPTS or time.time() - t_start > DEADLINE_SEC:
                break
            seen_receipts += 1
            try:
                rc = rpc("eth_getTransactionReceipt", [txh], timeout=15)
            except Exception:
                errors += 1
                continue
            if not rc:
                errors += 1
                continue
            r = receipt_net(rc, s["from"], pol_usd, prices, dec_cache, now)
            if r["gas_usd"] is not None:
                gases.append(r["gas_usd"])
            if r["priced"] and r["net_usd"] is not None:
                nets.append(r["net_usd"])
                priced_txs += 1
                observed_total += r["net_usd"]
                if r["net_usd"] > 0:
                    positive_txs += 1
            else:
                unpriced_txs += 1
                unpriced.extend(r.get("unpriced_tokens") or [])
            used_tx.append(txh)
        if not used_tx:
            continue
        obs_sum = round(sum(nets), 6) if nets else None
        obs_mean = (sum(nets) / len(nets)) if nets else None
        est24 = None
        if obs_mean is not None:
            est24 = round(obs_mean * s["count"] * factor, 4)
        entry = {
            "chain": CHAIN,
            "address": s["from"],
            "contract": s["to"],
            "method": "selector " + s["selector"] + "（同一 (送信者, 呼び出し先, selector) の繰り返し。利益＝receipt の ERC20 純増×実価格−実測ガス）",
            "count_24h": int(round(s["count"] * factor)),
            "est_profit_usd_24h": est24 if est24 is not None else 0.0,
            "gas_usd_avg": round(sum(gases) / len(gases), 8) if gases else None,
            "speed_race": "unknown",
            "evidence_tx": used_tx,
            "observed": {
                "txs_evaluated": len(used_tx),
                "txs_priced": len(nets),
                "net_usd_sum": obs_sum,
                "net_usd_per_tx_mean": round(obs_mean, 6) if obs_mean is not None else None,
                "extrapolated": obs_mean is not None,
                "window_sec": round(window_sec, 1),
                "factor": round(factor, 2),
            },
            "unpriced_tokens": sorted(set(unpriced))[:6],
        }
        earners.append(entry)
        if s["selector"] in PRIORITY_SELECTORS:
            priority_checked.append({"selector": s["selector"], "from": s["from"], "to": s["to"],
                                     "count_observed": s["count"], "evidence_tx": used_tx,
                                     "net_usd_sum_observed": obs_sum, "priced_txs": len(nets)})

    earners.sort(key=lambda e: (e["observed"]["net_usd_sum"] or -1e18), reverse=True)

    return {
        "opportunities": len(earners),
        "est_net_usd": round(observed_total, 6),
        "positive": positive_txs,
        "errors": errors,
        "earners": earners[:10],
        "priority_checked": priority_checked,
        "scan": {
            "chain": CHAIN,
            "head": head,
            "blocks_planned": WINDOW_BLOCKS,
            "blocks_ok": blocks_ok,
            "blocks_fail": blocks_fail,
            "txs_seen": txs_seen,
            "subjects_total": len(subjects),
            "subjects_priority": len(prio),
            "subjects_repeated": len(rest),
            "subjects_evaluated": len(earners),
            "receipts": seen_receipts,
            "window_sec": round(window_sec, 1),
            "extrap_factor": round(factor, 2),
            "pol_usd": pol_usd,
        },
        "observed_vs_extrapolated": {
            "observed_net_usd_sum": round(observed_total, 6),
            "extrapolated_net_usd_sum": round(sum(e["est_profit_usd_24h"] for e in earners), 4),
            "note": "est_net_usd は実測（receipt）の合計。est_profit_usd_24h は観測窓からの外挿で、混ぜないこと。",
        },
        "unpriced_txs": unpriced_txs,
        "priced_txs": priced_txs,
        "note": "観測値と 24h 外挿を別欄に分離。優先 selector 0x80556d63・0xef5a2992 を先に receipt で確認。価格不明トークンは unpriced として除く（過小評価側）。内部送金・unwrap の一部は見えないため過小。",
    }

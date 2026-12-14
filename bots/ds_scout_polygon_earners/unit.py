"""ds_scout_polygon_earners（scout・Polygon）: 本物と確認済みの稼ぎ手 0xafd2e429…（呼び出し先
0x25a4b8…・selector 0xd9f0f7f5）の手口を関数別に集計する。receipt の試行・成功・失敗、価格評価、
除外理由を段階ごとに数え、既知の証拠取引は固定対照として自然発生の機会から除く。自己完結。
"""
import time

import requests

try:
    from Crypto.Hash import keccak as _keccak

    _k = _keccak.new(digest_bits=256)
    _k.update(b"Transfer(address,address,uint256)")
    TRANSFER = "0x" + _k.hexdigest()
except Exception:  # noqa: BLE001
    TRANSFER = "0xddf252ad1be2c89b69f2d4f6b0c2b3e5f5f0b0a5b4b0e4b8e7d5d7c4e5b0f6e3d8"

INTERVAL_SEC = 600
ENABLED = True

RELAY = "http://127.0.0.1:8545"
LANE = "research"
CHAIN = "polygon"
NAME = "ds_scout_polygon_earners"
HEADERS = {"X-QD-Caller": NAME}

POOL = "0x25a4b842cb200e9148ff5a11babf80488c8d8b07"
SEL_KNOWN = "0xd9f0f7f5"
KNOWN_EARNER = "0xafd2e429262bc62dbecd7f497a003944533383fc"
UNRESOLVED = ["0x80556d63", "0xef5a2992"]
CONTROL_TXS = [
    "0x4f95755d02548ae03cd5cb26e2116a3f6a848a3759ffe90beb79daf071ae1719",
    "0x970750fa382e7c4a8090053f495b03880f9e9b2530b0dff7ed976b28b2c6e606",
    "0xa845ccca50e11e545dd4a224ab46029061e1dca247751324bdd5ae39f331f1ba",
]
MAX_RECEIPTS = 25


def rpc(method, params, timeout=25):
    r = requests.post(f"{RELAY}/{LANE}/{CHAIN}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=HEADERS, timeout=timeout)
    j = r.json()
    if not isinstance(j, dict) or "result" not in j:
        raise RuntimeError(str(j)[:180])
    return j["result"]


def llama_prices(ids):
    """coins.llama.fi の実価格。confidence 0.9 未満は呼び出し側で捨てる。"""
    out = {}
    ids = list(dict.fromkeys([i for i in ids if i]))
    for i in range(0, len(ids), 40):
        try:
            j = requests.get("https://coins.llama.fi/prices/current/" + ",".join(ids[i:i + 40]),
                             timeout=20).json()
        except Exception:  # noqa: BLE001
            continue
        for k, v in (j.get("coins") or {}).items():
            try:
                out[k] = (float(v.get("price") or 0.0), float(v.get("confidence") or 0.0))
            except Exception:  # noqa: BLE001
                continue
    return out


def decimals_of(token, cache):
    t = token.lower()
    if t in cache:
        return cache[t]
    d = None
    try:
        res = rpc("eth_call", [{"to": t, "data": "0x313ce567"}, "latest"], timeout=15)
        if res and res != "0x":
            v = int(res, 16)
            d = v if 0 <= v <= 36 else None
    except Exception:  # noqa: BLE001
        d = None
    cache[t] = d
    return d


def hexint(v):
    try:
        return int(v, 16) if isinstance(v, str) else int(v or 0)
    except Exception:  # noqa: BLE001
        return 0


def eval_one(h, pol_price, cache):
    """1取引を tx→receipt→Transfer→価格→ガスの各段階で評価し、段階ごとの成否と理由を返す。"""
    res = {"tx": h, "ok": False, "reason": None}
    try:
        tx = rpc("eth_getTransactionByHash", [h])
    except Exception as e:  # noqa: BLE001
        res["reason"] = "tx_fetch_fail"
        res["error"] = str(e)[:120]
        return res
    if not tx:
        res["reason"] = "tx_missing"
        return res
    frm = (tx.get("from") or "").lower()
    to = (tx.get("to") or "").lower()
    sel = ((tx.get("input") or "0x")[:10]).lower()
    res.update({"from": frm, "to": to, "selector": sel})
    if frm != KNOWN_EARNER and to != POOL:
        res["reason"] = "not_target"
        return res
    try:
        rc = rpc("eth_getTransactionReceipt", [h])
    except Exception as e:  # noqa: BLE001
        res["reason"] = "receipt_fetch_fail"
        res["error"] = str(e)[:120]
        return res
    if not rc:
        res["reason"] = "receipt_missing"
        return res
    res["ok"] = True
    res["status"] = hexint(rc.get("status"))
    net, ntrans = {}, 0
    for lg in rc.get("logs") or []:
        if lg.get("removed"):
            continue
        topics = lg.get("topics") or []
        if len(topics) != 3 or (topics[0] or "").lower() != TRANSFER:
            continue
        try:
            val = int(lg.get("data") or "0x0", 16)
        except Exception:  # noqa: BLE001
            continue
        tok = (lg.get("address") or "").lower()
        t_from = "0x" + (topics[1] or "")[-40:].lower()
        t_to = "0x" + (topics[2] or "")[-40:].lower()
        if t_to == frm:
            net[tok] = net.get(tok, 0) + val
            ntrans += 1
        elif t_from == frm:
            net[tok] = net.get(tok, 0) - val
            ntrans += 1
    res["transfers"] = ntrans
    pos = {k: v for k, v in net.items() if v > 0}
    neg = {k: v for k, v in net.items() if v < 0}
    if not pos or not neg:
        res["reason"] = "one_sided" if pos else ("only_out" if neg else "no_transfer")
        return res
    pr = llama_prices(["polygon:" + t for t in net])
    usd, unpriced, unit_usd = 0.0, [], {}
    for tok, amt in net.items():
        p = pr.get("polygon:" + tok)
        d = decimals_of(tok, cache)
        if not p or p[1] < 0.9 or d is None:
            unpriced.append(tok)
            continue
        v = (amt / (10 ** d)) * p[0]
        unit_usd[tok] = v
        usd += v
    if len(unpriced) == len(net):
        res["reason"] = "unpriced"
        res["unpriced"] = unpriced[:4]
        return res
    for tok in pos:
        if unit_usd.get(tok, 0.0) > 2000.0:
            res["reason"] = "too_large"
            return res
    gas_used = hexint(rc.get("gasUsed"))
    gas_price = hexint(rc.get("effectiveGasPrice") or tx.get("gasPrice"))
    if pol_price is None:
        res["reason"] = "gas_unpriced"
        res["usd"] = usd
        return res
    gas_usd = gas_used * gas_price / 1e18 * pol_price
    res.update({"usd": usd, "gas_usd": gas_usd, "unpriced": unpriced[:4],
                "net_usd": usd - gas_usd})
    return res


def step(state):
    t0 = time.time()
    errors = 0
    cum = state.setdefault("cum", {
        "runs": 0, "candidate_txs": 0, "receipts_tried": 0, "receipts_ok": 0,
        "receipts_fail": 0, "priced_txs": 0, "positive_txs": 0, "net_usd": 0.0,
        "earners_listed": 0,
    })
    cum["runs"] += 1
    cache = state.setdefault("decimals", {})
    seen = set(state.get("seen_txs") or [])

    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception as e:  # noqa: BLE001
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "note": "head fetch failed", "error": str(e)[:200]}

    pol_price = None
    try:
        p = llama_prices(["coingecko:matic-network"]).get("coingecko:matic-network")
        if p and p[1] >= 0.5:
            pol_price = p[0]
    except Exception:  # noqa: BLE001
        errors += 1

    logs, span, last_err = None, 0, ""
    for sp in (300, 120, 60, 30):
        if head - sp < 0:
            continue
        try:
            logs = rpc("eth_getLogs", [{"address": POOL, "fromBlock": hex(head - sp),
                                        "toBlock": hex(head)}])
            span = sp
            break
        except Exception as e:  # noqa: BLE001
            last_err = str(e)[:160]
            errors += 1
    if logs is None:
        logs = []

    window_sec = None
    try:
        hb = rpc("eth_getBlockByNumber", [hex(head), False])
        fb = rpc("eth_getBlockByNumber", [hex(head - span), False])
        window_sec = float(hexint(hb["timestamp"]) - hexint(fb["timestamp"]))
    except Exception:  # noqa: BLE001
        window_sec = None
    if not window_sec or window_sec <= 0:
        window_sec = max(1.0, span * 2.1)
    factor = min(86400.0 / max(window_sec, 1.0), 200.0)

    hashes = []
    for lg in logs:
        h = (lg.get("transactionHash") or "").lower()
        if h and h not in hashes:
            hashes.append(h)
    new_hashes = [h for h in hashes if h not in seen]
    if len(new_hashes) > MAX_RECEIPTS:
        new_hashes = new_hashes[-MAX_RECEIPTS:]

    # 固定対照（既知の証拠取引）。自然発生の機会には数えない。
    control = []
    for h in CONTROL_TXS:
        r = eval_one(h, pol_price, cache)
        control.append({
            "tx": h,
            "from_is_earner": r.get("from") == KNOWN_EARNER,
            "to_is_pool": r.get("to") == POOL,
            "selector_is_known": r.get("selector") == SEL_KNOWN,
            "receipt_ok": bool(r.get("ok")),
            "transfers": r.get("transfers"),
            "usd": r.get("usd"),
            "net_usd": r.get("net_usd"),
            "reason": r.get("reason"),
        })

    reasons, sel_counter, agg, rows = {}, {}, {}, []
    tried = ok = priced = positive = 0
    net_total = 0.0
    for h in new_hashes:
        r = eval_one(h, pol_price, cache)
        tried += 1
        if r.get("ok"):
            ok += 1
        if r.get("reason"):
            reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
        if len(rows) < 12:
            rows.append({k: r.get(k) for k in ("tx", "from", "to", "selector", "ok",
                                               "reason", "transfers", "net_usd")})
        seen.add(h)
        nu = r.get("net_usd")
        if nu is None:
            continue
        priced += 1
        net_total += nu
        if nu > 0:
            positive += 1
        sel = r.get("selector") or "0x"
        sel_counter[sel] = sel_counter.get(sel, 0) + 1
        key = (r.get("from") or "", r.get("to") or "", sel)
        a = agg.setdefault(key, {"count": 0, "net": 0.0, "gas": 0.0, "ev": []})
        a["count"] += 1
        a["net"] += nu
        a["gas"] += r.get("gas_usd") or 0.0
        a["ev"].append((nu, h))

    earners = []
    for (frm, to, sel), a in agg.items():
        ev = [h for _, h in sorted(a["ev"], key=lambda x: -abs(x[0]))[:3]]
        earners.append({
            "chain": CHAIN,
            "address": frm,
            "contract": to,
            "method": f"selector {sel}（呼び出し先 {to}）",
            "count_24h": int(round(a["count"] * factor)),
            "est_profit_usd_24h": round(a["net"] * factor, 4),
            "gas_usd_avg": round(a["gas"] / max(a["count"], 1), 6),
            "speed_race": "unknown",
            "evidence_tx": ev,
        })
    earners.sort(key=lambda x: -x["est_profit_usd_24h"])
    earners = earners[:10]

    state["seen_txs"] = list(seen)[-2000:]
    state["last_block"] = head
    cum["candidate_txs"] += len(new_hashes)
    cum["receipts_tried"] += tried
    cum["receipts_ok"] += ok
    cum["receipts_fail"] += tried - ok
    cum["priced_txs"] += priced
    cum["positive_txs"] += positive
    cum["net_usd"] = round(cum["net_usd"] + net_total, 6)
    cum["earners_listed"] += len(earners)

    latest = {
        "head": head, "span": span, "window_sec": round(window_sec, 1),
        "factor_24h": round(factor, 2), "extrapolated": True,
        "logs": len(logs), "candidate_txs": len(hashes), "new_txs": len(new_hashes),
        "receipts_tried": tried, "receipts_ok": ok, "receipts_fail": tried - ok,
        "priced_txs": priced, "positive_txs": positive,
        "excluded": reasons, "per_selector": sel_counter,
        "pol_usd": pol_price, "unresolved_selectors": {s: "完全なアドレスと証拠取引が未確認" for s in UNRESOLVED},
        "control": control, "rows": rows,
        "getlogs_error": last_err if not logs else None,
        "sec": round(time.time() - t0, 2),
    }
    if pol_price is None:
        errors += 1
    return {
        "opportunities": priced,
        "est_net_usd": round(net_total, 6),
        "positive": positive,
        "errors": errors,
        "earners": earners,
        "cum": cum,
        "latest": latest,
    }

"""ds_scout_polygon_earners（scout・Polygon、research レーン・読み取りのみ）。

判定役の指示（notes/judge/latest.md「DeepSeek への指示」5、2026-12-14 16:00）:
- 観測は続ける。ただし数字は「観測窓で実際に評価できた取引の和」だけにし、24h への外挿を混ぜない。
- 優先候補 Polygon 0x80556d63… / 0xef5a2992… の既存証拠取引を Transfer ログから引き直して先に確かめる
  （u_scout_tx_earners と同じ取引で損益の差を説明するため）。
- 価格は dexscreener の Polygon ペア、ガスは receipt の gasUsed×effectiveGasPrice の実測。取れないものは未評価。
自己完結（他 bot・quantdesk を import しない）。送信・署名はしない。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_polygon_earners"
LANE = "research"
CHAIN = "polygon"

BLOCKS = 12
MAX_GROUPS = 10
RECEIPT_BUDGET = 18
PX_BUDGET = 18
TIME_BUDGET = 45.0
LOG_RANGE = 900
PRIORITY_PREFIX = ("0x80556d63", "0xef5a2992")
POL = "0x0000000000000000000000000000000000001010"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
PLAIN = {"0x", "0xa9059cbb", "0x095ea7b3", "0x23b872dd"}


def _post(method, params, timeout=25):
    r = requests.post(
        f"{RELAY}/{LANE}/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if not isinstance(j, dict) or "result" not in j:
        raise RuntimeError(str(j)[:160])
    return j["result"]


def _price(state, token, budget=None):
    """dexscreener の Polygon ペアから実価格（USD）。取れなければ None（推測しない）。"""
    cache = state.setdefault("px", {})
    hit = cache.get(token)
    if isinstance(hit, list) and len(hit) == 2 and time.time() - hit[1] < 1800:
        return hit[0]
    if budget is not None and budget.get("px", 0) <= 0:
        return None
    if budget is not None:
        budget["px"] = budget.get("px", 0) - 1
    price = None
    try:
        r = requests.get(
            f"https://api.dexscreener.com/latest/dex/tokens/{token}",
            timeout=15,
            headers={"User-Agent": "quantdesk-paper"},
        )
        j = r.json()
        best = None
        for p in (j.get("pairs") or []):
            if (p.get("chainId") or "").lower() != CHAIN:
                continue
            try:
                pr = float(p.get("priceUsd") or 0)
                liq = float((p.get("liquidity") or {}).get("usd") or 0)
            except (TypeError, ValueError):
                continue
            if pr <= 0:
                continue
            if best is None or liq > best[0]:
                best = (liq, pr)
        if best:
            price = best[1]
    except Exception:  # noqa: BLE001
        price = None
    cache[token] = [price, time.time()]
    return price


def _decimals(state, token):
    cache = state.setdefault("dec", {})
    if token in cache:
        return cache[token]
    d = 18
    try:
        res = _post("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        if isinstance(res, str) and res not in ("0x", ""):
            v = int(res, 16)
            if 0 < v <= 36:
                d = v
    except Exception:  # noqa: BLE001
        d = 18
    cache[token] = d
    return d


def _net(state, subject, receipt, tx, budget):
    s = (subject or "").lower()
    flows = {}
    for lg in (receipt.get("logs") or []):
        tp = lg.get("topics") or []
        if len(tp) != 3 or (tp[0] or "").lower() != TRANSFER:
            continue
        frm = ("0x" + tp[1][-40:]).lower()
        to = ("0x" + tp[2][-40:]).lower()
        try:
            v = int(lg.get("data") or "0x0", 16)
        except (TypeError, ValueError):
            continue
        if v == 0:
            continue
        tok = (lg.get("address") or "").lower()
        if frm == s:
            flows[tok] = flows.get(tok, 0) - v
        if to == s:
            flows[tok] = flows.get(tok, 0) + v
    flows = {k: v for k, v in flows.items() if v != 0}
    if not flows:
        return {"priced": False, "reason": "no_visible_delta"}
    delta = 0.0
    unpriced = []
    for tok, v in flows.items():
        px = _price(state, tok, budget)
        if px is None:
            unpriced.append(tok)
            continue
        delta += (v / float(10 ** _decimals(state, tok))) * px
    if unpriced:
        return {"priced": False, "reason": "unpriced_tokens", "tokens": sorted(unpriced)[:5]}
    native = _price(state, POL, budget)
    if native is None:
        return {"priced": False, "reason": "native_price_missing"}
    try:
        units = int(receipt.get("gasUsed") or "0x0", 16)
    except (TypeError, ValueError):
        units = 0
    try:
        gas_px = int(receipt.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
    except (TypeError, ValueError):
        gas_px = 0
    gas_usd = units * gas_px / 1e18 * native
    try:
        sent = int(tx.get("value") or "0x0", 16) / 1e18 * native
    except (TypeError, ValueError):
        sent = 0.0
    return {
        "priced": True,
        "delta_usd": delta,
        "gas_usd": gas_usd,
        "sent_usd": sent,
        "net_usd": delta - gas_usd - sent,
    }


def _eval_tx(state, h, subject, budget, tx=None):
    if budget.get("receipts", 0) <= 0:
        return {"priced": False, "reason": "no_budget"}
    budget["receipts"] -= 1
    try:
        rc = _post("eth_getTransactionReceipt", [h])
    except Exception:  # noqa: BLE001
        return {"priced": False, "reason": "receipt_fail"}
    if not isinstance(rc, dict) or not isinstance(rc.get("logs"), list):
        return {"priced": False, "reason": "receipt_fail"}
    status = rc.get("status")
    if status not in (None, "0x1"):
        return {"priced": False, "reason": "reverted"}
    if tx is None:
        try:
            tx = _post("eth_getTransactionByHash", [h])
        except Exception:  # noqa: BLE001
            tx = {}
    if not isinstance(tx, dict):
        tx = {}
    return _net(state, subject, rc, tx, budget)


def step(state):
    t0 = time.time()
    errors = 0
    scan = {"blocks_planned": BLOCKS, "blocks_ok": 0, "blocks_fail": 0, "blocks_skipped": 0,
            "txs_seen": 0, "groups": 0, "groups_repeated": 0}
    budget = {"receipts": RECEIPT_BUDGET, "px": PX_BUDGET}
    reasons = {"priced": 0, "no_visible_delta": 0, "unpriced_tokens": 0,
               "native_price_missing": 0, "receipt_fail": 0, "no_budget": 0, "reverted": 0}

    try:
        head = int(_post("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "earners": [], "scan": scan,
                "note": "eth_blockNumber 失敗（中継 research/polygon）"}

    txs = []
    for n in range(head - BLOCKS + 1, head + 1):
        if time.time() - t0 > TIME_BUDGET * 0.45:
            scan["blocks_skipped"] += 1
            continue
        try:
            blk = _post("eth_getBlockByNumber", [hex(n), True])
        except Exception:  # noqa: BLE001
            errors += 1
            scan["blocks_fail"] += 1
            continue
        scan["blocks_ok"] += 1
        for tx in (blk.get("transactions") or []):
            frm = (tx.get("from") or "").lower()
            to = (tx.get("to") or "").lower()
            sel = (tx.get("input") or "0x")[:10].lower()
            if not frm or not to or sel in PLAIN:
                continue
            scan["txs_seen"] += 1
            txs.append({"hash": tx.get("hash"), "from": frm, "to": to, "sel": sel,
                        "value": tx.get("value") or "0x0", "block": n})

    groups = {}
    for t in txs:
        groups.setdefault((t["from"], t["to"], t["sel"]), []).append(t)
    scan["groups"] = len(groups)
    cand = [(k, v) for k, v in groups.items() if len(v) >= 2]
    cand.sort(key=lambda kv: -len(kv[1]))
    cand = cand[:MAX_GROUPS]
    scan["groups_repeated"] = len(cand)

    eval_txs = 0
    priced = 0
    positive = 0
    total_net = 0.0
    results = []

    def _tally(res):
        nonlocal eval_txs, priced, positive, total_net
        eval_txs += 1
        gas = float(res.get("gas_usd") or 0.0)
        if res.get("priced"):
            priced += 1
            reasons["priced"] = reasons.get("priced", 0) + 1
            net = float(res.get("net_usd") or 0.0)
            total_net += net
            if net > 0:
                positive += 1
            return True, net, gas
        key = res.get("reason") or "receipt_fail"
        reasons[key] = reasons.get(key, 0) + 1
        return False, 0.0, 0.0

    for (frm, to, sel), lst in cand:
        if time.time() - t0 > TIME_BUDGET:
            break
        ev = []
        for t in lst[:2]:
            ok, net, gas = _tally(_eval_tx(state, t["hash"], frm, budget, t))
            if ok:
                ev.append({"tx": t["hash"], "net_usd": round(net, 6), "gas_usd": round(gas, 6)})
        if ev:
            results.append({"address": frm, "contract": to, "sel": sel, "prio": False,
                            "count": len(lst), "ev": ev,
                            "sum": sum(e["net_usd"] for e in ev),
                            "gas_avg": sum(e["gas_usd"] for e in ev) / len(ev)})

    known = state.setdefault("priority_addr", {})
    pri_out = {}
    for pref in PRIORITY_PREFIX:
        addr = known.get(pref)
        if not addr:
            for t in txs:
                if t["from"].startswith(pref):
                    addr = t["from"]
                    break
                if t["to"].startswith(pref):
                    addr = t["to"]
                    break
            if addr:
                known[pref] = addr
        info = {"addr": addr, "logs": 0, "txs": [], "priced": 0, "nets": []}
        logs = []
        if addr and time.time() - t0 < TIME_BUDGET * 0.8:
            try:
                pad = "0x" + "0" * 24 + addr[2:]
                logs = _post("eth_getLogs", [{"fromBlock": hex(max(0, head - LOG_RANGE + 1)),
                                              "toBlock": hex(head),
                                              "topics": [TRANSFER, pad]}]) or []
                info["logs"] = len(logs)
            except Exception:  # noqa: BLE001
                errors += 1
                info["error"] = "getLogs"
                logs = []
        seen = []
        for lg in logs:
            h = lg.get("transactionHash")
            if h and h not in seen:
                seen.append(h)
        ev = []
        for h in seen[:3]:
            if time.time() - t0 > TIME_BUDGET:
                break
            ok, net, gas = _tally(_eval_tx(state, h, addr, budget))
            info["txs"].append(h)
            if ok:
                info["priced"] += 1
                info["nets"].append(round(net, 6))
                ev.append({"tx": h, "net_usd": round(net, 6), "gas_usd": round(gas, 6)})
        if ev:
            results.append({"address": addr, "contract": addr, "sel": "-", "prio": True,
                            "count": len(seen), "ev": ev,
                            "sum": sum(e["net_usd"] for e in ev),
                            "gas_avg": sum(e["gas_usd"] for e in ev) / len(ev)})
        pri_out[pref] = info

    results.sort(key=lambda r: -r["sum"])
    earners = []
    for r in results[:10]:
        method = ("優先候補の再検証（Transfer ログ topics[1]=主体、900ブロック）"
                  if r["prio"] else
                  f"selector {r['sel']}（直近{BLOCKS}ブロックの流し見、{r['count']}回）")
        earners.append({
            "chain": CHAIN,
            "address": r["address"],
            "contract": r["contract"],
            "method": method,
            "count_24h": r["count"],
            "est_profit_usd_24h": round(r["sum"], 6),
            "gas_usd_avg": round(r["gas_avg"], 6),
            "speed_race": "unknown",
            "evidence_tx": [e["tx"] for e in r["ev"]][:3],
            "observed_blocks": BLOCKS,
            "extrapolated": False,
        })

    cum = state.setdefault("cum", {})
    prev = {"runs": cum.get("runs", 0), "eval_txs": cum.get("eval_txs", 0),
            "priced_txs": cum.get("priced_txs", 0), "positive_txs": cum.get("positive_txs", 0),
            "est_net_usd": cum.get("est_net_usd", 0.0),
            "priority_priced": cum.get("priority_priced", 0)}
    cum["runs"] = prev["runs"] + 1
    cum["eval_txs"] = prev["eval_txs"] + eval_txs
    cum["priced_txs"] = prev["priced_txs"] + priced
    cum["positive_txs"] = prev["positive_txs"] + positive
    cum["est_net_usd"] = round(prev["est_net_usd"] + total_net, 6)
    cum["priority_priced"] = prev["priority_priced"] + sum(v["priced"] for v in pri_out.values())
    cum["prev"] = prev
    cum["now"] = {"runs": cum["runs"], "eval_txs": cum["eval_txs"],
                  "priced_txs": cum["priced_txs"], "positive_txs": cum["positive_txs"],
                  "est_net_usd": cum["est_net_usd"], "priority_priced": cum["priority_priced"]}

    return {
        "opportunities": eval_txs,
        "est_net_usd": round(total_net, 6),
        "positive": positive,
        "errors": errors,
        "earners": earners,
        "scan": scan,
        "priority": {k: {"addr": v["addr"], "logs": v["logs"], "priced": v["priced"],
                         "nets": v["nets"][:5], "error": v.get("error")}
                     for k, v in pri_out.items()},
        "priced_txs": priced,
        "unpriced_txs": reasons.get("unpriced_tokens", 0),
        "no_visible_delta": reasons.get("no_visible_delta", 0),
        "reasons": reasons,
        "px_calls_left": budget.get("px", 0),
        "receipts_left": budget.get("receipts", 0),
        "cum": cum,
        "latest": {"head": head, "window": [head - BLOCKS + 1, head],
                   "extrapolated": False},
    }

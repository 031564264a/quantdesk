"""ds_scout_earners_avalanche（scout）：Avalanche の直近ブロックを research レーンで流し見し、
同じ (送信者, 呼び出し先, selector) を繰り返す主体の receipt を読んで、
「ERC20 の純増（本人宛の入金 − 本人からの出金）× dexscreener の実価格 − 実測ガス代」で
24 時間あたりの推定利益を出し、earners として返す。自己完結（他の bot を import しない）。

2026-12-14 の修正：state に残っている古い cum に無いキー（subjects_repeated 等）で
KeyError になり、毎回の観測結果が捨てられていた（runner line 286）。cum のキーを
setdefault で埋めてから使う。
"""
import time

import requests

INTERVAL_SEC = 600
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "avalanche"
CALLER = "ds_scout_earners_avalanche"
HEAD = {"X-QD-Caller": CALLER, "Content-Type": "application/json"}
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
PLAIN = {"0x", "0xa9059cbb", "0x095ea7b3", "0x23b872dd", "0xf242432a", "0xa22cb465"}
WAVAX = "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7"
BLOCK_SEC = 2.0
BLOCKS = 25
MAX_RECEIPTS = 15
MAX_SUBJECTS = 8
MAX_PRICE = 12
MAX_DEC = 8
DEADLINE = 45.0


def rpc(method, params, timeout=20):
    r = requests.post(f"{RELAY}/research/{CHAIN}", headers=HEAD,
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      timeout=timeout)
    j = r.json()
    if not isinstance(j, dict) or "error" in j:
        raise RuntimeError(str(j)[:200])
    return j.get("result")


def fetch_price(token, budget, state):
    """dexscreener の実価格（流動性がいちばん大きいペアの priceUsd）。1 時間キャッシュ。"""
    cache = state.setdefault("px", {})
    now = time.time()
    hit = cache.get(token)
    if hit and now - hit[1] < 3600:
        return hit[0]
    if budget["px"] <= 0:
        return hit[0] if hit else None
    budget["px"] -= 1
    try:
        r = requests.get("https://api.dexscreener.com/latest/dex/tokens/" + token, timeout=15)
        pairs = (r.json() or {}).get("pairs") or []
    except Exception:  # noqa: BLE001
        return hit[0] if hit else None
    best_liq, best_px = -1.0, None
    for p in pairs:
        try:
            liq = float(((p.get("liquidity") or {}).get("usd")) or 0.0)
            px = float(p.get("priceUsd") or 0.0)
        except Exception:  # noqa: BLE001
            continue
        if px <= 0:
            continue
        if liq > best_liq:
            best_liq, best_px = liq, px
    if best_px is None:
        return hit[0] if hit else None
    cache[token] = [best_px, now]
    return best_px


def token_decimals(token, budget, state):
    dec = state.setdefault("dec", {})
    if token in dec:
        return dec[token]
    if budget["dec"] <= 0:
        return None
    budget["dec"] -= 1
    try:
        res = rpc("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=12)
        d = int(res, 16)
    except Exception:  # noqa: BLE001
        return None
    if 0 <= d <= 36:
        dec[token] = d
        return d
    return None


def erc20_delta(receipt, who):
    """receipt の中の ERC20 Transfer から、who の純増（+入金 / −出金）をトークンごとに出す。"""
    out = {}
    w = (who or "").lower().replace("0x", "")
    if len(w) != 40:
        return out
    for lg in receipt.get("logs") or []:
        topics = lg.get("topics") or []
        if len(topics) < 3:
            continue
        if (topics[0] or "").lower() != TRANSFER:
            continue
        try:
            amt = int(lg.get("data") or "0x0", 16)
        except Exception:  # noqa: BLE001
            continue
        if amt == 0:
            continue
        tok = (lg.get("address") or "").lower()
        f = (topics[1] or "")[-40:].lower()
        t = (topics[2] or "")[-40:].lower()
        if f == w:
            out[tok] = out.get(tok, 0) - amt
        if t == w:
            out[tok] = out.get(tok, 0) + amt
    return out


def value_usd(delta, budget, state):
    total, unpriced = 0.0, 0
    for tok, amt in delta.items():
        if amt == 0:
            continue
        d = token_decimals(tok, budget, state)
        p = fetch_price(tok, budget, state)
        if d is None or p is None:
            unpriced += 1
            continue
        total += (amt / float(10 ** d)) * p
    return total, unpriced


def gas_usd(receipt, avax_px):
    try:
        g = int(receipt.get("gasUsed") or "0x0", 16)
        p = int(receipt.get("effectiveGasPrice") or receipt.get("gasPrice") or "0x0", 16)
    except Exception:  # noqa: BLE001
        return 0.0
    return (g * p / 1e18) * (avax_px or 0.0)


def step(state):
    t0 = time.time()
    errors = 0
    cum = state.setdefault("cum", {})
    # ← ここが修正点：旧 state に無いキーで KeyError('subjects_repeated') になっていた
    for k in ("runs", "blocks_ok", "blocks_fail", "txs_seen", "subjects_total", "subjects_repeated",
              "receipts_ok", "receipts_fail", "priced_txs", "est_net_usd", "positive_txs",
              "earners_listed"):
        cum.setdefault(k, 0)

    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception as exc:  # noqa: BLE001
        state["last_error"] = "head fetch failed: " + str(exc)[:160]
        cum["runs"] += 1
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "earners": [], "note": "head fetch failed"}

    budget = {"px": MAX_PRICE, "dec": MAX_DEC}
    avax_px = fetch_price(WAVAX, budget, state) or 0.0

    subjects = {}
    blocks_ok = blocks_fail = txs_seen = 0
    for n in range(max(0, head - BLOCKS + 1), head + 1):
        if time.time() - t0 > DEADLINE:
            break
        try:
            b = rpc("eth_getBlockByNumber", [hex(n), True], timeout=20)
        except Exception:  # noqa: BLE001
            blocks_fail += 1
            errors += 1
            continue
        if not b:
            blocks_fail += 1
            continue
        blocks_ok += 1
        for tx in b.get("transactions") or []:
            if not isinstance(tx, dict):
                continue
            txs_seen += 1
            data = tx.get("input") or tx.get("data") or "0x"
            sel = data[:10] if isinstance(data, str) else "0x"
            if sel in PLAIN or len(sel) < 10:
                continue
            frm = (tx.get("from") or "").lower()
            to = (tx.get("to") or "").lower()
            h = tx.get("hash")
            if not h:
                continue
            key = (frm, to, sel)
            e = subjects.get(key)
            if e is None:
                subjects[key] = {"from": frm, "to": to, "sel": sel, "n": 1, "txs": [h]}
            else:
                e["n"] += 1
                if len(e["txs"]) < 3:
                    e["txs"].append(h)

    obs_sec = max(1.0, blocks_ok * BLOCK_SEC)
    factor = min(60.0, 86400.0 / obs_sec)
    repeated = [v for v in subjects.values() if v["n"] >= 2]
    repeated.sort(key=lambda v: -v["n"])

    receipts_budget = MAX_RECEIPTS
    rows = []
    for s in repeated[:MAX_SUBJECTS]:
        if time.time() - t0 > DEADLINE:
            break
        net_sum = gas_sum = 0.0
        priced = 0
        for h in s["txs"]:
            if receipts_budget <= 0:
                break
            receipts_budget -= 1
            try:
                rc = rpc("eth_getTransactionReceipt", [h], timeout=15)
            except Exception:  # noqa: BLE001
                cum["receipts_fail"] += 1
                errors += 1
                continue
            if not rc:
                cum["receipts_fail"] += 1
                continue
            cum["receipts_ok"] += 1
            if (rc.get("status") or "0x1") != "0x1":
                continue
            g = gas_usd(rc, avax_px)
            delta = erc20_delta(rc, s["from"])
            rev, unpriced = value_usd(delta, budget, state)
            if unpriced and rev == 0.0:
                continue
            net_sum += rev - g
            gas_sum += g
            priced += 1
        if priced == 0:
            continue
        cum["priced_txs"] += priced
        net_avg = net_sum / priced
        gas_avg = gas_sum / priced
        rows.append({
            "chain": CHAIN,
            "address": s["from"],
            "contract": s["to"],
            "method": "selector " + s["sel"],
            "count_24h": int(round(s["n"] * factor)),
            "est_profit_usd_24h": round(net_avg * s["n"] * factor, 6),
            "gas_usd_avg": round(gas_avg, 6),
            "speed_race": "unknown",
            "evidence_tx": list(s["txs"]),
            "_net": net_sum,
        })

    rows.sort(key=lambda r: -r["est_profit_usd_24h"])
    earners = [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows[:10]]
    pos = sum(1 for r in rows if r["_net"] > 0)
    est_sum = sum(r["_net"] for r in rows)

    cum["runs"] += 1
    cum["blocks_ok"] += blocks_ok
    cum["blocks_fail"] += blocks_fail
    cum["txs_seen"] += txs_seen
    cum["subjects_total"] += len(subjects)
    cum["subjects_repeated"] += len(repeated)
    cum["earners_listed"] += len(earners)
    cum["est_net_usd"] = round(cum["est_net_usd"] + est_sum, 6)
    cum["positive_txs"] += pos
    state.pop("last_error", None)

    return {
        "opportunities": len(repeated),
        "est_net_usd": round(est_sum, 6),
        "positive": pos,
        "errors": errors,
        "earners": earners,
        "latest": {
            "head": head,
            "from_block": max(0, head - BLOCKS + 1),
            "blocks_ok": blocks_ok,
            "blocks_fail": blocks_fail,
            "txs_seen": txs_seen,
            "subjects_total": len(subjects),
            "subjects_repeated": len(repeated),
            "receipts_priced": len(rows),
            "avax_usd": round(avax_px, 4),
            "obs_sec": round(obs_sec, 1),
            "factor_24h": round(factor, 2),
            "sec": round(time.time() - t0, 1),
            "cum": dict(cum),
            "note": "24h は観測窓からの外挿（factor 上限 60 倍、実数と分離）。価格が取れないトークンだけの取引は除外。",
        },
    }

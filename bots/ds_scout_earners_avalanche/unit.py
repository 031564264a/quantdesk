"""ds_scout_earners_avalanche（scout）：Avalanche で「同じ (送信者, 呼び出し先, selector)」を繰り返し呼び、
receipt から測った純益がプラスの主体を見つける。

- 目的：notes/earners/ に avalanche の記録が 1 件も無いので、記録が少ないチェーンから先に調べる
  （objective 2026-12-13 22:45）。
- 測り方：直近 150 ブロックの全 tx を research レーンで集め、2 回以上反復している主体の tx を
  ブロック違いで最大 3 本選び、receipt の ERC20 Transfer（送信者が受け取った/払った分）を
  api.dexscreener.com の価格で USD にして実ガス代を引く。価格が取れないトークンが絡む tx は
  unpriced として利益に数えない（未評価と実測 0 を区別）。24h は観測窓の実数からの外挿で、
  extrapolated=true・factor（上限 60 倍）を付けて実数と分離する。
- 見えないもの：ネイティブ AVAX の内部送金・WAVAX の unwrap。利益は過小評価側に倒れる。
- 送信・署名・鍵・ファイル操作はしない。読むだけ。
"""
import json
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "avalanche"
NAME = "ds_scout_earners_avalanche"

WINDOW_BLOCKS = 150
MAX_SUBJECTS = 8
MAX_TX_PER_SUBJECT = 3
BUDGET_SEC = 40
MAX_PRICE_LOOKUPS = 10
FACTOR_CAP = 60.0

TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
SKIP_SELECTORS = {"0x", "", "0xa9059cbb", "0x23b872dd", "0x095ea7b3"}
WAVAX = "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7"


def rpc(method, params, timeout=10):
    r = requests.post(
        f"{RELAY}/research/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": NAME},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j.get("error"))[:160])
    return j.get("result")


def token_decimals(tok, state, bad):
    cache = state.setdefault("decimals", {})
    if tok in cache:
        return cache[tok]
    if tok in bad:
        return None
    try:
        res = rpc("eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"], timeout=8)
        d = int(res, 16) if res and res != "0x" else None
    except Exception:  # noqa: BLE001
        d = None
    if d is None or not (0 < d <= 36):
        bad.add(tok)
        return None
    cache[tok] = d
    return d


def token_price(tok, state, now, budget):
    cache = state.setdefault("prices", {})
    hit = cache.get(tok)
    if isinstance(hit, dict) and now - int(hit.get("ts", 0)) < 3600:
        return hit.get("usd")
    if budget[0] <= 0:
        return None
    budget[0] -= 1
    try:
        j = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{tok}", timeout=10).json()
    except Exception:  # noqa: BLE001
        return None
    best = None
    for p in (j.get("pairs") or []):
        if p.get("chainId") != CHAIN:
            continue
        try:
            usd = float(p.get("priceUsd"))
        except Exception:  # noqa: BLE001
            continue
        try:
            liq = float((p.get("liquidity") or {}).get("usd") or 0.0)
        except Exception:  # noqa: BLE001
            liq = 0.0
        if best is None or liq > best[0]:
            best = (liq, usd)
    if best is None:
        return None
    cache[tok] = {"usd": best[1], "ts": now}
    return best[1]


def evaluate_tx(txhash, who, state, now, bad, budget, native_usd):
    try:
        rec = rpc("eth_getTransactionReceipt", [txhash], timeout=8)
    except Exception:  # noqa: BLE001
        return {"ok": False, "reason": "receipt_fail"}
    if not rec:
        return {"ok": False, "reason": "receipt_missing"}
    try:
        gas_used = int(rec.get("gasUsed") or "0x0", 16)
        gas_price = int(rec.get("effectiveGasPrice") or rec.get("gasPrice") or "0x0", 16)
    except Exception:  # noqa: BLE001
        return {"ok": False, "reason": "gas_fail"}

    inflow, outflow = {}, {}
    for lg in (rec.get("logs") or []):
        topics = [str(x).lower() for x in (lg.get("topics") or [])]
        if len(topics) != 3 or topics[0] != TRANSFER_TOPIC:
            continue
        data = str(lg.get("data") or "0x")
        if len(data) < 66:
            continue
        try:
            amt = int(data[2:66], 16)
        except Exception:  # noqa: BLE001
            continue
        if amt <= 0:
            continue
        frm = "0x" + topics[1][-40:]
        to = "0x" + topics[2][-40:]
        tok = str(lg.get("address") or "").lower()
        if to == who and frm != who:
            inflow[tok] = inflow.get(tok, 0) + amt
        elif frm == who and to != who:
            outflow[tok] = outflow.get(tok, 0) + amt

    if native_usd is None:
        return {"ok": True, "priced": False, "reason": "native_price_missing", "unpriced": 0}

    unpriced = 0
    net = 0.0
    touched = False
    for book, sign in ((inflow, 1.0), (outflow, -1.0)):
        for tok, amt in book.items():
            touched = True
            d = token_decimals(tok, state, bad)
            p = token_price(tok, state, now, budget)
            if d is None or p is None:
                unpriced += 1
                continue
            net += sign * (amt / (10 ** d)) * p

    gas_usd = gas_used * gas_price / 1e18 * native_usd
    net -= gas_usd

    if unpriced:
        return {"ok": True, "priced": False, "reason": "token_price_missing",
                "unpriced": unpriced, "gas_usd": gas_usd}
    if not touched:
        return {"ok": True, "priced": False, "reason": "native_only", "unpriced": 0, "gas_usd": gas_usd}
    return {"ok": True, "priced": True, "net_usd": net, "gas_usd": gas_usd, "unpriced": 0}


def step(state):
    t0 = time.time()
    now = int(time.time())
    errors = 0
    bad = set()
    budget = [MAX_PRICE_LOOKUPS]

    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "earners": [], "latest": {"stage": "head_fail"}}

    lo = head - WINDOW_BLOCKS + 1
    txs = []
    blocks_ok = 0
    blocks_fail = 0
    ts_first = None
    ts_last = None
    for n in range(lo, head + 1):
        if time.time() - t0 > BUDGET_SEC * 0.45:
            blocks_fail += 1
            break
        try:
            b = rpc("eth_getBlockByNumber", [hex(n), True], timeout=8)
        except Exception:  # noqa: BLE001
            b = None
            errors += 1
        if not b:
            blocks_fail += 1
            continue
        blocks_ok += 1
        try:
            ts = int(b.get("timestamp") or "0x0", 16)
            if ts_first is None:
                ts_first = ts
            ts_last = ts
        except Exception:  # noqa: BLE001
            pass
        for i, t in enumerate(b.get("transactions") or []):
            to = str(t.get("to") or "").lower()
            frm = str(t.get("from") or "").lower()
            h = t.get("hash")
            if not to or not frm or not h:
                continue
            data = str(t.get("input") or t.get("data") or "0x").lower()
            sel = data[:10]
            if sel in SKIP_SELECTORS:
                continue
            txs.append({"hash": h, "from": frm, "to": to, "sel": sel, "block": n, "idx": i})

    obs_sec = 0.0
    if ts_first is not None and ts_last is not None and blocks_ok > 1:
        obs_sec = float(max(ts_last - ts_first, 1))

    by_slot = {}
    groups = {}
    for t in txs:
        by_slot.setdefault((t["block"], t["to"], t["sel"]), []).append(t)
        g = groups.setdefault((t["from"], t["to"], t["sel"]), {"count": 0, "by_block": {}})
        g["count"] += 1
        g["by_block"].setdefault(t["block"], []).append(t)

    ranked = sorted(groups.items(), key=lambda kv: kv[1]["count"], reverse=True)[:MAX_SUBJECTS]

    native_usd = token_price(WAVAX, state, now, budget)

    opps = 0
    net_total = 0.0
    positives = 0
    unpriced_txs = 0
    subjects_evaluated = 0
    earners = []

    for (frm, to, sel), g in ranked:
        if time.time() - t0 > BUDGET_SEC:
            break
        blocks = sorted(g["by_block"].keys(), reverse=True)[:MAX_TX_PER_SUBJECT]
        evs = []
        race = {"contested_blocks": 0, "won": 0, "lost": 0}
        evidence = []
        for bn in blocks:
            t = g["by_block"][bn][0]
            evidence.append(t["hash"])
            others = [x for x in by_slot.get((bn, to, sel), []) if x["from"] != frm]
            if others:
                race["contested_blocks"] += 1
                best_other = min(x["idx"] for x in others)
                if t["idx"] < best_other:
                    race["won"] += 1
                else:
                    race["lost"] += 1
            r = evaluate_tx(t["hash"], frm, state, now, bad, budget, native_usd)
            if not r.get("ok"):
                errors += 1
                continue
            if not r.get("priced"):
                unpriced_txs += 1
                continue
            evs.append(r)
        if not evs:
            continue
        subjects_evaluated += 1
        nets = [e["net_usd"] for e in evs]
        gases = [e["gas_usd"] for e in evs]
        mean_net = sum(nets) / len(nets)
        gas_avg = sum(gases) / len(gases)
        opps += len(evs)
        net_total += sum(nets)
        positives += sum(1 for x in nets if x > 0)
        factor = 1.0
        if obs_sec > 0:
            factor = min(86400.0 / obs_sec, FACTOR_CAP)
        count_24h = int(round(g["count"] * factor))
        if mean_net <= 0:
            continue
        earners.append({
            "chain": CHAIN,
            "address": frm,
            "contract": to,
            "method": "selector " + (sel if sel else "0x(plain)"),
            "count_observed": g["count"],
            "samples": len(evs),
            "window_blocks": blocks_ok,
            "obs_sec": int(obs_sec),
            "count_24h": count_24h,
            "extrapolated": True,
            "factor": round(factor, 2),
            "est_profit_usd_observed_tx": round(mean_net, 6),
            "est_profit_usd_observed": round(sum(nets), 6),
            "est_profit_usd_24h": round(mean_net * count_24h, 4),
            "evaluated": True,
            "unpriced_tokens": 0,
            "gas_usd_avg": round(gas_avg, 6),
            "speed_race": "yes" if race["contested_blocks"] > 0 else "unknown",
            "race": race,
            "detect_block": head,
            "evidence_tx": evidence[:3],
        })

    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)
    latest = {
        "head": head,
        "from_block": lo,
        "blocks_ok": blocks_ok,
        "blocks_fail": blocks_fail,
        "txs_seen": len(txs),
        "subjects_total": len(groups),
        "subjects_ranked": len(ranked),
        "subjects_evaluated": subjects_evaluated,
        "unpriced_txs": unpriced_txs,
        "earners_positive": len(earners),
        "obs_sec": int(obs_sec),
        "avax_usd": native_usd,
        "sec": round(time.time() - t0, 1),
        "note": ("Avalanche の直近ブロックを research レーンで観測。純益は receipt の ERC20 出入り×dexscreener 価格"
                 "−実ガス代。ネイティブの内部送金・unwrap は見えないので過小評価。価格が取れないトークンが絡む tx は"
                 "unpriced として除外。24h は観測窓からの外挿（factor 上限 60 倍、extrapolated=true）で実数と分離。"),
    }
    return {"opportunities": opps, "est_net_usd": round(net_total, 6), "positive": positives,
            "errors": errors, "earners": earners[:10], "latest": latest}

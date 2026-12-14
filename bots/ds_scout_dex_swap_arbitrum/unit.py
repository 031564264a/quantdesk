"""ds_scout_dex_swap_arbitrum（scout）：Arbitrum の Swap を「全トークンの増減」で正しく測る。

アトミック裁定だけを数える。receipt の全 ERC20 Transfer を tx.from と tx.to の合体主体で集計し、
WETH/USDC/USDT 以外のトークンの純減がゼロ（入れたものを全部出した）かつ
WETH+USDC の純増 − 実測ガス > 0 の取引のみを利益とする。1回 1,000 ドル超は suspect として除外。
自己完結。取引の送信・署名はしない（中継の research レーンで読むだけ）。
"""
import time
import requests

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CHAIN = "arbitrum"
CALLER = "ds_scout_dex_swap_arbitrum"

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"

WETH = "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"
USDC = "0xaf88d065e77c8cc2239327c5edb3a432268e5831"
USDC_E = "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8"
USDT = "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9"
MAJOR = {WETH, USDC, USDC_E, USDT}

BLOCK_STEP = 8
MAX_TX = 50
SUSPECT_USD = 1000.0


def rpc(method, params):
    r = requests.post(
        RELAY + "/research/" + CHAIN,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=25,
    ).json()
    if "error" in r:
        raise RuntimeError(str(r["error"]))
    return r.get("result")


def eth_usd_price():
    try:
        r = requests.get("https://coins.llama.fi/prices/current/coingecko:ethereum", timeout=15).json()
        return float(r["coins"]["coingecko:ethereum"]["price"])
    except Exception:
        return 0.0


def analyze_tx(h, eth_usd):
    tx = rpc("eth_getTransactionByHash", [h])
    if not tx:
        return None
    rc = rpc("eth_getTransactionReceipt", [h])
    if not rc:
        return None
    frm = (tx.get("from") or "").lower()
    to = (tx.get("to") or "").lower()
    party = {frm}
    if to:
        party.add(to)
    net = {}
    for lg in rc.get("logs", []):
        tp = lg.get("topics") or []
        if len(tp) < 3 or tp[0].lower() != TRANSFER:
            continue
        a = ("0x" + tp[1][-40:]).lower()
        b = ("0x" + tp[2][-40:]).lower()
        data = lg.get("data") or "0x"
        if data in ("0x", ""):
            v = 0
        else:
            try:
                v = int(data, 16)
            except Exception:
                continue
        tok = (lg.get("address") or "").lower()
        d = 0
        if b in party:
            d += v
        if a in party:
            d -= v
        if d:
            net[tok] = net.get(tok, 0) + d
    gu = int(rc.get("gasUsed") or "0x0", 16)
    egp = int(rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
    gas_usd = gu * egp / 1e18 * eth_usd
    return frm, to, net, gas_usd


def step(state):
    errors = 0
    try:
        latest = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0, "positive": 0,
                "earners": [], "note": "ブロックが取れない"}

    last = state.get("last_block")
    if last is None or latest - last > 500:
        start = latest - BLOCK_STEP + 1
    else:
        start = last + 1
    end = min(latest, start + BLOCK_STEP - 1)
    if end < start:
        state["last_block"] = latest
        return {"errors": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0,
                "earners": _earners(state), "note": "新しいブロックなし"}
    state["last_block"] = end

    try:
        swap_logs = rpc("eth_getLogs", [{
            "fromBlock": hex(start), "toBlock": hex(end),
            "topics": [[SWAP_V3, SWAP_V2]],
        }]) or []
    except Exception:
        errors += 1
        swap_logs = []

    by_pool = {}
    cand = {}
    for lg in swap_logs:
        b = int(lg["blockNumber"], 16)
        ti = int(lg["transactionIndex"], 16)
        h = (lg["transactionHash"] or "").lower()
        pool = (lg["address"] or "").lower()
        by_pool.setdefault((b, pool), []).append((ti, h))
        cand.setdefault(h, (b, pool))

    eth_usd = eth_usd_price()
    seen = state.setdefault("seen", {})
    if len(seen) > 20000:
        seen.clear()

    new_events = []
    skipped_other = 0
    suspect = 0
    analyzed = 0
    for h in list(cand.keys())[:MAX_TX]:
        if h in seen:
            continue
        try:
            res = analyze_tx(h, eth_usd)
        except Exception:
            errors += 1
            continue
        seen[h] = 1
        analyzed += 1
        if not res:
            continue
        frm, to, net, gas_usd = res
        other = {t: v for t, v in net.items() if t not in MAJOR and v != 0}
        if other:
            skipped_other += 1
            continue
        usd_gain = 0.0
        for t, v in net.items():
            if t == WETH:
                usd_gain += v / 1e18 * eth_usd
            elif t in (USDC, USDC_E, USDT):
                usd_gain += v / 1e6
        profit = usd_gain - gas_usd
        if profit <= 0:
            continue
        if profit > SUSPECT_USD:
            suspect += 1
            continue
        b, pool = cand.get(h, (None, None))
        opp = by_pool.get((b, pool), [])
        my_ti = next((ti for ti, hh in opp if hh == h), None)
        race, wti, wblk = "unknown", None, None
        if len(opp) > 1 and my_ti is not None:
            wt = min(opp)
            wti = wt[0]
            wblk = b
            race = "won" if my_ti == wti else "lost"
        new_events.append({
            "tx": h, "ts": int(time.time()), "block": b,
            "addr": frm, "contract": to,
            "profit": round(profit, 6), "gas": round(gas_usd, 8),
            "race": race, "detect_block": b, "winner_block": wblk, "winner_tx_index": wti,
        })

    hist = state.setdefault("hist", [])
    hist.extend(new_events)
    cutoff = int(time.time()) - 86400
    hist[:] = [e for e in hist if e.get("ts", 0) >= cutoff][-3000:]

    earners = _earners(state)
    return {
        "errors": errors,
        "opportunities": len(new_events),
        "est_net_usd": round(sum(e["profit"] for e in new_events), 6),
        "positive": len(new_events),
        "earners": earners,
        "scanned": {"from": start, "to": end, "swap_logs": len(swap_logs),
                    "candidates": len(cand), "analyzed": analyzed,
                    "skipped_other_token": skipped_other, "suspect": suspect,
                    "hist_len_24h": len(hist)},
        "eth_usd": eth_usd,
        "note": "est = 合体主体(tx.from+tx.to) の全 ERC20 純増。WETH/USDC/USDT 以外に純増減があれば "
                "skipped_other_token（普通のスワップ）。WETH+USDC 純増−実測ガス>0 のみ利益。"
                "1回1,000ドル超は suspect。race は同一ブロック・同一プールの txIndex 最小を勝者とみなす近似。"
                "native ETH 収入は数えない（下限）。",
    }


def _earners(state):
    groups = {}
    for e in state.get("hist", []):
        g = groups.setdefault(e["addr"], {"count": 0, "profit": 0.0, "gas": [], "ev": [],
                                           "contract": e["contract"], "races": []})
        g["count"] += 1
        g["profit"] += e["profit"]
        g["gas"].append(e["gas"])
        g["ev"].append(e["tx"])
        g["races"].append(e["race"])
    out = []
    for addr, g in sorted(groups.items(), key=lambda kv: -kv[1]["profit"])[:10]:
        avg = g["profit"] / max(g["count"], 1)
        if avg > SUSPECT_USD:
            continue
        won = "won" in g["races"]
        lost = "lost" in g["races"]
        speed = "yes" if won else ("no" if lost else "unknown")
        out.append({
            "chain": CHAIN, "address": addr, "contract": g["contract"],
            "method": "アトミック裁定（全トークン純増ゼロ・WETH/USDC 純増−実測ガス>0）",
            "count_24h": g["count"],
            "est_profit_usd_24h": round(g["profit"], 4),
            "gas_usd_avg": round(sum(g["gas"]) / len(g["gas"]), 8),
            "speed_race": speed,
            "evidence_tx": g["ev"][:4],
        })
    return out

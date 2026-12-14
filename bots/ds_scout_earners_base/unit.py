"""ds_scout_earners_base: Base の稼ぎ手 scout（research レーンの読み取り専用）。

判定役の指示（polygon-0xafd2e429 の dataset 待ち）を守りつつ、本物の稼ぎ手がまだ 0 の
base を専用に調べる。同じ送信者×呼び出し先×selector を繰り返し呼ぶ主体を集め、receipt
の ERC20 出入り×dexscreener 実価格 − 実測ガス（gasUsed×effectiveGasPrice×ETH 価格）で
1 tx あたりの純益を推定し、24h 外挿して上位 10 件を返す。自身で手法は発明しない。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545/research/base"
CHAIN = "base"
CALLER = "ds_scout_earners_base"
BLOCK_SEC = 2.0
BLOCKS_TO_SCAN = 15
MAX_SUBJECTS = 6
MAX_RECEIPTS_PER_SUBJECT = 4
MAX_FACTOR = 60.0
STEP_BUDGET_SEC = 50.0
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WETH = "0x4200000000000000000000000000000000000006"

_price = {}
_dec = {}


def _rpc(method, params):
    r = requests.post(RELAY,
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      timeout=20, headers={"X-QD-Caller": CALLER})
    j = r.json()
    err = j.get("error")
    if err:
        msg = err.get("message") if isinstance(err, dict) else str(err)
        raise RuntimeError(msg)
    return j.get("result")


def _price_usd(token):
    token = (token or "").lower()
    if not token:
        return None
    if token in _price:
        return _price[token]
    pairs = []
    try:
        resp = requests.get("https://api.dexscreener.com/latest/dex/tokens/" + token,
                            timeout=10, headers={"X-QD-Caller": CALLER})
        pairs = (resp.json() or {}).get("pairs") or []
    except Exception:
        pairs = []
    best_liq, best_px = -1.0, None
    for p in pairs:
        try:
            liq = float((p.get("liquidity") or {}).get("usd") or 0.0)
        except Exception:
            liq = 0.0
        try:
            px = float(p.get("priceUsd") or 0.0)
        except Exception:
            px = 0.0
        if px <= 0:
            continue
        if liq > best_liq:
            best_liq, best_px = liq, px
    _price[token] = best_px
    return best_px


def _decimals(token):
    token = (token or "").lower()
    if token in _dec:
        return _dec[token]
    d = 18
    try:
        res = _rpc("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        if res and res != "0x":
            v = int(res, 16)
            if 0 <= v <= 36:
                d = v
    except Exception:
        pass
    _dec[token] = d
    return d


def _net_tokens(receipt, who):
    who = (who or "").lower()
    net = {}
    for log in receipt.get("logs") or []:
        try:
            topics = log.get("topics") or []
            if len(topics) < 3:
                continue
            if (topics[0] or "").lower() != TRANSFER_TOPIC:
                continue
            tok = (log.get("address") or "").lower()
            frm = "0x" + (topics[1] or "")[-40:].lower()
            to = "0x" + (topics[2] or "")[-40:].lower()
            data = log.get("data") or "0x"
            if not data or data == "0x":
                continue
            amt = int(data, 16)
        except Exception:
            continue
        if to == who:
            net[tok] = net.get(tok, 0) + amt
        if frm == who:
            net[tok] = net.get(tok, 0) - amt
    return net


def _gas_usd(receipt, eth_price):
    try:
        gu = int(receipt.get("gasUsed", "0x0"), 16)
        gp = int(receipt.get("effectiveGasPrice", "0x0"), 16)
        if gp == 0:
            gp = int(receipt.get("gasPrice", "0x0") or "0x0", 16)
        return (gu * gp / 1e18) * eth_price
    except Exception:
        return 0.0


def step(state):
    t0 = time.time()
    errors = 0
    try:
        head = int(_rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [], "latest": {"note": "head_failed"}}

    tip = max(0, head - 2)
    start = max(0, tip - BLOCKS_TO_SCAN + 1)
    blocks_ok = 0
    txs_seen = 0
    subjects = {}
    for bn in range(start, tip + 1):
        if time.time() - t0 > STEP_BUDGET_SEC * 0.5:
            break
        try:
            blk = _rpc("eth_getBlockByNumber", [hex(bn), True])
        except Exception:
            errors += 1
            continue
        if not blk:
            continue
        blocks_ok += 1
        for tx in blk.get("transactions") or []:
            if not isinstance(tx, dict):
                continue
            txs_seen += 1
            frm = (tx.get("from") or "").lower()
            to = (tx.get("to") or "").lower()
            inp = tx.get("input") or "0x"
            if not to or len(inp) < 10:
                continue
            sel = inp[:10]
            key = (frm, to, sel)
            s = subjects.get(key)
            if s is None:
                s = {"count": 0, "txs": [], "from": frm, "to": to, "sel": sel}
                subjects[key] = s
            s["count"] += 1
            if len(s["txs"]) < MAX_RECEIPTS_PER_SUBJECT:
                s["txs"].append(tx.get("hash"))

    repeated = [s for s in subjects.values() if s["count"] >= 2]
    repeated.sort(key=lambda x: x["count"], reverse=True)
    repeated = repeated[:MAX_SUBJECTS]

    eth_price = _price_usd(WETH) or 0.0

    earners = []
    opp = 0
    pos = 0
    net_sum_total = 0.0
    for subj in repeated:
        if time.time() - t0 > STEP_BUDGET_SEC:
            break
        subj_net = 0.0
        subj_gas = 0.0
        priced = 0
        for txh in subj["txs"]:
            if time.time() - t0 > STEP_BUDGET_SEC:
                break
            try:
                rec = _rpc("eth_getTransactionReceipt", [txh])
                if not rec:
                    continue
                if int(rec.get("status", "0x1"), 16) != 1:
                    continue
            except Exception:
                continue
            net = _net_tokens(rec, subj["from"])
            usd = 0.0
            for tok, amt in net.items():
                px = _price_usd(tok)
                if px is None or px <= 0:
                    continue
                usd += (amt / (10 ** _decimals(tok))) * px
            g = _gas_usd(rec, eth_price)
            net_usd = usd - g
            subj_net += net_usd
            subj_gas += g
            priced += 1
            opp += 1
            net_sum_total += net_usd
            if net_usd > 0:
                pos += 1
        if priced == 0:
            continue
        avg = subj_net / priced
        factor = min((86400.0 / BLOCK_SEC) / max(blocks_ok, 1), MAX_FACTOR)
        count_24h = int(round(subj["count"] * factor))
        est = avg * count_24h
        earners.append({
            "chain": CHAIN,
            "address": subj["from"],
            "contract": subj["to"],
            "method": "selector %s x%d" % (subj["sel"], subj["count"]),
            "count_24h": count_24h,
            "est_profit_usd_24h": round(est, 4),
            "gas_usd_avg": round(subj_gas / priced, 6),
            "speed_race": "unknown",
            "evidence_tx": subj["txs"][:3],
        })

    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]

    return {
        "errors": errors,
        "opportunities": opp,
        "est_net_usd": round(net_sum_total, 4),
        "positive": pos,
        "earners": earners,
        "latest": {
            "head": head,
            "from_block": start,
            "to_block": tip,
            "blocks_ok": blocks_ok,
            "txs_seen": txs_seen,
            "subjects_total": len(subjects),
            "subjects_repeated": len(repeated),
            "priced_txs": opp,
            "positive_txs": pos,
            "earners_listed": len(earners),
            "eth_usd": eth_price,
            "obs_sec": round(time.time() - t0, 2),
        },
    }

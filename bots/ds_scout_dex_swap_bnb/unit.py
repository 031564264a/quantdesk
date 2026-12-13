"""ds_scout_dex_swap_bnb（調査用の単位）：research レーンの bsc で Uniswap v3 型の Swap を読み、
同一 tx で複数プールを跨いでスワップし、送信者の WBNB/USDT/USDC 純増（実 Transfer 集計 − 実測ガス）が
プラスのアドレスを earners として返す。自己完結・読み取りのみ（送信・署名・鍵は扱わない）。
"""

import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545/research/bsc"
CALLER = "ds_scout_dex_swap_bnb"

SWAP_TOPIC = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

TOKENS = {
    "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c": ("WBNB", 18),
    "0x55d398326f99059ff775485246999027b3197955": ("USDT", 18),
    "0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d": ("USDC", 18),
}

WINDOW = 300
CHUNK = 60
MAX_ANALYZE = 20
SUSPECT_USD = 5000.0
KEEP_SEC = 86400


def rpc(method, params, timeout=25):
    r = requests.post(
        RELAY,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if not isinstance(j, dict):
        raise RuntimeError("bad rpc response")
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def bnb_price(state):
    """WBNB の価格（dexscreener の流動性最大ペア）。取れなければ前回値。"""
    try:
        r = requests.get(
            "https://api.dexscreener.com/latest/dex/tokens/0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c",
            headers={"X-QD-Caller": CALLER},
            timeout=10,
        ).json()
        pairs = [p for p in (r.get("pairs") or []) if p.get("priceUsd")]
        pairs.sort(key=lambda p: float(((p.get("liquidity") or {}).get("usd")) or 0), reverse=True)
        if pairs:
            state["bnb_usd"] = float(pairs[0]["priceUsd"])
    except Exception:  # noqa: BLE001
        pass
    return float(state.get("bnb_usd") or 0.0)


def analyze(rc, bnb_usd):
    """receipt から、送信者の WBNB/USDT/USDC 純増（USD）と実測ガス（USD）を出す。"""
    sender = (rc.get("from") or "").lower()
    gas_usd = 0.0
    try:
        gas = int(rc.get("gasUsed") or "0x0", 16) * int(rc.get("effectiveGasPrice") or "0x0", 16)
        gas_usd = gas / 1e18 * bnb_usd
    except Exception:  # noqa: BLE001
        pass
    delta = {}
    for lg in rc.get("logs") or []:
        try:
            topics = lg.get("topics") or []
            if len(topics) < 3 or topics[0].lower() != TRANSFER_TOPIC:
                continue
            tok = (lg.get("address") or "").lower()
            if tok not in TOKENS:
                continue
            amount = int(lg.get("data") or "0x0", 16) / (10 ** TOKENS[tok][1])
            src = "0x" + topics[1][-40:].lower()
            dst = "0x" + topics[2][-40:].lower()
            if src == sender:
                delta[tok] = delta.get(tok, 0.0) - amount
            if dst == sender:
                delta[tok] = delta.get(tok, 0.0) + amount
        except Exception:  # noqa: BLE001
            continue
    usd = 0.0
    for tok, amt in delta.items():
        usd += amt * (bnb_usd if TOKENS[tok][0] == "WBNB" else 1.0)
    return round(usd, 6), round(gas_usd, 6)


def step(state):
    now = int(time.time())
    errors = 0

    # 24h より古い履歴を落とす
    hist = {}
    for addr, entries in (state.get("hist") or {}).items():
        es = [e for e in entries if now - int(e.get("ts", 0)) < KEEP_SEC][-200:]
        if es:
            hist[addr] = es
    state["hist"] = hist

    bnb_usd = bnb_price(state)
    if bnb_usd <= 0:
        return {
            "errors": 1,
            "opportunities": 0,
            "est_net_usd": 0.0,
            "positive": 0,
            "earners": _earners(hist),
            "note": "BNB 価格が取れないため、この回は推定しない（実測ガスを引けないので利益を数えない）。",
        }

    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        return {
            "errors": 1,
            "opportunities": 0,
            "est_net_usd": 0.0,
            "positive": 0,
            "earners": _earners(hist),
            "note": "eth_blockNumber が取れない。",
        }

    start = max(head - WINDOW, int(state.get("last_block") or 0) + 1) if state.get("last_block") else head - WINDOW
    if start < head - WINDOW:
        start = head - WINDOW
    if start < 1:
        start = 1

    swap_pools = {}
    swap_logs = 0
    for lo in range(start, head + 1, CHUNK):
        hi = min(lo + CHUNK - 1, head)
        try:
            logs = rpc(
                "eth_getLogs",
                [{"fromBlock": hex(lo), "toBlock": hex(hi), "topics": [SWAP_TOPIC]}],
                timeout=30,
            )
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        for lg in logs or []:
            try:
                tx = (lg.get("transactionHash") or "").lower()
                if not tx:
                    continue
                swap_logs += 1
                swap_pools.setdefault(tx, set()).add((lg.get("address") or "").lower())
            except Exception:  # noqa: BLE001
                continue

    state["last_block"] = head

    cands = [t for t, pools in swap_pools.items() if len(pools) >= 2][-MAX_ANALYZE:]

    rows = []
    for txh in cands:
        try:
            rc = rpc("eth_getTransactionReceipt", [txh], timeout=25)
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not rc or not rc.get("from"):
            errors += 1
            continue
        try:
            usd, gas_usd = analyze(rc, bnb_usd)
            blk = int(rc.get("blockNumber") or "0x0", 16)
            idx = int(rc.get("transactionIndex") or "0x0", 16)
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        rows.append(
            {
                "addr": rc["from"].lower(),
                "contract": (rc.get("to") or "").lower(),
                "raw": usd,
                "gas": gas_usd,
                "net": round(usd - gas_usd, 6),
                "tx": txh,
                "block": blk,
                "index": idx,
            }
        )

    per_block = {}
    for r in rows:
        if r["net"] > 0 and r["raw"] <= SUSPECT_USD:
            per_block[r["block"]] = per_block.get(r["block"], 0) + 1

    pos = 0
    total = 0.0
    suspicious = 0
    for r in rows:
        if r["net"] <= 0:
            continue
        if r["raw"] > SUSPECT_USD:
            suspicious += 1
            continue
        pos += 1
        total += r["net"]
        hist.setdefault(r["addr"], []).append(
            {
                "ts": now,
                "usd": r["net"],
                "gas": r["gas"],
                "tx": r["tx"],
                "block": r["block"],
                "index": r["index"],
                "contract": r["contract"],
                "comp": max(0, per_block.get(r["block"], 0) - 1),
            }
        )

    return {
        "errors": errors,
        "opportunities": len(rows),
        "positive": pos,
        "est_net_usd": round(total, 4),
        "earners": _earners(hist),
        "scanned": {
            "from": start,
            "to": head,
            "swap_logs": swap_logs,
            "candidate_txs": len(swap_pools),
            "analyzed": len(rows),
            "hist_len_24h": sum(len(v) for v in hist.values()),
            "suspicious_skipped": suspicious,
        },
        "bnb_usd": bnb_usd,
        "note": (
            "est_profit_usd_24h は state.hist の 24h 実測合計（初回は 24h 未満＝下限）。"
            "est = tx.from の WBNB/USDT/USDC 純増（実 Transfer 集計）− 実測ガス（gasUsed×effectiveGasPrice×WBNB USD）。"
            "1 tx で 5,000 ドル超の純増は会計ノイズとみて数えない（suspicious）。"
            "speed_race は同じ block に他にも利益を出した解析対象 tx がいた場合に yes。割り込み（サンドイッチ・フロントラン）はしない。"
        ),
    }


def _earners(hist):
    out = []
    for addr, es in hist.items():
        if not es:
            continue
        s = sum(float(e.get("usd") or 0.0) for e in es)
        if s <= 0:
            continue
        out.append(
            {
                "chain": "bsc",
                "address": addr,
                "contract": es[-1].get("contract"),
                "method": (
                    "同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増"
                    "（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）"
                ),
                "count_24h": len(es),
                "est_profit_usd_24h": round(s, 4),
                "gas_usd_avg": round(sum(float(e.get("gas") or 0.0) for e in es) / len(es), 6),
                "speed_race": "yes" if any(int(e.get("comp") or 0) > 0 for e in es) else "unknown",
                "evidence_tx": [e.get("tx") for e in es[-3:]],
                "detect_block": es[-1].get("block"),
                "winner_block": es[-1].get("block"),
                "winner_tx_index": es[-1].get("index"),
            }
        )
    out.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)
    return out[:10]

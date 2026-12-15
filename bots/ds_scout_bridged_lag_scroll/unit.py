"""ds_scout_bridged_lag_scroll: ブリッジ資産（0x0 mint トークン）の DEX 送信者の実利益を測る scout。

型 bridged-asset-lag（notes/sources/nomipoyo.md）の手順 1・2 を scroll で回す。
0x0 からの Transfer（mint）を受けているトークンをブリッジ資産として列挙し、直近の V2/V3 Swap の tx のうち
そのトークンを含むものの送信者について、ERC20 正味増減 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（L2）を出す。
結果は runner の成績表 → notes/earners に自動で書かれ、u_earner_verify が receipt で確かめる。自己完結。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
CALLER = "ds_scout_bridged_lag_scroll"
CHAIN = "scroll"
RELAY = "http://127.0.0.1:8545/research/" + CHAIN

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO_TOPIC = "0x" + "0" * 64
SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"

SWAP_WINDOW_BLOCKS = 300
MINT_WINDOW_BLOCKS = 2400
MAX_SWAP_LOGS = 600
MAX_MINT_LOGS = 1500
MAX_TX = 18
MAX_TOKENS = 30
MAX_KNOWN_BRIDGED = 4000
TIME_BUDGET = 45.0


def _rpc(method, params, timeout=12):
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if not isinstance(j, dict):
        raise RuntimeError("bad_json")
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def _fetch_mints(head, err):
    span = MINT_WINDOW_BLOCKS
    for _ in range(4):
        frm = max(0, head - span)
        try:
            logs = _rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(head),
                                         "topics": [TRANSFER, ZERO_TOPIC]}], timeout=20)
            if not isinstance(logs, list):
                raise RuntimeError("not_list")
            if len(logs) > MAX_MINT_LOGS:
                span //= 2
                continue
            return logs, span
        except Exception:  # noqa: BLE001
            err[0] += 1
            span //= 2
    return [], MINT_WINDOW_BLOCKS


def _fetch_swaps(head, err):
    span = SWAP_WINDOW_BLOCKS
    for _ in range(5):
        frm = max(0, head - span)
        logs = []
        ok = True
        for topic in (SWAP_V2, SWAP_V3):
            try:
                part = _rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(head),
                                             "topics": [topic]}], timeout=20)
                if not isinstance(part, list):
                    raise RuntimeError("not_list")
                logs.extend(part)
            except Exception:  # noqa: BLE001
                err[0] += 1
                ok = False
                break
        if ok and len(logs) <= MAX_SWAP_LOGS:
            return logs, span
        span //= 2
    return [], SWAP_WINDOW_BLOCKS


def _prices(keys):
    out = {}
    keys = list(dict.fromkeys(keys))
    for i in range(0, len(keys), 40):
        chunk = keys[i:i + 40]
        try:
            r = requests.get("https://coins.llama.fi/prices/current/" + ",".join(chunk), timeout=15)
            j = r.json()
            for k, v in (j.get("coins") or {}).items():
                p = v.get("price")
                if isinstance(p, (int, float)) and p > 0:
                    out[k] = {"price": float(p), "decimals": v.get("decimals")}
        except Exception:  # noqa: BLE001
            pass
    return out


def step(state):
    if not isinstance(state, dict):
        state = {}
    t0 = time.time()
    err = [0]
    base = {"chain": CHAIN, "template": "bridged-asset-lag", "earners": [], "opportunities": 0,
            "est_net_usd": 0.0, "positive": 0, "errors": 0}
    try:
        head = int(_rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        base["errors"] = 1
        base["elapsed_sec"] = round(time.time() - t0, 2)
        return base

    mint_logs, mint_span = _fetch_mints(head, err)
    minted = {}
    for lg in mint_logs:
        if len(lg.get("topics") or []) != 3:
            continue
        tok = str(lg.get("address", "")).lower()
        if len(tok) == 42:
            minted[tok] = minted.get(tok, 0) + 1

    bt = state.get("bridged_tokens")
    if not isinstance(bt, dict):
        bt = {}
    for tok in minted:
        bt[tok] = head
    if len(bt) > MAX_KNOWN_BRIDGED:
        for tok, _ in sorted(bt.items(), key=lambda kv: kv[1])[:len(bt) - MAX_KNOWN_BRIDGED]:
            bt.pop(tok, None)
    state["bridged_tokens"] = bt
    minted_set = set(bt.keys())

    base.update({"head_block": head, "mint_window_blocks": mint_span, "mint_logs": len(mint_logs),
                 "minted_tokens": len(minted), "minted_tokens_known": len(minted_set)})
    if not minted_set:
        base["errors"] = err[0]
        base["elapsed_sec"] = round(time.time() - t0, 2)
        return base

    swap_logs, swap_span = _fetch_swaps(head, err)
    tx_hashes = []
    seen = set()
    for lg in swap_logs:
        h = str(lg.get("transactionHash", "")).lower()
        if h and h not in seen:
            seen.add(h)
            tx_hashes.append(h)
    candidate_txs = len(tx_hashes)
    tx_hashes = tx_hashes[-MAX_TX:]

    frm = max(0, head - swap_span)
    window_sec = max(1, swap_span * 3)
    try:
        bh = _rpc("eth_getBlockByNumber", [hex(head), False])
        bs = _rpc("eth_getBlockByNumber", [hex(frm), False])
        window_sec = max(1, int(bh["timestamp"], 16) - int(bs["timestamp"], 16))
    except Exception:  # noqa: BLE001
        err[0] += 1
    scale = min(500.0, 86400.0 / float(window_sec))
    base.update({"swap_window_blocks": swap_span, "swap_logs": len(swap_logs),
                 "candidate_txs": candidate_txs, "window_sec": window_sec,
                 "scale_to_24h": round(scale, 2)})
    if not tx_hashes:
        base["errors"] = err[0]
        base["elapsed_sec"] = round(time.time() - t0, 2)
        return base

    records = []
    failed = 0
    non_bridged = 0
    for h in tx_hashes:
        if time.time() - t0 > TIME_BUDGET:
            break
        try:
            rcpt = _rpc("eth_getTransactionReceipt", [h])
        except Exception:  # noqa: BLE001
            err[0] += 1
            continue
        if not isinstance(rcpt, dict):
            failed += 1
            continue
        try:
            status = int(rcpt.get("status", "0x1"), 16)
        except Exception:  # noqa: BLE001
            status = 1
        if status == 0:
            failed += 1
            continue
        sender = str(rcpt.get("from") or "").lower()
        to = str(rcpt.get("to") or "").lower()
        if len(sender) != 42:
            continue
        net = {}
        touched = set()
        for lg in rcpt.get("logs") or []:
            topics = lg.get("topics") or []
            if len(topics) != 3 or str(topics[0]).lower() != TRANSFER:
                continue
            data = lg.get("data") or "0x"
            if len(data) < 66:
                continue
            try:
                amt = int(data, 16)
            except Exception:  # noqa: BLE001
                continue
            if amt == 0:
                continue
            f = "0x" + str(topics[1])[-40:]
            t = "0x" + str(topics[2])[-40:]
            tok = str(lg.get("address", "")).lower()
            touched.add(tok)
            if f == sender:
                net[tok] = net.get(tok, 0) - amt
            if t == sender:
                net[tok] = net.get(tok, 0) + amt
        if not (touched & minted_set):
            non_bridged += 1
            continue
        try:
            tx = _rpc("eth_getTransactionByHash", [h])
        except Exception:  # noqa: BLE001
            err[0] += 1
            tx = None
        value_wei = 0
        selector = ""
        gas_price = 0
        if isinstance(tx, dict):
            try:
                value_wei = int(tx.get("value", "0x0"), 16)
            except Exception:  # noqa: BLE001
                value_wei = 0
            try:
                gas_price = int(tx.get("gasPrice", "0x0"), 16)
            except Exception:  # noqa: BLE001
                gas_price = 0
            inp = str(tx.get("input") or "")
            if inp.startswith("0x") and len(inp) >= 10:
                selector = inp[:10]
        try:
            gas_used = int(rcpt.get("gasUsed", "0x0"), 16)
        except Exception:  # noqa: BLE001
            gas_used = 0
        try:
            eff = int(rcpt.get("effectiveGasPrice", "0x0"), 16)
        except Exception:  # noqa: BLE001
            eff = 0
        if eff <= 0:
            eff = gas_price
        records.append({"tx": h, "sender": sender, "to": to, "selector": selector, "net": net,
                        "value_wei": value_wei, "fee_wei": gas_used * eff})

    tokens = []
    tseen = set()
    for r in records:
        for tok, v in r["net"].items():
            if v != 0 and tok not in tseen:
                tseen.add(tok)
                tokens.append(tok)

    dec_cache = state.get("dec_cache")
    if not isinstance(dec_cache, dict) or len(dec_cache) > 800:
        dec_cache = {}
    state["dec_cache"] = dec_cache

    decimals = {}
    for tok in tokens[:MAX_TOKENS]:
        d = dec_cache.get(tok)
        if d is None:
            try:
                res = _rpc("eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"])
                if isinstance(res, str) and len(res) >= 3:
                    d = int(res, 16)
                    if 0 <= d <= 36:
                        dec_cache[tok] = d
                    else:
                        d = None
            except Exception:  # noqa: BLE001
                d = None
        if isinstance(d, int):
            decimals[tok] = d

    keys = [CHAIN + ":" + tok for tok in tokens[:MAX_TOKENS]] + ["coingecko:ethereum"]
    pr = _prices(keys)
    eth_usd = float((pr.get("coingecko:ethereum") or {}).get("price") or 0.0)
    for tok in tokens[:MAX_TOKENS]:
        if tok not in decimals:
            dd = (pr.get(CHAIN + ":" + tok) or {}).get("decimals")
            if isinstance(dd, int):
                decimals[tok] = dd

    priced = 0
    unpriced = 0
    for r in records:
        if eth_usd <= 0:
            unpriced += 1
            continue
        net_usd = 0.0
        ok = True
        for tok, amt in r["net"].items():
            if amt == 0:
                continue
            key = CHAIN + ":" + tok
            info = pr.get(key)
            if info is None or tok not in decimals:
                ok = False
                break
            net_usd += (amt / float(10 ** decimals[tok])) * info["price"]
        if not ok:
            unpriced += 1
            continue
        net_usd -= (r["value_wei"] / 1e18) * eth_usd
        gas_usd = (r["fee_wei"] / 1e18) * eth_usd
        net_usd -= gas_usd
        r["net_usd"] = net_usd
        r["gas_usd"] = gas_usd
        priced += 1

    groups = {}
    for r in records:
        if "net_usd" not in r:
            continue
        g = groups.get(r["sender"])
        if g is None:
            g = {"count": 0, "sum": 0.0, "pos": 0, "gas": [], "to": {}, "txs": [], "tokens": {}, "sel": set()}
            groups[r["sender"]] = g
        g["count"] += 1
        g["sum"] += r["net_usd"]
        if r["net_usd"] > 0:
            g["pos"] += 1
        g["gas"].append(r["gas_usd"])
        if r["to"]:
            g["to"][r["to"]] = g["to"].get(r["to"], 0) + 1
        g["txs"].append(r["tx"])
        if r["selector"]:
            g["sel"].add(r["selector"])
        for tok, amt in r["net"].items():
            if amt != 0:
                g["tokens"][tok] = g["tokens"].get(tok, 0) + abs(amt)

    earners = []
    for addr, g in groups.items():
        if g["sum"] <= 0:
            continue
        contract = ""
        if g["to"]:
            contract = sorted(g["to"].items(), key=lambda kv: -kv[1])[0][0]
        top_tokens = [t for t, _ in sorted(g["tokens"].items(), key=lambda kv: -kv[1])[:3]]
        sel = ",".join(sorted(g["sel"]))[:60]
        method = ("bridged-asset-lag scout: 0x0 mint（ブリッジ資産）を含む Swap tx の送信者。"
                  "送信者の全 ERC20 正味増減×DefiLlama 実価格 − 送付ネイティブ − 実測ガス（L2、L1 データ手数料は未計上）"
                  + ("。selector " + sel if sel else ""))
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": contract,
            "method": method,
            "count_24h": round(g["count"] * scale, 2),
            "est_profit_usd_24h": round(g["sum"] * scale, 4),
            "gas_usd_avg": round(sum(g["gas"]) / max(1, len(g["gas"])), 6),
            "speed_race": "unknown",
            "evidence_tx": g["txs"][:5],
            "count_window": g["count"],
            "est_profit_usd_window": round(g["sum"], 4),
            "positive_share": round(g["pos"] / max(1, g["count"]), 3),
            "top_tokens": top_tokens,
        })
    earners.sort(key=lambda e: -e["est_profit_usd_window"])
    earners = earners[:10]

    base.update({"earners": earners,
                 "opportunities": len(earners),
                 "est_net_usd": round(sum(e["est_profit_usd_window"] for e in earners), 4),
                 "positive": len(earners),
                 "errors": err[0],
                 "processed_txs": len(records),
                 "priced_txs": priced,
                 "unpriced_txs": unpriced,
                 "failed_txs": failed,
                 "non_bridged_txs": non_bridged,
                 "eth_price_usd": eth_usd,
                 "elapsed_sec": round(time.time() - t0, 2)})
    return base

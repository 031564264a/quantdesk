"""ds_scout_thin_backrun_base: Base の thin-pool バックラン稼ぎ手を探す scout。

research レーンで Swap ログ（Uniswap V2 系 / Uniswap V3 系）を読み、同一ブロック・同一プールで
最初の Swap と逆方向の Swap を行った tx の送信者のトークン正味 × DefiLlama 実価格
− 送付ネイティブ − 実測ガス を計算し、繰り返しプラスになっているアドレスを earners に出す。
型の根拠: notes/sources/nomipoyo.md（thin-pool-backrun。バックランのみ、割り込みはしない）。
自己完結・読み取りのみ（署名・送金しない）。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545/research"
CALLER = "ds_scout_thin_backrun_base"
CHAIN = "base"
LLAMA = "https://coins.llama.fi"
WETH_BASE = "0x4200000000000000000000000000000000000006"
WETH_ETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"

TOPIC_SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
TOPIC_SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TOPIC_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

WINDOW_BLOCKS = 60
CHUNK = 20
MAX_LOGS = 6000
MAX_CANDIDATES = 36
GETLOGS_BUDGET = 15.0
PROC_BUDGET = 30.0
PRICE_TTL = 600
LLAMA_TIMEOUT = 6

METHOD = ("thin-pool backrun: 同一ブロック・同一プールで最初の Swap と逆方向の Swap を行う tx の"
          "送信者のトークン正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス")


def _rpc(method, params, timeout=12):
    r = requests.post(
        "%s/%s" % (RELAY, CHAIN),
        headers={"X-QD-Caller": CALLER, "Content-Type": "application/json"},
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        timeout=timeout,
    )
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def _hi(x):
    if x is None:
        return 0
    if isinstance(x, int):
        return x
    s = str(x)
    if s[:2] in ("0x", "0X"):
        return int(s, 16) if len(s) > 2 else 0
    return int(s)


def _get_swaps(start, end, deadline):
    logs = []
    errs = 0
    b = start
    while b <= end and len(logs) < MAX_LOGS:
        if time.time() > deadline:
            break
        e = min(b + CHUNK - 1, end)
        try:
            part = _rpc("eth_getLogs", [{
                "fromBlock": hex(b), "toBlock": hex(e),
                "topics": [[TOPIC_SWAP_V2, TOPIC_SWAP_V3]],
            }], timeout=10)
            logs.extend(part or [])
        except Exception:
            errs += 1
        b = e + 1
    return logs, errs


def _parse_swap(lg):
    topics = lg.get("topics") or []
    if not topics:
        return None
    t0 = str(topics[0]).lower()
    data = str(lg.get("data") or "0x")
    if data[:2] in ("0x", "0X"):
        data = data[2:]
    if t0 == TOPIC_SWAP_V2:
        if len(data) < 256:
            return None
        a0in = int(data[0:64], 16)
        a1in = int(data[64:128], 16)
        a0out = int(data[128:192], 16)
        a1out = int(data[192:256], 16)
        if a0in > 0 and a1out > 0:
            d = 0
        elif a1in > 0 and a0out > 0:
            d = 1
        else:
            return None
    elif t0 == TOPIC_SWAP_V3:
        if len(data) < 128:
            return None
        a0 = int(data[0:64], 16)
        if a0 >= (1 << 255):
            a0 -= (1 << 256)
        if a0 > 0:
            d = 0
        elif a0 < 0:
            d = 1
        else:
            return None
    else:
        return None
    return {
        "block": _hi(lg.get("blockNumber")),
        "log_index": _hi(lg.get("logIndex")),
        "pool": str(lg.get("address") or "").lower(),
        "tx": str(lg.get("transactionHash") or "").lower(),
        "dir": d,
    }


def _reversals(swaps):
    groups = {}
    for s in swaps:
        if not s["tx"]:
            continue
        groups.setdefault((s["block"], s["pool"]), []).append(s)
    cands = {}
    blocks_with = 0
    for arr in groups.values():
        if len(arr) < 2:
            continue
        arr.sort(key=lambda x: x["log_index"])
        first = arr[0]
        found = False
        for s in arr[1:]:
            if s["dir"] != first["dir"] and s["tx"] != first["tx"]:
                if s["tx"] not in cands:
                    cands[s["tx"]] = {"block": s["block"], "log_index": s["log_index"],
                                      "pool": s["pool"], "victim_tx": first["tx"]}
                found = True
        if found:
            blocks_with += 1
    return cands, blocks_with


def _net_for(rc, who):
    delta = {}
    for lg in (rc.get("logs") or []):
        tp = lg.get("topics") or []
        if len(tp) < 3:
            continue
        if str(tp[0]).lower() != TOPIC_TRANSFER:
            continue
        frm = "0x" + str(tp[1])[-40:].lower()
        to = "0x" + str(tp[2])[-40:].lower()
        if frm != who and to != who:
            continue
        try:
            amt = _hi(lg.get("data"))
        except Exception:
            continue
        tok = str(lg.get("address") or "").lower()
        if not tok:
            continue
        if to == who:
            delta[tok] = delta.get(tok, 0) + amt
        if frm == who:
            delta[tok] = delta.get(tok, 0) - amt
    return dict((k, v) for k, v in delta.items() if v != 0)


def _llama(keys, cache):
    now = time.time()
    out = {}
    need = []
    for k in keys:
        ent = cache.get(k)
        if ent and now - float(ent[0]) < PRICE_TTL:
            if ent[1] is not None:
                d = ent[2]
                out[k] = (float(ent[1]), 18 if d is None else int(d))
        else:
            need.append(k)
    for i in range(0, len(need), 80):
        batch = need[i:i + 80]
        coins = {}
        try:
            r = requests.get("%s/prices/current/%s" % (LLAMA, ",".join(batch)), timeout=LLAMA_TIMEOUT)
            body = r.json() if r is not None else {}
            coins = (body or {}).get("coins") or {}
        except Exception:
            coins = {}
        for k in batch:
            c = coins.get(k)
            if c is None:
                c = coins.get(k.lower())
            if c and c.get("price") is not None:
                d = c.get("decimals")
                try:
                    dec = 18 if d is None else int(d)
                except Exception:
                    dec = 18
                p = float(c["price"])
                out[k] = (p, dec)
                cache[k] = [now, p, dec]
            else:
                cache[k] = [now, None, None]
    return out


def step(state):
    t0 = time.time()
    cache = state.setdefault("price_cache", {})
    hist = state.setdefault("hist", [])

    out = {
        "earners": [],
        "exploration_only": True,
        "chain": CHAIN,
        "opportunities": 0,
        "est_net_usd": 0.0,
        "positive": 0,
        "errors": 0,
    }

    try:
        head = _hi(_rpc("eth_blockNumber", []))
    except Exception:
        out["errors"] = 1
        out["explored"] = {"chain": CHAIN, "error": "eth_blockNumber"}
        return out

    errors = 0
    end = head - 2
    start = max(0, end - WINDOW_BLOCKS + 1)

    window_sec = float(WINDOW_BLOCKS * 2)
    try:
        bh = _rpc("eth_getBlockByNumber", [hex(end), False])
        bs = _rpc("eth_getBlockByNumber", [hex(start), False])
        dt = _hi((bh or {}).get("timestamp")) - _hi((bs or {}).get("timestamp"))
        if dt > 0:
            window_sec = float(dt)
    except Exception:
        errors += 1

    logs, log_errs = _get_swaps(start, end, t0 + GETLOGS_BUDGET)
    errors += log_errs

    swaps = []
    for lg in logs:
        try:
            s = _parse_swap(lg)
            if s:
                swaps.append(s)
        except Exception:
            pass

    cands, blocks_with = _reversals(swaps)
    keys = sorted(cands.keys(), key=lambda t: (cands[t]["block"], cands[t]["log_index"]))
    sampled = False
    if len(keys) > MAX_CANDIDATES:
        sampled = True
        stepf = len(keys) / float(MAX_CANDIDATES)
        keys = [keys[int(i * stepf)] for i in range(MAX_CANDIDATES)]

    items = []
    failed = 0
    timed_out = False
    for txh in keys:
        if time.time() - t0 > PROC_BUDGET:
            timed_out = True
            break
        try:
            tx = _rpc("eth_getTransactionByHash", [txh])
            rc = _rpc("eth_getTransactionReceipt", [txh])
        except Exception:
            errors += 1
            failed += 1
            continue
        if not tx or not rc:
            failed += 1
            continue
        if _hi(rc.get("status")) == 0:
            failed += 1
            continue
        who = str(tx.get("from") or "").lower()
        if not who:
            failed += 1
            continue
        try:
            delta = _net_for(rc, who)
        except Exception:
            delta = {}
            errors += 1
        items.append({
            "txh": txh,
            "tx": tx,
            "rc": rc,
            "sender": who,
            "to": str(tx.get("to") or "").lower(),
            "delta": delta,
        })

    tok_keys = {}
    for it in items:
        for tok in it["delta"]:
            tok_keys["%s:%s" % (CHAIN, tok)] = 1
    native_key = "%s:%s" % (CHAIN, WETH_BASE)
    tok_keys[native_key] = 1
    prices = _llama(list(tok_keys.keys()), cache)

    eth_price = None
    if native_key in prices:
        eth_price = prices[native_key][0]
    else:
        alt = "ethereum:%s" % WETH_ETH
        pr2 = _llama([alt], cache)
        if alt in pr2:
            eth_price = pr2[alt][0]

    total_net = 0.0
    pos = 0
    priced = 0
    unpriced = 0
    by_sender = {}
    for it in items:
        val = 0.0
        n_unp = 0
        for tok, amt in it["delta"].items():
            ent = prices.get("%s:%s" % (CHAIN, tok))
            if not ent:
                if amt != 0:
                    n_unp += 1
                continue
            p, dec = ent
            val += (float(amt) / (10.0 ** dec)) * p
        native_spent = 0.0
        gas_usd = 0.0
        if eth_price is not None:
            native_spent = float(_hi(it["tx"].get("value"))) / 1e18 * eth_price
            gp = it["rc"].get("effectiveGasPrice")
            if gp is None:
                gp = it["tx"].get("gasPrice")
            gas_wei = float(_hi(it["rc"].get("gasUsed"))) * float(_hi(gp))
            l1 = it["rc"].get("l1Fee")
            if l1:
                try:
                    gas_wei += float(_hi(l1))
                except Exception:
                    pass
            gas_usd = gas_wei / 1e18 * eth_price
        net = val - native_spent - gas_usd
        if n_unp == 0 and eth_price is not None:
            priced += 1
        else:
            unpriced += 1
        total_net += net
        if net > 0:
            pos += 1
        s = by_sender.get(it["sender"])
        if s is None:
            s = {"n": 0, "profit": 0.0, "gas": [], "txs": [], "pos": 0, "contract": ""}
            by_sender[it["sender"]] = s
        s["n"] += 1
        s["profit"] += net
        s["gas"].append(gas_usd)
        if it["to"]:
            s["contract"] = it["to"]
        if net > 0:
            s["pos"] += 1
            if len(s["txs"]) < 5:
                s["txs"].insert(0, it["txh"])
        else:
            if len(s["txs"]) < 5:
                s["txs"].append(it["txh"])

    scale = min(1440.0, 86400.0 / max(1.0, window_sec))
    earners = []
    ranked = sorted(by_sender.items(), key=lambda kv: -kv[1]["profit"])
    for addr, s in ranked[:10]:
        gas_avg = (sum(s["gas"]) / len(s["gas"])) if s["gas"] else 0.0
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": s["contract"],
            "method": METHOD,
            "count_24h": round(s["n"] * scale, 2),
            "est_profit_usd_24h": round(s["profit"] * scale, 4),
            "gas_usd_avg": round(gas_avg, 6),
            "speed_race": "yes",
            "evidence_tx": s["txs"][:5],
            "count_window": s["n"],
            "est_profit_usd_window": round(s["profit"], 4),
            "positive_share": round(s["pos"] / float(s["n"]), 3) if s["n"] else 0.0,
        })

    hist.append({
        "t": int(time.time()),
        "head": head,
        "swaps": len(swaps),
        "cands": len(cands),
        "processed": len(items),
        "priced": priced,
        "net": round(total_net, 4),
        "earners_pos": sum(1 for e in earners if e["est_profit_usd_24h"] > 0),
    })
    if len(hist) > 96:
        del hist[:-96]

    out.update({
        "earners": earners,
        "opportunities": len(items),
        "est_net_usd": round(total_net, 4),
        "positive": pos,
        "errors": errors,
        "explored": {
            "chain": CHAIN,
            "head_block": head,
            "start_block": start,
            "end_block": end,
            "window_blocks": WINDOW_BLOCKS,
            "window_sec": round(window_sec, 1),
            "scale_to_24h": round(scale, 2),
            "swap_logs": len(swaps),
            "blocks_with_reversal": blocks_with,
            "candidate_txs": len(cands),
            "sampled": sampled,
            "processed_txs": len(items),
            "failed_txs": failed,
            "priced_txs": priced,
            "unpriced_txs": unpriced,
            "native_price_usd": eth_price,
            "timed_out": timed_out,
            "elapsed_sec": round(time.time() - t0, 2),
        },
    })
    return out

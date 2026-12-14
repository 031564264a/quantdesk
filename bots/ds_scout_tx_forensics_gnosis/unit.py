"""ds_scout_tx_forensics_gnosis：Gnosis の Swap 送信者を tx 分解（bot-tx-forensics の型）で確かめる scout。

Swap(V2/V3) ログから tx を拾い、receipt の ERC20 純増を llama の実価格で評価し、実測ガスを引く。
同じ送信者の取引を 48 時間の窓で 20 件以上集め、両側フロー（入金だけ・出金だけは除外）・
プラス率 0.7 以上・合計プラスのときだけ earners に出す（上位 10 件）。自己完結。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CHAIN = "gnosis"
CALLER = "ds_scout_tx_forensics_gnosis"
RPC = f"{RELAY}/research/{CHAIN}"
HEADERS = {"X-QD-Caller": CALLER, "Content-Type": "application/json"}
LLAMA = "https://coins.llama.fi/prices/current/"

TOPIC_V2_SWAP = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
TOPIC_V3_SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TOPIC_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
# WXDAI（Gnosis のネイティブ xDAI は 1 ドル連動なので、ガス代の円換算にその実価格を使う）
GAS_TOKEN = "0xe91d153e0b41518a2ce8dd3d7944fa863463a97d"

MAX_WINDOW_BLOCKS = 3000
MIN_SPAN = 100
MAX_TXS_PER_STEP = 50
MIN_TXS = 20
MIN_POS_SHARE = 0.7
WINDOW_SEC = 172800
MAX_CANDS = 400
MAX_SEEN = 20000


def _post(payload, timeout=25):
    r = requests.post(RPC, json=payload, headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    return r.json()


def rpc(method, params, timeout=25):
    j = _post({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout)
    if not isinstance(j, dict) or "result" not in j:
        raise RuntimeError("rpc_error")
    return j["result"]


def batch(calls, timeout=30):
    payload = [{"jsonrpc": "2.0", "id": i, "method": m, "params": p} for i, (m, p) in enumerate(calls)]
    out = None
    try:
        out = _post(payload, timeout)
    except Exception:
        out = None
    res = [None] * len(calls)
    if isinstance(out, list):
        for item in out:
            if not isinstance(item, dict):
                continue
            i = item.get("id")
            if isinstance(i, int) and 0 <= i < len(calls):
                res[i] = item.get("result")
        return res
    for i, (m, p) in enumerate(calls):
        try:
            res[i] = rpc(m, p)
        except Exception:
            res[i] = None
    return res


def get_swap_logs(lo, hi):
    q = {"fromBlock": hex(lo), "toBlock": hex(hi), "topics": [[TOPIC_V2_SWAP, TOPIC_V3_SWAP]]}
    try:
        r = rpc("eth_getLogs", [q], timeout=30)
        if isinstance(r, list):
            return r
    except Exception:
        pass
    out, ok = [], False
    for t in (TOPIC_V2_SWAP, TOPIC_V3_SWAP):
        try:
            r = rpc("eth_getLogs", [{"fromBlock": hex(lo), "toBlock": hex(hi), "topics": [t]}], timeout=30)
            if isinstance(r, list):
                ok = True
                out.extend(r)
        except Exception:
            pass
    return out if ok else None


def scan_blocks(cursor, latest):
    logs, pos = [], cursor
    limit = min(latest, cursor + MAX_WINDOW_BLOCKS - 1)
    span, fails = MAX_WINDOW_BLOCKS, 0
    while pos <= limit and fails < 4 and span >= MIN_SPAN:
        end = min(limit, pos + span - 1)
        got = get_swap_logs(pos, end)
        if got is None:
            span = span // 2
            fails += 1
            continue
        logs.extend(got)
        pos = end + 1
        fails = 0
    return logs, pos


def token_flows(receipt, sender):
    sender = sender.lower()
    flows = {}
    for lg in receipt.get("logs") or []:
        topics = lg.get("topics") or []
        if len(topics) < 3 or str(topics[0]).lower() != TOPIC_TRANSFER:
            continue
        tok = (lg.get("address") or "").lower()
        if not tok:
            continue
        frm = "0x" + str(topics[1])[-40:].lower()
        to = "0x" + str(topics[2])[-40:].lower()
        try:
            val = int(lg.get("data") or "0x0", 16)
        except Exception:
            continue
        if val <= 0:
            continue
        if to == sender:
            flows[tok] = flows.get(tok, 0) + val
        if frm == sender:
            flows[tok] = flows.get(tok, 0) - val
    return {k: v for k, v in flows.items() if v != 0}


def fetch_decimals(tokens, state):
    meta = state.setdefault("decimals", {})
    need = [t for t in tokens if t not in meta]
    if need:
        calls = [("eth_call", [{"to": t, "data": "0x313ce567"}, "latest"]) for t in need]
        res = batch(calls, timeout=30)
        for t, r in zip(need, res):
            dec = None
            if isinstance(r, str) and len(r) >= 3:
                try:
                    d = int(r, 16)
                    if 0 <= d <= 36:
                        dec = d
                except Exception:
                    dec = None
            meta[t] = dec
    return meta


def fetch_prices(tokens):
    out = {}
    toks = [t for t in tokens if t]
    for i in range(0, len(toks), 30):
        chunk = toks[i:i + 30]
        for prefix in (CHAIN, "xdai"):
            ids = ",".join(f"{prefix}:{t}" for t in chunk)
            try:
                j = requests.get(LLAMA + ids, timeout=25).json()
            except Exception:
                continue
            coins = (j or {}).get("coins") or {}
            if not coins:
                continue
            for k, v in coins.items():
                addr = str(k).split(":")[-1].lower()
                try:
                    p = float((v or {}).get("price") or 0)
                except Exception:
                    p = 0.0
                if p > 0:
                    out[addr] = p
            break
    return out


def step(state):
    global RPC
    t0 = time.time()
    errors = 0
    now = int(time.time())

    latest = None
    lane = state.get("lane")
    for cand in ([lane] if lane else ["research", "paper"]):
        RPC = f"{RELAY}/{cand}/{CHAIN}"
        try:
            latest = int(rpc("eth_blockNumber", []), 16)
            state["lane"] = cand
            break
        except Exception:
            latest = None
            errors += 1
    if latest is None:
        return {"errors": errors, "chain": CHAIN, "earners": [], "earners_count": 0,
                "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "reason": "block_number_failed"}

    cursor = state.get("cursor")
    if not isinstance(cursor, int) or cursor <= 0 or cursor > latest:
        cursor = max(1, latest - 2 * MAX_WINDOW_BLOCKS)
    logs, new_cursor = scan_blocks(cursor, latest)
    if new_cursor <= cursor:
        errors += 1
    state["cursor"] = max(cursor, new_cursor)

    seen = state.setdefault("seen", {})
    hashes = []
    for lg in logs:
        h = (lg.get("transactionHash") or "").lower()
        if not h or h in seen or h in hashes:
            continue
        hashes.append(h)
    hashes = hashes[:MAX_TXS_PER_STEP]
    for h in hashes:
        seen[h] = now
    if len(seen) > MAX_SEEN:
        cutoff = now - 7 * 86400
        for k in [k for k, v in seen.items() if v < cutoff]:
            del seen[k]

    cands = state.setdefault("cands", {})
    stats = {"txs": len(hashes), "two_sided": 0, "unpriced": 0, "opportunities": 0, "positive": 0, "net_sum": 0.0}
    decs, prices = {}, {}

    if hashes:
        calls = [("eth_getTransactionByHash", [h]) for h in hashes] + \
                [("eth_getTransactionReceipt", [h]) for h in hashes]
        res = batch(calls, timeout=40)
        txs, rcs = res[:len(hashes)], res[len(hashes):]

        flows_by_tx, tokens = [], set()
        for h, tx, rc in zip(hashes, txs, rcs):
            if not isinstance(tx, dict) or not isinstance(rc, dict):
                errors += 1
                continue
            sender = (tx.get("from") or "").lower()
            if not sender:
                continue
            flows = token_flows(rc, sender)
            if not flows:
                continue
            if not (any(v > 0 for v in flows.values()) and any(v < 0 for v in flows.values())):
                continue  # 片側（Claim・withdraw・入金だけ）は利益と数えない
            flows_by_tx.append((h, sender, (tx.get("to") or "").lower(), rc, flows))
            tokens.update(flows.keys())

        if flows_by_tx:
            tokens.add(GAS_TOKEN)
            decs = fetch_decimals(tokens, state)
            prices = fetch_prices(sorted(tokens))

        for h, sender, to, rc, flows in flows_by_tx:
            inflow = outflow = 0.0
            bad = False
            for tok, amt in flows.items():
                dec = decs.get(tok)
                price = prices.get(tok)
                if dec is None or not price:
                    bad = True
                    break
                usd = amt / (10 ** dec) * price
                if usd > 0:
                    inflow += usd
                else:
                    outflow += -usd
            if bad:
                stats["unpriced"] += 1
                continue
            try:
                gprice = int(rc.get("effectiveGasPrice") or rc.get("gasPrice") or "0x0", 16)
                gas_used = int(rc.get("gasUsed") or "0x0", 16)
            except Exception:
                gprice, gas_used = 0, 0
            native = prices.get(GAS_TOKEN) or 1.0
            gas_usd = gas_used * gprice / 1e18 * native
            net = inflow - outflow - gas_usd
            stats["two_sided"] += 1
            stats["opportunities"] += 1
            stats["net_sum"] += net
            if net > 0:
                stats["positive"] += 1

            rec = cands.get(sender)
            if not isinstance(rec, dict):
                rec = {"contract": to, "ts": [], "net": [], "gas": [], "tx": []}
                cands[sender] = rec
            rec["contract"] = to or rec.get("contract", "")
            rec.setdefault("ts", []).append(now)
            rec.setdefault("net", []).append(round(net, 6))
            rec.setdefault("gas", []).append(round(gas_usd, 6))
            ev = rec.setdefault("tx", [])
            if len(ev) < 6:
                ev.append(h)
            cut = now - WINDOW_SEC
            keep = [i for i, t in enumerate(rec["ts"]) if t >= cut]
            if len(keep) < len(rec["ts"]):
                rec["ts"] = [rec["ts"][i] for i in keep]
                rec["net"] = [rec["net"][i] for i in keep]
                rec["gas"] = [rec["gas"][i] for i in keep]
            if len(rec["ts"]) > 200:
                rec["ts"] = rec["ts"][-200:]
                rec["net"] = rec["net"][-200:]
                rec["gas"] = rec["gas"][-200:]

    for k in list(cands.keys()):
        ts = (cands[k] or {}).get("ts") or []
        if not ts or ts[-1] < now - WINDOW_SEC:
            del cands[k]
    if len(cands) > MAX_CANDS:
        order = sorted(cands.items(), key=lambda kv: ((kv[1].get("ts") or [0])[-1]))
        for k, _v in order[:len(cands) - MAX_CANDS]:
            del cands[k]

    earners = []
    now24 = now - 86400
    for addr, rec in cands.items():
        ts = rec.get("ts") or []
        nets = rec.get("net") or []
        gas = rec.get("gas") or []
        n = len(ts)
        if n < MIN_TXS or len(nets) != n:
            continue
        pos = sum(1 for v in nets if v > 0)
        share = pos / n
        total = sum(nets)
        if share < MIN_POS_SHARE or total <= 0:
            continue
        idx24 = [i for i, t in enumerate(ts) if t > now24]
        c24 = len(idx24)
        p24 = sum(nets[i] for i in idx24)
        g24 = (sum(gas[i] for i in idx24) / c24) if c24 else 0.0
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": rec.get("contract") or "",
            "method": ("bot-tx-forensics: Swap(V2/V3) ログのある tx の送信者。receipt の ERC20 純増×llama 実価格 − 実測ガス"
                       f"（両側フロー必須、評価 {n} 件中プラス {pos} 件・{round(share, 2)}）"),
            "count_24h": c24,
            "est_profit_usd_24h": round(p24, 4),
            "gas_usd_avg": round(g24, 6),
            "speed_race": "unknown",
            "positive_share": round(share, 3),
            "txs_evaluated": n,
            "est_profit_usd_total": round(total, 4),
            "evidence_tx": (rec.get("tx") or [])[:3],
            "_sort": total,
        })
    earners.sort(key=lambda e: e["_sort"], reverse=True)
    for e in earners:
        e.pop("_sort", None)
    earners = earners[:10]

    return {
        "errors": errors,
        "chain": CHAIN,
        "lane": state.get("lane"),
        "latest_block": latest,
        "cursor": state.get("cursor"),
        "logs": len(logs),
        "txs_fetched": stats["txs"],
        "two_sided": stats["two_sided"],
        "unpriced": stats["unpriced"],
        "candidates_tracked": len(cands),
        "earners": earners,
        "earners_count": len(earners),
        "opportunities": stats["opportunities"],
        "est_net_usd": round(stats["net_sum"], 6),
        "positive": stats["positive"],
        "sec": round(time.time() - t0, 2),
    }

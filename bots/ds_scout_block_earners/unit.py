"""ds_scout_block_earners（scout）：同じ送信者が短いブロック窓で繰り返すコントラクト呼び出しだけを拾い、
receipt の実測ガス（OP 系は l1Fee を加算）と llama の実価格で両側収支の純益を出して notes/earners に渡す。

判定役（notes/judge/latest.md 2026-12-15）の指示：
- 147 件を基準に、両側の実収支から receipt の実測ガスと該当する L1 費用を重複なく引く。
- 1 件 0.05 ドル以上の別取引が同じアドレスで 2 回以上ある場合だけ earners に載せる。
- 自己資金移動（粗益<=0）・少額（純益<0.05）・反復不足を除外理由に分ける。
- チェーン別成功数、掲載人数、verify 前の one_sided 比率を残す。自己完結。
"""
import time
from collections import Counter, defaultdict

import requests

INTERVAL_SEC = 1200
ENABLED = True
CALLER = "ds_scout_block_earners"
RELAY = "http://127.0.0.1:8545"
LANE = "research"
CHAINS = ["bsc", "polygon", "base", "optimism"]
NATIVE = {
    "bsc": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c",
    "polygon": "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270",
    "base": "0x4200000000000000000000000000000000000006",
    "optimism": "0x4200000000000000000000000000000000000006",
}
LLAMA_CHAIN = {"bsc": "bsc", "polygon": "polygon", "base": "base", "optimism": "optimism"}
OFFSETS = [1, 2, 4, 8]
MAX_REPEAT_SENDERS = 8
TXS_PER_SENDER = 3
RECEIPT_CAP = 20
MAX_DECIMALS_PER_CHAIN = 12
MAX_TOKEN_PRICE_KEYS = 90
MIN_NET_USD = 0.05
BUDGET_SEC = 46
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
DECIMALS_SEL = "0x313ce567"


def rpc(chain, method, params, deadline, timeout=15):
    if time.time() > deadline:
        raise RuntimeError("deadline")
    r = requests.post(
        f"{RELAY}/{LANE}/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER, "Content-Type": "application/json"},
        timeout=timeout,
    )
    j = r.json()
    if not isinstance(j, dict):
        raise RuntimeError("bad_response")
    if j.get("error"):
        e = j["error"]
        msg = e.get("message", e) if isinstance(e, dict) else e
        raise RuntimeError(str(msg)[:80])
    return j.get("result")


def llama_prices(keys, stat, deadline):
    out = {}
    keys = [k.lower() for k in dict.fromkeys(keys)]
    for i in range(0, len(keys), 20):
        if time.time() > deadline:
            break
        chunk = keys[i:i + 20]
        try:
            r = requests.get("https://coins.llama.fi/prices/current/" + ",".join(chunk), timeout=10)
            j = r.json()
            for k, v in (j.get("coins") or {}).items():
                p = v.get("price") if isinstance(v, dict) else None
                if isinstance(p, (int, float)) and p > 0:
                    out[k.lower()] = float(p)
        except Exception:
            stat["errors"] += 1
    return out


def _excl():
    return {"unpriced": 0, "one_sided": 0, "own_funds": 0, "small": 0, "not_repeated": 0}


def step(state):
    t0 = time.time()
    deadline = t0 + BUDGET_SEC
    stat = {"errors": 0}
    dec_cache = state.get("decimals")
    if not isinstance(dec_cache, dict):
        dec_cache = {}
        state["decimals"] = dec_cache

    px = llama_prices([f"{LLAMA_CHAIN[c]}:{NATIVE[c]}" for c in CHAINS], stat, deadline)
    native_usd = {}
    for c in CHAINS:
        p = px.get(f"{LLAMA_CHAIN[c]}:{NATIVE[c]}".lower())
        if p:
            native_usd[c] = p
        else:
            stat["errors"] += 1

    chains_detail = {}
    txs_seen = 0
    chains_ok = 0
    all_earners = []

    for c in CHAINS:
        det = {
            "blocks": 0, "txs": 0, "repeat_senders": 0, "receipts_ok": 0, "receipts_fail": 0,
            "analyzed": 0, "qualified": 0, "qualified_usd": 0.0, "earners": 0,
            "excluded": _excl(), "errors": 0, "native_usd": native_usd.get(c),
        }
        if c not in native_usd or time.time() > deadline:
            if c not in native_usd:
                det["errors"] += 1
                stat["errors"] += 1
            chains_detail[c] = det
            continue

        try:
            latest = int(rpc(c, "eth_blockNumber", [], deadline), 16)
        except Exception:
            if time.time() <= deadline:
                det["errors"] += 1
                stat["errors"] += 1
            chains_detail[c] = det
            continue

        txs = []
        seen = set()
        for off in OFFSETS:
            n = latest - off
            if n <= 0 or time.time() > deadline:
                break
            try:
                blk = rpc(c, "eth_getBlockByNumber", [hex(n), True], deadline)
            except Exception:
                if time.time() > deadline:
                    break
                det["errors"] += 1
                stat["errors"] += 1
                continue
            if not blk:
                continue
            det["blocks"] += 1
            for t in blk.get("transactions") or []:
                try:
                    inp = t.get("input") or "0x"
                    to = (t.get("to") or "").lower()
                    frm = (t.get("from") or "").lower()
                    h = (t.get("hash") or "").lower()
                    if not h or not to or not frm or len(inp) < 10 or h in seen:
                        continue
                    seen.add(h)
                    txs.append({
                        "hash": h, "from": frm, "to": to, "selector": inp[:10].lower(),
                        "gas_price": int(t.get("gasPrice") or "0x0", 16),
                    })
                except Exception:
                    continue
        txs_seen += len(txs)
        det["txs"] = len(txs)

        by_sender = defaultdict(list)
        for t in txs:
            by_sender[t["from"]].append(t)
        repeated = [(a, v) for a, v in by_sender.items() if len(v) >= 2]
        repeated.sort(key=lambda x: -len(x[1]))
        det["repeat_senders"] = len(repeated)

        selected = []
        sel_seen = set()
        for _a, v in repeated[:MAX_REPEAT_SENDERS]:
            for t in v[:TXS_PER_SENDER]:
                if len(selected) >= RECEIPT_CAP:
                    break
                if t["hash"] in sel_seen:
                    continue
                sel_seen.add(t["hash"])
                selected.append(t)

        tx_data = []
        for t in selected:
            if time.time() > deadline:
                break
            try:
                rc = rpc(c, "eth_getTransactionReceipt", [t["hash"]], deadline)
            except Exception:
                if time.time() > deadline:
                    break
                det["receipts_fail"] += 1
                det["errors"] += 1
                stat["errors"] += 1
                continue
            if not rc:
                det["receipts_fail"] += 1
                continue
            det["receipts_ok"] += 1
            try:
                gas_used = int(rc.get("gasUsed") or "0x0", 16)
                eff = int(rc.get("effectiveGasPrice") or "0x0", 16) or t["gas_price"]
                l1fee = int(rc.get("l1Fee") or "0x0", 16) if rc.get("l1Fee") else 0
            except Exception:
                det["errors"] += 1
                stat["errors"] += 1
                continue
            fee_wei = gas_used * eff + l1fee
            transfers = []
            for lg in rc.get("logs") or []:
                topics = lg.get("topics") or []
                if len(topics) != 3 or (topics[0] or "").lower() != TRANSFER_TOPIC:
                    continue
                try:
                    amt = int(lg.get("data") or "0x0", 16)
                except Exception:
                    continue
                if amt <= 0:
                    continue
                tok = (lg.get("address") or "").lower()
                fr = "0x" + str(topics[1]).lower()[-40:]
                to = "0x" + str(topics[2]).lower()[-40:]
                if fr != t["from"] and to != t["from"] and fr != t["to"] and to != t["to"]:
                    continue
                transfers.append((tok, amt, fr, to))
            tx_data.append({
                "sender": t["from"], "to": t["to"], "hash": t["hash"], "selector": t["selector"],
                "gas_usd": fee_wei / 1e18 * native_usd[c], "transfers": transfers,
            })

        cache_c = dec_cache.get(c)
        if not isinstance(cache_c, dict):
            cache_c = {}
            dec_cache[c] = cache_c
        need = []
        for d in tx_data:
            for (tok, _amt, _fr, _to) in d["transfers"]:
                if tok not in cache_c and tok not in need:
                    need.append(tok)
        fetched = 0
        for tok in need:
            if fetched >= MAX_DECIMALS_PER_CHAIN or time.time() > deadline:
                break
            fetched += 1
            try:
                r = rpc(c, "eth_call", [{"to": tok, "data": DECIMALS_SEL}, "latest"], deadline, timeout=10)
                dec = int(r, 16) if r and r != "0x" else None
            except Exception:
                if time.time() > deadline:
                    break
                dec = None
                det["errors"] += 1
                stat["errors"] += 1
            if dec is not None and 0 <= dec <= 36:
                cache_c[tok] = dec

        keys = []
        for d in tx_data:
            for (tok, _amt, _fr, _to) in d["transfers"]:
                if tok in cache_c:
                    k = f"{LLAMA_CHAIN[c]}:{tok}".lower()
                    if k not in keys:
                        keys.append(k)
        keys = keys[:MAX_TOKEN_PRICE_KEYS]
        px_c = llama_prices(keys, stat, deadline) if keys else {}

        qual_by_actor = defaultdict(list)
        for d in tx_data:
            det["analyzed"] += 1
            bad_price = False
            usd = []
            for (tok, amt, fr, to) in d["transfers"]:
                dec = cache_c.get(tok)
                p = px_c.get(f"{LLAMA_CHAIN[c]}:{tok}".lower())
                if dec is None or not p:
                    bad_price = True
                    break
                usd.append((fr, to, amt / (10 ** dec) * p))
            if bad_price:
                det["excluded"]["unpriced"] += 1
                continue
            best = None
            best_in = 0.0
            for a in {d["sender"], d["to"]}:
                inflow = sum(u for (fr, to, u) in usd if to == a)
                outflow = sum(u for (fr, to, u) in usd if fr == a)
                if inflow > 0 and outflow > 0 and inflow > best_in:
                    best = (a, inflow, outflow)
                    best_in = inflow
            if best is None:
                det["excluded"]["one_sided"] += 1
                continue
            actor, inflow, outflow = best
            gross = inflow - outflow
            if gross <= 0:
                det["excluded"]["own_funds"] += 1
                continue
            net = gross - d["gas_usd"]
            rec = {"actor": actor, "contract": d["to"], "selector": d["selector"], "hash": d["hash"],
                   "net_usd": net, "gas_usd": d["gas_usd"]}
            if net < MIN_NET_USD:
                det["excluded"]["small"] += 1
                continue
            det["qualified"] += 1
            det["qualified_usd"] += net
            qual_by_actor[actor].append(rec)

        for actor, recs in qual_by_actor.items():
            if len(recs) < 2:
                det["excluded"]["not_repeated"] += len(recs)
                continue
            contract = Counter(r["contract"] for r in recs).most_common(1)[0][0]
            selector = Counter(r["selector"] for r in recs).most_common(1)[0][0]
            all_earners.append({
                "chain": c,
                "address": actor,
                "contract": contract,
                "method": f"selector {selector}（同一アドレスの反復・実測ガス控除後プラス）",
                "selector": selector,
                "count_24h": len(recs),
                "est_profit_usd_24h": round(sum(r["net_usd"] for r in recs), 4),
                "gas_usd_avg": round(sum(r["gas_usd"] for r in recs) / len(recs), 6),
                "speed_race": "unknown",
                "evidence_tx": [r["hash"] for r in recs][:5],
            })
            det["earners"] += 1

        if det["blocks"] > 0:
            chains_ok += 1
        chains_detail[c] = det

    all_earners.sort(key=lambda x: -x["est_profit_usd_24h"])
    earners = all_earners[:10]
    analyzed = sum(d["analyzed"] for d in chains_detail.values())
    excluded = {k: sum(d["excluded"][k] for d in chains_detail.values()) for k in _excl()}
    qualified = sum(d["qualified"] for d in chains_detail.values())
    return {
        "earners": earners,
        "earners_count": len(all_earners),
        "chains_ok": chains_ok,
        "chains_detail": chains_detail,
        "txs_seen": txs_seen,
        "analyzed": analyzed,
        "qualified": qualified,
        "qualified_usd": round(sum(d["qualified_usd"] for d in chains_detail.values()), 4),
        "excluded": excluded,
        "one_sided_share_pre_verify": round(excluded["one_sided"] / analyzed, 4) if analyzed else 0.0,
        "window_blocks": OFFSETS,
        "window_note": "窓内の実測合計。24h への外挿はしない（count_24h は窓内の回数）",
        "deadline_hit": time.time() > deadline,
        "opportunities": 0,
        "est_net_usd": 0.0,
        "positive": 0,
        "errors": stat["errors"],
        "chains_errors": {c: d["errors"] for c, d in chains_detail.items() if d["errors"]},
    }

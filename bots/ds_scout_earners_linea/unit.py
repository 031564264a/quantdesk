"""ds_scout_earners_linea — Linea の公開取引を流し見し、同じ送信者が繰り返し利益を出す手口を拾う scout。

手口の型は bots/u_scout_tx_earners（送信者ごとの ERC20 純増 − 実測ガス、llama 実価格）をそのまま踏襲する。
Linea はまだ稼ぎ手の記録が無く、以前の ds_scout_dex_swap_linea は WETH/USDC だけを足して偽利益を出し停止した
（notes/problems.md P18）。本 scout は全トークンを llama 実価格・実 decimals で評価し、価格不明・片側のみは除外する。
自分では送信しない（paper・調査のみ）。自己完結。
"""
import json
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "linea"
CALLER = "ds_scout_earners_linea"
LLAMA = "https://coins.llama.fi/prices/current"
WETH = "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f"  # Linea WETH（ガス代の実価格に使う）
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
BLOCKS = 30
MAX_TX = 40
BUDGET = 48.0


def rpc(method, params, timeout=20):
    r = requests.post(
        f"{RELAY}/research/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def addr_from_topic(t):
    return "0x" + t[-40:]


def prices(tokens):
    tokens = [t.lower() for t in tokens if t]
    tokens = list(dict.fromkeys(tokens + [WETH]))
    out = {}
    for i in range(0, len(tokens), 60):
        chunk = tokens[i:i + 60]
        ids = ",".join(f"{CHAIN}:{t}" for t in chunk)
        try:
            j = requests.get(f"{LLAMA}/{ids}", timeout=15).json()
            for k, v in (j.get("coins") or {}).items():
                a = k.split(":")[-1].lower()
                out[a] = (float(v["price"]), int(v.get("decimals", 18)))
        except Exception:  # noqa: BLE001
            continue
    return out


def step(state):
    t0 = time.time()
    errors = 0
    head = None
    for _ in range(2):
        try:
            head = int(rpc("eth_blockNumber", []), 16)
            break
        except Exception:  # noqa: BLE001
            errors += 1
    if head is None:
        return {"errors": errors, "earners": [], "reason": "no_head", "opportunities": 0,
                "est_net_usd": 0.0, "positive": 0}

    # 候補 tx（コントラクト呼び出しで input を持つもの）を新しいブロックから拾う
    cands = []
    seen = set()
    for bn in range(head, max(head - BLOCKS, 0), -1):
        if len(cands) >= MAX_TX or time.time() - t0 > BUDGET * 0.5:
            break
        try:
            blk = rpc("eth_getBlockByNumber", [hex(bn), True])
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        for tx in (blk.get("transactions") or []):
            to = tx.get("to")
            inp = tx.get("input") or "0x"
            if not to or len(inp) < 10:
                continue
            h = tx.get("hash")
            if h in seen:
                continue
            seen.add(h)
            cands.append({"hash": h, "from": (tx.get("from") or "").lower(),
                          "to": to.lower(), "sel": inp[:10].lower()})
            if len(cands) >= MAX_TX:
                break

    # receipt で送信者の ERC20 純増と実測ガスを出す
    measured = []
    toks = set()
    for c in cands:
        if time.time() - t0 > BUDGET:
            break
        try:
            rc = rpc("eth_getTransactionReceipt", [c["hash"]])
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not rc:
            continue
        sender = c["from"]
        inflows, outflows = {}, {}
        for lg in (rc.get("logs") or []):
            topics = lg.get("topics") or []
            if len(topics) < 3 or (topics[0] or "").lower() != TRANSFER:
                continue
            frm = addr_from_topic(topics[1])
            to = addr_from_topic(topics[2])
            tk = (lg.get("address") or "").lower()
            raw = lg.get("data") or "0x0"
            try:
                val = int(raw, 16)
            except Exception:  # noqa: BLE001
                continue
            toks.add(tk)
            if frm == sender:
                outflows[tk] = outflows.get(tk, 0) + val
            if to == sender:
                inflows[tk] = inflows.get(tk, 0) + val
        try:
            gas_wei = int(rc.get("gasUsed", "0x0"), 16) * int(
                rc.get("effectiveGasPrice", "0x0"), 16)
        except Exception:  # noqa: BLE001
            gas_wei = 0
        measured.append({"c": c, "sender": sender, "in": inflows, "out": outflows,
                         "gas_wei": gas_wei})

    px = prices(list(toks))
    native_price = px.get(WETH, (None, 18))[0]

    def usd(tk, raw):
        p = px.get(tk)
        if not p:
            return None
        price, dec = p
        return raw / (10 ** dec) * price

    agg = {}
    total_est = 0.0
    pos_senders = 0
    for m in measured:
        sender = m["sender"]
        if not sender or sender == "0x0000000000000000000000000000000000000000":
            continue
        ok = True
        in_usd = out_usd = 0.0
        for tk, raw in m["in"].items():
            v = usd(tk, raw)
            if v is None:
                ok = False
                break
            in_usd += v
        if ok:
            for tk, raw in m["out"].items():
                v = usd(tk, raw)
                if v is None:
                    ok = False
                    break
                out_usd += v
        if not ok or native_price is None:
            continue
        gas_usd = m["gas_wei"] / 1e18 * native_price
        net = in_usd - out_usd - gas_usd
        a = agg.setdefault(sender, {"count": 0, "pos": 0, "net": 0.0, "gas": 0.0,
                                     "to": {}, "sels": {}, "txs": []})
        a["count"] += 1
        a["gas"] += gas_usd
        if net > 0:
            a["pos"] += 1
            a["net"] += net
        a["to"][m["c"]["to"]] = a["to"].get(m["c"]["to"], 0) + 1
        a["sels"][m["c"]["sel"]] = a["sels"].get(m["c"]["sel"], 0) + 1
        a["txs"].append(m["c"]["hash"])

    earners = []
    for sender, a in agg.items():
        if a["pos"] < 2 or a["net"] <= 0:
            continue
        top_to = max(a["to"].items(), key=lambda kv: kv[1])[0] if a["to"] else ""
        top_sel = max(a["sels"].items(), key=lambda kv: kv[1])[0] if a["sels"] else ""
        earners.append({
            "chain": CHAIN,
            "address": sender,
            "contract": top_to,
            "method": f"selector {top_sel}（送信者の ERC20 純増×llama 実価格−実測ガス。反復 {a['pos']} 回）",
            "count_24h": a["count"],
            "est_profit_usd_24h": round(a["net"], 4),
            "gas_usd_avg": round(a["gas"] / a["count"], 6) if a["count"] else 0,
            "speed_race": "unknown",
            "evidence_tx": a["txs"][:3],
        })
        pos_senders += 1
        total_est += a["net"]

    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]

    cum = state.setdefault("cum", {"scans": 0, "earners_seen": 0})
    cum["scans"] += 1
    cum["earners_seen"] = len(earners)

    return {
        "chain": CHAIN,
        "blocks": [head - BLOCKS + 1, head],
        "candidates": len(cands),
        "measured": len(measured),
        "tokens_priced": sum(1 for t in toks if t in px),
        "opportunities": len(earners),
        "est_net_usd": round(total_est, 4),
        "positive": pos_senders,
        "errors": errors,
        "earners": earners,
        "native_price_usd": native_price,
        "sec": round(time.time() - t0, 2),
    }

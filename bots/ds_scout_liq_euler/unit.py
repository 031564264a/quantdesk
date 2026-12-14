"""ds_scout_liq_euler（scout）：Euler v2（EVault）の清算を research レーンで読み、繰り返し清算して
利益を出しているアドレスを earners として返す。自己完結（他の bot・quantdesk を import しない）。

notes/earners/ に Euler の清算者の記録は 1 件も無い（2026-12-14 時点）。liq_paper_euler は機会 0 の
ままなので、まねる相手が実在するかを先に数字で確かめる。利益＝receipt 内の liquidator 宛 ERC20
Transfer×llama の実価格−実測ガス（gasUsed×effectiveGasPrice×ETH 実価格）。送信・署名・ファイル操作はしない。
"""
import time

import requests
from Crypto.Hash import keccak

RELAY = "http://127.0.0.1:8545/research"
CALLER = "ds_scout_liq_euler"
INTERVAL_SEC = 600
ENABLED = True

CHAIN_SPAN = {"base": 300, "arbitrum": 400, "unichain": 300}
BLOCK_SEC = {"base": 2.0, "arbitrum": 0.26, "unichain": 1.0, "ethereum": 12.0}
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
MAX_TX = 6


def topic0(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


CANDIDATES = [topic0(s) for s in (
    "Liquidate(address,address,address,uint256,uint256,uint256,uint256)",
    "Liquidate(address,address,address,uint256,uint256,uint256,uint256,uint256)",
    "Liquidate(address,address,address,uint256,uint256,uint256)",
)]


def rpc(chain, method, params, timeout=20):
    r = requests.post("%s/%s" % (RELAY, chain),
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:100])
    return j.get("result")


def price(key, cache):
    if key in cache:
        return cache[key]
    v = 0.0
    try:
        j = requests.get("https://coins.llama.fi/prices/current/" + key, timeout=15).json()
        c = (j.get("coins") or {}).get(key) or {}
        v = float(c.get("price") or 0.0)
    except Exception:  # noqa: BLE001
        v = 0.0
    cache[key] = v
    return v


def token_decimals(chain, tok, state):
    d = state.setdefault("decimals", {})
    k = chain + ":" + tok
    if k not in d:
        try:
            v = int(rpc(chain, "eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"], timeout=12), 16)
            d[k] = v if 0 < v <= 36 else 18
        except Exception:  # noqa: BLE001
            d[k] = 18
    return d[k]


def step(state):
    t0 = time.time()
    errors, err_detail = 0, []
    scanned = {}
    last = state.setdefault("last_block", {})
    span = state.setdefault("span", dict(CHAIN_SPAN))
    known = state.setdefault("topic", {})
    prices = state.setdefault("prices", {})
    native_usd = price("coingecko:ethereum", prices)

    items, seen = [], set()
    for chain, default_span in CHAIN_SPAN.items():
        s = int(span.get(chain, default_span))
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception as e:  # noqa: BLE001
            errors += 1
            err_detail.append("%s:head:%s" % (chain, str(e)[:60]))
            continue
        frm = last.get(chain)
        if not isinstance(frm, int) or frm >= head or head - frm > 50000:
            frm = max(0, head - s)
        to = min(head, frm + s)
        cands = [known[chain]] if chain in known else CANDIDATES
        logs, err = [], None
        for t in cands:
            try:
                logs = rpc(chain, "eth_getLogs",
                           [{"fromBlock": hex(frm), "toBlock": hex(to), "topics": [t]}]) or []
            except Exception as e:  # noqa: BLE001
                err = str(e)[:80]
                break
            if logs:
                known[chain] = t
                break
        if err:
            span[chain] = max(20, s // 2)
            errors += 1
            err_detail.append("%s:logs:%s" % (chain, err))
            continue
        last[chain] = to + 1
        scanned[chain] = {"from": frm, "to": to, "logs": len(logs), "topic": known.get(chain, "")}
        for lg in logs:
            tp = lg.get("topics") or []
            if len(tp) < 2:
                continue
            txh = lg.get("transactionHash") or ""
            if (chain, txh) in seen:
                continue
            seen.add((chain, txh))
            items.append({"chain": chain, "tx": txh, "liquidator": "0x" + tp[1][-40:]})
        if len(items) >= 2 * MAX_TX:
            break

    per = {}
    used = 0
    for it in items:
        if used >= MAX_TX or time.time() - t0 > 45:
            break
        used += 1
        chain, tx, liq = it["chain"], it["tx"], it["liquidator"]
        rec = per.setdefault((chain, liq), {"chain": chain, "address": liq, "contract": "",
                                            "count": 0, "net": 0.0, "gas": [], "txs": []})
        try:
            rc = rpc(chain, "eth_getTransactionReceipt", [tx], timeout=25) or {}
        except Exception as e:  # noqa: BLE001
            errors += 1
            err_detail.append("%s:rc:%s" % (chain, str(e)[:50]))
            continue
        rec["contract"] = (rc.get("to") or "").lower()
        try:
            gas_usd = (int(rc.get("gasUsed", "0x0"), 16) * int(rc.get("effectiveGasPrice", "0x0"), 16)
                       / 1e18 * native_usd)
        except Exception:  # noqa: BLE001
            gas_usd = 0.0
        got = 0.0
        for lg in rc.get("logs") or []:
            tp = lg.get("topics") or []
            if len(tp) < 3 or tp[0].lower() != TRANSFER:
                continue
            if "0x" + tp[2][-40:].lower() != liq.lower():
                continue
            tok = (lg.get("address") or "").lower()
            try:
                amt = int(lg.get("data") or "0x0", 16) / (10 ** token_decimals(chain, tok, state))
            except Exception:  # noqa: BLE001
                continue
            got += amt * price("%s:%s" % (chain, tok), prices)
        rec["count"] += 1
        rec["net"] += got - gas_usd
        rec["gas"].append(round(gas_usd, 6))
        if len(rec["txs"]) < 2 and tx not in rec["txs"]:
            rec["txs"].append(tx)

    earners = []
    for rec in per.values():
        sc = scanned.get(rec["chain"]) or {"from": 0, "to": 0}
        blocks = max(1, sc.get("to", 0) - sc.get("from", 0) + 1)
        secs = max(1.0, blocks * BLOCK_SEC.get(rec["chain"], 2.0))
        f = 86400.0 / secs
        earners.append({
            "chain": rec["chain"],
            "address": rec["address"],
            "contract": rec["contract"],
            "method": "Euler v2(EVault) の Liquidate を観測。利益＝liquidator 宛 ERC20 Transfer×llama 実価格−実測ガス",
            "count_24h": int(round(rec["count"] * f)),
            "est_profit_usd_24h": round(rec["net"] * f, 4),
            "gas_usd_avg": round(sum(rec["gas"]) / len(rec["gas"]), 6) if rec["gas"] else 0.0,
            "speed_race": "unknown",
            "evidence_tx": rec["txs"],
        })
    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)

    net = round(sum(r["net"] for r in per.values()), 6)
    positive = sum(1 for r in per.values() if r["net"] > 0)
    return {
        "errors": errors,
        "error_detail": err_detail[:6],
        "opportunities": used,
        "est_net_usd": net,
        "positive": positive,
        "earners": earners[:10],
        "scanned": scanned,
        "chains_tried": list(CHAIN_SPAN.keys()),
        "native_usd": native_usd,
        "note": "Euler v2 の Liquidate を research レーンで読み、清算者ごとに ERC20 受取×llama 実価格−実測ガスを出す。"
                "24h 換算は観測ブロック幅×ブロック秒の外挿（下限）。topics の候補は初回に総当たりし、当たったものを state に残す。"
                "送信・署名はしない。",
    }

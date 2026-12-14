"""ds_unichain_2ab6_owncall：Unichain の稼ぎ手 0x2ab62fc2 の直近 tx を、当方アドレスから eth_call で試し、
receipt のトークン正味増減（DefiLlama 実価格）− 実測ガス（ETH 実価格）を推定純益にする。自己完結。

P35 の教訓：本人アドレス（from=EARNER）での再生は数えない。sim_ok のときだけ est_net_usd に足す。
"""
import json
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545/research/unichain"
CALLER = "ds_unichain_2ab6_owncall"
EARNER_PREFIX = "0x2ab62fc2"
SELF = "0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3"
BLOCKS = 30
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
PRICE_URL = "https://coins.llama.fi/prices/current/"
TIMEOUT = 15


def _rpc(method, params, tid=1, timeout=TIMEOUT):
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": tid, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"].get("message", j["error"]))[:200])
    return j.get("result")


def _prices(keys):
    if not keys:
        return {}
    try:
        j = requests.get(PRICE_URL + ",".join(keys), timeout=20).json()
        out = {}
        for k, v in (j.get("coins") or {}).items():
            if v and v.get("price"):
                out[k] = float(v["price"])
        return out
    except Exception:  # noqa: BLE001
        return {}


def _decimals(tok):
    try:
        v = _rpc("eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"])
        if v and v != "0x":
            return int(v, 16)
    except Exception:  # noqa: BLE001
        pass
    return 18


def _handle(tx):
    h = tx["hash"]
    to = tx.get("to")
    data = tx.get("input") or "0x"
    val = tx.get("value") or "0x0"
    sim_ok = False
    sim_err = None
    if to:
        try:
            r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 9, "method": "eth_call",
                                           "params": [{"from": SELF, "to": to, "data": data,
                                                       "value": val}, "latest"]},
                              headers={"X-QD-Caller": CALLER}, timeout=15).json()
            if "error" in r:
                sim_err = str(r["error"].get("message", ""))[:120]
            else:
                sim_ok = True
        except Exception as e:  # noqa: BLE001
            sim_err = str(e)[:120]
    try:
        rc = _rpc("eth_getTransactionReceipt", [h])
    except Exception as e:  # noqa: BLE001
        raise RuntimeError("receipt: " + str(e)[:120])
    if not rc:
        raise RuntimeError("receipt none")
    logs = rc.get("logs") or []
    earner = (tx.get("from") or "").lower()
    flows = {}
    for lg in logs:
        topics = lg.get("topics") or []
        if len(topics) < 3 or topics[0].lower() != TRANSFER:
            continue
        tfrm = "0x" + topics[1][-40:].lower()
        tto = "0x" + topics[2][-40:].lower()
        d = lg.get("data") or "0x"
        if len(d) >= 66:
            amt = int(d[:66], 16)
        elif len(topics) >= 4:
            amt = int(topics[3], 16)
        else:
            continue
        tok = (lg.get("address") or "").lower()
        if tfrm == earner:
            flows[tok] = flows.get(tok, 0) - amt
        if tto == earner:
            flows[tok] = flows.get(tok, 0) + amt
    keys = ["unichain:" + t for t in flows] + ["coingecko:ethereum"]
    prices = _prices(keys)
    eth_px = prices.get("coingecko:ethereum", 0.0)
    profit = 0.0
    for tok, amt in flows.items():
        px = prices.get("unichain:" + tok, 0.0)
        if px and amt:
            profit += amt / (10 ** _decimals(tok)) * px
    gas_eth = 0.0
    try:
        gu = int(rc.get("gasUsed", "0x0"), 16)
        eff = int(rc.get("effectiveGasPrice", tx.get("gasPrice") or "0x0"), 16)
        gas_eth = gu * eff / 1e18
        l1 = rc.get("l1Fee")
        if l1:
            gas_eth += int(l1, 16) / 1e18
    except Exception:  # noqa: BLE001
        pass
    gas_usd = gas_eth * eth_px
    net = profit - gas_usd
    return {"tx": h, "selector": (data[:10] if data else ""), "to": to,
            "sim_ok": sim_ok, "sim_err": sim_err, "profit_usd": round(profit, 6),
            "gas_usd": round(gas_usd, 6), "net_usd": round(net, 6), "tokens": len(flows)}


def step(state):
    t0 = time.time()
    errors = 0
    opportunities = 0
    est_net = 0.0
    positive = 0
    details = []
    try:
        head = int(_rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0}
    txs = []
    for b in range(head, max(head - BLOCKS, 0), -1):
        if time.time() - t0 > 40:
            break
        try:
            blk = _rpc("eth_getBlockByNumber", [hex(b), True])
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not blk:
            continue
        for tx in blk.get("transactions") or []:
            frm = (tx.get("from") or "").lower()
            if frm.startswith(EARNER_PREFIX):
                txs.append(tx)
    seen = state.setdefault("seen", {})
    now = int(time.time())
    for k in list(seen):
        if now - seen[k] > 172800:
            del seen[k]
    fresh = [tx for tx in txs if tx["hash"] not in seen]
    for tx in fresh[:8]:
        seen[tx["hash"]] = now
        try:
            opp = _handle(tx)
        except Exception as e:  # noqa: BLE001
            errors += 1
            details.append({"tx": tx.get("hash"), "error": str(e)[:120]})
            continue
        opportunities += 1
        if opp.get("sim_ok") and opp["net_usd"] > 0:
            positive += 1
            est_net += opp["net_usd"]
        details.append(opp)
    return {"errors": errors, "opportunities": opportunities, "est_net_usd": round(est_net, 6),
            "positive": positive,
            "latest": {"block": head, "blocks": BLOCKS, "earner_txs": len(txs), "new_txs": len(fresh),
                       "details": details[:5], "sec": round(time.time() - t0, 2)}}

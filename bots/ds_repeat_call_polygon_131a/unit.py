"""ds_repeat_call_polygon_131a（paper 単位）

まねる相手: notes/earners/polygon-0x131a714d.md（本物と確認済み・u_earner_follow で plausible）
  0x131a714d9c4170a6cd94ae8ff51e8066adca81d4 は polygon の 0x25a4b842cb200e9148ff5a11babf80488c8d8b07 を
  selector 0xd9f0f7f5 / 0xd286f3cf / 0x9ebea88c で繰り返し呼び、24 時間 120 回・中央値 0.0955 ドル/回・
  プラス率 0.846 で稼いでいる。この単位は同じ呼び出しを直近 400 ブロック（約 13 分）から拾い、
  受領 ERC20 純増×llama 実価格 − 支払 ERC20×同実価格 − 実測ガス（receipt の gasUsed×effectiveGasPrice×POL 実価格）
  で「まねた場合の純益」を見積もる。価格不明・revert・送信者が相手でない取引は検証済み純益から除外する。
  copy 型なので速さ勝負はしない（races は detect_block と winner_block の記録だけ、won は常に 0）。
自己完結: 中継 paper/polygon と api.llama.fi だけ。鍵・送信・ファイル操作なし。
"""
import time

import requests

INTERVAL_SEC = 600
ENABLED = True

RELAY = "http://127.0.0.1:8545/paper/polygon"
CALLER = "ds_repeat_call_polygon_131a"
EARNER = "0x131a714d9c4170a6cd94ae8ff51e8066adca81d4"
TARGET = "0x25a4b842cb200e9148ff5a11babf80488c8d8b07"
SELECTORS = ("0xd9f0f7f5", "0xd286f3cf", "0x9ebea88c")
LOOKBACK = 400
CHUNK = 100
MAX_TXS = 30
SEEN_MAX = 600
BUDGET_SEC = 40

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
LLAMA = "https://coins.llama.fi/prices/current/"
NATIVE_KEYS = ("polygon:0x0000000000000000000000000000000000001010",
               "coingecko:polygon-ecosystem-token",
               "coingecko:matic-network")


def rpc(method, params, timeout=20):
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"].get("message", "rpc_error"))[:180])
    return j.get("result")


def prices(keys):
    out = {}
    keys = sorted({k.lower() for k in keys})
    for i in range(0, len(keys), 25):
        part = keys[i:i + 25]
        try:
            j = requests.get(LLAMA + ",".join(part), timeout=20).json()
        except Exception:  # noqa: BLE001
            continue
        for k, v in (j.get("coins") or {}).items():
            try:
                p = float(v.get("price"))
                d = int(v.get("decimals") or 18)
            except (TypeError, ValueError):
                continue
            if p > 0:
                out[k.lower()] = (p, min(max(d, 0), 36))
    return out


def native_price(state):
    px, ts = state.get("native_px") or (0.0, 0.0)
    if px and time.time() - ts < 3600:
        return px
    got = prices(list(NATIVE_KEYS))
    for k in NATIVE_KEYS:
        if k in got:
            state["native_px"] = (got[k][0], time.time())
            return got[k][0]
    return px


def token_deltas(receipt, who):
    d = {}
    for lg in receipt.get("logs") or []:
        tp = lg.get("topics") or []
        if len(tp) != 3 or (tp[0] or "").lower() != TRANSFER:
            continue
        if lg.get("removed"):
            continue
        frm = "0x" + tp[1][-40:].lower()
        to = "0x" + tp[2][-40:].lower()
        if frm != who and to != who:
            continue
        try:
            val = int(lg.get("data") or "0x0", 16)
        except ValueError:
            continue
        if val == 0:
            continue
        tok = (lg.get("address") or "").lower()
        d[tok] = d.get(tok, 0) + (val if to == who else 0) - (val if frm == who else 0)
    return {k: v for k, v in d.items() if v}


def step(state):
    t0 = time.time()
    errors = 0
    excluded = {}
    races = []
    recent_net = []
    opp = 0
    net_sum = 0.0
    pos = 0
    priced_flows = 0
    tokens_seen = 0

    def ex(k):
        excluded[k] = excluded.get(k, 0) + 1

    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "note": "relay_head_failed"}

    start = max(0, head - LOOKBACK)
    hashes = []
    logs_n = 0
    for lo in range(start, head + 1, CHUNK):
        hi = min(lo + CHUNK - 1, head)
        try:
            logs = rpc("eth_getLogs", [{"address": TARGET, "fromBlock": hex(lo), "toBlock": hex(hi)}]) or []
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        logs_n += len(logs)
        for lg in logs:
            h = (lg.get("transactionHash") or "").lower()
            if h:
                hashes.append(h)
    hashes = list(dict.fromkeys(hashes))

    seen = list(state.get("seen") or [])
    seenset = set(seen)
    todo = [h for h in hashes if h not in seenset][:MAX_TXS]

    nat = native_price(state)
    px_cache = state.get("px") or {}
    selc = state.get("selectors") or {}
    txs_checked = 0

    for h in todo:
        if time.time() - t0 > BUDGET_SEC:
            break
        seenset.add(h)
        seen.append(h)
        try:
            tx = rpc("eth_getTransactionByHash", [h])
        except Exception:  # noqa: BLE001
            errors += 1
            ex("rpc_tx")
            continue
        if not tx:
            ex("no_tx")
            continue
        frm = (tx.get("from") or "").lower()
        to = (tx.get("to") or "").lower()
        if frm != EARNER:
            ex("sender_not_earner")
            continue
        if to != TARGET:
            ex("other_target")
            continue
        sel = (tx.get("input") or "0x")[:10].lower()
        selc[sel] = selc.get(sel, 0) + 1
        try:
            rc = rpc("eth_getTransactionReceipt", [h])
        except Exception:  # noqa: BLE001
            errors += 1
            ex("rpc_receipt")
            continue
        if not rc:
            ex("no_receipt")
            continue
        if int(rc.get("status") or "0x0", 16) != 1:
            ex("reverted")
            continue
        txs_checked += 1
        gas_used = int(rc.get("gasUsed") or "0x0", 16)
        gp = int(rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
        deltas = token_deltas(rc, EARNER)
        if not deltas:
            ex("no_token_flow")
            continue
        tokens_seen += len(deltas)
        missing = ["polygon:" + t for t in deltas if ("polygon:" + t) not in px_cache]
        if missing:
            for k, v in prices(missing).items():
                px_cache[k] = v
            state["px"] = px_cache
        if [t for t in deltas if ("polygon:" + t) not in px_cache]:
            ex("unpriced")
            continue
        if not nat:
            ex("no_native_price")
            continue
        spent = 0.0
        got_usd = 0.0
        for t, dv in deltas.items():
            p, d = px_cache["polygon:" + t]
            usd = dv / float(10 ** d) * p
            if usd >= 0:
                got_usd += usd
            else:
                spent += -usd
            priced_flows += 1
        gas_usd = gas_used * gp / 1e18 * nat
        net = got_usd - spent - gas_usd
        opp += 1
        net_sum += net
        if net > 0:
            pos += 1
        recent_net.append(round(net, 6))
        races.append({"tx": h, "race": "unknown", "detect_block": head,
                      "winner_block": int(rc.get("blockNumber") or "0x0", 16),
                      "winner_tx_index": int(tx.get("transactionIndex") or "0x0", 16),
                      "selector": sel, "net_usd": round(net, 6)})

    state["seen"] = seen[-SEEN_MAX:]
    state["selectors"] = selc
    cum = state.setdefault("cum", {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0})
    cum["opportunities"] += opp
    cum["est_net_usd"] = round(cum["est_net_usd"] + net_sum, 6)
    cum["positive"] += pos
    cum["errors"] += errors

    return {
        "opportunities": opp,
        "est_net_usd": round(net_sum, 6),
        "positive": pos,
        "errors": errors,
        "chain": "polygon",
        "earner": EARNER,
        "target": TARGET,
        "head": head,
        "range": [start, head],
        "logs": logs_n,
        "txs_unique": len(hashes),
        "txs_new": len(todo),
        "txs_checked": txs_checked,
        "priced_flows": priced_flows,
        "tokens_seen": tokens_seen,
        "native_price_usd": nat,
        "selectors_seen": selc,
        "recent_net_usd": recent_net[-10:],
        "races": races[-5:],
        "won": 0,
        "lost": 0,
        "unknown": len(races),
        "speed_race": "no",
        "excluded": excluded,
        "cum": cum,
        "sec": round(time.time() - t0, 2),
    }

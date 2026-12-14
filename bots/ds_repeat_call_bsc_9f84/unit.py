"""ds_repeat_call_bsc_9f84 — bsc の稼ぎ手 0x9f842adb… の往復手口を paper で測る（自己完結）。

まねる相手: notes/earners/bsc-0x9f842adb.md
  送信者    0x9f842adbf9c98c6bff81c8f3b8f79836df32f7e7
  呼び出し先 0x2fba633d7b9bfe947cfa7d2d86aef05014b41024（selector 0x50e003be / 0x65b0433d）
測り方: 直近ブロックの Transfer ログ（from=相手 / to=相手）から相手の取引を拾い、
receipt の ERC20 純増×実価格 − 実測ガス − ネイティブ支払い で純益を出す。
同じ calldata を eth_call（gasPrice を付けない）で試し、まだ通るかも測る。取引はしない。
"""
import itertools
import time

import requests

INTERVAL_SEC = 300
ENABLED = True

CALLER = "ds_repeat_call_bsc_9f84"
RELAY = "http://127.0.0.1:8545/paper/bsc"
CHAIN = "bsc"
EARNER = "0x9f842adbf9c98c6bff81c8f3b8f79836df32f7e7"
TARGET = "0x2fba633d7b9bfe947cfa7d2d86aef05014b41024"
LOOKBACK = 1200
CHUNK = 200
MAX_TX = 15
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def _pad(addr):
    return "0x" + "0" * 24 + addr[2:].lower()


TOPICS_FROM = [TRANSFER, _pad(EARNER)]
TOPICS_TO = [TRANSFER, None, _pad(EARNER)]
HEADERS = {"X-QD-Caller": CALLER}
_IDS = itertools.count(1)


def rpc(method, params):
    r = requests.post(RELAY, headers=HEADERS,
                      json={"jsonrpc": "2.0", "id": next(_IDS), "method": method, "params": params},
                      timeout=25)
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result") if isinstance(j, dict) else None


def token_prices(addrs):
    out = {}
    addrs = [a.lower() for a in addrs]
    for i in range(0, len(addrs), 25):
        part = addrs[i:i + 25]
        url = "https://coins.llama.fi/prices/current/" + ",".join("%s:%s" % (CHAIN, a) for a in part)
        try:
            j = requests.get(url, timeout=20).json()
        except Exception:  # noqa: BLE001
            continue
        for k, v in (j.get("coins") or {}).items():
            a = k.split(":")[-1].lower()
            try:
                p = float(v.get("price") or 0)
                d = int(v.get("decimals", 18))
                c = float(v.get("confidence", 1))
            except Exception:  # noqa: BLE001
                continue
            if p > 0 and c >= 0.5:
                out[a] = (p, d)
    return out


def native_price():
    for key in ("coingecko:binancecoin", "bsc:0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"):
        try:
            j = requests.get("https://coins.llama.fi/prices/current/" + key, timeout=15).json()
            p = float(((j.get("coins") or {}).get(key) or {}).get("price") or 0)
            if p > 0:
                return p
        except Exception:  # noqa: BLE001
            continue
    return 0.0


def step(state):
    state = state if isinstance(state, dict) else {}
    errors = 0
    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "reason": "no_head"}

    seen = set(state.get("seen") or [])
    since = int(state.get("since") or 0) or (head - LOOKBACK + 1)
    if since > head or (head - since + 1) > LOOKBACK:
        since = head - LOOKBACK + 1

    hashes = []
    b = since
    while b <= head:
        e = min(b + CHUNK - 1, head)
        for topics in (TOPICS_FROM, TOPICS_TO):
            try:
                logs = rpc("eth_getLogs", [{"fromBlock": hex(b), "toBlock": hex(e), "topics": topics}]) or []
            except Exception:  # noqa: BLE001
                errors += 1
                continue
            for lg in logs:
                th = (lg.get("transactionHash") or "").lower()
                if th and th not in hashes and th not in seen:
                    hashes.append(th)
        b = e + 1

    rows = []
    excluded = {"sender_not_earner": 0, "pending": 0, "unpriced": 0}
    for th in hashes[:MAX_TX]:
        try:
            tx = rpc("eth_getTransactionByHash", [th])
            rc = rpc("eth_getTransactionReceipt", [th])
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not tx or not rc:
            continue
        if (tx.get("from") or "").lower() != EARNER:
            excluded["sender_not_earner"] += 1
            continue
        if not rc.get("blockNumber"):
            excluded["pending"] += 1
            continue
        delta, tokens = {}, set()
        for lg in rc.get("logs") or []:
            tp = lg.get("topics") or []
            if len(tp) < 3 or (tp[0] or "").lower() != TRANSFER:
                continue
            try:
                amt = int(lg.get("data") or "0x0", 16)
            except Exception:  # noqa: BLE001
                continue
            tok = (lg.get("address") or "").lower()
            frm = ("0x" + tp[1][-40:]).lower()
            to = ("0x" + tp[2][-40:]).lower()
            if frm == EARNER:
                delta[tok] = delta.get(tok, 0) - amt
                tokens.add(tok)
            if to == EARNER:
                delta[tok] = delta.get(tok, 0) + amt
                tokens.add(tok)
        rows.append({"tx": th, "txobj": tx, "rc": rc, "delta": delta, "tokens": tokens,
                     "block": int(rc["blockNumber"], 16)})

    all_tokens = set()
    for r in rows:
        all_tokens |= r["tokens"]
    pr = token_prices(all_tokens) if all_tokens else {}
    nat = native_price()

    opportunities, est, positive, sim_ok, sim_tried = 0, 0.0, 0, 0, 0
    controls, races = [], []
    for r in rows:
        in_usd = out_usd = 0.0
        priced = True
        for tok, raw in r["delta"].items():
            p = pr.get(tok)
            if not p:
                priced = False
                continue
            usd = abs(raw) / float(10 ** p[1]) * p[0]
            if raw >= 0:
                in_usd += usd
            else:
                out_usd += usd
        try:
            gas_used = int(r["rc"].get("gasUsed") or "0x0", 16)
            gp = int(r["rc"].get("effectiveGasPrice") or r["txobj"].get("gasPrice") or "0x0", 16)
        except Exception:  # noqa: BLE001
            gas_used, gp = 0, 0
        gas_usd = gas_used * gp / 1e18 * nat
        try:
            val_wei = int(r["txobj"].get("value") or "0x0", 16)
        except Exception:  # noqa: BLE001
            val_wei = 0
        val_usd = val_wei / 1e18 * nat
        if not priced or not r["delta"]:
            excluded["unpriced"] += 1
            continue
        net = in_usd - out_usd - gas_usd - val_usd
        opportunities += 1
        est += net
        if net > 0:
            positive += 1
        c = {"tx": r["tx"], "block": r["block"], "in_usd": round(in_usd, 6),
             "out_usd": round(out_usd, 6), "gas_usd": round(gas_usd, 6),
             "value_usd": round(val_usd, 6), "net_usd": round(net, 6)}
        if sim_tried < 5:
            sim_tried += 1
            to = r["txobj"].get("to")
            if to:
                call = {"from": EARNER, "to": to, "data": r["txobj"].get("input") or "0x"}
                if val_wei:
                    call["value"] = hex(val_wei)
                try:
                    rpc("eth_call", [call, "latest"])
                    sim_ok += 1
                    c["sim_ok"] = True
                except Exception:  # noqa: BLE001
                    c["sim_ok"] = False
        controls.append(c)
        races.append({"tx": r["tx"], "detect_block": head, "winner_block": r["block"],
                      "race": "unknown", "est_net_usd": round(net, 6)})

    state["since"] = head + 1
    state["seen"] = (list(seen) + hashes)[-800:]

    return {
        "opportunities": opportunities,
        "est_net_usd": round(est, 6),
        "positive": positive,
        "errors": errors,
        "head": head,
        "range": [head, since],
        "logs": len(hashes),
        "txs_checked": len(rows),
        "priced_txs": opportunities,
        "positive_txs": positive,
        "sim_ok": sim_ok,
        "native_price_usd": nat,
        "earner": EARNER,
        "target": TARGET,
        "controls": controls[-10:],
        "races": races[-10:],
        "excluded": excluded,
        "sec": round(time.time() - state.get("t0", time.time()), 3) if state.get("t0") else None,
    }

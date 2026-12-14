"""ds_repeat_call_polygon_afd2（fix）：polygon の確認済み稼ぎ手 0xafd2e429 を影で測る。

これまでの版は「送信者(tx.from)が稼ぎ手と一致する取引」だけを数えていたため、
稼ぎ手が bot 契約（別 EOA が送信）で動く場合に毎回 0 件（excluded sender_not_earner）になっていた。
本版は送信者を問わず、稼ぎ手アドレス宛の ERC20 入出を Transfer ログで測り、
llama の実価格で評価し、実測ガスを引いて 1 取引ごとの純益を出す（別プール/呼び出し元へ広げる）。
根拠：notes/earners/polygon-0xafd2e429.md（address 0xafd2e429262bc62dbecd7f497a003944533383fc、
       呼び出し先 0x25a4b842cb200e9148ff5a11babf80488c8d8b07、selector 0xd9f0f7f5）。
自己完結（他の bot を import しない）。
"""
import time

import requests

INTERVAL_SEC = 300
ENABLED = True

RELAY = "http://127.0.0.1:8545/paper/polygon"
CALLER = "ds_repeat_call_polygon_afd2"
CHAIN = "polygon"
EARNER = "0xafd2e429262bc62dbecd7f497a003944533383fc"
TARGET = "0x25a4b842cb200e9148ff5a11babf80488c8d8b07"
METHOD = "selector 0xd9f0f7f5 (repeat call -> 0x25a4b842)"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
LLAMA = "https://coins.llama.fi/prices/current/"
WPOL = "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"
MAX_WINDOW = 230   # polygon 提供元の getLogs 上限を避ける
MAX_TX = 40        # 1 step で採点する取引の上限
MIN_NET = 0.05     # 機会とみなす純益(USD)


def _rpc(method, params):
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=25)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"].get("message", "rpc error")))
    return j["result"]


def _pad(addr):
    return "0x" + "0" * 24 + addr.lower().replace("0x", "")


def _logs(topics, frm, to):
    return _rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "topics": topics}])


def _price(tokens):
    out = {}
    tokens = [t for t in tokens if t]
    if not tokens:
        return out
    coins = ",".join(f"{CHAIN}:{t}" for t in tokens)
    try:
        data = requests.get(LLAMA + coins, timeout=20).json().get("coins", {})
    except Exception:
        return out
    for t in tokens:
        d = data.get(f"{CHAIN}:{t}")
        if d and d.get("price") is not None:
            out[t.lower()] = (float(d["price"]), int(d.get("decimals", 18)))
    return out


def step(state):
    errors = 0
    opp = pos = 0
    net_sum = 0.0
    races = []
    won = lost = unknown = 0
    txs_checked = 0
    excluded = {"unpriced": 0, "not_positive": 0, "small": 0}

    try:
        head = int(_rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "chain": CHAIN, "earner": EARNER, "method": METHOD, "note": "blockNumber failed"}

    frm = int(state.get("next_block", head - MAX_WINDOW))
    if head - frm > MAX_WINDOW:
        frm = head - MAX_WINDOW
    if frm < 0:
        frm = 0
    if frm >= head:
        return {"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "chain": CHAIN, "earner": EARNER, "head": head, "method": METHOD, "note": "no new blocks"}
    to = head

    try:
        incoming = _logs([TRANSFER, None, _pad(EARNER)], frm, to)
    except Exception:
        incoming = []
        errors += 1
    try:
        outgoing = _logs([TRANSFER, _pad(EARNER)], frm, to)
    except Exception:
        outgoing = []
        errors += 1

    per_tx = {}
    for lg in incoming:
        tx = lg["transactionHash"].lower()
        tok = lg["address"].lower()
        amt = int(lg["data"], 16)
        e = per_tx.setdefault(tx, {"block": int(lg["blockNumber"], 16), "tokens": {}})
        e["tokens"][tok] = e["tokens"].get(tok, 0) + amt
    for lg in outgoing:
        tx = lg["transactionHash"].lower()
        tok = lg["address"].lower()
        amt = int(lg["data"], 16)
        e = per_tx.setdefault(tx, {"block": int(lg["blockNumber"], 16), "tokens": {}})
        e["tokens"][tok] = e["tokens"].get(tok, 0) - amt

    tokens = set()
    for d in per_tx.values():
        for tok, amt in d["tokens"].items():
            if amt != 0:
                tokens.add(tok)
    prices = _price(list(tokens))
    nprice = _price([WPOL]).get(WPOL, (0.0, 18))[0]

    processed = 0
    for tx, d in per_tx.items():
        if processed >= MAX_TX:
            break
        gross = 0.0
        priced_any = False
        for tok, amt in d["tokens"].items():
            if tok in prices:
                p, dec = prices[tok]
                gross += amt / (10 ** dec) * p
                priced_any = True
        if not priced_any:
            excluded["unpriced"] += 1
            continue
        processed += 1
        txs_checked += 1
        gas_usd = 0.0
        try:
            rc = _rpc("eth_getTransactionReceipt", [tx])
            if rc:
                gas = int(rc["gasUsed"], 16)
                gp = int(rc.get("effectiveGasPrice", "0x0"), 16)
                gas_usd = gas * gp / 1e18 * nprice
        except Exception:
            errors += 1
        net = gross - gas_usd
        if net <= 0:
            excluded["not_positive"] += 1
            continue
        if net < MIN_NET:
            excluded["small"] += 1
            continue
        opp += 1
        pos += 1
        net_sum += net
        if d["block"] < head:
            race = "lost"
            lost += 1
        else:
            race = "unknown"
            unknown += 1
        if len(races) < 20:
            races.append({"tx": tx, "race": race, "detect_block": head,
                          "winner_block": d["block"], "net_usd": round(net, 6)})

    state["next_block"] = to + 1
    cum = state.setdefault("cum", {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0})
    cum["opportunities"] += opp
    cum["est_net_usd"] = round(cum["est_net_usd"] + net_sum, 6)
    cum["positive"] += pos
    cum["errors"] += errors

    return {
        "errors": errors,
        "opportunities": opp,
        "est_net_usd": round(net_sum, 6),
        "positive": pos,
        "chain": CHAIN,
        "earner": EARNER,
        "target": TARGET,
        "method": METHOD,
        "head": head,
        "range": [frm, to],
        "txs_checked": txs_checked,
        "tokens_seen": len(prices),
        "native_price_usd": round(nprice, 6),
        "races": races,
        "won": won,
        "lost": lost,
        "unknown": unknown,
        "excluded": excluded,
        "cum": cum,
    }

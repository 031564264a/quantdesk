"""ds_copy_call_bsc（runner の単位）：BSC の稼ぎ手 0x0a0f9f7b が繰り返し呼ぶ契約
0x278d858f05b94576c1e6f73285886876ff6ef8d2（selector 0x0dac3134）の呼び出しをまねる copy-call。

まねる相手（notes/earners/bsc-0x0a0f9f7b.md）:
  送信者 0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126 が 24h に 4 回、平均 1.2 USD の利益。
  呼び出し先 0x278d858f05b94576c1e6f73285886876ff6ef8d2、selector 0x0dac3134。

手口: 対象契約/selector への送信を拾い、同じ calldata を latest で eth_call して
「まだ成立する（won）／もう成立しない（lost）」を測る。成立時だけ、元送信者の両側 ERC20 純増
（llama 実価格・小数桁）−ネイティブ支払い−実測ガスを純益として数える。無料受け取り・片側のみは機会にしない。
固定対照 2 取引で経路（tx→receipt→価格→再現）を毎回確かめる。自己完結。
"""
import time
from collections import defaultdict

import requests

INTERVAL_SEC = 300
ENABLED = True
RELAY = "http://127.0.0.1:8545/paper/bsc"
CALLER = "ds_copy_call_bsc"
TARGET = "0x278d858f05b94576c1e6f73285886876ff6ef8d2"
SELECTOR = "0x0dac3134"
NATIVE_PRICE_COIN = "coingecko:binancecoin"
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
CONTROL_TXS = [
    "0xe6d8ba1c2637a826b8d6e12ab27a7b4482820bd68527b573c5af769d43a49838",
    "0xd53dd470ea7490823d591374d6e11841d39fbe4b3de37f399ad9be21edf37e67",
]
MAX_SCAN = 60
_id = [0]


def rpc(method, params):
    _id[0] += 1
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": _id[0], "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=20)
    j = r.json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def llama_prices(coords):
    if not coords:
        return {}
    try:
        r = requests.get("https://coins.llama.fi/prices/current/" + ",".join(coords), timeout=20)
        return (r.json() or {}).get("coins", {})
    except Exception:
        return {}


def eval_one(tx_hash, tx, bnb):
    out = {"tx": tx_hash, "step_tx": "ok", "step_receipt": "", "step_priced": "",
           "net_usd": None, "replay": "", "two_sided": False, "sender": None,
           "selector": None, "to": None}
    if tx is None:
        try:
            tx = rpc("eth_getTransactionByHash", [tx_hash])
        except Exception:
            out["step_tx"] = "rpc_fail"
            return out
        if not tx:
            out["step_tx"] = "missing"
            return out
    sender = (tx.get("from") or "").lower()
    to = (tx.get("to") or "").lower()
    data = tx.get("input") or "0x"
    out["sender"] = sender
    out["to"] = to
    out["selector"] = data[:10]
    try:
        rc = rpc("eth_getTransactionReceipt", [tx_hash])
    except Exception:
        out["step_receipt"] = "rpc_fail"
        return out
    if not rc:
        out["step_receipt"] = "missing"
        return out
    try:
        status = int(rc.get("status", "0x1"), 16)
    except Exception:
        status = 1
    if status != 1:
        out["step_receipt"] = "reverted"
        return out
    try:
        gas_used = int(rc["gasUsed"], 16)
        gas_price = int(rc.get("effectiveGasPrice") or rc.get("gasPrice") or "0x0", 16)
    except Exception:
        out["step_receipt"] = "gas_missing"
        return out
    out["step_receipt"] = "ok"
    gas_wei = gas_used * gas_price
    dec = defaultdict(int)
    tokens = set()
    for lg in rc.get("logs", []):
        tp = lg.get("topics") or []
        if len(tp) == 3 and tp[0].lower() == TRANSFER_TOPIC:
            tok = lg["address"].lower()
            try:
                frm = "0x" + tp[1][-40:].lower()
                dst = "0x" + tp[2][-40:].lower()
                val = int(lg.get("data", "0x0"), 16)
            except Exception:
                continue
            tokens.add(tok)
            if dst == sender:
                dec[tok] += val
            if frm == sender:
                dec[tok] -= val
    try:
        val_wei = int(tx.get("value", "0x0"), 16)
    except Exception:
        val_wei = 0
    coords = [f"bsc:{t}" for t in tokens]
    pr = llama_prices(coords + [NATIVE_PRICE_COIN])
    if bnb is None:
        bnb = (pr.get(NATIVE_PRICE_COIN) or {}).get("price")
    net_usd = 0.0
    priced_tokens = 0
    for tok in tokens:
        c = pr.get(f"bsc:{tok}")
        if not c or c.get("price") is None:
            continue
        price = c["price"]
        decimals = c.get("decimals")
        if not isinstance(decimals, int):
            decimals = 18
        net_usd += dec[tok] / (10 ** decimals) * price
        priced_tokens += 1
    if val_wei and bnb:
        net_usd -= val_wei / 1e18 * bnb
    if bnb:
        net_usd -= gas_wei / 1e18 * bnb
    if priced_tokens == 0 and not (bnb and (val_wei or gas_wei)):
        out["step_priced"] = "no_price"
        return out
    out["step_priced"] = "ok"
    paid_call = (val_wei > 0) or any(d < 0 for d in dec.values())
    received = any(d > 0 for d in dec.values())
    out["two_sided"] = bool(paid_call and received)
    out["net_usd"] = round(net_usd, 6)
    call_obj = {"from": sender, "to": to, "data": data}
    if val_wei:
        call_obj["value"] = hex(val_wei)
    try:
        rpc("eth_call", [call_obj, "latest"])
        out["replay"] = "won"
    except Exception:
        out["replay"] = "lost"
    return out


def step(state):
    t0 = time.time()
    errors = 0
    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "phase": "head_fail"}

    bnb = (llama_prices([NATIVE_PRICE_COIN]).get(NATIVE_PRICE_COIN) or {}).get("price")

    from_bn = max(head - MAX_SCAN + 1, 1)
    diag = {"requested": 0, "ok": 0, "failed": 0, "txs_inspected": 0, "matched": 0}
    candidates = {}
    for bn in range(from_bn, head + 1):
        if time.time() - t0 > 42:
            break
        diag["requested"] += 1
        try:
            blk = rpc("eth_getBlockByNumber", [hex(bn), True])
        except Exception:
            diag["failed"] += 1
            errors += 1
            continue
        if not blk or "transactions" not in blk:
            diag["failed"] += 1
            continue
        diag["ok"] += 1
        for tx in blk["transactions"]:
            diag["txs_inspected"] += 1
            to_l = (tx.get("to") or "").lower()
            data = tx.get("input") or "0x"
            if to_l == TARGET or data[:10].lower() == SELECTOR:
                h = tx.get("hash")
                if h and h.lower() not in candidates:
                    diag["matched"] += 1
                    candidates[h.lower()] = (h, bn, tx)

    controls = []
    for h in CONTROL_TXS:
        r = eval_one(h, None, bnb)
        r["control"] = True
        controls.append(r)

    rows = []
    races = []
    opps = 0
    net = 0.0
    pos = 0
    ctrl_set = set(c.lower() for c in CONTROL_TXS)
    for h_l, (h, bn, tx) in candidates.items():
        if h_l in ctrl_set:
            continue
        r = eval_one(h, tx, bnb)
        r["block"] = bn
        r["control"] = False
        rows.append(r)
        if r.get("replay") == "won" and r.get("two_sided") and r.get("net_usd") is not None and r["net_usd"] > 0:
            opps += 1
            net += r["net_usd"]
            pos += 1
            races.append({"tx": h, "race": "unknown", "detect_block": bn,
                          "winner_block": None, "winner_tx_index": None,
                          "reason": "copy-call: 自分の送信はしていない（再現成功のみ）"})

    ctrl_ok = sum(1 for c in controls
                  if c.get("step_tx") == "ok" and c.get("step_receipt") == "ok" and c.get("step_priced") == "ok")
    state["last_head"] = head
    return {
        "errors": errors,
        "opportunities": opps,
        "est_net_usd": round(net, 6),
        "positive": pos,
        "head": head,
        "scan": {"from": from_bn, "to": head, **diag, "sec": round(time.time() - t0, 2)},
        "controls": controls,
        "controls_evaluated_ok": ctrl_ok,
        "rows": rows[:20],
        "races": races,
        "bnb_usd": bnb,
        "rule": "copy-call: 対象契約/selector 0x0dac3134 の送信を拾い、同じ calldata を latest で eth_call。won=まだ成立、lost=もう成立しない。機会=won かつ両側（支払い＋受取）かつ純増>0。純益=元送信者の両側 ERC20 純増（llama 実価格・小数桁）−ネイティブ支払い−実測ガス。無料受け取り・片側のみは機会にしない。"
    }

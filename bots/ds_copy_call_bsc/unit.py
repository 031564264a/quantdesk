"""ds_copy_call_bsc（fix）：BSC の稼ぎ手 3 人の手口（同じ to・同じ selector）をまねる。

getLogs を 1 回 200 ブロック以内の窓に分け、state に進捗を持つ（BSC の無料提供元は直近 250 ブロック制限）。
利益は receipt から実測：稼ぎ手宛 ERC20 純増×llama 実価格 − tx.value×BNB 実価格 − 実測ガス。自己完結。
"""
import time

import requests

INTERVAL_SEC = 300
ENABLED = True
NAME = "ds_copy_call_bsc"
RELAY = "http://127.0.0.1:8545/research/bsc"
HEADERS = {"X-QD-Caller": NAME}
WINDOW = 200          # getLogs の窓（BSC の 250 ブロック制限より小さい）
MAX_WINDOWS = 2       # 1 step で進める窓の数（60 秒以内）
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
BNB = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"
EARNERS = [
    {"address": "0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126",
     "contract": "0x278d858f05b94576c1e6f73285886876ff6ef8d2", "selector": "0x0dac3134"},
    {"address": "0x9f842adbf9c98c6bff81c8f3b8f79836df32f7e7",
     "contract": "0x2fba633d7b9bfe947cfa7d2d86aef05014b41024", "selector": "0x50e003be"},
    {"address": "0xe7cd22dd19f5738b49232152933c85cf585bb873",
     "contract": "0xe2fa480bd15c45574ccd3e7d6c95dd911bc7a238", "selector": "0x67656e33"},
]


def rpc(method, params):
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=HEADERS, timeout=25)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def decimals(tok, state):
    cache = state.setdefault("tok_decimals", {})
    if tok in cache:
        return cache[tok]
    try:
        r = rpc("eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"])
        d = int(r, 16) if r and r != "0x" else 18
    except Exception:  # noqa: BLE001
        d = 18
    cache[tok] = d
    return d


def prices_for(tokens, state):
    if not tokens:
        return {}
    cache = state.setdefault("price_cache", {})
    now = int(time.time())
    out, need = {}, []
    for t in tokens:
        c = cache.get(t)
        if c and now - c[0] < 600:
            out[t] = c[1]
        else:
            need.append(t)
    if need:
        keys = ",".join("bsc:" + t.lower() for t in need)
        try:
            j = requests.get("https://coins.llama.fi/prices/current/" + keys, timeout=20).json()
            for k, v in (j.get("coins") or {}).items():
                if v.get("confidence", 0) < 0.9:
                    continue
                addr = k.split(":", 1)[1].lower()
                out[addr] = v["price"]
                cache[addr] = (now, v["price"])
        except Exception:  # noqa: BLE001
            pass
    if BNB in out:
        out["native"] = out[BNB]
    elif BNB in cache:
        out["native"] = cache[BNB][1]
    return out


def net_usd(receipt, earner, value_wei, state):
    e = earner.lower()
    deltas = {}
    for lg in receipt.get("logs") or []:
        tp = lg.get("topics") or []
        if len(tp) < 3 or tp[0].lower() != TRANSFER:
            continue
        frm = "0x" + tp[1][-40:]
        to = "0x" + tp[2][-40:]
        amt = int(lg.get("data", "0x") or "0x0", 16)
        tok = lg["address"].lower()
        if frm == e:
            deltas[tok] = deltas.get(tok, 0) - amt
        elif to == e:
            deltas[tok] = deltas.get(tok, 0) + amt
    if not deltas:
        return None
    px = prices_for(set(deltas) | {BNB}, state)
    total = 0.0
    for tok, d in deltas.items():
        p = px.get(tok)
        if p is None:
            return None
        total += d / (10 ** decimals(tok, state)) * p
    npx = px.get("native")
    if npx is None:
        return None
    total -= value_wei / 1e18 * npx
    gas_used = int(receipt.get("gasUsed", "0x0") or "0x0", 16)
    gas_price = int(receipt.get("effectiveGasPrice", "0x0") or "0x0", 16)
    total -= gas_used * gas_price / 1e18 * npx
    return total


def step(state):
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0,
           "windows_ok": 0, "windows_err": 0, "txs_seen": 0, "copies": 0, "latest": []}
    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        res["errors"] += 1
        return res
    start = state.get("next_block")
    if not isinstance(start, int) or start > head or start < head - 20 * WINDOW:
        start = max(0, head - 2 * WINDOW)
    seen = state.setdefault("seen_tx", [])
    seen_set = set(seen)
    cursor = start
    for _ in range(MAX_WINDOWS):
        if cursor > head:
            break
        end = min(cursor + WINDOW - 1, head)
        for earn in EARNERS:
            try:
                logs = rpc("eth_getLogs", [{"address": earn["address"],
                                            "fromBlock": hex(cursor), "toBlock": hex(end)}]) or []
                res["windows_ok"] += 1
            except Exception:  # noqa: BLE001
                res["windows_err"] += 1
                res["errors"] += 1
                continue
            for lg in logs:
                txh = lg.get("transactionHash")
                if not txh or txh in seen_set:
                    continue
                res["txs_seen"] += 1
                try:
                    tx = rpc("eth_getTransactionByHash", [txh])
                except Exception:  # noqa: BLE001
                    res["errors"] += 1
                    continue
                if not tx:
                    continue
                if (tx.get("from") or "").lower() != earn["address"].lower():
                    continue
                if (tx.get("to") or "").lower() != earn["contract"].lower():
                    continue
                inp = (tx.get("input") or "").lower()
                if not inp.startswith(earn["selector"]):
                    continue
                try:
                    rc = rpc("eth_getTransactionReceipt", [txh])
                except Exception:  # noqa: BLE001
                    res["errors"] += 1
                    continue
                if not rc or rc.get("status") not in ("0x1", 1):
                    continue
                nu = net_usd(rc, earn["address"], int(tx.get("value", "0x0") or "0x0", 16), state)
                if nu is None:
                    continue
                res["opportunities"] += 1
                res["copies"] += 1
                res["est_net_usd"] += nu
                if nu > 0:
                    res["positive"] += 1
                seen.append(txh)
                seen_set.add(txh)
                if len(res["latest"]) < 10:
                    res["latest"].append({"tx": txh, "earner": earn["address"],
                                          "block": int(tx.get("blockNumber", "0x0") or "0x0", 16),
                                          "net_usd": round(nu, 4)})
        cursor = end + 1
    state["next_block"] = cursor
    state["seen_tx"] = seen[-2000:]
    res["est_net_usd"] = round(res["est_net_usd"], 6)
    res["head"] = head
    res["range"] = [start, cursor - 1]
    return res

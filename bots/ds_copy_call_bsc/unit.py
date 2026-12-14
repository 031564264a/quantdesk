"""ds_copy_call_bsc（fix 2026-12-14）：BSC の稼ぎ手 0x0a0f9f7b…（対象 0x278d858f…、selector 0x0dac3134）の手口をまねる。

根拠：notes/earners/bsc-0x0a0f9f7b.md（本物と確認済み・plausible・両側決済 12/12 プラス、中央値 +0.0348 ドル/件、合計 +1.46）。
対象コントラクトのログを 200 ブロック窓（BSC の getLogs は直近 250 ブロック制限）で拾って稼ぎ手の取引を見つけ、
receipt の ERC20 Transfer から送信者宛の純増を llama 実価格で評価し、実測ガスを引いた純益を出す。
同じ calldata を eth_call（gasPrice なし）で再生して「コピーできるか」を測る。自己完結。取引は送らない。
"""
import requests

INTERVAL_SEC = 300
ENABLED = True

RELAY = "http://127.0.0.1:8545/paper/bsc"
CALLER = "ds_copy_call_bsc"
EARNER = "0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126"
TARGET = "0x278d858f05b94576c1e6f73285886876ff6ef8d2"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
MAX_WINDOW = 200
WINDOWS_PER_STEP = 1
ZERO = "0x" + "0" * 40
WBNB = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"


def rpc(method, params, timeout=25):
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def llama(ids):
    if not ids:
        return {}
    try:
        j = requests.get("https://coins.llama.fi/prices/current/" + ",".join(ids), timeout=20).json()
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for k, v in (j.get("coins") or {}).items():
        try:
            out[k.split(":", 1)[1].lower()] = float(v["price"])
        except Exception:  # noqa: BLE001
            pass
    return out


def decimals_of(tok, cache):
    t = tok.lower()
    if t in cache:
        return cache[t]
    d = 18
    try:
        r = rpc("eth_call", [{"to": t, "data": "0x313ce567"}, "latest"], timeout=15)
        if r and r != "0x":
            d = int(r, 16)
        if d < 0 or d > 36:
            d = 18
    except Exception:  # noqa: BLE001
        d = 18
    cache[t] = d
    return d


def step(state):
    errors = 0
    opps = 0
    net_sum = 0.0
    positive = 0
    details = []
    prices = state.setdefault("prices", {})
    dec = state.setdefault("dec", {})
    seen = state.setdefault("seen", [])
    seen_set = set(seen)

    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "reason": "head_fail"}

    cur = state.get("cursor")
    if cur is None or cur > head:
        cur = head - MAX_WINDOW + 1
    if cur < 0:
        cur = 0
    logs = []
    windows = 0
    while cur <= head and windows < WINDOWS_PER_STEP:
        to = min(cur + MAX_WINDOW - 1, head)
        try:
            got = rpc("eth_getLogs", [{"address": TARGET, "fromBlock": hex(cur), "toBlock": hex(to)}])
            logs.extend(got or [])
            cur = to + 1
            windows += 1
        except Exception:  # noqa: BLE001
            mid = (cur + to) // 2
            if mid <= cur:
                errors += 1
                cur = to + 1
                windows += 1
                continue
            try:
                got = rpc("eth_getLogs", [{"address": TARGET, "fromBlock": hex(cur), "toBlock": hex(mid)}])
                logs.extend(got or [])
                cur = mid + 1
                windows += 1
            except Exception:  # noqa: BLE001
                errors += 1
                cur = to + 1
                windows += 1
    if cur > head:
        cur = head - MAX_WINDOW + 1
    state["cursor"] = cur

    hashes = []
    for lg in logs:
        th = (lg.get("transactionHash") or "").lower()
        if th and th not in seen_set and th not in hashes:
            hashes.append(th)
    hashes = hashes[-6:]

    earner_txs = []
    for th in hashes:
        try:
            rc = rpc("eth_getTransactionReceipt", [th], timeout=25)
            tx = rpc("eth_getTransactionByHash", [th], timeout=25)
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not rc or not tx:
            continue
        seen_set.add(th)
        seen.append(th)
        if (tx.get("to") or "").lower() != TARGET:
            continue
        if (tx.get("from") or "").lower() != EARNER:
            continue
        earner_txs.append((th, tx, rc))
    state["seen"] = seen[-400:]

    if "bnb" not in prices and "wbnb" not in prices:
        b = llama(["bsc:" + ZERO, "bsc:" + WBNB])
        if ZERO in b:
            prices["bnb"] = b[ZERO]
        if WBNB in b:
            prices["wbnb"] = b[WBNB]
    bnb_price = prices.get("bnb") or prices.get("wbnb") or 0.0

    txs_info = []
    tok_need = set()
    for th, tx, rc in earner_txs:
        ins, outs = {}, {}
        for lg in rc.get("logs") or []:
            topics = lg.get("topics") or []
            if len(topics) < 3 or (topics[0] or "").lower() != TRANSFER:
                continue
            try:
                f = "0x" + (topics[1] or "")[-40:].lower()
                t = "0x" + (topics[2] or "")[-40:].lower()
                val = int(lg.get("data") or "0x0", 16)
            except Exception:  # noqa: BLE001
                continue
            if val <= 0:
                continue
            tok = (lg.get("address") or "").lower()
            if f == EARNER:
                outs[tok] = outs.get(tok, 0) + val
            if t == EARNER:
                ins[tok] = ins.get(tok, 0) + val
        for tok in list(ins) + list(outs):
            if tok not in prices:
                tok_need.add(tok)
        txs_info.append({"hash": th, "tx": tx, "rc": rc, "ins": ins, "outs": outs})

    if tok_need:
        got = llama(["bsc:" + t for t in sorted(tok_need)])
        for k, v in got.items():
            prices[k.lower()] = v

    for ti in txs_info:
        th = ti["hash"]
        tx = ti["tx"]
        rc = ti["rc"]
        wb = int(rc.get("blockNumber") or "0x0", 16)
        gas_used = int(rc.get("gasUsed") or "0x0", 16)
        gp = rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
        gas_usd = (gas_used * int(gp, 16) / 1e18) * bnb_price

        in_usd = 0.0
        out_usd = 0.0
        unpriced = False
        for tok, amt in ti["ins"].items():
            p = prices.get(tok)
            if p is None:
                unpriced = True
                continue
            in_usd += (amt / (10 ** decimals_of(tok, dec))) * p
        for tok, amt in ti["outs"].items():
            p = prices.get(tok)
            if p is None:
                unpriced = True
                continue
            out_usd += (amt / (10 ** decimals_of(tok, dec))) * p

        call = {"from": EARNER, "to": TARGET, "data": tx.get("input") or "0x"}
        if tx.get("value") and tx["value"] not in ("0x0", "0x"):
            call["value"] = tx["value"]
        sim_ok = False
        try:
            rpc("eth_call", [call, "latest"], timeout=25)
            sim_ok = True
        except Exception:  # noqa: BLE001
            try:
                rpc("eth_call", [call, "latest", {EARNER: {"balance": hex(10 ** 20)}}], timeout=25)
                sim_ok = True
            except Exception:  # noqa: BLE001
                sim_ok = False

        if head > wb:
            race = "lost"
        elif head == wb:
            race = "unknown"
        else:
            race = "won"

        if unpriced:
            details.append({"tx": th, "block": wb, "sim_ok": sim_ok, "race": race,
                            "gas_usd": round(gas_usd, 6), "net_usd": None, "stage": "unpriced"})
            continue
        net = in_usd - out_usd - gas_usd
        net_sum += net
        opps += 1
        if net > 0:
            positive += 1
        details.append({"tx": th, "block": wb, "sim_ok": sim_ok, "race": race,
                        "in_usd": round(in_usd, 6), "out_usd": round(out_usd, 6),
                        "gas_usd": round(gas_usd, 6), "net_usd": round(net, 6)})

    return {"opportunities": opps, "est_net_usd": round(net_sum, 6), "positive": positive,
            "errors": errors, "head": head, "cursor": state["cursor"], "logs": len(logs),
            "txs_checked": len(hashes), "earner_txs": len(txs_info),
            "native_price_usd": round(bnb_price, 6) if bnb_price else None,
            "latest": details[-6:]}

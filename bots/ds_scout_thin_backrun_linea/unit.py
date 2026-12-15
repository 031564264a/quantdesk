"""ds_scout_thin_backrun_linea：thin-pool-backrun 型の稼ぎ手を Linea で探す scout（自己完結）。

型: notes/sources/nomipoyo.md の thin-pool-backrun。同一ブロック内で同じ V2/V3 プールに
反対方向の Swap が続く取引（歪み→逆張り）を拾い、その送信者の
ERC20 正味増減 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス で利益を推定し、
繰り返しプラスのアドレスを earners に返す。署名・送信はしない。RPC は中継の research レーンのみ。
探索結果は当方の opportunities/est_net_usd/positive には入れず（0）、earners と別フィールドに分ける。
"""
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True
CHAIN = "linea"
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_thin_backrun_linea"
URL = RELAY + "/research/" + CHAIN

TOPIC_V2_SWAP = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
TOPIC_V3_SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TOPIC_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

WETH = "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f"  # Linea WETH（ネイティブ価格の代用）
TARGET_WINDOW_SEC = 600
MIN_BLOCKS = 60
MAX_BLOCKS = 600
MAX_LOGS = 1500
MAX_CANDIDATE_TXS = 16
STEP_BUDGET_SEC = 40
METHOD_BASE = "thin-pool backrun: 同一ブロック内で同じ V2/V3 プールに反対方向の Swap（歪み直後の逆張り）。送信者の ERC20 正味増減×DefiLlama 実価格 − 送付ネイティブ − 実測ガス"


def rpc(method, params, timeout=10):
    r = requests.post(URL, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"Content-Type": "application/json", "X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def h2i(x):
    if isinstance(x, int):
        return x
    if not x:
        return 0
    return int(x, 16)


def words(data):
    if not data or data == "0x":
        return []
    s = data[2:] if data.startswith("0x") else data
    return [s[i:i + 64] for i in range(0, len(s) - 63, 64)]


def u(word):
    return int(word, 16)


def s_int(word):
    v = int(word, 16)
    if v >= (1 << 255):
        v -= (1 << 256)
    return v


def topic_addr(t):
    return "0x" + t[-40:].lower()


def parse_swap(log):
    topics = log.get("topics") or []
    if not topics:
        return 0
    t0 = (topics[0] or "").lower()
    w = words(log.get("data", "0x"))
    if t0 == TOPIC_V2_SWAP and len(w) >= 4:
        a0_in, a1_in, a0_out, a1_out = u(w[0]), u(w[1]), u(w[2]), u(w[3])
        if a0_in > 0 and a0_out == 0:
            return 1
        if a0_out > 0 and a0_in == 0:
            return -1
        if a1_in > 0 and a1_out == 0 and a0_out == 0:
            return -1
        if a1_out > 0 and a1_in == 0 and a0_in == 0:
            return 1
        return 0
    if t0 == TOPIC_V3_SWAP and len(w) >= 2:
        a0 = s_int(w[0])
        if a0 > 0:
            return 1
        if a0 < 0:
            return -1
        a1 = s_int(w[1])
        if a1 > 0:
            return -1
        if a1 < 0:
            return 1
    return 0


def get_logs_range(start, end, topic, errors, deadline):
    def call(a, b):
        res = rpc("eth_getLogs", [{"fromBlock": hex(a), "toBlock": hex(b), "topics": [topic]}])
        if not isinstance(res, list):
            raise RuntimeError("bad logs")
        return res

    out = []
    timed_out = False
    try:
        out = call(start, end)
    except Exception:
        errors[0] += 1
        span = end - start + 1
        step_ = max(span // 4, 1)
        cur = start
        while cur <= end:
            if time.time() >= deadline:
                timed_out = True
                break
            b = min(cur + step_ - 1, end)
            try:
                out.extend(call(cur, b))
            except Exception:
                errors[0] += 1
                sub = max((b - cur + 1) // 5, 1)
                c = cur
                while c <= b:
                    if time.time() >= deadline:
                        timed_out = True
                        break
                    d = min(c + sub - 1, b)
                    try:
                        out.extend(call(c, d))
                    except Exception:
                        errors[0] += 1
                    c = d + 1
            cur = b + 1
    trunc = timed_out
    if len(out) > MAX_LOGS:
        out = out[-MAX_LOGS:]
        trunc = True
    return out, trunc


def detect_candidates(logs):
    groups = {}
    for lg in logs:
        try:
            blk = h2i(lg.get("blockNumber"))
            li = h2i(lg.get("logIndex"))
            pool = (lg.get("address") or "").lower()
            tx = (lg.get("transactionHash") or "").lower()
            d = parse_swap(lg)
            if not tx or not pool or d == 0:
                continue
            key = (blk, pool)
            if key in groups:
                groups[key].append((li, tx, d))
            else:
                groups[key] = [(li, tx, d)]
        except Exception:
            continue
    cands = {}
    for (blk, pool), arr in groups.items():
        arr.sort()
        for i in range(1, len(arr)):
            li, tx, d = arr[i]
            pli, ptx, pd = arr[i - 1]
            if tx != ptx and d != pd:
                if tx not in cands:
                    cands[tx] = {"block": blk, "pool": pool}
    return cands


def parse_transfers(receipt, sender):
    net = {}
    for lg in receipt.get("logs") or []:
        topics = lg.get("topics") or []
        if len(topics) < 3:
            continue
        if (topics[0] or "").lower() != TOPIC_TRANSFER:
            continue
        try:
            frm = topic_addr(topics[1])
            to = topic_addr(topics[2])
            w = words(lg.get("data", "0x"))
            if not w:
                continue
            amt = u(w[0])
        except Exception:
            continue
        tok = (lg.get("address") or "").lower()
        if not tok:
            continue
        if to == sender:
            net[tok] = net.get(tok, 0) + amt
        if frm == sender:
            net[tok] = net.get(tok, 0) - amt
    return net


def llama_prices(tokens, errors):
    prices = {}
    toks = sorted(set(tokens))
    for i in range(0, len(toks), 15):
        chunk = toks[i:i + 15]
        q = ",".join(CHAIN + ":" + t for t in chunk)
        try:
            r = requests.get("https://coins.llama.fi/prices/current/" + q, timeout=8)
            j = r.json()
            for k, v in (j.get("coins") or {}).items():
                addr = k.split(":", 1)[-1].lower()
                p = v.get("price")
                d = v.get("decimals")
                if p is not None and d is not None:
                    prices[addr] = (float(p), int(d))
        except Exception:
            errors[0] += 1
    return prices


def step(state):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    errors = [0]
    out = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0,
           "earners": [], "chain": CHAIN}
    if not isinstance(state, dict):
        state = {}

    try:
        head = h2i(rpc("eth_blockNumber", []))
    except Exception:
        out["errors"] = 1
        return out

    sec_per_block = 2.0
    try:
        b1 = rpc("eth_getBlockByNumber", [hex(head), False])
        ts1 = h2i((b1 or {}).get("timestamp"))
        if head > 120:
            b0 = rpc("eth_getBlockByNumber", [hex(head - 100), False])
            ts0 = h2i((b0 or {}).get("timestamp"))
            dt = ts1 - ts0
            if dt > 0:
                sec_per_block = dt / 100.0
    except Exception:
        errors[0] += 1
    if sec_per_block <= 0:
        sec_per_block = 2.0
    wblocks = int(TARGET_WINDOW_SEC / sec_per_block)
    wblocks = max(MIN_BLOCKS, min(wblocks, MAX_BLOCKS))
    start = max(0, head - wblocks + 1)

    logs = []
    truncated = False
    for topic in (TOPIC_V2_SWAP, TOPIC_V3_SWAP):
        if time.time() >= deadline:
            truncated = True
            break
        got, tr = get_logs_range(start, head, topic, errors, deadline)
        truncated = truncated or tr
        logs.extend(got)

    cands = detect_candidates(logs)
    seen = state.get("seen") or []
    if not isinstance(seen, list):
        seen = []
    seen_set = set(seen[-800:])
    todo = [(tx, info) for tx, info in cands.items() if tx not in seen_set]
    todo.sort(key=lambda kv: kv[1]["block"], reverse=True)
    todo = todo[:MAX_CANDIDATE_TXS]

    txs = []
    for tx, info in todo:
        if time.time() >= deadline - 12:
            break
        try:
            ti = rpc("eth_getTransactionByHash", [tx])
            rc = rpc("eth_getTransactionReceipt", [tx])
        except Exception:
            errors[0] += 1
            continue
        if not ti or not rc:
            continue
        sender = (ti.get("from") or "").lower()
        if not sender:
            continue
        net = parse_transfers(rc, sender)
        gas_used = h2i(rc.get("gasUsed"))
        gas_price = h2i(rc.get("effectiveGasPrice") or rc.get("gasPrice"))
        gas_eth = gas_used * gas_price / 1e18
        value_eth = h2i(ti.get("value")) / 1e18
        inp = ti.get("input") or ""
        sel = inp[:10].lower() if len(inp) >= 10 else "0x"
        txs.append({"tx": tx, "sender": sender, "to": (ti.get("to") or "").lower(),
                    "net": net, "gas_eth": gas_eth, "value_eth": value_eth,
                    "block": info["block"], "sel": sel})

    tokens = set()
    for t in txs:
        for tok, amt in t["net"].items():
            if amt:
                tokens.add(tok)
    tokens.add(WETH)
    prices = llama_prices(tokens, errors)
    native = prices.get(WETH)
    native_usd = native[0] if native else 0.0

    agg = {}
    priced_txs = 0
    missing_price_txs = 0
    positive_txs = 0
    sum_window = 0.0
    for t in txs:
        net_usd = 0.0
        used = 0
        missing = 0
        for tok, amt in t["net"].items():
            if amt == 0:
                continue
            pr = prices.get(tok)
            if not pr:
                missing += 1
                continue
            p, dec = pr
            net_usd += (amt / (10.0 ** dec)) * p
            used += 1
        if used == 0 or missing > 0 or native_usd <= 0:
            missing_price_txs += 1
            continue
        profit = net_usd - (t["gas_eth"] + t["value_eth"]) * native_usd
        priced_txs += 1
        sum_window += profit
        if profit > 0:
            positive_txs += 1
        a = agg.get(t["sender"])
        if a is None:
            a = {"sum": 0.0, "cnt": 0, "pos": 0, "gas": 0.0, "targets": {}, "sels": {}, "txs": []}
            agg[t["sender"]] = a
        a["sum"] += profit
        a["cnt"] += 1
        if profit > 0:
            a["pos"] += 1
            a["txs"].insert(0, t["tx"])
        else:
            a["txs"].append(t["tx"])
        a["gas"] += t["gas_eth"] * native_usd
        tgt = t["to"]
        a["targets"][tgt] = a["targets"].get(tgt, 0) + 1
        a["sels"][t["sel"]] = a["sels"].get(t["sel"], 0) + 1

    window_sec = wblocks * sec_per_block
    scale = (86400.0 / window_sec) if window_sec > 0 else 0.0

    earners = []
    for addr, a in agg.items():
        if a["sum"] <= 0 or a["cnt"] <= 0:
            continue
        target = ""
        if a["targets"]:
            target = max(a["targets"].items(), key=lambda kv: kv[1])[0]
        sel = ""
        if a["sels"]:
            sel = max(a["sels"].items(), key=lambda kv: kv[1])[0]
        method = METHOD_BASE
        if sel:
            method = "thin-pool backrun（selector " + sel + "、呼び出し先 " + target + "）: " + METHOD_BASE
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": target,
            "method": method,
            "count_24h": int(round(a["cnt"] * scale)),
            "est_profit_usd_24h": round(a["sum"] * scale, 4),
            "gas_usd_avg": round(a["gas"] / a["cnt"], 6),
            "speed_race": "yes",
            "evidence_tx": a["txs"][:5],
            "count_window": a["cnt"],
            "profit_window_usd": round(a["sum"], 4),
            "positive_share": round(a["pos"] / a["cnt"], 3),
        })
    earners.sort(key=lambda e: e["profit_window_usd"], reverse=True)
    earners = earners[:10]

    seen.extend([tx for tx, _ in todo])
    state["seen"] = seen[-800:]

    out["errors"] = errors[0]
    out["earners"] = earners
    out["observed_swaps"] = len(logs)
    out["backrun_signals"] = len(cands)
    out["processed_txs"] = len(txs)
    out["priced_txs"] = priced_txs
    out["missing_price_txs"] = missing_price_txs
    out["earners_positive_txs"] = positive_txs
    out["earners_net_usd_window"] = round(sum_window, 4)
    out["senders_priced"] = len(agg)
    out["window_blocks"] = wblocks
    out["window_sec"] = round(window_sec, 1)
    out["scale_to_24h"] = round(scale, 2)
    out["native_price_usd"] = native_usd
    out["truncated_logs"] = truncated
    out["elapsed_sec"] = round(time.time() - t0, 2)
    return out

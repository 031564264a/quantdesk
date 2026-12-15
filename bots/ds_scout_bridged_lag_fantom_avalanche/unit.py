"""ds_scout_bridged_lag_fantom_avalanche：bridged-asset-lag 型（ブリッジ資産の薄いプールのずれ）の稼ぎ手を探す scout。

中継 research レーンで、0x0 からの mint（Transfer）と Swap（V2/V3）のログを読み、その tx の receipt で
送信者の ERC20 正味増減 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス を計算して、稼いでいる送信者を返す。
既存の ds_scout_bridged_lag_*（celo・gnosis・linea・scroll・sonic・mantle・unichain・zksync・ink・soneium）が
見ていない fantom と avalanche を調べる。署名・送金・ファイル操作はしない。自己完結。
"""
import time

import requests

INTERVAL_SEC = 1200
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_bridged_lag_fantom_avalanche"

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO = "0x" + "0" * 64
V2_SWAP = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
V3_SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"

CHAINS = [
    # native = wrapped native（ブリッジ mint の判定から外し、ガス・送付額の価格に使う）
    {"chain": "fantom", "llama": "fantom", "native": "0x21be370d5312f44cb42ce377bc9b8a0cef1a4c83", "window": 240},
    {"chain": "avalanche", "llama": "avax", "native": "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7", "window": 120},
]
MAX_TXS = 8
MAX_TOKENS = 8
SCALE_CAP = 288.0


def rpc(chain, method, params, timeout=12):
    r = requests.post(
        f"{RELAY}/research/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if not isinstance(j, dict):
        raise RuntimeError("bad json")
    if j.get("error"):
        raise RuntimeError(str(j.get("error"))[:160])
    return j.get("result")


def get_logs(chain, head, window, topics, res, max_logs=800):
    """getLogs。範囲が通らなければ半分に縮めて再試行する（失敗は res['errors'] に数える）。"""
    w = max(8, int(window))
    while w >= 8:
        try:
            logs = rpc(chain, "eth_getLogs",
                       [{"fromBlock": hex(max(0, head - w)), "toBlock": hex(head), "topics": topics}],
                       timeout=20)
            if logs is None:
                logs = []
            if len(logs) > max_logs:
                logs = logs[-max_logs:]
            return logs, w
        except Exception:  # noqa: BLE001
            res["errors"] = int(res.get("errors", 0)) + 1
            w //= 2
    return [], int(window)


def fetch_prices(llama, addrs):
    """DefiLlama の実価格（chain:address → usd）。取れないものは入れない。"""
    if not addrs:
        return {}
    keys = [f"{llama}:{a.lower()}" for a in addrs if a]
    if not keys:
        return {}
    try:
        j = requests.get("https://coins.llama.fi/prices/current/" + ",".join(keys), timeout=20).json()
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for k, v in (j.get("coins") or {}).items():
        p = v.get("price") if isinstance(v, dict) else None
        if isinstance(p, (int, float)) and p > 0:
            out[k.split(":")[-1].lower()] = float(p)
    return out


def decimals_of(chain, token, cache, budget):
    """decimals() を eth_call で読む（state にキャッシュ。1 回の実行で照会は budget 件まで）。"""
    key = f"{chain}:{token}"
    if key in cache:
        return cache[key]
    if budget[0] <= 0:
        return 18
    budget[0] -= 1
    d = 18
    try:
        r = rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=10)
        v = int(r, 16)
        if 0 <= v <= 36:
            d = v
    except Exception:  # noqa: BLE001
        d = 18
    cache[key] = d
    return d


def explore(cfg, state, budget):
    chain = cfg["chain"]
    llama = cfg["llama"]
    native = cfg["native"].lower()
    res = {"chain": chain, "template": "bridged-asset-lag", "errors": 0, "earners": []}

    head = int(rpc(chain, "eth_blockNumber", []), 16)
    res["head_block"] = head

    # 1) 0x0 からの mint（ブリッジ資産の目印）
    w0 = int(cfg["window"])
    mint_logs, w_used = get_logs(chain, head, w0, [TRANSFER, ZERO], res)
    if not mint_logs and w_used * 4 <= 1500:
        more, w2 = get_logs(chain, head, w_used * 4, [TRANSFER, ZERO], res)
        if more:
            mint_logs, w_used = more, w2
    res["window_blocks"] = w_used
    res["mint_logs"] = len(mint_logs)

    tokens = {}
    for lg in mint_logs:
        try:
            val = int(lg.get("data") or "0x0", 16)
        except Exception:  # noqa: BLE001
            continue
        if val <= 0:
            continue
        a = (lg.get("address") or "").lower()
        if not a or a == native:  # wrapped native の deposit はブリッジではない
            continue
        tokens[a] = tokens.get(a, 0) + 1
    res["minted_tokens"] = len(tokens)
    tok_list = [a for a, _ in sorted(tokens.items(), key=lambda kv: (-kv[1], kv[0]))[:MAX_TOKENS]]

    try:
        b1 = rpc(chain, "eth_getBlockByNumber", [hex(head), False])
        b0 = rpc(chain, "eth_getBlockByNumber", [hex(max(0, head - w_used)), False])
        window_sec = max(1, int(b1["timestamp"], 16) - int(b0["timestamp"], 16))
    except Exception:  # noqa: BLE001
        res["errors"] += 1
        window_sec = 2 * w_used
    res["window_sec"] = window_sec

    if not tok_list:
        res["note"] = "no bridged mints in window"
        return res

    # 2) 同じ窓の Swap（V2/V3）
    swaps = []
    for topic in (V2_SWAP, V3_SWAP):
        logs, _ = get_logs(chain, head, w_used, [topic], res)
        swaps.extend(logs or [])
    res["swap_logs"] = len(swaps)

    tx_hashes, seen = [], set()
    for lg in swaps:
        h = lg.get("transactionHash")
        if h and h not in seen:
            seen.add(h)
            tx_hashes.append(h)
        if len(tx_hashes) >= MAX_TXS:
            break
    res["candidate_txs"] = len(tx_hashes)

    # 3) tx と receipt を読み、送信者の ERC20 正味増減を出す
    recs = []
    for h in tx_hashes:
        try:
            tx = rpc(chain, "eth_getTransactionByHash", [h])
            rc = rpc(chain, "eth_getTransactionReceipt", [h])
        except Exception:  # noqa: BLE001
            res["errors"] += 1
            continue
        if not tx or not rc:
            continue
        try:
            if int(rc.get("status") or "0x1", 16) != 1:
                continue
        except Exception:  # noqa: BLE001
            pass
        sender = (tx.get("from") or "").lower()
        if not sender:
            continue
        deltas = {}
        for lg in (rc.get("logs") or []):
            tp = lg.get("topics") or []
            if len(tp) != 3 or (tp[0] or "").lower() != TRANSFER:
                continue
            try:
                v = int(lg.get("data") or "0x0", 16)
            except Exception:  # noqa: BLE001
                continue
            if v <= 0:
                continue
            frm = "0x" + tp[1][-40:].lower()
            to = "0x" + tp[2][-40:].lower()
            tok = (lg.get("address") or "").lower()
            if frm == sender:
                deltas[tok] = deltas.get(tok, 0) - v
            if to == sender:
                deltas[tok] = deltas.get(tok, 0) + v
        deltas = {k: v for k, v in deltas.items() if v != 0}
        if not deltas:
            continue
        try:
            gas_used = int(rc.get("gasUsed") or "0x0", 16)
            gas_price = int(rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
            value_wei = int(tx.get("value") or "0x0", 16)
        except Exception:  # noqa: BLE001
            continue
        recs.append({
            "hash": h,
            "sender": sender,
            "to": (tx.get("to") or rc.get("to") or "").lower(),
            "selector": (tx.get("input") or "0x")[:10],
            "deltas": deltas,
            "gas_used": gas_used,
            "gas_price": gas_price,
            "value_wei": value_wei,
        })

    res["processed_txs"] = len(recs)
    if not recs:
        return res

    # 4) DefiLlama 実価格（送信者が触ったトークンすべて。価格が無いトークンが絡む tx は数えない）
    addrs = set(tok_list)
    for r in recs:
        addrs.update(r["deltas"].keys())
    addrs.add(native)
    prices = fetch_prices(llama, sorted(addrs))
    res["priced_tokens"] = len(prices)
    native_price = prices.get(native)

    dec_cache = state.setdefault("decimals", {})
    per_sender = {}
    priced = 0
    unpriced = 0
    for r in recs:
        if native_price is None and r["value_wei"] > 0:
            unpriced += 1
            continue
        total = 0.0
        ok = True
        for tok, delta in r["deltas"].items():
            p = prices.get(tok)
            if p is None:
                ok = False
                break
            dec = decimals_of(chain, tok, dec_cache, budget)
            total += delta / (10 ** dec) * p
        if not ok:
            unpriced += 1
            continue
        gas_usd = 0.0
        value_usd = 0.0
        if native_price is not None:
            gas_usd = r["gas_used"] * r["gas_price"] / 1e18 * native_price
            value_usd = r["value_wei"] / 1e18 * native_price
        net = total - value_usd - gas_usd
        priced += 1
        s = per_sender.setdefault(r["sender"], {"count": 0, "profit": 0.0, "gas": [],
                                                "to": {}, "txs": [], "tokens": {}, "sels": {}})
        s["count"] += 1
        s["profit"] += net
        s["gas"].append(gas_usd)
        if r["to"]:
            s["to"][r["to"]] = s["to"].get(r["to"], 0) + 1
        if r["selector"] and r["selector"] != "0x":
            s["sels"][r["selector"]] = s["sels"].get(r["selector"], 0) + 1
        if len(s["txs"]) < 3:
            s["txs"].append(r["hash"])
        for tok, delta in r["deltas"].items():
            if tok in tokens:
                s["tokens"][tok] = s["tokens"].get(tok, 0) + abs(delta)

    res["priced_txs"] = priced
    res["unpriced_txs"] = unpriced
    scale = min(SCALE_CAP, 86400.0 / max(1, window_sec))
    res["scale_to_24h"] = round(scale, 2)

    earners = []
    for sender, s in per_sender.items():
        if s["profit"] <= 0:
            continue
        contract = max(s["to"].items(), key=lambda kv: kv[1])[0] if s["to"] else ""
        sel = max(s["sels"].items(), key=lambda kv: kv[1])[0] if s["sels"] else ""
        top_tokens = [k for k, _ in sorted(s["tokens"].items(), key=lambda kv: -kv[1])[:2]]
        gas_avg = sum(s["gas"]) / len(s["gas"]) if s["gas"] else 0.0
        method = ("bridged-asset-lag 型の Swap 送信者（0x0 からの mint を受けたブリッジ資産の薄いプールでの Swap。"
                  "送信者の ERC20 正味増減 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス")
        if sel:
            method += f"。selector {sel}"
        earners.append({
            "chain": chain,
            "address": sender,
            "contract": contract,
            "method": method,
            "count_24h": round(s["count"] * scale, 2),
            "est_profit_usd_24h": round(s["profit"] * scale, 4),
            "gas_usd_avg": round(gas_avg, 6),
            "speed_race": "unknown",
            "evidence_tx": s["txs"],
            "count_window": s["count"],
            "est_profit_usd_window": round(s["profit"], 4),
            "top_tokens": top_tokens,
            "window_blocks": w_used,
            "window_sec": window_sec,
        })
    earners.sort(key=lambda e: -e["est_profit_usd_window"])
    res["earners"] = earners[:5]
    return res


def step(state):
    t0 = time.time()
    if not isinstance(state, dict):
        state = {}
    errors = 0
    earners = []
    chains = {}
    budget = [10]  # decimals の追加照会は 1 回の実行で 10 件まで（state にキャッシュ）
    for cfg in CHAINS:
        try:
            r = explore(cfg, state, budget)
        except Exception as e:  # noqa: BLE001
            r = {"chain": cfg["chain"], "errors": 1, "earners": [], "error": str(e)[:160]}
        errors += int(r.get("errors", 0))
        chains[cfg["chain"]] = {k: v for k, v in r.items() if k != "earners"}
        earners.extend(r.get("earners", []))
    earners.sort(key=lambda e: -float(e.get("est_profit_usd_window", 0) or 0))
    earners = earners[:10]
    win_profit = sum(float(e.get("est_profit_usd_window", 0) or 0) for e in earners)
    return {
        "opportunities": len(earners),
        "est_net_usd": round(win_profit, 4),
        "positive": sum(1 for e in earners if float(e.get("est_profit_usd_window", 0) or 0) > 0),
        "errors": errors,
        "earners": earners,
        "chains": chains,
        "elapsed_sec": round(time.time() - t0, 2),
    }

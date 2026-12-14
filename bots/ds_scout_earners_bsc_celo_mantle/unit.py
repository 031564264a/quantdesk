"""ds_scout_earners_bsc_celo_mantle（scout）: BSC・Celo・Mantle で「同じアドレスが繰り返し利益を出している」相手を探す。

notes/earners には BSC（Venus 清算のみ）・Celo・Mantle の稼ぎ手の記録がほぼ無い。
直近ブロックの Swap（Uniswap V3 型・V2 型）ログを 1 回の eth_getLogs で取り、topics[1]（sender）ごとに数え、
3 回以上出ている sender だけ receipt を取って、ERC20 の出入りが両側そろった取引だけで純益（実価格 × 実測ガス）を出す。
自己完結（他の bot / quantdesk を import しない）。取引の送信・署名はしない。
"""
import json
import statistics
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_earners_bsc_celo_mantle"

SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

CHAINS = {
    "bsc": {"native": "coingecko:binancecoin", "blocks": 30, "min_repeat": 3, "max_senders": 3, "txs_per_sender": 2},
    "celo": {"native": "coingecko:celo", "blocks": 40, "min_repeat": 3, "max_senders": 3, "txs_per_sender": 2},
    "mantle": {"native": "coingecko:mantle", "blocks": 60, "min_repeat": 3, "max_senders": 3, "txs_per_sender": 2},
}
MAX_IN_USD = 2000.0
MIN_CONF = 0.9
EXTRA_CAP = 60.0


def rpc(chain, method, params, timeout=30):
    r = requests.post(f"{RELAY}/research/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if "error" in j:
        msg = str(j["error"].get("message", j["error"]))[:140]
        raise RuntimeError(f"{chain}:{method}:{msg}")
    return j.get("result")


def fetch_prices(ids):
    """coins.llama.fi の実価格。confidence 0.9 未満・価格なしは使わない（偽の利益を作らない）。"""
    ids = [i for i in dict.fromkeys(ids) if i]
    out = {}
    for i in range(0, len(ids), 25):
        chunk = ids[i:i + 25]
        try:
            j = requests.get("https://coins.llama.fi/prices/current/" + ",".join(chunk), timeout=20).json()
        except Exception:  # noqa: BLE001
            continue
        for k, v in (j.get("coins") or {}).items():
            p = v.get("price")
            conf = v.get("confidence", 0)
            try:
                p = float(p)
                conf = float(conf)
            except (TypeError, ValueError):
                continue
            if p > 0 and conf >= MIN_CONF:
                out[k] = p
    return out


def decimals_of(chain, token, state):
    cache = state.setdefault("decimals", {})
    key = f"{chain}:{token}"
    if key in cache:
        return cache[key]
    d = None
    try:
        r = rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=15)
        if r and r != "0x":
            d = int(r, 16)
    except Exception:  # noqa: BLE001
        d = None
    if d is None or d > 36:
        return None
    if len(cache) < 400:
        cache[key] = d
    return d


def chain_pass(chain, cfg, state, t0):
    st = {"head": None, "span": None, "window_sec": None, "logs": 0, "senders": 0,
          "repeat_senders": 0, "priced_txs": 0, "positive_txs": 0, "error": None}
    head = int(rpc(chain, "eth_blockNumber", []), 16)
    st["head"] = head
    span = cfg["blocks"]
    frm = max(0, head - span + 1)
    logs = None
    while span >= 4:
        if time.monotonic() - t0 > 35:
            st["error"] = "deadline"
            return [], st, []
        try:
            logs = rpc(chain, "eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(head),
                                                "topics": [[SWAP_V3, SWAP_V2]]}], timeout=30)
            break
        except Exception:  # noqa: BLE001
            logs = None
            span //= 2
            frm = max(0, head - span + 1)
    if logs is None:
        st["error"] = "getLogs_failed"
        return [], st, []
    st["span"] = span
    st["logs"] = len(logs)
    win = max(1, span * 2)
    try:
        b0 = rpc(chain, "eth_getBlockByNumber", [hex(frm), False], timeout=15)
        b1 = rpc(chain, "eth_getBlockByNumber", [hex(head), False], timeout=15)
        win = max(1, int(b1["timestamp"], 16) - int(b0["timestamp"], 16))
    except Exception:  # noqa: BLE001
        pass
    st["window_sec"] = win

    native = cfg["native"]
    pr = fetch_prices([native])
    native_usd = pr.get(native, 0.0)
    if native_usd <= 0:
        st["error"] = "no_native_price"
        return [], st, []

    buckets = {}
    for lg in logs:
        tt = lg.get("topics") or []
        if len(tt) < 2 or not tt[1]:
            continue
        sender = "0x" + tt[1][-40:].lower()
        b = buckets.get(sender)
        if b is None:
            b = buckets[sender] = {"count": 0, "contract": (lg.get("address") or "").lower(), "txs": []}
        b["count"] += 1
        txh = lg.get("transactionHash")
        if txh and txh not in b["txs"] and len(b["txs"]) < 4:
            b["txs"].append(txh)
    st["senders"] = len(buckets)
    cands = [(s, b) for s, b in buckets.items() if b["count"] >= cfg["min_repeat"]]
    cands.sort(key=lambda x: -x[1]["count"])
    st["repeat_senders"] = len(cands)
    cands = cands[:cfg["max_senders"]]

    try:
        gp = int(rpc(chain, "eth_gasPrice", [], timeout=15), 16)
    except Exception:  # noqa: BLE001
        gp = 0

    raw = []
    for sender, b in cands:
        picked = 0
        for txh in b["txs"]:
            if picked >= cfg["txs_per_sender"] or time.monotonic() - t0 > 45:
                break
            try:
                rc = rpc(chain, "eth_getTransactionReceipt", [txh], timeout=20)
            except Exception:  # noqa: BLE001
                continue
            if not rc or (rc.get("from") or "").lower() != sender:
                continue
            if rc.get("status") and int(rc["status"], 16) != 1:
                continue
            try:
                egp = int(rc.get("effectiveGasPrice") or hex(gp), 16)
            except Exception:  # noqa: BLE001
                egp = gp
            try:
                gas_usd = int(rc.get("gasUsed", "0x0"), 16) * egp / 1e18 * native_usd
            except Exception:  # noqa: BLE001
                gas_usd = 0.0
            ins, outs = {}, {}
            for lg in rc.get("logs") or []:
                tt = lg.get("topics") or []
                if not tt or tt[0] != TRANSFER or len(tt) < 3:
                    continue
                data = lg.get("data") or "0x"
                if len(data) < 66:
                    continue
                f = "0x" + tt[1][-40:].lower()
                to = "0x" + tt[2][-40:].lower()
                try:
                    amt = int(data[2:66], 16)
                except Exception:  # noqa: BLE001
                    continue
                tok = (lg.get("address") or "").lower()
                if f == sender:
                    outs[tok] = outs.get(tok, 0) + amt
                elif to == sender:
                    ins[tok] = ins.get(tok, 0) + amt
            if not ins or not outs:
                continue
            raw.append({"sender": sender, "tx": txh, "contract": b["contract"], "count": b["count"],
                        "ins": ins, "outs": outs, "gas_usd": gas_usd})
            picked += 1

    ids = []
    for r in raw:
        for tok in list(r["ins"]) + list(r["outs"]):
            pid = f"{chain}:{tok}"
            if pid not in ids:
                ids.append(pid)
    prices = fetch_prices(ids[:60]) if ids else {}

    by_sender, nets_all = {}, []
    for r in raw:
        out_usd = 0.0
        inn_usd = 0.0
        ok = True
        for tok, amt in r["outs"].items():
            p = prices.get(f"{chain}:{tok}")
            d = decimals_of(chain, tok, state)
            if p is None or d is None:
                ok = False
                break
            out_usd += amt / (10 ** d) * p
        if ok:
            for tok, amt in r["ins"].items():
                p = prices.get(f"{chain}:{tok}")
                d = decimals_of(chain, tok, state)
                if p is None or d is None:
                    ok = False
                    break
                inn_usd += amt / (10 ** d) * p
        if not ok:
            continue
        if inn_usd > MAX_IN_USD:
            continue
        net = inn_usd - out_usd - r["gas_usd"]
        r["net"] = net
        by_sender.setdefault(r["sender"], []).append(r)
        nets_all.append(net)

    factor = min(86400.0 / max(1, win), EXTRA_CAP)
    earners = []
    for sender, rs in by_sender.items():
        nets = [r["net"] for r in rs]
        med = statistics.median(nets)
        if med <= 0:
            continue
        cnt = max(r["count"] for r in rs)
        count_24h = int(round(cnt * factor))
        est = med * count_24h
        if est <= 0:
            continue
        gas_avg = sum(r["gas_usd"] for r in rs) / len(rs)
        earners.append({
            "chain": chain,
            "address": sender,
            "contract": rs[0]["contract"],
            "method": f"Swap(sender) x{cnt}/{st['span']}blk, median {med:.2f} USD/tx",
            "count_24h": count_24h,
            "est_profit_usd_24h": round(est, 4),
            "gas_usd_avg": round(gas_avg, 6),
            "speed_race": "unknown",
            "evidence_tx": [r["tx"] for r in rs][:3],
        })
    st["priced_txs"] = len(nets_all)
    st["positive_txs"] = sum(1 for n in nets_all if n > 0)
    st["extrapolation_factor"] = round(factor, 2)
    earners.sort(key=lambda e: -e["est_profit_usd_24h"])
    return earners, st, nets_all


def step(state):
    t0 = time.monotonic()
    errors = 0
    earners, chain_stats, nets = [], {}, []
    for chain, cfg in CHAINS.items():
        if time.monotonic() - t0 > 48:
            chain_stats[chain] = {"error": "deadline_skip"}
            continue
        try:
            e, st, n = chain_pass(chain, cfg, state, t0)
        except Exception as ex:  # noqa: BLE001
            chain_stats[chain] = {"error": str(ex)[:140]}
            errors += 1
            continue
        earners.extend(e)
        chain_stats[chain] = st
        nets.extend(n)
        if st.get("error"):
            errors += 1
    earners.sort(key=lambda e: -e["est_profit_usd_24h"])
    top = earners[:10]
    return {
        "errors": errors,
        "opportunities": sum(int(s.get("repeat_senders", 0) or 0) for s in chain_stats.values()),
        "est_net_usd": round(sum(nets), 6),
        "positive": sum(1 for n in nets if n > 0),
        "earners_listed": len(top),
        "earners": top,
        "latest": {"chains": chain_stats, "sec": round(time.monotonic() - t0, 1),
                   "rule": "両側そろった取引だけ・confidence 0.9 以上・1 取引 2000 ドル超は除外・count_24h は窓の実測×最大60倍"},
    }

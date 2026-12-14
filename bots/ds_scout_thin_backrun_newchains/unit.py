"""ds_scout_thin_backrun_newchains：未調査チェーンで thin-pool-backrun 型の稼ぎ手を探す scout。

research レーンで Uniswap V2 系の Swap ログを読み、同じブロック・同じプールで別の送信者が
反対方向に取引している（歪み直後の逆張り＝バックラン）アドレスを拾う。純益は
受取額×DefiLlama 実価格 − 支払額×同実価格 − 実測ガス（receipt）で出す。自己完結。
署名・送金・割り込みはしない。"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545/research"
CALLER = "ds_scout_thin_backrun_newchains"
HEADERS = {"Content-Type": "application/json", "X-QD-Caller": CALLER}
SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"

CHAINS = {
    "polygon": {"window": 6, "native": "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"},
    "avalanche": {"window": 6, "native": "0xb31f66aa3c1e7853638aeff751b74a7dd73085e8"},
    "sonic": {"window": 15, "native": "0x039e2fb66102314ce7b64ce5ce3e51896b6b8df5"},
    "mantle": {"window": 15, "native": "0x78c1b0c915c4faa5fffa6cabf0219da63d7f4cb8"},
    "gnosis": {"window": 15, "native": "0xe91d153e0b41518a2ce8dd3d7944fa863463a97d"},
    "linea": {"window": 15, "native": "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f"},
}
LLAMA_CHAIN = {"polygon": "polygon", "avalanche": "avax", "sonic": "sonic",
               "mantle": "mantle", "gnosis": "xdai", "linea": "linea"}
MAX_GROUPS = 10
MAX_CANDS = 12
MAX_RECEIPTS = 80


def rpc(chain, method, params, timeout=25):
    r = requests.post(f"{RELAY}/{chain}", headers=HEADERS,
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=timeout)
    j = r.json()
    if "result" not in j:
        raise RuntimeError(str(j.get("error"))[:120])
    return j["result"]


def eth_call(chain, to, data, timeout=15):
    return rpc(chain, "eth_call", [{"to": to, "data": data}, "latest"], timeout=timeout)


def parse_swap(log):
    topics = log.get("topics") or []
    data = (log.get("data") or "")[2:]
    if len(topics) < 3 or len(data) < 256:
        return None
    try:
        vals = [int(data[i * 64:(i + 1) * 64], 16) for i in range(4)]
    except ValueError:
        return None
    return {"pair": (log.get("address") or "").lower(),
            "block": int(log.get("blockNumber", "0x0"), 16),
            "tx": (log.get("transactionHash") or "").lower(),
            "a0in": vals[0], "a1in": vals[1], "a0out": vals[2], "a1out": vals[3]}


def direction(sw):
    if sw["a0in"] > 0 and sw["a1out"] > 0:
        return "0to1"
    if sw["a1in"] > 0 and sw["a0out"] > 0:
        return "1to0"
    return None


def llama_prices(chain_key, assets):
    if not assets:
        return {}
    url = "https://coins.llama.fi/prices/current/" + ",".join(f"{chain_key}:{a}" for a in sorted(assets))
    try:
        j = requests.get(url, timeout=25).json()
    except Exception:
        return {}
    out = {}
    for k, v in (j.get("coins") or {}).items():
        try:
            out[k.split(":", 1)[1].lower()] = float(v["price"])
        except Exception:
            continue
    return out


def relay_chains():
    try:
        j = requests.get("http://127.0.0.1:8545/", headers={"X-QD-Caller": CALLER}, timeout=10).json()
        cs = j.get("chains")
        return set(cs) if isinstance(cs, list) else None
    except Exception:
        return None


def step(state):
    started = time.time()
    errors = 0
    opportunities = 0
    positive = 0
    net_total = 0.0
    unknown = relay_chains()
    seen = state.setdefault("seen_txs", [])
    if len(seen) > 6000:
        del seen[:len(seen) - 6000]
    seen_set = set(seen)
    txcache = state.setdefault("tx_from", {})
    paircache = state.setdefault("pairs", {})
    gascache = state.setdefault("gas", {})
    earners = {}
    stats = {"swaps": 0, "candidate_groups": 0, "unpriced": 0, "gas_unpriced": 0,
             "chains_ok": 0, "chains_err": 0, "txs_fetched": 0}
    receipts_left = MAX_RECEIPTS

    for chain, cfg in CHAINS.items():
        if time.time() - started > 45:
            break
        if unknown is not None and chain not in unknown:
            continue
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
            frm = max(0, head - cfg["window"] + 1)
            logs = rpc(chain, "eth_getLogs",
                       [{"fromBlock": hex(frm), "toBlock": hex(head), "topics": [SWAP_V2]}], timeout=45)
        except Exception:
            errors += 1
            stats["chains_err"] += 1
            continue
        stats["chains_ok"] += 1
        if not isinstance(logs, list) or not logs:
            continue
        if len(logs) > 1200:
            logs = logs[-1200:]

        groups = {}
        for lg in logs:
            sw = parse_swap(lg)
            if sw is None or not sw["pair"]:
                continue
            groups.setdefault((sw["pair"], sw["block"]), []).append(sw)
        stats["swaps"] += sum(len(v) for v in groups.values())
        multi = [k for k, v in groups.items() if len(v) >= 2]
        multi.sort(key=lambda k: -len(groups[k]))
        stats["candidate_groups"] += len(multi)

        cands = []
        tx_budget = 60
        for key in multi[:MAX_GROUPS]:
            sws = groups[key]
            for sw in sws:
                if sw["tx"] not in txcache:
                    if tx_budget <= 0:
                        break
                    tx_budget -= 1
                    stats["txs_fetched"] += 1
                    try:
                        j = rpc(chain, "eth_getTransactionByHash", [sw["tx"]], timeout=20)
                        txcache[sw["tx"]] = ((j or {}).get("from") or "").lower() or None
                    except Exception:
                        errors += 1
                        txcache[sw["tx"]] = None
                sw["from"] = txcache.get(sw["tx"])
            dirs = [(sw, direction(sw)) for sw in sws]
            for i, (sw, d) in enumerate(dirs):
                if not d or not sw.get("from") or sw["tx"] in seen_set:
                    continue
                opp = False
                for j, (_, d2) in enumerate(dirs):
                    if j == i or not d2 or d2 == d:
                        continue
                    other = sws[j].get("from")
                    if other and other != sw["from"]:
                        opp = True
                        break
                if opp:
                    cands.append(sw)
            for sw in sws:
                if sw["tx"] not in seen_set:
                    seen_set.add(sw["tx"])
                    seen.append(sw["tx"])

        if not cands:
            continue
        cands = cands[:MAX_CANDS]

        infos = {}
        need = set()
        for sw in cands:
            pk = f"{chain}:{sw['pair']}"
            info = paircache.get(pk)
            if info is None:
                try:
                    t0 = eth_call(chain, sw["pair"], "0x0dfe1681")
                    t1 = eth_call(chain, sw["pair"], "0xd21220a7")
                    a0 = "0x" + t0[-40:].lower()
                    a1 = "0x" + t1[-40:].lower()
                    d0 = int(eth_call(chain, a0, "0x313ce567"), 16)
                    d1 = int(eth_call(chain, a1, "0x313ce567"), 16)
                    info = {"t0": a0, "t1": a1, "d0": d0, "d1": d1}
                    paircache[pk] = info
                except Exception:
                    errors += 1
                    info = None
                    paircache[pk] = None
            infos[sw["pair"]] = info
            if info:
                need.add(info["t0"])
                need.add(info["t1"])
        if not need:
            continue
        native = cfg["native"].lower()
        need.add(native)
        prices = llama_prices(LLAMA_CHAIN.get(chain, chain), need)
        native_price = prices.get(native)

        for sw in cands:
            info = infos.get(sw["pair"])
            if not info:
                stats["unpriced"] += 1
                continue
            p0 = prices.get(info["t0"])
            p1 = prices.get(info["t1"])
            if not p0 or not p1:
                stats["unpriced"] += 1
                continue
            opportunities += 1
            d0, d1 = info["d0"], info["d1"]
            in_usd = sw["a0in"] / 10 ** d0 * p0 + sw["a1in"] / 10 ** d1 * p1
            out_usd = sw["a0out"] / 10 ** d0 * p0 + sw["a1out"] / 10 ** d1 * p1
            gross = out_usd - in_usd
            gas_usd = 0.0
            g = gascache.get(sw["tx"])
            if g is None and receipts_left > 0:
                receipts_left -= 1
                try:
                    rc = rpc(chain, "eth_getTransactionReceipt", [sw["tx"]], timeout=20)
                    gu = int(rc.get("gasUsed") or "0x0", 16)
                    gp = rc.get("effectiveGasPrice") or rc.get("gasPrice") or "0x0"
                    g = int(gp, 16) * gu / 1e18
                    gascache[sw["tx"]] = g
                except Exception:
                    errors += 1
                    g = None
            if g is not None:
                if native_price:
                    gas_usd = g * native_price
                else:
                    stats["gas_unpriced"] += 1
            net = gross - gas_usd
            key = f"{chain}:{sw['from']}"
            e = earners.setdefault(key, {"chain": chain, "address": sw["from"], "contracts": {},
                                         "count": 0, "net": 0.0, "gas": 0.0, "txs": []})
            e["count"] += 1
            e["net"] += net
            e["gas"] += gas_usd
            if len(e["txs"]) < 3:
                e["txs"].append(sw["tx"])
            e["contracts"][sw["pair"]] = e["contracts"].get(sw["pair"], 0) + 1
            if net > 0:
                positive += 1
            net_total += net

    top = []
    for e in earners.values():
        contract = max(e["contracts"].items(), key=lambda kv: kv[1])[0]
        top.append({
            "chain": e["chain"],
            "address": e["address"],
            "contract": contract,
            "method": "thin-pool backrun: 同一ブロック内の同プール反対方向 Swap（歪み直後の逆張り）。純益＝受取×実価格−支払×実価格−実測ガス",
            "count_24h": e["count"],
            "est_profit_usd_24h": round(e["net"], 4),
            "gas_usd_avg": round(e["gas"] / e["count"], 6) if e["count"] else 0.0,
            "speed_race": "yes",
            "evidence_tx": e["txs"],
        })
    top.sort(key=lambda x: -x["est_profit_usd_24h"])
    top = top[:10]

    for c in (txcache, paircache, gascache):
        if len(c) > 800:
            for k in list(c.keys())[:len(c) - 800]:
                c.pop(k, None)

    return {"errors": errors,
            "opportunities": opportunities,
            "est_net_usd": round(net_total, 4),
            "positive": positive,
            "earners": top,
            "earners_count": len(earners),
            "swaps_scanned": stats["swaps"],
            "candidate_groups": stats["candidate_groups"],
            "unpriced": stats["unpriced"],
            "gas_unpriced": stats["gas_unpriced"],
            "chains_ok": stats["chains_ok"],
            "chains_err": stats["chains_err"],
            "sec": round(time.time() - started, 2)}

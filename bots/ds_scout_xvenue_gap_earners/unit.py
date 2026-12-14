"""ds_scout_xvenue_gap_earners（scout）：cross-venue-split 型（同じトークンの場所・チェーン間の価格差を在庫回しで取る）の稼ぎ手を、DEX の Swap ログと receipt から探す。

- research レーンの中継だけを読む（eth_blockNumber / eth_getLogs / eth_getTransactionByHash / eth_getTransactionReceipt）。
- 利益 = 送信者のトークン正味増減（receipt の Transfer ログ × coins.llama.fi の実価格）− 送ったネイティブ（tx.value）− ガス代（gasUsed×effectiveGasPrice）。
- 署名・送金・鍵・ファイル操作・割り込みは一切しない。earners は notes/earners に自動で書かれる。
"""
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True

RELAY = "http://127.0.0.1:8545/research"
CALLER = "ds_scout_xvenue_gap_earners"
LLAMA = "https://coins.llama.fi/prices/current/"

CHAINS = ["base", "arbitrum", "sonic", "avalanche", "optimism", "unichain", "polygon", "bsc"]
LLAMA_CHAIN = {
    "base": "base", "arbitrum": "arbitrum", "sonic": "sonic", "avalanche": "avax",
    "optimism": "optimism", "unichain": "unichain", "polygon": "polygon", "bsc": "bsc",
}
WRAPPED = {
    "base": "0x4200000000000000000000000000000000000006",
    "optimism": "0x4200000000000000000000000000000000000006",
    "unichain": "0x4200000000000000000000000000000000000006",
    "arbitrum": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
    "sonic": "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38",
    "avalanche": "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7",
    "polygon": "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270",
    "bsc": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c",
}

SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

TEMPLATE = "cross-venue-split"
BLOCK_WINDOW = 80
MAX_TX_PER_CHAIN = 20
CHAINS_PER_RUN = 2
TIME_BUDGET = 35.0

S = requests.Session()
S.headers.update({"Content-Type": "application/json", "X-QD-Caller": CALLER})


def _rpc(chain, method, params, timeout=8):
    r = S.post(f"{RELAY}/{chain}", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=timeout)
    r.raise_for_status()
    j = r.json()
    err = j.get("error")
    if err:
        raise RuntimeError(str(err)[:160])
    return j.get("result")


def _collect_swaps(chain, head, window):
    start = max(0, head - window)
    logs = _rpc(chain, "eth_getLogs", [{
        "fromBlock": hex(start),
        "toBlock": hex(head),
        "topics": [[SWAP_V3, SWAP_V2]],
    }], timeout=12)
    seen = {}
    for lg in (logs or []):
        h = (lg.get("transactionHash") or "").lower()
        if not h:
            continue
        try:
            b = int(lg.get("blockNumber") or "0x0", 16)
        except Exception:
            b = 0
        if h not in seen:
            seen[h] = b
    return seen


def _swap_txs(chain, head):
    seen = None
    for w in (BLOCK_WINDOW, 20):
        try:
            seen = _collect_swaps(chain, head, w)
            break
        except Exception:
            seen = None
    if seen is None:
        raise RuntimeError("getLogs failed")
    if len(seen) < 8:
        try:
            for h, b in _collect_swaps(chain, head, BLOCK_WINDOW * 5).items():
                seen.setdefault(h, b)
        except Exception:
            pass
    items = sorted(seen.items(), key=lambda kv: kv[1])
    n = len(items)
    if n <= MAX_TX_PER_CHAIN:
        return items
    step = n / float(MAX_TX_PER_CHAIN)
    out, last = [], -1
    for k in range(MAX_TX_PER_CHAIN):
        i = int(k * step)
        if i != last and i < n:
            out.append(items[i])
            last = i
    return out


def _tx_and_receipt(chain, txh):
    tx = _rpc(chain, "eth_getTransactionByHash", [txh])
    if not tx:
        raise RuntimeError("tx not found")
    rc = _rpc(chain, "eth_getTransactionReceipt", [txh])
    if not rc:
        raise RuntimeError("receipt not found")
    return tx, rc


def _flows(rc, addrs):
    wanted = set(addrs)
    out = {}
    for a in addrs:
        out.setdefault(a, {})
    for lg in (rc.get("logs") or []):
        topics = lg.get("topics") or []
        if len(topics) < 3:
            continue
        if (topics[0] or "").lower() != TRANSFER:
            continue
        frm = "0x" + str(topics[1])[-40:].lower()
        to_ = "0x" + str(topics[2])[-40:].lower()
        token = (lg.get("address") or "").lower()
        data = lg.get("data")
        if not data:
            continue
        try:
            val = int(data, 16)
        except Exception:
            continue
        if val == 0:
            continue
        if frm in wanted:
            out[frm][token] = out[frm].get(token, 0) - val
        if to_ in wanted:
            out[to_][token] = out[to_].get(token, 0) + val
    return out


def _prices(coin_ids, deadline=None):
    out = {}
    ids = sorted(coin_ids)
    for i in range(0, len(ids), 150):
        if deadline is not None and time.time() > deadline:
            break
        chunk = ids[i:i + 150]
        try:
            r = requests.get(LLAMA + ",".join(chunk), timeout=7)
            coins = (r.json() or {}).get("coins") or {}
            for k, v in coins.items():
                p = v.get("price")
                if p is None:
                    continue
                out[str(k).lower()] = {
                    "price": float(p),
                    "decimals": int(v.get("decimals") or 18),
                }
        except Exception:
            continue
    return out


def _flow_usd(lc, flow, prices):
    net = 0.0
    missing = 0
    for tok, raw in flow.items():
        info = prices.get(f"{lc}:{tok}")
        if not info:
            missing += 1
            continue
        net += (raw / float(10 ** info["decimals"])) * info["price"]
    return net, missing


def step(state):
    t0 = time.time()
    state = state if isinstance(state, dict) else {}
    errors = 0
    run = int(state.get("run", 0) or 0)
    state["run"] = run + 1

    chains = []
    for k in range(CHAINS_PER_RUN):
        c = CHAINS[(run * CHAINS_PER_RUN + k) % len(CHAINS)]
        if c not in chains:
            chains.append(c)

    parsed = []
    sampled = 0
    unpriced = 0
    chains_ok = []

    for chain in chains:
        if time.time() - t0 > TIME_BUDGET:
            break
        try:
            head = int(_rpc(chain, "eth_blockNumber", []), 16)
            txs = _swap_txs(chain, head)
        except Exception:
            errors += 1
            continue
        chains_ok.append(chain)
        for txh, blk in txs:
            if time.time() - t0 > TIME_BUDGET:
                break
            try:
                tx, rc = _tx_and_receipt(chain, txh)
            except Exception:
                errors += 1
                continue
            sampled += 1
            sender = (tx.get("from") or "").lower()
            to = (tx.get("to") or "").lower()
            data = (tx.get("input") or "0x")
            selector = data[:10].lower() if len(data) >= 10 else "0x"
            addrs = [sender]
            if to and to != sender:
                addrs.append(to)
            flows = _flows(rc, addrs)
            try:
                gas_used = int(rc.get("gasUsed") or "0x0", 16)
                eff = int(rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
            except Exception:
                gas_used, eff = 0, 0
            try:
                value_wei = int(tx.get("value") or "0x0", 16)
            except Exception:
                value_wei = 0
            tokens = set()
            for f in flows.values():
                tokens.update(f.keys())
            parsed.append({
                "chain": chain, "txh": txh, "block": blk,
                "sender": sender, "contract": to, "selector": selector,
                "flows": flows, "gas_wei": gas_used * eff, "value_wei": value_wei,
                "tokens": tokens,
            })

    coin_ids = set()
    for p in parsed:
        lc = LLAMA_CHAIN.get(p["chain"], p["chain"])
        for t in p["tokens"]:
            coin_ids.add(f"{lc}:{t}")
        w = WRAPPED.get(p["chain"])
        if w and w not in p["tokens"]:
            coin_ids.add(f"{lc}:{w}")
    prices = _prices(coin_ids, t0 + 52.0) if coin_ids else {}

    agg = {}
    net_total = 0.0
    positive = 0
    for p in parsed:
        lc = LLAMA_CHAIN.get(p["chain"], p["chain"])
        w = WRAPPED.get(p["chain"])
        native_info = prices.get(f"{lc}:{w}") if w else None
        if not native_info:
            unpriced += 1
            continue
        native_usd = native_info["price"]
        gas_usd = (p["gas_wei"] / 1e18) * native_usd

        sender = p["sender"]
        net_s, miss_s = _flow_usd(lc, p["flows"].get(sender, {}), prices)
        if miss_s:
            unpriced += 1
            continue
        net_s -= (p["value_wei"] / 1e18) * native_usd
        net_s -= gas_usd

        best_addr, best_net = sender, net_s
        c = p["contract"]
        if c and c != sender:
            net_c, miss_c = _flow_usd(lc, p["flows"].get(c, {}), prices)
            if (not miss_c) and net_c > 0.05 and net_c > best_net:
                best_addr, best_net = c, net_c

        net_total += best_net
        if best_net > 0:
            positive += 1

        key = (p["chain"], best_addr)
        e = agg.get(key)
        if e is None:
            e = {
                "chain": p["chain"], "address": best_addr,
                "contracts": {}, "selectors": {},
                "count": 0, "profit": 0.0, "gas_sum": 0.0, "txs": [],
            }
            agg[key] = e
        e["count"] += 1
        e["profit"] += best_net
        e["gas_sum"] += gas_usd
        if c:
            e["contracts"][c] = e["contracts"].get(c, 0) + 1
        e["selectors"][p["selector"]] = e["selectors"].get(p["selector"], 0) + 1
        if len(e["txs"]) < 5:
            e["txs"].append(p["txh"])

    earners = []
    for e in sorted(agg.values(), key=lambda x: -x["profit"]):
        if e["profit"] <= 0:
            continue
        top_contract = max(e["contracts"].items(), key=lambda kv: kv[1])[0] if e["contracts"] else ""
        top_sel = ",".join(s for s, _ in sorted(e["selectors"].items(), key=lambda kv: -kv[1])[:3])
        method = (
            "cross-venue-split 型の候補: Swap tx の送信者トークン正味増減（receipt の Transfer × llama 実価格）"
            "−送付ネイティブ−ガス。selector " + top_sel + " → 呼び出し先 " + top_contract
        )
        earners.append({
            "chain": e["chain"],
            "address": e["address"],
            "contract": top_contract,
            "method": method,
            "count_24h": e["count"],
            "est_profit_usd_24h": round(e["profit"], 4),
            "gas_usd_avg": round(e["gas_sum"] / e["count"], 6) if e["count"] else 0.0,
            "speed_race": "no",
            "evidence_tx": e["txs"],
        })
    earners = earners[:10]

    return {
        "opportunities": sampled,
        "est_net_usd": round(net_total, 4),
        "positive": positive,
        "errors": errors,
        "chains_scanned": chains_ok,
        "txs_sampled": sampled,
        "unpriced": unpriced,
        "earners": earners,
        "earners_count_ge2": sum(1 for x in earners if x["count_24h"] >= 2),
        "template": TEMPLATE,
        "elapsed_sec": round(time.time() - t0, 2),
    }

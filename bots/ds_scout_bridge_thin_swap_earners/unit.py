"""ds_scout_bridge_thin_swap_earners（修正版）

ChatGPT 判定役の直し方 1 に対応：
- 観測した送信者の損益は observed 専用に置き、当方の opportunities/positive/est_net_usd には数えない。
- tx ハッシュで重複を除き、実際の観測窓（ブロック範囲）を残す。
- 全トークンの価格取得状況と decimals を分け、欠損はゼロで合算しない。
- 送付ネイティブ・実測ガス・呼び出し先・selector を残す。
- 1件だけのプラスは earners にしない（窓内で2回以上プラスの同一送信者のみ）。
自己完結。署名・送金・割り込みはしない。
"""
import json
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True
CALLER = "ds_scout_bridge_thin_swap_earners"
RELAY = "http://127.0.0.1:8545"
LANE = "research"
CHAINS = ["linea", "ink", "soneium", "unichain", "sonic"]
WINDOW_BLOCKS = 200
MAX_TXS_PER_CHAIN = 10
TIME_BUDGET = 50

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
V2_SWAP = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
V3_SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
LLAMA_CHAIN = {
    "linea": "linea",
    "ink": "ink",
    "soneium": "soneium",
    "unichain": "unichain",
    "sonic": "sonic",
}
NATIVE_IDS = {
    "sonic": ["coingecko:sonic-3", "coingecko:fantom", "coingecko:sonic"],
}
DEFAULT_NATIVE = ["coingecko:ethereum"]


def _hi(x):
    if x is None:
        return 0
    if isinstance(x, int):
        return x
    if x == "0x" or x == "":
        return 0
    return int(x, 16)


def rpc(chain, method, params, timeout=20):
    url = f"{RELAY}/{LANE}/{chain}"
    headers = {"X-QD-Caller": CALLER, "Content-Type": "application/json"}
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    r = requests.post(url, json=body, headers=headers, timeout=timeout)
    r.raise_for_status()
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"]))
    return j.get("result")


def get_logs(chain, start, end, topic0):
    return rpc(chain, "eth_getLogs", [{
        "fromBlock": hex(start),
        "toBlock": hex(end),
        "topics": [topic0],
    }])


def token_decimals(chain, token, cache):
    key = f"{chain}:{token.lower()}"
    if key in cache:
        return cache[key]
    try:
        res = rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=10)
        d = _hi(res)
        if d <= 0 or d > 36:
            d = None
    except Exception:
        d = None
    cache[key] = d
    return d


def fetch_prices(coins):
    out = {}
    for i in range(0, len(coins), 30):
        batch = coins[i:i + 30]
        if not batch:
            continue
        url = "https://coins.llama.fi/prices/current/" + ",".join(batch)
        try:
            r = requests.get(url, timeout=20)
            if r.status_code != 200:
                continue
            data = r.json().get("coins", {})
            for k, v in data.items():
                p = v.get("price")
                if p is not None:
                    out[k.lower()] = float(p)
        except Exception:
            continue
    return out


def step(state):
    t0 = time.time()
    errors = 0
    dec_cache = state.setdefault("decimals", {})
    observations = []
    earners = []
    chain_diag = {}
    total_logs = 0
    total_txs = 0
    priced_txs = 0
    positive_txs = 0
    observed_net = 0.0

    for chain in CHAINS:
        if time.time() - t0 > TIME_BUDGET:
            break
        diag = {"chain": chain}
        try:
            latest = _hi(rpc(chain, "eth_blockNumber", []))
        except Exception:
            errors += 1
            diag["error"] = "blockNumber"
            chain_diag[chain] = diag
            continue

        start = max(0, latest - WINDOW_BLOCKS)
        diag["window"] = [start, latest]
        diag["window_blocks"] = WINDOW_BLOCKS

        logs = []
        for topic in (V2_SWAP, V3_SWAP):
            try:
                part = get_logs(chain, start, latest, topic)
                if isinstance(part, list):
                    logs.extend(part)
            except Exception:
                errors += 1

        try:
            logs.sort(key=lambda x: (_hi(x.get("blockNumber")), _hi(x.get("logIndex"))))
        except Exception:
            pass

        diag["swap_logs"] = len(logs)
        total_logs += len(logs)

        seen = set()
        tx_hashes = []
        for lg in logs:
            h = (lg.get("transactionHash") or "").lower()
            if h and h not in seen:
                seen.add(h)
                tx_hashes.append(h)
        diag["unique_tx"] = len(tx_hashes)
        tx_hashes = tx_hashes[-MAX_TXS_PER_CHAIN:]

        tx_data = []
        for h in tx_hashes:
            if time.time() - t0 > TIME_BUDGET:
                break
            try:
                tx = rpc(chain, "eth_getTransactionByHash", [h], timeout=15)
                rc = rpc(chain, "eth_getTransactionReceipt", [h], timeout=15)
            except Exception:
                errors += 1
                continue
            if not tx or not rc:
                errors += 1
                continue
            sender = (tx.get("from") or "").lower()
            if not sender:
                continue
            to = (tx.get("to") or "").lower()
            selector = (tx.get("input") or "0x")[:10]
            native_sent = _hi(tx.get("value"))
            gas_used = _hi(rc.get("gasUsed"))
            eff = rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
            gas_price = _hi(eff)
            gas_native = gas_used * gas_price

            net = {}
            for lg in (rc.get("logs") or []):
                topics = lg.get("topics") or []
                if not topics or topics[0] != TRANSFER or len(topics) < 3:
                    continue
                frm = "0x" + topics[1][-40:].lower()
                toa = "0x" + topics[2][-40:].lower()
                val = _hi(lg.get("data"))
                token = (lg.get("address") or "").lower()
                if not token or val == 0:
                    continue
                if frm == sender:
                    net[token] = net.get(token, 0) - val
                if toa == sender:
                    net[token] = net.get(token, 0) + val
            net = {k: v for k, v in net.items() if v != 0}
            if not net and native_sent == 0:
                continue

            tx_data.append({
                "tx": h,
                "block": _hi(rc.get("blockNumber")),
                "sender": sender,
                "to": to,
                "selector": selector,
                "native_sent": native_sent,
                "gas_native": gas_native,
                "net": net,
            })

        lc = LLAMA_CHAIN.get(chain, chain)
        tokens = set()
        for d in tx_data:
            tokens.update(d["net"].keys())

        coins = [f"{lc}:{t}" for t in tokens]
        native_ids = NATIVE_IDS.get(chain, DEFAULT_NATIVE)
        coins.extend(native_ids)
        prices = fetch_prices(coins)

        np = None
        for cid in native_ids:
            if cid.lower() in prices:
                np = prices[cid.lower()]
                break

        for tok in tokens:
            token_decimals(chain, tok, dec_cache)

        agg = {}
        diag["tx_checked"] = len(tx_data)
        diag["tokens"] = len(tokens)
        diag["native_price"] = np
        missing_tokens = []
        for tok in tokens:
            if prices.get(f"{lc}:{tok}".lower()) is None or dec_cache.get(f"{chain}:{tok}") is None:
                missing_tokens.append(tok)
        diag["prices_missing_tokens"] = sorted(missing_tokens)[:10]

        for d in tx_data:
            total_txs += 1
            missing = []
            token_usd = 0.0
            for tok, amt in d["net"].items():
                key = f"{lc}:{tok}".lower()
                price = prices.get(key)
                dec = dec_cache.get(f"{chain}:{tok}")
                if price is None or dec is None:
                    missing.append(tok)
                    continue
                token_usd += (amt / (10 ** dec)) * price

            if np is None:
                native_usd = None
                gas_usd = None
            else:
                native_usd = (d["native_sent"] / 1e18) * np
                gas_usd = (d["gas_native"] / 1e18) * np

            if missing or np is None:
                d["profit_usd"] = None
                d["missing_prices"] = missing
                d["priced"] = False
                continue

            profit = token_usd - native_usd - gas_usd
            d["profit_usd"] = profit
            d["missing_prices"] = []
            d["priced"] = True
            d["gas_usd"] = gas_usd
            d["native_usd"] = native_usd
            priced_txs += 1

            if profit > 0:
                positive_txs += 1
                observed_net += profit
                observations.append({
                    "chain": chain,
                    "tx": d["tx"],
                    "block": d["block"],
                    "sender": d["sender"],
                    "to": d["to"],
                    "selector": d["selector"],
                    "profit_usd": round(profit, 6),
                    "gas_usd": round(gas_usd, 6),
                    "native_sent": d["native_sent"],
                })
                ag = agg.setdefault(d["sender"], {
                    "count": 0,
                    "sum": 0.0,
                    "gas_sum": 0.0,
                    "to_counts": {},
                    "txs": [],
                    "selectors": set(),
                })
                ag["count"] += 1
                ag["sum"] += profit
                ag["gas_sum"] += gas_usd
                if d["to"]:
                    ag["to_counts"][d["to"]] = ag["to_counts"].get(d["to"], 0) + 1
                ag["txs"].append(d["tx"])
                ag["selectors"].add(d["selector"])

        diag["priced_txs"] = sum(1 for d in tx_data if d.get("priced"))
        diag["positive_txs"] = sum(1 for d in tx_data if d.get("priced") and (d.get("profit_usd") or 0) > 0)

        for sender, ag in agg.items():
            if ag["count"] < 2:
                continue
            contract = ""
            if ag["to_counts"]:
                contract = max(ag["to_counts"].items(), key=lambda kv: kv[1])[0]
            sel = ",".join(sorted(ag["selectors"]))[:80]
            method = (
                f"Swap(V2/V3) ログ送信者のトークン純増×DefiLlama価格−送付ネイティブ−実測ガス。"
                f"観測窓 {start}-{latest} ({WINDOW_BLOCKS}ブロック) の観測 {ag['count']} 回（24h換算なし）。"
                f"呼び出し先 {contract} selector {sel}"
            )
            earners.append({
                "chain": chain,
                "address": sender,
                "contract": contract,
                "method": method,
                "count_24h": ag["count"],
                "est_profit_usd_24h": round(ag["sum"], 6),
                "gas_usd_avg": round(ag["gas_sum"] / ag["count"], 6) if ag["count"] else 0.0,
                "speed_race": "unknown",
                "evidence_tx": ag["txs"][:5],
                "observed_count": ag["count"],
                "window_blocks": WINDOW_BLOCKS,
                "window": [start, latest],
            })

        chain_diag[chain] = diag

    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)

    return {
        "opportunities": 0,
        "est_net_usd": 0.0,
        "positive": 0,
        "errors": errors,
        "earners": earners[:10],
        "observed": {
            "note": "scout の観測専用。当方の機会・純益には数えない。",
            "tx_checked": total_txs,
            "priced_txs": priced_txs,
            "positive_txs": positive_txs,
            "swap_logs": total_logs,
            "observed_net_usd": round(observed_net, 6),
            "observations": observations[:50],
            "chains": chain_diag,
            "window_blocks": WINDOW_BLOCKS,
        },
        "chains_ok": sum(1 for d in chain_diag.values() if "window" in d),
        "elapsed_sec": round(time.time() - t0, 2),
    }

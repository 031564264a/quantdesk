"""ds_scout_leftover_fork_liquidators（runner の scout 単位）。

Aave v3 互換フォークの清算イベント（LiquidationCall）を research レーンで読み、
同じ清算者アドレスが 2 取引以上・各取引 0.05 ドル以上で繰り返し利益を出している例を探す。
担保・債務の両方を api.llama.fi の実価格で評価し、実測の gasUsed/effectiveGasPrice を引く。
自己完結。
"""
import json
import time

import requests

NAME = "ds_scout_leftover_fork_liquidators"
INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"

# Aave v2/v3 互換 LiquidationCall(address,address,address,uint256,uint256,address,bool) の topic0
LIQ_TOPIC = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"

# 既存 ds_scout_leftover_liq の記録（mantle・optimism）と重ならないチェーンを調べる
CHAINS = ["bsc", "linea", "zksync", "gnosis", "celo"]
CHUNK = 2500
MAX_CHUNKS = 2
LOOKBACK_BLOCKS = CHUNK * MAX_CHUNKS
MAX_LOGS_PER_CHAIN = 120
MAX_RECEIPTS = 24
MAX_CANDIDATES = 8
MAX_TX_PER_CANDIDATE = 5
MIN_TX_NET_USD = 0.05

RPC_TIMEOUT = 8
PRICE_TIMEOUT = 8
TIME_BUDGET = 45

ZERO = "0x0000000000000000000000000000000000000000"

# DefiLlama coins API のチェーン名
LLAMA_CHAIN = {
    "bsc": "bsc",
    "linea": "linea",
    "zksync": "era",
    "gnosis": "xdai",
    "celo": "celo",
}

# ガス代のネイティブ資産価格（coingecko 経由で llama から取る）
NATIVE_CG = {
    "bsc": "coingecko:binancecoin",
    "linea": "coingecko:ethereum",
    "zksync": "coingecko:ethereum",
    "gnosis": "coingecko:xdai",
    "celo": "coingecko:celo",
}
DEFAULT_NATIVE_PRICE = 5000.0  # 価格が取れない時はガスを高めに見て利益を甘くしない


def _rpc(session, chain, method, params):
    url = RELAY + "/research/" + chain
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    r = session.post(url, json=payload, timeout=RPC_TIMEOUT,
                     headers={"Content-Type": "application/json", "X-QD-Caller": NAME})
    r.raise_for_status()
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError("rpc error")
    return j.get("result")


def _token_key(chain, token):
    lc = LLAMA_CHAIN.get(chain, chain)
    return (str(lc) + ":" + str(token).lower()).lower()


def _decode_liq(chain, lg):
    try:
        topics = lg.get("topics") or []
        if len(topics) < 4:
            return None
        if str(topics[0]).lower() != LIQ_TOPIC.lower():
            return None
        data = str(lg.get("data", "")).lower()
        if data.startswith("0x"):
            data = data[2:]
        if len(data) < 256:
            return None
        debt_amt = int(data[0:64], 16)
        coll_amt = int(data[64:128], 16)
        liq_word = data[128:192]
        liquidator = "0x" + liq_word[-40:].lower()
        coll = "0x" + str(topics[1])[-40:].lower()
        debt = "0x" + str(topics[2])[-40:].lower()
        tx = str(lg.get("transactionHash", "")).lower()
        block = int(str(lg.get("blockNumber", "0x0")), 16)
        pool = str(lg.get("address", "")).lower()
        if int(liquidator, 16) == 0:
            return None
        if debt_amt <= 0 or coll_amt <= 0 or not tx:
            return None
        return {
            "chain": chain,
            "tx": tx,
            "block": block,
            "pool": pool,
            "liquidator": liquidator,
            "coll": coll,
            "debt": debt,
            "coll_amt": coll_amt,
            "debt_amt": debt_amt,
        }
    except Exception:
        return None


def _fetch_prices(keys, t0):
    out = {}
    err = 0
    ks = sorted(keys)
    for i in range(0, len(ks), 20):
        if time.time() - t0 > TIME_BUDGET - 3:
            break
        part = ks[i:i + 20]
        url = "https://coins.llama.fi/prices/current/" + ",".join(part) + "?searchWidth=1h"
        try:
            r = requests.get(url, timeout=PRICE_TIMEOUT, headers={"X-QD-Caller": NAME})
            r.raise_for_status()
            j = r.json()
            coins = j.get("coins") or {}
            for k, v in coins.items():
                if isinstance(v, dict) and v.get("price") is not None:
                    out[str(k).lower()] = v
        except Exception:
            err = 1
            continue
    return out, err


def step(state):
    t0 = time.time()
    errors = 0
    opportunities = 0
    est_actual = 0.0
    positive = 0

    logs_seen = 0
    blocks_scanned = 0
    chains_ok = 0
    receipts_ok = 0
    priced_groups = 0
    unpriced_events = 0
    liquidators_seen = 0
    candidate_liquidators = 0
    earners = []
    earners_count = 0
    tokens_priced = 0

    session = requests.Session()
    try:
        chain_window = {}
        decoded_events = []
        tx_events = {}
        tx_block = {}

        for chain in CHAINS:
            if time.time() - t0 > TIME_BUDGET:
                break
            try:
                latest = _rpc(session, chain, "eth_getBlockByNumber", ["latest", False])
                if not latest:
                    errors += 1
                    continue
                latest_num = int(str(latest["number"]), 16)
                latest_ts = int(str(latest["timestamp"]), 16)
            except Exception:
                errors += 1
                continue

            chains_ok += 1
            start_num = max(1, latest_num - LOOKBACK_BLOCKS + 1)
            start_ts = latest_ts - 3600
            try:
                sb = _rpc(session, chain, "eth_getBlockByNumber", [hex(start_num), False])
                if sb and sb.get("timestamp") is not None:
                    start_ts = int(str(sb["timestamp"]), 16)
            except Exception:
                pass
            wsec = latest_ts - start_ts
            if wsec < 60:
                wsec = 3600
            chain_window[chain] = wsec

            cur = start_num
            chain_logs = []
            for _ in range(MAX_CHUNKS):
                if cur > latest_num or time.time() - t0 > TIME_BUDGET:
                    break
                end = min(latest_num, cur + CHUNK - 1)
                try:
                    logs = _rpc(session, chain, "eth_getLogs", [{
                        "fromBlock": hex(cur),
                        "toBlock": hex(end),
                        "topics": [LIQ_TOPIC],
                    }])
                except Exception:
                    errors += 1
                    break
                if logs:
                    if len(logs) > 400:
                        logs = logs[-400:]
                    chain_logs.extend(logs)
                blocks_scanned += end - cur + 1
                cur = end + 1

            if len(chain_logs) > MAX_LOGS_PER_CHAIN:
                chain_logs = chain_logs[-MAX_LOGS_PER_CHAIN:]
            logs_seen += len(chain_logs)

            for lg in chain_logs:
                ev = _decode_liq(chain, lg)
                if not ev:
                    continue
                decoded_events.append(ev)
                k = (chain, ev["tx"])
                tx_events.setdefault(k, []).append(ev)
                if ev["block"] > tx_block.get(k, 0):
                    tx_block[k] = ev["block"]

        by_liq = {}
        for ev in decoded_events:
            key = (ev["chain"], ev["liquidator"])
            by_liq.setdefault(key, []).append(ev)
        liquidators_seen = len(by_liq)

        cand = []
        for key, evs in by_liq.items():
            txs = {e["tx"] for e in evs}
            if len(txs) >= 2:
                ordered_txs = sorted(txs,
                                     key=lambda t: tx_block.get((key[0], t), 0),
                                     reverse=True)
                cand.append((len(txs), key, ordered_txs))
        cand.sort(key=lambda x: x[0], reverse=True)
        candidate_liquidators = len(cand)

        ordered_pairs = []
        seen_tx = set()
        for _, key, txs in cand[:MAX_CANDIDATES]:
            if time.time() - t0 > TIME_BUDGET:
                break
            group_added = 0
            for t in txs:
                if group_added >= MAX_TX_PER_CANDIDATE:
                    break
                pair = (key[0], t)
                if pair in seen_tx:
                    continue
                if len(ordered_pairs) >= MAX_RECEIPTS:
                    break
                seen_tx.add(pair)
                ordered_pairs.append(pair)
                group_added += 1
            if len(ordered_pairs) >= MAX_RECEIPTS:
                break

        receipts = {}
        fail_streak = 0
        for chain, tx in ordered_pairs:
            if time.time() - t0 > TIME_BUDGET:
                break
            try:
                r = _rpc(session, chain, "eth_getTransactionReceipt", [tx])
                if not r:
                    fail_streak += 1
                    if fail_streak >= 6:
                        break
                    continue
                st = r.get("status")
                if st is not None and int(str(st), 16) == 0:
                    fail_streak += 1
                    if fail_streak >= 6:
                        break
                    continue
                gas_used = int(str(r.get("gasUsed", "0x0")), 16)
                egp = r.get("effectiveGasPrice") or r.get("gasPrice") or "0x0"
                gas_price = int(str(egp), 16)
                if gas_used <= 0:
                    fail_streak += 1
                    if fail_streak >= 6:
                        break
                    continue
                receipts[(chain, tx)] = (gas_used, gas_price)
                receipts_ok += 1
                fail_streak = 0
            except Exception:
                errors += 1
                fail_streak += 1
                if fail_streak >= 6:
                    break

        token_keys = set()
        native_keys = set()
        for (chain, tx) in receipts:
            for ev in tx_events.get((chain, tx), []):
                if ev["coll"] != ZERO:
                    token_keys.add(_token_key(chain, ev["coll"]))
                if ev["debt"] != ZERO:
                    token_keys.add(_token_key(chain, ev["debt"]))
            nk = NATIVE_CG.get(chain)
            if nk:
                native_keys.add(nk.lower())

        prices = {}
        if token_keys or native_keys:
            prices, perr = _fetch_prices(token_keys | native_keys, t0)
            errors += perr
        tokens_priced = len(prices)

        native_price = {}
        for chain in CHAINS:
            nk = NATIVE_CG.get(chain)
            v = prices.get(nk.lower()) if nk else None
            if v and v.get("price") is not None:
                native_price[chain] = float(v["price"])
            else:
                native_price[chain] = DEFAULT_NATIVE_PRICE

        groups = {}
        for (chain, tx), gp in receipts.items():
            gas_used, gas_price = gp
            evs = tx_events.get((chain, tx)) or []
            if not evs:
                continue
            by_l = {}
            for ev in evs:
                by_l.setdefault(ev["liquidator"], []).append(ev)
            gas_usd = gas_used * gas_price / 1e18 * native_price.get(chain, DEFAULT_NATIVE_PRICE)
            gas_share = gas_usd / max(1, len(by_l))

            for liq, l_evs in by_l.items():
                gross = 0.0
                priced_here = 0
                for ev in l_evs:
                    pc = prices.get(_token_key(chain, ev["coll"])) if ev["coll"] != ZERO else None
                    pd = prices.get(_token_key(chain, ev["debt"])) if ev["debt"] != ZERO else None
                    if (not pc or not pd or pc.get("price") is None or pd.get("price") is None
                            or pc.get("decimals") is None or pd.get("decimals") is None):
                        unpriced_events += 1
                        continue
                    try:
                        cval = (ev["coll_amt"] / (10 ** int(pc["decimals"]))) * float(pc["price"])
                        dval = (ev["debt_amt"] / (10 ** int(pd["decimals"]))) * float(pd["price"])
                    except Exception:
                        unpriced_events += 1
                        continue
                    gross += cval - dval
                    priced_here += 1

                if priced_here == 0:
                    continue
                priced_groups += 1
                net = gross - gas_share
                if net < MIN_TX_NET_USD:
                    continue

                gkey = (chain, liq)
                g = groups.get(gkey)
                if g is None:
                    g = {"count": 0, "net_sum": 0.0, "gas_sum": 0.0, "txs": [], "pools": {}}
                    groups[gkey] = g
                g["count"] += 1
                g["net_sum"] += net
                g["gas_sum"] += gas_share
                g["txs"].append(tx)
                for ev in l_evs:
                    p = ev["pool"]
                    g["pools"][p] = g["pools"].get(p, 0) + 1

                opportunities += 1
                est_actual += net
                positive += 1

        raw = []
        for (chain, liq), g in groups.items():
            evid = []
            for t in g["txs"]:
                if t not in evid:
                    evid.append(t)
            if len(evid) < 2:
                continue
            wsec = chain_window.get(chain, 3600)
            scale = 86400.0 / max(float(wsec), 3600.0)
            count24 = int(round(g["count"] * scale))
            if count24 < 2:
                count24 = 2
            est24 = round(g["net_sum"] * scale, 4)
            gas_avg = round(g["gas_sum"] / max(1, g["count"]), 6)
            contract = ""
            if g["pools"]:
                contract = max(g["pools"].items(), key=lambda kv: kv[1])[0]
            raw.append({
                "chain": chain,
                "address": liq,
                "contract": contract,
                "method": "liquidationCall（Aave v3 互換フォークの清算）",
                "count_24h": count24,
                "est_profit_usd_24h": est24,
                "gas_usd_avg": gas_avg,
                "speed_race": "unknown",
                "evidence_tx": evid[:5],
            })

        raw.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)
        earners_count = len(raw)
        earners = raw[:10]

    except Exception:
        errors += 1

    try:
        session.close()
    except Exception:
        pass

    return {
        "opportunities": opportunities,
        "est_net_usd": round(est_actual, 4),
        "positive": positive,
        "errors": errors,
        "earners": earners,
        "earners_count": earners_count,
        "logs_seen": logs_seen,
        "blocks_scanned": blocks_scanned,
        "chains_ok": chains_ok,
        "liquidators_seen": liquidators_seen,
        "candidate_liquidators": candidate_liquidators,
        "receipts": receipts_ok,
        "priced_groups": priced_groups,
        "unpriced_events": unpriced_events,
        "tokens_priced": tokens_priced,
        "window_blocks": LOOKBACK_BLOCKS,
    }

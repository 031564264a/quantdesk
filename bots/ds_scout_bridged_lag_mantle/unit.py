"""ds_scout_bridged_lag_mantle: Mantle のブリッジ資産（0x0 mint）を含む Swap を調べ、
同一アドレス（送信者または呼び出し先契約）が繰り返しプラスになっている候補を notes/earners 用に返す scout。
自己完結。research レーンだけを読む。署名・送金・ファイル操作なし。
"""
import json
import time
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
CALLER = "ds_scout_bridged_lag_mantle"
CHAIN = "mantle"
RELAY = "http://127.0.0.1:8545"
BLOCKS = 200
MAX_RECEIPTS = 12
MAX_EARNERS = 10


def _topic(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


TRANSFER_TOPIC = _topic("Transfer(address,address,uint256)")
SWAP_V2_TOPIC = _topic("Swap(address,uint256,uint256,uint256,uint256,address)")
SWAP_V3_TOPIC = _topic("Swap(address,address,int256,int256,uint160,uint128,int24)")
ZERO_TOPIC = "0x" + "0" * 64


def _rpc(method, params, timeout=15):
    url = f"{RELAY}/research/{CHAIN}"
    r = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER, "Content-Type": "application/json"}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"]))
    return j.get("result")


def _get_logs(from_b, to_b, topics, timeout=20):
    try:
        return _rpc("eth_getLogs", [{"fromBlock": hex(from_b), "toBlock": hex(to_b), "topics": topics}], timeout=timeout) or []
    except Exception:
        return []


def _swap_logs(from_b, to_b):
    logs = _get_logs(from_b, to_b, [[SWAP_V2_TOPIC, SWAP_V3_TOPIC]])
    if logs:
        return logs
    logs = _get_logs(from_b, to_b, [SWAP_V2_TOPIC])
    if logs:
        return logs
    return _get_logs(from_b, to_b, [SWAP_V3_TOPIC])


def _decimals(token, cache):
    if token in cache:
        return cache[token]
    try:
        res = _rpc("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=10)
        if res and res != "0x":
            d = int(res, 16)
            if 0 <= d <= 36:
                cache[token] = d
                return d
    except Exception:
        pass
    cache[token] = None
    return None


def _fetch_prices(tokens):
    out = {}
    if not tokens:
        return out
    keys = [f"{CHAIN}:{t.lower()}" for t in tokens]
    for i in range(0, len(keys), 40):
        chunk = keys[i:i + 40]
        try:
            url = "https://coins.llama.fi/prices/current/" + ",".join(chunk)
            j = requests.get(url, timeout=15).json()
            for k, v in (j.get("coins") or {}).items():
                if isinstance(v, dict) and v.get("price") is not None:
                    out[k.lower()] = float(v["price"])
        except Exception:
            continue
    return out


def _native_price():
    for key in ("coingecko:mantle", "mantle:0x0000000000000000000000000000000000000000"):
        try:
            url = "https://coins.llama.fi/prices/current/" + key
            j = requests.get(url, timeout=10).json()
            for v in (j.get("coins") or {}).values():
                if isinstance(v, dict) and v.get("price") is not None:
                    return float(v["price"])
        except Exception:
            continue
    return 0.0


def step(state: dict) -> dict:
    if not isinstance(state, dict):
        state = {}
    t0 = time.time()
    dec_cache = state.setdefault("decimals", {})
    errors = 0
    earners = []
    opportunities = 0
    est_net = 0.0
    positive = 0
    latest = 0
    window_blocks = BLOCKS
    span_sec = 0.0
    block_sec = 2.0
    scale = 0.0
    native_price = 0.0
    scanned_txs = 0
    tokens_seen = 0
    tokens_priced = 0
    bridge_tokens_n = 0

    try:
        latest = int(_rpc("eth_blockNumber", []), 16)
        from_b = max(0, latest - BLOCKS + 1)
        try:
            b1 = _rpc("eth_getBlockByNumber", [hex(latest), False])
            b0 = _rpc("eth_getBlockByNumber", [hex(from_b), False])
            ts1 = int(b1["timestamp"], 16)
            ts0 = int(b0["timestamp"], 16)
            span_sec = max(1.0, float(ts1 - ts0))
            block_sec = span_sec / max(1, BLOCKS - 1)
        except Exception:
            span_sec = float(BLOCKS * 2)
            block_sec = 2.0
        scale = 86400.0 / span_sec if span_sec > 0 else 0.0

        # ブリッジ資産の目印：0x0 からの Transfer（mint）
        mint_logs = _get_logs(from_b, latest, [TRANSFER_TOPIC, ZERO_TOPIC])
        bridge_tokens = set()
        for lg in mint_logs[:500]:
            addr = (lg.get("address") or "").lower()
            if addr:
                bridge_tokens.add(addr)
        bridge_tokens_n = len(bridge_tokens)

        sw_logs = _swap_logs(from_b, latest)
        tx_hashes = []
        seen = set()
        for lg in sw_logs:
            h = (lg.get("transactionHash") or "").lower()
            if h and h not in seen:
                seen.add(h)
                tx_hashes.append(h)
                if len(tx_hashes) >= MAX_RECEIPTS:
                    break
        opportunities = len(tx_hashes)
        scanned_txs = len(tx_hashes)

        native_price = _native_price()
        records = []
        all_tokens = set()
        mints = bridge_tokens

        for txh in tx_hashes:
            try:
                rc = _rpc("eth_getTransactionReceipt", [txh], timeout=15)
                if not rc:
                    continue
                sender = (rc.get("from") or "").lower()
                to_addr = (rc.get("to") or "").lower()
                if not sender:
                    continue
                gas_used = int(rc.get("gasUsed", "0x0"), 16)
                gas_price = int(rc.get("effectiveGasPrice", rc.get("gasPrice", "0x0")), 16)
                gas_native = (gas_used * gas_price) / 1e18
                deltas = {}
                tx_tokens = set()
                for lg in rc.get("logs", []):
                    tops = lg.get("topics") or []
                    if len(tops) != 3:
                        continue
                    if (tops[0] or "").lower() != TRANSFER_TOPIC:
                        continue
                    data = lg.get("data") or "0x"
                    if len(data) < 66:
                        continue
                    try:
                        val = int(data, 16)
                    except Exception:
                        continue
                    if val == 0:
                        continue
                    frm = "0x" + tops[1][-40:].lower()
                    to_ = "0x" + tops[2][-40:].lower()
                    token = (lg.get("address") or "").lower()
                    if not token:
                        continue
                    tx_tokens.add(token)
                    if frm != "0x" + "0" * 40:
                        d = deltas.setdefault(frm, {})
                        d[token] = d.get(token, 0) - val
                    if to_ != "0x" + "0" * 40:
                        d = deltas.setdefault(to_, {})
                        d[token] = d.get(token, 0) + val
                if not deltas:
                    continue
                if not (tx_tokens & mints):
                    continue
                all_tokens.update(tx_tokens)
                records.append({"tx": txh, "sender": sender, "to": to_addr,
                                "gas_native": gas_native, "deltas": deltas, "tokens": tx_tokens})
            except Exception:
                errors += 1
                continue

        tokens_seen = len(all_tokens)
        decs = {}
        for t in list(all_tokens)[:80]:
            d = _decimals(t, dec_cache)
            if d is not None:
                decs[t] = d
        prices = _fetch_prices(list(all_tokens)[:80])
        priced_tokens = set()
        for t in all_tokens:
            key = f"{CHAIN}:{t.lower()}"
            if t in decs and key in prices:
                priced_tokens.add(t)
        tokens_priced = len(priced_tokens)

        agg = {}
        for rec in records:
            addr_list = [rec["sender"]]
            if rec["to"] and rec["to"] != rec["sender"]:
                addr_list.append(rec["to"])
            for addr in addr_list:
                dmap = rec["deltas"].get(addr)
                if not dmap:
                    continue
                value = 0.0
                ok = True
                for token, delta in dmap.items():
                    if delta == 0:
                        continue
                    if token not in priced_tokens:
                        ok = False
                        break
                    dec = decs.get(token)
                    price = prices.get(f"{CHAIN}:{token.lower()}")
                    if dec is None or price is None:
                        ok = False
                        break
                    value += (delta / (10 ** dec)) * price
                if not ok:
                    continue
                gas_usd = rec["gas_native"] * native_price if addr == rec["sender"] else 0.0
                net = value - gas_usd
                a = agg.setdefault(addr, {"count": 0, "profit": 0.0, "gas_sum": 0.0,
                                          "txs": [], "contracts": {}, "pos": 0})
                a["count"] += 1
                a["profit"] += net
                a["gas_sum"] += gas_usd
                if net > 0:
                    a["pos"] += 1
                if len(a["txs"]) < 5:
                    a["txs"].append(rec["tx"])
                if addr == rec["sender"]:
                    c = rec["to"] or addr
                else:
                    c = addr
                a["contracts"][c] = a["contracts"].get(c, 0) + 1

        cand = []
        for addr, a in agg.items():
            if a["count"] >= 2 and a["profit"] > 0:
                cand.append((addr, a))
        cand.sort(key=lambda x: x[1]["profit"], reverse=True)
        for addr, a in cand[:MAX_EARNERS]:
            contract = max(a["contracts"].items(), key=lambda kv: kv[1])[0] if a["contracts"] else addr
            count_24h = int(round(a["count"] * scale)) if scale > 0 else a["count"]
            profit_24h = round(a["profit"] * scale, 4) if scale > 0 else round(a["profit"], 4)
            gas_avg = round(a["gas_sum"] / max(1, a["count"]), 6)
            earners.append({
                "chain": CHAIN,
                "address": addr,
                "contract": contract,
                "method": "bridged-asset thin-pool swap（0x0 mint のブリッジ資産を含む Swap。トークン正味増減×llama実価格−送付ネイティブ・ガス）",
                "count_24h": count_24h,
                "est_profit_usd_24h": profit_24h,
                "gas_usd_avg": gas_avg,
                "speed_race": "unknown",
                "evidence_tx": a["txs"][:3],
                "role": "from" if contract != addr else "contract",
                "count_window": a["count"],
                "positive_window": a["pos"],
                "profit_window_usd": round(a["profit"], 4),
                "window_blocks": BLOCKS
            })
        est_net = round(sum(max(0.0, e["est_profit_usd_24h"]) for e in earners), 4)
        positive = sum(1 for e in earners if e["est_profit_usd_24h"] > 0)
    except Exception:
        errors += 1

    return {
        "errors": errors,
        "opportunities": opportunities,
        "est_net_usd": est_net,
        "positive": positive,
        "earners": earners,
        "latest_block": latest,
        "window_blocks": window_blocks,
        "blocks_span_sec": round(span_sec, 1),
        "avg_block_sec": round(block_sec, 3),
        "scale_to_24h": round(scale, 2),
        "scanned_txs": scanned_txs,
        "mint_tokens": bridge_tokens_n,
        "tokens_seen": tokens_seen,
        "tokens_priced": tokens_priced,
        "native_price_usd": native_price,
        "sec": round(time.time() - t0, 2),
    }

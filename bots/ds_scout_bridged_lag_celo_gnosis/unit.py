"""ds_scout_bridged_lag_celo_gnosis（scout）: bridged-asset-lag 型の稼ぎ手を探す。

celo と gnosis の V2/V3 Swap ログを research レーンで読み、receipt の Transfer から
送信者の ERC20 正味増減を出し、DefiLlama の実価格（本拠地と同じ価格）で評価して
送付ネイティブと実測ガスを引く。同じアドレスが繰り返しプラスを出していれば earners に載せる。
取引の送信・署名・ファイル操作はしない。自己完結。
"""
import time

import requests

INTERVAL_SEC = 1200
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_bridged_lag_celo_gnosis"

TOPIC_SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
TOPIC_SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TOPIC_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

MAX_TXS_PER_CHAIN = 8
DEADLINE_SEC = 40

# native はガス代の換算に使うラップ済みネイティブ（celo: CELO ERC20、gnosis: WXDAI）
CHAINS = {
    "celo": {"window_blocks": 600, "native": "0x471ece3750da237f93b8e339c536989b8978a438", "llama": ("celo",)},
    "gnosis": {"window_blocks": 300, "native": "0xe91d153e0b41518a2ce8dd3d7944fa863463a97d", "llama": ("gnosis", "xdai")},
}


def _rpc(chain, method, params, timeout=15):
    r = requests.post(
        f"{RELAY}/research/{chain}",
        headers={"Content-Type": "application/json", "X-QD-Caller": CALLER},
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def _get_logs(chain, from_b, to_b):
    q = {"fromBlock": hex(from_b), "toBlock": hex(to_b), "topics": [[TOPIC_SWAP_V2, TOPIC_SWAP_V3]]}
    try:
        return _rpc(chain, "eth_getLogs", [q]) or []
    except Exception:  # noqa: BLE001
        mid = (from_b + to_b) // 2
        out = []
        for a, b in ((from_b, mid), (mid + 1, to_b)):
            try:
                out.extend(_rpc(chain, "eth_getLogs", [{"fromBlock": hex(a), "toBlock": hex(b),
                                                        "topics": [[TOPIC_SWAP_V2, TOPIC_SWAP_V3]]}]) or [])
            except Exception:  # noqa: BLE001
                pass
        return out


def _llama_prices(keys):
    out = {}
    for i in range(0, len(keys), 40):
        chunk = keys[i:i + 40]
        try:
            j = requests.get("https://coins.llama.fi/prices/current/" + ",".join(chunk), timeout=15).json()
        except Exception:  # noqa: BLE001
            continue
        for k, v in (j.get("coins") or {}).items():
            try:
                out[str(k).lower()] = float(v["price"])
            except Exception:  # noqa: BLE001
                pass
    return out


def _decimals(chain, token, cache):
    key = f"{chain}:{token}"
    if key in cache:
        try:
            return int(cache[key])
        except Exception:  # noqa: BLE001
            return 18
    d = 18
    try:
        res = _rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=10)
        if res and res != "0x":
            v = int(res, 16)
            if 0 < v <= 36:
                d = v
    except Exception:  # noqa: BLE001
        pass
    cache[key] = d
    return d


def step(state):
    t0 = time.time()
    errors = 0
    dec_cache = state.setdefault("decimals", {})
    earners = []
    explored = {}

    for chain, cfg in CHAINS.items():
        info = {"chain": chain, "window_blocks": cfg["window_blocks"], "swap_logs": 0, "swap_txs": 0,
                "processed_txs": 0, "priced_txs": 0, "unpriced_txs": 0, "failed_txs": 0}
        try:
            head = int(_rpc(chain, "eth_blockNumber", []), 16)
            start = max(head - cfg["window_blocks"] + 1, 0)
            logs = _get_logs(chain, start, head)
        except Exception as e:  # noqa: BLE001
            errors += 1
            info["error"] = str(e)[:160]
            explored[chain] = info
            continue
        info["head_block"] = head
        # 窓の秒数（24 時間換算に使う）
        try:
            b0 = _rpc(chain, "eth_getBlockByNumber", [hex(start), False])
            b1 = _rpc(chain, "eth_getBlockByNumber", [hex(head), False])
            window_sec = max(int(b1["timestamp"], 16) - int(b0["timestamp"], 16), 1)
        except Exception:  # noqa: BLE001
            window_sec = cfg["window_blocks"] * 2
        info["window_sec"] = window_sec

        info["swap_logs"] = len(logs)
        seen, txs = set(), []
        for lg in logs:
            h = lg.get("transactionHash")
            if h and h not in seen:
                seen.add(h)
                txs.append(h)
        info["swap_txs"] = len(txs)
        if len(txs) > MAX_TXS_PER_CHAIN:
            stride = len(txs) / float(MAX_TXS_PER_CHAIN)
            txs = [txs[int(i * stride)] for i in range(MAX_TXS_PER_CHAIN)]

        collected = []
        for h in txs:
            if time.time() - t0 > DEADLINE_SEC:
                break
            info["processed_txs"] += 1
            try:
                rec = _rpc(chain, "eth_getTransactionReceipt", [h])
                if not rec or rec.get("status") not in (None, "0x1"):
                    info["failed_txs"] += 1
                    continue
                tx = _rpc(chain, "eth_getTransactionByHash", [h]) or {}
                sender = (rec.get("from") or tx.get("from") or "").lower()
                to = (rec.get("to") or tx.get("to") or "").lower()
                if not sender:
                    info["failed_txs"] += 1
                    continue
                value_wei = int(tx.get("value") or "0x0", 16)
                gas_used = int(rec.get("gasUsed") or "0x0", 16)
                gp = rec.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
                gas_cost_wei = gas_used * int(gp, 16)
                delta = {}
                for lg in rec.get("logs") or []:
                    topics = lg.get("topics") or []
                    if len(topics) != 3 or (topics[0] or "").lower() != TOPIC_TRANSFER:
                        continue
                    tok = (lg.get("address") or "").lower()
                    frm = ("0x" + topics[1][-40:]).lower()
                    dst = ("0x" + topics[2][-40:]).lower()
                    try:
                        val = int(lg.get("data") or "0x0", 16)
                    except Exception:  # noqa: BLE001
                        continue
                    if val == 0:
                        continue
                    if frm == sender:
                        delta[tok] = delta.get(tok, 0) - val
                    if dst == sender:
                        delta[tok] = delta.get(tok, 0) + val
                delta = {k: v for k, v in delta.items() if v != 0}
                if not delta:
                    info["unpriced_txs"] += 1
                    continue
                collected.append({"tx": h, "sender": sender, "to": to, "delta": delta,
                                  "value_wei": value_wei, "gas_cost_wei": gas_cost_wei})
            except Exception:  # noqa: BLE001
                info["failed_txs"] += 1

        if not collected:
            explored[chain] = info
            continue

        keys = []
        for lk in cfg["llama"]:
            keys.append(f"{lk}:{cfg['native']}")
        for c in collected:
            for tok in c["delta"]:
                for lk in cfg["llama"]:
                    keys.append(f"{lk}:{tok}")
        keys = list(dict.fromkeys(keys))
        prices = _llama_prices(keys)

        def price_of(tok):
            for lk in cfg["llama"]:
                p = prices.get(f"{lk}:{tok}")
                if p is not None:
                    return p
            return None

        native_px = price_of(cfg["native"])
        if native_px is None:
            errors += 1
            info["price_error"] = True
            explored[chain] = info
            continue

        scale = min(86400.0 / float(window_sec), 2000.0)
        info["scale_to_24h"] = round(scale, 2)

        agg = {}
        for c in collected:
            net = 0.0
            ok = True
            used = []
            for tok, d in c["delta"].items():
                px = price_of(tok)
                if px is None:
                    ok = False
                    continue
                dec = _decimals(chain, tok, dec_cache)
                net += d / float(10 ** dec) * px
                used.append(tok)
            if not ok or not used:
                info["unpriced_txs"] += 1
                continue
            gas_usd = c["gas_cost_wei"] / 1e18 * native_px
            value_usd = c["value_wei"] / 1e18 * native_px
            net -= gas_usd + value_usd
            info["priced_txs"] += 1
            a = agg.setdefault(c["sender"], {"address": c["sender"], "to_counts": {}, "count": 0,
                                             "pos": 0, "profit": 0.0, "gas": [], "evidence": [], "tokens": {}})
            a["count"] += 1
            if net > 0:
                a["pos"] += 1
            a["profit"] += net
            a["gas"].append(gas_usd)
            if c["to"]:
                a["to_counts"][c["to"]] = a["to_counts"].get(c["to"], 0) + 1
            a["evidence"].append(c["tx"])
            for tok in used:
                a["tokens"][tok] = a["tokens"].get(tok, 0) + 1

        for a in agg.values():
            cnt = a["count"]
            prof = a["profit"]
            if cnt < 1 or prof <= 0:
                continue
            share = a["pos"] / float(cnt)
            if share < 0.5:
                continue
            contract = a["address"]
            if a["to_counts"]:
                contract = sorted(a["to_counts"].items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
            earners.append({
                "chain": chain,
                "address": a["address"],
                "contract": contract,
                "method": ("bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。"
                           "Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 "
                           "− 送付ネイティブ − 実測ガス（window %d blocks・%.0fs、×%.0f で24時間換算）"
                           % (cfg["window_blocks"], window_sec, scale)),
                "count_24h": round(cnt * scale, 2),
                "est_profit_usd_24h": round(prof * scale, 4),
                "gas_usd_avg": round(sum(a["gas"]) / float(cnt), 6),
                "speed_race": "unknown",
                "evidence_tx": a["evidence"][:5],
                "count_window": cnt,
                "est_profit_usd_window": round(prof, 4),
                "positive_share": round(share, 3),
                "top_tokens": [t for t, _ in sorted(a["tokens"].items(), key=lambda kv: (-kv[1], kv[0]))[:3]],
                "window_blocks": cfg["window_blocks"],
                "window_sec": round(window_sec, 1),
            })
        explored[chain] = info

    earners.sort(key=lambda e: (-e["est_profit_usd_24h"], e["chain"], e["address"]))
    earners = earners[:10]
    if len(dec_cache) > 400:
        for k in list(dec_cache.keys())[: len(dec_cache) - 400]:
            dec_cache.pop(k, None)

    return {
        "opportunities": len(earners),
        "est_net_usd": round(sum(e["est_profit_usd_window"] for e in earners), 4),
        "positive": sum(1 for e in earners if e["est_profit_usd_window"] > 0),
        "errors": errors,
        "earners": earners,
        "chains": list(CHAINS.keys()),
        "explored": explored,
        "elapsed_sec": round(time.time() - t0, 2),
    }

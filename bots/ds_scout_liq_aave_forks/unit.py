"""ds_scout_liq_aave_forks（scout）: Aave v3 互換フォーク（ZeroLend・Granary など）の清算
（LiquidationCall）を、まだ見ていない L2/チェーン（linea・zksync・metis・gnosis）で読む。
正規の Aave Pool アドレスに絞る既存 scout と違い、topic0 だけで拾うのでフォークの清算も入る。
同じ清算者（送信者・呼び出し先の契約）が繰り返し利益を出しているかを earners にまとめる。
自己完結。runner の state にだけ保存し、ファイルは書かない。"""
import time
import requests

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_liq_aave_forks"

# Aave v3 / 互換: LiquidationCall(address indexed collateral, address indexed debt,
#   address indexed user, uint256 debtToCover, uint256 liquidatedCollateralAmount, bool receiveAToken)
LIQ_TOPIC = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"

CHAINS = ["linea", "zksync", "metis", "gnosis"]
WINDOW = {"linea": 1200, "zksync": 1800, "metis": 900, "gnosis": 600}
CHUNK = {"linea": 300, "zksync": 300, "metis": 300, "gnosis": 300}
WRAPPED = {
    "linea": "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f",
    "zksync": "0x5aea5775959fbc2557cc8789bc1bf90a239d9a91",
    "metis": "0x75cb093e4d61d2a2e65d8e0bbb01de8d89b53481",
    "gnosis": "0xe91d153e0b41518a2ce8dd3d7944fa863463a97d",
}
NATIVE_USD = {"linea": 3000.0, "zksync": 3000.0, "metis": 40.0, "gnosis": 1.0}

HOUR = 3600
DAY = 86400
MAX_ANALYZE = 40


def _rpc(chain, method, params, timeout=25):
    r = requests.post(f"{RELAY}/research/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and "error" in j:
        raise RuntimeError(str(j["error"].get("message", "rpc")))
    return j.get("result")


def _get_logs(chain, from_b, to_b, errors):
    out = []
    step = CHUNK.get(chain, 300)
    b = from_b
    while b <= to_b:
        e = min(b + step - 1, to_b)
        try:
            res = _rpc(chain, "eth_getLogs",
                       [{"fromBlock": hex(b), "toBlock": hex(e), "topics": [LIQ_TOPIC]}])
            out.extend(res or [])
        except Exception:  # noqa: BLE001
            errors["logs"] = errors.get("logs", 0) + 1
            errors["missed_blocks"] = errors.get("missed_blocks", 0) + (e - b + 1)
        b = e + 1
    return out


def _word(data, i):
    s = data[2:] if data.startswith("0x") else data
    return int(s[i * 64:(i + 1) * 64], 16)


def _addr(topic):
    return ("0x" + topic[-40:]).lower()


def _price_batch(chain, assets, cache, errors):
    need = sorted({a.lower() for a in assets if a})
    need = [a for a in need if a not in cache]
    if not need:
        return
    coins = ",".join(f"{chain}:{a}" for a in need)
    try:
        j = requests.get("https://coins.llama.fi/prices/current/" + coins, timeout=20).json()
        for k, v in (j.get("coins") or {}).items():
            a = k.split(":", 1)[1].lower()
            cache[a] = {"price": float(v.get("price") or 0), "decimals": int(v.get("decimals") or 0)}
    except Exception:  # noqa: BLE001
        errors["price"] = errors.get("price", 0) + 1
    for a in need:
        cache.setdefault(a, None)


def _value(amount, asset, cache):
    info = cache.get(asset.lower())
    if not info or not info.get("decimals"):
        return None
    return amount / (10 ** info["decimals"]) * info["price"]


def step(state):
    now = int(time.time())
    if now - state.get("price_cache_ts", 0) > HOUR:
        state["price_cache"] = {}
        state["price_cache_ts"] = now
    cache = state.setdefault("price_cache", {})
    errors = {}
    scanned = {}
    analyzed = 0
    unvalued = []
    new_records = []

    for chain in CHAINS:
        try:
            latest = int(_rpc(chain, "eth_blockNumber", []), 16)
        except Exception:  # noqa: BLE001
            errors[chain] = errors.get(chain, 0) + 1
            continue
        from_b = max(0, latest - WINDOW.get(chain, 900))
        logs = _get_logs(chain, from_b, latest, errors)
        scanned[chain] = {"from": from_b, "to": latest, "logs": len(logs)}

        decs = []
        assets = set()
        for lg in logs:
            try:
                t = lg["topics"]
                if len(t) < 4:
                    continue
                data = lg.get("data", "0x")
                decs.append({
                    "tx": lg["transactionHash"],
                    "block": int(lg["blockNumber"], 16),
                    "coll": _addr(t[1]),
                    "debt": _addr(t[2]),
                    "debt_amt": _word(data, 0),
                    "coll_amt": _word(data, 1),
                })
                assets.add(_addr(t[1]))
                assets.add(_addr(t[2]))
            except Exception:  # noqa: BLE001
                errors["decode"] = errors.get("decode", 0) + 1
        w = WRAPPED.get(chain)
        if w:
            assets.add(w)
        if assets:
            _price_batch(chain, assets, cache, errors)
        native_px = (cache.get(w.lower()) or {}).get("price") if w else None
        native_px = native_px or NATIVE_USD.get(chain, 3000.0)

        for d in decs:
            if analyzed >= MAX_ANALYZE:
                break
            analyzed += 1
            try:
                rc = _rpc(chain, "eth_getTransactionReceipt", [d["tx"]])
            except Exception:  # noqa: BLE001
                errors["receipt"] = errors.get("receipt", 0) + 1
                continue
            if not rc:
                continue
            sender = (rc.get("from") or "").lower()
            contract = (rc.get("to") or "").lower() or None
            try:
                gas_used = int(rc.get("gasUsed") or "0x0", 16)
                gas_price = int(rc.get("effectiveGasPrice") or "0x0", 16)
            except Exception:  # noqa: BLE001
                gas_used, gas_price = 0, 0
            gas_usd = gas_used * gas_price / 1e18 * native_px
            coll_val = _value(d["coll_amt"], d["coll"], cache)
            debt_val = _value(d["debt_amt"], d["debt"], cache)
            if coll_val is None or debt_val is None:
                unvalued.append({"chain": chain, "coll": d["coll"], "debt": d["debt"]})
                continue
            profit = coll_val - debt_val - gas_usd
            new_records.append({
                "ts": now, "chain": chain, "block": d["block"],
                "liquidator": sender, "contract": contract,
                "profit": round(profit, 6), "gas": round(gas_usd, 6),
                "tx": d["tx"],
            })

    hist = [h for h in state.setdefault("hist", []) if now - h["ts"] <= DAY]
    hist.extend(new_records)
    state["hist"] = hist

    block_liq = {}
    for h in hist:
        block_liq.setdefault((h["chain"], h["block"]), set()).add(h["liquidator"])
    race_yes = set()
    for (ch, _blk), s in block_liq.items():
        if len(s) > 1:
            for li in s:
                race_yes.add((ch, li))

    agg = {}
    for h in hist:
        if not h["liquidator"]:
            continue
        a = agg.setdefault((h["chain"], h["liquidator"]),
                           {"count": 0, "profit": 0.0, "gas": 0.0, "gn": 0, "contract": h["contract"], "txs": []})
        a["count"] += 1
        a["profit"] += h["profit"]
        if h["gas"] is not None:
            a["gas"] += h["gas"]
            a["gn"] += 1
        if h["contract"]:
            a["contract"] = h["contract"]
        if len(a["txs"]) < 5:
            a["txs"].append(h["tx"])

    earners = []
    for (chain, liq), a in sorted(agg.items(), key=lambda kv: kv[1]["profit"], reverse=True)[:10]:
        earners.append({
            "chain": chain,
            "address": liq,
            "contract": a["contract"] or liq,
            "method": "Aave v3 互換フォークの清算（LiquidationCall を呼ぶ）。利益＝没収担保の価値−返済債務−実測ガス",
            "count_24h": a["count"],
            "est_profit_usd_24h": round(a["profit"], 6),
            "gas_usd_avg": round(a["gas"] / a["gn"], 6) if a["gn"] else 0,
            "speed_race": "yes" if (chain, liq) in race_yes else "unknown",
            "evidence_tx": a["txs"],
        })

    err_total = sum(v for v in errors.values() if isinstance(v, int))
    total_profit = round(sum(h["profit"] for h in hist), 6)
    positive = sum(1 for h in hist if h["profit"] > 0)
    return {
        "earners": earners,
        "scanned": scanned,
        "analyzed": analyzed,
        "unvalued_tokens": unvalued[:20],
        "opportunities": len(hist),
        "est_net_usd": total_profit,
        "positive": positive,
        "errors": err_total,
        "error_detail": errors,
        "note": "Aave v3 互換フォークの清算(LiquidationCall, topic0)を topic0 だけで拾う（正規 Pool アドレスに絞らないので ZeroLend・Granary などのフォーク清算も入る）。est＝没収担保の価値(coins.llama.fi)−返済債務−実測ガス(gasUsed×effectiveGasPrice×ネイティブ価格)。価格の取れない資産は数えず unvalued に残す＝利益は下限。count_24h/est_profit_usd_24h は state.hist の 24h 実測（初回は 24h 未満＝下限）。speed_race は同じブロックに別の清算者がいたら yes、いなければ unknown。割り込み（サンドイッチ・フロントラン）はしない。",
    }

"""ds_scout_liq_aave_alt（scout）: Aave v2/v3 互換フォークの清算（LiquidationCall）を research レーンで読み、
清算した主体（liquidator）ごとに実額の利益を積む。

利益 = 担保受取量×api.llama.fi の実価格 − 債務返済量×同実価格 − 実測ガス
（receipt の gasUsed × effectiveGasPrice × native の実価格）。
- getLogs はチェーンごとの上限（bsc 20 / avalanche 100 / base 500 …）に切って 1 step 1 区間ずつ進める。
- count_24h / est_profit_usd_24h は state に貯めた観測イベントのローリング24時間の実測合計（外挿しない）。
- 価格が取れない（confidence<0.5）ものは数えず unpriced_tokens に出す。
- 送信・署名・鍵・live レーンは一切使わない。自己完結（import は json/time/requests/Crypto.Hash のみ）。
"""
import json
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1200
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_liq_aave_alt"
LLAMA = "https://coins.llama.fi/prices/current/"

# chain -> {llama のチェーン名, 1回の getLogs で進めるブロック数, native 価格キー}
CHAIN = {
    "polygon":   {"llama": "polygon",   "span": 500,  "native": "coingecko:matic-network"},
    "bsc":       {"llama": "bsc",       "span": 20,   "native": "coingecko:binancecoin"},
    "avalanche": {"llama": "avalanche", "span": 100,  "native": "coingecko:avalanche-2"},
    "arbitrum":  {"llama": "arbitrum",  "span": 2000, "native": "coingecko:ethereum"},
    "optimism":  {"llama": "optimism",  "span": 500,  "native": "coingecko:ethereum"},
    "base":      {"llama": "base",      "span": 500,  "native": "coingecko:ethereum"},
    "gnosis":    {"llama": "xdai",      "span": 500,  "native": "coingecko:xdai"},
    "fantom":    {"llama": "fantom",    "span": 500,  "native": "coingecko:fantom"},
    "metis":     {"llama": "metis",     "span": 500,  "native": "coingecko:metis-token"},
    "celo":      {"llama": "celo",      "span": 500,  "native": "coingecko:celo"},
    "scroll":    {"llama": "scroll",    "span": 500,  "native": "coingecko:ethereum"},
    "linea":     {"llama": "linea",     "span": 500,  "native": "coingecko:ethereum"},
    "mantle":    {"llama": "mantle",    "span": 500,  "native": "coingecko:mantle"},
}

RECEIPT_BUDGET = 6          # 1 step で receipt を引く tx の上限（中継の容量を守る）
MAX_LOGS_PER_CHAIN = 30     # 1 チェーン 1 区間で処理する log の上限
KEEP_SEC = 86400


def _topic(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode("utf-8"))
    return "0x" + k.hexdigest()


# v3.1+（9引数）と v2/v3.0（8引数）。data の先頭2ワードはどちらも debtToCover / liquidatedCollateralAmount。
LIQ_TOPICS = [
    _topic("LiquidationCall(address,address,address,uint256,uint256,address,bool,uint256)"),
    _topic("LiquidationCall(address,address,address,uint256,uint256,address,bool)"),
]


def rpc(chain, method, params, timeout=25):
    r = requests.post(f"{RELAY}/research/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(f"{chain}:{method}:{str(j['error'].get('message'))[:90]}")
    return j.get("result")


def llama_prices(keys):
    """実価格（confidence>=0.5 だけ採用）。失敗は空 dict。"""
    out = {}
    keys = sorted(set(k for k in keys if k))
    for i in range(0, len(keys), 40):
        chunk = keys[i:i + 40]
        try:
            j = requests.get(LLAMA + ",".join(chunk), timeout=20,
                             headers={"X-QD-Caller": CALLER}).json()
        except Exception:  # noqa: BLE001
            continue
        for k, v in (j.get("coins") or {}).items():
            try:
                conf = float(v.get("confidence") or 0)
            except Exception:  # noqa: BLE001
                conf = 0.0
            if v and v.get("price") and conf >= 0.5:
                out[k] = {"price": float(v["price"]),
                          "decimals": int(v.get("decimals") or 18),
                          "symbol": v.get("symbol") or ""}
    return out


def words(data_hex):
    h = data_hex[2:] if data_hex.startswith("0x") else data_hex
    return [h[i:i + 64] for i in range(0, len(h), 64)]


def step(state):
    t0 = time.time()
    errors, error_detail, scanned, cands = 0, [], {}, []
    cursor = state.setdefault("cursor", {})

    for chain, cfg in CHAIN.items():
        if time.time() - t0 > 38:
            scanned.setdefault(chain, {"skipped": "time"})
            continue
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception as e:  # noqa: BLE001
            errors += 1
            error_detail.append(str(e)[:140])
            scanned[chain] = {"error": "blockNumber"}
            continue
        span = int(cfg["span"])
        cur = cursor.get(chain)
        if not cur or cur > head:
            cur = max(head - span, 0)
        start, end = cur, min(cur + span - 1, head)

        logs, used, ok = [], "", True
        for tp in LIQ_TOPICS:
            try:
                got = rpc(chain, "eth_getLogs", [{"fromBlock": hex(start), "toBlock": hex(end),
                                                   "topics": [tp]}]) or []
            except Exception as e:  # noqa: BLE001
                ok = False
                errors += 1
                error_detail.append(str(e)[:140])
                break
            if got:
                logs, used = got, tp
                break
        if not ok:
            scanned[chain] = {"from": start, "to": end, "error": "getLogs"}
            continue
        cursor[chain] = end + 1
        scanned[chain] = {"from": start, "to": end, "logs": len(logs), "topic": used[:12]}

        for lg in logs[:MAX_LOGS_PER_CHAIN]:
            try:
                tp = lg.get("topics") or []
                w = words(lg.get("data") or "0x")
                if len(tp) < 4 or len(w) < 3:
                    continue
                cands.append({
                    "chain": chain, "llama": cfg["llama"], "native": cfg["native"],
                    "coll": "0x" + tp[1][-40:].lower(),
                    "debt": "0x" + tp[2][-40:].lower(),
                    "user": "0x" + tp[3][-40:].lower(),
                    "liquidator": "0x" + w[2][-40:].lower(),
                    "coll_raw": int(w[1], 16), "debt_raw": int(w[0], 16),
                    "tx": lg.get("transactionHash") or "",
                    "block": int(lg.get("blockNumber") or "0x0", 16),
                })
            except Exception:  # noqa: BLE001
                errors += 1

    now = int(time.time())
    hist = [h for h in state.get("events", []) if isinstance(h, dict) and now - int(h.get("ts", 0)) <= KEEP_SEC][-4000:]
    state["events"] = hist

    gas_hist = {}
    for h in hist:
        if h.get("gas"):
            gas_hist.setdefault(h["chain"], []).append(float(h["gas"]))
    gas_fallback = {c: sorted(v)[len(v) // 2] for c, v in gas_hist.items()}

    keys = []
    for c in cands:
        keys += [f"{c['llama']}:{c['coll']}", f"{c['llama']}:{c['debt']}", c["native"]]
    px = llama_prices(keys)

    priced, unpriced, step_net, pos = 0, 0, 0.0, 0
    budget = RECEIPT_BUDGET
    for c in cands:
        pc = px.get(f"{c['llama']}:{c['coll']}")
        pd = px.get(f"{c['llama']}:{c['debt']}")
        pn = px.get(c["native"])
        if not pc or not pd or not pn:
            unpriced += 1
            continue
        coll_usd = c["coll_raw"] / (10 ** pc["decimals"]) * pc["price"]
        debt_usd = c["debt_raw"] / (10 ** pd["decimals"]) * pd["price"]
        gas_usd, contract, gas_src = 0.0, "", "fallback"
        if budget > 0 and c["tx"]:
            budget -= 1
            try:
                rc = rpc(c["chain"], "eth_getTransactionReceipt", [c["tx"]]) or {}
                gas_used = int(rc.get("gasUsed") or "0x0", 16)
                gp = int(rc.get("effectiveGasPrice") or rc.get("gasPrice") or "0x0", 16)
                gas_usd = gas_used * gp / 1e18 * pn["price"]
                tx = rpc(c["chain"], "eth_getTransactionByHash", [c["tx"]]) or {}
                contract = (tx.get("to") or "").lower()
                gas_src = "receipt"
            except Exception as e:  # noqa: BLE001
                errors += 1
                error_detail.append(str(e)[:140])
        if gas_src == "fallback":
            gas_usd = float(gas_fallback.get(c["chain"], 0.0))
        net = coll_usd - debt_usd - gas_usd
        priced += 1
        step_net += net
        if net > 0:
            pos += 1
        hist.append({"ts": now, "chain": c["chain"], "addr": c["liquidator"],
                     "contract": contract, "net": round(net, 6), "gas": round(gas_usd, 6),
                     "gas_src": gas_src, "tx": c["tx"], "block": c["block"],
                     "pair": f"{pc['symbol']}/{pd['symbol']}",
                     "px": f"llama:{c['llama']}:{c['coll']}"})

    agg = {}
    for h in hist:
        k = (h["chain"], h["addr"])
        a = agg.setdefault(k, {"chain": h["chain"], "address": h["addr"],
                               "contract": h.get("contract") or "", "n": 0,
                               "net": 0.0, "gas_sum": 0.0, "txs": []})
        a["n"] += 1
        a["net"] += float(h.get("net") or 0.0)
        a["gas_sum"] += float(h.get("gas") or 0.0)
        if len(a["txs"]) < 2 and h.get("tx"):
            a["txs"].append(h["tx"])
        if not a["contract"] and h.get("contract"):
            a["contract"] = h["contract"]

    earners = []
    for a in sorted(agg.values(), key=lambda x: -x["net"])[:10]:
        earners.append({
            "chain": a["chain"], "address": a["address"], "contract": a["contract"],
            "method": ("清算(LiquidationCall)を繰り返す liquidator。利益＝担保受取量×llama 実価格"
                       "−債務返済量×同実価格−実測ガス（receipt の gasUsed×effectiveGasPrice）"),
            "count_24h": a["n"],
            "est_profit_usd_24h": round(a["net"], 4),
            "gas_usd_avg": round(a["gas_sum"] / max(a["n"], 1), 6),
            "speed_race": "unknown",
            "evidence_tx": a["txs"],
        })

    return {
        "errors": errors,
        "opportunities": priced,
        "est_net_usd": round(step_net, 6),
        "positive": pos,
        "earners": earners,
        "scanned": scanned,
        "candidates": len(cands),
        "unpriced_tokens": unpriced,
        "events_kept": len(hist),
        "price_source": "api.llama.fi/coins（confidence>=0.5 のみ採用）",
        "error_detail": error_detail[:8],
        "note": ("Aave v2/v3 互換の LiquidationCall を research レーンで読み、担保受取×実価格−債務返済×実価格"
                 "−実測ガスで清算者の利益を出す。getLogs は bsc 20 / avalanche 100 / base・polygon 500 / arbitrum 2000"
                 "ブロックに分割し、1 step で各チェーン1区間だけ進める。count_24h と est_profit_usd_24h は"
                 "観測イベントのローリング24時間の実測合計（外挿しない、観測した分だけの下限）。"
                 "価格が取れないトークンは数えず unpriced_tokens に件数を出す。送信・署名はしない。"),
    }

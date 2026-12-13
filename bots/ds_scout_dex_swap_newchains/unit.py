"""ds_scout_dex_swap_newchains（scout）：まだ調べていない L2 で「繰り返し DEX 裁定で稼いでいる送信者」を探す。

- research レーンの中継だけで読む（送信・署名・鍵・ファイル操作なし）。
- 見るイベント：Uniswap v2 Swap / v3 Swap / v4 PoolManager Swap、と ERC20 Transfer（利益の集計用）。
- 利益の推定：tx.from のネイティブ残高（tx の直前 block と tx の block）の増分＝ガス込みの実測＋
  receipt の ERC20 Transfer から tx.from の純増を出し、decimals() と coins.llama.fi の価格で USD にする。
  価格が取れないトークンは数えない（＝利益は下限）。
- 速さ勝負：同じ block で利益プラスの送信者が複数いたら transactionIndex の小さい方を「先」とする。
  割り込み（サンドイッチ・フロントラン）はしない。
"""
import json
import time
from collections import defaultdict

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_dex_swap_newchains"
LANE = "research"
CHAINS = ["linea", "scroll", "ink", "soneium", "unichain", "worldchain"]

WINDOW = 300
MAX_TX_PER_CHAIN = 5
MAX_PRICE_KEYS = 12
MAX_DECIMALS_CALLS = 12
PRICE_TTL = 6 * 3600
ETH_USD_FALLBACK = 3000.0
TIME_BUDGET = 50
SEEN_KEEP = 1200


def topic0(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


SWAP_TOPICS = [
    topic0("Swap(address,uint256,uint256,uint256,uint256,address)"),
    topic0("Swap(address,address,int256,int256,uint160,uint128,int24)"),
    topic0("Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)"),
]
TRANSFER_TOPIC = topic0("Transfer(address,address,uint256)")


def rpc(session, chain, method, params, timeout=25):
    r = session.post("%s/%s/%s" % (RELAY, LANE, chain),
                     json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                     headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if j.get("error"):
        raise RuntimeError(json.dumps(j["error"])[:160])
    return j.get("result")


def swap_logs(session, chain, frm, to):
    span = to - frm
    for w in (span, span // 2, span // 4):
        if w <= 0:
            continue
        try:
            logs = rpc(session, chain, "eth_getLogs",
                       [{"fromBlock": hex(frm), "toBlock": hex(frm + w), "topics": [SWAP_TOPICS]}])
            return (logs or []), frm + w
        except Exception:
            continue
    raise RuntimeError("getLogs")


def prices(session, state, keys):
    cache = state.setdefault("prices", {})
    now = time.time()
    keys = [k for k in dict.fromkeys(keys) if k]
    want = [k for k in keys if k not in cache or now - cache[k][0] > PRICE_TTL]
    if want:
        try:
            r = session.get("https://coins.llama.fi/prices/current/" + ",".join(want[:MAX_PRICE_KEYS]),
                            timeout=15)
            coins = (r.json() or {}).get("coins") or {}
        except Exception:
            coins = {}
        low = {str(k).lower(): v for k, v in coins.items()}
        for k in want[:MAX_PRICE_KEYS]:
            c = coins.get(k) or low.get(k.lower())
            try:
                p = float(c["price"]) if c and c.get("price") else None
            except Exception:
                p = None
            if p:
                cache[k] = [now, p]
    out = {}
    for k in keys:
        if k in cache:
            out[k] = cache[k][1]
    return out


def decimals(session, state, chain, token, budget):
    cache = state.setdefault("decimals", {})
    k = chain + ":" + token
    if k in cache:
        return cache[k]
    if budget[0] <= 0:
        return None
    budget[0] -= 1
    try:
        res = rpc(session, chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        d = int(res, 16)
    except Exception:
        return None
    if 0 <= d <= 36:
        cache[k] = d
        return d
    return None


def step(state):
    t0 = time.time()
    session = requests.Session()
    errors = 0
    logs_errors = {}
    scanned = {}
    records = []

    eth_usd = prices(session, state, ["coingecko:ethereum"]).get("coingecko:ethereum") \
        or state.get("eth_usd") or ETH_USD_FALLBACK

    seen = state.setdefault("seen", {})
    done = state.setdefault("block_done", {})

    for chain in CHAINS:
        if time.time() - t0 > TIME_BUDGET:
            break
        try:
            head = int(rpc(session, chain, "eth_blockNumber", []), 16)
        except Exception:
            errors += 1
            logs_errors[chain] = "head"
            continue
        frm = max(0, head - WINDOW)
        try:
            logs, to_used = swap_logs(session, chain, frm, head)
        except Exception:
            errors += 1
            logs_errors[chain] = "logs"
            continue

        by_tx = defaultdict(int)
        for lg in logs:
            h = (lg.get("transactionHash") or "").lower()
            if h:
                by_tx[h] += 1

        seen_list = list(seen.get(chain, []))
        seen_c = set(seen_list)
        cands = sorted([h for h in by_tx if h not in seen_c], key=lambda h: -by_tx[h])[:MAX_TX_PER_CHAIN]
        ana = 0
        for h in cands:
            if time.time() - t0 > TIME_BUDGET:
                break
            try:
                tx = rpc(session, chain, "eth_getTransactionByHash", [h])
                if not tx or not tx.get("blockNumber"):
                    continue
                bn = int(tx["blockNumber"], 16)
                f = (tx.get("from") or "").lower()
                if not f:
                    continue
                bk = "%s:%s:%d" % (chain, f, bn)
                if bk in done:
                    seen_c.add(h)
                    seen_list.append(h)
                    continue
                rc = rpc(session, chain, "eth_getTransactionReceipt", [h]) or {}
                gas_used = int(rc.get("gasUsed") or "0x0", 16)
                gp = rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
                gas_wei = gas_used * int(gp, 16)
                bal_now = int(rpc(session, chain, "eth_getBalance", [f, hex(bn)]), 16)
                bal_pre = int(rpc(session, chain, "eth_getBalance", [f, hex(max(0, bn - 1))]), 16)

                gains = defaultdict(int)
                for lg in rc.get("logs") or []:
                    tps = lg.get("topics") or []
                    if len(tps) != 3 or (tps[0] or "").lower() != TRANSFER_TOPIC:
                        continue
                    try:
                        val = int(lg.get("data") or "0x0", 16)
                    except Exception:
                        continue
                    tok = (lg.get("address") or "").lower()
                    if not tok:
                        continue
                    if "0x" + (tps[1] or "")[-40:].lower() == f:
                        gains[tok] -= val
                    if "0x" + (tps[2] or "")[-40:].lower() == f:
                        gains[tok] += val

                done[bk] = 1
                seen_c.add(h)
                seen_list.append(h)
                ana += 1
                records.append({"chain": chain, "address": f, "tx": h, "block": bn,
                                "tx_index": int(tx.get("transactionIndex") or "0x0", 16),
                                "swaps": by_tx[h], "gas_wei": gas_wei,
                                "native_wei": bal_now - bal_pre,
                                "gains": {t: d for t, d in gains.items() if d > 0}})
            except Exception:
                errors += 1
                continue
        seen[chain] = seen_list[-SEEN_KEEP:]
        scanned[chain] = {"from": frm, "to": to_used, "swap_logs": len(logs),
                          "candidates": len(by_tx), "analyzed": ana}

    if len(done) > 4000:
        done = dict(list(done.items())[-2000:])
    state["block_done"] = done

    keys = ["coingecko:ethereum"]
    for r in records:
        for t in r["gains"]:
            keys.append(r["chain"] + ":" + t)
    px = prices(session, state, keys)
    eth_usd = px.get("coingecko:ethereum") or eth_usd
    state["eth_usd"] = round(eth_usd, 4)

    budget = [MAX_DECIMALS_CALLS]
    flat = []
    for r in records:
        profit = r["native_wei"] / 1e18 * eth_usd
        gas_usd = r["gas_wei"] / 1e18 * eth_usd
        unvalued = []
        for t, d in r["gains"].items():
            k = r["chain"] + ":" + t
            p = px.get(k) or px.get(k.lower())
            dec = decimals(session, state, r["chain"], t, budget) if p else None
            if not p or dec is None:
                unvalued.append(t)
                continue
            profit += d / (10 ** dec) * p
        flat.append({"chain": r["chain"], "address": r["address"], "tx": r["tx"],
                     "block": r["block"], "tx_index": r["tx_index"], "swaps": r["swaps"],
                     "profit_usd": round(profit, 6), "gas_usd": round(gas_usd, 6),
                     "unvalued": unvalued[:3]})

    pos_block = defaultdict(list)
    for o in flat:
        if o["profit_usd"] > 0:
            pos_block[(o["chain"], o["block"])].append(o)
    for o in flat:
        others = [x for x in pos_block.get((o["chain"], o["block"]), []) if x["tx"] != o["tx"]]
        if o["profit_usd"] <= 0 or not others:
            o["race"] = "unknown"
        elif o["tx_index"] < min(x["tx_index"] for x in others):
            o["race"] = "yes"
        else:
            o["race"] = "no"

    hist = state.setdefault("hist", {})
    now = time.time()
    for o in flat:
        k = o["chain"] + ":" + o["address"]
        h = hist.setdefault(k, [])
        h.append([now, o["profit_usd"]])
        hist[k] = h[-400:]

    def h24(k):
        arr = [x for x in hist.get(k, []) if now - x[0] <= 86400]
        return len(arr), round(sum(x[1] for x in arr), 6)

    agg = {}
    for o in flat:
        k = o["chain"] + ":" + o["address"]
        a = agg.setdefault(k, {"chain": o["chain"], "address": o["address"], "txs": [],
                               "races": [], "gas": [], "swaps": 0, "unvalued": set()})
        a["txs"].append(o["tx"])
        a["races"].append(o["race"])
        a["gas"].append(o["gas_usd"])
        a["swaps"] = max(a["swaps"], o["swaps"])
        a["unvalued"].update(o["unvalued"])

    earners = []
    for k, a in agg.items():
        n, p = h24(k)
        if p <= 0:
            continue
        races = [x for x in a["races"] if x != "unknown"]
        speed = "unknown" if not races else ("yes" if races.count("yes") >= races.count("no") else "no")
        earners.append({
            "chain": a["chain"],
            "address": a["address"],
            "contract": None,
            "method": ("multi-hop DEX swap（Swap ログ %d 件の tx）。利益＝tx.from のネイティブ残高増分＋"
                       "ERC20 Transfer 純増×価格−実測ガス" % a["swaps"]),
            "count_24h": n,
            "est_profit_usd_24h": p,
            "gas_usd_avg": round(sum(a["gas"]) / len(a["gas"]), 6),
            "speed_race": speed,
            "evidence_tx": a["txs"][:3],
        })
    earners.sort(key=lambda e: -e["est_profit_usd_24h"])

    return {
        "errors": errors,
        "opportunities": len(flat),
        "positive": sum(1 for o in flat if o["profit_usd"] > 0),
        "est_net_usd": round(sum(o["profit_usd"] for o in flat), 6),
        "earners": earners[:10],
        "scanned": scanned,
        "logs_errors": logs_errors,
        "eth_usd": round(eth_usd, 4),
        "unvalued_tokens": sorted({t for o in flat for t in o["unvalued"]})[:10],
        "note": ("est = tx.from のネイティブ残高(tx 前後)の増分＋receipt の ERC20 Transfer 純増"
                 "（decimals() と coins.llama.fi の価格）×−実測ガス。価格の取れないトークンは数えず"
                 "unvalued_tokens に残す＝利益は下限。count_24h/est_profit_usd_24h は state.hist の 24h 実測"
                 "（初回は 24h 未満＝下限）。race は同じ block の利益プラスの他送信者との transactionIndex 比較。"
                 "割り込み（サンドイッチ・フロントラン）はしない。"),
    }

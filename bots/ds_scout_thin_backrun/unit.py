"""ds_scout_thin_backrun

薄いプールに大口の売買が入って価格が歪んだ直後（同ブロック〜数ブロック）に、逆方向のスワップで
戻しているアドレスを research レーンの公開ログから探す scout（型：thin-pool-backrun）。
利益＝歪む前のプール価格（Sync の準備金から逆算）で戻した場合の取り分 − 実測ガス。
自己完結。署名・送金・割り込み（フロントラン・サンドイッチ）はしない。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_thin_backrun"
GECKO = "https://api.geckoterminal.com/api/v2"
LLAMA = "https://coins.llama.fi/prices/current/"
SWAP = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SYNC = "0x1c411e9a96e071241c2f21f7726b17ae89e3cab4c78be50e062b03a9fffbbad1"

# (中継のチェーン名, GeckoTerminal のネットワーク名)
CHAINS = [("sonic", "sonic"), ("celo", "celo"), ("mantle", "mantle"), ("avalanche", "avax")]
NATIVE = {
    "sonic": "sonic:0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38",
    "celo": "celo:0x471ece3750da237f93b8e339c536989b8978a438",
    "mantle": "mantle:0xdeaddeaddeaddeaddeaddeaddeaddeaddead1111",
    "avalanche": "avax:0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7",
}

POOLS_PER_CHAIN = 6
WINDOW_BLOCKS = 2000
MIN_MOVE = 0.02
MIN_SIZE = 0.01
MAX_BACKRUN_BLOCKS = 3
MAX_BIG_PER_POOL = 3
MAX_SWAPS = 300
BUDGET_SEC = 45


def _rpc(chain, method, params, timeout=20):
    r = requests.post(RELAY + "/research/" + chain,
                      headers={"X-QD-Caller": CALLER},
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      timeout=timeout)
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def _gecko_page(net, page):
    for params in ({"page": page, "sort": "h24_volume_usd_desc"}, {"page": page}):
        try:
            r = requests.get(GECKO + "/networks/" + net + "/pools", params=params,
                             headers={"Accept": "application/json"}, timeout=20)
            if r.status_code == 200:
                return (r.json() or {}).get("data") or []
        except Exception:
            return []
    return []


def _gecko_pools(net):
    """出来高/流動性（vol24 / reserve）が大きい＝少額で価格が動きやすいプールを優先して返す。"""
    out = []
    for page in (1, 2):
        for p in _gecko_page(net, page):
            try:
                a = p["attributes"]
                rel = p["relationships"]
                addr = (a.get("address") or "").lower()
                base = rel["base_token"]["data"]["id"].rsplit("_", 1)[-1].lower()
                quote = rel["quote_token"]["data"]["id"].rsplit("_", 1)[-1].lower()
                reserve = float(a.get("reserve_in_usd") or 0)
                vol = float((a.get("volume_usd") or {}).get("h24") or 0)
                bp = float(a.get("base_token_price_usd") or 0)
                qp = float(a.get("quote_token_price_usd") or 0)
            except Exception:
                continue
            if not (addr.startswith("0x") and base.startswith("0x") and quote.startswith("0x")):
                continue
            if reserve < 2000 or vol < 500:
                continue
            out.append({"address": addr, "base": base, "quote": quote,
                        "reserve": reserve, "vol": vol, "bp": bp, "qp": qp})
    out.sort(key=lambda x: x["vol"] / (x["reserve"] + 1.0), reverse=True)
    seen, res = set(), []
    for p in out:
        if p["address"] in seen:
            continue
        seen.add(p["address"])
        res.append(p)
        if len(res) >= POOLS_PER_CHAIN:
            break
    return res


def _token0(chain, pool):
    j = _rpc(chain, "eth_call", [{"to": pool, "data": "0x0dfe1681"}, "latest"], timeout=15)
    if not isinstance(j, str) or len(j) < 66:
        return None
    return "0x" + j[-40:].lower()


def _decimals(chain, token, cache):
    key = (chain, token)
    if key in cache:
        return cache[key]
    d = None
    try:
        j = _rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=15)
        if isinstance(j, str) and len(j) >= 3:
            v = int(j, 16)
            if 0 <= v <= 36:
                d = v
    except Exception:
        d = None
    cache[key] = d
    return d


def _get_logs(chain, pool, latest, window):
    """Swap と Sync のログを取る。範囲が大きすぎれば縮める（取れないときは None）。"""
    for w in (window, max(200, window // 4), 200):
        frm = max(0, latest - w)
        base = {"address": pool, "fromBlock": hex(frm), "toBlock": hex(latest)}
        try:
            q = dict(base)
            q["topics"] = [[SWAP, SYNC]]
            return _rpc(chain, "eth_getLogs", [q], timeout=25) or []
        except Exception as ex:
            msg = str(ex).lower()
            if any(k in msg for k in ("topic", "invalid", "param")):
                try:
                    a = dict(base)
                    a["topics"] = [SWAP]
                    b = dict(base)
                    b["topics"] = [SYNC]
                    s1 = _rpc(chain, "eth_getLogs", [a], timeout=25) or []
                    s2 = _rpc(chain, "eth_getLogs", [b], timeout=25) or []
                    return s1 + s2
                except Exception as ex2:
                    msg = str(ex2).lower()
            if not any(k in msg for k in ("range", "block", "limit", "many", "exceed", "max", "too")):
                return None
    return None


def _parse(logs):
    swaps, syncs = [], {}
    for lg in logs:
        try:
            tx = lg["transactionHash"].lower()
            topic0 = (lg.get("topics") or [""])[0].lower()
            bn = int(lg["blockNumber"], 16)
            li = int(lg.get("logIndex") or "0x0", 16)
            data = (lg.get("data") or "0x")[2:]
        except Exception:
            continue
        if topic0 == SYNC:
            if len(data) >= 128:
                try:
                    r0 = int(data[0:64], 16)
                    r1 = int(data[64:128], 16)
                except Exception:
                    continue
                syncs.setdefault(tx, []).append((li, r0, r1))
        elif topic0 == SWAP:
            if len(data) < 256:
                continue
            try:
                a0i = int(data[0:64], 16)
                a1i = int(data[64:128], 16)
                a0o = int(data[128:192], 16)
                a1o = int(data[192:256], 16)
            except Exception:
                continue
            if a0i > 0 and a1o > 0:
                d = "0to1"
            elif a1i > 0 and a0o > 0:
                d = "1to0"
            else:
                continue
            swaps.append({"bn": bn, "li": li, "tx": tx, "dir": d,
                          "a0i": a0i, "a1i": a1i, "a0o": a0o, "a1o": a1o})
    swaps.sort(key=lambda x: (x["bn"], x["li"]))
    return swaps[-MAX_SWAPS:], syncs


def _sync_for(sw, syncs):
    """同じ取引の中で Swap の直前に出た Sync（Uniswap V2 は Sync→Swap）＝スワップ後の準備金。"""
    lst = syncs.get(sw["tx"]) or []
    best, best_score = None, None
    for li, r0, r1 in lst:
        d = sw["li"] - li
        score = abs(d) + (0 if d > 0 else 1000)
        if best_score is None or score < best_score:
            best_score, best = score, (r0, r1)
    return best


def _tx(chain, h, cache):
    key = (chain, h)
    if key not in cache:
        try:
            cache[key] = _rpc(chain, "eth_getTransactionByHash", [h], timeout=15)
        except Exception:
            cache[key] = None
    return cache[key]


def _gas_usd(chain, h, nat_px, cache):
    key = (chain, h)
    if key not in cache:
        v = 0.0
        try:
            rec = _rpc(chain, "eth_getTransactionReceipt", [h], timeout=15)
        except Exception:
            rec = None
        if rec:
            try:
                gu = int(rec.get("gasUsed") or "0x0", 16)
                gp = int(rec.get("effectiveGasPrice") or rec.get("gasPrice") or "0x0", 16)
                px = nat_px.get(chain) or 0.0
                v = gu * gp / 1e18 * px
            except Exception:
                v = 0.0
        cache[key] = v
    return cache[key]


def _native_prices():
    keys, rev = [], {}
    for chain, _net in CHAINS:
        k = NATIVE.get(chain)
        if k:
            keys.append(k)
            rev[k] = chain
    out = {}
    if not keys:
        return out
    try:
        r = requests.get(LLAMA + ",".join(keys), timeout=15)
        coins = (r.json() or {}).get("coins") or {}
    except Exception:
        return out
    for k, chain in rev.items():
        try:
            px = float((coins.get(k) or {}).get("price") or 0)
        except Exception:
            px = 0.0
        if px > 0:
            out[chain] = px
    return out


def step(state):
    t0 = time.time()
    errors = 0
    opps = 0
    net_total = 0.0
    positive = 0
    swaps_scanned = 0
    chains_ok = 0
    earners = {}
    dec_cache, tx_cache, gas_cache = {}, {}, {}
    nat_px = _native_prices()

    for chain, net in CHAINS:
        if time.time() - t0 > BUDGET_SEC:
            break
        try:
            latest = int(_rpc(chain, "eth_blockNumber", []), 16)
        except Exception:
            errors += 1
            continue
        chains_ok += 1
        for pool in _gecko_pools(net):
            if time.time() - t0 > BUDGET_SEC:
                break
            p = pool["address"]
            try:
                t0a = _token0(chain, p)
            except Exception:
                t0a = None
            if not t0a:
                continue  # V2 のプールではない（V3 など）
            if t0a == pool["base"]:
                t1a, t1px = pool["quote"], pool["qp"]
            elif t0a == pool["quote"]:
                t1a, t1px = pool["base"], pool["bp"]
            else:
                continue
            d0 = _decimals(chain, t0a, dec_cache)
            d1 = _decimals(chain, t1a, dec_cache)
            if d0 is None or d1 is None or t1px <= 0:
                continue
            raw = _get_logs(chain, p, latest, WINDOW_BLOCKS)
            if raw is None:
                errors += 1
                continue
            sw, sy = _parse(raw)
            swaps_scanned += len(sw)
            if len(sw) < 2:
                continue

            pairs = []
            for i in range(len(sw) - 1):
                s = sw[i]
                for j in range(i + 1, len(sw)):
                    c = sw[j]
                    if c["bn"] > s["bn"] + MAX_BACKRUN_BLOCKS:
                        break
                    if c["tx"] == s["tx"] or c["dir"] == s["dir"]:
                        continue
                    pairs.append((i, j))
                    break
            for i, j in reversed(pairs[-MAX_BIG_PER_POOL:]):
                s, c = sw[i], sw[j]
                post = _sync_for(s, sy)
                if not post:
                    continue
                r0 = post[0] - s["a0i"] + s["a0o"]
                r1 = post[1] - s["a1i"] + s["a1o"]
                if r0 <= 0 or r1 <= 0:
                    continue
                if s["dir"] == "0to1":
                    if s["a0i"] <= 0:
                        continue
                    move = (s["a1o"] * r0) / (s["a0i"] * r1) - 1.0
                    size = s["a0i"] / r0
                else:
                    if s["a1i"] <= 0:
                        continue
                    move = (s["a0o"] * r1) / (s["a1i"] * r0) - 1.0
                    size = s["a1i"] / r1
                if abs(move) < MIN_MOVE or size < MIN_SIZE:
                    continue
                txb = _tx(chain, c["tx"], tx_cache)
                txs = _tx(chain, s["tx"], tx_cache)
                if not txb or not txs:
                    continue
                frm_b = (txb.get("from") or "").lower()
                frm_s = (txs.get("from") or "").lower()
                if not frm_b.startswith("0x") or frm_b == frm_s:
                    continue

                p01 = (r1 / 10 ** d1) / (r0 / 10 ** d0)  # token1 per token0（歪む前）
                if s["dir"] == "0to1":
                    edge_t1 = (c["a0o"] / 10 ** d0) * p01 - (c["a1i"] / 10 ** d1)
                else:
                    edge_t1 = (c["a1o"] / 10 ** d1) - (c["a0i"] / 10 ** d0) * p01
                edge_usd = edge_t1 * t1px
                gas_usd = _gas_usd(chain, c["tx"], nat_px, gas_cache)
                net_usd = edge_usd - gas_usd

                opps += 1
                net_total += net_usd
                if net_usd > 0:
                    positive += 1

                key = (chain, frm_b)
                e = earners.get(key)
                if e is None:
                    e = {"chain": chain, "address": frm_b,
                         "contract": (txb.get("to") or "").lower(),
                         "method": "", "count_24h": 0, "est_profit_usd_24h": 0.0,
                         "gas_usd_avg": 0.0, "speed_race": "unknown", "evidence_tx": [],
                         "_gas": 0.0, "_sel": {}, "_pools": set()}
                    earners[key] = e
                e["count_24h"] += 1
                e["est_profit_usd_24h"] += net_usd
                e["_gas"] += gas_usd
                e["_pools"].add(p)
                sel = (txb.get("input") or "0x")[:10]
                e["_sel"][sel] = e["_sel"].get(sel, 0) + 1
                if c["tx"] not in e["evidence_tx"] and len(e["evidence_tx"]) < 5:
                    e["evidence_tx"].append(c["tx"])
                lag = c["bn"] - s["bn"]
                if lag <= 1:
                    e["speed_race"] = "yes"
                elif e["speed_race"] == "unknown":
                    e["speed_race"] = "no"

    rows = []
    for e in earners.values():
        n = e["count_24h"]
        e["gas_usd_avg"] = round(e["_gas"] / n, 6) if n else 0.0
        sel = max(e["_sel"].items(), key=lambda kv: kv[1])[0] if e["_sel"] else "0x"
        e["method"] = ("大口スワップ直後の逆方向バックラン（selector %s、pool %s）"
                       % (sel, ",".join(sorted(e["_pools"]))[:120]))
        e["est_profit_usd_24h"] = round(e["est_profit_usd_24h"], 4)
        for k in ("_gas", "_sel", "_pools"):
            e.pop(k, None)
        rows.append(e)
    rows.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)
    rows = [r for r in rows if r["est_profit_usd_24h"] > 0][:10]

    return {"opportunities": opps, "est_net_usd": round(net_total, 4),
            "positive": positive, "errors": errors,
            "earners": rows, "earners_count": len(rows),
            "chains_ok": chains_ok, "swaps_scanned": swaps_scanned,
            "window_blocks": WINDOW_BLOCKS, "sec": round(time.time() - t0, 2)}

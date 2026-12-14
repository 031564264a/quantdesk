"""ds_scout_leftover_liq（scout）：マイナーなレンディングの清算ログから「取りこぼし」と「繰り返し勝つ清算人」を測る。

型：liquidation-leftovers（notes/sources/nomipoyo.md）。
research レーンだけで読み、送信・署名・ファイル操作はしない（自己完結）。
"""
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
LANE = "research"
CALLER = "ds_scout_leftover_liq"
HEAD = {"X-QD-Caller": CALLER}

CHAINS = ["metis", "mantle", "celo", "scroll", "linea", "sonic", "avalanche", "optimism"]

WINDOW = 500
MAX_GAP = 5000
MAX_LOGS_PER_CHAIN = 25
MAX_TX_FETCH = 30
BUDGET_SEC = 45

LLAMA_CHAIN = {
    "ethereum": "ethereum", "arbitrum": "arbitrum", "optimism": "optimism", "base": "base",
    "polygon": "polygon", "bsc": "bsc", "avalanche": "avax", "metis": "metis",
    "mantle": "mantle", "celo": "celo", "linea": "linea", "scroll": "scroll",
    "gnosis": "xdai", "sonic": "sonic", "zksync": "zksync",
}
NATIVE_CG = {
    "ethereum": "coingecko:ethereum", "arbitrum": "coingecko:ethereum", "optimism": "coingecko:ethereum",
    "base": "coingecko:ethereum", "linea": "coingecko:ethereum", "scroll": "coingecko:ethereum",
    "zksync": "coingecko:ethereum", "bsc": "coingecko:binancecoin", "polygon": "coingecko:matic-network",
    "avalanche": "coingecko:avalanche-2", "metis": "coingecko:metis-token", "mantle": "coingecko:mantle",
    "celo": "coingecko:celo", "gnosis": "coingecko:xdai", "sonic": "coingecko:sonic-3",
}


def _topic(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


AAVE_TOPIC = _topic("LiquidationCall(address,address,address,uint256,uint256,address,bool)")
COMP_TOPIC = _topic("LiquidateBorrow(address,address,uint256,address,uint256)")


def _addr(x):
    return "0x" + str(x).lower()[-40:]


def _hexint(x):
    try:
        if isinstance(x, str):
            return int(x, 16)
        return int(x or 0)
    except Exception:
        return 0


def _rpc(chain, method, params, timeout=12):
    r = requests.post("%s/%s/%s" % (RELAY, LANE, chain),
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=HEAD, timeout=timeout)
    j = r.json()
    if not isinstance(j, dict) or j.get("result") is None:
        raise RuntimeError(str(j.get("error") if isinstance(j, dict) else j)[:100])
    return j["result"]


def _relay_chains():
    try:
        j = requests.get(RELAY + "/", headers=HEAD, timeout=10).json()
        cs = j.get("chains")
        if isinstance(cs, list) and cs:
            return set(cs)
    except Exception:
        pass
    return None


def _prices(keys):
    out = {}
    ks = sorted(set(k for k in keys if k))
    for i in range(0, len(ks), 40):
        try:
            j = requests.get("https://coins.llama.fi/prices/current/" + ",".join(ks[i:i + 40]),
                             timeout=20).json()
            for k, v in (j.get("coins") or {}).items():
                p = v.get("price")
                if p:
                    out[k] = float(p)
        except Exception:
            pass
    return out


def _decimals(state, chain, tok):
    cache = state.setdefault("decimals", {})
    k = "%s:%s" % (chain, tok)
    if k in cache:
        return int(cache[k])
    d = 18
    try:
        res = _rpc(chain, "eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"])
        v = int(res, 16)
        if 0 < v <= 36:
            d = v
    except Exception:
        pass
    cache[k] = d
    return d


def _ctoken_underlying(state, chain, ctoken):
    cache = state.setdefault("underlying", {})
    k = "%s:%s" % (chain, ctoken)
    if k in cache:
        return cache[k]
    u = ""
    try:
        res = _rpc(chain, "eth_call", [{"to": ctoken, "data": "0x6f307dc3"}, "latest"])
        if isinstance(res, str) and len(res) >= 42:
            u = "0x" + res[-40:].lower()
    except Exception:
        u = ""
    cache[k] = u
    return u


def _exchange_rate(state, chain, ctoken):
    cache = state.setdefault("exch", {})
    k = "%s:%s" % (chain, ctoken)
    if k in cache:
        return int(cache[k])
    v = 0
    try:
        res = _rpc(chain, "eth_call", [{"to": ctoken, "data": "0x182df0f5"}, "latest"])
        v = int(res, 16)
    except Exception:
        v = 0
    cache[k] = v
    return v


def _decode_aave(lg):
    t = lg.get("topics") or []
    if len(t) < 4:
        return None
    try:
        vals = decode(["uint256", "uint256", "address", "bool"],
                      bytes.fromhex((lg.get("data") or "0x")[2:]))
    except Exception:
        return None
    return {
        "kind": "aave",
        "coll": "0x" + str(t[1])[-40:].lower(),
        "debt": "0x" + str(t[2])[-40:].lower(),
        "coll_amt": int(vals[1]),
        "debt_amt": int(vals[0]),
        "exch": 0,
        "liquidator": _addr(vals[2]),
        "pool": (lg.get("address") or "").lower(),
        "tx": (lg.get("transactionHash") or "").lower(),
        "block": _hexint(lg.get("blockNumber")),
    }


def _decode_comp(state, chain, lg):
    try:
        vals = decode(["address", "address", "uint256", "address", "uint256"],
                      bytes.fromhex((lg.get("data") or "0x")[2:]))
    except Exception:
        return None
    liquidator, _borrower, repay, ccoll, seize = vals
    pool = (lg.get("address") or "").lower()
    ccoll = _addr(ccoll)
    debt_tok = _ctoken_underlying(state, chain, pool)
    coll_tok = _ctoken_underlying(state, chain, ccoll)
    if not debt_tok or not coll_tok:
        return None
    exch = _exchange_rate(state, chain, ccoll)
    if exch <= 0:
        return None
    return {
        "kind": "compound",
        "coll": coll_tok,
        "debt": debt_tok,
        "coll_amt": int(seize),
        "debt_amt": int(repay),
        "exch": exch,
        "liquidator": _addr(liquidator),
        "pool": pool,
        "tx": (lg.get("transactionHash") or "").lower(),
        "block": _hexint(lg.get("blockNumber")),
    }


def step(state):
    t0 = time.time()
    errors = 0
    now = time.time()

    known = _relay_chains()
    chains = [c for c in CHAINS if (known is None or c in known)]

    cursor = state.setdefault("cursor", {})
    seen = set(state.get("seen", []))
    events = [e for e in state.get("events", []) if now - e.get("ts", 0) < 86400]

    cands = []
    for chain in chains:
        if time.time() - t0 > BUDGET_SEC:
            break
        try:
            head = int(_rpc(chain, "eth_blockNumber", []), 16)
        except Exception:
            errors += 1
            continue
        cur = cursor.get(chain)
        if cur is None or head - cur > MAX_GAP or head < cur:
            start = max(0, head - WINDOW)
        else:
            start = cur + 1
        end = min(head, start + WINDOW - 1)
        if end < start:
            continue
        cursor[chain] = end
        try:
            logs = _rpc(chain, "eth_getLogs", [{
                "fromBlock": hex(start), "toBlock": hex(end),
                "topics": [[AAVE_TOPIC, COMP_TOPIC]]}])
        except Exception:
            errors += 1
            continue
        for lg in (logs or [])[:MAX_LOGS_PER_CHAIN]:
            if time.time() - t0 > BUDGET_SEC:
                break
            tp = ((lg.get("topics") or [""])[0] or "").lower()
            if tp == COMP_TOPIC:
                d = _decode_comp(state, chain, lg)
            elif tp == AAVE_TOPIC:
                d = _decode_aave(lg)
            else:
                d = None
            if d is None:
                continue
            d["chain"] = chain
            txh = d.get("tx") or ""
            if not txh or txh in seen:
                continue
            cands.append(d)

    by_tx = {}
    for c in cands:
        by_tx.setdefault((c["chain"], c["tx"]), []).append(c)

    txinfo = {}
    fetched = 0
    for (chain, tx), lgs in by_tx.items():
        if fetched >= MAX_TX_FETCH or time.time() - t0 > BUDGET_SEC:
            break
        try:
            rtx = _rpc(chain, "eth_getTransactionByHash", [tx])
            rrc = _rpc(chain, "eth_getTransactionReceipt", [tx])
        except Exception:
            errors += 1
            continue
        fetched += 1
        try:
            gu = _hexint(rrc.get("gasUsed"))
            gp = _hexint(rrc.get("effectiveGasPrice") or rtx.get("gasPrice"))
            gas_native = gu * gp / 1e18
        except Exception:
            gas_native = None
        txinfo[(chain, tx)] = {
            "sender": (rtx.get("from") or "").lower(),
            "to": (rtx.get("to") or "").lower(),
            "gas_native": gas_native,
        }
        seen.add(tx)

    keys = []
    for (chain, tx), lgs in by_tx.items():
        if (chain, tx) not in txinfo:
            continue
        lc = LLAMA_CHAIN.get(chain)
        for c in lgs:
            if lc:
                keys.append("%s:%s" % (lc, c["coll"]))
                keys.append("%s:%s" % (lc, c["debt"]))
        keys.append(NATIVE_CG.get(chain) or "")
    px = _prices(keys)

    new_events = []
    for (chain, tx), lgs in by_tx.items():
        info = txinfo.get((chain, tx))
        if not info:
            continue
        if time.time() - t0 > BUDGET_SEC + 10:
            break
        lc = LLAMA_CHAIN.get(chain)
        n = max(1, len(lgs))
        p_native = px.get(NATIVE_CG.get(chain) or "")
        gas_usd = None
        if info.get("gas_native") is not None and p_native:
            gas_usd = info["gas_native"] * p_native / n
        for c in lgs:
            pc = px.get("%s:%s" % (lc, c["coll"])) if lc else None
            pd = px.get("%s:%s" % (lc, c["debt"])) if lc else None
            profit = None
            if pc and pd and gas_usd is not None:
                try:
                    dc = _decimals(state, chain, c["coll"])
                    dd = _decimals(state, chain, c["debt"])
                    if c.get("exch"):
                        coll_h = c["coll_amt"] * c["exch"] / 1e18 / (10 ** dc)
                    else:
                        coll_h = c["coll_amt"] / (10 ** dc)
                    debt_h = c["debt_amt"] / (10 ** dd)
                    profit = coll_h * pc - debt_h * pd - gas_usd
                except Exception:
                    profit = None
            new_events.append({
                "chain": chain, "tx": tx, "ts": time.time(),
                "liquidator": c["liquidator"], "pool": c["pool"], "kind": c.get("kind", "aave"),
                "profit": (round(profit, 4) if profit is not None else None),
                "gas_usd": (round(gas_usd, 6) if gas_usd is not None else None),
            })

    events.extend(new_events)
    now = time.time()
    events = [e for e in events if now - e.get("ts", 0) < 86400]
    events = events[-4000:]
    state["events"] = events
    state["seen"] = list(seen)[-6000:]

    agg = {}
    for e in events:
        k = "%s:%s" % (e.get("chain"), e.get("liquidator"))
        a = agg.setdefault(k, {
            "chain": e.get("chain"), "address": e.get("liquidator"),
            "count": 0, "profit": 0.0, "gas_sum": 0.0, "gas_n": 0,
            "pools": {}, "kinds": {}, "txs": [],
        })
        a["count"] += 1
        if e.get("profit") is not None:
            a["profit"] += e["profit"]
        if e.get("gas_usd") is not None:
            a["gas_sum"] += e["gas_usd"]
            a["gas_n"] += 1
        pool = e.get("pool") or ""
        a["pools"][pool] = a["pools"].get(pool, 0) + 1
        kd = e.get("kind") or "aave"
        a["kinds"][kd] = a["kinds"].get(kd, 0) + 1
        txh = e.get("tx") or ""
        if txh and txh not in a["txs"] and len(a["txs"]) < 3:
            a["txs"].append(txh)

    earners = []
    for a in sorted(agg.values(), key=lambda x: (x["profit"], x["count"]), reverse=True)[:10]:
        pool = max(a["pools"].items(), key=lambda kv: kv[1])[0] if a["pools"] else ""
        parts = []
        if a["kinds"].get("aave"):
            parts.append("Aave v3 互換の清算（LiquidationCall）。利益＝担保受取量×llama 実価格−債務返済量×同実価格−実測ガス")
        if a["kinds"].get("compound"):
            parts.append("Compound 互換の清算（LiquidateBorrow）。利益＝担保受取量（seizeTokens×exchangeRateStored）×llama 実価格−債務返済量×同実価格−実測ガス")
        earners.append({
            "chain": a["chain"],
            "address": a["address"],
            "contract": pool,
            "method": " / ".join(parts),
            "count_24h": a["count"],
            "est_profit_usd_24h": round(a["profit"], 4),
            "gas_usd_avg": (round(a["gas_sum"] / a["gas_n"], 6) if a["gas_n"] else None),
            "speed_race": "unknown",
            "evidence_tx": a["txs"],
        })

    mkt = {}
    for e in events:
        k = "%s:%s" % (e.get("chain"), e.get("pool"))
        m = mkt.setdefault(k, {"chain": e.get("chain"), "pool": e.get("pool"), "kind": e.get("kind"),
                               "n": 0, "profit": 0.0, "liq": {}})
        m["n"] += 1
        if e.get("profit") is not None:
            m["profit"] += e["profit"]
        lq = e.get("liquidator") or ""
        m["liq"][lq] = m["liq"].get(lq, 0) + 1
    leftover = []
    for m in mkt.values():
        if m["n"] < 2:
            continue
        top = max(m["liq"].values()) if m["liq"] else 0
        leftover.append({
            "chain": m["chain"], "pool": m["pool"], "kind": m["kind"],
            "n_24h": m["n"], "liquidators": len(m["liq"]),
            "top_share": round(top / m["n"], 3),
            "est_profit_usd_24h": round(m["profit"], 4),
        })
    leftover = sorted(leftover, key=lambda x: (x["top_share"], -x["n_24h"]))[:8]

    newp = [e for e in new_events if e.get("profit") is not None]
    gas_vals = sorted(e["gas_usd"] for e in newp if e.get("gas_usd") is not None)
    return {
        "errors": errors,
        "opportunities": len(new_events),
        "est_net_usd": round(sum(e["profit"] for e in newp), 4),
        "positive": sum(1 for e in newp if e["profit"] > 0),
        "events_24h": len(events),
        "unpriced_new": len(new_events) - len(newp),
        "chains_ok": len(set(e["chain"] for e in new_events)),
        "gas_usd_median": (gas_vals[len(gas_vals) // 2] if gas_vals else None),
        "earners": earners,
        "leftover_markets": leftover,
        "sec": round(time.time() - t0, 2),
    }

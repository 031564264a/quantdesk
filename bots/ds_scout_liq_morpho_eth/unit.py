"""ds_scout_liq_morpho_eth（scout）：Morpho Blue（Ethereum 本体）の清算 Liquidate を
research レーンで読み、繰り返し清算して稼いでいる送信者を洗い出す。自己完結・送信なし・鍵なし。

- 中継：http://127.0.0.1:8545/research/ethereum のみ（X-QD-Caller を名乗る）。バッチ要求は送らない。
- 利益の実額：各清算で受け取った担保 seizedAssets の USD − 返済した債務 repaidAssets の USD − 実測ガス。
  担保・債務トークンは Morpho の idToMarketParams(id)、小数桁は decimals()、価格は coins.llama.fi の実価格。
  推定でなく実データ。価格が取れない時は −ガス として控えめ（過大に出さない）。
- 割り込み（サンドイッチ等）はしない。同じ借り手を複数者が割った時だけ speed_race=yes。
"""
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CHAIN = "ethereum"
CALLER = "ds_scout_liq_morpho_eth"
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
LLAMA = "https://coins.llama.fi/prices/current/"

MAX_SPAN = 1200
MAX_RECEIPTS = 25
MAX_MARKETS = 8
BUDGET_SEC = 45
HIST_MAX = 600
DAY = 86400


def _keccak(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


LIQ_TOPIC = _keccak("Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)")
SEL_ID_PARAMS = _keccak("idToMarketParams(bytes32)")[:10]
SEL_DECIMALS = _keccak("decimals()")[:10]


def rpc(method, params):
    r = requests.post(f"{RELAY}/research/{CHAIN}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=25)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:180])
    return j.get("result")


def word(hexstr, i):
    s = hexstr[2:] if hexstr.startswith("0x") else hexstr
    return s[i * 64:(i + 1) * 64]


def addr_from_topic(t):
    return "0x" + t[-40:]


def get_logs(frm, to, errors_box):
    for span in (1200, 400, 100):
        try:
            logs = rpc("eth_getLogs", [{"address": MORPHO, "fromBlock": hex(frm),
                                        "toBlock": hex(to), "topics": [LIQ_TOPIC]}])
            return logs or []
        except Exception:
            errors_box[0] += 1
    out = []
    s = frm
    while s <= to:
        e2 = min(s + 49, to)
        try:
            out.extend(rpc("eth_getLogs", [{"address": MORPHO, "fromBlock": hex(s),
                                            "toBlock": hex(e2), "topics": [LIQ_TOPIC]}]) or [])
        except Exception:
            errors_box[0] += 1
        s = e2 + 1
    return out


def decode_liq(lg):
    topics = lg.get("topics", [])
    data = lg.get("data", "0x")
    n = len(topics)
    if n == 4:
        # id, caller, borrower が indexed
        caller = addr_from_topic(topics[2])
        borrower = addr_from_topic(topics[3])
        mid = topics[1]
        repaid = int(word(data, 0), 16)
        seized = int(word(data, 2), 16)
        return (caller, borrower, mid, repaid, seized)
    if n == 3:
        t1 = topics[1][2:]
        t2 = topics[2][2:]
        if len(t1) == 64 and t1[:24] == "0" * 24:
            # topics[1] はアドレス → caller indexed, id は data 先頭
            caller = "0x" + t1[-40:]
            borrower = "0x" + t2[-40:]
            mid = "0x" + word(data, 0)
            repaid = int(word(data, 1), 16)
            seized = int(word(data, 3), 16)
            return (caller, borrower, mid, repaid, seized)
        # id indexed, borrower indexed → caller は data 先頭
        mid = topics[1]
        borrower = "0x" + t2[-40:]
        caller = "0x" + word(data, 0)[24:]
        repaid = int(word(data, 1), 16)
        seized = int(word(data, 3), 16)
        return (caller, borrower, mid, repaid, seized)
    return None


def get_dec(token, cache):
    t = token.lower()
    if t in cache:
        return cache[t]
    d = 18
    try:
        res = rpc("eth_call", [{"to": token, "data": SEL_DECIMALS}, "latest"])
        if res and res != "0x":
            v = int(res, 16)
            if 0 < v <= 36:
                d = v
    except Exception:
        d = 18
    cache[t] = d
    return d


def get_market(mid, cache):
    if mid in cache:
        return cache[mid]
    loan, coll = None, None
    try:
        res = rpc("eth_call", [{"to": MORPHO, "data": SEL_ID_PARAMS + mid[2:]}, "latest"])
        if res and len(res) >= 2 + 64 * 2:
            loan = "0x" + word(res, 0)[24:]
            coll = "0x" + word(res, 1)[24:]
    except Exception:
        pass
    cache[mid] = (loan, coll)
    return cache[mid]


def fetch_prices(addrs):
    ids = ["ethereum:" + a.lower() for a in addrs if a]
    if not ids:
        return {}
    try:
        j = requests.get(LLAMA + ",".join(ids), timeout=15).json()
        coins = j.get("coins", {})
    except Exception:
        return {}
    pm = {}
    for k, v in coins.items():
        try:
            pm[k.split(":")[-1].lower()] = float(v.get("price", 0.0))
        except Exception:
            pm[k.split(":")[-1].lower()] = 0.0
    return pm


def _summarize(hist, now):
    cut = now - DAY
    recent = [h for h in hist if h[0] >= cut]
    by_borrower = {}
    for ts, caller, net, gas, tx, borrower in recent:
        by_borrower.setdefault(borrower, set()).add(caller)
    agg = {}
    for ts, caller, net, gas, tx, borrower in recent:
        a = agg.setdefault(caller, {"count": 0, "net": 0.0, "gas": 0.0, "txs": []})
        a["count"] += 1
        a["net"] += net
        a["gas"] += gas
        if len(a["txs"]) < 3 and tx not in a["txs"]:
            a["txs"].append(tx)
    out = []
    for caller, a in agg.items():
        contended = any(caller in by_borrower[b] and len(by_borrower[b]) > 1 for b in by_borrower)
        out.append({
            "chain": CHAIN, "address": caller, "contract": MORPHO,
            "method": "Morpho Blue Liquidate（担保受け取り−債務返済−実測ガス、llama実価格）",
            "count_24h": a["count"],
            "est_profit_usd_24h": round(a["net"], 4),
            "gas_usd_avg": round(a["gas"] / a["count"], 6) if a["count"] else 0.0,
            "speed_race": "yes" if contended else "unknown",
            "evidence_tx": a["txs"],
        })
    out.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)
    return out[:10]


def step(state):
    t0 = time.time()
    errors = [0]
    hist = state.setdefault("liq", [])
    now = int(time.time())

    try:
        latest = int(rpc("eth_blockNumber", []), 16)
    except Exception as e:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": _summarize(hist, now), "error_detail": [str(e)[:180]]}

    last = int(state.get("last_block", 0) or 0)
    if last <= 0 or last >= latest:
        frm = max(0, latest - MAX_SPAN)
    else:
        frm = last + 1
        if latest - frm > MAX_SPAN:
            frm = latest - MAX_SPAN
    if frm > latest:
        return {"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": _summarize(hist, now), "last_block": latest, "note": "no new blocks"}

    try:
        logs = get_logs(frm, latest, errors)
    except Exception as e:
        errors[0] += 1
        return {"errors": errors[0], "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": _summarize(hist, now), "error_detail": [str(e)[:180]], "last_block": last}

    decoded = []
    for lg in logs:
        try:
            d = decode_liq(lg)
            if d:
                decoded.append((d, lg))
        except Exception:
            errors[0] += 1

    market_cache = {}
    dec_cache = {}
    mids = []
    for (caller, borrower, mid, repaid, seized), lg in decoded:
        if mid and mid not in mids:
            mids.append(mid)
    for mid in mids[:MAX_MARKETS]:
        if time.time() - t0 > BUDGET_SEC:
            break
        get_market(mid, market_cache)

    tokens = {WETH}
    for (caller, borrower, mid, repaid, seized), lg in decoded:
        if mid in market_cache:
            loan, coll = market_cache[mid]
            if loan:
                tokens.add(loan)
            if coll:
                tokens.add(coll)
    price_map = fetch_prices(tokens)
    eth_price = price_map.get(WETH, 0.0)

    receipt_cache = {}
    opp = 0
    step_net = 0.0
    step_pos = 0
    for (caller, borrower, mid, repaid, seized), lg in decoded:
        if time.time() - t0 > BUDGET_SEC:
            break
        tx = lg["transactionHash"]
        if len(receipt_cache) >= MAX_RECEIPTS and tx not in receipt_cache:
            opp += 1
            hist.append([now, caller, 0.0, 0.0, tx, borrower])
            continue
        gas_usd = 0.0
        rc = receipt_cache.get(tx)
        if rc is None:
            try:
                rc = rpc("eth_getTransactionReceipt", [tx])
            except Exception:
                rc = None
                errors[0] += 1
            receipt_cache[tx] = rc if rc is not None else False
            if rc:
                try:
                    gu = int(rc.get("gasUsed", "0x0"), 16)
                    gp = int(rc.get("effectiveGasPrice") or rc.get("gasPrice") or "0x0", 16)
                    gas_usd = gu * gp / 1e18 * eth_price
                except Exception:
                    gas_usd = 0.0
        net = None
        loan, coll = market_cache.get(mid, (None, None))
        if loan and coll:
            p_l = price_map.get(loan.lower(), 0.0)
            p_c = price_map.get(coll.lower(), 0.0)
            if p_l > 0 and p_c > 0:
                dl = get_dec(loan, dec_cache)
                dc = get_dec(coll, dec_cache)
                repaid_usd = repaid / (10 ** dl) * p_l
                seized_usd = seized / (10 ** dc) * p_c
                net = seized_usd - repaid_usd - gas_usd
        if net is None:
            net = -gas_usd
        opp += 1
        hist.append([now, caller, round(net, 6), round(gas_usd, 6), tx, borrower])
        step_net += net
        if net > 0:
            step_pos += 1

    cut = now - DAY
    hist[:] = [h for h in hist if h[0] >= cut][-HIST_MAX:]
    state["liq"] = hist
    state["last_block"] = latest

    return {"errors": errors[0], "opportunities": opp,
            "est_net_usd": round(step_net, 6), "positive": step_pos,
            "earners": _summarize(hist, now), "last_block": latest,
            "liqs_seen": len(decoded), "morpho": MORPHO,
            "gas_gwei": None,
            "note": "Morpho Blue(本体)のLiquidateをtopic0で読み、担保受け取り−債務返済−実測ガスをllama実価格で評価。caller=送信側。割り込みはしない。"}

"""ds_scout_bridged_lag_sonic

Sonic のブリッジ資産 USDC.e と wS の薄いプールのずれ（bridged-asset-lag 型）を research レーンで観測する scout。
同一取引の中で同じ住所が wS と USDC.e の両方を動かしたときの正味増減を DefiLlama の実価格で評価し、
繰り返しプラスの住所を earners として返す。まねる元は sonic-0x63b7028a（u_earner_follow: copyable）。
自己完結。署名・送金・割り込みはしない。
"""
import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_bridged_lag_sonic"
CHAIN = "sonic"
USDC = "0x29219dd400f2bf60e5a23d13be72b486d4038894"
WS = "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38"
DEC = {USDC: 6, WS: 18}
TOKENS = [USDC, WS]
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO = "0x0000000000000000000000000000000000000000"
BURN = "0x000000000000000000000000000000000000dead"
LOOKBACK = 900
CHUNK = 300
GAS_USD = 0.0003
MIN_USD = 0.05
HEAD = {"X-QD-Caller": CALLER}


def _rpc(method, params):
    r = requests.post(f"{RELAY}/research/{CHAIN}", headers=HEAD,
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      timeout=25)
    j = r.json()
    if "result" not in j:
        raise RuntimeError(str(j.get("error"))[:160])
    return j["result"]


def _addr(topic):
    return "0x" + str(topic)[-40:].lower()


def _prices():
    try:
        r = requests.get(
            f"https://coins.llama.fi/prices/current/sonic:{USDC},sonic:{WS}", timeout=15).json()
        c = r.get("coins", {})
        pu = c.get(f"sonic:{USDC}", {}).get("price")
        pw = c.get(f"sonic:{WS}", {}).get("price")
        return (float(pu) if pu else 1.0), (float(pw) if pw else None)
    except Exception:
        return 1.0, None


def step(state):
    errors = 0
    opportunities = 0
    positive = 0
    est_net = 0.0
    earners = []
    p_usdc, p_ws = _prices()
    if p_ws is None:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "errors": 1, "earners": [], "reason": "ws_price_unavailable"}
    try:
        latest = int(_rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "errors": 1, "earners": [], "reason": "blocknumber_failed"}

    start = max(0, latest - LOOKBACK)
    bal = {}  # tx_hash -> address -> {token: net_units(+received - sent)}
    for tok in TOKENS:
        b = start
        while b <= latest:
            e = min(b + CHUNK - 1, latest)
            try:
                logs = _rpc("eth_getLogs", [{
                    "fromBlock": hex(b), "toBlock": hex(e),
                    "address": tok, "topics": [TRANSFER]}])
            except Exception:
                errors += 1
                logs = []
            for lg in logs:
                try:
                    topics = lg.get("topics") or []
                    if len(topics) < 3 or str(topics[0]).lower() != TRANSFER:
                        continue
                    frm = _addr(topics[1])
                    to = _addr(topics[2])
                    val = int(lg["data"], 16)
                    if val <= 0:
                        continue
                    txh = str(lg["transactionHash"]).lower()
                    if frm not in (ZERO, BURN):
                        d = bal.setdefault(txh, {}).setdefault(frm, {})
                        d[tok] = d.get(tok, 0) - val
                    if to not in (ZERO, BURN):
                        d = bal.setdefault(txh, {}).setdefault(to, {})
                        d[tok] = d.get(tok, 0) + val
                except Exception:
                    continue
            b = e + 1

    cand = {}
    for txh, amap in bal.items():
        for ad, d in amap.items():
            nu = d.get(USDC, 0) / (10 ** DEC[USDC])
            nw = d.get(WS, 0) / (10 ** DEC[WS])
            if nu == 0 or nw == 0:
                continue  # 両トークンを動かした tx の住所だけを cross-venue とみなす
            usd = nu * p_usdc + nw * p_ws
            if usd < MIN_USD:
                continue
            net = usd - GAS_USD
            c = cand.setdefault(ad, {"n": 0, "net": 0.0, "txs": [], "usd": 0.0})
            c["n"] += 1
            c["net"] += net
            c["usd"] += usd
            if len(c["txs"]) < 5:
                c["txs"].append(txh)

    ranked = sorted(cand.items(), key=lambda kv: -kv[1]["net"])[:10]
    for ad, c in ranked:
        contract = ad
        role = "受益者"
        try:
            tx = _rpc("eth_getTransactionByHash", [c["txs"][0]])
            if tx:
                contract = (tx.get("to") or ad).lower()
                if (tx.get("from") or "").lower() == ad:
                    role = "実行者"
        except Exception:
            errors += 1
        earners.append({
            "chain": CHAIN,
            "address": ad,
            "contract": contract,
            "method": (
                "bridged-asset-lag 型の観測: 同一 tx 内の wS/USDC.e 正味増減"
                "（Transfer × DefiLlama 実価格）−ガス概算 0.0003 USD。"
                f"{role}。窓 {LOOKBACK} ブロック"),
            "count_24h": c["n"],
            "est_profit_usd_24h": round(c["net"], 4),
            "gas_usd_avg": GAS_USD,
            "speed_race": "unknown",
            "evidence_tx": c["txs"],
        })
        opportunities += c["n"]
        est_net += c["net"]
        if c["net"] > 0:
            positive += 1

    return {
        "opportunities": opportunities,
        "est_net_usd": round(est_net, 4),
        "positive": positive,
        "errors": errors,
        "earners": earners,
        "lookback_blocks": LOOKBACK,
        "ws_usd": round(p_ws, 4),
    }

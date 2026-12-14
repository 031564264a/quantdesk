"""ds_scout_polygon_repeat：polygon の 0xafd2e429（selector 0xd9f0f7f5 → 0x25a4b842）の実際の取引を集め、
送信者(=本人)の ERC20 増減を実価格(coins.llama.fi, confidence>=0.9)で評価して two-sided の純益を測る scout。
判定役の「0xafd2e429 の dataset を 20 行以上に」を満たす材料集め。自己完結・research レーン・鍵も tx 送信もしない。
"""
import requests

INTERVAL_SEC = 600
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CHAIN = "polygon"
LANE = "research"
CALLER = "ds_scout_polygon_repeat"
EARNER = "0xafd2e429262bc62dbecd7f497a003944533383fc"
TARGET = "0x25a4b842cb200e9148ff5a11babf80488c8d8b07"
SELECTOR = "0xd9f0f7f5"
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
POL = "0x0000000000000000000000000000000000001010"
PROBE_CHAINS = ["arbitrum", "base", "optimism", "bsc"]
MAX_TX = 25

HDR = {"Content-Type": "application/json", "X-QD-Caller": CALLER}


def rpc(method, params, lane=LANE, chain=CHAIN):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    j = requests.post(f"{RELAY}/{lane}/{chain}", json=body, headers=HDR, timeout=30).json()
    if "error" in j:
        raise RuntimeError(str(j["error"].get("message", "rpc error"))[:120])
    return j.get("result")


def pad(addr):
    return "0x" + "0" * 24 + addr[2:].lower()


def step(state):
    errors = 0
    try:
        latest = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "earners": [], "latest": {"status": "block_number_failed"}}

    last = state.get("last_block")
    if isinstance(last, int) and 0 <= latest - last <= 900:
        frm = last
    else:
        frm = max(0, latest - 300)
    lo, hi = hex(frm), hex(latest)
    blocks_cov = latest - frm + 1

    # 本人が from/to の Transfer ログ → txHash を集める
    txhash = set()
    for topics in ([TRANSFER_TOPIC, pad(EARNER)], [TRANSFER_TOPIC, None, pad(EARNER)]):
        try:
            logs = rpc("eth_getLogs", [{"fromBlock": lo, "toBlock": hi, "topics": topics}]) or []
            for lg in logs:
                h = lg.get("transactionHash")
                if h:
                    txhash.add(h.lower())
        except Exception:
            errors += 1

    # 対象コントラクトへの selector 呼び出しに絞る
    cand = []
    for h in list(txhash)[:MAX_TX]:
        try:
            tx = rpc("eth_getTransactionByHash", [h])
        except Exception:
            errors += 1
            continue
        if not tx:
            continue
        to = (tx.get("to") or "").lower()
        ins = (tx.get("input") or tx.get("data") or "").lower()
        if to == TARGET and ins.startswith(SELECTOR):
            cand.append((h, ins))

    # receipt を取得し、価格評価に必要な token を集める
    receipts, tokens = {}, set()
    for h, _ in cand[:MAX_TX]:
        try:
            rc = rpc("eth_getTransactionReceipt", [h])
        except Exception:
            errors += 1
            continue
        if not rc:
            continue
        receipts[h] = rc
        for lg in rc.get("logs", []):
            t = lg.get("topics") or []
            if len(t) >= 3 and t[0].lower() == TRANSFER_TOPIC:
                fa = "0x" + t[1][-40:].lower()
                ta = "0x" + t[2][-40:].lower()
                if fa == EARNER or ta == EARNER:
                    tokens.add(lg["address"].lower())

    tokens.add(POL)
    prices = {}
    try:
        ids = ",".join(f"{CHAIN}:{a}" for a in tokens)
        pj = requests.get(f"https://coins.llama.fi/prices/current/{ids}", timeout=20).json()
        for key, info in (pj.get("coins") or {}).items():
            prices[key.lower()] = info
    except Exception:
        errors += 1

    try:
        gwei = int(rpc("eth_gasPrice", []), 16)
    except Exception:
        gwei = 0
        errors += 1
    pol_info = prices.get(f"{CHAIN}:{POL}".lower()) or {}
    pol_price = pol_info.get("price") if pol_info.get("confidence", 0) >= 0.9 else None

    total_net = 0.0
    opportunities = 0
    positive = 0
    per_call = []
    for h, ins in cand:
        rc = receipts.get(h)
        if not rc or rc.get("status") not in ("0x1", 1):
            continue
        opportunities += 1
        delta = {}
        for lg in rc.get("logs", []):
            t = lg.get("topics") or []
            if len(t) >= 3 and t[0].lower() == TRANSFER_TOPIC:
                token = lg["address"].lower()
                fa = "0x" + t[1][-40:].lower()
                ta = "0x" + t[2][-40:].lower()
                try:
                    val = int(lg.get("data", "0x0"), 16)
                except Exception:
                    continue
                if fa == EARNER:
                    delta[token] = delta.get(token, 0) - val
                if ta == EARNER:
                    delta[token] = delta.get(token, 0) + val
        gross = 0.0
        for token, raw in delta.items():
            info = prices.get(f"{CHAIN}:{token}".lower())
            if not info or info.get("confidence", 0) < 0.9:
                continue
            dec = info.get("decimals", 18)
            gross += (raw / (10 ** dec)) * info.get("price", 0.0)
        gas_used = int(rc.get("gasUsed", "0x0"), 16)
        gas_usd = (gas_used * gwei / 1e18) * (pol_price or 0.0)
        net = gross - gas_usd
        total_net += net
        if net > 0:
            positive += 1
        per_call.append({"tx": h, "gross_usd": round(gross, 4), "gas_usd": round(gas_usd, 6),
                         "net_usd": round(net, 4)})
    state["last_block"] = latest + 1

    factor = min(43200.0 / blocks_cov, 60.0) if blocks_cov else 1.0
    count_24h = round(opportunities * factor)
    profit_24h = round(total_net * factor, 4)
    gas_avg = round(sum(c["gas_usd"] for c in per_call) / opportunities, 6) if opportunities else 0.0

    earners = []
    if opportunities > 0:
        earners.append({
            "chain": CHAIN,
            "address": EARNER,
            "contract": TARGET,
            "method": f"selector {SELECTOR}（two-sided、実価格で評価）",
            "count_24h": count_24h,
            "est_profit_usd_24h": profit_24h,
            "gas_usd_avg": gas_avg,
            "speed_race": "unknown",
            "evidence_tx": [c["tx"] for c in per_call[:5]],
        })

    contract_on = []
    for c in PROBE_CHAINS:
        try:
            code = rpc("eth_getCode", [TARGET, "latest"], chain=c)
            if code and len(code) > 2:
                contract_on.append(c)
        except Exception:
            errors += 1

    return {
        "opportunities": opportunities,
        "est_net_usd": round(total_net, 4),
        "positive": positive,
        "errors": errors,
        "earners": earners,
        "latest": {
            "head": latest, "from_block": frm, "to_block": latest, "blocks_covered": blocks_cov,
            "txs_seen": len(txhash), "target_calls": opportunities, "rows": opportunities,
            "factor": round(factor, 1), "gwei": gwei, "pol_price": pol_price,
            "contract_on": contract_on, "per_call": per_call[:8],
        },
    }

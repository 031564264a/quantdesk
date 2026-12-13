"""ds_scout_l2_liq_aave：Aave v3 の L2 清算（LiquidationCall）を research レーンで読み、繰り返し稼ぐ清算者を集める。"""
import json  # noqa: F401
import time
import requests

INTERVAL_SEC = 600
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_l2_liq_aave"
PRICE_URL = "https://coins.llama.fi/prices/current/"
TOPIC_LIQ = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"
CHUNK = 900
PRICE_TTL = 3600
MAX_CHUNKS = 5
MAX_EARNERS_OUT = 10

CHAINS = {
    "arbitrum": {"pool": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "block_sec": 0.25,
                 "init_lookback": 900, "max_lookback": 900},
    "optimism": {"pool": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "block_sec": 2.0,
                 "init_lookback": 900, "max_lookback": 4500},
    "base":     {"pool": "0xA238Dd80C259a72e81d7e4664a9801593F98d1c5", "block_sec": 2.0,
                 "init_lookback": 900, "max_lookback": 4500},
}

DECIMALS = {
    "0x82af49447d8a07e3bd95bd0d56f35241523fbab1": 18,
    "0xaf88d065e77c8cc2239327c5edb3a432268e5831": 6,
    "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8": 6,
    "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9": 6,
    "0x2f2a2543b76a4166549f7aab2e75bef0aefc5b0f": 8,
    "0x912ce59144191c1204e64559fe8253a0e49e6548": 18,
    "0xda10009cbd5d07dd0cecc66161fc93d7c9000da1": 18,
    "0x4200000000000000000000000000000000000006": 18,
    "0x0b2c639c533813f4aa9d7837caf62653d097ff85": 6,
    "0x7f5c764cbc14f9669b88837ca1490cca17c31607": 6,
    "0x94b008aa00579c1307b0ef2c499ad98a8ce58e58": 6,
    "0x68f180fcce6836688e9084f035309e29bf0a2095": 8,
    "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913": 6,
    "0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca": 6,
    "0x50c5725949a6f0c72e6c4a641f24049a917db0cb": 18,
    "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf": 8,
}

LLAMA_CHAIN = {"arbitrum": "arbitrum", "optimism": "optimism", "base": "base"}


def _post(chain, method, params, tmo=15):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    r = requests.post(f"{RELAY}/research/{chain}", json=body,
                      headers={"X-QD-Caller": CALLER}, timeout=tmo)
    r.raise_for_status()
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:300])
    return j["result"]


def _latest(chain):
    return int(_post(chain, "eth_blockNumber", []), 16)


def _word(data_hex, i):
    s = data_hex[2:] if data_hex.startswith("0x") else data_hex
    return int(s[i * 64:(i + 1) * 64], 16)


def _addr(word_int):
    return "0x" + format(word_int, "040x")[-40:]


def _refresh_prices(chain, addrs, cache, now):
    want = []
    for a in addrs:
        k = (chain, a.lower())
        v = cache.get(k)
        if v is None or now - v.get("t", 0) > PRICE_TTL:
            want.append(a)
    if not want:
        return
    q = ",".join(f"{LLAMA_CHAIN[chain]}:{a}" for a in want[:50])
    try:
        r = requests.get(PRICE_URL + q, timeout=20, headers={"X-QD-Caller": CALLER})
        r.raise_for_status()
        j = r.json()
        got = {}
        for key, info in (j.get("coins", {}) or {}).items():
            _, addr = key.split(":", 1)
            got[addr.lower()] = float(info.get("price", 0.0) or 0.0)
        for a in want:
            cache[(chain, a.lower())] = {"t": now, "p": got.get(a.lower(), 0.0)}
    except Exception:
        for a in want:
            cache.setdefault((chain, a.lower()), {"t": now, "p": 0.0})


def _read(chain, cfg, latest, start_blk, earn, pc, err_box, logs_errors, now):
    pool = cfg["pool"]
    cur = start_blk
    last_ok = start_blk - 1
    chunks = 0
    while cur <= latest and chunks < MAX_CHUNKS:
        to_blk = min(cur + CHUNK - 1, latest)
        try:
            logs = _post(chain, "eth_getLogs", [{
                "address": pool,
                "topics": [TOPIC_LIQ],
                "fromBlock": hex(cur),
                "toBlock": hex(to_blk),
            }], tmo=20)
            last_ok = to_blk
            for lg in logs:
                try:
                    data = lg.get("data", "0x")
                    txh = lg.get("transactionHash", "")
                    dtc = _word(data, 0)
                    coll_amt = _word(data, 1)
                    liquidator = _addr(_word(data, 2))
                    coll = _addr(int(lg["topics"][1], 16))
                    debt = _addr(int(lg["topics"][2], 16))
                    _refresh_prices(chain, [coll, debt], pc, now)
                    p_coll = pc.get((chain, coll.lower()), {}).get("p", 0.0)
                    p_debt = pc.get((chain, debt.lower()), {}).get("p", 0.0)
                    d_coll = DECIMALS.get(coll.lower(), 18)
                    d_debt = DECIMALS.get(debt.lower(), 18)
                    coll_usd = (coll_amt / (10 ** d_coll)) * p_coll if p_coll else 0.0
                    debt_usd = (dtc / (10 ** d_debt)) * p_debt if p_debt else 0.0
                    priced = bool(p_coll and p_debt)
                    gross = max(0.0, coll_usd - debt_usd) if priced else 0.0
                    ek = f"{chain}|{liquidator.lower()}"
                    e = earn.get(ek)
                    if not e:
                        e = {"chain": chain, "address": liquidator,
                             "contract": "unknown (scout: verify tx.to)",
                             "method": "Pool.liquidationCall", "events": []}
                    e["events"].append({"t": now, "profit": gross,
                                        "priced": priced, "tx": txh})
                    earn[ek] = e
                except Exception:
                    err_box[0] += 1
            cur = to_blk + 1
        except Exception as ex:
            logs_errors[chain] = f"getLogs {cur}-{to_blk}: {str(ex)[:200]}"
            err_box[0] += 1
            break
        chunks += 1
    return last_ok


def step(state):
    now = time.time()
    cutoff = now - 86400
    err_box = [0]
    logs_errors = {}
    scanned = {}
    window_hours = {}

    last_blk = state.setdefault("last_block", {})
    earn = state.setdefault("earners", {})
    raw_pc = state.get("price_cache", {}) or {}
    pc = {}
    for k, v in raw_pc.items():
        try:
            c, a = k.split("|", 1)
            pc[(c, a)] = v
        except ValueError:
            pass

    for chain, cfg in CHAINS.items():
        try:
            latest = _latest(chain)
            scanned[chain] = latest
            if chain not in last_blk:
                start = max(0, latest - int(cfg["init_lookback"]))
            else:
                next_blk = last_blk[chain] + 1
                start = max(next_blk, latest - int(cfg.get("max_lookback", CHUNK * MAX_CHUNKS)))
            if start > latest:
                window_hours[chain] = 0.0
                continue
            window_hours[chain] = round((latest - start + 1) * cfg["block_sec"] / 3600.0, 2)
            last_ok = _read(chain, cfg, latest, start, earn, pc, err_box, logs_errors, now)
            if last_ok >= start:
                last_blk[chain] = last_ok
            else:
                last_blk[chain] = max(0, latest - 1)
        except Exception as ex:
            logs_errors[chain] = f"init: {str(ex)[:200]}"
            err_box[0] += 1

    out = []
    total_events = 0
    total_profit = 0.0
    total_positive = 0
    for ek in list(earn.keys()):
        e = earn[ek]
        evs = [x for x in e.get("events", []) if x.get("t", 0) >= cutoff]
        if not evs:
            del earn[ek]
            continue
        e["events"] = evs
        count = len(evs)
        priced_n = sum(1 for x in evs if x.get("priced"))
        profit = sum(x.get("profit", 0.0) for x in evs)
        total_events += count
        total_profit += profit
        total_positive += sum(1 for x in evs if x.get("profit", 0.0) > 0)
        out.append({
            "chain": e["chain"],
            "address": e["address"],
            "contract": e.get("contract", "unknown (scout:)"),
            "method": e.get("method", "Pool.liquidationCall"),
            "count_24h": count,
            "est_profit_usd_24h": round(profit, 2) if priced_n else None,
            "gas_usd_avg": None,
            "speed_race": "unknown",
            "evidence_tx": [x["tx"] for x in evs if x.get("tx")][:5],
            "note": f"scout: 担保評価額−返済額。priced={priced_n}/{count}、売却の滑り・フラッシュローン手数料は含まない未確認値",
        })
    out.sort(key=lambda x: (x.get("count_24h") or 0,
                            (x.get("est_profit_usd_24h") if x.get("est_profit_usd_24h") is not None else 0.0)),
             reverse=True)
    out = out[:MAX_EARNERS_OUT]

    state["price_cache"] = {f"{c}|{a}": v for (c, a), v in pc.items()}
    state["earners"] = earn

    return {
        "errors": err_box[0],
        "opportunities": total_events,
        "est_net_usd": round(total_profit, 2),
        "positive": total_positive,
        "logs_errors": logs_errors,
        "scanned": scanned,
        "window_hours": window_hours,
        "events_24h": total_events,
        "liquidators_24h": len(out),
        "earners": out,
        "note": "est_net_usd は担保評価額−返済額（gas・滑り・フラッシュローン未控除）。売買両資産の価格が取れた分だけ数える。",
    }

"""ds_scout_l2_liq_aave（scout）：Aave v3 の清算（LiquidationCall）を research レーンで読み、
繰り返し利益を出している清算者を earners として返す。自己完結・送信なし・鍵なし・ファイル操作なし。

Opus 06:25 の fix 指示 1〜3 を反映：
 1) getLogs の失敗を握り潰さず logs_errors（チェーン別の最後の失敗理由）を返す
 2) チェーンごとの最後のブロックを state に持ち、続きから読む。イベントも state に積み上げて
    「24h 実数」を出す（外挿しない）。初回だけ過去を CHUNK<=2000 で遡り、読めない時は自動で狭める
 3) 粗利は担保評価額−返済額。売却の滑り・フラッシュローン手数料を含まないので unconfirmed=True を付ける
"""
import time
from statistics import median

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
LANE = "research"
CALLER = "ds_scout_l2_liq_aave"

TOPIC_LIQ = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"

CHAINS = {
    "arbitrum": {"pool": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "block_sec": 0.26},
    "optimism": {"pool": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "block_sec": 2.0},
    "base":     {"pool": "0xA238Dd80C259a72e81d7e4664a9801593F98d1c5", "block_sec": 2.0},
}
WETH = {
    "arbitrum": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
    "optimism": "0x4200000000000000000000000000000000000006",
    "base":     "0x4200000000000000000000000000000000000006",
}

CHUNK_MAX = 2000
CHUNK_MIN = 250
CHUNKS_PER_STEP = 3
WINDOW = 86400
MAX_EVENTS = 3000
SOFT_DEADLINE = 40.0
DETAIL_BUDGET = 8
BLOCK_TS_BUDGET = 10
PRICE_TTL = 1800


def rpc(chain, method, params, timeout=25):
    r = requests.post(
        f"{RELAY}/{LANE}/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:120]}")
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:180])
    return j.get("result")


def fetch_prices(keys):
    """keys: ['arbitrum:0x..', ...] -> {key: {'p': float, 'd': int}}（coins.llama.fi だけ）"""
    out = {}
    for i in range(0, len(keys), 10):
        part = keys[i:i + 10]
        try:
            r = requests.get("https://coins.llama.fi/prices/current/" + ",".join(part), timeout=20)
            j = r.json()
        except Exception:
            continue
        for k, v in (j.get("coins") or {}).items():
            try:
                out[k.lower()] = {"p": float(v["price"]), "d": int(v["decimals"])}
            except Exception:
                continue
    return out


def parse_log(chain, pool, lg):
    try:
        topics = lg["topics"]
        raw = lg["data"]
        d = raw[2:] if raw.startswith("0x") else raw
        if len(topics) < 4 or len(d) < 256:
            return None
        return {
            "chain": chain,
            "pool": pool,
            "block": int(lg["blockNumber"], 16),
            "tx": lg["transactionHash"],
            "log": lg["logIndex"],
            "collateral": "0x" + topics[1][-40:].lower(),
            "debt": "0x" + topics[2][-40:].lower(),
            "user": "0x" + topics[3][-40:].lower(),
            "debt_amt": int(d[0:64], 16),
            "col_amt": int(d[64:128], 16),
            "liquidator": "0x" + d[152:192].lower(),
            "ts": None,
        }
    except Exception:
        return None


def gross_profit(ev, prices):
    """担保評価額 − 返済額。売却の滑り・フラッシュローン手数料は含まない（未確認）。"""
    pc = prices.get(f"{ev['chain']}:{ev['collateral']}")
    pd = prices.get(f"{ev['chain']}:{ev['debt']}")
    if not pc or not pd:
        return None
    try:
        col_usd = ev["col_amt"] / (10 ** pc["d"]) * pc["p"]
        debt_usd = ev["debt_amt"] / (10 ** pd["d"]) * pd["p"]
    except Exception:
        return None
    return col_usd - debt_usd


def step(state):
    t0 = time.time()
    now = int(time.time())
    logs_errors = {}
    scanned = {}
    new_events = 0

    cur = state.setdefault("cur", {})
    csz = state.setdefault("chunk", {})
    since = state.setdefault("since", {})
    heads = state.setdefault("heads", {})
    events = state.setdefault("events", [])
    txmeta = state.setdefault("txmeta", {})
    prices = state.setdefault("prices", {})
    bts = state.setdefault("bts", {})

    seen = {(e["chain"], e["tx"], e["log"]) for e in events}

    for chain, cfg in CHAINS.items():
        pool = cfg["pool"]
        try:
            latest = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception as e:  # noqa: BLE001
            logs_errors[chain] = f"eth_blockNumber: {type(e).__name__}: {str(e)[:140]}"
            continue
        try:
            hb = rpc(chain, "eth_getBlockByNumber", ["latest", False])
            hts = int(hb["timestamp"], 16)
        except Exception as e:  # noqa: BLE001
            hts = now
            logs_errors[chain] = f"head block: {type(e).__name__}: {str(e)[:120]}"
        heads[chain] = {"n": latest, "ts": hts}
        scanned[chain] = latest

        c = int(csz.get(chain, CHUNK_MAX))
        start = cur.get(chain)
        if start is None:
            span = int(WINDOW / cfg["block_sec"])
            start = max(0, latest - min(span, CHUNKS_PER_STEP * c))
        oldest = max(0, latest - int(WINDOW / cfg["block_sec"]))
        if start < oldest:
            start = oldest
        if chain not in since:
            since[chain] = hts - int((latest - start) * cfg["block_sec"])

        pos = start
        for _ in range(CHUNKS_PER_STEP):
            if pos >= latest:
                break
            if time.time() - t0 > SOFT_DEADLINE * 0.5:
                break
            to_b = min(pos + c - 1, latest)
            try:
                logs = rpc(chain, "eth_getLogs", [{
                    "address": pool,
                    "fromBlock": hex(pos),
                    "toBlock": hex(to_b),
                    "topics": [TOPIC_LIQ],
                }], timeout=30) or []
            except Exception as e:  # noqa: BLE001
                logs_errors[chain] = f"getLogs {pos}-{to_b}: {type(e).__name__}: {str(e)[:140]}"
                csz[chain] = max(CHUNK_MIN, c // 2)
                break
            for lg in logs:
                key = (chain, lg.get("transactionHash"), lg.get("logIndex"))
                if key in seen:
                    continue
                ev = parse_log(chain, pool, lg)
                if ev is None:
                    continue
                seen.add(key)
                events.append(ev)
                new_events += 1
            pos = to_b + 1
        cur[chain] = pos
        csz[chain] = c

    # 時刻：分かっているブロックは実測、予算が尽きたら head からの推定
    budget = BLOCK_TS_BUDGET
    for e in reversed([x for x in events if x.get("ts") is None]):
        if budget <= 0 or time.time() - t0 > SOFT_DEADLINE * 0.7:
            break
        ck = e["chain"]
        cache = bts.setdefault(ck, {})
        bkey = str(e["block"])
        if bkey in cache:
            e["ts"] = cache[bkey]
            continue
        try:
            blk = rpc(ck, "eth_getBlockByNumber", [hex(e["block"]), False])
            ts = int(blk["timestamp"], 16)
            cache[bkey] = ts
            e["ts"] = ts
            budget -= 1
        except Exception as ex:  # noqa: BLE001
            logs_errors.setdefault(ck, f"getBlock: {type(ex).__name__}: {str(ex)[:120]}")
            break
    for e in events:
        if e.get("ts") is None:
            h = heads.get(e["chain"])
            if h:
                e["ts"] = h["ts"] - int((h["n"] - e["block"]) * CHAINS[e["chain"]]["block_sec"])
            else:
                e["ts"] = now

    events = [e for e in events if e["ts"] >= now - WINDOW - 600]
    if len(events) > MAX_EVENTS:
        events = events[-MAX_EVENTS:]
    state["events"] = events

    # 送信者・呼び出し先・ガス代（新しいものから予算内で）
    budget = DETAIL_BUDGET
    for e in reversed([x for x in events if x["tx"] not in txmeta]):
        if budget <= 0 or time.time() - t0 > SOFT_DEADLINE * 0.85:
            break
        th = e["tx"]
        try:
            tx = rpc(e["chain"], "eth_getTransactionByHash", [th], timeout=20)
        except Exception as ex:  # noqa: BLE001
            logs_errors.setdefault(e["chain"], f"getTx: {type(ex).__name__}: {str(ex)[:120]}")
            break
        m = {"chain": e["chain"], "to": ((tx or {}).get("to") or "").lower(), "gas_usd": None}
        try:
            rc = rpc(e["chain"], "eth_getTransactionReceipt", [th], timeout=20)
            if rc and rc.get("gasUsed") and rc.get("effectiveGasPrice"):
                m["gas_wei"] = int(rc["gasUsed"], 16) * int(rc["effectiveGasPrice"], 16)
        except Exception:
            pass
        txmeta[th] = m
        budget -= 1

    # 価格（coins.llama.fi）。足りない・古いものだけ、1 回 20 件まで
    want = set()
    for e in events:
        want.add(f"{e['chain']}:{e['collateral']}")
        want.add(f"{e['chain']}:{e['debt']}")
    for ck in CHAINS:
        want.add(f"{ck}:{WETH[ck]}")
    missing = sorted(k for k in want if k not in prices or now - prices[k].get("ts", 0) > PRICE_TTL)
    if missing:
        for k, v in fetch_prices(missing[:20]).items():
            v["ts"] = now
            prices[k] = v

    eth_usd = {ck: (prices.get(f"{ck}:{WETH[ck]}") or {}).get("p") for ck in CHAINS}
    for _th, m in txmeta.items():
        if m.get("gas_usd") is None and m.get("gas_wei"):
            p = eth_usd.get(m.get("chain"))
            if p:
                m["gas_usd"] = m["gas_wei"] / 1e18 * p

    # 集計（24h の実数だけ。外挿しない）
    groups = {}
    for e in events:
        key = (e["chain"], e["liquidator"])
        g = groups.get(key)
        if g is None:
            g = groups[key] = {"chain": e["chain"], "address": e["liquidator"], "contract": "",
                               "count": 0, "profit": 0.0, "n_profit": 0, "gas": [], "tx": []}
        g["count"] += 1
        if len(g["tx"]) < 3 and e["tx"] not in g["tx"]:
            g["tx"].append(e["tx"])
        pr = gross_profit(e, prices)
        if pr is not None:
            g["profit"] += pr
            g["n_profit"] += 1
        m = txmeta.get(e["tx"])
        if m:
            if not g["contract"] and m.get("to"):
                g["contract"] = m["to"]
            if m.get("gas_usd") is not None:
                g["gas"].append(m["gas_usd"])

    # 速さ勝負の目安：同じ ±1 ブロックに別の清算者がいるか（ブロック内順序は見ない）
    bmap = {}
    for e in events:
        bmap.setdefault((e["chain"], e["block"]), set()).add(e["liquidator"])
    raced = set()
    for (ck, b), addrs in bmap.items():
        if len(addrs) > 1:
            for a in addrs:
                raced.add((ck, a))
        for nb in (b - 1, b + 1):
            other = bmap.get((ck, nb))
            if other:
                for a in addrs:
                    for o in other:
                        if o != a:
                            raced.add((ck, a))
                            raced.add((ck, o))

    rows = []
    for (ck, addr), g in groups.items():
        rows.append({
            "chain": ck,
            "address": addr,
            "contract": g["contract"],
            "method": "Aave v3 Pool.liquidationCall（LiquidationCall の liquidator＝清算ボーナスの受け取り先）",
            "count_24h": g["count"],
            "est_profit_usd_24h": round(g["profit"], 2) if g["n_profit"] else None,
            "gas_usd_avg": round(median(g["gas"]), 4) if g["gas"] else None,
            "speed_race": "yes" if (ck, addr) in raced else "unknown",
            "evidence_tx": g["tx"][:3],
            "unconfirmed": True,
        })
    rows.sort(key=lambda r: (r["est_profit_usd_24h"] is None,
                             -(r["est_profit_usd_24h"] or 0.0),
                             -r["count_24h"]))
    earners = rows[:10]

    wins = {}
    for ck in CHAINS:
        h = heads.get(ck)
        s = since.get(ck)
        if h and s is not None:
            wins[ck] = round(max(0.0, min(WINDOW, h["ts"] - s)) / 3600.0, 1)

    # state を太らせない（イベントに残っている分だけ保持）
    keep_tx = {e["tx"] for e in events}
    state["txmeta"] = {k: v for k, v in txmeta.items() if k in keep_tx}
    keep_blocks = {}
    for e in events:
        keep_blocks.setdefault(e["chain"], set()).add(str(e["block"]))
    state["bts"] = {ck: {b: t for b, t in v.items() if b in keep_blocks.get(ck, set())}
                    for ck, v in bts.items()}

    return {
        "errors": len(logs_errors),
        "opportunities": new_events,
        "est_net_usd": 0.0,
        "positive": 0,
        "scanned": scanned,
        "logs_errors": logs_errors,
        "window_hours": wins,
        "events_24h": len(events),
        "liquidators_24h": len(groups),
        "earners": earners,
        "note": "est_profit_usd_24h は担保評価額−返済額（売却の滑り・フラッシュローン手数料を含まない未確認値）",
    }

"""ds_scout_l2_liq_aave（runner の単位・scout）

L2 の Aave v3 互換プールが出す LiquidationCall（topic0 0xe413a3…）を research レーンで読み、
「同じ liquidator が繰り返し清算して利益を出している」ものを earners として返す。
利益 = 担保の受け取り量×実価格 − 債務の返済量×実価格 − 実測ガス
      （receipt の gasUsed×effectiveGasPrice×ネイティブ実価格。L1 データ料は含めない＝利益は少し甘い）。
価格の取れないトークンを含む清算は数えない（＝利益は下限）。ファイルには一切書かない（state だけ）。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
LANE = "research"
CALLER = "ds_scout_l2_liq_aave"

POOLS = {
    "base": "0xa238dd80c259a72e81d7e4664a9801593f98d1c5",
    "optimism": "0x794a61358d6845594f94dc1db02a252b5b4814ad",
    "arbitrum": "0x794a61358d6845594f94dc1db02a252b5b4814ad",
    "polygon": "0x794a61358d6845594f94dc1db02a252b5b4814ad",
}
NATIVE_KEY = {
    "base": "coingecko:ethereum",
    "optimism": "coingecko:ethereum",
    "arbitrum": "coingecko:ethereum",
    "polygon": "polygon:0x0000000000000000000000000000000000001010",
}

# LiqLiquidationCall(address indexed collateralAsset, address indexed debtAsset, address indexed user,
#                   uint256 debtToCover, uint256 liquidatedCollateralAmount, address liquidator, bool receiveAToken)
LIQ_TOPIC = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"

WINDOW = 500          # 1回に読むブロック数（チェーンごとの getLogs 上限に収める）
MAX_RECEIPTS = 8      # 1回に取る receipt の数（60秒・中継の負荷を守る）
MAX_ABS_USD = 20000.0  # これを超える1件は数えない（桁の取り違え対策）
HIST_SEC = 48 * 3600


def rpc(chain, method, params, stats, timeout=20):
    stats["requests"] = stats.get("requests", 0) + 1
    r = requests.post(
        f"{RELAY}/{LANE}/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:180])
    return j.get("result")


def fetch_prices(keys, stats):
    """coins.llama.fi の実価格（decimals も返る）。取れなければ空。"""
    out = {}
    keys = [k.lower() for k in dict.fromkeys(keys)]
    for i in range(0, len(keys), 40):
        part = keys[i:i + 40]
        try:
            stats["requests"] = stats.get("requests", 0) + 1
            j = requests.get(
                "https://coins.llama.fi/prices/current/" + ",".join(part),
                headers={"X-QD-Caller": CALLER}, timeout=20).json()
            for k, v in (j.get("coins") or {}).items():
                out[str(k).lower()] = v
        except Exception:  # noqa: BLE001
            continue
    return out


def parse_log(chain, lg):
    topics = lg.get("topics") or []
    if len(topics) < 4:
        return None
    data = (lg.get("data") or "0x")[2:]
    if len(data) < 64 * 3:
        return None
    words = [data[i:i + 64] for i in range(0, len(data), 64)]
    try:
        debt_amt = int(words[0], 16)
        coll_amt = int(words[1], 16)
        liquidator = "0x" + words[2][24:]
        recv = int(words[3], 16) if len(words) > 3 else 0
    except Exception:  # noqa: BLE001
        return None
    return {
        "chain": chain,
        "block": int(lg.get("blockNumber", "0x0"), 16),
        "ti": int(lg.get("transactionIndex", "0x0"), 16),
        "tx": (lg.get("transactionHash") or "").lower(),
        "user": (topics[3] or "").lower(),
        "coll": (topics[1] or "")[-40:].lower(),
        "debt": (topics[2] or "")[-40:].lower(),
        "liquidator": liquidator.lower(),
        "debt_amt": debt_amt,
        "coll_amt": coll_amt,
        "recv": recv,
    }


def step(state):
    stats = {"requests": 0}
    errors, err_detail, scanned, records = 0, [], {}, []

    for chain, pool in POOLS.items():
        try:
            latest = int(rpc(chain, "eth_blockNumber", [], stats), 16)
            frm = max(0, latest - WINDOW)
            logs = rpc(chain, "eth_getLogs", [{
                "address": pool,
                "fromBlock": hex(frm),
                "toBlock": hex(latest),
                "topics": [LIQ_TOPIC],
            }], stats) or []
            ok = 0
            for lg in logs:
                try:
                    rec = parse_log(chain, lg)
                except Exception:  # noqa: BLE001
                    rec = None
                if rec is not None and rec["tx"]:
                    records.append(rec)
                    ok += 1
            scanned[chain] = {"from": frm, "to": latest, "logs": len(logs), "parsed": ok}
        except Exception as e:  # noqa: BLE001
            errors += 1
            err_detail.append(f"{chain}:{type(e).__name__}:{str(e)[:120]}")
            scanned[chain] = {"error": str(e)[:140]}

    # 実価格（担保・債務・ガス用ネイティブ）
    keys = set()
    for r in records:
        keys.add(f"{r['chain']}:{r['coll']}")
        keys.add(f"{r['chain']}:{r['debt']}")
    for chain in POOLS:
        keys.add(NATIVE_KEY[chain])
    prices = fetch_prices(sorted(keys), stats)
    if not prices:
        errors += 1
        err_detail.append("prices:llama-empty")

    dec_cache = state.get("decimals")
    if not isinstance(dec_cache, dict):
        dec_cache = {}
        state["decimals"] = dec_cache

    def dec_of(chain, token, px):
        k = f"{chain}:{token}"
        if k in dec_cache:
            return dec_cache[k]
        d = None
        if px and px.get("decimals") is not None:
            try:
                d = int(px["decimals"])
            except Exception:  # noqa: BLE001
                d = None
        if d is None:
            try:
                d = int(rpc(chain, "eth_call", [{"to": "0x" + token, "data": "0x313ce567"}, "latest"], stats), 16)
            except Exception:  # noqa: BLE001
                d = 18
        dec_cache[k] = d
        return d

    # 実測ガス（receipt）
    gas_by_tx, order = {}, []
    for r in records:
        if r["tx"] not in gas_by_tx and r["tx"] not in order:
            order.append(r["tx"])
    for tx in order[:MAX_RECEIPTS]:
        chain = next((x["chain"] for x in records if x["tx"] == tx), None)
        try:
            rc = rpc(chain, "eth_getTransactionReceipt", [tx], stats)
            if not rc:
                gas_by_tx[tx] = None
                continue
            gu = int(rc.get("gasUsed") or "0x0", 16)
            gp = int(rc.get("effectiveGasPrice") or rc.get("gasPrice") or "0x0", 16)
            np_ = float((prices.get(NATIVE_KEY[chain]) or {}).get("price") or 0.0)
            gas_by_tx[tx] = (gu * gp / 1e18 * np_) if np_ > 0 else None
        except Exception as e:  # noqa: BLE001
            gas_by_tx[tx] = None
            errors += 1
            err_detail.append(f"{chain}:receipt:{str(e)[:100]}")

    # 1件ずつの推定純益（実価格・実測ガス）
    skipped_price = skipped_gas = skipped_absurd = 0
    profits = []
    for r in records:
        chain = r["chain"]
        px_c = prices.get(f"{chain}:{r['coll']}")
        px_d = prices.get(f"{chain}:{r['debt']}")
        if not px_c or not px_d or px_c.get("price") is None or px_d.get("price") is None:
            skipped_price += 1
            continue
        gas = gas_by_tx.get(r["tx"], "missing")
        if gas == "missing" or gas is None:
            skipped_gas += 1
            continue
        dc = dec_of(chain, r["coll"], px_c)
        dd = dec_of(chain, r["debt"], px_d)
        coll_usd = r["coll_amt"] / (10 ** dc) * float(px_c["price"])
        debt_usd = r["debt_amt"] / (10 ** dd) * float(px_d["price"])
        gross = coll_usd - debt_usd
        if abs(gross) > MAX_ABS_USD:
            skipped_absurd += 1
            continue
        profits.append({
            "chain": chain, "liquidator": r["liquidator"], "net": gross - float(gas),
            "gas": float(gas), "block": r["block"], "ti": r["ti"], "tx": r["tx"], "user": r["user"],
        })

    # state にだけ保存（ファイルには書かない）
    now = int(time.time())
    hist = state.get("hist")
    if not isinstance(hist, dict):
        hist = {}
        state["hist"] = hist
    for p in profits:
        key = f"{p['chain']}:{p['liquidator']}"
        hist.setdefault(key, []).append({
            "ts": now, "p": round(p["net"], 6), "g": round(p["gas"], 6),
            "b": p["block"], "ti": p["ti"], "tx": p["tx"], "u": p["user"],
        })
    cutoff = now - HIST_SEC
    for k in list(hist.keys()):
        kept = [e for e in (hist.get(k) or []) if isinstance(e, dict) and e.get("ts", 0) >= cutoff][-400:]
        if kept:
            hist[k] = kept
        else:
            hist.pop(k, None)

    # 同じ user を複数の liquidator が争ったか（block, transactionIndex で先後）
    by_user = {}
    for k, entries in hist.items():
        chain = k.split(":", 1)[0]
        for e in entries:
            by_user.setdefault((chain, e.get("u")), []).append((e.get("b", 0), e.get("ti", 0), k))
    race = {}
    for _u, lst in by_user.items():
        if len({x[2] for x in lst}) < 2:
            continue
        lst.sort()
        winner = lst[0][2]
        race.setdefault(winner, {"won": 0, "lost": 0})["won"] += 1
        for _b, _ti, k in lst[1:]:
            if k != winner:
                race.setdefault(k, {"won": 0, "lost": 0})["lost"] += 1

    earners = []
    for k, entries in hist.items():
        e24 = [e for e in entries if now - e.get("ts", 0) <= 86400]
        if not e24:
            continue
        chain, addr = k.split(":", 1)
        profit = sum(e.get("p", 0.0) for e in e24)
        gas = sum(e.get("g", 0.0) for e in e24) / len(e24)
        wl = race.get(k) or {}
        if (wl.get("won", 0) + wl.get("lost", 0)) == 0:
            sp = "unknown"
        elif wl.get("won", 0) >= wl.get("lost", 0):
            sp = "yes"
        else:
            sp = "no"
        earners.append({
            "chain": chain,
            "address": addr,
            "contract": POOLS.get(chain),
            "method": "清算(LiquidationCall): 担保を受け取り債務を肩代わり",
            "count_24h": len(e24),
            "est_profit_usd_24h": round(profit, 4),
            "gas_usd_avg": round(gas, 6),
            "speed_race": sp,
            "evidence_tx": [e.get("tx") for e in e24[-3:] if e.get("tx")],
        })
    earners.sort(key=lambda x: -x.get("est_profit_usd_24h", 0.0))
    earners = earners[:10]

    eth_usd = float((prices.get("coingecko:ethereum") or {}).get("price") or 0.0)
    est = sum(p["net"] for p in profits)
    return {
        "errors": errors,
        "opportunities": len(records),
        "est_net_usd": round(est, 6),
        "positive": sum(1 for p in profits if p["net"] > 0),
        "earners": earners,
        "evaluated": len(profits),
        "skipped_unknown_price": skipped_price,
        "skipped_no_gas": skipped_gas,
        "skipped_absurd": skipped_absurd,
        "scanned": scanned,
        "races": {
            "won": sum(1 for v in race.values() for _ in range(v.get("won", 0))),
            "lost": sum(1 for v in race.values() for _ in range(v.get("lost", 0))),
        },
        "requests": stats.get("requests", 0),
        "eth_usd": eth_usd,
        "error_detail": err_detail[:6],
        "note": (
            "L2 の Aave v3 プールの LiquidationCall から、繰り返し清算している liquidator を拾う scout。"
            "利益=担保量×実価格−債務量×実価格−実測ガス(receipt の gasUsed×effectiveGasPrice×ネイティブ実価格)。"
            "価格の取れないトークンを含む清算は数えない(下限)。1件2万ドル超は捨てる。"
            "count_24h/est_profit_usd_24h は state.hist の 24h 実測(初回は 24h 未満=下限)。"
            "速さ勝負は同じ user を別の liquidator と争った回だけ数え、block と transactionIndex の先後で won/lost。"
            "ファイルには書かない(state のみ)。割り込みはしない。"
        ),
    }

"""ds_scout_liq_venus_bsc（scout）：BSC の Venus（Compound v2）清算を 1 件ずつ評価する。

判定役の指示 8（notes/judge/latest.md 21:00）を反映：
- 代表取引の値を全件に当てはめず、取引ごとに 返済額(repayAmount)・担保受取(seizeTokens×exchangeRateStored/1e18)・
  小数桁(underlying.decimals)・実測ガス(gasUsed×effectiveGasPrice×BNB 実価格) を出す。
- 同一取引（txhash＋logIndex）を重複排除する。
- 観測件数（実際に見た清算）と 24 時間集計（state に貯めた 24 時間の観測）を分ける。
- 取得失敗（getlog_errors / errors）・正常な空結果（empty_markets）・評価不能（unpriced / decode_errors）を分ける。
- 2 件だけの相手は確定として earner に載せない（MIN_CONFIRM=5 未満は provisional へ）。

自己完結。中継の research/bsc だけを使い、署名・送金・割り込みはしない。
"""
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode

INTERVAL_SEC = 600
ENABLED = True

RELAY = "http://127.0.0.1:8545/research/bsc"
CALLER = "ds_scout_liq_venus_bsc"
CHAIN = "bsc"
WBNB = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"
MIN_CONFIRM = 5
CHUNK = 250

MARKETS = [
    "0xa07c5b74c9b40447a954e1466938b865b6bbea36",  # vBNB
    "0xfd5840cd36d94d7229439859c0112a4185bc0255",  # vUSDT
    "0xeca88125a5adbe82614ffc12d0db554e2e2867c8",  # vUSDC
    "0x95c78222b3d6e262426483d42cfa53685a67ab9d",  # vBUSD
    "0xf508fcd89b8bd15579dc79a6827aba6ee2742967",  # vETH
    "0x882c173bc7ff3b7786ca16dfed3dfffb9ebe784f",  # vBTC
    "0x151b1e2635a717bcdc836ecd6fbb62b674fe3e1d",  # vXVS
    "0x334b3ecb4dca3593bccc3c7ebd1a1c1d785b54bb",  # vDAI
]

TOPIC = "0x" + keccak.new(digest_bits=256,
                          data=b"LiquidateBorrow(address,address,uint256,address,uint256)").hexdigest()


def _rpc(method, params, timeout=15):
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:140])
    return j.get("result")


def _call(to, data, block="latest"):
    return _rpc("eth_call", [{"to": to, "data": data}, block])


def _meta(st, market, stat):
    """vToken の underlying / decimals / symbol を state にキャッシュする。"""
    meta = st.setdefault("meta", {})
    m = meta.get(market)
    if m and m.get("underlying"):
        return m
    try:
        u = "0x" + str(_call(market, "0x6f307dc3"))[-40:].lower()  # underlying()
        d = int(_call(market, "0x313ce567"), 16)  # decimals()
    except Exception:
        stat["errors"] += 1
        return None
    sym = ""
    try:
        raw = bytes.fromhex(str(_call(market, "0x95d89b41"))[2:])  # symbol()
        ln = int.from_bytes(raw[:32], "big")
        sym = raw[32:32 + ln].decode("utf-8", "ignore").strip("\x00")
    except Exception:
        sym = ""
    m = {"underlying": u, "dec": d, "symbol": sym}
    meta[market] = m
    return m


def _rate(market, block, stat):
    """exchangeRateStored（だめなら exchangeRateCurrent）。担保 cToken → 担保 under の換算に使う。"""
    for sel in ("0x182df0f5", "0xbd6d894d"):
        try:
            v = _call(market, sel, hex(block))
            if v and v != "0x":
                return int(v, 16)
        except Exception:
            continue
    stat["errors"] += 1
    return None


def _prices(addrs):
    """coins.llama.fi の実価格（bsc:0x...）。"""
    addrs = sorted(set(a.lower() for a in addrs if a))
    out = {}
    for i in range(0, len(addrs), 20):
        part = addrs[i:i + 20]
        url = "https://coins.llama.fi/prices/current/" + ",".join("bsc:" + a for a in part)
        try:
            j = requests.get(url, timeout=20).json()
        except Exception:
            continue
        for k, v in (j.get("coins") or {}).items():
            a = k.split(":")[-1].lower()
            try:
                p = float(v.get("price") or 0)
            except Exception:
                p = 0.0
            if p > 0:
                out[a] = p
    return out


def step(state):
    t0 = time.time()
    now = int(time.time())
    stat = {"errors": 0}
    st = state

    try:
        latest = int(_rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "earners": [], "earners_count": 0, "chains_ok": 0,
                "sec": round(time.time() - t0, 2)}

    lo = max(0, latest - CHUNK + 1)
    prev = int(st.get("last_block") or 0)
    gap = max(0, lo - (prev + 1)) if prev else 0
    st["gap_blocks"] = int(st.get("gap_blocks") or 0) + gap

    logs, empty_markets, getlog_errors = [], 0, 0
    for mk in MARKETS:
        try:
            res = _rpc("eth_getLogs", [{"address": mk, "fromBlock": hex(lo), "toBlock": hex(latest),
                                        "topics": [TOPIC]}], timeout=25)
            if res:
                logs.extend(res)
            else:
                empty_markets += 1
        except Exception:
            getlog_errors += 1
            stat["errors"] += 1

    # 同一取引（txhash＋logIndex）の重複排除
    seen = st.setdefault("seen", [])
    seen_set = set(seen)
    new_logs = []
    for lg in logs:
        try:
            key = "%s:%d" % ((lg.get("transactionHash") or "").lower(), int(lg.get("logIndex", "0x0"), 16))
        except Exception:
            stat["errors"] += 1
            continue
        if key in seen_set:
            continue
        seen_set.add(key)
        seen.append(key)
        new_logs.append(lg)
    st["seen"] = seen[-3000:]

    rows, decode_errors = [], 0
    for lg in new_logs:
        try:
            liq, borrower, repay, col_mk, seize = decode(
                ["address", "address", "uint256", "address", "uint256"],
                bytes.fromhex((lg.get("data") or "0x")[2:]))
            rows.append({"liq": liq.lower(), "borrower": borrower.lower(), "repay": int(repay),
                         "col_market": col_mk.lower(), "seize": int(seize),
                         "debt_market": (lg.get("address") or "").lower(),
                         "tx": (lg.get("transactionHash") or "").lower(),
                         "log": int(lg.get("logIndex", "0x0"), 16),
                         "block": int(lg.get("blockNumber", "0x0"), 16)})
        except Exception:
            decode_errors += 1
            stat["errors"] += 1

    metas = {}
    for r in rows:
        for mk in (r["debt_market"], r["col_market"]):
            if mk and mk not in metas:
                metas[mk] = _meta(st, mk, stat)
        r["rate"] = _rate(r["col_market"], r["block"], stat) if r["col_market"] else None

    need = [WBNB]
    for r in rows:
        for mk in (r["debt_market"], r["col_market"]):
            m = metas.get(mk)
            if m:
                need.append(m["underlying"])
    px = _prices(need) if rows else {}
    bnb = px.get(WBNB) or 0.0

    # 実測ガス（receipt.gasUsed × effectiveGasPrice × BNB 実価格）
    gas_usd = {}
    for tx in sorted({r["tx"] for r in rows if r["tx"]}):
        try:
            rc = _rpc("eth_getTransactionReceipt", [tx], timeout=20)
            if not rc:
                stat["errors"] += 1
                continue
            gu = int(rc.get("gasUsed") or "0x0", 16)
            egp = rc.get("effectiveGasPrice")
            if egp is None:
                tr = _rpc("eth_getTransactionByHash", [tx], timeout=20) or {}
                egp = tr.get("gasPrice") or "0x0"
            gas_usd[tx] = gu * int(egp, 16) / 1e18 * bnb
        except Exception:
            stat["errors"] += 1

    obs_new, txs_sample = [], []
    unpriced = 0
    gas_assigned = set()
    for r in rows:
        dm, cm = metas.get(r["debt_market"]), metas.get(r["col_market"])
        if not dm or not cm or not r.get("rate"):
            unpriced += 1
            continue
        pd_, pc = px.get(dm["underlying"]), px.get(cm["underlying"])
        if not pd_ or not pc or bnb <= 0:
            unpriced += 1
            continue
        seize_under = r["seize"] * r["rate"] // 10 ** 18  # 担保 underlying の最小単位
        seize_val = seize_under / 10 ** cm["dec"] * pc
        repay_val = r["repay"] / 10 ** dm["dec"] * pd_
        g = 0.0
        if r["tx"] not in gas_assigned:
            g = gas_usd.get(r["tx"], 0.0)
            gas_assigned.add(r["tx"])
        net = seize_val - repay_val - g
        method = ("Venus(Compound v2) LiquidateBorrow。%s(%s) を %s 返済し %s(%s) を %s 受取。"
                  "利益＝担保受取量(seizeTokens×exchangeRateStored/1e18)×llama実価格"
                  " − 返済量(repayAmount)×同実価格 − 実測ガス(BNB)。exchangeRateStored=%d"
                  % (dm["symbol"] or dm["underlying"], dm["underlying"],
                     ("%.6g" % (r["repay"] / 10 ** dm["dec"])),
                     cm["symbol"] or cm["underlying"], cm["underlying"],
                     ("%.6g" % (seize_under / 10 ** cm["dec"])), r["rate"]))
        o = {"ts": now, "tx": r["tx"], "log": r["log"], "liq": r["liq"],
             "market": r["debt_market"], "net": round(net, 6), "gas": round(g, 6),
             "block": r["block"], "method": method}
        obs_new.append(o)
        txs_sample.append({"tx": r["tx"], "log": r["log"], "block": r["block"],
                           "liquidator": r["liq"],
                           "debt": dm["symbol"] or dm["underlying"], "debt_decimals": dm["dec"],
                           "repay_amount": str(r["repay"]), "repay_usd": round(repay_val, 6),
                           "collateral": cm["symbol"] or cm["underlying"],
                           "collateral_decimals": cm["dec"],
                           "seize_tokens": str(r["seize"]), "exchange_rate_stored": str(r["rate"]),
                           "seize_underlying": str(seize_under), "seize_usd": round(seize_val, 6),
                           "gas_usd": round(g, 6), "net_usd": round(net, 6)})

    # 24 時間の観測を state に貯める（観測件数と 24 時間集計を分ける）
    obs = st.setdefault("obs", [])
    obs.extend(obs_new)
    obs = [o for o in obs if int(o.get("ts") or 0) > now - 86400][-400:]
    st["obs"] = obs

    cov = st.setdefault("cov", [])
    cov.append({"ts": now, "blocks": CHUNK})
    cov = [c for c in cov if int(c.get("ts") or 0) > now - 86400]
    st["cov"] = cov
    cov_blocks = sum(int(c.get("blocks") or 0) for c in cov)

    by = {}
    for o in obs:
        by.setdefault(o["liq"], []).append(o)
    earners, provisional = [], []
    scale = (28800.0 / cov_blocks) if cov_blocks > 0 else 1.0
    for liq, arr in by.items():
        nets = [o["net"] for o in arr]
        n = len(arr)
        total = sum(nets)
        pos = sum(1 for x in nets if x > 0)
        mk_count = {}
        for o in arr:
            mk_count[o["market"]] = mk_count.get(o["market"], 0) + 1
        mk = max(mk_count, key=mk_count.get)
        top = sorted(arr, key=lambda o: -o["net"])[:5]
        e = {"chain": CHAIN, "address": liq, "contract": mk,
             "method": arr[-1].get("method", ""),
             "count_24h": n, "count_observed": n,
             "count_24h_scaled": int(round(n * scale)),
             "est_profit_usd_24h": round(total, 4),
             "est_profit_usd_24h_scaled": round(total * scale, 4),
             "gas_usd_avg": round(sum(o["gas"] for o in arr) / max(n, 1), 6),
             "positive_share": round(pos / n, 3),
             "speed_race": "unknown",
             "evidence_tx": [o["tx"] for o in top],
             "coverage_blocks_24h": cov_blocks}
        if n >= MIN_CONFIRM:
            earners.append(e)
        else:
            e["why_provisional"] = ("観測 %d 件（確定の基準 %d 件未満）。確定として掲載しない。"
                                    % (n, MIN_CONFIRM))
            provisional.append(e)
    earners.sort(key=lambda e: -e["est_profit_usd_24h"])
    provisional.sort(key=lambda e: -e["est_profit_usd_24h"])

    st["last_block"] = latest

    return {
        "opportunities": len(obs_new),
        "est_net_usd": round(sum(o["net"] for o in obs_new), 6),
        "positive": sum(1 for o in obs_new if o["net"] > 0),
        "errors": stat["errors"],
        "earners": earners[:10],
        "earners_count": len(earners),
        "provisional": provisional[:10],
        "provisional_count": len(provisional),
        "chains_ok": 1,
        "window": {"from_block": lo, "to_block": latest, "blocks": CHUNK},
        "logs_seen": len(logs),
        "logs_new": len(new_logs),
        "empty_markets": empty_markets,
        "getlog_errors": getlog_errors,
        "decode_errors": decode_errors,
        "unpriced": unpriced,
        "txs": txs_sample[:12],
        "observed_24h": len(obs),
        "coverage_blocks_24h": cov_blocks,
        "gap_blocks": st["gap_blocks"],
        "sec": round(time.time() - t0, 2),
    }

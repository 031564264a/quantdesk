"""ds_scout_leftover_rare_collateral（型: liquidation-leftovers の scout）。

急落時に大手が取りこぼす「希少な担保の市場」の清算を、Aave v3 互換プールの
LiquidationCall ログから探す。
- 担保ごとの清算件数が少ない（<= RARE_MAX）清算を「取りこぼし候補」とする。
- 清算者ごとに件数・推定純益（担保受取×実価格 − 債務返済×実価格 − 実測ガス）を積み、
  証拠の取引が 2 件以上ある清算者だけを earners に出す（証拠 1 件の thin を書かない）。
- 価格は coins.llama.fi、ガスは eth_gasPrice と receipt（gasUsed×effectiveGasPrice）。
- research レーンだけを読み、署名・送金・割り込みはしない。自己完結。
"""
import time
from collections import defaultdict

import requests
from eth_abi import decode as abi_decode
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True

RELAY = "http://127.0.0.1:8545/research"
CALLER = "ds_scout_leftover_rare_collateral"
LLAMA = "https://coins.llama.fi"
DEADLINE_SEC = 45

LIQ_SIG = "LiquidationCall(address,address,address,uint256,uint256,address,bool)"

# (chain, pool(Aave v3 互換), 見るブロック数, getLogs 1 回の幅, llama チェーン名, ネイティブ価格キー, 想定ブロック秒)
MARKETS = [
    ("ethereum", "0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2", 7200, 1200, "ethereum", "coingecko:ethereum", 12.0),
    ("optimism", "0x794a61358d6845594f94dc1db02a252b5b4814ad", 3600, 1200, "optimism", "coingecko:ethereum", 2.0),
    ("arbitrum", "0x794a61358d6845594f94dc1db02a252b5b4814ad", 20000, 4000, "arbitrum", "coingecko:ethereum", 0.25),
    ("base", "0xa238dd80c259a72e81d7e4664a9801593f98d1c5", 3600, 1200, "base", "coingecko:ethereum", 2.0),
    ("polygon", "0x794a61358d6845594f94dc1db02a252b5b4814ad", 3600, 1200, "polygon", "coingecko:matic-network", 2.0),
    ("avalanche", "0x794a61358d6845594f94dc1db02a252b5b4814ad", 3600, 1200, "avax", "coingecko:avalanche-2", 2.0),
    ("bsc", "0x6807dc923806fe8fd134338eabca509979a7e0cb", 2400, 1200, "bsc", "coingecko:binancecoin", 3.0),
    ("mantle", "0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3", 3600, 1200, "mantle", "coingecko:mantle", 2.0),
]

RARE_MAX = 3            # 担保ごとの清算件数がこれ以下なら「希少担保＝取りこぼし候補」
EST_GAS_UNITS = 400000  # receipt が取れない取引の順位付け用の仮ガス（最終値は receipt で置き換える）
MAX_RECEIPTS = 30


def _topic0(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode("utf-8"))
    return "0x" + k.hexdigest()


LIQ_TOPIC = _topic0(LIQ_SIG)


def _rpc(session, chain, method, params, timeout=12):
    r = session.post(f"{RELAY}/{chain}",
                     json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                     headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:180])
    return j.get("result") if isinstance(j, dict) else None


def _addr(topic):
    return "0x" + str(topic)[-40:].lower()


def _decode(lg):
    t = lg.get("topics") or []
    data = lg.get("data") or "0x"
    if len(t) < 4 or len(data) < 2 + 64 * 3:
        return None
    try:
        raw = bytes.fromhex(data[2:])
        debt_cover, coll_amt, liquidator, recv = abi_decode(
            ["uint256", "uint256", "address", "bool"], raw)
    except Exception:  # noqa: BLE001
        return None
    bn = lg.get("blockNumber")
    try:
        block = int(bn, 16) if isinstance(bn, str) else int(bn or 0)
    except Exception:  # noqa: BLE001
        block = 0
    return {"collateral": _addr(t[1]), "debt": _addr(t[2]), "user": _addr(t[3]),
            "debt_cover": int(debt_cover), "coll_amt": int(coll_amt),
            "liquidator": str(liquidator).lower(), "recv_atoken": bool(recv),
            "tx": str(lg.get("transactionHash") or "").lower(), "block": block}


def _prices(session, keys):
    out = {}
    keys = [k for k in dict.fromkeys(keys) if k]
    for i in range(0, len(keys), 60):
        part = keys[i:i + 60]
        try:
            r = session.get(f"{LLAMA}/prices/current/{','.join(part)}", timeout=15)
            coins = (r.json() or {}).get("coins") or {}
        except Exception:  # noqa: BLE001
            coins = {}
        for k, v in coins.items():
            p = v.get("price") if isinstance(v, dict) else None
            if isinstance(p, (int, float)) and p > 0:
                out[str(k).lower()] = float(p)
    return out


def _decimals(session, chain, token, cache):
    ck = f"{chain}:{token}"
    if ck in cache:
        return int(cache[ck])
    dec = 18
    try:
        res = _rpc(session, chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=8)
        if isinstance(res, str) and len(res) >= 3:
            v = int(res, 16)
            if 0 < v <= 24:
                dec = v
    except Exception:  # noqa: BLE001
        pass
    if len(cache) > 400:
        cache.clear()
    cache[ck] = dec
    return dec


def _group(events, rare):
    groups = defaultdict(lambda: {"n": 0, "net": 0.0, "gas": 0.0, "txs": [], "colls": set(),
                                  "rare": 0, "unpriced": 0})
    for e in events:
        g = groups[(e["chain"], e["liquidator"], e["pool"])]
        g["n"] += 1
        if e.get("net_usd") is None:
            g["unpriced"] += 1
        else:
            g["net"] += e["net_usd"]
            g["gas"] += e.get("gas_est_usd", 0.0)
        tx = e.get("tx") or ""
        if tx and tx not in g["txs"]:
            g["txs"].append(tx)
        g["colls"].add(e["collateral"])
        if (e["chain"], e["collateral"]) in rare:
            g["rare"] += 1
    return groups


def step(state):
    session = requests.Session()
    t0 = time.time()
    deadline = t0 + DEADLINE_SEC
    dec_cache = state.setdefault("decimals", {})
    errors = 0
    events = []
    windows = {}
    chains_ok = 0

    # 1) research レーンで LiquidationCall を読む
    for chain, pool, lookback, chunk, llama_chain, native_key, bsec in MARKETS:
        if time.time() > deadline:
            break
        try:
            head = int(_rpc(session, chain, "eth_blockNumber", []), 16)
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        start = max(0, head - lookback)
        to = head
        ok = True
        while to > start and time.time() < deadline:
            fr = max(start, to - chunk)
            try:
                logs = _rpc(session, chain, "eth_getLogs", [{
                    "address": pool, "fromBlock": hex(fr), "toBlock": hex(to),
                    "topics": [LIQ_TOPIC]}]) or []
            except Exception:  # noqa: BLE001
                errors += 1
                ok = False
                break
            for lg in logs:
                d = _decode(lg)
                if d:
                    d["chain"] = chain
                    d["pool"] = pool
                    d["llama_chain"] = llama_chain
                    d["native_key"] = native_key
                    events.append(d)
            to = fr - 1
        if ok:
            chains_ok += 1
            windows[chain] = {"head": head, "from": start, "blocks": head - start,
                              "approx_sec": int((head - start) * bsec)}

    # 2) 価格（担保・債務・ネイティブ）
    keys = [m[5] for m in MARKETS]
    for e in events:
        keys.append(f"{e['llama_chain']}:{e['collateral']}")
        keys.append(f"{e['llama_chain']}:{e['debt']}")
    prices = _prices(session, keys)

    # 3) ガス価格（チェーンごと）
    gas_price = {}
    for e in events:
        c = e["chain"]
        if c in gas_price:
            continue
        try:
            gas_price[c] = int(_rpc(session, c, "eth_gasPrice", []), 16)
        except Exception:  # noqa: BLE001
            gas_price[c] = 0
            errors += 1

    # 4) 1 件ずつの推定純益（担保受取×実価格 − 債務返済×実価格 − ガス）
    unpriced = 0
    for e in events:
        pc = prices.get(f"{e['llama_chain']}:{e['collateral']}".lower())
        pd = prices.get(f"{e['llama_chain']}:{e['debt']}".lower())
        pn = prices.get(str(e["native_key"]).lower()) or 0.0
        if not pc or not pd:
            e["net_usd"] = None
            unpriced += 1
            continue
        dc = _decimals(session, e["chain"], e["collateral"], dec_cache)
        dd = _decimals(session, e["chain"], e["debt"], dec_cache)
        seized = e["coll_amt"] / (10 ** dc) * pc
        repaid = e["debt_cover"] / (10 ** dd) * pd
        gas_usd = (EST_GAS_UNITS * gas_price.get(e["chain"], 0) / 1e18) * pn
        e["seized_usd"] = seized
        e["repaid_usd"] = repaid
        e["gas_est_usd"] = gas_usd
        e["net_usd"] = seized - repaid - gas_usd

    # 5) 担保ごとの清算件数 → 希少担保（取りこぼし候補）
    per_chain_coll = defaultdict(int)
    for e in events:
        per_chain_coll[(e["chain"], e["collateral"])] += 1
    rare = {k for k, v in per_chain_coll.items() if v <= RARE_MAX}

    # 6) 証拠が 2 件以上ある清算者の上位だけ receipt を取り、実測ガスで置き換える
    groups = _group(events, rare)
    cand = sorted([(k, g) for k, g in groups.items() if len(g["txs"]) >= 2],
                  key=lambda kv: -kv[1]["net"])
    receipts = {}
    fetched = 0
    for (chain, _liq, _pool), g in cand[:12]:
        for tx in g["txs"][:3]:
            if fetched >= MAX_RECEIPTS or time.time() > deadline:
                break
            if (chain, tx) in receipts:
                continue
            fetched += 1
            try:
                r = _rpc(session, chain, "eth_getTransactionReceipt", [tx], timeout=10)
            except Exception:  # noqa: BLE001
                errors += 1
                continue
            if isinstance(r, dict):
                try:
                    gu = int(r.get("gasUsed") or "0x0", 16)
                    egp = r.get("effectiveGasPrice") or r.get("gasPrice") or "0x0"
                    receipts[(chain, tx)] = (gu, int(egp, 16))
                except Exception:  # noqa: BLE001
                    pass
    for e in events:
        rec = receipts.get((e["chain"], e["tx"]))
        pn = prices.get(str(e["native_key"]).lower()) or 0.0
        if rec and pn and e.get("net_usd") is not None:
            gu, gp = rec
            gas_usd = gu * gp / 1e18 * pn
            e["gas_est_usd"] = gas_usd
            e["net_usd"] = e["seized_usd"] - e["repaid_usd"] - gas_usd

    # 7) 清算者ごとに集計（証拠の取引が 2 件以上の清算者だけを earners に）
    groups = _group(events, rare)
    earners = []
    for (chain, liq, pool), g in sorted(groups.items(), key=lambda kv: -kv[1]["net"]):
        if len(g["txs"]) < 2:
            continue
        colls = sorted(g["colls"])
        method = ("Aave v3 LiquidationCall の清算者（希少担保の取りこぼし scout: 担保 "
                  + ", ".join(colls[:2]) + f" / 観測 {g['n']} 回・うち希少担保 {g['rare']} 回）")
        priced_n = max(1, g["n"] - g["unpriced"])
        earners.append({
            "chain": chain,
            "address": liq,
            "contract": pool,
            "method": method,
            "count_24h": g["n"],
            "est_profit_usd_24h": round(g["net"], 4),
            "gas_usd_avg": round(g["gas"] / priced_n, 6),
            "speed_race": "unknown",
            "evidence_tx": g["txs"][:5],
        })
        if len(earners) >= 10:
            break

    priced = [e for e in events if e.get("net_usd") is not None]
    est_total = sum(e["net_usd"] for e in priced)
    positive = sum(1 for e in priced if e["net_usd"] > 0)

    return {
        "errors": errors,
        "opportunities": len(events),
        "est_net_usd": round(est_total, 4),
        "positive": positive,
        "earners": earners,
        "earners_count": len(earners),
        "logs_seen": len(events),
        "chains_ok": chains_ok,
        "unpriced": unpriced,
        "liquidators": len({(e["chain"], e["liquidator"]) for e in events}),
        "rare_collateral_markets": len(rare),
        "rare_collateral_list": [{"chain": k[0], "collateral": k[1], "n": per_chain_coll[k]}
                                 for k in sorted(rare)[:12]],
        "windows": windows,
        "receipts": len(receipts),
        "elapsed_sec": round(time.time() - t0, 1),
    }

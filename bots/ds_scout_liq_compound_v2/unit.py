"""ds_scout_liq_compound_v2（runner の scout）

Compound v2 をフォークしたプール（Venus/BSC、Benqi/Avalanche、Compound v2/Ethereum）の清算
LiquidateBorrow を research レーンで読み、同じ liquidator が繰り返し清算して利益を出しているかを
見つける。利益＝受け取った担保（seizeTokens × exchangeRateStored）× 実価格 × 清算ボーナス
8%/108% − 実測ガス（gasUsed × effectiveGasPrice × ネイティブ価格）。
自己完結・送信なし・署名なし・ファイル書き込みなし。割り込み（サンドイッチ/フロントラン）はしない。
"""
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_liq_compound_v2"

# さかのぼるブロック数と getLogs の分割幅（チェーンごとの上限に合わせる）
CHAINS = {
    "bsc": (4000, 800),
    "avalanche": (1800, 600),
    "ethereum": (240, 240),
}
CHAIN_ALIASES = {
    "bsc": ["bsc", "bnb"],
    "avalanche": ["avalanche", "avax"],
    "ethereum": ["ethereum"],
}
LLAMA_CHAIN = {"bsc": "bsc", "bnb": "bsc", "avalanche": "avax", "avax": "avax", "ethereum": "ethereum"}
NATIVE_ID = {
    "bsc": "coingecko:binancecoin",
    "bnb": "coingecko:binancecoin",
    "avalanche": "coingecko:avalanche-2",
    "avax": "coingecko:avalanche-2",
    "ethereum": "coingecko:ethereum",
}
INCENTIVE = 0.08  # 清算ボーナス（Compound v2 / Venus の標準。実市場は 8〜10%）
MAX_EVENTS = 20
MAX_SEC = 45.0


def _keccak(s):
    k = keccak.new(digest_bits=256)
    k.update(s.encode())
    return k.hexdigest()


LIQ_TOPIC = "0x" + _keccak("LiquidateBorrow(address,address,uint256,address,uint256)")
SEL_UNDERLYING = "0x" + _keccak("underlying()")[:8]
SEL_DECIMALS = "0x" + _keccak("decimals()")[:8]
SEL_EXRATE = "0x" + _keccak("exchangeRateStored()")[:8]


def _int(x, default=0):
    try:
        if isinstance(x, str):
            return int(x, 16) if x.startswith("0x") else int(x)
        return int(x)
    except Exception:  # noqa: BLE001
        return default


def rpc(chain, method, params, timeout=20):
    r = requests.post(
        f"{RELAY}/research/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:140])
    return j.get("result")


def available_chains():
    try:
        j = requests.get(RELAY + "/", timeout=10).json()
        return set(j.get("chains") or [])
    except Exception:  # noqa: BLE001
        return set()


def get_logs(chain, frm, to, chunk, errors):
    out = []
    start = frm
    while start <= to:
        end = min(start + chunk - 1, to)
        try:
            res = rpc(chain, "eth_getLogs", [{
                "fromBlock": hex(start), "toBlock": hex(end), "topics": [LIQ_TOPIC],
            }], timeout=25)
            out.extend(res or [])
            start = end + 1
            if len(out) > 3000:
                break
        except Exception as e:  # noqa: BLE001
            errors.append(f"{chain}:logs:{start}-{end}:{str(e)[:80]}")
            if chunk > 150:
                chunk = max(150, chunk // 2)
                continue
            start = end + 1
    return out


def parse_liq(lg, chain):
    topics = lg.get("topics") or []
    data = (lg.get("data") or "0x")[2:]
    words = [data[i:i + 64] for i in range(0, len(data) - 63, 64)]
    if len(topics) >= 2:
        liquidator = "0x" + topics[1][-40:].lower()
        rest = words
    else:
        if len(words) < 5:
            return None
        liquidator = "0x" + words[0][-40:].lower()
        rest = words[1:]
    if len(rest) < 4:
        return None
    try:
        return {
            "chain": chain,
            "block": _int(lg.get("blockNumber")),
            "tx": lg.get("transactionHash"),
            "liquidator": liquidator,
            "borrower": "0x" + rest[0][-40:].lower(),
            "repay": int(rest[1], 16),
            "coll": "0x" + rest[2][-40:].lower(),
            "seize": int(rest[3], 16),
        }
    except Exception:  # noqa: BLE001
        return None


def market_info(chain, ctoken, cache, errors):
    key = f"{chain}:{ctoken.lower()}"
    hit = cache.get(key)
    if hit:
        return hit
    try:
        u = rpc(chain, "eth_call", [{"to": ctoken, "data": SEL_UNDERLYING}, "latest"])
        if not u or u == "0x":
            return None
        underlying = "0x" + u[-40:].lower()
        d = rpc(chain, "eth_call", [{"to": underlying, "data": SEL_DECIMALS}, "latest"])
        decimals = _int(d, 18)
        if decimals <= 0 or decimals > 36:
            decimals = 18
        info = {"underlying": underlying, "decimals": decimals}
        cache[key] = info
        return info
    except Exception as e:  # noqa: BLE001
        errors.append(f"mkt:{key}:{str(e)[:70]}")
        return None


def fetch_prices(ids, pcache, now, errors):
    need = [i for i in ids if i and not (i in pcache and now - pcache[i][0] < 900)]
    if need:
        try:
            r = requests.get("https://coins.llama.fi/prices/current/" + ",".join(sorted(set(need))), timeout=15)
            for k, v in (r.json().get("coins") or {}).items():
                p = v.get("price")
                if p:
                    pcache[k] = [now, float(p)]
        except Exception as e:  # noqa: BLE001
            errors.append(f"price:{str(e)[:70]}")
    return {i: pcache[i][1] for i in ids if i in pcache}


def gas_usd(chain, txhash, native_usd, errors):
    try:
        rc = rpc(chain, "eth_getTransactionReceipt", [txhash])
        if not rc:
            return None, None
        g = _int(rc.get("gasUsed"))
        gp = _int(rc.get("effectiveGasPrice") or rc.get("gasPrice"))
        return g * gp / 1e18 * native_usd, rc.get("to")
    except Exception as e:  # noqa: BLE001
        errors.append(f"{chain}:rc:{str(e)[:60]}")
        return None, None


def step(state):
    t0 = time.time()
    now = time.time()
    errors = []
    hist = state.setdefault("hist", [])
    seen = state.setdefault("seen", [])
    seen_set = set(seen)
    cache = state.setdefault("cache", {})
    pcache = state.setdefault("pcache", {})
    scanned = {}
    avail = available_chains()

    events = []
    contest = {}
    for base, (span, chunk) in CHAINS.items():
        chain = None
        for alias in CHAIN_ALIASES.get(base, [base]):
            if not avail or alias in avail:
                chain = alias
                break
        if chain is None:
            errors.append(f"{base}:not_in_relay")
            continue
        if time.time() - t0 > MAX_SEC * 0.5:
            break
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{chain}:head:{str(e)[:70]}")
            continue
        frm = max(1, head - span + 1)
        logs = get_logs(chain, frm, head, chunk, errors)
        for lg in logs:
            key = f"{chain}:{lg.get('transactionHash')}:{lg.get('logIndex')}"
            if key in seen_set:
                continue
            seen_set.add(key)
            seen.append(key)
            ev = parse_liq(lg, chain)
            if ev:
                events.append(ev)
                contest.setdefault((chain, ev["borrower"]), set()).add(ev["liquidator"])
        scanned[chain] = {"from": frm, "to": head, "logs": len(logs)}
    state["seen"] = seen[-3000:]

    ev_slice = events[-MAX_EVENTS:] if len(events) > MAX_EVENTS else events
    for ev in ev_slice:
        if time.time() - t0 > MAX_SEC * 0.6:
            break
        info = market_info(ev["chain"], ev["coll"], cache, errors)
        if info:
            ev["dec"] = info["decimals"]
            ev["pid"] = f"{LLAMA_CHAIN.get(ev['chain'], ev['chain'])}:{info['underlying']}"

    ids = [ev["pid"] for ev in ev_slice if ev.get("pid")]
    used_chains = {ev["chain"] for ev in ev_slice}
    ids += [NATIVE_ID[c] for c in used_chains if c in NATIVE_ID]
    px = fetch_prices(ids, pcache, now, errors)
    natives = {c: px.get(NATIVE_ID.get(c, ""), 0.0) for c in used_chains}

    new_hist = []
    for ev in ev_slice:
        if time.time() - t0 > MAX_SEC:
            break
        pid = ev.get("pid")
        price = px.get(pid) if pid else None
        if not price or not ev.get("dec"):
            continue
        try:
            ex = int(rpc(ev["chain"], "eth_call", [{"to": ev["coll"], "data": SEL_EXRATE}, "latest"]), 16)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{ev['chain']}:exrate:{str(e)[:60]}")
            continue
        seized = ev["seize"] * ex / 1e18 / (10 ** ev["dec"])
        gain = seized * price * INCENTIVE / (1 + INCENTIVE)
        gas, to = gas_usd(ev["chain"], ev["tx"], natives.get(ev["chain"], 0.0), errors)
        if gas is None:
            gas = 0.0
        net = gain - gas
        new_hist.append({
            "ts": now, "chain": ev["chain"], "liquidator": ev["liquidator"],
            "contract": to, "tx": ev["tx"], "block": ev["block"],
            "gain": round(gain, 6), "gas": round(gas, 6), "net": round(net, 6),
            "contest": len(contest.get((ev["chain"], ev["borrower"]), ())) > 1,
        })

    cut = now - 86400
    allh = [h for h in hist if h.get("ts", 0) >= cut] + new_hist
    allh = allh[-4000:]
    state["hist"] = allh

    agg = {}
    for h in allh:
        k = (h["chain"], h["liquidator"])
        a = agg.setdefault(k, {"n": 0, "net": 0.0, "gas": 0.0, "txs": [], "contract": h.get("contract"), "contest": False})
        a["n"] += 1
        a["net"] += h["net"]
        a["gas"] += h["gas"]
        if h.get("contest"):
            a["contest"] = True
        if len(a["txs"]) < 3 and h["tx"] not in a["txs"]:
            a["txs"].append(h["tx"])

    earners = []
    for (chain, addr), a in sorted(agg.items(), key=lambda kv: -kv[1]["net"])[:10]:
        earners.append({
            "chain": chain,
            "address": addr,
            "contract": a["contract"] or "",
            "method": "Compound v2 系の清算 LiquidateBorrow(borrower, repayAmount, cTokenCollateral) を cToken に送り、担保を割安に受け取る（Venus/Benqi/Compound v2）",
            "count_24h": a["n"],
            "est_profit_usd_24h": round(a["net"], 4),
            "gas_usd_avg": round(a["gas"] / a["n"], 6) if a["n"] else 0.0,
            "speed_race": "yes" if a["contest"] else "unknown",
            "evidence_tx": a["txs"],
        })

    return {
        "errors": len(errors),
        "opportunities": len(new_hist),
        "est_net_usd": round(sum(h["net"] for h in new_hist), 6),
        "positive": sum(1 for h in new_hist if h["net"] > 0),
        "earners": earners,
        "scanned": scanned,
        "error_detail": errors[:8],
        "sec": round(time.time() - t0, 2),
        "note": "Compound v2 系（Venus/BSC・Benqi/Avalanche・Compound v2/Ethereum）の清算イベント LiquidateBorrow（topic0 は keccak で算出）を research レーンで読み、liquidator（indexed なら topics[1]、無ければ data の 1 語目）ごとにまとめる。利益＝受け取った担保（seizeTokens × exchangeRateStored()/1e18 → underlying の実単位）× Coins.llama.fi の実価格 × 清算ボーナス 8/108 − 実測ガス（gasUsed × effectiveGasPrice × ネイティブ価格）。ボーナスは市場ごとに 8〜10% なので利益は下限寄り。同じ借り手を同じ実行内で 2 人以上が清算していれば speed_race=yes、それ以外は unknown（割り込みはしない）。count_24h/est_profit_usd_24h は state.hist の 24h 実測（履歴が 24h 未満なら下限）。CEther のように underlying() が無い担保は数えない。",
    }

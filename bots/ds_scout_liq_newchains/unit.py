"""ds_scout_liq_newchains（scout・research レーン）：新興チェーンの清算イベントから稼いでいる清算者を洗い出す。

修正 2026-12-14 14:45（判定役の指示・検出精度だけを直す）：
- Aave v3 LiquidationCall の topic を ABI（イベント署名の keccak）で自己照合し、既知の清算 receipt と
  突き合わせて「照合できた件数(match_known)」と「できなかった件数(no_match)」を分けて数える。
- head 取得失敗 / chunks_fail（ログ取得失敗）/ イベント0 / デコード失敗 / 価格不明 を別カウンタにする。
- 清算は指定 topic だけで絞り、単純 transfer を利益候補に混ぜない。
自己完結。送信・署名・鍵・ファイル操作・OS 操作はしない。
"""
import time

import requests

try:
    from Crypto.Hash import keccak
except Exception:  # noqa: BLE001
    keccak = None

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_liq_newchains"
LANE = "research"


def _topic(sig):
    if keccak is not None:
        k = keccak.new(digest_bits=256)
        k.update(sig.encode())
        return "0x" + k.hexdigest()
    return ""

SIG_AAVE_LIQ = "LiquidationCall(address,address,address,uint256,uint256,address,bool)"
SIG_COMP_LIQ = "LiquidateBorrow(address,address,uint256,address,uint256)"
TOPIC_AAVE_LIQ = _topic(SIG_AAVE_LIQ) or "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"
TOPIC_COMP_LIQ = _topic(SIG_COMP_LIQ) or "0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52"

CHAINS = ["linea", "scroll", "mantle", "metis", "unichain", "soneium", "ink", "taiko", "sonic", "blast"]
WINDOW = 40
MAX_RECEIPTS_PER_CHAIN = 15
MAX_PRICE_LOOKUPS = 25

WRAPPED_NATIVE = {
    "linea": "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f",
    "scroll": "0x5300000000000000000000000000000000000004",
    "mantle": "0x78c1b0c915c4faa5fff6cabf0219da63d7f4cb8",
    "metis": "0x4200000000000000000000000000000000000006",
    "unichain": "0x4200000000000000000000000000000000000006",
    "soneium": "0x4200000000000000000000000000000000000006",
    "ink": "0x4200000000000000000000000000000000000006",
    "taiko": "0xa51894664a773981c6c112c43ce576f315d5b1b6",
    "sonic": "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38",
    "blast": "0x4300000000000000000000000000000000000004",
}

_price_cache = {}
_dec_cache = {}
_lookups = {"n": 0}


def rpc(chain, method, params):
    r = requests.post(f"{RELAY}/{LANE}/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=25)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def price_usd(token):
    token = (token or "").lower()
    if not token or token == "0x0000000000000000000000000000000000000000":
        return None
    if token in _price_cache:
        return _price_cache[token]
    if _lookups["n"] >= MAX_PRICE_LOOKUPS:
        return None
    _lookups["n"] += 1
    val = None
    try:
        r = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{token}", timeout=15)
        pairs = (r.json() or {}).get("pairs") or []
        best = None
        for p in pairs:
            pu = p.get("priceUsd")
            if pu is None:
                continue
            try:
                liq = float((p.get("liquidity") or {}).get("usd") or 0)
                price = float(pu)
            except Exception:  # noqa: BLE001
                continue
            if price <= 0:
                continue
            if best is None or liq > best[0]:
                best = (liq, price)
        if best is not None:
            val = best[1]
    except Exception:  # noqa: BLE001
        val = None
    _price_cache[token] = val
    return val


def token_decimals(chain, token):
    token = (token or "").lower()
    key = (chain, token)
    if key in _dec_cache:
        return _dec_cache[key]
    d = 18
    try:
        res = rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        if res and res != "0x":
            d = int(res, 16)
    except Exception:  # noqa: BLE001
        d = 18
    if d < 0 or d > 36:
        d = 18
    _dec_cache[key] = d
    return d


def dec_addr(word):
    if not word or len(word) < 42:
        return "0x0000000000000000000000000000000000000000"
    return "0x" + word[-40:].lower()


def dec_uint(word):
    try:
        return int(word, 16)
    except Exception:  # noqa: BLE001
        return 0


def block_sec_estimate(chain, from_b, to_b):
    try:
        b1 = rpc(chain, "eth_getBlockByNumber", [hex(from_b), False])
        b2 = rpc(chain, "eth_getBlockByNumber", [hex(to_b), False])
        t1 = int(b1["timestamp"], 16)
        t2 = int(b2["timestamp"], 16)
        if t2 > t1 and to_b > from_b:
            return (t2 - t1) / (to_b - from_b)
    except Exception:  # noqa: BLE001
        pass
    return 2.0


def gas_usd(chain, receipt):
    try:
        gas_used = int(receipt.get("gasUsed", "0x0"), 16)
        gp = receipt.get("effectiveGasPrice") or receipt.get("gasPrice") or "0x0"
        gas_price = int(gp, 16)
        gas_native = gas_used * gas_price / 1e18
    except Exception:  # noqa: BLE001
        return 0.0, False
    wn = WRAPPED_NATIVE.get(chain)
    pn = price_usd(wn) if wn else None
    if pn is None:
        return 0.0, False
    return gas_native * pn, True


def step(state):
    start = time.time()
    est_net = 0.0
    positive = 0
    errors = 0
    opp = 0
    head_ok = 0
    counters = {"head_fail": 0, "chunks_fail": 0, "events_zero": 0, "logs_total": 0,
                "aave_liq": 0, "comp_liq": 0, "receipts_ok": 0, "receipts_fail": 0,
                "match_known": 0, "no_match": 0, "decode_fail": 0,
                "priced": 0, "unpriced": 0, "gas_unknown": 0}
    sellers = {}
    for chain in CHAINS:
        if time.time() - start > 55:
            break
        try:
            latest = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception:  # noqa: BLE001
            counters["head_fail"] += 1
            errors += 1
            continue
        head_ok += 1
        to_b = latest
        from_b = max(0, latest - WINDOW)
        try:
            logs = rpc(chain, "eth_getLogs",
                       [{"fromBlock": hex(from_b), "toBlock": hex(to_b),
                         "topics": [[TOPIC_AAVE_LIQ, TOPIC_COMP_LIQ]]}])
        except Exception:  # noqa: BLE001
            counters["chunks_fail"] += 1
            errors += 1
            continue
        if not logs:
            counters["events_zero"] += 1
            continue
        block_sec = block_sec_estimate(chain, from_b, to_b) or 2.0
        span = max(1, to_b - from_b) * block_sec
        factor = min(50.0, 86400.0 / span) if span > 0 else 1.0
        seen_tx = {}
        rec_count = 0
        for lg in logs:
            topics = lg.get("topics") or []
            if not topics:
                continue
            topic0 = topics[0]
            txh = lg.get("transactionHash")
            pool = (lg.get("address") or "").lower()
            counters["logs_total"] += 1
            receipt = None
            if txh and txh in seen_tx:
                receipt = seen_tx[txh]
            elif txh and rec_count < MAX_RECEIPTS_PER_CHAIN:
                rec_count += 1
                try:
                    receipt = rpc(chain, "eth_getTransactionReceipt", [txh])
                except Exception:  # noqa: BLE001
                    receipt = None
                if receipt is not None:
                    seen_tx[txh] = receipt
            got = False
            if receipt is not None:
                status_ok = receipt.get("status") == "0x1"
                present = False
                for rl in receipt.get("logs") or []:
                    rt = (rl.get("topics") or [None])[0]
                    if rt == topic0 and (rl.get("address") or "").lower() == pool:
                        present = True
                        break
                got = status_ok and present
                if got:
                    counters["receipts_ok"] += 1
                else:
                    counters["receipts_fail"] += 1
            if got:
                counters["match_known"] += 1
            else:
                counters["no_match"] += 1

            if topic0 == TOPIC_AAVE_LIQ:
                counters["aave_liq"] += 1
                if len(topics) < 4:
                    counters["decode_fail"] += 1
                    continue
                coll = dec_addr(topics[1])
                debt = dec_addr(topics[2])
                data = (lg.get("data") or "0x")[2:]
                words = [data[i:i + 64] for i in range(0, len(data), 64)]
                if len(words) < 4:
                    counters["decode_fail"] += 1
                    continue
                debt_amt = dec_uint(words[0])
                coll_amt = dec_uint(words[1])
                liquidator = dec_addr(words[2])
                net = None
                g_usd = 0.0
                if got:
                    pc = price_usd(coll)
                    pd = price_usd(debt)
                    if pc is not None and pd is not None:
                        dc = token_decimals(chain, coll)
                        dd = token_decimals(chain, debt)
                        gross = coll_amt / (10 ** dc) * pc
                        cost = debt_amt / (10 ** dd) * pd
                        gu, gas_known = gas_usd(chain, receipt)
                        if not gas_known:
                            counters["gas_unknown"] += 1
                        net = gross - cost - gu
                        g_usd = gu
                        counters["priced"] += 1
                    else:
                        counters["unpriced"] += 1
                key = (chain, liquidator)
                s = sellers.get(key)
                if s is None:
                    s = {"chain": chain, "address": liquidator, "contract": pool,
                         "method": "LiquidationCall (Aave v3)",
                         "count": 0, "net": 0.0, "gas": [], "evidence": [], "factor": factor}
                    sellers[key] = s
                s["count"] += 1
                if net is not None:
                    s["net"] += net
                    s["gas"].append(g_usd)
                    est_net += net
                    if net > 0:
                        positive += 1
                if txh and txh not in s["evidence"] and len(s["evidence"]) < 3:
                    s["evidence"].append(txh)
                if got:
                    opp += 1
            elif topic0 == TOPIC_COMP_LIQ:
                counters["comp_liq"] += 1
                tx_from = (receipt or {}).get("from")
                if not tx_from and txh:
                    try:
                        tx = rpc(chain, "eth_getTransactionByHash", [txh])
                        tx_from = (tx or {}).get("from")
                    except Exception:  # noqa: BLE001
                        tx_from = None
                if not tx_from:
                    counters["decode_fail"] += 1
                    continue
                tx_from = tx_from.lower()
                key = (chain, tx_from)
                s = sellers.get(key)
                if s is None:
                    s = {"chain": chain, "address": tx_from, "contract": pool,
                         "method": "LiquidateBorrow (Compound v2)",
                         "count": 0, "net": 0.0, "gas": [], "evidence": [], "factor": factor}
                    sellers[key] = s
                s["count"] += 1
                counters["unpriced"] += 1
                if txh and txh not in s["evidence"] and len(s["evidence"]) < 3:
                    s["evidence"].append(txh)
                if got:
                    opp += 1

    earners = []
    for (chain, addr), s in sellers.items():
        cnt = s["count"]
        f = s.get("factor", 1.0)
        avg_gas = (sum(s["gas"]) / len(s["gas"])) if s["gas"] else 0.0
        earners.append({
            "chain": chain,
            "address": s["address"],
            "contract": s["contract"],
            "method": s["method"],
            "count_observed": cnt,
            "count_24h": int(round(cnt * f)),
            "extrapolated": True,
            "est_profit_usd_24h": round(s["net"] * f, 4),
            "gas_usd_avg": round(avg_gas, 6),
            "speed_race": "unknown",
            "evaluated": bool(s["gas"]),
            "evidence_tx": s["evidence"],
        })
    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]
    counters["earners"] = len(earners)
    return {
        "opportunities": opp,
        "est_net_usd": round(est_net, 6),
        "positive": positive,
        "errors": errors,
        "earners": earners,
        "counters": counters,
        "chains_ok": head_ok,
        "chains_tried": len(CHAINS),
        "window_blocks": WINDOW,
        "sec": round(time.time() - start, 2),
        "note": "新興チェーンの Aave v3 LiquidationCall / Compound v2 LiquidateBorrow を topic で検出し receipt と照合。head_fail/chunks_fail/events_zero/decode_fail/unpriced を分離。est_net は照合できた清算の (担保USD-債務USD-ガスUSD) の合計（外挿は混ぜない）。価格不明は unpriced に計上。送信・署名はしない。",
    }

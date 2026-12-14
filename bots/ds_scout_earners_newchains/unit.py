"""ds_scout_earners_newchains：まだ専用の稼ぎ手スカウトが無いチェーン（sonic・scroll・
gnosis・linea・fantom・unichain）で、Swap V2/V3 と Aave v3 互換の LiquidationCall の
ログ、およびそれらの取引の receipt を読み、同じ送信者が繰り返し利益を出しているものを探す。
自己完結。
"""
import json
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_earners_newchains"
CHAINS = ["sonic", "scroll", "gnosis", "linea", "fantom", "unichain"]

WRAPPED_NATIVE = {
    "sonic": "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38",
    "scroll": "0x5300000000000000000000000000000000000004",
    "gnosis": "0xe91d153e0b41518a2ce8dd3d7944fa863463a97d",
    "linea": "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f",
    "fantom": "0x21be370d5312f44cb42ce377bc9b8a0cef1a4c83",
    "unichain": "0x4200000000000000000000000000000000000006",
}
BLOCK_TIME = {"sonic": 1, "scroll": 3, "gnosis": 5, "linea": 2, "fantom": 1, "unichain": 1}

TOPIC_SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
TOPIC_SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TOPIC_LIQ_AAVE = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"
TOPIC_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

_LLAMA = {}
_DEC = {}


def rpc(chain, method, params):
    r = requests.post(
        f"{RELAY}/research/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=25,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def llama_price(chain, token):
    key = (chain, token.lower())
    if key in _LLAMA:
        return _LLAMA[key]
    try:
        r = requests.get(f"https://coins.llama.fi/prices/current/{chain}:{token}", timeout=10)
        coins = r.json().get("coins", {})
        for _, v in coins.items():
            if v.get("price"):
                _LLAMA[key] = float(v["price"])
                return _LLAMA[key]
    except Exception:
        pass
    _LLAMA[key] = None
    return None


def token_decimals(chain, token):
    key = (chain, token.lower())
    if key in _DEC:
        return _DEC[key]
    try:
        res = rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        dec = int(res, 16) if res and res != "0x" else None
    except Exception:
        dec = None
    _DEC[key] = dec
    return dec


def get_logs(chain, from_block, to_block, topic):
    try:
        return rpc(chain, "eth_getLogs", [{
            "fromBlock": hex(from_block),
            "toBlock": hex(to_block),
            "topics": [topic],
        }]) or []
    except Exception:
        return []


def eval_sender_tx(chain, th, sender, to):
    """1 取引について receipt の ERC20 純増×llama 価格−実測ガス（USD）を出す。"""
    try:
        rcpt = rpc(chain, "eth_getTransactionReceipt", [th]) or {}
        if not rcpt:
            return None
        gas_used = int(rcpt.get("gasUsed") or "0x0", 16)
        eff_gas = int(rcpt.get("effectiveGasPrice") or "0x0", 16)
        wnat = WRAPPED_NATIVE.get(chain)
        native_px = llama_price(chain, wnat) if wnat else None
        if native_px is None:
            return None
        gas_usd = gas_used * eff_gas / 1e18 * native_px
        net_tokens = 0.0
        for lg in (rcpt.get("logs") or []):
            tp = lg.get("topics") or []
            if len(tp) < 3:
                continue
            if str(tp[0]).lower() != TOPIC_TRANSFER:
                continue
            try:
                frm = "0x" + str(tp[1])[-40:].lower()
                to_ = "0x" + str(tp[2])[-40:].lower()
                amt = int(lg.get("data", "0x0"), 16)
            except Exception:
                continue
            tok = (lg.get("address") or "").lower()
            dec = token_decimals(chain, tok)
            pr = llama_price(chain, tok)
            if dec is None or pr is None:
                return None  # 価格欠落は純益にしない
            val = amt / (10 ** dec) * pr
            if frm == sender:
                net_tokens -= val
            if to_ == sender:
                net_tokens += val
        return {"net_usd": net_tokens - gas_usd, "gas_usd": gas_usd}
    except Exception:
        return None


def scan_chain(chain, t0, budget):
    head = int(rpc(chain, "eth_blockNumber", []), 16)
    span = 40
    from_block = max(0, head - span)
    tx_set = set()
    for topic in (TOPIC_SWAP_V2, TOPIC_SWAP_V3, TOPIC_LIQ_AAVE):
        if time.time() - t0 > budget - 8:
            break
        for lg in get_logs(chain, from_block, head, topic):
            th = lg.get("transactionHash")
            if th:
                tx_set.add(th)
    tx_info = {}
    for th in list(tx_set)[:30]:
        if time.time() - t0 > budget - 6:
            break
        try:
            tx = rpc(chain, "eth_getTransactionByHash", [th]) or {}
            frm = (tx.get("from") or "").lower()
            to = (tx.get("to") or "").lower()
            if frm:
                tx_info[th] = {"from": frm, "to": to}
        except Exception:
            continue
    senders = {}
    for th, info in tx_info.items():
        senders.setdefault(info["from"], []).append((th, info["to"]))
    ordered = sorted(senders.items(), key=lambda kv: -len(kv[1]))
    span_blocks = max(1, head - from_block)
    bt = BLOCK_TIME.get(chain, 2)
    factor = min(60, max(1, int(86400 // bt // max(1, span_blocks))))
    earners = []
    for sender, txs in ordered[:15]:
        if time.time() - t0 > budget - 3:
            break
        if len(txs) < 2:
            continue
        agg = {"count": 0, "net": 0.0, "gas": 0.0, "contracts": {}, "evidence": []}
        for th, to in txs[:3]:
            r = eval_sender_tx(chain, th, sender, to)
            if not r:
                continue
            agg["count"] += 1
            agg["net"] += r["net_usd"]
            agg["gas"] += r["gas_usd"]
            agg["contracts"][to] = agg["contracts"].get(to, 0) + 1
            if len(agg["evidence"]) < 2:
                agg["evidence"].append(th)
        if agg["count"] < 2 or agg["net"] <= 0.05:
            continue
        top_c = ""
        if agg["contracts"]:
            top_c = max(agg["contracts"].items(), key=lambda kv: kv[1])[0]
        earners.append({
            "chain": chain,
            "address": sender,
            "contract": top_c,
            "method": "repeat profitable sender (Swap V2/V3 / LiquidationCall)",
            "count_24h": agg["count"] * factor,
            "est_profit_usd_24h": round(agg["net"] * factor, 6),
            "gas_usd_avg": round(agg["gas"] / max(1, agg["count"]), 6),
            "speed_race": "unknown",
            "evidence_tx": agg["evidence"],
        })
    return sorted(earners, key=lambda x: -x["est_profit_usd_24h"])[:5], len(tx_info)


def step(state):
    t0 = time.time()
    errors = 0
    earners = []
    sampled = 0
    budget_total = 55
    for i, chain in enumerate(CHAINS):
        remain = budget_total - (time.time() - t0)
        if remain < 5:
            errors += 1
            continue
        per_chain = max(5, int(remain / (len(CHAINS) - i)))
        try:
            e, sampled_n = scan_chain(chain, t0, min(per_chain, int(remain)))
            earners.extend(e)
            sampled += sampled_n
        except Exception:
            errors += 1
    earners = sorted(earners, key=lambda x: -x["est_profit_usd_24h"])[:10]
    return {
        "opportunities": sampled,
        "est_net_usd": 0.0,
        "positive": sum(1 for e in earners if e["est_profit_usd_24h"] > 0),
        "errors": errors,
        "chains_scanned": len(CHAINS) - errors,
        "earners": earners,
        "chains": CHAINS,
        "note": ("機会＝送信者を特定できた取引の数。earners は同一送信者が窓内で 2 回以上かつ純益 > 0.05 ドル。"
                 "count_24h・est_profit_usd_24h は窓実測 × factor（上限 60 倍）の下限見積もり。"
                 "価格・小数桁・実測ガスが欠けた取引は純益にしない。"),
    }

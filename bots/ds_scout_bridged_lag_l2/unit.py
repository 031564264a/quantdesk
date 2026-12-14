"""ds_scout_bridged_lag_l2（scout）：ブリッジ着金直後の安定通貨の価格ずれを測る。

2026-12-14 22:30 の判定役の指示（DeepSeek への指示 1）で作り直した。
- ゼロアドレスからの Transfer だけではブリッジ由来としない。送信先（to）が公知の L2 ブリッジのときだけ確定。
- チェーン ID・トークンのアドレスと decimals（オンチェーン）・価格の基準通貨・プールの向き（対象が baseToken）を照合。
- ペッグから 20% 超の価格は異常として隔離し、利益に数えない。
- 試運転でプラスだった Base の 2 取引を、同じ receipt で再計算して recheck に出す。
読み取りのみ・自己完結。
"""
import time

import requests

INTERVAL_SEC = 600
ENABLED = True
RELAY = "http://127.0.0.1:8545"
LANE = "research"
CALLER = "ds_scout_bridged_lag_l2"

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO = "0x" + "0" * 64

CHAINS = ["arbitrum", "base", "optimism"]
CHAIN_ID = {"arbitrum": 42161, "base": 8453, "optimism": 10}
NATIVE = {
    "arbitrum": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
    "base": "0x4200000000000000000000000000000000000006",
    "optimism": "0x4200000000000000000000000000000000000006",
}
BRIDGES = {
    "arbitrum": {
        "0x09e9222e96e7b4ae2a407b98d48e046088f6c05e": "L2ERC20Gateway",
        "0x5288c571fd7ad117bea99bf60fe0841dc4e1a6a7": "L2GatewayRouter",
    },
    "base": {"0x4200000000000000000000000000000000000010": "L2StandardBridge"},
    "optimism": {"0x4200000000000000000000000000000000000010": "L2StandardBridge"},
}
TOKENS = {
    "arbitrum": {
        "0xaf88d065e77c8cc2239327c5edb3a432268e5831": ("USDC", 6, 1.0),
        "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8": ("USDC.e", 6, 1.0),
    },
    "base": {"0x833589fcd6edb6e08f4c7c32d4f71b54bda02913": ("USDC", 6, 1.0)},
    "optimism": {
        "0x0b2c639c533813f4aa9d7837caf62653d097ff85": ("USDC", 6, 1.0),
        "0x7f5c764cbc14f9669b88837ca1490cca17c31607": ("USDC.e", 6, 1.0),
    },
}
RECOMPUTE = {
    "base": [
        "0x1d7fe2c25a466112cf1f218a9321c66d4359dcd07e40616037343bbb3f79774a",
        "0xcdeaf84b2e2b58e5d5434f9e7476d0ae12b6c3a397de9aa9afd1d3f059e828cf",
    ]
}

WINDOW = 40
CHUNK = 10
ABNORMAL = 0.20
MIN_LIQ = 5000.0


class RpcError(Exception):
    def __init__(self, msg, code=None):
        super().__init__(msg)
        self.msg = str(msg)
        self.code = code


def rpc(chain, method, params, timeout=15):
    r = requests.post(
        f"{RELAY}/{LANE}/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        e = j["error"] or {}
        raise RpcError(e.get("message", "err"), e.get("code"))
    return j.get("result")


def classify(msg):
    m = (msg or "").lower()
    if "api key" in m or "apikey" in m or "api-key" in m:
        return "api_key"
    if "not supported" in m or "unsupported" in m or "method not found" in m or "does not exist" in m:
        return "unsupported"
    if "range" in m or "too many" in m or "limit" in m or "exceed" in m:
        return "range"
    return "other"


def get_logs(chain, addrs, frm, to, stats):
    try:
        return rpc(
            chain,
            "eth_getLogs",
            [{"fromBlock": hex(frm), "toBlock": hex(to), "address": addrs, "topics": [TRANSFER, ZERO]}],
        ) or []
    except RpcError as e:
        stats["errors_detail"].append(f"{chain}:eth_getLogs:{frm}-{to}:{classify(e.msg)}")
        if classify(e.msg) != "range":
            raise
    out = []
    for b in range(frm, to + 1):
        try:
            out.extend(
                rpc(chain, "eth_getLogs", [{"fromBlock": hex(b), "toBlock": hex(b),
                                             "address": addrs, "topics": [TRANSFER, ZERO]}]) or []
            )
        except RpcError as e:
            stats["errors_detail"].append(f"{chain}:eth_getLogs:{b}:{classify(e.msg)}")
            break
    return out


def dex_price(cid, token, stats, tag, cache=None):
    key = (str(cid), token.lower())
    if cache is not None and key in cache:
        return cache[key]
    val = None
    try:
        r = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{token}", timeout=15)
        j = r.json()
        best = None
        for p in (j.get("pairs") or []):
            if str(p.get("chainId")) != str(cid):
                continue
            if ((p.get("baseToken") or {}).get("address") or "").lower() != token.lower():
                continue
            liq = float((p.get("liquidity") or {}).get("usd") or 0)
            if liq < MIN_LIQ:
                continue
            px = float(p.get("priceUsd") or 0)
            if px <= 0:
                continue
            if best is None or liq > best[1]:
                best = (px, liq)
        if best is not None:
            val = best[0]
    except Exception:
        val = None
    if val is None:
        stats["errors_detail"].append(f"dexscreener:{tag}:no_pair")
    if cache is not None:
        cache[key] = val
    return val


def step(state):
    t0 = time.time()
    stats = {
        "errors_detail": [],
        "chains_ok": 0,
        "dropped_chains": {},
        "blocks_scanned": 0,
        "mints_seen": 0,
        "bridge_confirmed": 0,
        "unknown_mint": 0,
        "decimals_mismatch": 0,
        "price_missing": 0,
        "gas_unpriced": 0,
        "isolated_abnormal": 0,
        "diagnostics": {"isolated": [], "unknown_mints": []},
        "opportunities": 0,
        "est_net_usd": 0.0,
        "positive": 0,
        "earners": [],
        "earners_count": 0,
        "recheck": [],
        "receipts_read": 0,
        "native_usd": {},
    }
    agg = {}
    dec_cache = {}
    px_cache = {}
    eth_usd = None
    for chain in CHAINS:
        cid = CHAIN_ID[chain]
        try:
            got = int(rpc(chain, "eth_chainId", []), 16)
            if got != cid:
                stats["dropped_chains"][chain] = f"chain_id_mismatch:{got}"
                continue
            head = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception as e:
            msg = e.msg if isinstance(e, RpcError) else str(e)
            stats["dropped_chains"][chain] = f"head:{classify(msg)}"
            continue
        stats["chains_ok"] += 1
        native_px = dex_price(cid, NATIVE[chain], stats, f"{chain}:native", px_cache)
        stats["native_usd"][chain] = native_px
        if native_px is not None and eth_usd is None:
            eth_usd = native_px
        tokens = TOKENS[chain]
        addrs = list(tokens.keys())
        start = max(0, head - WINDOW + 1)
        logs, ok_any = [], False
        frm = start
        while frm <= head:
            to = min(head, frm + CHUNK - 1)
            try:
                logs.extend(get_logs(chain, addrs, frm, to, stats))
                ok_any = True
            except RpcError as e:
                stats["dropped_chains"][chain] = f"logs:{classify(e.msg)}"
                break
            frm = to + 1
        if not ok_any:
            continue
        stats["blocks_scanned"] += head - start + 1
        for lg in logs:
            try:
                tok = (lg.get("address") or "").lower()
                if tok not in tokens:
                    continue
                sym, dec_exp, peg = tokens[tok]
                amount = int(lg.get("data") or "0x0", 16)
                if amount <= 0:
                    continue
                stats["mints_seen"] += 1
                txh = lg.get("transactionHash")
                if not txh:
                    continue
                if tok not in dec_cache:
                    try:
                        res = rpc(chain, "eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"])
                        dec_cache[tok] = int(res, 16) if res and res != "0x" else None
                    except RpcError:
                        dec_cache[tok] = None
                od = dec_cache.get(tok)
                if od is not None and od != dec_exp:
                    stats["decimals_mismatch"] += 1
                    continue
                try:
                    tx = rpc(chain, "eth_getTransactionByHash", [txh]) or {}
                except RpcError as e:
                    stats["errors_detail"].append(f"{chain}:tx:{classify(e.msg)}")
                    continue
                to_addr = (tx.get("to") or "").lower()
                sender = (tx.get("from") or "").lower()
                bridge = BRIDGES[chain].get(to_addr)
                if not bridge:
                    stats["unknown_mint"] += 1
                    if len(stats["diagnostics"]["unknown_mints"]) < 8:
                        stats["diagnostics"]["unknown_mints"].append(
                            {"chain": chain, "tx": txh, "to": to_addr, "sender": sender}
                        )
                    continue
                stats["bridge_confirmed"] += 1
                try:
                    rc = rpc(chain, "eth_getTransactionReceipt", [txh]) or {}
                    stats["receipts_read"] += 1
                except RpcError as e:
                    stats["errors_detail"].append(f"{chain}:receipt:{classify(e.msg)}")
                    continue
                eff = rc.get("effectiveGasPrice")
                if eff is None:
                    continue
                gas_native = int(rc.get("gasUsed", "0x0"), 16) * int(eff, 16) / 1e18
                if native_px is None:
                    stats["gas_unpriced"] += 1
                    continue
                gas_usd = gas_native * native_px
                px = dex_price(cid, tok, stats, f"{chain}:{sym}", px_cache)
                if px is None:
                    stats["price_missing"] += 1
                    continue
                if abs(px - peg) / peg > ABNORMAL:
                    stats["isolated_abnormal"] += 1
                    if len(stats["diagnostics"]["isolated"]) < 8:
                        stats["diagnostics"]["isolated"].append(
                            {"chain": chain, "tx": txh, "token": sym, "price_usd": round(px, 6)}
                        )
                    continue
                qty = amount / (10 ** dec_exp)
                gross = qty * max(0.0, peg - px)
                if gross <= 0:
                    continue
                net = gross - gas_usd
                stats["opportunities"] += 1
                stats["est_net_usd"] += net
                if net > 0:
                    stats["positive"] += 1
                    k = (chain, sender, to_addr)
                    a = agg.get(k)
                    if a is None:
                        a = {
                            "count": 0,
                            "net": 0.0,
                            "gas": [],
                            "txs": [],
                            "method": f"{sym} bridge mint via {bridge} → DEX price {px:.4f}（peg {peg}）",
                        }
                        agg[k] = a
                    a["count"] += 1
                    a["net"] += net
                    a["gas"].append(gas_usd)
                    if len(a["txs"]) < 5:
                        a["txs"].append(txh)
            except Exception as e:
                stats["errors_detail"].append(f"{chain}:log:{type(e).__name__}")
                continue
    for chain, txs in RECOMPUTE.items():
        cid = CHAIN_ID[chain]
        native_px = stats["native_usd"].get(chain)
        for txh in txs:
            rec = {"chain": chain, "tx": txh, "to": None, "bridge": None, "net_usd": None, "mints": []}
            try:
                tx = rpc(chain, "eth_getTransactionByHash", [txh]) or {}
                rc = rpc(chain, "eth_getTransactionReceipt", [txh]) or {}
            except Exception as e:
                rec["error"] = classify(e.msg if isinstance(e, RpcError) else str(e))
                stats["recheck"].append(rec)
                continue
            to_addr = (tx.get("to") or "").lower()
            rec["to"] = to_addr
            rec["bridge"] = BRIDGES[chain].get(to_addr)
            rec["from"] = (tx.get("from") or "").lower()
            gross = 0.0
            for lg in (rc.get("logs") or []):
                try:
                    if (lg.get("address") or "").lower() not in TOKENS[chain]:
                        continue
                    tps = lg.get("topics") or []
                    if len(tps) < 2 or tps[0].lower() != TRANSFER or tps[1].lower() != ZERO:
                        continue
                    tok = lg["address"].lower()
                    sym, dec_exp, peg = TOKENS[chain][tok]
                    amount = int(lg.get("data") or "0x0", 16)
                    px = dex_price(cid, tok, stats, f"{chain}:recheck:{sym}", px_cache)
                    qty = amount / (10 ** dec_exp)
                    g = qty * max(0.0, peg - px) if px is not None else 0.0
                    gross += g
                    rec["mints"].append(
                        {
                            "token": sym,
                            "qty": round(qty, 4),
                            "price_usd": None if px is None else round(px, 6),
                            "gross_usd": round(g, 4),
                        }
                    )
                except Exception:
                    continue
            eff = rc.get("effectiveGasPrice")
            gas_usd = 0.0
            if eff is not None and native_px is not None:
                gas_usd = int(rc.get("gasUsed", "0x0"), 16) * int(eff, 16) / 1e18 * native_px
            rec["gas_usd"] = round(gas_usd, 6)
            rec["net_usd"] = round(gross - gas_usd, 4)
            stats["recheck"].append(rec)
    earners = []
    for (chain, sender, contract), a in sorted(agg.items(), key=lambda kv: -kv[1]["net"])[:10]:
        gas_avg = sum(a["gas"]) / len(a["gas"]) if a["gas"] else 0.0
        earners.append(
            {
                "chain": chain,
                "address": sender,
                "contract": contract,
                "method": a["method"],
                "count_24h": a["count"],
                "est_profit_usd_24h": round(a["net"], 4),
                "gas_usd_avg": round(gas_avg, 6),
                "speed_race": "unknown",
                "evidence_tx": a["txs"],
            }
        )
    stats["earners"] = earners
    stats["earners_count"] = len(earners)
    stats["candidates"] = stats["opportunities"]
    stats["unpriced"] = stats["price_missing"] + stats["gas_unpriced"]
    stats["eth_usd"] = eth_usd
    stats["est_net_usd"] = round(stats["est_net_usd"], 4)
    stats["errors"] = len(stats["errors_detail"])
    stats["sec"] = round(time.time() - t0, 2)
    return stats

"""ds_scout_blockwalk_blocked（scout）：getLogs が使えないチェーンを block-walk（block 内 tx の receipt）で読み、
同じ送信者・同じ呼び出し先・同じ関数セレクタで繰り返し両側の ERC-20 収支プラスを出している相手を探す。
判定役の指示（取得不能チェーンの読み取り改善）に沿う。自己完結。署名・送金・割り込みはしない。"""
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
NAME = "ds_scout_blockwalk_blocked"
HDR = {"Content-Type": "application/json", "X-QD-Caller": NAME}
CHAINS = ["unichain", "soneium", "blast", "berachain", "ink"]
CHAIN_ID = {"unichain": "130", "soneium": "1868", "blast": "81457", "berachain": "80094", "ink": "57073"}
WETH = {
    "unichain": "0x4200000000000000000000000000000000000006",
    "soneium": "0x4200000000000000000000000000000000000006",
    "ink": "0x4200000000000000000000000000000000000006",
    "blast": "0x4300000000000000000000000000000000000004",
    "berachain": "0x6969696969696969696969696969696969696969",
}
KNOWN_DEC = {
    "0x4200000000000000000000000000000000000006": 18,
    "0x4300000000000000000000000000000000000004": 18,
    "0x6969696969696969696969696969696969696969": 18,
}
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def rpc(chain, method, params, timeout=25):
    r = requests.post(f"{RELAY}/research/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=HDR, timeout=timeout)
    j = r.json()
    if "result" not in j:
        raise RuntimeError(str(j.get("error"))[:120])
    return j["result"]


def get_decimals(chain, token, cache):
    if token in cache:
        return cache[token]
    v = KNOWN_DEC.get(token)
    if v is not None:
        cache[token] = v
        return v
    try:
        res = rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=10)
        d = int(res, 16)
        if 0 <= d <= 36:
            cache[token] = d
            return d
    except Exception:
        pass
    cache[token] = None
    return None


def get_prices(chain, tokens):
    cid = CHAIN_ID.get(chain)
    if not cid:
        return {}
    out = {}
    toks = list(dict.fromkeys([t.lower() for t in tokens if t]))
    for i in range(0, len(toks), 25):
        batch = toks[i:i + 25]
        url = "https://api.dexscreener.com/latest/dex/tokens/" + ",".join(batch)
        try:
            j = requests.get(url, timeout=20).json()
        except Exception:
            continue
        pairs = j.get("pairs") or []
        best = {}
        for p in pairs:
            try:
                if str(p.get("chainId")) != cid:
                    continue
                liq = float((p.get("liquidity") or {}).get("usd") or 0)
                base = ((p.get("baseToken") or {}).get("address") or "").lower()
                quote = ((p.get("quoteToken") or {}).get("address") or "").lower()
                price = float(p.get("priceUsd") or 0)
                pnat = float(p.get("priceNative") or 0)
            except Exception:
                continue
            if price <= 0:
                continue
            if base in batch:
                if base not in best or liq > best[base][1]:
                    best[base] = (price, liq)
            if quote in batch and pnat > 0:
                v = price / pnat
                if quote not in best or liq > best[quote][1]:
                    best[quote] = (v, liq)
        for t, (v, _) in best.items():
            out[t] = v
    return out


def step(state):
    now = int(time.time())
    errors = 0
    last_block = state.setdefault("last_block", {})
    dec_cache = state.setdefault("dec", {})
    if not isinstance(dec_cache, dict):
        dec_cache = {}
        state["dec"] = dec_cache
    if len(dec_cache) > 3000:
        dec_cache.clear()
    agg = state.setdefault("agg", {})
    for k in list(agg.keys()):
        try:
            if now - float(agg[k][4]) > 86400 * 1.5:
                del agg[k]
        except Exception:
            del agg[k]
    scanned, txs_seen, unpriced, both = {}, 0, 0, 0
    for chain in CHAINS:
        try:
            bn = int(rpc(chain, "eth_blockNumber", []), 16) - 1
            if bn <= 0 or last_block.get(chain) == bn:
                scanned[chain] = 0
                continue
            native_px = get_prices(chain, [WETH[chain]]).get(WETH[chain].lower())
            if native_px is None:
                scanned[chain] = 0
                errors += 1
                last_block[chain] = bn
                continue
            blk = rpc(chain, "eth_getBlockByNumber", [hex(bn), True])
            if not blk:
                scanned[chain] = 0
                continue
            txs = blk.get("transactions") or []
            rows, need = [], set()
            for tx in txs:
                inp = tx.get("input") or "0x"
                val = int(tx.get("value") or "0x0", 16)
                if inp == "0x" and val == 0:
                    continue
                if not tx.get("to"):
                    continue
                txs_seen += 1
                try:
                    rec = rpc(chain, "eth_getTransactionReceipt", [tx["hash"]])
                except Exception:
                    errors += 1
                    continue
                if not rec:
                    continue
                sender = (tx.get("from") or "").lower()
                to = (tx.get("to") or "").lower()
                bal = {}
                for lg in (rec.get("logs") or []):
                    topics = lg.get("topics") or []
                    if len(topics) < 3 or (topics[0] or "").lower() != TRANSFER:
                        continue
                    frm = "0x" + topics[1][-40:].lower()
                    to_ = "0x" + topics[2][-40:].lower()
                    try:
                        amt = int(lg.get("data") or "0x0", 16)
                    except Exception:
                        continue
                    tok = (lg.get("address") or "").lower()
                    if frm == sender:
                        bal[tok] = bal.get(tok, 0) - amt
                    if to_ == sender:
                        bal[tok] = bal.get(tok, 0) + amt
                if not bal:
                    continue
                pos = {t: a for t, a in bal.items() if a > 0}
                neg = {t: a for t, a in bal.items() if a < 0}
                if not pos or not neg:
                    continue
                both += 1
                rows.append((tx, rec, sender, to, pos, neg))
                need.update(pos.keys())
                need.update(neg.keys())
            prices = get_prices(chain, list(need)) if need else {}
            for (tx, rec, sender, to, pos, neg) in rows:
                net_usd, ok = 0.0, True
                for tok, amt in list(pos.items()) + list(neg.items()):
                    d = get_decimals(chain, tok, dec_cache)
                    px = prices.get(tok)
                    if d is None or px is None:
                        ok = False
                        break
                    net_usd += amt / (10 ** d) * px
                if not ok:
                    unpriced += 1
                    continue
                try:
                    gas_used = int(rec.get("gasUsed") or "0x0", 16)
                    gas_price = int(rec.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
                except Exception:
                    gas_used, gas_price = 0, 0
                gas_usd = gas_used * gas_price / 1e18 * native_px
                profit = net_usd - gas_usd
                sel = (tx.get("input") or "0x")[:10]
                key = "|".join([chain, sender, to, sel])
                a = agg.get(key)
                if a is None:
                    a = [0, 0.0, 0.0, [], now]
                    agg[key] = a
                a[0] += 1
                a[1] += profit
                a[2] += gas_usd
                a[4] = now
                if len(a[3]) < 2:
                    a[3].append(tx["hash"])
            last_block[chain] = bn
            scanned[chain] = len(txs)
        except Exception:
            errors += 1
            scanned[chain] = 0
            continue
    earners, opp, est_sum, positive = [], 0, 0.0, 0
    for key, a in agg.items():
        try:
            cnt, net, gas, ev = int(a[0]), float(a[1]), float(a[2]), list(a[3])
        except Exception:
            continue
        if cnt < 2 or net <= 0 or net / cnt < 0.05:
            continue
        parts = key.split("|")
        if len(parts) < 4:
            continue
        chain, sender, to, sel = parts[0], parts[1], parts[2], parts[3]
        opp += 1
        est_sum += net
        positive += 1
        earners.append({
            "chain": chain,
            "address": sender,
            "contract": to,
            "method": "block-walk 両側 ERC-20 収支（同一 sender・to・selector、実測ガス控除、1件0.05ドル以上・2回以上）",
            "count_24h": cnt,
            "est_profit_usd_24h": round(net, 4),
            "gas_usd_avg": round(gas / cnt, 6),
            "speed_race": "unknown",
            "evidence_tx": ev,
        })
    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]
    return {
        "opportunities": opp,
        "est_net_usd": round(est_sum, 4),
        "positive": positive,
        "errors": errors,
        "earners": earners,
        "earners_count": len(earners),
        "chains_ok": sum(1 for v in scanned.values() if v),
        "txs_seen": txs_seen,
        "both_sided": both,
        "unpriced": unpriced,
    }

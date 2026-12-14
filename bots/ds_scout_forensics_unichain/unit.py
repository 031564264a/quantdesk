"""ds_scout_forensics_unichain（scout）：Unichain の DEX スワップ tx を receipt で精算し、
繰り返し利益を出している送信者・呼び出し先を探す（research レーン）。

判定役（2026-12-15 08:20）の指示「unichain-0x2ab62fc2（plausible・150 件・+16.65 ドル）の手口を、
根拠ノート・関数を書いて測る」に対応。u_earner_follow の記録では selector 0x44852024・0x3df04d71、
トークン 0x078d78…（USDC）・0x15d0e0…。直近ブロックの tx を取り、receipt の Transfer ログから
送信者・呼び出し先のトークン正味増減を DefiLlama の実価格で換算し、送付ネイティブと実測ガスを引く。
自己完結。署名・送金・割り込みはしない。中継は research レーンだけ。
"""
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_forensics_unichain"
CHAIN = "unichain"

WINDOW = 40          # 読むブロック数（約 40 秒ぶん）
MAX_TXS = 200        # receipt を取る tx の上限
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

WETH = "0x4200000000000000000000000000000000000006"
USDC = "0x078d782b760474a361dda0af3839290b0ef57ad6"
KNOWN_DECIMALS = {USDC: 6, WETH: 18}
KNOWN_PRICE = {USDC: 1.0}

# 稼ぎ手として数えないアドレス（DEX のプール管理・ゼロ）
SKIP = {
    "0x0000000000000000000000000000000000000000",
    "0x1f98400000000000000000000000000000000004",  # Uniswap v4 PoolManager
}

_RPC_ID = [0]


def _hexint(x):
    try:
        if isinstance(x, str):
            return int(x, 16) if x not in ("", "0x") else 0
        return int(x or 0)
    except Exception:
        return 0


def rpc(method, params):
    _RPC_ID[0] += 1
    r = requests.post(
        f"{RELAY}/research/{CHAIN}",
        json={"jsonrpc": "2.0", "id": _RPC_ID[0], "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=20,
    )
    j = r.json()
    if "result" not in j or j["result"] is None:
        raise RuntimeError(str(j.get("error"))[:140])
    return j["result"]


def _native_fallback():
    """DefiLlama に unichain の価格が無いときの WETH 実価格（GeckoTerminal）。"""
    try:
        r = requests.get(
            f"https://api.geckoterminal.com/api/v2/simple/networks/unichain/token_price/{WETH}",
            timeout=15,
        )
        tp = ((r.json() or {}).get("data") or {}).get("attributes", {}).get("token_prices") or {}
        for k, v in tp.items():
            if k.lower() == WETH:
                return float(v)
    except Exception:
        return 0.0
    return 0.0


def fetch_prices(tokens, state):
    """トークン→USD とネイティブ（ETH）USD。state に 10 分キャッシュ。"""
    now = time.time()
    cache = state.setdefault("price_cache", {})
    px = dict(cache.get("px") or {})
    ts = float(cache.get("ts") or 0)
    missing = [t for t in tokens if t not in px]
    if (now - ts > 600) or (missing and now - ts > 60):
        ids = ["coingecko:ethereum"] + [f"unichain:{t}" for t in sorted(set(tokens) | set(px))]
        try:
            r = requests.get("https://coins.llama.fi/prices/current/" + ",".join(ids), timeout=20)
            coins = (r.json() or {}).get("coins") or {}
            for k, v in coins.items():
                try:
                    p = float((v or {}).get("price") or 0)
                except Exception:
                    p = 0.0
                if k.startswith("unichain:") and p > 0:
                    px[k.split(":", 1)[1]] = p
            try:
                nat = float((coins.get("coingecko:ethereum") or {}).get("price") or 0)
            except Exception:
                nat = 0.0
            if nat > 0:
                cache["native"] = nat
            cache["px"] = px
            cache["ts"] = now
        except Exception:
            cache["px"] = px
    if float(cache.get("native") or 0) <= 0:
        nf = _native_fallback()
        if nf > 0:
            cache["native"] = nf
    out = dict(px)
    for t, p in KNOWN_PRICE.items():
        if float(out.get(t) or 0) <= 0:
            out[t] = p
    return out, float(cache.get("native") or 0)


def step(state):
    t0 = time.time()
    out = {
        "chain": CHAIN, "errors": 0, "earners": [], "opportunities": 0, "est_net_usd": 0.0,
        "positive": 0, "blocks_scanned": 0, "scanned_txs": 0, "sampled_txs": 0,
        "priced_txs": 0, "tokens_seen": 0, "tokens_priced": 0, "window_blocks": 0,
    }
    try:
        latest = _hexint(rpc("eth_blockNumber", []))
    except Exception as e:
        out["errors"] = 1
        out["reason"] = str(e)[:160]
        return out
    out["latest_block"] = latest

    blocks = []
    for n in range(max(0, latest - WINDOW + 1), latest + 1):
        if time.time() - t0 > 25:
            break
        try:
            b = rpc("eth_getBlockByNumber", [hex(n), True])
        except Exception:
            out["errors"] += 1
            continue
        if b:
            blocks.append(b)
    if not blocks:
        out["reason"] = "no_blocks"
        return out

    out["blocks_scanned"] = len(blocks)
    out["window_blocks"] = len(blocks)
    bn0, bn1 = _hexint(blocks[0].get("number")), _hexint(blocks[-1].get("number"))
    ts0, ts1 = _hexint(blocks[0].get("timestamp")), _hexint(blocks[-1].get("timestamp"))
    avg_bs = (ts1 - ts0) / (bn1 - bn0) if bn1 > bn0 and ts1 > ts0 else 1.0
    avg_bs = min(20.0, max(0.1, avg_bs))
    out["avg_block_sec"] = round(avg_bs, 3)
    window_sec = max(1.0, out["window_blocks"] * avg_bs)

    cand = []
    for b in blocks:
        for tx in b.get("transactions") or []:
            if not isinstance(tx, dict):
                continue
            if not tx.get("to"):
                continue
            if (tx.get("input") or "0x") in ("0x", ""):
                continue
            cand.append(tx)
    out["scanned_txs"] = len(cand)
    ratio = 1.0
    if len(cand) > MAX_TXS:
        k = (len(cand) + MAX_TXS - 1) // MAX_TXS
        sample = cand[::k]
        ratio = len(cand) / max(1, len(sample))
    else:
        sample = cand
    out["sampled_txs"] = len(sample)
    out["sampling_ratio"] = round(ratio, 2)
    scale = ratio * 86400.0 / window_sec
    out["scale_to_24h"] = round(scale, 1)

    tx_rows = []
    tokens = set()
    for tx in sample:
        if time.time() - t0 > 45:
            break
        try:
            rc = rpc("eth_getTransactionReceipt", [tx["hash"]])
        except Exception:
            out["errors"] += 1
            continue
        if not rc or _hexint(rc.get("status") or "0x0") == 0:
            continue
        transfers = []
        for log in rc.get("logs") or []:
            tp = log.get("topics") or []
            if len(tp) >= 3 and (tp[0] or "").lower() == TRANSFER:
                val = _hexint(log.get("data") or "0x0")
                if val <= 0:
                    continue
                tok = (log.get("address") or "").lower()
                frm = "0x" + tp[1][-40:].lower()
                to = "0x" + tp[2][-40:].lower()
                if frm == to:
                    continue
                transfers.append((tok, frm, to, val))
                tokens.add(tok)
        if transfers:
            tx_rows.append((tx, rc, transfers))
    out["tokens_seen"] = len(tokens)

    px, native = fetch_prices(tokens, state)
    out["native_price_usd"] = round(native, 2) if native > 0 else None
    if native <= 0:
        out["reason"] = "native_price_unavailable"
        return out

    dec_cache = state.setdefault("decimals", {})
    new_calls = 0
    for tok in sorted(tokens):
        if tok in KNOWN_DECIMALS:
            dec_cache[tok] = KNOWN_DECIMALS[tok]
            continue
        if tok in dec_cache or float(px.get(tok) or 0) <= 0:
            continue
        if new_calls >= 25 or time.time() - t0 > 52:
            continue
        new_calls += 1
        try:
            res = rpc("eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"])
            d = _hexint(res)
            if 0 < d <= 36:
                dec_cache[tok] = d
        except Exception:
            out["errors"] += 1
    out["tokens_priced"] = sum(
        1 for t in tokens if t in dec_cache and float(px.get(t) or 0) > 0
    )

    agg = {}
    priced_txs = 0
    for tx, rc, transfers in tx_rows:
        frm_tx = (tx.get("from") or "").lower()
        to_tx = (tx.get("to") or "").lower()
        sel = (tx.get("input") or "0x")[:10]
        gas_wei = _hexint(rc.get("gasUsed")) * _hexint(
            rc.get("effectiveGasPrice") or tx.get("gasPrice")
        )
        gas_wei += _hexint(rc.get("l1Fee"))
        gas_usd = gas_wei / 1e18 * native
        val_usd = _hexint(tx.get("value")) / 1e18 * native

        deltas = {}
        for tok, f, t, v in transfers:
            if f in (frm_tx, to_tx):
                deltas[(f, tok)] = deltas.get((f, tok), 0) - v
            if t in (frm_tx, to_tx):
                deltas[(t, tok)] = deltas.get((t, tok), 0) + v

        any_priced = False
        for addr, role in ((frm_tx, "sender"), (to_tx, "to")):
            if not addr or addr in SKIP or addr in tokens:
                continue
            net = 0.0
            priced = False
            for (a, tok), dv in deltas.items():
                if a != addr:
                    continue
                p = float(px.get(tok) or 0)
                dec = dec_cache.get(tok)
                if p <= 0 or dec is None:
                    continue
                net += dv / (10 ** dec) * p
                priced = True
            if not priced:
                continue
            any_priced = True
            if role == "sender":
                net -= val_usd + gas_usd
            else:
                net += val_usd
            key = (addr, role)
            g = agg.setdefault(key, {
                "count": 0, "pos": 0, "profit": 0.0, "gas_sum": 0.0,
                "txs": [], "selectors": {}, "contracts": {},
            })
            g["count"] += 1
            g["profit"] += net
            g["gas_sum"] += gas_usd
            if net > 0:
                g["pos"] += 1
                if len(g["txs"]) < 5:
                    g["txs"].append(tx["hash"])
            g["selectors"][sel] = g["selectors"].get(sel, 0) + 1
            g["contracts"][to_tx] = g["contracts"].get(to_tx, 0) + 1
        if any_priced:
            priced_txs += 1
    out["priced_txs"] = priced_txs

    earners = []
    for (addr, role), g in agg.items():
        if g["count"] < 2 or g["pos"] < 1 or g["profit"] <= 0:
            continue
        sel_top = max(g["selectors"].items(), key=lambda kv: kv[1])[0] if g["selectors"] else "0x"
        to_top = max(g["contracts"].items(), key=lambda kv: kv[1])[0] if g["contracts"] else ""
        role_jp = "送信者" if role == "sender" else "呼び出し先"
        method = (
            f"Swap tx の{role_jp}トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。"
            f"selector {sel_top} → 呼び出し先 {to_top}。実測 {g['count']} 件・窓 {out['window_blocks']} ブロック"
            f"（約 {window_sec / 60.0:.1f} 分）の標本"
        )
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": to_top,
            "method": method,
            "count_24h": int(round(g["count"] * scale)),
            "est_profit_usd_24h": round(g["profit"] * scale, 4),
            "gas_usd_avg": round(g["gas_sum"] / g["count"], 6),
            "speed_race": "unknown",
            "evidence_tx": g["txs"][:5],
            "role": role,
            "count_window": g["count"],
            "positive_window": g["pos"],
            "profit_window_usd": round(g["profit"], 4),
            "window_blocks": out["window_blocks"],
        })
    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]

    out["earners"] = earners
    out["opportunities"] = len(earners)
    out["est_net_usd"] = round(sum(e["est_profit_usd_24h"] for e in earners), 4)
    out["positive"] = len(earners)
    out["elapsed_sec"] = round(time.time() - t0, 1)
    return out

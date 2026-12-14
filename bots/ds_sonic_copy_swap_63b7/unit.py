"""ds_sonic_copy_swap_63b7: sonic の稼ぎ手 0x63b7028a の wS/USDC.e スワップをまねる paper 測定単位。

根拠: notes/earners/sonic-0x63b7028a.md（本物と確認済み）、u_earner_follow（21 件・+4.83 ドル・プラス 71.4%・copyable）。
手口: EOA 0x63b7028a... が呼び出し先 0x5543c617... の swap(selector 0xa026383e) で wS <-> USDC.e を交換する。
この単位は、その取引をブロックで見つけた直後のプール実残高から、こちらの $20 の同方向スワップの純益を
実値（プール残高・llama 実価格・実測ガス）で推定する。速さは race=lost（検出は相手の後）で記録する。
P35 の教訓: 相手のアドレスでの実行や相手の receipt の損益をこちらの純益にしない。自己完結。
"""
import json
import time

import requests

INTERVAL_SEC = 300
ENABLED = True

RELAY = "http://127.0.0.1:8545/paper/sonic"
CALLER = "ds_sonic_copy_swap_63b7"
HEADERS = {"Content-Type": "application/json", "X-QD-Caller": CALLER}

EARNER = "0x63b7028a28b04f5aedd1406718880177e695b220"
CALL_CONTRACT = "0x5543c6176feb9b4b179078205d7c29eea2e2d695"  # notes/earners の呼び出し先
PEER = "0x324963c267c354c7660ce8ca3f5f167e05649970"        # u_earner_follow の peer
WS = "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38"
USDC = "0x29219dd400f2bf60e5a23d13be72b486d4038894"
TOKENS = {WS: 18, USDC: 6}
SYMBOLS = {WS: "wS", USDC: "USDC.e"}

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
SEL_GET_RESERVES = "0x0902f1ac"
SEL_TOKEN0 = "0x0dfe1681"
SEL_TOKEN1 = "0xd21220a7"
SEL_SLOT0 = "0x3850c7bd"

TRADE_USD = 20.0
FEE_V2 = 0.003
FEE_V3 = 0.003
V3_SLIPPAGE_RESERVE = 0.001

MAX_SCAN_BLOCKS = 400
CHUNK = 100
MAX_TXS = 12

_ID = [0]


def rpc(method, params, timeout=20):
    _ID[0] += 1
    r = requests.post(RELAY, headers=HEADERS, timeout=timeout,
                      json={"jsonrpc": "2.0", "id": _ID[0], "method": method, "params": params})
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"].get("message", "rpc error")))
    return j.get("result")


def pad(addr):
    return "0x" + addr.lower().replace("0x", "").rjust(64, "0")


def eth_call(to, data, block="latest"):
    return rpc("eth_call", [{"to": to, "data": data}, block])


def fetch_prices(state):
    now = time.time()
    cache = state.get("price_cache") or {}
    if cache.get("ts") and now - cache["ts"] < 900 and cache.get("ws") and cache.get("usdc"):
        return cache
    out = {"ts": now, "ws": None, "usdc": None}
    try:
        keys = ",".join(["sonic:" + WS, "sonic:" + USDC])
        j = requests.get("https://coins.llama.fi/prices/current/" + keys, timeout=15).json()
        coins = j.get("coins") or {}
        for tok, key, field in ((WS, "sonic:" + WS, "ws"), (USDC, "sonic:" + USDC, "usdc")):
            c = coins.get(key) or {}
            if c.get("price"):
                out[field] = float(c["price"])
            if c.get("decimals"):
                TOKENS[tok] = int(c["decimals"])
    except Exception:
        pass
    for tok, field in ((WS, "ws"), (USDC, "usdc")):
        if out.get(field):
            continue
        try:
            j = requests.get("https://api.dexscreener.com/latest/dex/tokens/" + tok, timeout=15).json()
            best, best_liq = None, -1.0
            for p in (j.get("pairs") or []):
                try:
                    liq = float((p.get("liquidity") or {}).get("usd") or 0)
                    pr = float(p.get("priceUsd"))
                except Exception:
                    continue
                if liq > best_liq:
                    best, best_liq = pr, liq
            if best:
                out[field] = best
        except Exception:
            pass
    state["price_cache"] = out
    return out


def gas_usd(gas_used, gas_price_wei, native_usd):
    try:
        return (int(gas_used) * int(gas_price_wei) / 1e18) * float(native_usd)
    except Exception:
        return 0.0


def pool_trade_net(pool, in_tok, out_tok, prin, pout):
    """pool の最新状態で $20 を in_tok -> out_tok に同方向スワップしたときの粗利益(USD, ガス前)。
    V2 は getReserves の実残高で正確に、V3 は slot0 の実価格（fee 0.3% と余裕 0.1% を引く）で見積もる。
    """
    pool_l = pool.lower()
    try:
        t0 = "0x" + eth_call(pool_l, SEL_TOKEN0)[-40:].lower()
        t1 = "0x" + eth_call(pool_l, SEL_TOKEN1)[-40:].lower()
    except Exception:
        return None, "no_token01"
    if {t0, t1} != {in_tok, out_tok}:
        return None, "token_mismatch"
    try:
        res = eth_call(pool_l, SEL_GET_RESERVES)
        raw = bytes.fromhex(res[2:])
        if len(raw) < 64:
            raise RuntimeError("short reserves")
        r0 = int.from_bytes(raw[0:32], "big")
        r1 = int.from_bytes(raw[32:64], "big")
        if t0 == in_tok:
            rin, rout = r0, r1
        else:
            rin, rout = r1, r0
        if rin <= 0 or rout <= 0:
            return None, "empty_reserves"
        rin_h = rin / float(10 ** TOKENS[in_tok])
        rout_h = rout / float(10 ** TOKENS[out_tok])
        amt_in = TRADE_USD / float(prin)
        amt_after_fee = amt_in * (1.0 - FEE_V2)
        out_h = rout_h * amt_after_fee / (rin_h + amt_after_fee)
        gross = out_h * float(pout) - TRADE_USD
        return round(gross, 4), "v2"
    except Exception:
        pass
    try:
        res = eth_call(pool_l, SEL_SLOT0)
        raw = bytes.fromhex(res[2:])
        sqrt_p = int.from_bytes(raw[0:32], "big")
        if sqrt_p <= 0:
            return None, "bad_slot0"
        price01 = (sqrt_p / float(2 ** 96)) ** 2
        dec0 = TOKENS.get(t0)
        dec1 = TOKENS.get(t1)
        if dec0 is None or dec1 is None:
            return None, "unknown_token"
        spot_human = price01 * (10.0 ** (dec0 - dec1))
        if t0 == in_tok:
            out_per_in = spot_human
        else:
            out_per_in = (1.0 / spot_human) if spot_human > 0 else 0.0
        fair = float(prin) / float(pout)
        if fair <= 0 or out_per_in <= 0:
            return None, "bad_price"
        ratio = out_per_in / fair
        gross = TRADE_USD * (ratio * (1.0 - FEE_V3) - 1.0) - TRADE_USD * V3_SLIPPAGE_RESERVE
        return round(gross, 4), "v3"
    except Exception:
        return None, "no_reserves_or_slot0"


def step(state):
    errors = 0
    opp = 0
    total = 0.0
    pos = 0
    races = []
    info = {"scanned_from": None, "latest": None, "earner_txs": 0, "swaps": 0, "priced": 0,
            "reasons": {}, "price_ws": None, "price_usdc": None}
    try:
        latest = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "latest": {"error": "eth_blockNumber"}}
    info["latest"] = latest
    last = state.get("last_block")
    if not last:
        last = latest - 150
    start = max(int(last) + 1, latest - MAX_SCAN_BLOCKS)
    info["scanned_from"] = start
    state["last_block"] = latest
    if start > latest:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0,
                "latest": info, "races": [], "race_counts": {"won": 0, "lost": 0, "unknown": 0}}
    prices = fetch_prices(state)
    info["price_ws"] = prices.get("ws")
    info["price_usdc"] = prices.get("usdc")
    if not (prices.get("ws") and prices.get("usdc")):
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "latest": info, "races": [], "race_counts": {"won": 0, "lost": 0, "unknown": 0}}
    p_map = {WS: prices["ws"], USDC: prices["usdc"]}
    earner_pad = pad(EARNER)
    tx_hashes = []
    seen = set()
    a = start
    while a <= latest:
        b = min(a + CHUNK - 1, latest)
        for topics in ([TRANSFER, earner_pad], [TRANSFER, None, earner_pad]):
            f = {"fromBlock": hex(a), "toBlock": hex(b), "address": [WS, USDC], "topics": topics}
            try:
                logs = rpc("eth_getLogs", [f]) or []
                for lg in logs:
                    h = (lg.get("transactionHash") or "").lower()
                    if h and h not in seen:
                        seen.add(h)
                        tx_hashes.append(h)
            except Exception:
                errors += 1
        a = b + 1
    info["earner_txs"] = len(tx_hashes)
    for h in tx_hashes[:MAX_TXS]:
        try:
            tx = rpc("eth_getTransactionByHash", [h])
            if not tx or (tx.get("from") or "").lower() != EARNER:
                continue
            rcpt = rpc("eth_getTransactionReceipt", [h])
            if not rcpt or rcpt.get("status") not in (None, "0x1", 1):
                continue
            deltas = {WS: 0, USDC: 0}
            transfers = []
            for lg in (rcpt.get("logs") or []):
                tok = (lg.get("address") or "").lower()
                if tok not in TOKENS:
                    continue
                tp = lg.get("topics") or []
                if len(tp) < 3 or (tp[0] or "").lower() != TRANSFER:
                    continue
                frm = "0x" + tp[1][-40:].lower()
                to = "0x" + tp[2][-40:].lower()
                try:
                    val = int(lg.get("data") or "0x0", 16)
                except Exception:
                    continue
                if frm == EARNER:
                    deltas[tok] -= val
                if to == EARNER:
                    deltas[tok] += val
                transfers.append((tok, frm, to, val))
            if deltas[WS] == 0 or deltas[USDC] == 0 or (deltas[WS] > 0) == (deltas[USDC] > 0):
                continue
            info["swaps"] += 1
            if deltas[WS] < 0:
                in_tok, out_tok = WS, USDC
                in_amt = (-deltas[WS]) / float(10 ** TOKENS[WS])
                out_amt = deltas[USDC] / float(10 ** TOKENS[USDC])
            else:
                in_tok, out_tok = USDC, WS
                in_amt = (-deltas[USDC]) / float(10 ** TOKENS[USDC])
                out_amt = deltas[WS] / float(10 ** TOKENS[WS])
            cand = {}
            for tok, frm, to, val in transfers:
                if tok == out_tok and frm not in (EARNER, WS, USDC, "0x" + "0" * 40):
                    cand[frm] = cand.get(frm, 0) + val
            pools = [p for p, _ in sorted(cand.items(), key=lambda kv: -kv[1])][:3]
            try:
                gas_used = int(rcpt.get("gasUsed") or "0x0", 16)
                egp = int(rcpt.get("effectiveGasPrice") or "0x0", 16)
            except Exception:
                gas_used, egp = 0, 0
            if egp == 0:
                try:
                    egp = int(rpc("eth_gasPrice", []), 16)
                except Exception:
                    egp = 0
            g_usd = gas_usd(gas_used, egp, prices["ws"])
            gross, kind, used_pool = None, None, None
            for p in pools:
                gross, kind = pool_trade_net(p, in_tok, out_tok, p_map[in_tok], p_map[out_tok])
                if gross is not None:
                    used_pool = p
                    break
            if gross is None:
                k = kind or "no_pool"
                info["reasons"][k] = info["reasons"].get(k, 0) + 1
                continue
            net = round(gross - g_usd, 4)
            opp += 1
            total += net
            if net > 0:
                pos += 1
            info["priced"] += 1
            winner_block = int(tx.get("blockNumber") or "0x0", 16)
            races.append({
                "tx": h,
                "to": (tx.get("to") or "").lower(),
                "token_in": SYMBOLS[in_tok],
                "token_out": SYMBOLS[out_tok],
                "in_usd_earner": round(in_amt * p_map[in_tok], 2),
                "earner_px": round(out_amt / in_amt, 8) if in_amt > 0 else None,
                "fair_px": round(p_map[in_tok] / p_map[out_tok], 8),
                "pool": used_pool,
                "pool_kind": kind,
                "gas_usd": round(g_usd, 5),
                "net_usd": net,
                "detect_block": latest,
                "winner_block": winner_block,
                "race": "lost" if latest >= winner_block else "won",
            })
        except Exception:
            errors += 1
    races = races[-10:]
    counts = {"won": 0, "lost": 0, "unknown": 0}
    for r in races:
        counts[r["race"]] = counts.get(r["race"], 0) + 1
    return {"opportunities": opp, "est_net_usd": round(total, 4), "positive": pos, "errors": errors,
            "latest": info, "races": races, "race_counts": counts}

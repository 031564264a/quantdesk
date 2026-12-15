"""ds_sonic_63b7_call_diff: copyable な稼ぎ手 sonic-0x63b7028a の wS/USDC.e swap を拾い、
同じ calldata を (1) 相手アドレス (2) 当方 paper アドレス から eth_call で再生して
当方の差分（成否・戻り値一致）と競争結果を測る。推定純益は receipt の実トークン増減×DefiLlama価格−実測ガス。
自己完結。送信・署名は一切しない。
"""
import json
import time

import requests

INTERVAL_SEC = 300
ENABLED = True

RELAY = "http://127.0.0.1:8545/paper/sonic"
CALLER = "ds_sonic_63b7_call_diff"
HEADERS = {"X-QD-Caller": CALLER, "Content-Type": "application/json"}

EARNER = "0x63b7028a28b04f5aedd1406718880177e695b220"
TARGET = "0x5543c6176feb9b4b179078205d7c29eea2e2d695"
SELECTOR = "0xa026383e"
PAPER = "0x000000000000000000000000000000000000dead"

WS = "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38"
USDC = "0x29219dd400f2bf60e5a23d13be72b486d4038894"
TOKEN_DEFAULTS = {WS: 18, USDC: 6}
PRICE_KEYS = {"sonic:" + WS: WS, "sonic:" + USDC: USDC}
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
DECIMALS_SEL = "0x313ce567"

MAX_RANGE = 500
MAX_TXS = 25
MAX_SEEN = 600
SIZE_CAP_USD = 0.50


def _int(h, default=0):
    try:
        if h is None:
            return default
        if isinstance(h, int):
            return h
        return int(h, 16)
    except Exception:
        return default


def rpc(method, params, timeout=15):
    j = requests.post(RELAY, headers=HEADERS,
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      timeout=timeout).json()
    if j.get("error") is not None:
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def fetch_prices(state):
    cached = state.get("prices") or {}
    url = "https://coins.llama.fi/prices/current/" + ",".join(PRICE_KEYS.keys())
    out = {}
    perr = 0
    try:
        j = requests.get(url, timeout=20).json()
        for k, v in (j.get("coins") or {}).items():
            kk = str(k).lower()
            if kk in PRICE_KEYS:
                try:
                    p = float(v.get("price") or 0.0)
                except Exception:
                    p = 0.0
                if p > 0.0:
                    out[PRICE_KEYS[kk]] = p
    except Exception:
        perr += 1
    for tok in (WS, USDC):
        if tok not in out:
            if cached.get(tok):
                out[tok] = float(cached[tok])
            elif tok == USDC:
                out[tok] = 1.0
            else:
                perr += 1
    if out.get(WS, 0.0) <= 0.0:
        return None, perr
    out.setdefault(USDC, 1.0)
    state["prices"] = {WS: out[WS], USDC: out[USDC]}
    return {WS: out[WS], USDC: out[USDC]}, perr


def token_decimals(state):
    dec = state.setdefault("decimals", {})
    for tok, dflt in TOKEN_DEFAULTS.items():
        if tok in dec:
            continue
        try:
            res = rpc("eth_call", [{"to": tok, "data": DECIMALS_SEL}, "latest"], timeout=12)
            v = _int(res, dflt)
            dec[tok] = v if 0 < v <= 36 else dflt
        except Exception:
            dec[tok] = dflt
    return dec


def eth_call(call_obj, block_hex):
    try:
        return True, rpc("eth_call", [call_obj, block_hex], timeout=12), ""
    except Exception as e:
        msg = str(e)
        low = msg.lower()
        if any(k in low for k in ("missing trie", "header not found", "pruned", "block not found", "historical")):
            try:
                return True, rpc("eth_call", [call_obj, "latest"], timeout=12), "latest_fallback"
            except Exception as e2:
                return False, "", str(e2)[:120]
        return False, "", msg[:120]


def process_one(h, prices, dec, latest):
    out = {"seen": False, "err": 0, "swap": False, "opp": False,
           "earner_net": 0.0, "our_net": 0.0, "own_ok": False,
           "earn_ok": False, "same": False, "detail": None}
    try:
        tx = rpc("eth_getTransactionByHash", [h])
    except Exception:
        out["err"] = 1
        return out
    if not tx:
        out["err"] = 1
        return out
    out["seen"] = True
    to = (tx.get("to") or "").lower()
    inp = tx.get("input") or ""
    if to != TARGET.lower() or not inp.lower().startswith(SELECTOR):
        return out
    try:
        block = _int(tx.get("blockNumber"), 0)
        receipt = rpc("eth_getTransactionReceipt", [h])
    except Exception:
        out["err"] = 1
        out["seen"] = False
        return out
    if not receipt:
        out["err"] = 1
        out["seen"] = False
        return out

    net = {WS: 0.0, USDC: 0.0}
    for lg in receipt.get("logs") or []:
        addr = (lg.get("address") or "").lower()
        if addr not in TOKEN_DEFAULTS:
            continue
        tps = lg.get("topics") or []
        if len(tps) < 3 or (tps[0] or "").lower() != TRANSFER:
            continue
        frm = "0x" + (tps[1] or "")[-40:].lower()
        tom = "0x" + (tps[2] or "")[-40:].lower()
        raw = _int(lg.get("data"), 0)
        if raw == 0:
            continue
        val = raw / (10 ** dec.get(addr, TOKEN_DEFAULTS[addr]))
        if frm == EARNER.lower():
            net[addr] -= val
        if tom == EARNER.lower():
            net[addr] += val

    ws_p = prices[WS]
    usdc_p = prices[USDC]
    paid = max(0.0, -net[WS]) * ws_p + max(0.0, -net[USDC]) * usdc_p
    recv = max(0.0, net[WS]) * ws_p + max(0.0, net[USDC]) * usdc_p
    if paid <= 0.0 or recv <= 0.0:
        return out

    gross = recv - paid
    notional = max(paid, recv)
    gas_used = _int(receipt.get("gasUsed"), 0)
    gp_hex = (receipt.get("effectiveGasPrice") or receipt.get("gasPrice")
              or tx.get("gasPrice") or "0x0")
    gas_price = _int(gp_hex, 0)
    gas_usd = gas_used * gas_price / 1e18 * ws_p
    earner_net = gross - gas_usd
    frac = min(1.0, SIZE_CAP_USD / notional) if notional > 0 else 0.0
    our_net = gross * frac - gas_usd

    blk = hex(block - 1 if block > 0 else 0)
    earn_call = {"from": EARNER, "to": TARGET, "data": inp}
    own_call = {"from": PAPER, "to": TARGET, "data": inp}
    vhex = tx.get("value") or "0x0"
    if _int(vhex, 0) > 0:
        earn_call["value"] = vhex
        own_call["value"] = vhex
    earn_ok, earn_ret, _ = eth_call(earn_call, blk)
    own_ok, own_ret, _ = eth_call(own_call, blk)
    same = bool(earn_ok and own_ok and (earn_ret or "") == (own_ret or ""))
    detect_block = latest
    race = "lost" if detect_block > block else "unknown"

    out["swap"] = True
    out["earner_net"] = earner_net
    out["our_net"] = our_net
    out["own_ok"] = own_ok
    out["earn_ok"] = earn_ok
    out["same"] = same
    out["opp"] = bool(earner_net > 0.0)
    out["detail"] = {
        "tx": h,
        "block": block,
        "detect_block": detect_block,
        "winner_block": block,
        "race": race,
        "paid_usd": round(paid, 6),
        "recv_usd": round(recv, 6),
        "gross_usd": round(gross, 6),
        "gas_usd": round(gas_usd, 6),
        "earner_net_usd": round(earner_net, 6),
        "our_net_usd": round(our_net, 6),
        "own_call_ok": own_ok,
        "earner_call_ok": earn_ok,
        "same_return": same,
    }
    return out


def step(state: dict) -> dict:
    t0 = time.time()
    err = 0
    opp = 0
    net_sum = 0.0
    pos = 0
    swaps_checked = 0
    own_call_ok = 0
    earner_call_ok = 0
    same_return = 0
    details = []
    state.setdefault("seen", [])

    try:
        latest = _int(rpc("eth_blockNumber", []), -1)
        if latest < 0:
            raise ValueError("bad blockNumber")
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "errors": 1, "note": "eth_blockNumber error"}

    prices, perr = fetch_prices(state)
    err += perr
    if prices is None:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "errors": err, "block": latest, "note": "price unavailable"}

    last = _int(state.get("last_scanned"), latest - MAX_RANGE)
    if last >= latest:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "errors": err, "block": latest, "note": "no new blocks"}
    start = max(last + 1, latest - MAX_RANGE + 1)
    if start > latest:
        start = latest

    topic_earner = "0x" + "0" * 24 + EARNER[2:].lower()
    try:
        logs = rpc("eth_getLogs", [{
            "address": [WS, USDC],
            "fromBlock": hex(start),
            "toBlock": hex(latest),
            "topics": [TRANSFER, topic_earner],
        }], timeout=25) or []
    except Exception:
        state["last_scanned"] = max(last, latest - MAX_RANGE + 1)
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "errors": err + 1, "block": latest, "scan": [start, latest],
                "note": "eth_getLogs error"}

    seen_set = set(state.get("seen") or [])
    candidates = []
    cand_set = set()
    for lg in logs:
        h = (lg.get("transactionHash") or "").lower()
        if h and h not in seen_set and h not in cand_set:
            cand_set.add(h)
            candidates.append(h)

    dec = token_decimals(state)

    incomplete = len(candidates) > MAX_TXS
    for h in candidates[:MAX_TXS]:
        if time.time() - t0 > 40:
            incomplete = True
            break
        r = process_one(h, prices, dec, latest)
        err += r["err"]
        if r["seen"]:
            state["seen"].append(h)
        if r["swap"]:
            swaps_checked += 1
            if r["earn_ok"]:
                earner_call_ok += 1
            if r["own_ok"]:
                own_call_ok += 1
            if r["same"]:
                same_return += 1
        if r["opp"]:
            opp += 1
            if r["own_ok"]:
                net_sum += r["our_net"]
                if r["our_net"] > 0.0:
                    pos += 1
            details.append(r["detail"])

    state["seen"] = state["seen"][-MAX_SEEN:]
    if incomplete:
        state["last_scanned"] = max(last, latest - 120)
    else:
        state["last_scanned"] = latest

    return {
        "opportunities": opp,
        "est_net_usd": round(net_sum, 6),
        "positive": pos,
        "errors": err,
        "swaps_checked": swaps_checked,
        "own_call_ok": own_call_ok,
        "earner_call_ok": earner_call_ok,
        "same_return": same_return,
        "size_cap_usd": SIZE_CAP_USD,
        "block": latest,
        "scan": [start, latest],
        "prices": {WS: round(prices[WS], 6), USDC: round(prices[USDC], 6)},
        "latest": details[-10:],
        "elapsed_sec": round(time.time() - t0, 2),
    }

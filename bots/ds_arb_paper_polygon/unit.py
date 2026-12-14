"""ds_arb_paper_polygon（paper 単位）: Polygon の Uniswap V3 と QuickSwap V2 の同時点価格差を実値で測る。

2026-12-14 修正（判定役の指示 2）:
- 固定 0.45 ドルをやめ、利益は Quoter / router の実見積もり（100 USDC と 0.5 USDC の 2 サイズ）。
- 固定 30 万 / 45 万ガスをやめ、ガスは QuoterV2 が返す gasEstimate（同一経路の実測見積もり）×2 脚 × eth_gasPrice × POL 実価格（coins.llama.fi）。
- スワップ手数料（V3 の fee tier + QuickSwap V2 0.3%）も純益から引く。
- 取れない値は 0 に丸めず未評価（unevaluated）にする。
- 機会ごとに detect_block / winner_block / winner_tx_index / race を残す（こちらは送信しないので race は unknown）。
送信・署名・鍵・ファイル操作はしない。自己完結（他の bot も quantdesk も import しない）。
"""
import time

import requests

INTERVAL_SEC = 300
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "polygon"
CALLER = "ds_arb_paper_polygon"
HEADERS = {"Content-Type": "application/json", "X-QD-Caller": CALLER}

USDC = "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359"
WETH = "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619"
WPOL = "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"

QUOTER_V2 = "0x61ffe014ba17989e743c5f6cb21bf9697530b21e"        # Uniswap V3 QuoterV2（Polygon）
QUICKSWAP_ROUTER = "0xa5e0829caced8ffdd4de3c43696c57f7d7a678ff"  # QuickSwap V2 router

PAIRS = [
    {"name": "USDC/WPOL", "token_in": USDC, "token_out": WPOL, "dec_out": 18, "fees": [500, 3000, 10000]},
    {"name": "USDC/WETH", "token_in": USDC, "token_out": WETH, "dec_out": 18, "fees": [500, 3000, 10000]},
]
SIZE_USDC = 100.0
SMALL_USDC = 0.5
V2_FEE = 0.003          # QuickSwap V2 の LP 手数料
MAX_GROSS_USD = 50.0    # 100 USDC でこれを超える価格差は誤りとして positive に数えない
RPC_TIMEOUT = 8


def rpc(method, params, timeout=RPC_TIMEOUT):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    r = requests.post(f"{RELAY}/paper/{CHAIN}", json=body, headers=HEADERS, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:180])
    return j["result"]


def call(to, data, timeout=RPC_TIMEOUT):
    return rpc("eth_call", [{"to": to, "data": data}, "latest"], timeout)


def _addr(a):
    return a.lower().replace("0x", "").rjust(64, "0")


def _uint(n):
    return format(int(n), "x").rjust(64, "0")


def _words(h):
    s = h[2:] if h.startswith("0x") else h
    s = s[: len(s) - (len(s) % 64)]
    return [s[i:i + 64] for i in range(0, len(s), 64)]


def fetch_prices(addrs):
    ids = ",".join(f"{CHAIN}:{a.lower()}" for a in addrs)
    r = requests.get(f"https://coins.llama.fi/prices/current/{ids}", timeout=12)
    coins = (r.json() or {}).get("coins", {})
    out = {}
    for a in addrs:
        c = coins.get(f"{CHAIN}:{a.lower()}")
        if c and c.get("price") is not None:
            out[a.lower()] = float(c["price"])
    return out


def quote_v3(token_in, token_out, amount_in, fee):
    """QuoterV2.quoteExactInputSingle -> (amountOut, gasEstimate)。失敗は (None, None)。"""
    data = ("0xc6a5026a" + _addr(token_in) + _addr(token_out) + _uint(amount_in)
            + _uint(fee) + _uint(0))
    try:
        w = _words(call(QUOTER_V2, data))
        if len(w) < 4:
            return None, None
        return int(w[0], 16), int(w[3], 16)
    except Exception:  # noqa: BLE001
        return None, None


def quote_v2(token_in, token_out, amount_in):
    """QuickSwap V2 router.getAmountsOut -> amountOut。失敗は None。"""
    data = ("0xd06ca61f" + _uint(amount_in) + _uint(0x40) + _uint(2)
            + _addr(token_in) + _addr(token_out))
    try:
        w = _words(call(QUICKSWAP_ROUTER, data))
        if len(w) < 4:
            return None
        return int(w[3], 16)
    except Exception:  # noqa: BLE001
        return None


def step(state):
    t0 = time.time()
    errors = 0
    blk = None
    gp_wei = None
    px = {}

    try:
        blk = int(rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        errors += 1
    try:
        gp_wei = int(rpc("eth_gasPrice", []), 16)
    except Exception:  # noqa: BLE001
        errors += 1
    try:
        px = fetch_prices([WPOL, WETH, USDC])
    except Exception:  # noqa: BLE001
        px = {}
        errors += 1

    pol_usd = px.get(WPOL.lower())
    gas_price_ok = gp_wei is not None and pol_usd is not None and pol_usd > 0

    pairs_out = []
    n_pairs_evaluated = 0
    net_sum = 0.0
    pos = 0
    q_ok = 0
    q_rev = 0
    sm_ok = 0
    sm_rev = 0
    unevaluated = 0
    suspect = 0
    best = None

    for p in PAIRS:
        if time.time() - t0 > 40:
            unevaluated += 1
            pairs_out.append({"pair": p["name"], "status": "time_budget"})
            continue

        amount_in = int(round(SIZE_USDC * 10 ** 6))
        out_dec = 10 ** p["dec_out"]
        tok_out = p["token_out"]

        v3 = []
        for fee in p["fees"]:
            amt, gas_est = quote_v3(p["token_in"], tok_out, amount_in, fee)
            if amt is None:
                q_rev += 1
            else:
                q_ok += 1
                v3.append({"fee": fee, "out": amt, "gas_est": gas_est, "out_h": amt / out_dec})

        v2_raw = quote_v2(p["token_in"], tok_out, amount_in)
        if v2_raw is None:
            q_rev += 1
        else:
            q_ok += 1

        if not v3 or v2_raw is None:
            unevaluated += 1
            pairs_out.append({"pair": p["name"], "status": "unevaluated",
                              "v3_quotes": len(v3), "v2_ok": v2_raw is not None})
            continue

        pxo = px.get(tok_out.lower())
        if pxo is None or pxo <= 0:
            unevaluated += 1
            pairs_out.append({"pair": p["name"], "status": "no_price", "token_out_usd": None})
            continue

        v3_best = max(v3, key=lambda x: x["out"])
        gross_out = abs(v3_best["out"] - v2_raw) / out_dec
        gross_usd = gross_out * pxo

        # 0.5 USDC の送信なし eth_call（健全性チェック。実経路が通るか）
        small_in = int(round(SMALL_USDC * 10 ** 6))
        s3, _ = quote_v3(p["token_in"], tok_out, small_in, v3_best["fee"])
        s2 = quote_v2(p["token_in"], tok_out, small_in)
        if s3 is None:
            sm_rev += 1
        else:
            sm_ok += 1
        if s2 is None:
            sm_rev += 1
        else:
            sm_ok += 1

        fee_usd = (v3_best["fee"] / 1e6) * SIZE_USDC + V2_FEE * SIZE_USDC
        gas_units = None
        gas_usd = None
        if gas_price_ok and v3_best["gas_est"]:
            gas_units = int(v3_best["gas_est"]) * 2
            gas_usd = gas_units * gp_wei / 1e18 * pol_usd

        rec = {
            "pair": p["name"], "status": "evaluated",
            "fee_tier": v3_best["fee"],
            "v3_out": round(v3_best["out_h"], 8),
            "v2_out": round(v2_raw / out_dec, 8),
            "gross_usd": round(gross_usd, 6),
            "fee_usd": round(fee_usd, 6),
            "gas_units": gas_units,
            "gas_usd": round(gas_usd, 6) if gas_usd is not None else None,
            "gas_src": "quoterV2.gasEstimate x2" if gas_usd is not None else "missing",
            "size_usdc": SIZE_USDC,
            "small_eth_call": {"size_usdc": SMALL_USDC, "v3_ok": s3 is not None, "v2_ok": s2 is not None},
            "detect_block": blk, "detect_ts": int(time.time()),
            "winner_block": None, "winner_tx_index": None, "race": "unknown",
        }

        if gas_usd is None:
            rec["status"] = "gas_unpriced"
            rec["net_usd"] = None
            unevaluated += 1
            pairs_out.append(rec)
            continue

        net = gross_usd - gas_usd - fee_usd
        rec["net_usd"] = round(net, 6)
        n_pairs_evaluated += 1

        if gross_usd > MAX_GROSS_USD:
            rec["suspect"] = True
            suspect += 1
            pairs_out.append(rec)
            continue

        if net > 0:
            pos += 1
            net_sum += net
        if best is None or (rec["net_usd"] or -1e9) > (best.get("net_usd") or -1e9):
            best = rec
        pairs_out.append(rec)

    st = state
    st["runs"] = st.get("runs", 0) + 1
    st["opportunities"] = st.get("opportunities", 0) + n_pairs_evaluated
    st["est_net_usd"] = round(st.get("est_net_usd", 0.0) + net_sum, 6)
    st["positive"] = st.get("positive", 0) + pos
    st["errors"] = st.get("errors", 0) + errors
    st["quoters_ok"] = st.get("quoters_ok", 0) + q_ok
    st["quoters_revert"] = st.get("quoters_revert", 0) + q_rev
    st["small_eth_call_ok"] = st.get("small_eth_call_ok", 0) + sm_ok
    st["small_eth_call_revert"] = st.get("small_eth_call_revert", 0) + sm_rev
    st["unevaluated"] = st.get("unevaluated", 0) + unevaluated
    st["suspect"] = st.get("suspect", 0) + suspect
    hist = st.setdefault("hist", [])
    hist.append({"ts": int(time.time()), "net": round(net_sum, 6), "positive": pos})
    st["hist"] = hist[-96:]

    return {
        "opportunities": st["opportunities"],
        "est_net_usd": st["est_net_usd"],
        "positive": st["positive"],
        "errors": st["errors"],
        "runs": st["runs"],
        "quoters_ok": st["quoters_ok"],
        "quoters_revert": st["quoters_revert"],
        "small_eth_call_ok": st["small_eth_call_ok"],
        "small_eth_call_revert": st["small_eth_call_revert"],
        "unevaluated": st["unevaluated"],
        "suspect": st["suspect"],
        "gwei": round(gp_wei / 1e9, 4) if gp_wei is not None else None,
        "pol_usd": pol_usd,
        "token_out_usd": {k: px.get(k.lower()) for k in (WPOL, WETH)},
        "detect_block": blk,
        "detect_ts": int(time.time()),
        "winner_block": None,
        "winner_tx_index": None,
        "race": (best or {}).get("race", "unknown"),
        "best": best,
        "pairs": pairs_out,
        "sec": round(time.time() - t0, 2),
    }

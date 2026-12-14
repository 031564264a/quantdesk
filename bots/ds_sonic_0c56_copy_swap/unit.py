"""ds_sonic_0c56_copy_swap: sonic 0x0c56d614 の swap 手口を正しい decimals で測る。

根拠: notes/earners/sonic-0x0c56d614.md（plausible, 45件/日, +1.75 USD, positive 48.9%）。
呼び出し先 0xe4ba08712c404042b8eefc3fdf3b603c977500df に selector 0xc67fe489 / 0xf59a7099 の swap を送る。
支払 0x29219dd4 (USDC.e, 6桁) / 受取 0x039e2fb6 (wS, 18桁) など。

測り方:
  1) sonic の直近ブロックから、0x0c56d614 を to とする ERC20 Transfer ログを getLogs。
  2) tx の from == 0x0c56d614 かつ to == 呼び出し先 を確認、receipt を取得。
  3) Transfer ログで actor のネット（受取−支払）をトークン別に集計し、decimals を
     eth_call で取得して数量化、DefiLlama 実価格で USD 化、ガス実測（gasUsed×effectiveGasPrice×S価格）を引く。
  4) 当方固定アドレス（OWN）を from にして同じ calldata の eth_call を投げ、sim_ok を測る（1A の前進条件）。

注意: 推定純益は copy 型（本人の tx を我々の環境で再現した場合の値）。P35 の教訓から、
sim_ok は別に記録し、当方アドレスで 1 回でも成功するかを見る。
"""
import requests

INTERVAL_SEC = 1800
ENABLED = True

RELAY = "http://127.0.0.1:8545/paper/sonic"
CALLER = "ds_sonic_0c56_copy_swap"
ACTOR = "0x0c56d61464c626d57f5360c865c7bd1edcd09aa3"
CALL_TO = "0xe4ba08712c404042b8eefc3fdf3b603c977500df"
SELECTORS = {"0xc67fe489", "0xf59a7099"}
OWN = "0x000000000000000000000000000000000000dEaD"
WS = "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38"    # wrapped S (18桁)
USDC = "0x29219dd400f2bf60e5a23d13be72b486d4038894"  # USDC.e (6桁)
PRICE_KEYS = {
    WS: "sonic:0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38",
    USDC: "sonic:0x29219dd400f2bf60e5a23d13be72b486d4038894",
}
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
LAMA = "https://coins.llama.fi/prices/current/"
WINDOW = 1800   # sonic は 1 秒ブロック ≒ 30 分
MAX_TX = 25

_DEC = {}


def rpc(method, params, timeout=25):
    r = requests.post(
        RELAY,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:140])
    return j.get("result")


def token_decimals(tok, block_hex):
    """decimals() を eth_call で取得（失敗時は 18）。キャッシュする。"""
    tok = tok.lower()
    if tok in _DEC:
        return _DEC[tok]
    d = 18
    try:
        res = rpc("eth_call", [{"to": tok, "data": "0x313ce567"}, block_hex])
        if res and res != "0x":
            v = int(res, 16)
            if 0 < v <= 36:
                d = v
    except Exception:
        pass
    _DEC[tok] = d
    return d


def fetch_prices():
    out = {}
    try:
        j = requests.get(LAMA + ",".join(PRICE_KEYS.values()), timeout=20).json()
        coins = j.get("coins") or {}
        for tok, key in PRICE_KEYS.items():
            v = coins.get(key) or {}
            p = v.get("price")
            if isinstance(p, (int, float)):
                out[tok] = float(p)
    except Exception:
        pass
    return out


def step(state):
    errors = 0
    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1}

    lb = state.get("last_block")
    if lb is None:
        start = max(0, head - WINDOW + 1)
    else:
        start = int(lb) + 1
        if head - start + 1 > WINDOW:
            start = head - WINDOW + 1
    if start > head:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0,
                "head": head, "note": "no_new_blocks"}

    actor_topic = "0x" + "0" * 24 + ACTOR[2:].lower()
    try:
        logs = rpc("eth_getLogs", [{
            "fromBlock": hex(start),
            "toBlock": hex(head),
            "topics": [TRANSFER, None, actor_topic],
        }], timeout=30)
    except Exception:
        # last_block は進めない（次回もう一度同じ窓を見る）
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "head": head, "block_from": start, "note": "getlogs_failed"}

    seen, hashes = set(), []
    for lg in logs or []:
        h = (lg.get("transactionHash") or "").lower()
        if h and h not in seen:
            seen.add(h)
            hashes.append(h)
    hashes = hashes[:MAX_TX]

    prices = fetch_prices()
    if not prices:
        errors += 1
    s_price = prices.get(WS, 0.0)

    opp = pos = sim_ok = unpriced = 0
    est = 0.0
    details = []
    for h in hashes:
        try:
            tx = rpc("eth_getTransactionByHash", [h])
            if not tx:
                continue
            if (tx.get("from") or "").lower() != ACTOR:
                continue
            if (tx.get("to") or "").lower() != CALL_TO:
                continue
            sel = (tx.get("input") or "")[:10].lower()
            if sel not in SELECTORS:
                continue
            rc = rpc("eth_getTransactionReceipt", [h])
            if not rc:
                continue
            blk = int(rc.get("blockNumber") or "0x0", 16)
        except Exception:
            errors += 1
            continue

        # actor の token ネット（受取−支払）
        deltas = {}
        for lg in (rc.get("logs") or []):
            tps = lg.get("topics") or []
            if len(tps) < 3 or (tps[0] or "").lower() != TRANSFER:
                continue
            try:
                fr = "0x" + tps[1][-40:].lower()
                to_ = "0x" + tps[2][-40:].lower()
                val = int(lg.get("data") or "0x0", 16)
                tok = (lg.get("address") or "").lower()
            except Exception:
                continue
            if to_ == ACTOR:
                deltas[tok] = deltas.get(tok, 0) + val
            if fr == ACTOR:
                deltas[tok] = deltas.get(tok, 0) - val
        if not deltas:
            continue

        usd = 0.0
        priced = True
        for tok, raw in deltas.items():
            p = prices.get(tok)
            if p is None:
                priced = False
                break
            dec = token_decimals(tok, hex(blk))
            usd += raw / (10 ** dec) * p
        if not priced:
            unpriced += 1
            continue

        # ガス実測（sonic ネイティブ = S、wS と同じ価格で換算）
        gas_usd = 0.0
        try:
            gu = int(rc.get("gasUsed") or "0x0", 16)
            gp = int(rc.get("effectiveGasPrice") or rc.get("gasPrice") or "0x0", 16)
            gas_usd = gu * gp / 1e18 * s_price
        except Exception:
            gas_usd = 0.0

        net = usd - gas_usd

        # 当方アドレスでの eth_call（同じ calldata, 直前ブロック）
        ok = False
        try:
            res = rpc("eth_call", [{
                "from": OWN,
                "to": tx.get("to"),
                "data": tx.get("input") or "0x",
                "value": tx.get("value") or "0x0",
            }, hex(max(0, blk - 1))], timeout=20)
            ok = res is not None
        except Exception:
            ok = False
        if ok:
            sim_ok += 1

        opp += 1
        est += net
        if net > 0:
            pos += 1
        details.append({"tx": h, "block": blk, "net_usd": round(net, 6),
                        "gas_usd": round(gas_usd, 6), "sim_ok": ok, "sel": sel})

    state["last_block"] = head
    return {
        "opportunities": opp,
        "est_net_usd": round(est, 6),
        "positive": pos,
        "errors": errors,
        "head": head,
        "block_from": start,
        "block_to": head,
        "logs": len(logs or []),
        "txs_checked": len(hashes),
        "sim_ok": sim_ok,
        "unpriced": unpriced,
        "s_price_usd": s_price,
        "details": details[-8:],
    }

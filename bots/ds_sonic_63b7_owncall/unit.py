"""ds_sonic_63b7_owncall: sonic の copyable 稼ぎ手 0x63b7028a の swap を、こちらのアドレスで
eth_call 再現しつつ、プール 0x324963... の実レート（getReserves・0.3% 手数料）で「今コピーしたら」の
純益を見積もる単位。本人アドレスの receipt の受取差分はこちらの利益に数えない（P35）。自己完結。
根拠: notes/earners/sonic-0x63b7028a.md（plausible・copyable, selector 0xa026383e,
呼び出し先 0x5543c617..., peer pool 0x324963c267c354c7660ce8ca3f5f167e05649970）。
"""
import time

import requests

INTERVAL_SEC = 300
ENABLED = True

RELAY = "http://127.0.0.1:8545"
LANE = "paper"
CHAIN = "sonic"
CALLER = "ds_sonic_63b7_owncall"

OUR = "0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3"
EARNER = "0x63b7028a28b04f5aedd1406718880177e695b220"
POOL = "0x324963c267c354c7660ce8ca3f5f167e05649970"
WS = "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38"
USDC = "0x29219dd400f2bf60e5a23d13be72b486d4038894"
DECIMALS = {WS: 18, USDC: 6}
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
FEE = 0.003
WINDOW = 600
CHUNK = 200
MAX_TXS = 30


def _rpc(session, method, params):
    r = session.post(
        f"{RELAY}/{LANE}/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=20,
    )
    j = r.json()
    if "result" in j and j["result"] is not None:
        return j["result"]
    raise RuntimeError(str(j.get("error", "empty"))[:200])


def _call(session, to, data):
    return _rpc(session, "eth_call", [{"to": to, "data": data}, "latest"])


def _addr_from_topic(t):
    return "0x" + t[-40:].lower()


def _human(amount, token):
    return amount / (10 ** DECIMALS.get(token, 18))


def _price_of(prices, token):
    if token == WS:
        return prices.get("ws", 0.0)
    if token == USDC:
        return prices.get("usdc", 0.0)
    return 0.0


def _prices(session, state):
    now = time.time()
    cached = state.get("prices")
    if cached and now - cached.get("at", 0) < 600:
        return cached, True
    try:
        j = session.get(
            "https://coins.llama.fi/prices/current/sonic:%s,sonic:%s" % (WS, USDC),
            timeout=15,
        ).json()
        p = {}
        for k, v in (j.get("coins") or {}).items():
            p[k.lower().split(":")[-1]] = float(v.get("price") or 0)
        ws = p.get(WS, 0.0)
        usdc = p.get(USDC, 0.0)
        if ws > 0 and usdc > 0:
            out = {"ws": ws, "usdc": usdc, "at": now}
            state["prices"] = out
            return out, True
    except Exception:  # noqa: BLE001
        pass
    if cached:
        return cached, False
    return None, False


def _tokens(session, state):
    if state.get("token0") and state.get("token1"):
        return state["token0"], state["token1"]
    t0 = "0x" + _call(session, POOL, "0x0dfe1681")[-40:].lower()
    t1 = "0x" + _call(session, POOL, "0xd21220a7")[-40:].lower()
    state["token0"], state["token1"] = t0, t1
    return t0, t1


def _reserves(session):
    data = _call(session, POOL, "0x0902f1ac")
    h = data[2:] if data.startswith("0x") else data
    return int(h[0:64], 16), int(h[64:128], 16)


def _quote_out(amount_in, r_in, r_out):
    if amount_in <= 0 or r_in <= 0 or r_out <= 0:
        return 0
    dx = amount_in * (1.0 - FEE)
    return int(dx * r_out / (r_in + dx))


def step(state):
    session = requests.Session()
    errors = 0
    result = {
        "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0,
        "swaps_seen": 0, "sim_ok": 0,
        "race": {"won": 0, "lost": 0, "unknown": 0},
        "opps": [],
    }
    try:
        latest = int(_rpc(session, "eth_blockNumber", []), 16)
    except Exception as e:  # noqa: BLE001
        result["errors"] = 1
        result["error"] = ("blockNumber: " + str(e))[:160]
        return result

    last = state.get("last_block")
    start = latest - WINDOW + 1 if last is None else last + 1
    floor = latest - WINDOW + 1
    if start < floor:
        start = floor
    if start > latest:
        start = latest

    logs = []
    scanned_to = start - 1
    b = start
    while b <= latest:
        end = min(b + CHUNK - 1, latest)
        try:
            got = _rpc(session, "eth_getLogs", [{
                "address": POOL, "fromBlock": hex(b), "toBlock": hex(end)}])
            logs.extend(got or [])
            scanned_to = end
        except Exception:  # noqa: BLE001
            errors += 1
            break
        b = end + 1
    state["last_block"] = scanned_to if scanned_to >= start else last

    # 稼ぎ手の tx だけを拾う（新しい方から）
    earner_txs = []
    seen = set()
    fetched = 0
    for lg in reversed(logs):
        txh = (lg or {}).get("transactionHash")
        if not txh or txh in seen:
            continue
        seen.add(txh)
        if fetched >= MAX_TXS:
            break
        fetched += 1
        try:
            tx = _rpc(session, "eth_getTransactionByHash", [txh])
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not tx:
            continue
        if (tx.get("from") or "").lower() != EARNER:
            continue
        if not tx.get("to"):
            continue
        earner_txs.append(tx)

    if not earner_txs:
        result["errors"] = errors
        result["latest_block"] = latest
        result["scanned_blocks"] = max(0, scanned_to - start + 1)
        return result

    prices, prices_ok = _prices(session, state)
    result["prices_ok"] = bool(prices_ok)

    t0 = t1 = None
    r0 = r1 = 0
    try:
        t0, t1 = _tokens(session, state)
        r0, r1 = _reserves(session)
    except Exception:  # noqa: BLE001
        errors += 1

    reserve_by_token = {}
    if t0 and t1:
        reserve_by_token = {t0: r0, t1: r1}
        if prices:
            tvl = (_human(r0, t0) * _price_of(prices, t0)
                   + _human(r1, t1) * _price_of(prices, t1))
            result["pool_tvl_usd"] = round(tvl, 1)

    for tx in earner_txs:
        txh = tx.get("hash")
        try:
            rcpt = _rpc(session, "eth_getTransactionReceipt", [txh])
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not rcpt:
            continue
        block = int(tx.get("blockNumber") or "0x0", 16)
        gas_used = int(rcpt.get("gasUsed") or "0x0", 16)
        eff = int(rcpt.get("effectiveGasPrice") or rcpt.get("gasPrice") or "0x0", 16)

        paid, rcvd = {}, {}
        for rl in rcpt.get("logs") or []:
            try:
                addr = (rl.get("address") or "").lower()
                tp = rl.get("topics") or []
                if addr not in DECIMALS or len(tp) < 3:
                    continue
                if tp[0].lower() != TRANSFER_TOPIC:
                    continue
                amt = int(rl.get("data") or "0x0", 16)
                if _addr_from_topic(tp[1]) == EARNER:
                    paid[addr] = paid.get(addr, 0) + amt
                if _addr_from_topic(tp[2]) == EARNER:
                    rcvd[addr] = rcvd.get(addr, 0) + amt
            except Exception:  # noqa: BLE001
                continue

        in_tok = out_tok = None
        for t in (WS, USDC):
            if paid.get(t, 0) > 0 and in_tok is None:
                in_tok = t
            if rcvd.get(t, 0) > 0 and out_tok is None:
                out_tok = t
        if in_tok is None or out_tok is None or in_tok == out_tok:
            continue
        result["swaps_seen"] += 1

        # こちらのアドレスで同じ calldata を eth_call（送信・署名はしない）
        sim_ok = False
        sim_reason = ""
        try:
            _rpc(session, "eth_call", [{
                "from": OUR, "to": tx.get("to"),
                "data": tx.get("input") or "0x",
                "value": tx.get("value") or "0x0"}, "latest"])
            sim_ok = True
            result["sim_ok"] += 1
        except Exception as e:  # noqa: BLE001
            sim_reason = str(e)[:140]

        net = None
        in_usd_val = None
        out_usd = None
        gas_usd = None
        if prices and reserve_by_token:
            r_in = reserve_by_token.get(in_tok, 0)
            r_out = reserve_by_token.get(out_tok, 0)
            amt_in = paid[in_tok]
            if r_in > 0 and amt_in > r_in // 5:
                amt_in = r_in // 5
            out_units = _quote_out(amt_in, r_in, r_out)
            in_usd_val = _human(amt_in, in_tok) * _price_of(prices, in_tok)
            out_usd = _human(out_units, out_tok) * _price_of(prices, out_tok)
            gas_usd = gas_used * eff / 1e18 * prices.get("ws", 0.0)
            net = out_usd - in_usd_val - gas_usd

        result["opportunities"] += 1
        result["race"]["lost"] += 1  # 稼ぎ手の tx が先。こちらは送らない
        if net is not None:
            result["est_net_usd"] += net
            if net > 0:
                result["positive"] += 1
        if len(result["opps"]) < 5:
            result["opps"].append({
                "tx": txh,
                "block": block,
                "selector": (tx.get("input") or "0x")[:10],
                "to": tx.get("to"),
                "copy_in_usd": round(in_usd_val, 4) if in_usd_val is not None else None,
                "earner_out_usd_ref": round(_human(rcvd[out_tok], out_tok) * _price_of(prices, out_tok), 4) if prices else None,
                "our_copy_out_usd": round(out_usd, 4) if out_usd is not None else None,
                "net_usd": round(net, 4) if net is not None else None,
                "gas_usd": round(gas_usd, 6) if gas_usd is not None else None,
                "sim_ok": sim_ok,
                "sim_reason": sim_reason,
                "detect_block": latest,
                "winner_block": block,
                "race": "lost",
            })

    result["est_net_usd"] = round(result["est_net_usd"], 4)
    result["errors"] = errors
    result["latest_block"] = latest
    result["scanned_blocks"] = max(0, scanned_to - start + 1)
    return result

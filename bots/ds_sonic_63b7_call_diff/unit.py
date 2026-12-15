"""ds_sonic_63b7_call_diff（fix_unit）: sonic の copyable 稼ぎ手 0x63b7028a の swap を
同じ calldata のまま当方アドレスから eth_call で再現できるかを測る（自己完結・送信なし）。

根拠: notes/earners/sonic-0x63b7028a.md
      0x63b7028a28b04f5aedd1406718880177e695b220 → 0x5543c6176feb9b4b179078205d7c29eea2e2d695
      selector 0xa026383e（u_earner_verify: copyable、価格付き 25 件・+15.39 USD・76% プラス）
前版は 200 ブロック窓で稼ぎ手の tx を拾えず swaps_checked 0 だったため、
カーソル式の前進スキャン（Swap ログ topic1=router）に変え、
(1) earner からの eth_call（対照）(2) 当方 0x…dead からの eth_call
(3) calldata に本人アドレスが埋まっていないか、を記録する。
"""
import json  # noqa: F401

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
LANE = "paper"
CHAIN = "sonic"
CALLER = "ds_sonic_63b7_call_diff"

ROUTER = "0x5543c6176feb9b4b179078205d7c29eea2e2d695"
EARNER = "0x63b7028a28b04f5aedd1406718880177e695b220"
OUR = "0x000000000000000000000000000000000000dead"
SELECTOR = "0xa026383e"

SWAP_TOPICS = [
    "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822",  # Uniswap V2 Swap
    "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67",  # Uniswap V3 Swap
]
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WS = "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38"
WS_FALLBACK = 0.02341036

LOOKBACK_BLOCKS = 1800
BLOCKS_PER_RUN = 1800
CHUNK = 300
MAX_TX_LOOKUP = 30
MAX_SIMS = 4

_ID = [0]


def rpc(method, params, timeout=20):
    _ID[0] += 1
    r = requests.post(
        f"{RELAY}/{LANE}/{CHAIN}",
        json={"jsonrpc": "2.0", "id": _ID[0], "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:240])
    return j.get("result")


def pad(addr):
    return "0x" + "0" * 24 + addr[2:].lower()


def llama_prices(tokens):
    out = {}
    toks = sorted({t.lower() for t in tokens if t})
    for i in range(0, len(toks), 20):
        part = toks[i:i + 20]
        try:
            j = requests.get(
                "https://coins.llama.fi/prices/current/" + ",".join(f"sonic:{t}" for t in part),
                timeout=15,
            ).json()
            for k, v in (j.get("coins") or {}).items():
                try:
                    out[k.split(":", 1)[1].lower()] = float(v.get("price") or 0)
                except Exception:
                    pass
        except Exception:
            pass
    return out


def eth_call(tx, block):
    try:
        return True, rpc("eth_call", [tx, hex(block)], timeout=15), ""
    except Exception as e:  # noqa: BLE001
        return False, None, str(e)[:160]


def step(state):
    out = {
        "errors": 0,
        "opportunities": 0,
        "est_net_usd": 0.0,
        "positive": 0,
        "swaps_checked": 0,
        "txs_matched": 0,
        "earner_call_ok": 0,
        "own_call_ok": 0,
        "same_return": 0,
        "earner_in_calldata": 0,
        "net_earner_usd": 0.0,
        "revert_samples": [],
        "latest": [],
    }
    try:
        latest = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        out["errors"] = 1
        out["note"] = "eth_blockNumber failed"
        return out

    cursor = state.get("cursor")
    if cursor is None or int(cursor) > latest + 1:
        cursor = max(0, latest - LOOKBACK_BLOCKS)
    start = int(cursor)
    end = min(latest, start + BLOCKS_PER_RUN - 1)
    out["scan"] = [start, end]
    if start > latest:
        out["note"] = "no new blocks"
        return out

    hashes = []
    seen = set()
    b = start
    while b <= end:
        tb = min(end, b + CHUNK - 1)
        try:
            logs = rpc("eth_getLogs", [{
                "fromBlock": hex(b),
                "toBlock": hex(tb),
                "topics": [SWAP_TOPICS, pad(ROUTER)],
            }]) or []
        except Exception:
            out["errors"] += 1
            logs = []
        for lg in logs:
            h = (lg.get("transactionHash") or "").lower()
            if h and h not in seen:
                seen.add(h)
                hashes.append(h)
        b = tb + 1

    earner_txs = []
    for h in hashes[:MAX_TX_LOOKUP]:
        try:
            tx = rpc("eth_getTransactionByHash", [h], timeout=15)
        except Exception:
            out["errors"] += 1
            continue
        if not tx:
            continue
        frm = (tx.get("from") or "").lower()
        to = (tx.get("to") or "").lower()
        data = (tx.get("input") or "").lower()
        if frm == EARNER and to == ROUTER and data.startswith(SELECTOR):
            earner_txs.append(tx)
        if len(earner_txs) >= MAX_SIMS:
            break
    out["txs_matched"] = len(earner_txs)

    rows = []
    tokens = set()
    for tx in earner_txs:
        h = (tx.get("hash") or "").lower()
        try:
            bn = int(tx.get("blockNumber"), 16)
        except Exception:
            continue
        deltas = {}
        gas_used = 0
        eff_price = 0
        try:
            rc = rpc("eth_getTransactionReceipt", [h], timeout=15)
        except Exception:
            out["errors"] += 1
            rc = None
        if rc:
            try:
                gas_used = int(rc.get("gasUsed") or "0x0", 16)
            except Exception:
                gas_used = 0
            ep = rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
            try:
                eff_price = int(ep, 16)
            except Exception:
                eff_price = 0
            for lg in (rc.get("logs") or []):
                tp = lg.get("topics") or []
                if len(tp) < 3 or (tp[0] or "").lower() != TRANSFER_TOPIC:
                    continue
                try:
                    val = int(lg.get("data") or "0x0", 16)
                except Exception:
                    continue
                a = (lg.get("address") or "").lower()
                frm_a = "0x" + (tp[1] or "")[-40:].lower()
                to_a = "0x" + (tp[2] or "")[-40:].lower()
                if to_a == EARNER:
                    deltas[a] = deltas.get(a, 0) + val
                if frm_a == EARNER:
                    deltas[a] = deltas.get(a, 0) - val
        tokens.update(deltas.keys())
        rows.append({"tx": tx, "hash": h, "bn": bn, "deltas": deltas,
                     "gas_used": gas_used, "eff_price": eff_price})

    dec_known = state.setdefault("decimals", {})
    decimals = {}
    for t in tokens:
        if t in dec_known:
            decimals[t] = int(dec_known[t])
            continue
        d = 18
        try:
            res = rpc("eth_call", [{"to": t, "data": "0x313ce567"}, "latest"], timeout=10)
            if res and res != "0x":
                d = int(res, 16)
        except Exception:
            pass
        decimals[t] = d
        dec_known[t] = d

    prices = llama_prices(set(tokens) | {WS})
    native_price = prices.get(WS) or WS_FALLBACK

    for row in rows:
        usd = 0.0
        for t, dv in row["deltas"].items():
            p = prices.get(t)
            if p is None:
                continue
            dec = decimals.get(t, 18)
            usd += dv / (10 ** dec) * p
        gas_usd = row["gas_used"] * row["eff_price"] / 1e18 * native_price
        row["net_usd"] = round(usd - gas_usd, 6)
        row["gas_usd"] = round(gas_usd, 6)

    for row in rows:
        tx = row["tx"]
        bn = row["bn"]
        data = tx.get("input")
        value = tx.get("value") or "0x0"
        try:
            gas_hex = hex(min(int(tx.get("gas") or "0x200000", 16), 12000000))
        except Exception:
            gas_hex = hex(6000000)
        sim_block = bn - 1 if bn > 0 else 0
        base = {"to": ROUTER, "data": data, "value": value, "gas": gas_hex}
        ok_e, ret_e, err_e = eth_call({**base, "from": EARNER}, sim_block)
        ok_o, ret_o, err_o = eth_call({**base, "from": OUR}, sim_block)
        same = bool(ok_e and ok_o and (ret_e or "").lower() == (ret_o or "").lower())
        in_cd = EARNER[2:].lower() in (data or "").lower()[10:]
        out["swaps_checked"] += 1
        out["earner_call_ok"] += int(ok_e)
        out["own_call_ok"] += int(ok_o)
        out["same_return"] += int(same)
        out["earner_in_calldata"] += int(in_cd)
        if err_o and len(out["revert_samples"]) < 5:
            out["revert_samples"].append({"tx": row["hash"], "side": "ours", "err": err_o[:120]})
        if err_e and len(out["revert_samples"]) < 5:
            out["revert_samples"].append({"tx": row["hash"], "side": "earner", "err": err_e[:120]})
        upper = row["net_usd"]
        contrib = 0.0
        if ok_e and ok_o and same and not in_cd and upper > 0:
            contrib = upper
            out["positive"] += 1
        out["opportunities"] += 1
        out["est_net_usd"] += contrib
        out["net_earner_usd"] += row["net_usd"]
        out["latest"].append({
            "tx": row["hash"],
            "block": bn,
            "net_usd": row["net_usd"],
            "gas_usd": row["gas_usd"],
            "earner_call_ok": ok_e,
            "own_call_ok": ok_o,
            "same_return": same,
            "earner_in_calldata": in_cd,
            "own_err": err_o[:120],
            "earner_err": err_e[:120],
        })

    out["est_net_usd"] = round(out["est_net_usd"], 6)
    out["net_earner_usd"] = round(out["net_earner_usd"], 6)
    out["native_price_usd"] = native_price
    state["cursor"] = end + 1
    return out

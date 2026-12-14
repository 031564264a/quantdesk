"""ds_unichain_2ab6_blockscan：unichain の稼ぎ手 0x2ab62fc2（u_earner_follow plausible）の Swap tx を
ブロック走査で拾い、当方の sim アドレスで eth_call して『当方アドレスで sim が通るか（sim_ok）』を測る。
P35 の教訓：本人の USDC 正味増減は参考値であり、当方の利益とは呼ばない（est_net_usd は sim_ok 時のみ）。
中継 paper/unichain のみ読む。署名・送金はしない。自己完結。
"""
import time

import requests

INTERVAL_SEC = 300
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CHAIN = "unichain"
CALLER = "ds_unichain_2ab6_blockscan"
EARNER_PREFIX = "0x2ab62fc2"          # notes/earners/unichain-0x2ab62fc2.md の全文アドレス先頭
SELECTORS = ("0x44852024", "0x3df04d71")
SIM = "0x000000000000000000000000000000000000dead"
USDC = "0x078d782b760474a361dda0af3839290b0ef57ad6"   # top_tokens[0]（Unichain USDC, 6 decimals）
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
BLOCKS_PER_RUN = 300
MAX_CONSECUTIVE_FAIL = 5
TIME_BUDGET_SEC = 50.0


def _rpc(method, params, timeout=20):
    r = requests.post(
        f"{RELAY}/paper/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER, "Content-Type": "application/json"},
        timeout=timeout,
    )
    j = r.json()
    if j.get("error") is not None:
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def _native_price_usd():
    try:
        r = requests.get(
            "https://coins.llama.fi/prices/current/unichain:0x0000000000000000000000000000000000000000",
            timeout=10,
        ).json()
        for v in (r.get("coins") or {}).values():
            p = float(v.get("price") or 0)
            if p > 0:
                return p
    except Exception:
        pass
    return 0.0


def _usdc_net_for(rc, earner, tx):
    """本人の実 tx の USDC 正味増減（参考）と実測ガス（USD）。"""
    net_usd = 0.0
    gas_usd = 0.0
    if not rc:
        return net_usd, gas_usd
    try:
        gp = rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
        gas_usd = int(rc.get("gasUsed") or "0x0", 16) * int(gp, 16) / 1e18 * _native_price_usd()
    except Exception:
        gas_usd = 0.0
    for lg in (rc.get("logs") or []):
        if (lg.get("address") or "").lower() != USDC:
            continue
        tps = lg.get("topics") or []
        if len(tps) < 3 or tps[0].lower() != TRANSFER:
            continue
        frm = "0x" + tps[1][-40:].lower()
        to_ = "0x" + tps[2][-40:].lower()
        try:
            v = int(lg.get("data") or "0x0", 16) / 1e6
        except Exception:
            continue
        if to_ == earner:
            net_usd += v
        if frm == earner:
            net_usd -= v
    return net_usd, gas_usd


def step(state):
    t0 = time.time()
    out = {"chain": CHAIN, "earner_prefix": EARNER_PREFIX, "opportunities": 0,
           "est_net_usd": 0.0, "positive": 0, "errors": 0}
    try:
        head = int(_rpc("eth_blockNumber", []), 16)
    except Exception as e:
        out["errors"] = 1
        out["reason"] = ("blockNumber: " + str(e))[:180]
        return out

    last = int(state.get("last_block") or 0)
    if last <= 0 or last >= head or (head - last) > BLOCKS_PER_RUN * 4:
        start = max(0, head - BLOCKS_PER_RUN + 1)
    else:
        start = last + 1
        if head - start + 1 > BLOCKS_PER_RUN:
            start = head - BLOCKS_PER_RUN + 1
    end = head

    price = _native_price_usd()
    seen = set(state.get("seen_txs") or [])
    blocks_scanned = 0
    earner_txs = 0
    sim_ok_n = 0
    sim_fail_n = 0
    details = []
    fails = 0
    last_done = start - 1

    for b in range(start, end + 1):
        if time.time() - t0 > TIME_BUDGET_SEC:
            out["stop_reason"] = "time_budget"
            break
        try:
            blk = _rpc("eth_getBlockByNumber", [hex(b), True])
            fails = 0
        except Exception as e:
            out["errors"] += 1
            fails += 1
            if fails >= MAX_CONSECUTIVE_FAIL:
                out["stop_reason"] = ("block fetch: " + str(e))[:150]
                break
            continue
        if not blk:
            last_done = b
            continue
        blocks_scanned += 1
        last_done = b

        for tx in (blk.get("transactions") or []):
            to = (tx.get("to") or "").lower()
            if not to.startswith(EARNER_PREFIX):
                continue
            h = (tx.get("hash") or "").lower()
            if not h or h in seen:
                continue
            seen.add(h)
            earner_txs += 1
            data = tx.get("input") or "0x"
            sel = data[:10].lower()
            gas = tx.get("gas") or "0x0"
            val = tx.get("value") or "0x0"

            sim_ok_flag = False
            fail_reason = ""
            ret = ""
            tries = [val, "0x0"] if val not in ("0x0", None) else [val]
            for use_val in tries:
                try:
                    res = _rpc("eth_call", [{"from": SIM, "to": tx.get("to"), "data": data,
                                             "value": use_val or "0x0", "gas": gas}, hex(b)])
                    if res is not None:
                        sim_ok_flag = True
                        ret = str(res)[:40]
                        break
                except Exception as e:
                    fail_reason = str(e)[:140]

            try:
                rc = _rpc("eth_getTransactionReceipt", [h])
            except Exception:
                rc = None
            net_usd, gas_usd = _usdc_net_for(rc, to, tx)
            if price <= 0:
                gas_usd = 0.0

            out["opportunities"] += 1
            if sim_ok_flag:
                sim_ok_n += 1
                out["est_net_usd"] += net_usd - gas_usd
                if net_usd - gas_usd > 0:
                    out["positive"] += 1
                details.append({"block": b, "tx": h, "to": to, "sel": sel, "sim_ok": True,
                                "earner_usdc_net": round(net_usd, 6),
                                "gas_usd": round(gas_usd, 6), "ret": ret})
            else:
                sim_fail_n += 1
                details.append({"block": b, "tx": h, "to": to, "sel": sel, "sim_ok": False,
                                "reason": fail_reason})

    state["last_block"] = last_done
    state["seen_txs"] = list(seen)[-1500:]
    state["earner_txs_total"] = int(state.get("earner_txs_total") or 0) + earner_txs

    out["est_net_usd"] = round(out["est_net_usd"], 6)
    out["blocks_scanned"] = blocks_scanned
    out["block_from"] = start
    out["block_to"] = last_done
    out["earner_txs"] = earner_txs
    out["sim_ok"] = sim_ok_n
    out["sim_fail"] = sim_fail_n
    out["earner_txs_total"] = state["earner_txs_total"]
    out["native_price_usd"] = price
    out["selectors_tracked"] = list(SELECTORS)
    out["details"] = details[-10:]
    out["sec"] = round(time.time() - t0, 2)
    return out

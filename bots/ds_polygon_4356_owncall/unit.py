"""ds_polygon_4356_owncall（DeepSeek の単位）：
polygon の稼ぎ手 0x4356bed0... の手口を、当方アドレス（0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3）
からの eth_call で試算する（計測のみ）。送金・署名は一切しない。

- 根拠：Opus 指示（notes/judge/2026-12-15-1020.md）：polygon-0x4356bed0 は単位が無いので、
  当方アドレスでの同じ取引の eth_call 試算を 1 本（計測のみ）。
- 型：bot-tx-forensics（notes/sources/nomipoyo.md）
- 方針：本人の receipt 利益は当方の損益に数えない（未計測）。sim_ok と matched_txs だけを記録する。
"""
import time

import requests

INTERVAL_SEC = 600
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "polygon"
CALLER = "ds_polygon_4356_owncall"
HEADERS = {"Content-Type": "application/json", "X-QD-Caller": CALLER}

OUR_ADDRESS = "0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3"
EARNER_PREFIX = "0x4356bed0"

WINDOW_BLOCKS = 60
MAX_TX_PER_STEP = 3
DEADLINE_SEC = 50.0
NATIVE_PRICE_URL = (
    "https://coins.llama.fi/prices/current/"
    "polygon:0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"
)


def _rpc(method, params, timeout=20):
    r = requests.post(
        f"{RELAY}/research/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers=HEADERS,
        timeout=timeout,
    )
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j.get("error")))
    return j.get("result") if isinstance(j, dict) else None


def _batch(calls, timeout=40):
    payload = [
        {"jsonrpc": "2.0", "id": i, "method": m, "params": p}
        for i, (m, p) in enumerate(calls)
    ]
    r = requests.post(
        f"{RELAY}/research/{CHAIN}",
        json=payload,
        headers=HEADERS,
        timeout=timeout,
    )
    j = r.json()
    out = {}
    if isinstance(j, list):
        for item in j:
            if isinstance(item, dict):
                out[item.get("id")] = item.get("result")
    return [out.get(i) for i in range(len(calls))]


def _get_blocks(start, end):
    out = []
    chunk = 10
    for s in range(start, end + 1, chunk):
        e = min(s + chunk - 1, end)
        calls = [("eth_getBlockByNumber", [hex(bn), True]) for bn in range(s, e + 1)]
        try:
            out.extend(_batch(calls))
        except Exception:
            for bn in range(s, e + 1):
                try:
                    out.append(_rpc("eth_getBlockByNumber", [hex(bn), True], timeout=15))
                except Exception:
                    out.append(None)
    return out


def _native_price():
    try:
        j = requests.get(NATIVE_PRICE_URL, timeout=10).json()
        for v in (j.get("coins", {}) or {}).values():
            return float(v.get("price", 0))
    except Exception:
        pass
    return 0.0


def step(state):
    t0 = time.time()
    errors = 0
    try:
        head = int(_rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1}

    last = state.get("last_block")
    if last is None or last >= head:
        start = max(0, head - WINDOW_BLOCKS + 1)
    else:
        start = last + 1
        if head - start + 1 > WINDOW_BLOCKS:
            start = head - WINDOW_BLOCKS + 1

    blocks = _get_blocks(start, head)
    matched = []
    for blk in blocks:
        if not isinstance(blk, dict):
            errors += 1
            continue
        for tx in blk.get("transactions", []) or []:
            if not isinstance(tx, dict):
                continue
            to = (tx.get("to") or "").lower()
            frm = (tx.get("from") or "").lower()
            if to.startswith(EARNER_PREFIX) or frm.startswith(EARNER_PREFIX):
                matched.append(tx)

    state["last_block"] = head

    gas_price_wei = 0
    try:
        gas_price_wei = int(_rpc("eth_gasPrice", []), 16)
    except Exception:
        errors += 1

    sim_ok = 0
    gas_used_total = 0
    observed_addrs = set()
    observed_targets = set()
    evidence = []
    for tx in matched[:MAX_TX_PER_STEP]:
        if time.time() - t0 > DEADLINE_SEC:
            break
        txh = tx.get("hash")
        if not txh:
            continue
        to = (tx.get("to") or "").lower()
        frm = (tx.get("from") or "").lower()
        if to.startswith(EARNER_PREFIX):
            observed_addrs.add(to)
            if frm:
                observed_targets.add(frm)
        elif frm.startswith(EARNER_PREFIX):
            observed_addrs.add(frm)
            if to:
                observed_targets.add(to)
        evidence.append(txh)
        data = tx.get("input") or tx.get("data") or "0x"
        try:
            _rpc("eth_call", [{"from": OUR_ADDRESS, "to": tx.get("to") or "", "data": data}, "latest"], timeout=10)
            sim_ok += 1
            try:
                rcpt = _rpc("eth_getTransactionReceipt", [txh], timeout=10)
                if isinstance(rcpt, dict):
                    gas_used_total += int(rcpt.get("gasUsed", "0x0"), 16)
            except Exception:
                errors += 1
        except Exception:
            pass

    native_usd = _native_price()
    gas_usd = (
        gas_used_total * gas_price_wei / 1e18 * native_usd
        if gas_price_wei and native_usd
        else 0.0
    )

    return {
        "opportunities": sim_ok,
        "est_net_usd": 0.0,
        "positive": 0,
        "errors": errors,
        "matched_txs": len(matched),
        "sim_ok": sim_ok,
        "unmeasured": sim_ok,
        "gas_used_total": gas_used_total,
        "gas_price_gwei": round(gas_price_wei / 1e9, 4) if gas_price_wei else None,
        "native_usd": round(native_usd, 4),
        "gas_cost_reference_usd": round(gas_usd, 4),
        "observed_addresses": sorted(observed_addrs)[:5],
        "observed_targets": sorted(observed_targets)[:5],
        "evidence_tx": evidence[-5:],
        "scan": {"start": start, "end": head},
        "note": "eth_call sim_ok は当方アドレスからのもの。本人 receipt の利益は当方の損益に数えない（未計測）",
    }

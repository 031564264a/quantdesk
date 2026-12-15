"""ds_sonic_0c56_copy_swap: sonic 0x0c56... の swap を当方アドレスで eth_call 試算する（計測のみ）。"""
import json
import time

import requests

INTERVAL_SEC = 600
ENABLED = True

RELAY = "http://127.0.0.1:8545/paper/sonic"
CALLER = "ds_sonic_0c56_copy_swap"
OUR_ADDRESS = "0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3"

EARNER = "0x0c56d61464c626d57f5360c865c7bd1edcd09aa3"
CONTRACT = "0xe4ba08712c404042b8eefc3fdf3b603c977500df"
SELECTORS = ("0xc67fe489", "0xf59a7099")

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
NATIVE_PROXY = "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38"
CHUNK = 200
MAX_TXS = 6
DEADLINE_SEC = 50


def _rpc(method, params, timeout=8):
    resp = requests.post(
        RELAY,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    data = resp.json()
    if "error" in data:
        raise RuntimeError(str(data["error"])[:200])
    return data["result"]


def _hex_int(v):
    if v is None:
        return 0
    if isinstance(v, int):
        return v
    return int(v, 16)


def _padded(addr):
    return "0x" + "0" * 24 + addr.lower().replace("0x", "")


def _get_tx_hashes(start, end, errors):
    found = set()
    padded = _padded(EARNER)
    filters = [
        [TRANSFER, padded],
        [TRANSFER, None, padded],
    ]
    block = start
    while block <= end:
        stop = min(block + CHUNK - 1, end)
        for topics in filters:
            try:
                logs = _rpc("eth_getLogs", [{
                    "fromBlock": hex(block),
                    "toBlock": hex(stop),
                    "topics": topics,
                }])
                for lg in logs or []:
                    h = lg.get("transactionHash")
                    if h:
                        found.add(h.lower())
            except Exception:
                errors[0] += 1
        block = stop + 1
    return found


def _fetch_prices(tokens):
    tokens = sorted({t.lower() for t in tokens if t})
    if not tokens:
        return {}
    keys = [f"sonic:{t}" for t in tokens]
    url = "https://coins.llama.fi/prices/current/" + ",".join(keys)
    try:
        resp = requests.get(url, timeout=10)
        coins = resp.json().get("coins", {})
        out = {}
        for key, val in coins.items():
            addr = key.split(":", 1)[1].lower() if ":" in key else key.lower()
            price = val.get("price") if isinstance(val, dict) else None
            if price is not None:
                out[addr] = float(price)
        return out
    except Exception:
        return {}


def _decimals(token, state, errors):
    cache = state.setdefault("decimals", {})
    tok = token.lower()
    if tok in cache:
        return cache[tok]
    try:
        res = _rpc("eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"])
        dec = int(res, 16) if isinstance(res, str) and res not in ("", "0x") else 18
    except Exception:
        errors[0] += 1
        dec = None
    if dec is not None:
        cache[tok] = dec
    return dec


def _token_flows(receipt, who):
    flows = {}
    for lg in receipt.get("logs", []):
        topics = lg.get("topics") or []
        if len(topics) < 3 or (topics[0] or "").lower() != TRANSFER:
            continue
        frm = "0x" + topics[1][-40:].lower()
        to = "0x" + topics[2][-40:].lower()
        if frm != who and to != who:
            continue
        try:
            amount = int(lg.get("data", "0x0"), 16)
        except Exception:
            continue
        token = (lg.get("address") or "").lower()
        flow = flows.get(token, 0)
        if to == who:
            flow += amount
        if frm == who:
            flow -= amount
        flows[token] = flow
    return flows


def step(state):
    errors = [0]
    started = time.time()
    out = {
        "opportunities": 0,
        "est_net_usd": 0.0,
        "positive": 0,
        "errors": 0,
    }
    try:
        latest = _hex_int(_rpc("eth_blockNumber", []))
    except Exception:
        out["errors"] = 1
        return out
    previous = _hex_int(state.get("cursor_block", 0))
    if previous <= 0 or latest - previous > 2000:
        start = max(0, latest - 600)
    else:
        start = previous + 1
    end = latest
    if start > end:
        return out

    hashes = _get_tx_hashes(start, end, errors)
    txs = []
    for tx_hash in sorted(hashes):
        if len(txs) >= MAX_TXS or time.time() - started > DEADLINE_SEC:
            break
        try:
            tx = _rpc("eth_getTransactionByHash", [tx_hash])
        except Exception:
            errors[0] += 1
            continue
        if not tx or not tx.get("blockNumber"):
            continue
        if (tx.get("from") or "").lower() != EARNER:
            continue
        if (tx.get("to") or "").lower() != CONTRACT:
            continue
        calldata = (tx.get("input") or "").lower()
        if calldata[:10] not in SELECTORS:
            continue
        txs.append((tx_hash, tx))

    receipts = {}
    tokens = {NATIVE_PROXY}
    for tx_hash, tx in txs:
        try:
            rc = _rpc("eth_getTransactionReceipt", [tx_hash])
        except Exception:
            errors[0] += 1
            continue
        if not rc or _hex_int(rc.get("status")) != 1:
            continue
        receipts[tx_hash] = rc
        for lg in rc.get("logs", []):
            topics = lg.get("topics") or []
            if len(topics) >= 3 and (topics[0] or "").lower() == TRANSFER:
                tokens.add((lg.get("address") or "").lower())

    prices = _fetch_prices(tokens)
    native_price = prices.get(NATIVE_PROXY, 0.0)

    sim_ok = 0
    sim_revert = 0
    priced = 0
    earner_total = 0.0
    samples = []

    for tx_hash, tx in txs:
        rc = receipts.get(tx_hash)
        if rc is None:
            continue
        block_no = _hex_int(tx.get("blockNumber"))
        gas_used = _hex_int(rc.get("gasUsed"))
        effective_price = _hex_int(rc.get("effectiveGasPrice") or tx.get("gasPrice"))
        base_fee = None
        try:
            blk = _rpc("eth_getBlockByNumber", [hex(block_no), False])
            base_fee = _hex_int((blk or {}).get("baseFeePerGas"))
        except Exception:
            errors[0] += 1

        gas_usd = None
        if effective_price and native_price > 0:
            gas_usd = gas_used * effective_price / 1e18 * native_price

        flows = _token_flows(rc, EARNER)
        earner_net = 0.0
        all_priced = True
        for token, raw in flows.items():
            price = prices.get(token)
            dec = _decimals(token, state, errors)
            if price is None or dec is None:
                all_priced = False
                continue
            earner_net += raw / (10 ** dec) * price
        if flows and all_priced and gas_usd is not None:
            if (tx.get("from") or "").lower() == EARNER:
                earner_net -= _hex_int(tx.get("value")) / 1e18 * native_price
            earner_net -= gas_usd
            priced += 1
            earner_total += earner_net

        call_obj = {
            "from": OUR_ADDRESS,
            "to": tx.get("to"),
            "data": tx.get("input"),
        }
        value = _hex_int(tx.get("value"))
        if value > 0:
            call_obj["value"] = hex(value)
        ok = False
        revert_reason = None
        try:
            _rpc("eth_call", [call_obj, hex(max(0, block_no - 1))])
            ok = True
            sim_ok += 1
        except Exception as exc:
            sim_revert += 1
            revert_reason = str(exc)[:160]

        samples.append({
            "tx": tx_hash,
            "block": block_no,
            "selector": (tx.get("input") or "")[:10],
            "sim_ok": ok,
            "revert_reason": revert_reason,
            "gas_used": gas_used,
            "effective_gas_price_gwei": round(effective_price / 1e9, 6) if effective_price else None,
            "block_base_fee_gwei": round(base_fee / 1e9, 6) if base_fee else None,
            "gas_usd": round(gas_usd, 6) if gas_usd is not None else None,
            "priced": all_priced and gas_usd is not None,
            "earner_net_usd_separate": round(earner_net, 6) if all_priced and gas_usd is not None else None,
            "our_delta_usd": None,
        })
        if time.time() - started > DEADLINE_SEC:
            break

    state["cursor_block"] = latest
    out.update({
        "opportunities": len(samples),
        "est_net_usd": 0.0,
        "positive": 0,
        "errors": errors[0],
        "observed_txs": len(txs),
        "sim_ok": sim_ok,
        "sim_revert": sim_revert,
        "priced_txs": priced,
        "earner_net_usd_separate": round(earner_total, 6) if priced else None,
        "our_delta_usd": None,
        "samples": samples[:5],
        "window": [start, end],
        "elapsed_sec": round(time.time() - started, 2),
    })
    return out

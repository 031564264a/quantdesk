"""ds_scout_liq_aave_sonic（scout）: Sonic の Aave v3 互換プールの清算(LiquidationCall)を research レーンで読み、
清算で繰り返し稼いでいる liquidator を集計して返す。送信・署名・鍵・ファイル操作は一切しない。
利益＝receipt 内の liquidator 宛 ERC20 純増×api.llama.fi の価格 − 実測ガス(wS 価格換算)。"""
import json

import requests
from eth_abi import decode as abi_decode

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CHAIN = "sonic"
CALLER = "ds_scout_liq_aave_sonic"
# Aave v3 LiquidationCall(address,address,address,uint256,uint256,address,bool)
TOPIC_LIQ = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"
# ERC20 Transfer(address,address,uint256)
TOPIC_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WS = "0x039e2fb66102314ce7b64ce5ce3e48bc019155c1"  # Wrapped Sonic（ガス代の USD 換算に使う）
WINDOW = 1200
MAX_RECEIPTS = 12


def _rpc(method, params):
    r = requests.post(f"{RELAY}/research/{CHAIN}", headers={"X-QD-Caller": CALLER},
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=25)
    j = r.json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def _prices(addrs):
    if not addrs:
        return {}
    coins = ",".join(f"{CHAIN}:{a.lower()}" for a in addrs)
    try:
        j = requests.get(f"https://coins.llama.fi/prices/current/{coins}", timeout=15).json()
        return {k.split(":")[-1].lower(): v.get("price") for k, v in j.get("coins", {}).items()}
    except Exception:  # noqa: BLE001
        return {}


def _decimals(tok, cache):
    t = tok.lower()
    if t in cache:
        return cache[t]
    try:
        res = _rpc("eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"])
        d = int(res, 16)
        cache[t] = d if 0 < d <= 36 else 18
    except Exception:  # noqa: BLE001
        cache[t] = 18
    return cache[t]


def step(state):
    errors = 0
    try:
        latest = int(_rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        return {"errors": 1, "earners": [], "note": "sonic の head を読めず。次回再試行。"}
    start = state.get("last_block") or (latest - WINDOW)
    if latest - start > 20 * WINDOW:
        start = latest - WINDOW
    if start >= latest:
        start = latest - WINDOW
    to = latest
    state["last_block"] = to
    try:
        logs = _rpc("eth_getLogs", [{"fromBlock": hex(start), "toBlock": hex(to), "topics": [TOPIC_LIQ]}]) or []
    except Exception:  # noqa: BLE001
        return {"errors": errors + 1, "earners": [],
                "scanned": {"chain": CHAIN, "from": start, "to": to, "logs": 0},
                "note": "getLogs 失敗（範囲過大か research 容量）。次回は窓を短くして再試行。"}

    fund = {}
    for lg in logs[:MAX_RECEIPTS]:
        try:
            txh = lg["transactionHash"]
            data = bytes.fromhex(lg["data"][2:])
            _dtc, _lca, liquidator, _recv = abi_decode(["uint256", "uint256", "address", "bool"], data)
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        f = fund.setdefault(liquidator, {"n": 0, "txs": [], "pool": lg.get("address", ""),
                                         "collateral_in": {}, "debt_out": {}, "gas_wei": 0})
        f["n"] += 1
        if len(f["txs"]) < 3:
            f["txs"].append(txh)
        try:
            rcpt = _rpc("eth_getTransactionReceipt", [txh])
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not rcpt:
            continue
        liq = liquidator.lower()
        for rl in rcpt.get("logs", []):
            tp = rl.get("topics") or []
            if len(tp) < 3 or tp[0].lower() != TOPIC_TRANSFER:
                continue
            try:
                val = int(rl["data"], 16)
            except Exception:  # noqa: BLE001
                continue
            frm = "0x" + tp[1][-40:]
            to_a = "0x" + tp[2][-40:]
            tok = rl["address"]
            if to_a.lower() == liq:
                f["collateral_in"][tok] = f["collateral_in"].get(tok, 0) + val
            if frm.lower() == liq:
                f["debt_out"][tok] = f["debt_out"].get(tok, 0) + val
        try:
            f["gas_wei"] += int(rcpt["gasUsed"], 16) * int(rcpt.get("effectiveGasPrice", "0x0"), 16)
        except Exception:  # noqa: BLE001
            errors += 1

    toks = {WS}
    for f in fund.values():
        toks.update(f["collateral_in"].keys())
        toks.update(f["debt_out"].keys())
    px = _prices(toks)
    ws_px = px.get(WS.lower()) or 0.0
    dec_cache = {}
    earners = []
    for addr, f in fund.items():
        gain = 0.0
        for tok, raw in f["collateral_in"].items():
            p = px.get(tok.lower())
            if p:
                gain += raw / (10 ** _decimals(tok, dec_cache)) * p
        cost = 0.0
        for tok, raw in f["debt_out"].items():
            p = px.get(tok.lower())
            if p:
                cost += raw / (10 ** _decimals(tok, dec_cache)) * p
        gas_usd = (f["gas_wei"] / 1e18) * ws_px if ws_px else 0.0
        profit = gain - cost - gas_usd
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": f["pool"],
            "method": "清算(LiquidationCall)の liquidator。利益＝receipt の liquidator 宛 ERC20 純増×llama 価格 − 実測ガス(wS換算)",
            "count_24h": f["n"],
            "est_profit_usd_24h": round(profit, 4),
            "gas_usd_avg": round(gas_usd / max(f["n"], 1), 6),
            "speed_race": "unknown",
            "evidence_tx": f["txs"][:2],
        })
    earners.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]
    return {
        "errors": errors,
        "earners": earners,
        "scanned": {"chain": CHAIN, "from": start, "to": to, "logs": len(logs),
                    "sampled": min(len(logs), MAX_RECEIPTS)},
        "note": ("Sonic の Aave v3 互換 LiquidationCall(標準 topic) を research レーンで読み、liquidator を集計。"
                 "利益は liquidator 宛 ERC20 純増×api.llama.fi 価格−実測ガス(wS 価格)。"
                 "count_24h は観測窓内の回数（24h 換算していない）。送信・署名はしない。"),
    }

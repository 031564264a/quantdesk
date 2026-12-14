"""ds_scout_liq_katana（調査単位）：Katana・Worldchain・Flare の清算イベントを research レーンで読み、
繰り返し清算して利益を出しているアドレスを earners として返す。自己完結・送信も署名もしない。
"""
import json

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True
NAME = "ds_scout_liq_katana"
RELAY = "http://127.0.0.1:8545"
HEADERS = {"X-QD-Caller": NAME, "Content-Type": "application/json"}
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
LLAMA = "https://coins.llama.fi/prices/current/"
DEXS = "https://api.dexscreener.com/latest/dex/tokens/"
SIGS = [
    "LiquidationCall(address,address,address,uint256,uint256,address,bool)",
    "AbsorbDebt(address,address,uint256,uint256)",
    "Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256)",
]
CHAINS = [("katana", 1.0), ("worldchain", 2.0), ("flare", 1.8)]
LLAMA_CHAIN = {"katana": "katana", "worldchain": "worldchain", "flare": "flare"}
WRAPPED = {
    "katana": "0x4200000000000000000000000000000000000006",
    "worldchain": "0x4200000000000000000000000000000000000006",
    "flare": "0x1d80c49bbbcd1c0911346656b529df9e5c2f783d",
}
WINDOW = 2000
MAX_TX = 12


def topic0(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


def rpc(chain, method, params, timeout=25):
    r = requests.post(f"{RELAY}/research/{chain}",
                      data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}),
                      headers=HEADERS, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j.get("error"))[:120])
    return j.get("result")


def llama_prices(chain, tokens):
    if not tokens:
        return {}
    c = LLAMA_CHAIN.get(chain, chain)
    keys = [f"{c}:{t}" for t in tokens[:40]]
    try:
        j = requests.get(LLAMA + ",".join(keys), timeout=20).json()
    except Exception:  # noqa: BLE001
        return {}
    coins = j.get("coins") or {}
    return {t: coins[f"{c}:{t}"] for t in tokens[:40] if f"{c}:{t}" in coins}


def dex_price(token):
    try:
        j = requests.get(DEXS + token, timeout=15).json()
    except Exception:  # noqa: BLE001
        return 0.0
    best, liq_best = 0.0, -1.0
    for p in (j.get("pairs") or []):
        try:
            pr = float(p.get("priceUsd") or 0)
        except Exception:  # noqa: BLE001
            continue
        if pr <= 0:
            continue
        if ((p.get("baseToken") or {}).get("address") or "").lower() != token:
            continue
        liq = float((p.get("liquidity") or {}).get("usd") or 0)
        if liq > liq_best:
            best, liq_best = pr, liq
    return best


def token_decimals(chain, token):
    try:
        return int(rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"]), 16)
    except Exception:  # noqa: BLE001
        return 18


def step(state):
    errors = 0
    obs = 0
    net_sum = 0.0
    positive = 0
    earners = []
    scanned = {}
    try:
        topics = [topic0(s) for s in SIGS]
    except Exception:  # noqa: BLE001
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [], "note": "keccak が使えず対象イベントを特定できない"}
    last = state.setdefault("last_block", {})
    for chain, bt in CHAINS:
        try:
            latest = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception:  # noqa: BLE001
            errors += 1
            scanned[chain] = {"error": "blockNumber"}
            continue
        started = max(int(last.get(chain, latest - WINDOW)) + 1, latest - WINDOW, 0)
        if started > latest:
            started = max(latest - WINDOW, 0)
        logs, used = None, started
        for lo in (started, max(latest - 199, 0)):
            try:
                logs = rpc(chain, "eth_getLogs", [{"fromBlock": hex(lo), "toBlock": hex(latest),
                                                   "topics": [topics]}]) or []
                used = lo
                break
            except Exception:  # noqa: BLE001
                logs = None
        if logs is None:
            errors += 1
            scanned[chain] = {"from": started, "to": latest, "error": "getLogs"}
            last[chain] = latest
            continue
        last[chain] = latest
        span = max(latest - used + 1, 1)
        factor = min(86400.0 / (span * bt), 50.0)
        txs, seen = [], set()
        for lg in logs:
            h = lg.get("transactionHash")
            if h and h not in seen:
                seen.add(h)
                txs.append(h)
        obs += len(txs)
        flows = {}
        for h in txs[-MAX_TX:]:
            try:
                rc = rpc(chain, "eth_getTransactionReceipt", [h])
            except Exception:  # noqa: BLE001
                errors += 1
                continue
            if not rc:
                continue
            who = (rc.get("from") or "").lower()
            to = (rc.get("to") or "").lower()
            if not who:
                continue
            f = flows.get((who, to))
            if f is None:
                f = {"txs": [], "n": 0, "net": {}, "gas": 0.0}
                flows[(who, to)] = f
            f["n"] += 1
            if len(f["txs"]) < 2:
                f["txs"].append(h)
            for lg in (rc.get("logs") or []):
                tp = lg.get("topics") or []
                if len(tp) < 3 or (tp[0] or "").lower() != TRANSFER:
                    continue
                try:
                    v = int(lg.get("data") or "0x0", 16)
                except Exception:  # noqa: BLE001
                    continue
                a = "0x" + (tp[1] or "")[-40:].lower()
                b = "0x" + (tp[2] or "")[-40:].lower()
                tok = (lg.get("address") or "").lower()
                if b == who:
                    f["net"][tok] = f["net"].get(tok, 0) + v
                elif a == who:
                    f["net"][tok] = f["net"].get(tok, 0) - v
            try:
                gu = int(rc.get("gasUsed") or "0x0", 16)
                gp = int(rc.get("effectiveGasPrice") or "0x0", 16)
                f["gas"] += gu * gp / 1e18
            except Exception:  # noqa: BLE001
                pass
        if not flows:
            scanned[chain] = {"from": used, "to": latest, "logs": len(logs), "txs": 0,
                              "factor": round(factor, 3)}
            continue
        tokens = set()
        for f in flows.values():
            tokens.update(f["net"].keys())
        tokens.discard("")
        pr = llama_prices(chain, sorted(tokens))
        wt = WRAPPED.get(chain, "")
        native_price = 0.0
        if wt:
            info = llama_prices(chain, [wt]).get(wt) or {}
            try:
                native_price = float(info.get("price") or 0.0)
            except Exception:  # noqa: BLE001
                native_price = 0.0
            if native_price <= 0:
                native_price = dex_price(wt)
        for t in [x for x in tokens if x not in pr][:6]:
            p = dex_price(t)
            if p > 0:
                pr[t] = {"price": p, "decimals": token_decimals(chain, t)}
        for (who, to), f in flows.items():
            usd = 0.0
            unpriced = 0
            for tok, amt in f["net"].items():
                info = pr.get(tok)
                if not info:
                    unpriced += 1
                    continue
                try:
                    dec = int(info.get("decimals", 18))
                    p = float(info.get("price") or 0.0)
                except Exception:  # noqa: BLE001
                    unpriced += 1
                    continue
                usd += amt / (10 ** dec) * p
            gas_usd = f["gas"] * native_price
            profit = usd - gas_usd
            net_sum += profit
            if profit > 0:
                positive += 1
            earners.append({
                "chain": chain,
                "address": who,
                "contract": to,
                "method": "清算(LiquidationCall/AbsorbDebt/Liquidate)を実行。利益＝receipt の ERC20 実 Transfer 純増×実価格−実測ガス",
                "count_24h": round(f["n"] * factor, 1),
                "est_profit_usd_24h": round(profit * factor, 4),
                "gas_usd_avg": round(gas_usd / max(f["n"], 1), 6),
                "speed_race": "unknown",
                "evidence_tx": f["txs"],
                "gas_priced": bool(native_price > 0),
                "unpriced_tokens": unpriced,
            })
        scanned[chain] = {"from": used, "to": latest, "logs": len(logs), "txs": len(txs),
                          "factor": round(factor, 3)}
    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)
    return {
        "errors": errors,
        "opportunities": obs,
        "est_net_usd": round(net_sum, 6),
        "positive": positive,
        "earners": earners[:10],
        "scanned": scanned,
        "note": ("research レーンの Katana/Worldchain/Flare で Aave v3・Comet・Morpho の清算系イベント"
                 "（topic0 は署名から keccak で算出）を拾い、送信者=清算人の実 Transfer 純増×実価格−実測ガスで"
                 "利益を出す。est_net_usd は観測窓の合計、24h 換算は earners の count_24h/est_profit_usd_24h"
                 "（係数 factor を scanned に記載、上限 50）。価格の取れないトークンは数えず unpriced_tokens に"
                 "件数を出す。送信・署名はしない。"),
    }

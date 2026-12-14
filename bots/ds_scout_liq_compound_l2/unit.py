"""ds_scout_liq_compound_l2: L2 の Compound v2 系フォーク（Moonwell など）の清算者を調べる scout。

- 中継の research レーンだけを読む（署名・送信・鍵は一切しない）。
- LiquidateBorrow(address,address,uint256,address,uint256) の topic0 を Crypto.Hash で算出し、
  アドレスを絞らず getLogs で拾う（イベントを出した cToken が担保市場）。
- 利益＝seizeTokens × exchangeRateStored()/1e18 → underlying 実単位 × DefiLlama 実価格 × 清算ボーナス 8/108
  − 実測ガス（gasUsed × effectiveGasPrice × ネイティブ価格）。
- 24h 合計は state.hist の実測（履歴が 24h 未満なら下限）。tx ハッシュで二重計上を防ぐ。
- 同じ借り手を同じ窓で 2 人以上が清算していれば speed_race=yes、それ以外 unknown（割り込みはしない）。
自己完結。バッチ（配列）の JSON-RPC は送らない。
"""
import time

import eth_abi
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1500
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_liq_compound_l2"
HEADERS = {"X-QD-Caller": CALLER}
LANE = "research"

LIQ_SIG = "LiquidateBorrow(address,address,uint256,address,uint256)"
CHAINS = {
    "base": {"chunk": 1000, "chunks": 2, "cg": "ethereum"},
    "optimism": {"chunk": 1000, "chunks": 2, "cg": "ethereum"},
    "moonbeam": {"chunk": 400, "chunks": 2, "cg": "moonbeam"},
}
BONUS = 8.0 / 108.0
MAX_RECEIPTS = 12
MAX_CALLS = 8
DEADLINE = 45.0


def _khex(data: bytes) -> str:
    k = keccak.new(digest_bits=256)
    k.update(data)
    return k.hexdigest()


def selector(sig: str) -> str:
    return "0x" + _khex(sig.encode())[:8]


TOPIC_LIQ = "0x" + _khex(LIQ_SIG.encode())


def rpc(chain: str, method: str, params: list):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    r = requests.post(f"{RELAY}/{LANE}/{chain}", json=body, headers=HEADERS, timeout=15)
    j = r.json()
    if not isinstance(j, dict):
        raise RuntimeError("bad relay response")
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:100])
    return j.get("result")


def eth_call(chain: str, to: str, data: str):
    return rpc(chain, "eth_call", [{"to": to, "data": data}, "latest"])


def step(state: dict) -> dict:
    t0 = time.time()
    errors = 0
    detail = []
    hist = state.setdefault("hist", {})
    meta = state.setdefault("meta", {})
    race = state.setdefault("race", {})
    seen = state.setdefault("seen", {})
    now = int(time.time())

    try:
        relay = requests.get(f"{RELAY}/", headers=HEADERS, timeout=10).json()
        present = set(relay.get("chains") or [])
    except Exception:  # noqa: BLE001
        present = set()

    scanned, liqs, tx_chain = {}, [], {}
    for chain, cfg in CHAINS.items():
        if present and chain not in present:
            scanned[chain] = {"skipped": "relay に無い"}
            continue
        try:
            latest = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception as exc:  # noqa: BLE001
            errors += 1
            detail.append(f"{chain}:blockNumber:{str(exc)[:80]}")
            continue
        nlogs = 0
        for i in range(cfg["chunks"]):
            to_b = latest - i * cfg["chunk"]
            from_b = to_b - cfg["chunk"] + 1
            if from_b < 0 or time.time() - t0 > DEADLINE:
                break
            try:
                logs = rpc(chain, "eth_getLogs", [{"fromBlock": hex(from_b), "toBlock": hex(to_b),
                                                  "topics": [TOPIC_LIQ]}]) or []
            except Exception as exc:  # noqa: BLE001
                errors += 1
                detail.append(f"{chain}:logs:{from_b}-{to_b}:{str(exc)[:80]}")
                continue
            nlogs += len(logs)
            for lg in logs:
                topics = lg.get("topics") or []
                if len(topics) < 4:
                    continue
                txh = (lg.get("transactionHash") or "").lower()
                if txh and txh in seen:
                    continue
                try:
                    _repay, seize = eth_abi.decode(["uint256", "uint256"],
                                                   bytes.fromhex((lg.get("data") or "0x")[2:]))
                except Exception:  # noqa: BLE001
                    continue
                if seize <= 0:
                    continue
                liqs.append({"chain": chain,
                             "liquidator": "0x" + topics[1][-40:].lower(),
                             "borrower": "0x" + topics[2][-40:].lower(),
                             "ctoken": "0x" + topics[3][-40:].lower(),
                             "seize": seize, "tx": txh, "ts": now})
                if txh:
                    tx_chain[txh] = chain
                    seen[txh] = now
        scanned[chain] = {"from": latest - cfg["chunk"] * cfg["chunks"] + 1, "to": latest, "logs": nlogs}

    for k in [k for k, v in seen.items() if v <= now - 86400]:
        seen.pop(k, None)

    tx_counts = {}
    for l in liqs:
        if l["tx"]:
            tx_counts[l["tx"]] = tx_counts.get(l["tx"], 0) + 1

    native_price = {}
    try:
        ids = ",".join("coingecko:" + c for c in sorted({c["cg"] for c in CHAINS.values()}))
        j = requests.get(f"https://coins.llama.fi/prices/current/{ids}?searchWidth=4h", timeout=15).json()
        for k, v in (j.get("coins") or {}).items():
            native_price[k.split(":", 1)[1]] = float(v.get("price") or 0)
    except Exception:  # noqa: BLE001
        errors += 1
        detail.append("llama:native")

    gas_by_tx, to_by_tx = {}, {}
    for txh in list(tx_chain)[:MAX_RECEIPTS]:
        if time.time() - t0 > DEADLINE:
            break
        chain = tx_chain[txh]
        try:
            rc = rpc(chain, "eth_getTransactionReceipt", [txh]) or {}
            gu = int(rc.get("gasUsed") or "0x0", 16)
            gp = int(rc.get("effectiveGasPrice") or rc.get("gasPrice") or "0x0", 16)
            gas_by_tx[txh] = gu * gp / 1e18 * native_price.get(CHAINS[chain]["cg"], 0.0)
            to_by_tx[txh] = (rc.get("to") or "").lower()
        except Exception as exc:  # noqa: BLE001
            errors += 1
            detail.append(f"{chain}:receipt:{txh[:10]}:{str(exc)[:60]}")

    calls = 0
    for l in liqs:
        key = f"{l['chain']}:{l['ctoken']}"
        info = meta.get(key)
        if info is None:
            info = {"underlying": None}
            if calls < MAX_CALLS and time.time() - t0 < DEADLINE:
                calls += 1
                try:
                    res = eth_call(l["chain"], l["ctoken"], selector("underlying()")) or "0x"
                    u = "0x" + res[-40:]
                    if len(res) >= 42 and int(u, 16) != 0:
                        info["underlying"] = u.lower()
                except Exception:  # noqa: BLE001
                    errors += 1
            meta[key] = info
        l["underlying"] = (info or {}).get("underlying")

    prices, decs = {}, {}
    coin_ids = sorted({f"{l['chain']}:{l['underlying']}" for l in liqs if l.get("underlying")})
    if coin_ids:
        try:
            url = "https://coins.llama.fi/prices/current/" + ",".join(coin_ids) + "?searchWidth=4h"
            j = requests.get(url, timeout=15).json()
            for k, v in (j.get("coins") or {}).items():
                prices[k.lower()] = float(v.get("price") or 0)
                decs[k.lower()] = int(v.get("decimals") or 18)
        except Exception:  # noqa: BLE001
            errors += 1
            detail.append("llama:tokens")

    rates, rate_calls = {}, 0
    for l in liqs:
        key = f"{l['chain']}:{l['ctoken']}"
        if key in rates:
            continue
        rates[key] = 0
        if rate_calls < MAX_CALLS and time.time() - t0 < DEADLINE:
            rate_calls += 1
            try:
                rates[key] = int(eth_call(l["chain"], l["ctoken"], selector("exchangeRateStored()")), 16)
            except Exception:  # noqa: BLE001
                errors += 1

    opportunities, net_sum, positive = 0, 0.0, 0
    for l in liqs:
        rate = rates.get(f"{l['chain']}:{l['ctoken']}", 0)
        u = l.get("underlying")
        if not rate or not u:
            continue
        pk = f"{l['chain']}:{u}"
        price = prices.get(pk, 0.0)
        if price <= 0:
            continue
        dec = decs.get(pk, 18)
        amt = l["seize"] * rate / 1e18 / (10 ** dec)
        g = gas_by_tx.get(l["tx"], 0.0) / max(1, tx_counts.get(l["tx"], 1))
        net = amt * price * BONUS - g
        opportunities += 1
        net_sum += net
        if net > 0:
            positive += 1
        key = f"{l['chain']}|{l['liquidator']}"
        rows = hist.setdefault(key, [])
        rows.append([l["ts"], round(net, 6), round(g, 6), l["tx"]])
        hist[key] = rows[-200:]

    by_borrower = {}
    for l in liqs:
        by_borrower.setdefault((l["chain"], l["borrower"]), set()).add(l["liquidator"])
    for (chain, _b), who in by_borrower.items():
        if len(who) > 1:
            for a in who:
                race[f"{chain}|{a}"] = "yes"

    cutoff = now - 86400
    earners = []
    for key, rows in list(hist.items()):
        keep = [r for r in rows if r[0] > cutoff]
        if keep:
            hist[key] = keep
        if not keep:
            continue
        chain, addr = key.split("|", 1)
        txs = [r[3] for r in keep if r[3]]
        earners.append({
            "chain": chain,
            "address": addr,
            "contract": to_by_tx.get(txs[-1], "") if txs else "",
            "method": "Compound v2 の liquidateBorrow(borrower, repayAmount, cTokenCollateral) で担保を seized（清算ボーナス 8/108）",
            "count_24h": len(keep),
            "est_profit_usd_24h": round(sum(r[1] for r in keep), 4),
            "gas_usd_avg": round(sum(r[2] for r in keep) / len(keep), 6),
            "speed_race": race.get(key, "unknown"),
            "evidence_tx": txs[-2:],
        })
    earners.sort(key=lambda e: -e["est_profit_usd_24h"])

    if len(meta) > 60:
        for k in list(meta)[:-60]:
            meta.pop(k, None)

    return {"opportunities": opportunities, "est_net_usd": round(net_sum, 6), "positive": positive,
            "errors": errors, "earners": earners[:10], "liqs_seen": len(liqs), "scanned": scanned,
            "error_detail": detail[:8], "sec": round(time.time() - t0, 2)}

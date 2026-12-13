"""ds_scout_liq_aave_wide（調査単位）：Aave v3 互換の清算を、既存 scout が触っていない wide のチェーンで拾い、繰り返し利益を出している清算者を earners として返す。research レーンで公開ログのみ読む。自己完結。"""
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_liq_aave_wide"
CHUNK = 900
WINDOW_MAX = CHUNK * 5

MARKETS = {
    "polygon":   "0x794a61358D6845594F94dc1DB02A252b5b4814aD",
    "gnosis":    "0xb50201558B00496A145fE76f7424749556E000e8",
    "scroll":    "0x11fC0c2A5d2Cfc4AAEDe5c1F8dDB76f4eAFd18F8",
    "bnb":       "0x6807dc923806fE8Bd134Ee09B85DD5b9E5CA1c99",
    "avalanche": "0x794a61358D6845594F94dc1DB02A252b5b4814aD",
}
BONUS = 0.07
WETH = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"


def _topic(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


LIQ = _topic("LiquidationCall(address,address,address,uint256,uint256,address,bool)")


def _rpc(chain, method, params):
    r = requests.post(
        f"{RELAY}/research/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=30,
    )
    return r.json()


def _eth_price():
    try:
        r = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{WETH}", timeout=10)
        pairs = [p for p in (r.json().get("pairs") or []) if p.get("priceUsd")]
        if pairs:
            best = max(pairs, key=lambda p: float(p.get("liquidity", {}).get("usd", 0) or 0))
            return float(best["priceUsd"])
    except Exception:
        pass
    return 1500.0


def _raw_to_usd(raw):
    if raw <= 0:
        return 0.0
    if raw >= 10**15:
        return raw / 1e18
    if raw >= 10**9:
        return raw / 1e6
    return raw / 1e18


def step(state):
    now = time.time()
    cutoff = now - 86400
    errors = 0
    scanned = {}
    logs_errors = {}
    seen = {}
    competition = {}
    eth_px = _eth_price()
    receipt_budget = 500

    for chain, pool in MARKETS.items():
        try:
            j = _rpc(chain, "eth_blockNumber", [])
            if "result" not in j:
                logs_errors[chain] = "blockNumber: " + str(j.get("error", {}))[:100]
                errors += 1
                continue
            head = int(j["result"], 16)
            last = state.setdefault("last_block", {}).get(chain)
            if last is None:
                from_block = max(0, head - CHUNK)
            else:
                from_block = last + 1
                if head - from_block > WINDOW_MAX:
                    from_block = head - CHUNK
            if from_block > head:
                from_block = head
            to_block = min(head, from_block + CHUNK - 1)

            logs_j = _rpc(chain, "eth_getLogs", [
                {
                    "address": pool,
                    "topics": [LIQ],
                    "fromBlock": hex(from_block),
                    "toBlock": hex(to_block),
                }
            ])
            if "result" not in logs_j:
                logs_errors[chain] = "getLogs: " + str(logs_j.get("error", {}))[:120]
                errors += 1
                continue

            state["last_block"][chain] = to_block
            logs = logs_j["result"]
            scanned[chain] = {"from": from_block, "to": to_block, "logs": len(logs)}

            for lg in logs:
                try:
                    data = lg.get("data", "")
                    if not data.startswith("0x") or len(data) < 2 + 64 * 4:
                        continue
                    h = data[2:]
                    debt_raw = int(h[0:64], 16)
                    liq_nib = h[128:192]
                    liquidator = "0x" + liq_nib[24:64]
                    if liquidator == "0x" + "0" * 40:
                        continue
                    topics = lg.get("topics", [])
                    user = "0x" + topics[3][26:] if len(topics) >= 4 else "?"
                    block_num = int(lg.get("blockNumber", "0x0"), 16)
                    txhash = lg.get("transactionHash", "")

                    if receipt_budget <= 0:
                        continue
                    receipt_budget -= 1
                    rec = _rpc(chain, "eth_getTransactionReceipt", [txhash])
                    rc = rec.get("result") if isinstance(rec, dict) else None
                    if not rc:
                        continue
                    gas_used = int(rc.get("gasUsed", "0x0") or "0x0", 16)
                    eff_gas = int(rc.get("effectiveGasPrice", "0x0") or "0x0", 16)
                    gas_wei = gas_used * eff_gas
                    tx_idx = int(rc.get("transactionIndex", "0x0") or "0x0", 16)

                    est = _raw_to_usd(debt_raw) * BONUS
                    gas_usd = (gas_wei / 1e18) * eth_px

                    key = (chain, liquidator.lower())
                    d = seen.setdefault(key, {
                        "contract": pool.lower(),
                        "count": 0,
                        "est_sum": 0.0,
                        "gas_list": [],
                        "txs": [],
                    })
                    d["count"] += 1
                    d["est_sum"] += est
                    d["gas_list"].append(gas_usd)
                    if txhash and len(d["txs"]) < 3:
                        d["txs"].append(txhash)

                    competition.setdefault((chain, user, block_num), []).append((liquidator.lower(), tx_idx))
                except Exception:
                    errors += 1
        except Exception as e:
            errors += 1
            logs_errors[chain] = f"exc: {e}"[:120]

    comp_addrs = set()
    for (chain, _user, _blk), entries in competition.items():
        if len(entries) >= 2:
            for (liq, _ti) in entries:
                comp_addrs.add((chain, liq))

    acc = state.setdefault("acc", {})
    for k in list(acc.keys()):
        acc[k]["entries"] = [e for e in acc[k]["entries"] if e[0] > cutoff]
        if not acc[k]["entries"]:
            del acc[k]

    for (chain, addr), d in seen.items():
        k = f"{chain}|{addr}"
        rec = acc.setdefault(k, {"contract": d["contract"], "entries": []})
        per = d["est_sum"] / max(1, d["count"])
        for i in range(d["count"]):
            g = d["gas_list"][i] if i < len(d["gas_list"]) else 0.0
            tx = d["txs"][i] if i < len(d["txs"]) else ""
            rec["entries"].append([now, per, g, tx])

    earners = []
    for k, rec in acc.items():
        if "|" not in k:
            continue
        chain, addr = k.split("|", 1)
        entries = rec["entries"]
        if len(entries) < 2:
            continue
        profit_sum = sum(e[1] for e in entries)
        gas_avg = sum(e[2] for e in entries) / max(1, len(entries))
        txs = [e[3] for e in entries if e[3]][:3]
        earners.append({
            "chain": chain,
            "address": addr,
            "contract": rec["contract"],
            "method": "Aave v3 Pool.liquidationCall を直接呼ぶ（EOA または清算者契約）",
            "count_24h": len(entries),
            "est_profit_usd_24h": round(profit_sum, 2),
            "gas_usd_avg": round(gas_avg, 4),
            "speed_race": "yes" if (chain, addr) in comp_addrs else "unknown",
            "evidence_tx": txs,
        })
    earners.sort(key=lambda x: (-x["est_profit_usd_24h"], -x["count_24h"]))
    earners = earners[:10]

    return {
        "opportunities": 0,
        "est_net_usd": 0.0,
        "positive": 0,
        "errors": errors,
        "earners": earners,
        "scanned": scanned,
        "logs_errors": logs_errors,
        "eth_usd": round(eth_px, 2),
        "events_chunk": sum(s.get("logs", 0) for s in scanned.values()),
        "scout_note": (
            "scout: count_24h は state に積んだ直近24hの件数。"
            " est_profit_usd_24h は debtToCover × 0.07（ボーナス中央）× 簡易 USD 化（18/6 桁の当て推量）。"
            " speed_race=yes は同一 user・同一 block を複数の清算者が争ったことを示す。"
            " 実額は担保/借入資産の価格と売り先スリッページで変わる。"
        ),
    }

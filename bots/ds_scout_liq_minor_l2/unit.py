"""ds_scout_liq_minor_l2（scout）：競争の少ない L2 で清算を繰り返す相手を探す。

research レーンで Aave v3 系の LiquidationCall と Compound V2 系の LiquidateBorrow を
topic0（コード内で keccak）だけで読み、tx.from ごとに清算回数・推定利益をまとめる。
利益＝清算人の実 ERC20 純増（decimals を eth_call で取り、llama の実価格で評価）−実測ガス。
価格の取れないトークンは数えないので利益は下限。バッチ要求は送らない（1件ずつ）。自己完結。
"""
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_liq_minor_l2"

LIQ_SIGS = [
    "LiquidationCall(address,address,address,uint256,uint256,address,bool)",
    "LiquidateBorrow(address,address,uint256,address,uint256)",
]
CHAINS = ["linea", "scroll", "mantle", "gnosis", "celo", "metis"]
LLAMA_CHAIN = {"linea": "linea", "scroll": "scroll", "mantle": "mantle",
               "gnosis": "gnosis", "celo": "celo", "metis": "metis"}
NATIVE_CG = {"linea": "ethereum", "scroll": "ethereum", "mantle": "mantle",
             "gnosis": "xdai", "celo": "celo", "metis": "metis-token"}

WINDOW = 250
MAX_TX_CHAIN = 8
MAX_TX_TOTAL = 30
DEC_SEL = "0x313ce567"


def topic0(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode("utf-8"))
    return "0x" + k.hexdigest()


LIQ_TOPICS = [topic0(s) for s in LIQ_SIGS]
TRANSFER_TOPIC = topic0("Transfer(address,address,uint256)")


def rpc(chain, method, params):
    r = requests.post(
        f"{RELAY}/research/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER}, timeout=25).json()
    if not isinstance(r, dict):
        raise RuntimeError("bad response")
    if "error" in r:
        raise RuntimeError(str(r["error"])[:160])
    return r.get("result")


def llama(keys):
    out = {}
    keys = [k for k in dict.fromkeys(keys) if k]
    for i in range(0, len(keys), 40):
        try:
            r = requests.get(
                "https://coins.llama.fi/prices/current/" + ",".join(keys[i:i + 40]),
                timeout=20).json()
            for k, v in (r.get("coins") or {}).items():
                p = v.get("price")
                if p:
                    out[k] = float(p)
        except Exception:
            pass
    return out


def decimals_of(chain, tok, cache):
    key = f"{chain}:{tok}"
    if key in cache:
        return cache[key]
    try:
        res = rpc(chain, "eth_call", [{"to": tok, "data": DEC_SEL}, "latest"])
        dec = int(res, 16)
        if dec < 0 or dec > 36:
            dec = 18
    except Exception:
        dec = 18
    cache[key] = dec
    return dec


def net_deltas(receipt, who):
    who = who.lower()
    d = {}
    for lg in receipt.get("logs") or []:
        t = lg.get("topics") or []
        if len(t) < 3 or (t[0] or "").lower() != TRANSFER_TOPIC:
            continue
        try:
            frm = "0x" + t[1][-40:].lower()
            to = "0x" + t[2][-40:].lower()
            data = lg.get("data") or "0x"
            amt = int(data, 16) if len(data) > 2 else 0
        except Exception:
            continue
        tok = (lg.get("address") or "").lower()
        if not tok:
            continue
        if to == who:
            d[tok] = d.get(tok, 0) + amt
        if frm == who:
            d[tok] = d.get(tok, 0) - amt
    return d


def step(state):
    t0 = time.time()
    errors = []
    dec_cache = state.setdefault("decimals", {})
    native_usd = state.setdefault("native_usd", {})
    acc = state.setdefault("earners", {})
    last = state.setdefault("last_block", {})

    need_native = [f"coingecko:{NATIVE_CG[c]}" for c in CHAINS
                   if c in NATIVE_CG and c not in native_usd]
    if need_native:
        pr = llama(need_native)
        for c in CHAINS:
            cg = NATIVE_CG.get(c)
            if cg and f"coingecko:{cg}" in pr:
                native_usd[c] = pr[f"coingecko:{cg}"]

    tx_found = 0
    tx_done = 0

    for chain in CHAINS:
        if time.time() - t0 > 45:
            break
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception as e:
            errors.append(f"{chain}:head:{str(e)[:100]}")
            continue
        prev = last.get(chain)
        frm = max(head - WINDOW, (prev + 1) if prev else 0)
        if frm > head:
            continue
        logs = None
        for win_frm in (frm, max(0, head - 50)):
            try:
                logs = rpc(chain, "eth_getLogs",
                           [{"fromBlock": hex(win_frm), "toBlock": hex(head),
                             "topics": [LIQ_TOPICS]}]) or []
                break
            except Exception as e:
                errors.append(f"{chain}:logs:{str(e)[:100]}")
                logs = None
        last[chain] = head
        if not logs:
            continue

        txs = {}
        for lg in logs:
            try:
                h = (lg.get("transactionHash") or "").lower()
                pool = (lg.get("address") or "").lower()
            except Exception:
                continue
            if h:
                txs.setdefault(h, {"pool": pool})
        tx_found += len(txs)

        per_chain = 0
        for h, meta in txs.items():
            if per_chain >= MAX_TX_CHAIN or tx_done >= MAX_TX_TOTAL:
                break
            if time.time() - t0 > 55:
                break
            per_chain += 1
            tx_done += 1
            try:
                tx = rpc(chain, "eth_getTransactionByHash", [h])
                if not tx:
                    continue
                sender = (tx.get("from") or "").lower()
                if not sender:
                    continue
                rc = rpc(chain, "eth_getTransactionReceipt", [h])
                if not rc:
                    continue
            except Exception as e:
                errors.append(f"{chain}:tx:{str(e)[:100]}")
                continue

            slug = LLAMA_CHAIN.get(chain)
            d = net_deltas(rc, sender)
            keys = []
            for tok, amt in d.items():
                if amt != 0 and slug:
                    keys.append(f"{slug}:{tok}")
            prices = llama(keys) if keys else {}
            gross = 0.0
            for tok, amt in d.items():
                if amt == 0 or not slug:
                    continue
                p = prices.get(f"{slug}:{tok}")
                if not p:
                    continue
                dec = decimals_of(chain, tok, dec_cache)
                gross += amt / (10 ** dec) * p

            gas_usd = 0.0
            try:
                gu = int(rc.get("gasUsed") or "0x0", 16)
                gp = int(rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
                gas_usd = gu * gp / 1e18 * native_usd.get(chain, 0.0)
            except Exception:
                pass

            net = gross - gas_usd
            key = f"{chain}|{sender}"
            e = acc.setdefault(key, {
                "chain": chain, "address": sender, "contract": meta.get("pool", ""),
                "count": 0, "profit": 0.0, "gas": 0.0, "txs": []})
            e["count"] += 1
            e["profit"] += net
            e["gas"] += gas_usd
            if meta.get("pool"):
                e["contract"] = meta["pool"]
            if h not in e["txs"]:
                e["txs"] = (e["txs"] + [h])[-3:]

    if len(acc) > 60:
        keep = sorted(acc.items(), key=lambda kv: kv[1]["profit"], reverse=True)[:60]
        acc.clear()
        acc.update(dict(keep))

    earners = []
    for e in sorted(acc.values(), key=lambda x: x["profit"], reverse=True)[:10]:
        earners.append({
            "chain": e["chain"],
            "address": e["address"],
            "contract": e.get("contract", ""),
            "method": "清算(LiquidationCall/LiquidateBorrow)を繰り返す清算人。利益＝receipt の清算人宛 ERC20 純増（decimals+llama 実価格）−実測ガス",
            "count_24h": e["count"],
            "est_profit_usd_24h": round(e["profit"], 6),
            "gas_usd_avg": round(e["gas"] / max(1, e["count"]), 8),
            "speed_race": "unknown",
            "evidence_tx": e["txs"][-2:],
        })

    positive = sum(1 for e in earners if e["est_profit_usd_24h"] > 0)
    step_profit = sum(e["est_profit_usd_24h"] for e in earners if e["est_profit_usd_24h"] > 0)

    return {
        "earners": earners,
        "chains": CHAINS,
        "tx_found": tx_found,
        "tx_checked": tx_done,
        "opportunities": tx_found,
        "est_net_usd": round(step_profit, 6),
        "positive": positive,
        "errors": len(errors),
        "error_detail": errors[-8:],
        "note": "競争の少ない L2（linea/scroll/mantle/gnosis/celo/metis）の Aave v3 系・Compound V2 系の清算を topic0 だけで読み、清算人を集計。利益は decimals+llama の実価格で評価し実測ガスを引く下限。バッチ要求は送らない。",
    }

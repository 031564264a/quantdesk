"""ds_scout_l2_liq_aave（scout）：L2 の Aave v3 プールの清算（LiquidationCall）を research レーンで読み、
同じ liquidator が繰り返し利益を出しているかを earners として返す。読み取りのみ・自己完結。

fix（Opus 判定 2026-12-14 09:14）：自分のフォルダに state.json を書かない（qdbot に書き込み権が無く
PermissionError になっていた）。状態は runner が渡す state(dict) にだけ持つ。getLogs はチェーンの上限で
分割し、レーン負荷を抑えるため INTERVAL_SEC=1800。利益＝担保の受け取り×実価格 − 肩代わりした債務×実価格
− 実測ガス（receipt の gasUsed×effectiveGasPrice×ネイティブ価格）。価格の取れないトークンを含む清算は
数えない（＝利益は下限）。割り込み（サンドイッチ・フロントラン）はしない。
"""
import time

import requests
from eth_abi import decode as abi_decode

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_l2_liq_aave"
LIQ_TOPIC = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"
ETH_ID = "ethereum:0x0000000000000000000000000000000000000000"
CHAINS = {
    "base":     {"pool": "0xa238dd80c259a72e81d7e4664a9801593f98d1c5", "span": 900,  "chunk": 900,  "native": ETH_ID},
    "optimism": {"pool": "0x794a61358d6845594f94dc1db02a252b5b4814ad", "span": 900,  "chunk": 900,  "native": ETH_ID},
    "arbitrum": {"pool": "0x794a61358d6845594f94dc1db02a252b5b4814ad", "span": 7200, "chunk": 2000, "native": ETH_ID},
    "polygon":  {"pool": "0x794a61358d6845594f94dc1db02a252b5b4814ad", "span": 900,  "chunk": 900,
                 "native": "polygon:0x0000000000000000000000000000000000001010"},
}
MAX_LOGS_PER_CHAIN = 60
MAX_RECEIPTS = 12


def _post(chain, method, params):
    try:
        r = requests.post(RELAY + "/research/" + chain,
                          json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                          headers={"X-QD-Caller": CALLER}, timeout=25)
        j = r.json()
    except Exception as e:  # noqa: BLE001
        return None, str(e)[:120]
    if j.get("result") is not None:
        return j["result"], None
    return None, str(j.get("error"))[:120]


def _prices(ids):
    out = {}
    ids = sorted(ids)
    for i in range(0, len(ids), 25):
        try:
            j = requests.get("https://coins.llama.fi/prices/current/" + ",".join(ids[i:i + 25]),
                             timeout=20).json()
            out.update(j.get("coins") or {})
        except Exception:  # noqa: BLE001
            continue
    return out


def step(state):
    t0 = time.time()
    now = int(t0)
    errors, err_detail = 0, []
    hist = state.setdefault("hist", {})
    marks = state.setdefault("last_block", {})
    scanned, events = {}, []

    for chain, cfg in CHAINS.items():
        head_hex, err = _post(chain, "eth_blockNumber", [])
        if err:
            errors += 1
            err_detail.append(chain + ":head:" + err)
            continue
        head = int(head_hex, 16)
        prev = marks.get(chain)
        if not prev or prev >= head or head - prev > cfg["span"]:
            frm = head - cfg["span"]
        else:
            frm = prev + 1
        n_logs, truncated = 0, False
        last_ok = prev if (prev and prev < frm) else frm - 1
        b, stop = frm, False
        while b <= head and not stop:
            to = min(b + cfg["chunk"] - 1, head)
            res, err = _post(chain, "eth_getLogs", [{"address": cfg["pool"], "topics": [LIQ_TOPIC],
                                                     "fromBlock": hex(b), "toBlock": hex(to)}])
            if err:
                errors += 1
                err_detail.append("%s:logs:%d-%d:%s" % (chain, b, to, err))
                break
            for lg in res or []:
                tp = lg.get("topics") or []
                if len(tp) < 4 or not lg.get("data") or len(lg["data"]) < 10:
                    continue
                try:
                    debt, coll, liq, _r = abi_decode(["uint256", "uint256", "address", "bool"],
                                                     bytes.fromhex(lg["data"][2:]))
                except Exception:  # noqa: BLE001
                    continue
                n_logs += 1
                events.append({"chain": chain, "block": int(lg["blockNumber"], 16),
                               "tx": lg["transactionHash"],
                               "asset": "0x" + tp[1][-40:], "debt_asset": "0x" + tp[2][-40:],
                               "user": "0x" + tp[3][-40:], "liquidator": liq, "debt": debt, "coll": coll})
                if n_logs >= MAX_LOGS_PER_CHAIN:
                    truncated = True
                    stop = True
                    break
            last_ok = to
            b = to + 1
        marks[chain] = last_ok
        scanned[chain] = {"from": frm, "to": head, "liq_logs": n_logs, "truncated": truncated}

    ids = set()
    for e in events:
        ids.add(e["chain"] + ":" + e["asset"].lower())
        ids.add(e["chain"] + ":" + e["debt_asset"].lower())
    for cfg in CHAINS.values():
        ids.add(cfg["native"])
    px = _prices(ids) if events else {}

    gas_cache = {}
    for e in events:
        if e["tx"] in gas_cache or len(gas_cache) >= MAX_RECEIPTS:
            continue
        res, err = _post(e["chain"], "eth_getTransactionReceipt", [e["tx"]])
        if err or not res:
            errors += 1
            err_detail.append(e["chain"] + ":receipt:" + str(err))
            continue
        try:
            used = int(res["gasUsed"], 16)
            gp = res.get("effectiveGasPrice") or res.get("gasPrice") or "0x0"
            gas_cache[e["tx"]] = used * int(gp, 16) / 1e18
        except Exception:  # noqa: BLE001
            errors += 1

    per_block = {}
    for e in events:
        per_block.setdefault((e["chain"], e["block"]), set()).add(e["liquidator"].lower())
    contested = {k for k, v in per_block.items() if len(v) > 1}

    agg = {}
    for e in events:
        c = e["chain"]
        pa = px.get(c + ":" + e["asset"].lower()) or {}
        pd = px.get(c + ":" + e["debt_asset"].lower()) or {}
        pn = px.get(CHAINS[c]["native"]) or px.get(ETH_ID) or {}
        if "price" not in pa or "price" not in pd or "price" not in pn:
            continue
        coll_usd = e["coll"] / 10 ** int(pa.get("decimals", 18)) * float(pa["price"])
        debt_usd = e["debt"] / 10 ** int(pd.get("decimals", 18)) * float(pd["price"])
        gas_usd = gas_cache.get(e["tx"], 0.0) * float(pn["price"])
        net = coll_usd - debt_usd - gas_usd
        k = c + ":" + e["liquidator"].lower()
        a = agg.setdefault(k, {"chain": c, "address": e["liquidator"], "n": 0, "net": 0.0, "gas": 0.0,
                               "txs": [], "blocks": set()})
        a["n"] += 1
        a["net"] += net
        a["gas"] += gas_usd
        a["blocks"].add(e["block"])
        if e["tx"] not in a["txs"]:
            a["txs"].append(e["tx"])

    for k, a in agg.items():
        hist.setdefault(k, []).append([now, a["n"], round(a["net"], 6), round(a["gas"], 6)])
    cutoff = now - 86400
    earners = []
    for k, rows in hist.items():
        rows[:] = [r for r in rows if r[0] >= cutoff][-500:]
        if not rows:
            continue
        chain, addr = k.split(":", 1)
        n = sum(r[1] for r in rows)
        net = sum(r[2] for r in rows)
        gas = sum(r[3] for r in rows)
        cur = agg.get(k, {})
        race = "yes" if any((chain, bl) in contested for bl in cur.get("blocks", ())) else "unknown"
        earners.append({"chain": chain, "address": addr, "contract": CHAINS[chain]["pool"],
                        "method": "LiquidationCall(debtToCover, liquidatedCollateralAmount) を pool に呼ぶ清算"
                                  "（利益＝担保受け取り×実価格 − 債務×実価格 − 実測ガス）",
                        "count_24h": n, "est_profit_usd_24h": round(net, 6),
                        "gas_usd_avg": round(gas / n, 6) if n else 0.0,
                        "speed_race": race, "evidence_tx": cur.get("txs", [])[-3:]})
    earners.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)

    return {"errors": errors,
            "opportunities": len(events),
            "est_net_usd": round(sum(a["net"] for a in agg.values()), 6),
            "positive": sum(1 for a in agg.values() if a["net"] > 0),
            "earners": earners[:10],
            "scanned": scanned,
            "receipts": len(gas_cache),
            "error_detail": err_detail[:8],
            "sec": round(time.time() - t0, 2),
            "note": "Aave v3 の清算(LiquidationCall)を research レーンで読み、同じ liquidator の利益（担保の"
                    "受け取り×実価格 − 肩代わりした債務×実価格 − 実測ガス）を 24h で集計する scout。"
                    "est_net_usd は今回の実行で新しく測った分だけ（24h 累計を足し直さない＝水増ししない）。"
                    "価格の取れないトークンを含む清算は数えない（利益は下限）。gas は receipt の gasUsed×"
                    "effectiveGasPrice×ネイティブ価格、polygon は POL 価格。同じブロックに別の清算者がいれば"
                    "speed_race=yes、いなければ unknown。割り込みはしない。state は runner の dict だけに持つ。"}

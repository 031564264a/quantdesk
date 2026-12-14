"""ds_scout_polygon_earners：Polygon の全取引を research レーンで流し見し、同じ送信者が同じ呼び出し先・同じ関数を繰り返している主体を拾う。

手口は u_scout_tx_earners をそのまま Polygon に広げたもの（(送信者, 呼び出し先, selector) の反復 →
代表 tx の receipt で送信者の ERC20 純増×api.llama.fi の実価格 − 実測ガス）。
根拠: notes/earners/polygon-0x80556d63.md（0x80556d63eccd51714c971f667d031f12ab68564e →
0xc735a00d4ece5198852680b25454a65b544d7015, selector 0x4c6946b8）と notes/earners/polygon-0x70323141.md。
送信・署名・鍵・ファイル操作はしない。
"""
import json
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CHAIN = "polygon"
NAME = "ds_scout_polygon_earners"
SPAN = 40
MAX_SUBJECTS = 12

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
POL = "0x0000000000000000000000000000000000001010"


def _rpc(method, params, timeout=20):
    r = requests.post(
        f"{RELAY}/research/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": NAME},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(f"{method}:{j['error'].get('message')}")
    return j.get("result")


def _prices(tokens):
    out = {}
    toks = sorted({t.lower() for t in tokens if t})
    if not toks:
        return out
    q = ",".join(f"{CHAIN}:{t}" for t in toks[:40])
    try:
        j = requests.get(f"https://api.llama.fi/prices/current/{q}", timeout=20).json()
        for k, v in (j.get("coins") or {}).items():
            addr = k.split(":")[-1].lower()
            out[addr] = float(v.get("price") or 0)
    except Exception:  # noqa: BLE001
        pass
    return out


def _empty(errors, detail=None):
    d = {"errors": errors, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
         "earners": [], "note": "送信・署名はしない。Polygon の全取引の流し見。"}
    if detail:
        d["error_detail"] = [detail]
    return d


def step(state):
    t0 = time.time()
    errors = 0
    try:
        bn = int(_rpc("eth_blockNumber", []), 16)
    except Exception as e:  # noqa: BLE001
        return _empty(1, f"head:{e}")

    frm = max(bn - SPAN + 1, 1)
    blocks = []
    for n in range(frm, bn + 1):
        if time.time() - t0 > 40:
            break
        try:
            b = _rpc("eth_getBlockByNumber", [hex(n), True], timeout=25)
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if b and b.get("transactions"):
            blocks.append(b)
    if not blocks:
        return _empty(errors or 1, "blocks:none")

    # ブロック秒の実測と 24h への外挿係数（上限 50 倍）
    bs = 2.0
    try:
        ts_new = int(blocks[-1]["timestamp"], 16)
        ts_old = int(blocks[0]["timestamp"], 16)
        if ts_new > ts_old:
            bs = (ts_new - ts_old) / max(len(blocks) - 1, 1)
    except Exception:  # noqa: BLE001
        pass
    bs = min(max(bs, 0.1), 30.0)
    factor = min(86400.0 / (len(blocks) * bs), 50.0)

    agg = {}
    for b in blocks:
        for tx in b["transactions"]:
            fr = (tx.get("from") or "").lower()
            to = (tx.get("to") or "").lower()
            if not fr or not to:
                continue
            sel = (tx.get("input") or "0x")[:10]
            a = agg.setdefault((fr, to, sel), {"count": 0, "txs": []})
            a["count"] += 1
            if len(a["txs"]) < 3 and tx.get("hash"):
                a["txs"].append(tx["hash"])

    cands = [(k, v) for k, v in agg.items() if v["count"] >= 2]
    cands.sort(key=lambda kv: -kv[1]["count"])
    picked, seen = [], set()
    for k, v in cands:
        if k[0] in seen:
            continue
        seen.add(k[0])
        picked.append((k, v))
        if len(picked) >= MAX_SUBJECTS:
            break

    dec = state.setdefault("dec", {})
    details = []
    for (fr, to, sel), v in picked:
        if time.time() - t0 > 50:
            break
        try:
            rc = _rpc("eth_getTransactionReceipt", [v["txs"][0]], timeout=25)
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not rc:
            continue

        gains = {}
        for lg in rc.get("logs") or []:
            tp = lg.get("topics") or []
            if len(tp) != 3 or (tp[0] or "").lower() != TRANSFER:
                continue
            try:
                a_from = ("0x" + tp[1][-40:]).lower()
                a_to = ("0x" + tp[2][-40:]).lower()
                val = int(lg.get("data") or "0x0", 16)
            except Exception:  # noqa: BLE001
                continue
            tok = (lg.get("address") or "").lower()
            if a_to == fr:
                gains[tok] = gains.get(tok, 0) + val
            if a_from == fr:
                gains[tok] = gains.get(tok, 0) - val

        need = [t for t in gains if t and t not in dec]
        for t in need[:8]:
            try:
                r = _rpc("eth_call", [{"to": t, "data": "0x313ce567"}, "latest"], timeout=10)
                dec[t] = int(r, 16) if r and r not in ("0x", "0x0") else 18
            except Exception:  # noqa: BLE001
                dec[t] = 18

        gas_used = int(rc.get("gasUsed") or "0x0", 16)
        gp = rc.get("effectiveGasPrice")
        if gp:
            gas_wei = gas_used * int(gp, 16)
        else:
            try:
                gas_wei = gas_used * int(_rpc("eth_gasPrice", []), 16)
            except Exception:  # noqa: BLE001
                gas_wei = 0

        tok_list = [t for t in gains if gains[t] != 0]
        px = _prices(set(tok_list) | {POL})
        gas_usd = (gas_wei / 1e18) * (px.get(POL) or 0.0)
        val_usd, unpriced = 0.0, 0
        for t, raw in gains.items():
            if raw == 0:
                continue
            p = px.get(t)
            if not p:
                unpriced += 1
                continue
            val_usd += (raw / (10 ** int(dec.get(t, 18)))) * p

        details.append({
            "address": fr,
            "contract": to,
            "selector": sel,
            "count_window": v["count"],
            "count_24h": round(v["count"] * factor),
            "gross_usd": round(val_usd, 4),
            "gas_usd": round(gas_usd, 6),
            "net_usd": round(val_usd - gas_usd, 4),
            "evidence_tx": v["txs"][:3],
            "unpriced_tokens": unpriced,
        })

    details.sort(key=lambda d: -d["net_usd"])
    earners = []
    for d in details[:10]:
        earners.append({
            "chain": CHAIN,
            "address": d["address"],
            "contract": d["contract"],
            "method": f"selector {d['selector']}（Polygon の全取引の流し見で反復検出）",
            "count_24h": d["count_24h"],
            "est_profit_usd_24h": round(d["net_usd"] * d["count_24h"], 4),
            "gas_usd_avg": d["gas_usd"],
            "speed_race": "unknown",
            "evidence_tx": d["evidence_tx"],
        })

    return {
        "errors": errors,
        "opportunities": len(details),
        "est_net_usd": round(sum(d["net_usd"] for d in details), 4),
        "positive": sum(1 for d in details if d["net_usd"] > 0),
        "earners": earners,
        "scanned": {
            "chain": CHAIN,
            "from": frm,
            "to": bn,
            "blocks": len(blocks),
            "block_sec": round(bs, 3),
            "factor": round(factor, 2),
            "subjects": len(picked),
            "unpriced_tokens": sum(d["unpriced_tokens"] for d in details),
        },
        "sec": round(time.time() - t0, 2),
        "note": "Polygon の全取引を research レーンで流し見し、(送信者, 呼び出し先, selector) の反復を数え、代表 tx の receipt で送信者の ERC20 純増×api.llama.fi 実価格−実測ガスを出す。24h 換算は観測ブロック幅×実測ブロック秒の外挿（上限50倍）。送信・署名はしない。",
    }

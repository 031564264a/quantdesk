"""ds_scout_liq_minor_l2（scout・修正版 v2）：Aave 互換プールの清算を receipt で値付けする。

直した点（notes/judge/latest.md の「DeepSeek への指示 5」）：
- 価格・小数桁・実測ガスのどれか1つでも欠けたら、その取引の純益は「データなし」にし、est_net_usd に足さない。
- 評価不能を理由別に数える（price_missing / decimals_missing / gas_missing / native_price_missing / no_transfer / receipt_failed）。
- チェーン別に 取得件数（logs）・評価済み（evaluated）・評価不能（unevaluable）・errors・実測純益を出し、累計の prev と now を並べる。
自己完結。読み取りのみ（research レーン）。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
CALLER = "ds_scout_liq_minor_l2"
RELAY = "http://127.0.0.1:8545/research"
LLAMA = "https://coins.llama.fi"

# プールは「公式ドキュメントで ADDRESSES_PROVIDER()→getPriceOracle() を確かめ、LiquidationCall が取れた」ものだけ。
CHAINS = {
    "mantle": {
        "pools": ["0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3"],
        "blocks": 700,
        "block_sec": 2.0,
        "native": "coingecko:mantle",
    },
}

SIGS = [
    "LiquidationCall(address,address,address,uint256,uint256,address,bool,uint256,uint256)",
    "LiquidateBorrow(address,address,uint256,address,uint256)",
]
FALLBACK = {
    "LiquidationCall(address,address,address,uint256,uint256,address,bool,uint256,uint256)":
        "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286",
    "LiquidateBorrow(address,address,uint256,address,uint256)":
        "0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52",
}
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

MAX_RECEIPTS = 8
MAX_DEC_CALLS = 12


def _topic0(sig):
    try:
        from Crypto.Hash import keccak
        k = keccak.new(digest_bits=256)
        k.update(sig.encode())
        return "0x" + k.hexdigest()
    except Exception:
        return FALLBACK.get(sig)


TOPICS = [t for t in (_topic0(s) for s in SIGS) if t]


def rpc(chain, method, params, timeout=25):
    r = requests.post(
        "%s/%s" % (RELAY, chain),
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER, "Content-Type": "application/json"},
        timeout=timeout,
    )
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result") if isinstance(j, dict) else None


def _hexint(v, default=0):
    try:
        if isinstance(v, int):
            return v
        if not v:
            return default
        return int(v, 16)
    except Exception:
        return default


def _word(data, i):
    s = data[2:] if isinstance(data, str) and data.startswith("0x") else (data or "")
    return s[i * 64:(i + 1) * 64]


def _addr_word(w):
    if not w or len(w) < 40:
        return None
    a = "0x" + w[-40:].lower()
    try:
        if int(a, 16) == 0:
            return None
    except Exception:
        return None
    return a


def subject_of(lg, rc):
    """清算した本人を返す。Aave は data の3語目、Compound 型は topics[1]。"""
    topics = lg.get("topics") or []
    data = lg.get("data") or "0x"
    if len(topics) >= 4 and len(data) >= 2 + 64 * 4:
        a = _addr_word(_word(data, 2))
        if a:
            return a, "aave_liquidationCall_data2"
    if len(topics) >= 2:
        a = _addr_word(topics[1])
        if a:
            return a, "liquidateBorrow_topic1"
    return ((rc.get("from") or "").lower(), "tx_from")


def get_decimals(chain, token):
    try:
        res = rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        if not res or res == "0x":
            return None
        d = int(res, 16)
        return d if 0 <= d <= 36 else None
    except Exception:
        return None


def fetch_prices(chain, tokens, native_id):
    ids = ["%s:%s" % (chain, t) for t in tokens]
    if native_id:
        ids.append(native_id)
    if not ids:
        return {}, None
    url = "%s/prices/current/%s?searchWidth=4h" % (LLAMA, ",".join(ids))
    try:
        j = requests.get(url, timeout=20).json()
    except Exception:
        return {}, None
    raw = {}
    for k, v in (j.get("coins") or {}).items():
        if not isinstance(v, dict):
            continue
        try:
            p = float(v.get("price"))
        except Exception:
            continue
        if p <= 0:
            continue
        conf = v.get("confidence")
        try:
            if conf is not None and float(conf) < 0.9:
                continue
        except Exception:
            continue
        raw[str(k).lower()] = p
    tok_px, native_px = {}, None
    for k, p in raw.items():
        if native_id and k == native_id.lower():
            native_px = p
        elif k.startswith(chain + ":"):
            tok_px[k.split(":", 1)[1]] = p
    return tok_px, native_px


def step(state):
    t0 = time.time()
    errors = 0
    reasons = {}
    variant = {}
    earners = {}
    chain_out = {}
    logs_total = 0
    net_sum = 0.0
    positive = 0
    evaluated = 0
    unevaluable = 0
    receipts_ok = 0
    receipts_fail = 0

    cum = state.setdefault("cum", {})
    for k in ("runs", "logs", "receipts_ok", "receipts_fail", "evaluated", "unevaluable",
              "net_sum", "positive", "errors"):
        cum.setdefault(k, 0)
    prev = dict(cum)
    dec_cache = state.setdefault("decimals", {})
    dec_calls = 0

    for chain, cfg in CHAINS.items():
        info = {"pools": len(cfg["pools"]), "blocks": int(cfg["blocks"]), "logs": 0,
                "receipts_ok": 0, "receipts_fail": 0, "evaluated": 0, "unevaluable": 0,
                "net_usd": 0.0, "errors": 0}
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception as e:
            info["errors"] += 1
            errors += 1
            info["error"] = str(e)[:160]
            chain_out[chain] = info
            continue
        fromb = max(0, head - int(cfg["blocks"]))
        info["head"] = head
        info["from_block"] = fromb
        events = []
        for pool in cfg["pools"]:
            try:
                got = rpc(chain, "eth_getLogs", [{"fromBlock": hex(fromb), "toBlock": hex(head),
                                                  "address": pool, "topics": [TOPICS]}]) or []
            except Exception as e:
                info["errors"] += 1
                errors += 1
                info["error"] = str(e)[:160]
                got = []
            for lg in got:
                lg["_pool"] = pool
            events.extend(got)
        info["logs"] = len(events)
        logs_total += len(events)

        recs, seen = [], set()
        for lg in events:
            if len(recs) >= MAX_RECEIPTS or time.time() - t0 > 45:
                break
            txh = (lg.get("transactionHash") or "").lower()
            if not txh or txh in seen:
                continue
            seen.add(txh)
            try:
                rc = rpc(chain, "eth_getTransactionReceipt", [txh])
                if not rc:
                    raise RuntimeError("no_receipt")
                recs.append((lg, rc))
                info["receipts_ok"] += 1
            except Exception:
                info["receipts_fail"] += 1
                errors += 1
                reasons["receipt_failed"] = reasons.get("receipt_failed", 0) + 1
        receipts_ok += info["receipts_ok"]
        receipts_fail += info["receipts_fail"]

        items, tokens = [], set()
        for lg, rc in recs:
            subj, how = subject_of(lg, rc)
            variant[how] = variant.get(how, 0) + 1
            deltas = {}
            for sl in (rc.get("logs") or []):
                tp = sl.get("topics") or []
                if len(tp) < 3 or str(tp[0]).lower() != TRANSFER_TOPIC:
                    continue
                frm = _addr_word(tp[1])
                to = _addr_word(tp[2])
                val = _hexint(sl.get("data"), 0) or 0
                tok = (sl.get("address") or "").lower()
                if not tok or val == 0:
                    continue
                if frm == subj:
                    deltas[tok] = deltas.get(tok, 0) - val
                if to == subj:
                    deltas[tok] = deltas.get(tok, 0) + val
            gas_wei = None
            gu = _hexint(rc.get("gasUsed"), None)
            gp = _hexint(rc.get("effectiveGasPrice"), None)
            if gu is not None and gp is not None and gp > 0:
                gas_wei = gu * gp
            items.append({"subject": subj, "pool": lg["_pool"],
                          "tx": (lg.get("transactionHash") or "").lower(),
                          "block": _hexint(lg.get("blockNumber"), 0),
                          "deltas": deltas, "gas_wei": gas_wei})
            tokens.update(deltas.keys())

        tokens = sorted(tokens)
        px, native_px = fetch_prices(chain, tokens, cfg.get("native"))
        info["tokens"] = len(tokens)
        info["tokens_priced"] = len(px)

        decs = {}
        for tok in tokens:
            key = chain + ":" + tok
            cached = dec_cache.get(key)
            if isinstance(cached, int):
                decs[tok] = cached
                continue
            if dec_calls >= MAX_DEC_CALLS:
                continue
            dec_calls += 1
            d = get_decimals(chain, tok)
            if d is not None:
                decs[tok] = d
                dec_cache[key] = d

        for it in items:
            missing = []
            gross = 0.0
            if not it["deltas"]:
                missing.append("no_transfer")
            for tok, delta in it["deltas"].items():
                if delta == 0:
                    continue
                d = decs.get(tok)
                p = px.get(tok)
                if d is None:
                    missing.append("decimals_missing")
                elif p is None:
                    missing.append("price_missing")
                else:
                    gross += (delta / float(10 ** d)) * p
            gas_usd = None
            if it["gas_wei"] is None:
                missing.append("gas_missing")
            elif native_px is None:
                missing.append("native_price_missing")
            else:
                gas_usd = (it["gas_wei"] / 1e18) * native_px
            if missing:
                unevaluable += 1
                info["unevaluable"] += 1
                for m in dict.fromkeys(missing):
                    reasons[m] = reasons.get(m, 0) + 1
                continue
            net = gross - gas_usd
            evaluated += 1
            info["evaluated"] += 1
            info["net_usd"] += net
            net_sum += net
            if net > 0:
                positive += 1
            key = (chain, it["subject"], it["pool"])
            e = earners.setdefault(key, {"chain": chain, "address": it["subject"],
                                         "contract": it["pool"], "count": 0, "net_usd": 0.0,
                                         "gas_usd": [], "evidence_tx": [],
                                         "blocks": cfg["blocks"], "block_sec": cfg["block_sec"]})
            e["count"] += 1
            e["net_usd"] += net
            e["gas_usd"].append(gas_usd)
            if len(e["evidence_tx"]) < 3 and it["tx"] not in e["evidence_tx"]:
                e["evidence_tx"].append(it["tx"])
        info["net_usd"] = round(info["net_usd"], 6)
        chain_out[chain] = info

    cum["runs"] += 1
    cum["logs"] += logs_total
    cum["receipts_ok"] += receipts_ok
    cum["receipts_fail"] += receipts_fail
    cum["evaluated"] += evaluated
    cum["unevaluable"] += unevaluable
    cum["net_sum"] = round(cum["net_sum"] + net_sum, 6)
    cum["positive"] += positive
    cum["errors"] += errors

    listed = []
    for e in sorted(earners.values(), key=lambda x: -x["net_usd"])[:10]:
        gases = e["gas_usd"]
        window_sec = max(1.0, e["blocks"] * e["block_sec"])
        factor = min(60.0, 86400.0 / window_sec)
        listed.append({
            "chain": e["chain"],
            "address": e["address"],
            "contract": e["contract"],
            "method": "清算(LiquidationCall/LiquidateBorrow)を繰り返す清算人。利益＝清算人宛 ERC20 純増（decimals+llama 実価格）−実測ガス",
            "count_24h": int(round(e["count"] * factor)),
            "est_profit_usd_24h": round(e["net_usd"] * factor, 6),
            "count_window": e["count"],
            "est_profit_usd_window": round(e["net_usd"], 6),
            "gas_usd_avg": round(sum(gases) / len(gases), 6) if gases else None,
            "speed_race": "unknown",
            "evidence_tx": e["evidence_tx"],
            "extrapolated": True,
            "window_blocks": e["blocks"],
        })

    return {
        "opportunities": logs_total,
        "est_net_usd": round(net_sum, 6),
        "positive": positive,
        "errors": errors,
        "chains": chain_out,
        "run": {"logs": logs_total, "receipts_ok": receipts_ok, "receipts_fail": receipts_fail,
                "evaluated": evaluated, "unevaluable": unevaluable,
                "net_usd": round(net_sum, 6), "positive": positive},
        "unevaluable_reasons": reasons,
        "decode_variant": variant,
        "earners": listed,
        "cum": cum,
        "prev": prev,
        "sec": round(time.time() - t0, 2),
        "note": "価格・小数桁・実測ガスが揃った清算だけを純益に計上（欠けたら理由別に unevaluable へ）。24h は窓の実測×係数（上限60倍、extrapolated=true）。",
    }

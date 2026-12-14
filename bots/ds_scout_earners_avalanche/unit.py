"""ds_scout_earners_avalanche（scout）：Avalanche の直近ブロックを research レーンで観測し、
同じ (送信者, 呼び出し先, selector) の組で繰り返し利益を出している主体を earners として返す。

修正（判定役の指示 notes/judge/latest.md 3・4）:
- 予定ブロックを 取得成功 / 取得失敗 / 時間切れ / 未処理 に分けて数える。
- 上位主体ごとに receipts 試行・成功・価格不明・可視デルタ無しを残し、評価に至った理由/至らなかった理由を分離。
- 価格不明トークンは トークンアドレス・decimals 失敗・価格取得失敗 に分ける。
- 単発プラス件数 / 反復プラス主体数 / earners 掲載件数 を別々に返す。前回と今回の累計差分も残す。
- 24h の外挿値は est_profit_usd_observed_tx（実測の1回平均）と混ぜない。
内部送金・unwrap は receipt の ERC20 Transfer に出ないので未評価（過小評価側）。送信・署名はしない。
"""
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "avalanche"
CALLER = "ds_scout_earners_avalanche"

BLOCKS_PLANNED = 40
MAX_SUBJECTS = 8
RECEIPTS_PER_SUBJECT = 3
MAX_RECEIPTS = 30

TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
PLAIN_SELECTORS = {"0x", "0xa9059cbb", "0x095ea7b3", "0x23b872dd", "0xf242432a", "0x70a08231"}
WAVAX = "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7"
DEXSCREENER = "https://api.dexscreener.com/latest/dex/tokens/"


def rpc(sess, method, params, timeout=15):
    r = sess.post(RELAY + "/research/" + CHAIN,
                  json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                  timeout=timeout)
    j = r.json()
    if not isinstance(j, dict):
        raise RuntimeError("bad json")
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:100])
    return j.get("result")


def decimals_of(sess, token, cache):
    if token in cache:
        return cache[token]
    val = None
    try:
        res = rpc(sess, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=8)
        if res and res != "0x":
            v = int(res, 16)
            val = v if 0 < v <= 36 else None
    except Exception:  # noqa: BLE001
        val = None
    cache[token] = val
    return val


def prices_for(sess, tokens):
    """dexscreener の tokens エンドポイントで USD 価格。取れなければ None（0 にしない）。"""
    out = {}
    uniq = [t.lower() for t in dict.fromkeys(tokens) if t]
    for i in range(0, len(uniq), 25):
        chunk = uniq[i:i + 25]
        try:
            r = sess.get(DEXSCREENER + ",".join(chunk), timeout=15)
            pairs = (r.json() or {}).get("pairs") or []
        except Exception:  # noqa: BLE001
            pairs = []
        best = {}
        for p in pairs:
            try:
                if (p.get("chainId") or "") != CHAIN:
                    continue
                base = ((p.get("baseToken") or {}).get("address") or "").lower()
                if base not in chunk:
                    continue
                pr = float(p.get("priceUsd") or 0)
                if pr <= 0:
                    continue
                liq = float((p.get("liquidity") or {}).get("usd") or 0)
                if base not in best or liq > best[base][0]:
                    best[base] = (liq, pr)
            except Exception:  # noqa: BLE001
                continue
        for t in chunk:
            out[t] = best[t][1] if t in best else None
    return out


def step(state):
    t0 = time.monotonic()
    sess = requests.Session()
    sess.headers.update({"X-QD-Caller": CALLER, "content-type": "application/json"})
    dec_cache = state.setdefault("dec", {})

    try:
        head = int(rpc(sess, "eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "note": "ヘッド取得失敗（research/avalanche 中継）"}

    # --- 1) ブロックを読む（取得成功・失敗・時間切れ・未処理を分ける） ---
    txs = []
    ts_by_block = {}
    blocks_ok = 0
    blocks_fail = 0
    attempted = 0
    timed_out = False
    for bn in range(head - 1, head - 1 - BLOCKS_PLANNED, -1):
        if time.monotonic() - t0 > 20:
            timed_out = True
            break
        attempted += 1
        try:
            b = rpc(sess, "eth_getBlockByNumber", [hex(bn), True])
        except Exception:  # noqa: BLE001
            blocks_fail += 1
            continue
        if not b:
            blocks_fail += 1
            continue
        blocks_ok += 1
        try:
            ts_by_block[bn] = int(b.get("timestamp") or "0x0", 16)
        except Exception:  # noqa: BLE001
            pass
        for tx in b.get("transactions") or []:
            idx = tx.get("transactionIndex")
            try:
                idx = int(idx, 16) if isinstance(idx, str) else int(idx or 0)
            except Exception:  # noqa: BLE001
                idx = 0
            data = tx.get("input") or "0x"
            txs.append({
                "hash": tx.get("hash"),
                "from": (tx.get("from") or "").lower(),
                "to": (tx.get("to") or "").lower(),
                "sel": (data[:10] if len(data) >= 10 else "0x").lower(),
                "value": tx.get("value") or "0x0",
                "gasPrice": tx.get("gasPrice"),
                "block": bn,
                "index": idx,
            })
    blocks_unprocessed = max(0, BLOCKS_PLANNED - attempted)

    # --- 2) 主体（送信者, 呼び出し先, selector）にまとめる。素の transfer/approve は別に数える ---
    plain_txs = 0
    plain_top = {}
    subjects = {}
    for t in txs:
        if not t["to"] or t["sel"] in PLAIN_SELECTORS:
            plain_txs += 1
            plain_top[t["sel"]] = plain_top.get(t["sel"], 0) + 1
            continue
        subjects.setdefault((t["from"], t["to"], t["sel"]), []).append(t)

    pair_senders = {}
    pair_blocks = {}
    for (frm, to, sel), items in subjects.items():
        pair_senders.setdefault((to, sel), set()).add(frm)
        pb = pair_blocks.setdefault((to, sel), {})
        for t in items:
            pb.setdefault(t["block"], []).append((t["index"], frm, t["hash"]))

    ranked = sorted(((k, v) for k, v in subjects.items() if len(v) >= 2),
                    key=lambda kv: -len(kv[1]))
    chosen = ranked[:MAX_SUBJECTS]

    to_eval = []
    for k, items in chosen:
        for t in items[:RECEIPTS_PER_SUBJECT]:
            to_eval.append((k, t))
    to_eval = to_eval[:MAX_RECEIPTS]

    # --- 3) receipt を取る（主体ごとに試行/成功を残す） ---
    subj_try = {}
    receipts = {}
    receipts_tried = 0
    receipts_ok = 0
    receipts_fail = 0
    for k, t in to_eval:
        tr = subj_try.setdefault(k, {"tried": 0, "ok": 0, "unpriced": 0, "no_delta": 0})
        if time.monotonic() - t0 > 40:
            tr["budget_stop"] = True
            continue
        receipts_tried += 1
        tr["tried"] += 1
        try:
            r = rpc(sess, "eth_getTransactionReceipt", [t["hash"]])
            if not r or r.get("status") != "0x1":
                receipts_fail += 1
                continue
            receipts[t["hash"]] = r
            receipts_ok += 1
            tr["ok"] += 1
        except Exception:  # noqa: BLE001
            receipts_fail += 1

    # --- 4) 送信者の ERC20 出入り（Transfer ログ）を取る ---
    deltas = {}
    for k, t in to_eval:
        r = receipts.get(t["hash"])
        if not r:
            continue
        me = t["from"]
        dd = {}
        for lg in r.get("logs") or []:
            try:
                tp = lg.get("topics") or []
                if len(tp) < 3 or (tp[0] or "").lower() != TRANSFER_TOPIC:
                    continue
                af = "0x" + tp[1][-40:].lower()
                at = "0x" + tp[2][-40:].lower()
                tok = (lg.get("address") or "").lower()
                v = int(lg.get("data") or "0x0", 16)
                if v == 0:
                    continue
                if at == me:
                    dd[tok] = dd.get(tok, 0) + v
                elif af == me:
                    dd[tok] = dd.get(tok, 0) - v
            except Exception:  # noqa: BLE001
                continue
        deltas[t["hash"]] = {a: b for a, b in dd.items() if b}

    needed = set()
    for dd in deltas.values():
        needed.update(dd.keys())
    dec = {}
    for tok in list(needed):
        if time.monotonic() - t0 > 46:
            break
        dec[tok] = decimals_of(sess, tok, dec_cache)
    prices = prices_for(sess, list(needed) + [WAVAX])
    avax_usd = prices.get(WAVAX)

    # --- 5) 実測の純益（受取トークン×価格 − 実ガス − 送ったネイティブ） ---
    unpriced_tokens = {}
    subj = {}
    priced_items = []
    positives = []
    for k, t in to_eval:
        r = receipts.get(t["hash"])
        if not r:
            continue
        dd = deltas.get(t["hash"], {})
        tr = subj_try.setdefault(k, {"tried": 0, "ok": 0, "unpriced": 0, "no_delta": 0})
        if not dd:
            tr["no_delta"] += 1
            continue
        try:
            gu = int(r.get("gasUsed") or "0x0", 16)
            gp_raw = r.get("effectiveGasPrice") or t.get("gasPrice") or "0x0"
            gp = int(gp_raw, 16) if isinstance(gp_raw, str) else int(gp_raw or 0)
            gas_usd = (gu * gp / 1e18) * avax_usd if avax_usd else None
        except Exception:  # noqa: BLE001
            gas_usd = None
        net = 0.0
        bad = []
        for tok, val in dd.items():
            p = prices.get(tok)
            d = dec.get(tok)
            if p is None or d is None:
                bad.append(tok)
                continue
            net += val / (10 ** d) * p
        try:
            native = int(t["value"], 16) / 1e18
        except Exception:  # noqa: BLE001
            native = 0.0
        if native and avax_usd:
            net -= native * avax_usd
        if bad or gas_usd is None:
            tr["unpriced"] += 1
            for tok in bad:
                u = unpriced_tokens.setdefault(tok, {"token": tok,
                                                    "decimals_ok": dec.get(tok) is not None,
                                                    "price_ok": prices.get(tok) is not None,
                                                    "count": 0})
                u["count"] += 1
            continue
        net_usd = net - gas_usd
        st = subj.setdefault(k, {"priced": 0, "net": 0.0, "gas": [], "evidence": [], "positives": 0})
        st["priced"] += 1
        st["net"] += net_usd
        st["gas"].append(gas_usd)
        st["evidence"].append(t["hash"])
        item = {"tx": t["hash"], "block": t["block"], "from": t["from"], "contract": t["to"],
                "selector": t["sel"], "net_usd": round(net_usd, 4),
                "gas_usd": round(gas_usd, 4), "revenue_tokens": sorted(dd.keys())}
        priced_items.append(item)
        if net_usd > 0:
            st["positives"] += 1
            positives.append(item)

    # --- 6) 24h 外挿（観測とは別欄） ---
    obs_sec = None
    if len(ts_by_block) >= 2:
        vals = sorted(ts_by_block.values())
        if vals[-1] > vals[0]:
            obs_sec = float(vals[-1] - vals[0])
    block_sec = round(obs_sec / max(1, blocks_ok - 1), 3) if obs_sec and blocks_ok > 1 else None
    factor = min(86400.0 / obs_sec, 60.0) if obs_sec and obs_sec > 0 else 60.0

    earners = []
    for k, st in subj.items():
        if st["priced"] <= 0 or st["net"] <= 0:
            continue
        frm, to, sel = k
        mean_net = st["net"] / st["priced"]
        count24 = int(round(st["priced"] * factor))
        contenders = len(pair_senders.get((to, sel), set()))
        race = {"contested": 0, "won": 0, "lost": 0, "unknown": 0}
        mine_by_block = {}
        for t in subjects[k]:
            mine_by_block.setdefault(t["block"], []).append(t["index"])
        my_idx = [t["index"] for t in subjects[k]]
        detect_block = min(t["block"] for t in subjects[k])
        winner_block = None
        winner_index = None
        others_first = []
        for bno, items in (pair_blocks.get((to, sel), {}) or {}).items():
            others = [(i, h) for (i, who, h) in items if who != frm]
            if not others:
                continue
            others_first.append((bno, min(i for i, _ in others)))
            if bno in mine_by_block:
                race["contested"] += 1
                if min(mine_by_block[bno]) < min(i for i, _ in others):
                    race["won"] += 1
                elif min(mine_by_block[bno]) > min(i for i, _ in others):
                    race["lost"] += 1
                else:
                    race["unknown"] += 1
        if others_first:
            wb = min(others_first, key=lambda x: (x[0], x[1]))
            winner_block = wb[0]
            winner_index = wb[1]
        earners.append({
            "chain": CHAIN,
            "address": frm,
            "contract": to,
            "method": "selector " + sel,
            "count_24h": count24,
            "est_profit_usd_24h": round(mean_net * count24, 2),
            "est_profit_usd_observed_tx": round(mean_net, 4),
            "gas_usd_avg": round(sum(st["gas"]) / len(st["gas"]), 4),
            "speed_race": "unknown" if contenders >= 2 else "no",
            "contenders": contenders,
            "race": race,
            "detect_block": detect_block,
            "winner_block": winner_block,
            "winner_tx_index": winner_index,
            "evidence_tx": st["evidence"][:3],
            "extrapolated": True,
        })
    earners.sort(key=lambda e: -(e["est_profit_usd_24h"] or 0))
    earners = earners[:10]
    for e in earners[:3]:
        # 先頭3件だけ「機会ごとの勝敗」を明示（機会＝この主体が利益を出した取引）
        e["race_sample"] = e.pop("race")
    for e in earners:
        e.setdefault("race", {"contested": 0, "won": 0, "lost": 0, "unknown": 0})

    # --- 7) 主体別の理由（評価に至らなかった理由を分ける） ---
    per_subject = []
    reason_count = {"no_budget": 0, "receipt_fail": 0, "unpriced_tokens": 0,
                    "no_visible_delta": 0, "evaluated": 0, "not_top": 0}
    for k, items in chosen:
        tr = subj_try.get(k, {"tried": 0, "ok": 0, "unpriced": 0, "no_delta": 0})
        st = subj.get(k)
        rec = {"from": k[0], "contract": k[1], "selector": k[2],
               "count_observed": len(items), "receipts_tried": tr.get("tried", 0),
               "receipts_ok": tr.get("ok", 0), "unpriced_txs": tr.get("unpriced", 0),
               "no_delta_txs": tr.get("no_delta", 0)}
        if st is not None:
            rec["status"] = "evaluated"
            rec["priced_txs"] = st["priced"]
            rec["net_usd"] = round(st["net"], 4)
            reason_count["evaluated"] += 1
        else:
            rec["status"] = "unevaluated"
            if tr.get("budget_stop") and tr.get("tried", 0) == 0:
                rec["reason"] = "no_budget"
            elif tr.get("tried", 0) == 0:
                rec["reason"] = "no_budget"
            elif tr.get("ok", 0) == 0:
                rec["reason"] = "receipt_fail"
            elif tr.get("unpriced", 0) > 0:
                rec["reason"] = "unpriced_tokens"
            elif tr.get("no_delta", 0) > 0:
                rec["reason"] = "no_visible_delta"
            else:
                rec["reason"] = "no_visible_delta"
            reason_count[rec["reason"]] = reason_count.get(rec["reason"], 0) + 1
        per_subject.append(rec)
    reason_count["not_top"] = max(0, len(ranked) - len(chosen))

    positive_txs = len(positives)
    positive_subjects = len([1 for st in subj.values() if st["positives"] > 0])
    total_net = round(sum(i["net_usd"] for i in priced_items), 4)

    # --- 8) 累計と差分 ---
    cum = state.setdefault("cum", {"runs": 0, "priced_txs": 0, "est_net_usd": 0.0,
                                   "positive_txs": 0, "earners_listed": 0})
    prev = dict(cum)
    cum["runs"] += 1
    cum["priced_txs"] += len(priced_items)
    cum["est_net_usd"] = round(cum["est_net_usd"] + total_net, 4)
    cum["positive_txs"] += positive_txs
    cum["earners_listed"] += len(earners)
    cum_diff = {key: round(cum[key] - prev.get(key, 0), 4) for key in cum}
    cum_diff["prev"] = prev
    cum_diff["now"] = dict(cum)

    return {
        "opportunities": len(priced_items),
        "est_net_usd": round(total_net, 2),
        "positive": positive_txs,
        "errors": 0 if blocks_ok > 0 else 1,
        "earners": earners,
        "counts": {"positive_txs": positive_txs, "positive_subjects": positive_subjects,
                   "earners_listed": len(earners), "priced_txs": len(priced_items)},
        "positives": positives[:10],
        "unpriced_tokens": list(unpriced_tokens.values())[:20],
        "subjects": per_subject[:8],
        "unevaluated_reasons": reason_count,
        "scan": {"chain": CHAIN, "head": head, "blocks_planned": BLOCKS_PLANNED,
                 "blocks_ok": blocks_ok, "blocks_fail": blocks_fail,
                 "blocks_timeout": 1 if timed_out else 0, "blocks_unprocessed": blocks_unprocessed,
                 "block_sec": block_sec, "obs_sec": obs_sec, "factor_24h": round(factor, 2),
                 "txs_seen": len(txs), "plain_txs_excluded": plain_txs,
                 "plain_selectors_top": sorted(plain_top.items(), key=lambda kv: -kv[1])[:5],
                 "subjects_total": len(subjects), "subjects_repeated": len(ranked),
                 "subjects_candidate": len(chosen), "receipts_tried": receipts_tried,
                 "receipts_ok": receipts_ok, "receipts_fail": receipts_fail,
                 "avax_usd": avax_usd},
        "cum_diff": cum_diff,
        "note": ("Avalanche の直近ブロックを research レーンで観測。純益は receipt の ERC20 出入り"
                 "×dexscreener 価格−実ガス−送ったネイティブ。内部送金・unwrap は見えないので未評価"
                 "（過小評価側）。価格不明トークンは decimals/price の別で残し、0ドルに丸めない。"
                 "24h は観測窓からの外挿（factor 上限60倍、extrapolated=true）で、実測の1回平均"
                 "est_profit_usd_observed_tx とは混ぜない。送信・署名はしない。"),
    }

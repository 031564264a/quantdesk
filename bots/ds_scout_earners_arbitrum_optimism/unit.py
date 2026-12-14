"""ds_scout_earners_arbitrum_optimism（scout）：Arbitrum・Optimism で「同じ (送信者, 呼び出し先, 関数) が
繰り返し利益を出している」取引を research レーンで拾う。

見るイベント：ERC20 Transfer（topic0 0xddf252ad…）を receipt から読み、送信者の ERC20 の出入りを実額で足し、
同じ取引で「出したトークン」と「受け取ったトークン」の両方がある（two-sided）ものだけを利益として数える
（片側だけの入金＝one_sided を除外。u_earner_verify と同じ基準）。価格は coins.llama.fi の実価格（decimals 付き、
confidence 0.9 未満は捨てる）、ガス代は receipt の gasUsed×effectiveGasPrice×ETH 実価格。自己完結。
"""
import time

import requests

INTERVAL_SEC = 600
ENABLED = True
NAME = "ds_scout_earners_arbitrum_optimism"
RELAY = "http://127.0.0.1:8545"
HDRS = {"X-QD-Caller": NAME}
CHAIN_LLAMA = {"arbitrum": "arbitrum", "optimism": "optimism"}
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
SKIP_SELECTORS = {"0xa9059cbb", "0x095ea7b3", "0x23b872dd"}
BLOCKS_PER_STEP = 8
TOP_SUBJECTS = 5
MAX_RECEIPTS = 12
FACTOR_CAP = 60.0
MAX_TX_INFLOW_USD = 2000.0


def _rpc(chain, method, params, timeout=25):
    r = requests.post(
        f"{RELAY}/research/{chain}",
        headers=HDRS,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        timeout=timeout,
    )
    j = r.json()
    if not isinstance(j, dict) or "result" not in j:
        raise RuntimeError(str(j)[:180])
    return j["result"]


def _prices(state, chain, tokens, now):
    cache = state.setdefault("px", {})
    out, need = {}, []
    for t in tokens:
        c = cache.get(chain + ":" + t)
        if c and now - float(c[2]) < 1800:
            out[t] = (float(c[0]), int(c[1]))
        else:
            need.append(t)
    if need:
        keys = ",".join(f"{CHAIN_LLAMA[chain]}:{t}" for t in need[:30])
        try:
            j = requests.get(f"https://coins.llama.fi/prices/current/{keys}", timeout=15).json()
        except Exception:  # noqa: BLE001
            j = {}
        coins = (j or {}).get("coins") or {}
        for k, v in coins.items():
            try:
                addr = k.split(":", 1)[1].lower()
                price = float(v.get("price") or 0)
                dec = int(v.get("decimals") or 18)
                conf = float(v.get("confidence") or 0)
            except Exception:  # noqa: BLE001
                continue
            if price > 0 and conf >= 0.9:
                out[addr] = (price, dec)
                cache[chain + ":" + addr] = [price, dec, now]
    return out


def _eth_usd(state, now):
    keep = state.get("eth_usd") or [0.0, 0.0]
    try:
        px, ts = float(keep[0]), float(keep[1])
    except Exception:  # noqa: BLE001
        px, ts = 0.0, 0.0
    if px > 0 and now - ts < 1800:
        return px
    try:
        j = requests.get("https://coins.llama.fi/prices/current/coingecko:ethereum", timeout=15).json()
        px = float(j["coins"]["coingecko:ethereum"]["price"])
    except Exception:  # noqa: BLE001
        pass
    state["eth_usd"] = [px, now]
    return px


def step(state):
    now = time.time()
    errors = 0
    eth = _eth_usd(state, now)
    earners = []
    evaluated_n = 0
    positives = 0
    est_usd = 0.0
    info = {}

    chans = state.setdefault("ch", {})
    for chain in CHAIN_LLAMA:
        cs = chans.setdefault(chain, {})
        if not cs.get("t0"):
            cs["t0"] = now
        try:
            head = int(_rpc(chain, "eth_blockNumber", []), 16)
        except Exception:  # noqa: BLE001
            errors += 1
            info[chain] = {"head": None}
            continue
        last = int(cs.get("last_block") or 0)
        start = head - BLOCKS_PER_STEP + 1
        if last and last >= start:
            start = last + 1
        if start > head:
            start = head
        counts = cs.setdefault("counts", {})
        step_txs = {}
        blocks_ok = blocks_fail = txs_seen = 0
        for bn in range(start, head + 1):
            try:
                blk = _rpc(chain, "eth_getBlockByNumber", [hex(bn), True])
            except Exception:  # noqa: BLE001
                blocks_fail += 1
                errors += 1
                continue
            if not blk:
                blocks_fail += 1
                continue
            blocks_ok += 1
            for tx in blk.get("transactions") or []:
                txs_seen += 1
                inp = tx.get("input") or "0x"
                to = (tx.get("to") or "").lower()
                frm = (tx.get("from") or "").lower()
                if len(inp) < 10 or not to or not frm:
                    continue
                sel = inp[:10].lower()
                if sel in SKIP_SELECTORS:
                    continue
                key = frm + "|" + to + "|" + sel
                rec = counts.setdefault(key, {"f": frm, "t": to, "s": sel, "n": 0})
                rec["n"] = int(rec.get("n") or 0) + 1
                step_txs.setdefault(key, []).append(tx.get("hash"))
        cs["last_block"] = head
        if len(counts) > 4000:
            cs["counts"] = dict(sorted(counts.items(), key=lambda kv: -int(kv[1].get("n") or 0))[:1500])
            counts = cs["counts"]
        span = max(60.0, now - float(cs.get("t0") or now))
        factor = min(FACTOR_CAP, 86400.0 / span)
        ranked = sorted(counts.items(), key=lambda kv: -int(kv[1].get("n") or 0))
        done = 0
        receipts_used = 0
        chain_eval = []
        for key, rec in ranked:
            if done >= TOP_SUBJECTS or receipts_used >= MAX_RECEIPTS:
                break
            hashes = step_txs.get(key) or []
            if not hashes:
                continue
            subject = rec["f"]
            contract = rec["t"]
            sel = rec["s"]
            tmp, ok = [], 0
            for h in hashes[:4]:
                if receipts_used >= MAX_RECEIPTS:
                    break
                receipts_used += 1
                try:
                    rc = _rpc(chain, "eth_getTransactionReceipt", [h])
                except Exception:  # noqa: BLE001
                    continue
                if not rc:
                    continue
                ok += 1
                flows = {}
                for lg in rc.get("logs") or []:
                    tp = lg.get("topics") or []
                    if len(tp) != 3 or (tp[0] or "").lower() != TRANSFER:
                        continue
                    try:
                        a = "0x" + tp[1][-40:].lower()
                        b = "0x" + tp[2][-40:].lower()
                        val = int(lg.get("data") or "0x0", 16)
                    except Exception:  # noqa: BLE001
                        continue
                    tok = (lg.get("address") or "").lower()
                    if b == subject and a != subject:
                        flows[tok] = flows.get(tok, 0) + val
                    elif a == subject and b != subject:
                        flows[tok] = flows.get(tok, 0) - val
                try:
                    gas_used = int(rc.get("gasUsed") or "0x0", 16)
                    gp = int(rc.get("effectiveGasPrice") or rc.get("gasPrice") or "0x0", 16)
                    g_usd = gas_used * gp / 1e18 * eth
                except Exception:  # noqa: BLE001
                    g_usd = 0.0
                tmp.append((h, flows, g_usd))
            if ok == 0:
                continue
            tokens = set()
            for _h, fl, _g in tmp:
                tokens.update(fl.keys())
            px = _prices(state, chain, sorted(tokens), now)
            net = 0.0
            gsum = 0.0
            used = []
            sides_ok = 0
            unpriced = 0
            for h, fl, g_usd in tmp:
                inflow = outflow = 0.0
                sin = sout = False
                bad = False
                for tok, v in fl.items():
                    p = px.get(tok)
                    if not p:
                        bad = True
                        break
                    usd = v / (10 ** int(p[1])) * float(p[0])
                    if usd > 0:
                        inflow += usd
                        sin = True
                    elif usd < 0:
                        outflow += -usd
                        sout = True
                if bad:
                    unpriced += 1
                    continue
                if not (sin and sout):
                    continue
                if inflow > MAX_TX_INFLOW_USD:
                    continue
                net += inflow - outflow - g_usd
                gsum += g_usd
                used.append(h)
                sides_ok += 1
            if sides_ok == 0:
                continue
            done += 1
            evaluated_n += 1
            n_obs = int(rec.get("n") or 0)
            count_24h = int(round(n_obs * factor))
            est24 = net * factor
            if net > 0:
                positives += 1
                est_usd += net
            chain_eval.append({
                "chain": chain,
                "address": subject,
                "contract": contract,
                "method": "selector %s（receipt の ERC20 純増×llama 実価格 − 実測ガス。two-sided のみ）" % sel,
                "count_24h": count_24h,
                "est_profit_usd_24h": round(est24, 4),
                "gas_usd_avg": round(gsum / max(1, sides_ok), 6),
                "speed_race": "unknown",
                "evidence_tx": used[:3],
                "net_obs_usd": round(net, 4),
                "count_observed": n_obs,
                "two_sided_txs": sides_ok,
                "unpriced_txs": unpriced,
            })
        chain_eval.sort(key=lambda e: -float(e["est_profit_usd_24h"]))
        info[chain] = {
            "head": head,
            "from_block": start,
            "blocks_ok": blocks_ok,
            "blocks_fail": blocks_fail,
            "txs_seen": txs_seen,
            "subjects": len(counts),
            "evaluated": len(chain_eval),
            "factor_24h": round(factor, 2),
            "extrapolated": True,
        }
        earners.extend(chain_eval)

    earners.sort(key=lambda e: -float(e["est_profit_usd_24h"]))
    return {
        "opportunities": evaluated_n,
        "est_net_usd": round(est_usd, 6),
        "positive": positives,
        "errors": errors,
        "earners": earners[:10],
        "chains": info,
        "sec": round(time.time() - now, 1),
        "note": "Arbitrum・Optimism の直近ブロックを research レーンで抜き取り。利益は receipt の ERC20 出入り（送信者視点）"
                "×coins.llama.fi の実価格（confidence 0.9 未満は捨てる）− 実測ガス。two-sided（出した Token と受け取った"
                "Token の両方）だけを数え、片側だけの入金（one_sided）は除く。1 取引の受取 2,000 ドル超は除く。"
                "24h は観測窓からの外挿（factor 上限 60 倍、extrapolated=true）で実数と分離。",
    }

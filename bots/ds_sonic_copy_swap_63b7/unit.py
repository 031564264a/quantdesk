"""ds_sonic_copy_swap_63b7（fix）: sonic-0x63b7028a の swap(0xa026383e) を「当方の notional 20 USD」で測る。

まねる相手：notes/earners/sonic-0x63b7028a.md
  sonic 0x63b7028a28b04f5aedd1406718880177e695b220 → 呼び出し先 0x5543c6176feb9b4b179078205d7c29eea2e2d695
  selector 0xa026383e（wS 0x039e2fb6 <-> USDC.e 0x29219dd4）
前版の誤り（P35 と同型）：本人のアドレスで本人の swap を再生し、本人の受取 − 支払いを当方の純益に数えていた。
直し方：
  1) 同じ取引の calldata の amountIn を当方の notional（20 USD）に差し替え、minOut 候補を 0 にして
     取引ブロック - 1 の状態で eth_call（from=EARNER）し、戻り値の amountOut を当方の受取とする。
     戻り値の読み方は、元 calldata の eth_call と実測の受取（receipt の Transfer）を照合して確かめる。
  2) 独立に、同じ取引の Transfer ログから直接プールを特定し、getReserves と実測から逆算した手数料率で 20 USD 分を見積もる。
  3) 当方のアドレス（PAPER_ADDR）での eth_call も別に試し、ok / revert を記録する（残高・承認が無ければ revert）。
  4) ガスは同じ取引の実測（gasUsed × effectiveGasPrice）を引き、wS の USD 価格で換算する。
  5) 本人の損益は earner_net_usd_reference に分離し、est_net_usd には入れない。
  6) 検出ブロックと取引ブロックから race を lost / unknown で記録する（won は作らない・割り込みはしない）。
読み取りのみ（eth_call / eth_getLogs / receipt / 価格 API）。自己完結。
"""
import time

import requests

INTERVAL_SEC = 600
ENABLED = True

NAME = "ds_sonic_copy_swap_63b7"
RELAY = "http://127.0.0.1:8545"
LANE = "paper"
CHAIN = "sonic"
URL = RELAY + "/" + LANE + "/" + CHAIN
HEADERS = {"X-QD-Caller": NAME, "Content-Type": "application/json"}

EARNER = "0x63b7028a28b04f5aedd1406718880177e695b220"
TARGET = "0x5543c6176feb9b4b179078205d7c29eea2e2d695"
SELECTOR = "0xa026383e"
PAPER_ADDR = "0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3"

WS = "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38"
USDC = "0x29219dd400f2bf60e5a23d13be72b486d4038894"
DECIMALS = {WS: 18, USDC: 6}

NOTIONAL_USD = 20.0
WINDOW_BLOCKS = 1200
CHUNK_BLOCKS = 400
MAX_TX_PER_STEP = 12
MAX_DETAIL = 12
SEEN_CAP = 600

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
GET_RESERVES = "0x0902f1ac"
TOKEN0 = "0x0dfe1681"
TOKEN1 = "0xd21220a7"


def addr_topic(a):
    return "0x" + "0" * 24 + a[2:].lower()


EAR_T = addr_topic(EARNER)


def rpc(method, params, err):
    try:
        r = requests.post(URL, headers=HEADERS,
                          json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=25)
        j = r.json()
    except Exception:
        err[0] += 1
        return None
    if not isinstance(j, dict) or j.get("error"):
        err[0] += 1
        return None
    return j.get("result")


def call(to, data, from_addr=None, block="latest", err=None):
    tx = {"to": to, "data": data}
    if from_addr:
        tx["from"] = from_addr
    try:
        r = requests.post(URL, headers=HEADERS,
                          json={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [tx, block]}, timeout=25)
        j = r.json()
    except Exception:
        if err is not None:
            err[0] += 1
        return None
    if not isinstance(j, dict) or j.get("error"):
        return None
    return j.get("result")


def words_of(hexstr):
    h = hexstr[2:] if hexstr.startswith("0x") else hexstr
    out = []
    for i in range(0, len(h) - 63, 64):
        out.append(h[i:i + 64])
    return out


def calldata_words(data_hex):
    body = data_hex[10:]
    out = []
    for i in range(0, len(body) - 63, 64):
        out.append(body[i:i + 64])
    return out


def get_logs(token, topics, lo, hi, err):
    params = [{"address": token, "fromBlock": hex(lo), "toBlock": hex(hi), "topics": topics}]
    res = rpc("eth_getLogs", params, err)
    if res is not None:
        return res
    out = []
    step = max(1, (hi - lo + 1) // 4)
    s = lo
    while s <= hi:
        e = min(s + step - 1, hi)
        r2 = rpc("eth_getLogs", [{"address": token, "fromBlock": hex(s), "toBlock": hex(e), "topics": topics}], err)
        if r2:
            out.extend(r2)
        s = e + 1
    return out


def fetch_ws_price(state, err):
    c = state.get("price_cache") or {}
    if c.get("usd") and (c.get("ts", 0) + 900 > time.time()):
        return float(c["usd"]), c.get("src", "cache")
    usd, src = None, None
    try:
        u = "https://api.geckoterminal.com/api/v2/simple/networks/sonic/token_price/" + WS
        r = requests.get(u, timeout=20)
        j = r.json()
        attrs = ((j.get("data") or {}).get("attributes") or {})
        tp = attrs.get("token_prices") or {}
        if isinstance(tp, dict) and tp:
            v = tp.get(WS) or tp.get(WS.lower()) or list(tp.values())[0]
            usd = float(v)
            src = "geckoterminal"
    except Exception:
        pass
    if not usd:
        try:
            u = "https://api.dexscreener.com/latest/dex/tokens/" + WS
            r = requests.get(u, timeout=20)
            j = r.json()
            best = None
            for p in (j.get("pairs") or []):
                if (p.get("chainId") or "").lower() != "sonic":
                    continue
                try:
                    liq = float(((p.get("liquidity") or {}).get("usd")) or 0)
                except Exception:
                    liq = 0.0
                if best is None or liq > best[0]:
                    best = (liq, p)
            if best and best[1].get("priceUsd"):
                usd = float(best[1]["priceUsd"])
                src = "dexscreener"
        except Exception:
            pass
    if usd and usd > 0:
        state["price_cache"] = {"ts": time.time(), "usd": usd, "src": src}
        return usd, src
    err[0] += 1
    return None, None


def pool_quote(pool, token_in, token_out, amt_in_raw, amt_out_raw, amt20_raw, block_tags, err):
    for bt in block_tags:
        rraw = call(pool, GET_RESERVES, block=bt, err=err)
        if not rraw:
            continue
        rws = words_of(rraw)
        if len(rws) < 2:
            continue
        r0, r1 = int(rws[0], 16), int(rws[1], 16)
        t0raw = call(pool, TOKEN0, block=bt, err=err)
        t1raw = call(pool, TOKEN1, block=bt, err=err)
        if not t0raw or not t1raw:
            continue
        t0ws = words_of(t0raw)
        t1ws = words_of(t1raw)
        if not t0ws or not t1ws:
            continue
        token0 = "0x" + t0ws[0][-40:].lower()
        token1 = "0x" + t1ws[0][-40:].lower()
        if set([token0, token1]) != set([token_in, token_out]):
            continue
        if token0 == token_in:
            rin, rout = r0, r1
        else:
            rin, rout = r1, r0
        if rin <= 0 or rout <= amt_out_raw or amt_in_raw <= 0:
            continue
        denom = amt_in_raw * (rout - amt_out_raw)
        if denom <= 0:
            continue
        f = 1.0 - (amt_out_raw * rin / denom)
        if not (0.0 <= f <= 0.05):
            continue
        x = amt20_raw * (1.0 - f)
        q = x * rout / (rin + x)
        if q > 0:
            return q, bt, round(f, 5)
    return None, None, None


def measure_tx(h, head, state, err):
    tx = rpc("eth_getTransactionByHash", [h], err)
    if not tx:
        return "retry", None
    if (tx.get("from") or "").lower() != EARNER or (tx.get("to") or "").lower() != TARGET:
        return "skip", None
    inp = (tx.get("input") or "").lower()
    if not inp.startswith(SELECTOR):
        return "skip", None
    rc = rpc("eth_getTransactionReceipt", [h], err)
    if not rc:
        return "retry", None
    try:
        n = int(tx.get("blockNumber"), 16)
    except Exception:
        return "skip", None
    if n <= 0:
        return "skip", None

    flows_in, flows_out = {}, {}
    for lg in (rc.get("logs") or []):
        tps = [(t or "").lower() for t in (lg.get("topics") or [])]
        if len(tps) < 3 or tps[0] != TRANSFER:
            continue
        tok = (lg.get("address") or "").lower()
        if tok not in DECIMALS:
            continue
        try:
            val = int(lg.get("data") or "0x0", 16)
        except Exception:
            continue
        if tps[1] == EAR_T:
            flows_out[tok] = flows_out.get(tok, 0) + val
        if tps[2] == EAR_T:
            flows_in[tok] = flows_in.get(tok, 0) + val

    in_ws, out_ws = flows_out.get(WS, 0), flows_in.get(WS, 0)
    in_usdc, out_usdc = flows_out.get(USDC, 0), flows_in.get(USDC, 0)

    if in_ws > 0 and out_usdc > 0 and out_ws == 0 and in_usdc == 0:
        token_in, token_out, amt_in_raw, amt_out_raw = WS, USDC, in_ws, out_usdc
    elif in_usdc > 0 and out_ws > 0 and in_ws == 0 and out_usdc == 0:
        token_in, token_out, amt_in_raw, amt_out_raw = USDC, WS, in_usdc, out_ws
    else:
        return "skip", None

    ws_usd, price_src = fetch_ws_price(state, err)
    if not ws_usd:
        return "noprice", None

    dec_in = DECIMALS[token_in]
    dec_out = DECIMALS[token_out]
    price_in = ws_usd if token_in == WS else 1.0
    price_out = ws_usd if token_out == WS else 1.0

    earner_in_usd = amt_in_raw / 10 ** dec_in * price_in
    earner_out_usd = amt_out_raw / 10 ** dec_out * price_out
    try:
        gas_used = int(rc.get("gasUsed") or "0x0", 16)
        gp_hex = rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
        gas_price_wei = int(gp_hex, 16)
    except Exception:
        gas_used, gas_price_wei = 0, 0
    gas_usd = gas_used * gas_price_wei / 1e18 * ws_usd
    earner_net = earner_out_usd - earner_in_usd - gas_usd

    amt20_raw = max(1, int(round(NOTIONAL_USD / price_in * 10 ** dec_in)))
    block_tags = [hex(n - 1), "latest"]
    out_cap_ratio = min(0.95, max(0.15, 3.0 * NOTIONAL_USD / max(earner_in_usd, 1.0)))

    # --- (1) calldata を当方の notional に差し替えて eth_call（Quoter 相当） ---
    words = calldata_words(inp)
    idxs = []
    for i, w in enumerate(words):
        try:
            if int(w, 16) == amt_in_raw:
                idxs.append(i)
        except Exception:
            pass

    sim_out = None
    sim_verified = False
    sim_note = ""
    sim_block_tag = None
    ours_state = "not_tried"

    if idxs:
        patched = list(words)
        for i in idxs:
            patched[i] = format(amt20_raw, "064x")
        patched_min = 0
        for i, w in enumerate(patched):
            if i in idxs:
                continue
            try:
                v = int(w, 16)
            except Exception:
                continue
            if amt_out_raw * 0.90 <= v <= amt_out_raw * 1.02:
                patched[i] = "0" * 64
                patched_min += 1
        sim_data = SELECTOR + "".join(patched)

        for bt in block_tags:
            base_ret = call(TARGET, inp, from_addr=EARNER, block=bt, err=err)
            if not base_ret:
                continue
            out_idx = None
            for i, w in enumerate(words_of(base_ret)):
                try:
                    if abs(int(w, 16) - amt_out_raw) <= max(1.0, amt_out_raw * 0.005):
                        out_idx = i
                        break
                except Exception:
                    pass
            if out_idx is None:
                sim_note = "return_word_not_matched"
                sim_block_tag = bt
                continue
            sim_ret = call(TARGET, sim_data, from_addr=EARNER, block=bt, err=err)
            if not sim_ret:
                sim_note = "scaled_eth_call_revert"
                sim_block_tag = bt
                continue
            rw = words_of(sim_ret)
            if len(rw) <= out_idx:
                sim_note = "return_too_short"
                sim_block_tag = bt
                continue
            try:
                v = int(rw[out_idx], 16)
            except Exception:
                v = 0
            if 0 < v < amt_out_raw * out_cap_ratio:
                sim_out = v
                sim_verified = True
                sim_block_tag = bt
                sim_note = "scaled_eth_call;minout_zeroed=%d;outword=%d;patched_words=%d" % (patched_min, out_idx, len(idxs))
                break
            sim_note = "sim_out_too_large_or_unpatched"
            sim_block_tag = bt

        for bt in block_tags:
            ours = call(TARGET, sim_data, from_addr=PAPER_ADDR, block=bt, err=err)
            if ours is not None:
                ours_state = "ok"
                break
        if ours_state == "not_tried":
            ours_state = "revert_or_error"
    else:
        sim_note = "amount_word_not_found"

    # --- (2) 直接プールの getReserves から独立見積もり ---
    ins_set, outs_set = set(), set()
    for lg in (rc.get("logs") or []):
        tps = [(t or "").lower() for t in (lg.get("topics") or [])]
        if len(tps) < 3 or tps[0] != TRANSFER:
            continue
        tok = (lg.get("address") or "").lower()
        if tok == token_in and tps[1] == EAR_T:
            ins_set.add("0x" + tps[2][-40:])
        if tok == token_out and tps[2] == EAR_T:
            outs_set.add("0x" + tps[1][-40:])
    cands = list(ins_set & outs_set) or list(ins_set | outs_set)
    pool_out, pool_addr, pool_bt, fee_used = None, None, None, None
    for p in cands[:4]:
        q, bt, f = pool_quote(p, token_in, token_out, amt_in_raw, amt_out_raw, amt20_raw, block_tags, err)
        if q:
            pool_out, pool_addr, pool_bt, fee_used = q, p, bt, f
            break

    out_raw = None
    method = "no_quote"
    if sim_verified and sim_out:
        out_raw = float(sim_out)
        method = "eth_call_scaled@" + str(sim_block_tag)
    elif pool_out:
        out_raw = pool_out
        method = "pool_reserve_quote@" + str(pool_bt)

    race = "lost" if head > n else "unknown"
    entry = {
        "chain": CHAIN, "tx": h, "earner": EARNER, "contract": TARGET, "selector": SELECTOR,
        "winner_block": n, "detect_block": head, "race": race,
        "token_in": token_in, "token_out": token_out,
        "earner_in_usd": round(earner_in_usd, 4), "earner_out_usd": round(earner_out_usd, 4),
        "earner_gas_usd": round(gas_usd, 6),
        "earner_net_usd_reference": round(earner_net, 4),
        "our_in_usd": NOTIONAL_USD,
        "gas_usd": round(gas_usd, 6),
        "method": method, "sim_note": sim_note, "eth_call_our_address": ours_state,
        "pool": pool_addr, "pool_quote_raw": None if pool_out is None else int(pool_out),
        "pool_fee_used": fee_used,
        "sim_out_raw": sim_out,
        "price_ws_usd": round(ws_usd, 6), "price_source": price_src,
        "our_out_raw": None if out_raw is None else int(out_raw),
        "our_out_usd": None, "net_usd": None,
    }
    if out_raw is not None:
        out_usd = out_raw / 10 ** dec_out * price_out
        net = out_usd - NOTIONAL_USD - gas_usd
        entry["our_out_usd"] = round(out_usd, 4)
        entry["net_usd"] = round(net, 6)
    return "ok", entry


def step(state):
    err = [0]
    head_hex = rpc("eth_blockNumber", [], err)
    if not head_hex:
        return {"errors": max(1, err[0]), "opportunities": 0, "est_net_usd": 0.0, "positive": 0}
    head = int(head_hex, 16)

    seen = list(state.get("seen") or [])
    seen_set = set(seen)

    start = max(0, head - WINDOW_BLOCKS)
    scan_hi = head - 1 if head > 0 else 0
    cand = []
    for lo in range(start, scan_hi + 1, CHUNK_BLOCKS):
        hi = min(lo + CHUNK_BLOCKS - 1, scan_hi)
        for tok in (WS, USDC):
            for topics in ([TRANSFER, EAR_T], [TRANSFER, None, EAR_T]):
                for lg in get_logs(tok, topics, lo, hi, err):
                    th = (lg.get("transactionHash") or "").lower()
                    if th and th not in seen_set and th not in cand:
                        cand.append(th)
    cand = cand[:MAX_TX_PER_STEP]

    opportunities = 0
    positive = 0
    est_net = 0.0
    unquoted = 0
    race_won = 0
    race_lost = 0
    race_unknown = 0
    ours_ok = 0
    ours_rev = 0
    earner_ref_sum = 0.0
    detail = []
    to_mark = []
    price_blocked = False

    for h in cand:
        status, entry = measure_tx(h, head, state, err)
        if status == "noprice":
            price_blocked = True
            break
        if status == "retry":
            continue
        to_mark.append(h)
        if status != "ok" or not entry:
            continue
        detail.append(entry)
        earner_ref_sum += entry.get("earner_net_usd_reference") or 0.0
        if entry["race"] == "lost":
            race_lost += 1
        else:
            race_unknown += 1
        if entry.get("eth_call_our_address") == "ok":
            ours_ok += 1
        elif entry.get("eth_call_our_address") == "revert_or_error":
            ours_rev += 1
        if entry.get("net_usd") is not None:
            opportunities += 1
            est_net += entry["net_usd"]
            if entry["net_usd"] > 0:
                positive += 1
        else:
            unquoted += 1

    seen.extend(to_mark)
    if len(seen) > SEEN_CAP:
        seen = seen[-SEEN_CAP:]
    state["seen"] = seen
    state["last_head"] = head

    wins = [e["winner_block"] for e in detail]
    lag = [e["detect_block"] - e["winner_block"] for e in detail]

    return {
        "errors": err[0],
        "opportunities": opportunities,
        "est_net_usd": round(est_net, 6),
        "positive": positive,
        "head_block": head,
        "blocks_scanned": max(0, scan_hi - start + 1),
        "earner_txs_found": len(cand),
        "unquoted": unquoted,
        "price_blocked": price_blocked,
        "race": {"won": race_won, "lost": race_lost, "unknown": race_unknown},
        "race_won": race_won, "race_lost": race_lost, "race_unknown": race_unknown,
        "detect_block": head,
        "winner_block": min(wins) if wins else None,
        "lag_blocks_median": sorted(lag)[len(lag) // 2] if lag else None,
        "eth_call_our_address_ok": ours_ok,
        "eth_call_our_address_revert": ours_rev,
        "earner_net_reference_usd": round(earner_ref_sum, 6),
        "opps": detail[-MAX_DETAIL:],
    }

"""ds_thin_backrun_polygon: Polygon の薄い V2/V3 プールで、同一ブロック内に
大口 Swap の直後へ反対方向の Swap（バックラン）が入る機会を測る paper 単位。

- 型: notes/sources/nomipoyo.md の thin-pool-backrun。
- まねる相手: notes/earners/avalanche-0xcf4a86b7.md（0xcf4a86b79cbc76dbcfc0d99f28396a57008ee231,
  呼び出し先 0xfae3f424a0a47706811521e3ee268f00cfb5c45e）ほか BSC の同型稼ぎ手。
- 推定: 2 本目の実測 Swap 数量×DefiLlama 実価格 − 実測ガス − フラッシュローン手数料 0.05%。
- 送信・署名・割り込みはしない。自己完結（requests と標準ライブラリのみ）。
"""
import time

import requests

NAME = "ds_thin_backrun_polygon"
INTERVAL_SEC = 600
ENABLED = True

RELAY = "http://127.0.0.1:8545"
LANE = "paper"
CHAIN = "polygon"
HEADERS = {"X-QD-Caller": NAME, "Content-Type": "application/json"}

V2_SWAP = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
V3_SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"

SEL_TOKEN0 = "0x0dfe1681"
SEL_TOKEN1 = "0xd21220a7"
SEL_DECIMALS = "0x313ce567"

NATIVE_TOKEN = "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"  # WMATIC/WPOL（ガス代の換算用）

CHUNK = 100
MIN_CHUNK = 10
MAX_BLOCKS_PER_RUN = 600
INIT_BLOCKS = 300
TIME_BUDGET = 40.0

MIN_FIRST_USD = 100.0
MIN_DIST = 0.01
MIN_SECOND_USD = 5.0
MAX_OPPS = 25
MAX_POOLS = 80
MAX_PAIRS = 250

GAS_UNITS_DEFAULT = 180000
FLASH_FEE_RATE = 0.0005

_pool_tokens = {}
_token_dec = {}
_rpc_count = 0


def _rpc(method, params, timeout=15):
    global _rpc_count
    _rpc_count += 1
    r = requests.post(f"{RELAY}/{LANE}/{CHAIN}", headers=HEADERS,
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:200])
    if not isinstance(j, dict) or "result" not in j:
        raise RuntimeError("rpc_no_result")
    return j["result"]


def _call_addr(to, selector):
    res = _rpc("eth_call", [{"to": to, "data": selector}, "latest"], timeout=10)
    if not isinstance(res, str) or len(res) < 42:
        raise ValueError("empty_addr")
    return "0x" + res[-40:].lower()


def _call_uint(to, selector):
    res = _rpc("eth_call", [{"to": to, "data": selector}, "latest"], timeout=10)
    if not isinstance(res, str) or res in ("0x", ""):
        raise ValueError("empty_uint")
    return int(res, 16)


def _words(data):
    h = data[2:] if isinstance(data, str) and data.startswith("0x") else (data or "")
    if len(h) % 64 != 0:
        h = h[: (len(h) // 64) * 64]
    return [h[i:i + 64] for i in range(0, len(h), 64)]


def _to_int(hexword):
    return int(hexword, 16) if hexword else 0


def _to_signed(hexword):
    v = _to_int(hexword)
    if v >= (1 << 255):
        v -= (1 << 256)
    return v


def _dec_v2(log):
    w = _words(log.get("data") if isinstance(log, dict) else None)
    if len(w) < 4:
        return None
    a0in, a1in, a0out, a1out = _to_int(w[0]), _to_int(w[1]), _to_int(w[2]), _to_int(w[3])
    if a0in > 0 and a1out > 0:
        return (0, a0in, 1, a1out)
    if a1in > 0 and a0out > 0:
        return (1, a1in, 0, a0out)
    return None


def _dec_v3(log):
    w = _words(log.get("data") if isinstance(log, dict) else None)
    if len(w) < 5:
        return None
    a0, a1 = _to_signed(w[0]), _to_signed(w[1])
    if a0 > 0 and a1 < 0:
        return (0, a0, 1, -a1)
    if a0 < 0 and a1 > 0:
        return (1, a1, 0, -a0)
    return None


def _llama_prices(tokens):
    out = {}
    toks = [t.lower() for t in tokens]
    for i in range(0, len(toks), 50):
        part = toks[i:i + 50]
        url = "https://coins.llama.fi/prices/current/" + ",".join(f"{CHAIN}:{t}" for t in part)
        r = requests.get(url, timeout=15)
        j = r.json()
        coins = j.get("coins", {}) if isinstance(j, dict) else {}
        for k, v in coins.items():
            addr = k.split(":")[-1].lower()
            if isinstance(v, dict) and v.get("price") is not None:
                out[addr] = {"price": float(v["price"]), "decimals": v.get("decimals")}
    return out


def step(state):
    global _rpc_count
    _rpc_count = 0
    t0 = time.time()
    errors = 0
    opportunities = 0
    est_total = 0.0
    positive = 0

    try:
        head = int(_rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "latest": {"chain": CHAIN, "error": "blockNumber",
                           "elapsed_sec": round(time.time() - t0, 2)}}

    cursor = int(state.get("cursor") or 0)
    if cursor <= 0 or cursor > head or (head - cursor) > 20000:
        cursor = max(0, head - INIT_BLOCKS)

    gas_price = 0
    try:
        gas_price = int(_rpc("eth_gasPrice", []), 16)
    except Exception:
        errors += 1

    native_price = 0.0
    try:
        pinfo0 = _llama_prices([NATIVE_TOKEN])
        native_price = float((pinfo0.get(NATIVE_TOKEN.lower()) or {}).get("price") or 0.0)
    except Exception:
        errors += 1

    latest = {
        "chain": CHAIN, "head": head, "from_block": cursor + 1,
        "gas_price_gwei": round(gas_price / 1e9, 4) if gas_price else 0.0,
        "native_price_usd": native_price,
    }

    try:
        all_logs = []
        cur = cursor
        blocks_scanned = 0
        chunk = CHUNK
        while cur < head and blocks_scanned < MAX_BLOCKS_PER_RUN and (time.time() - t0) < TIME_BUDGET:
            to_blk = min(cur + chunk, head)
            try:
                logs = _rpc("eth_getLogs", [{
                    "fromBlock": hex(cur + 1), "toBlock": hex(to_blk),
                    "topics": [[V2_SWAP, V3_SWAP]],
                }], timeout=20)
                if not isinstance(logs, list):
                    raise ValueError("logs_not_list")
                all_logs.extend(logs)
                blocks_scanned += (to_blk - cur)
                cur = to_blk
            except Exception:
                if chunk > MIN_CHUNK:
                    chunk = max(MIN_CHUNK, chunk // 2)
                    continue
                errors += 1
                break
        state["cursor"] = cur
        latest["blocks_scanned"] = blocks_scanned
        latest["logs"] = len(all_logs)

        by_pool_block = {}
        by_pool_blocks = {}
        for lg in all_logs:
            if not isinstance(lg, dict):
                continue
            try:
                addr = str(lg.get("address", "")).lower()
                blk = int(lg.get("blockNumber", "0x0"), 16)
                li = int(lg.get("logIndex", "0x0") or "0x0", 16)
                topics = lg.get("topics") or []
                topic0 = str(topics[0]).lower() if topics else ""
            except Exception:
                continue
            if topic0 == V2_SWAP:
                sw = _dec_v2(lg)
                kind = "v2"
            elif topic0 == V3_SWAP:
                sw = _dec_v3(lg)
                kind = "v3"
            else:
                continue
            if not sw:
                continue
            rec = {
                "pool": addr, "block": blk, "log_index": li,
                "tx": str(lg.get("transactionHash", "")).lower(),
                "dir": sw[0], "paid_raw": sw[1], "recv_dir": sw[2], "recv_raw": sw[3], "kind": kind,
            }
            by_pool_block.setdefault((addr, blk), []).append(rec)
            by_pool_blocks.setdefault(addr, []).append(rec)

        pairs = []
        for (addr, blk), lst in by_pool_block.items():
            if len(lst) < 2:
                continue
            lst.sort(key=lambda x: x["log_index"])
            for i in range(len(lst) - 1):
                a, b = lst[i], lst[i + 1]
                if a["dir"] == b["dir"]:
                    continue
                if a["tx"] == b["tx"]:
                    continue
                pairs.append({"pool": addr, "block": blk, "first": a, "second": b})
        if len(pairs) > MAX_PAIRS:
            pairs = pairs[-MAX_PAIRS:]
        latest["pairs"] = len(pairs)

        uniq_pools = []
        seen = set()
        for p in pairs:
            if p["pool"] not in seen:
                seen.add(p["pool"])
                uniq_pools.append(p["pool"])
        uniq_pools = uniq_pools[:MAX_POOLS]
        pool_set = set(uniq_pools)
        pairs = [p for p in pairs if p["pool"] in pool_set]

        for pool in uniq_pools:
            if pool in _pool_tokens:
                continue
            try:
                t0a = _call_addr(pool, SEL_TOKEN0)
                t1a = _call_addr(pool, SEL_TOKEN1)
            except Exception:
                continue
            if t0a and t1a and t0a != t1a and t0a != "0x" + "0" * 40:
                _pool_tokens[pool] = (t0a, t1a)

        ready = []
        tokens = set()
        for p in pairs:
            tks = _pool_tokens.get(p["pool"])
            if not tks:
                continue
            p["token0"], p["token1"] = tks
            tokens.add(tks[0])
            tokens.add(tks[1])
            ready.append(p)
        latest["pools_resolved"] = len([p for p in uniq_pools if p in _pool_tokens])

        prices = {}
        if tokens:
            try:
                pinfo = _llama_prices(tokens)
            except Exception:
                pinfo = {}
                errors += 1
            for a, info in pinfo.items():
                if info.get("price"):
                    prices[a] = float(info["price"])
                d = info.get("decimals")
                if isinstance(d, int) and a not in _token_dec:
                    _token_dec[a] = d

        decs = {}
        for a in tokens:
            d = _token_dec.get(a)
            if d is None:
                try:
                    d = _call_uint(a, SEL_DECIMALS)
                    if not (0 <= d <= 36):
                        d = None
                except Exception:
                    d = None
                if d is not None:
                    _token_dec[a] = d
            if d is not None:
                decs[a] = d

        candidates = []
        unpriced = 0
        for p in ready:
            t0a, t1a = p["token0"], p["token1"]
            f, s = p["first"], p["second"]
            pf = t0a if f["dir"] == 0 else t1a
            rf = t0a if f["recv_dir"] == 0 else t1a
            ps = t0a if s["dir"] == 0 else t1a
            rs = t0a if s["recv_dir"] == 0 else t1a
            if any(x not in decs or x not in prices for x in (pf, rf, ps, rs)):
                unpriced += 1
                continue
            paid_f = f["paid_raw"] / (10 ** decs[pf])
            recv_f = f["recv_raw"] / (10 ** decs[rf])
            paid_s = s["paid_raw"] / (10 ** decs[ps])
            recv_s = s["recv_raw"] / (10 ** decs[rs])
            if paid_f <= 0 or recv_f <= 0 or paid_s <= 0 or recv_s <= 0:
                continue
            paid_f_usd = paid_f * prices[pf]
            if paid_f_usd < MIN_FIRST_USD:
                continue
            fair = prices[pf] / prices[rf] if prices[rf] > 0 else 0.0
            if fair <= 0:
                continue
            implied = recv_f / paid_f
            dist = abs(implied / fair - 1.0)
            if dist < MIN_DIST:
                continue
            paid_s_usd = paid_s * prices[ps]
            recv_s_usd = recv_s * prices[rs]
            if paid_s_usd < MIN_SECOND_USD:
                continue
            gross = recv_s_usd - paid_s_usd
            candidates.append({
                "pool": p["pool"], "block": p["block"],
                "tx_first": f["tx"], "tx_second": s["tx"],
                "first_usd": round(paid_f_usd, 4), "dist_pct": round(dist * 100.0, 3),
                "second_paid_usd": round(paid_s_usd, 4), "gross_usd": round(gross, 6),
                "second_dir": s["dir"], "second_block": s["block"],
            })

        latest["candidates_all"] = len(candidates)
        latest["unpriced_pairs"] = unpriced

        candidates.sort(key=lambda c: -c["first_usd"])
        selected = candidates[:MAX_OPPS]

        pool_swaps = {}
        for paddr, lst in by_pool_blocks.items():
            pool_swaps[paddr] = sorted(
                [(r["block"], r["log_index"], r["dir"]) for r in lst],
                key=lambda x: (x[0], x[1]),
            )

        def _revert_blocks(pool, second_block, second_dir):
            arr = pool_swaps.get(pool) or []
            for blk, _li, d in arr:
                if blk > second_block and d != second_dir:
                    return blk - second_block
            return None

        receipts = {}
        opps = []
        gas_list = []
        race_counts = {"won": 0, "lost": 0, "unknown": 0}

        for c in selected:
            if (time.time() - t0) > 52.0:
                break
            tx = c["tx_second"]
            gas_usd = None
            if tx in receipts:
                gas_usd = receipts[tx]
            elif tx:
                try:
                    rc = _rpc("eth_getTransactionReceipt", [tx], timeout=10)
                    if isinstance(rc, dict):
                        gu = int(rc.get("gasUsed") or "0x0", 16)
                        egp = rc.get("effectiveGasPrice")
                        gp = int(egp, 16) if egp else gas_price
                        if gu > 0 and gp > 0 and native_price > 0:
                            gas_usd = gu * gp / 1e18 * native_price
                    receipts[tx] = gas_usd
                except Exception:
                    errors += 1
                    receipts[tx] = None
            if gas_usd is None:
                if gas_price > 0 and native_price > 0:
                    gas_usd = GAS_UNITS_DEFAULT * gas_price / 1e18 * native_price
                else:
                    gas_usd = 0.0
            flash_fee = c["second_paid_usd"] * FLASH_FEE_RATE
            net = c["gross_usd"] - gas_usd - flash_fee
            c["gas_usd"] = round(gas_usd, 6)
            c["flash_fee_usd"] = round(flash_fee, 6)
            c["net_usd"] = round(net, 6)
            c["revert_blocks"] = _revert_blocks(c["pool"], c["second_block"], c["second_dir"])
            c["detect_block"] = head
            c["winner_block"] = c["second_block"]
            if c["second_block"] < head:
                c["race"] = "lost"
            else:
                c["race"] = "unknown"
            race_counts[c["race"]] = race_counts.get(c["race"], 0) + 1
            est_total += net
            if net > 0:
                positive += 1
            gas_list.append(gas_usd)
            opps.append(c)

        opportunities = len(opps)
        latest.update({
            "opportunities": opportunities,
            "positive": positive,
            "est_net_usd": round(est_total, 6),
            "gas_usd_avg": round(sum(gas_list) / len(gas_list), 6) if gas_list else 0.0,
            "race_counts": race_counts,
            "rpc_calls": _rpc_count,
            "elapsed_sec": round(time.time() - t0, 2),
        })
        details = sorted(opps, key=lambda x: -x["net_usd"])[:5]
        return {"opportunities": opportunities, "est_net_usd": round(est_total, 6),
                "positive": positive, "errors": errors, "latest": latest, "details": details}

    except Exception as e:  # noqa: BLE001
        return {"opportunities": opportunities, "est_net_usd": round(est_total, 6),
                "positive": positive, "errors": errors + 1,
                "latest": {"chain": CHAIN, "error": str(e)[:200],
                           "rpc_calls": _rpc_count,
                           "elapsed_sec": round(time.time() - t0, 2)}}

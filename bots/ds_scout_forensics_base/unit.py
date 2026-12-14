"""ds_scout_forensics_base（scout）：Base の稼ぎ手 0x0f0067cd… の 24 時間の取引を Transfer ログから集め、
receipt を 1 本ずつ分解して「両側の ERC20 純増×llama 実価格 − 実測ガス」を出す。bot-tx-forensics の型。
自己完結（requests と time のみ）。署名・送金・割り込みはしない。
"""
import time

import requests

INTERVAL_SEC = 3600
ENABLED = True

RELAY = "http://127.0.0.1:8545"
LANE = "research"
CHAIN = "base"
CALLER = "ds_scout_forensics_base"

TARGET = "0x0f0067cd819cb8f20bda62046daff7a2b5c88280"
WETH = "0x4200000000000000000000000000000000000006"

BLOCKS_24H = 43200          # Base は約 2 秒/ブロック
MAX_TX = 60                 # receipt を読む上限
MAX_LOGS_CALLS = 18         # eth_getLogs の呼び出し上限
MIN_TXS = 20                # 判定に使う最低取引数（判定役の指示 3）
MIN_POS_SHARE = 0.60
MIN_SIDE_USD = 0.02         # 両側それぞれの最小額（USD）。これ未満は片側・ほこり扱い
DEADLINE_SEC = 45

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WITHDRAWAL = "0x7fcf532c15f0a6db0bd6d0e038bea71d30d808c7d98cb3bf7268a95bf5081b65"
DEPOSIT = "0xe1fffcc4923d04b559f4d29a8bfc6cda04eb5b0d3c460751c2402c5c5cc9109c"


def _rpc(method, params, timeout=25):
    r = requests.post(
        f"{RELAY}/{LANE}/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"].get("message", j["error"])))
    return j.get("result")


def _pad(addr):
    return "0x" + "0" * 24 + addr[2:].lower()


def _gas_price_fallback():
    try:
        return int(_rpc("eth_gasPrice", []), 16)
    except Exception:
        return 0


def _token_decimals(tok):
    try:
        res = _rpc("eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"], timeout=15)
        if res and res != "0x":
            v = int(res, 16)
            if 0 <= v <= 36:
                return v
    except Exception:
        pass
    return 18


def _token_meta(tokens, state):
    """token -> (price_usd, decimals)。llama 実価格。30 分キャッシュ。"""
    cache = state.setdefault("token_meta", {})
    now = time.time()
    need = []
    for t in tokens:
        c = cache.get(t)
        if not c or now - float(c.get("ts", 0)) > 1800 or c.get("price") is None:
            need.append(t)
    for i in range(0, len(need), 25):
        part = need[i:i + 25]
        keys = ",".join(f"{CHAIN}:{t}" for t in part)
        try:
            j = requests.get(f"https://coins.llama.fi/prices/current/{keys}", timeout=20).json()
            coins = (j or {}).get("coins", {}) or {}
            for t in part:
                c = coins.get(f"{CHAIN}:{t}")
                if c and c.get("price"):
                    dec = c.get("decimals")
                    old = cache.get(t, {})
                    cache[t] = {
                        "price": float(c["price"]),
                        "decimals": int(dec) if dec is not None else old.get("decimals"),
                        "ts": now,
                    }
        except Exception:
            pass
    out = {}
    for t in tokens:
        c = cache.get(t)
        if not c or c.get("price") is None:
            continue
        dec = c.get("decimals")
        if dec is None:
            dec = _token_decimals(t)
            c["decimals"] = dec
        out[t] = (float(c["price"]), int(dec))
    if len(cache) > 400:
        for k in list(cache)[: len(cache) - 400]:
            if now - float(cache[k].get("ts", 0)) > 86400:
                cache.pop(k, None)
    state["token_meta"] = cache
    return out


def _eth_usd():
    for key in ("coingecko:ethereum", f"{CHAIN}:{WETH}"):
        try:
            j = requests.get(f"https://coins.llama.fi/prices/current/{key}", timeout=15).json()
            p = (((j or {}).get("coins") or {}).get(key) or {}).get("price")
            if p:
                return float(p)
        except Exception:
            continue
    return None


def _scan_transfer_txs(latest, deadline, errs):
    """TARGET への ERC20 Transfer ログから tx ハッシュ→ブロック番号を集める。"""
    topic = _pad(TARGET)
    start = max(0, latest - BLOCKS_24H + 1)
    found = {}
    chunk = 8000
    calls = 0
    hi = latest
    covered_bottom = latest + 1
    while hi >= start and calls < MAX_LOGS_CALLS and time.time() < deadline:
        lo = max(start, hi - chunk + 1)
        try:
            logs = _rpc("eth_getLogs", [{
                "fromBlock": hex(lo),
                "toBlock": hex(hi),
                "topics": [TRANSFER, None, topic],
            }], timeout=25)
            calls += 1
        except Exception:
            errs[0] += 1
            calls += 1
            if chunk <= 500:
                break
            chunk = max(500, chunk // 2)
            continue
        for lg in (logs or [])[:4000]:
            h = (lg.get("transactionHash") or "").lower()
            if h:
                found.setdefault(h, int(lg.get("blockNumber", "0x0"), 16))
        covered_bottom = lo
        if len(found) >= MAX_TX * 2:
            break
        hi = lo - 1
    covered = max(0, latest - covered_bottom + 1)
    return found, covered


def step(state):
    t_start = time.time()
    deadline = t_start + DEADLINE_SEC
    errs = [0]
    out = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "earners": []}

    try:
        latest = int(_rpc("eth_blockNumber", []), 16)
    except Exception:
        out["errors"] = 1
        out["reason"] = "block_number_failed"
        return out

    found, covered = _scan_transfer_txs(latest, deadline, errs)
    hashes = [h for h, _b in sorted(found.items(), key=lambda kv: -kv[1])][:MAX_TX]

    receipts = []
    for h in hashes:
        if time.time() > deadline:
            break
        try:
            rc = _rpc("eth_getTransactionReceipt", [h], timeout=20)
        except Exception:
            errs[0] += 1
            continue
        if not rc:
            continue
        try:
            if int(rc.get("status", "0x1"), 16) != 1:
                continue
        except Exception:
            pass
        receipts.append((h, rc))

    toks = {WETH}
    for _h, rc in receipts:
        for lg in (rc.get("logs") or []):
            a = (lg.get("address") or "").lower()
            if a:
                toks.add(a)
    meta = _token_meta(sorted(toks), state)
    eth_usd = _eth_usd()

    net_sum = 0.0
    positive = 0
    evaluated = 0
    gas_list = []
    peer_counts = {}
    tok_usd = {}
    evidence = []
    one_sided = 0
    dust = 0
    gp_fallback = None

    for h, rc in receipts:
        net = {}
        for lg in (rc.get("logs") or []):
            topics = lg.get("topics") or []
            if not topics:
                continue
            tpc0 = topics[0].lower()
            addr = (lg.get("address") or "").lower()
            data = lg.get("data") or "0x"
            if tpc0 == TRANSFER and len(topics) >= 3 and len(data) >= 66:
                frm = "0x" + topics[1][-40:]
                to = "0x" + topics[2][-40:]
                val = int(data[:66], 16)
                if to == TARGET:
                    net[addr] = net.get(addr, 0) + val
                if frm == TARGET:
                    net[addr] = net.get(addr, 0) - val
            elif addr == WETH and tpc0 == WITHDRAWAL and len(topics) >= 2 and len(data) >= 66:
                src = "0x" + topics[1][-40:]
                if src == TARGET:
                    net[WETH] = net.get(WETH, 0) + int(data[:66], 16)
            elif addr == WETH and tpc0 == DEPOSIT and len(topics) >= 2 and len(data) >= 66:
                dst = "0x" + topics[1][-40:]
                if dst == TARGET:
                    net[WETH] = net.get(WETH, 0) - int(data[:66], 16)

        inflow = 0.0
        outflow = 0.0
        for tok, delta in net.items():
            if delta == 0:
                continue
            mi = meta.get(tok)
            if not mi:
                continue
            price, dec = mi
            usd = delta / (10 ** dec) * price
            if usd > 0:
                inflow += usd
            else:
                outflow += -usd
            tok_usd[tok] = tok_usd.get(tok, 0.0) + abs(usd)

        if inflow < MIN_SIDE_USD or outflow < MIN_SIDE_USD:
            if inflow + outflow >= MIN_SIDE_USD:
                one_sided += 1
            else:
                dust += 1
            continue

        gas_usd = 0.0
        try:
            gu = int(rc.get("gasUsed", "0x0"), 16)
            gp = rc.get("effectiveGasPrice")
            if gp:
                price_wei = int(gp, 16)
            else:
                if gp_fallback is None:
                    gp_fallback = _gas_price_fallback()
                price_wei = gp_fallback
            if eth_usd and gu and price_wei:
                gas_usd = gu * price_wei / 1e18 * eth_usd
        except Exception:
            gas_usd = 0.0

        net_usd = inflow - outflow - gas_usd
        evaluated += 1
        net_sum += net_usd
        if net_usd > 0:
            positive += 1
        gas_list.append(gas_usd)
        to = (rc.get("to") or "").lower()
        if to:
            peer_counts[to] = peer_counts.get(to, 0) + 1
        evidence.append((net_usd, h))

    factor = 1.0
    if covered and covered < BLOCKS_24H * 0.9:
        factor = min(12.0, BLOCKS_24H / covered)
    count_report = int(round(evaluated * factor)) if evaluated else 0
    net_report = net_sum * factor
    pos_share = (positive / evaluated) if evaluated else 0.0

    earners = []
    if evaluated >= MIN_TXS and pos_share >= MIN_POS_SHARE and net_sum > 0:
        evidence.sort(key=lambda x: -x[0])
        top_contract = max(peer_counts.items(), key=lambda kv: kv[1])[0] if peer_counts else ""
        top_tokens = sorted(tok_usd.items(), key=lambda kv: -kv[1])[:3]
        tok_txt = ", ".join(f"{t}({v:.2f}$)" for t, v in top_tokens)
        method = (
            "bot-tx-forensics: Transfer/Withdraw ログの両側 ERC20 純増×llama 実価格 − 実測ガス。"
            f"評価 {evaluated} 件中プラス {positive} 件（{pos_share:.2f}）。"
            f"主な呼び出し先 {top_contract}、主なトークン {tok_txt}。"
            f"窓 {covered} ブロック（24h 換算 {factor:.1f} 倍）"
        )
        earners.append({
            "chain": CHAIN,
            "address": TARGET,
            "contract": top_contract,
            "method": method,
            "count_24h": count_report,
            "est_profit_usd_24h": round(net_report, 4),
            "gas_usd_avg": round((sum(gas_list) / len(gas_list)), 6) if gas_list else 0.0,
            "speed_race": "unknown",
            "positive_share": round(pos_share, 3),
            "n_evaluated": evaluated,
            "window_blocks": covered,
            "evidence_tx": [h for _n, h in evidence[:5]],
        })

    out.update({
        "opportunities": evaluated,
        "est_net_usd": round(net_sum, 4),
        "positive": positive,
        "errors": errs[0],
        "earners": earners,
        "chains_ok": 1,
        "txs_found": len(found),
        "txs_evaluated": evaluated,
        "window_blocks": covered,
        "one_sided_skipped": one_sided,
        "dust_skipped": dust,
        "positive_share": round(pos_share, 3),
        "eth_usd": eth_usd,
        "sec": round(time.time() - t_start, 2),
    })
    return out

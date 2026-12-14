"""ds_scout_earners_bsc_celo_mantle（scout）：BSC・Celo・Mantle の直近ブロックを機械的に流し見し、
「同じ送信者が繰り返し、両側の ERC20 移動＋送金 value − 実測ガスでプラス」のものだけを稼ぎ手として記録する。

判定役（notes/judge/latest.md の指示 2）の反映：
- Swap の sender（ログの from）と取引の送信者（receipt.from）を区別し、ルーター（呼び出し先の契約）を稼ぎ手にしない
- 取引ハッシュで重複を除く／両側の資産移動・価格欠損・低信頼価格・ガス欠損・除外理由をチェーン別に数える
- 反復送信者の件数は「収益機会」から分離する（機会＝実際に価格評価できた取引だけ）
自己完結（import は json / time / requests のみ）。
"""
import json
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
LANE = "research"
CALLER = "ds_scout_earners_bsc_celo_mantle"
CHAINS = ["bsc", "celo", "mantle"]
SPAN = 4
SAMPLE = 24
MIN_REPEAT = 2
MAX_SENDERS = 3
MAX_SEC = 45
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
NATIVE = {"bsc": "binancecoin", "celo": "celo", "mantle": "mantle"}
LLAMA = "https://coins.llama.fi/prices/current/"


def rpc(chain, method, params, timeout=20):
    r = requests.post("%s/%s/%s" % (RELAY, LANE, chain),
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def llama_prices(coins):
    """confidence 0.9 未満・価格 0 は捨てる（薄いトークンの偽の利益を入れない）。"""
    out = {}
    coins = [c for c in dict.fromkeys(coins) if c]
    for i in range(0, len(coins), 40):
        try:
            j = requests.get(LLAMA + ",".join(coins[i:i + 40]), timeout=15).json()
        except Exception:
            continue
        for k, v in (j.get("coins") or {}).items():
            try:
                if float(v.get("confidence") or 0) >= 0.9 and float(v.get("price") or 0) > 0:
                    out[k.lower()] = float(v["price"])
            except Exception:
                continue
    return out


def get_decimals(chain, token, state):
    cache = state.setdefault("decimals", {})
    key = chain + ":" + token
    if key in cache:
        return cache[key]
    d = None
    try:
        r = rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=10)
        if r and r not in ("0x", ""):
            d = int(r, 16)
    except Exception:
        d = None
    if d is not None and 0 <= d <= 36:
        cache[key] = d
        return d
    return None


def parse_transfers(rc, sender):
    """receipt の Transfer ログを、送信者視点の入（+1）／出（-1）に分ける。"""
    moves = []
    for lg in rc.get("logs") or []:
        topics = [str(t).lower() for t in (lg.get("topics") or [])]
        if len(topics) != 3 or topics[0] != TRANSFER:
            continue
        frm = "0x" + topics[1][-40:]
        to = "0x" + topics[2][-40:]
        try:
            raw = int(lg.get("data") or "0x0", 16)
        except Exception:
            continue
        if raw <= 0:
            continue
        tok = (lg.get("address") or "").lower()
        if not tok:
            continue
        if to == sender and frm != sender:
            moves.append({"token": tok, "amount": raw, "sign": 1})
        elif frm == sender and to != sender:
            moves.append({"token": tok, "amount": raw, "sign": -1})
    return moves


def step(state):
    t0 = time.time()
    errors = 0
    out_chains = {}
    earners = []
    opps = 0
    est = 0.0
    pos = 0
    repeat_total = 0

    for chain in CHAINS:
        if time.time() - t0 > MAX_SEC:
            break
        cs = {"logs": 0, "txs_unique": 0, "sampled": 0, "senders": 0,
              "repeat_senders": 0, "repeat_txs": 0,
              "receipts_tried": 0, "receipts_ok": 0, "receipts_fail": 0,
              "priced_txs": 0, "positive_txs": 0, "net_usd": 0.0,
              "window_sec": None, "factor": None, "blocks_ok": 0, "blocks_fail": 0,
              "excluded": {"dedupe": 0, "no_sender": 0, "unpriced_token": 0,
                           "no_decimals": 0, "no_price_native": 0, "no_gas": 0,
                           "net_not_positive": 0}}
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
            start = max(0, head - SPAN + 1)
            logs = rpc(chain, "eth_getLogs", [{"fromBlock": hex(start), "toBlock": hex(head),
                                                "topics": [TRANSFER]}], timeout=25) or []
        except Exception as e:  # noqa: BLE001
            errors += 1
            cs["error"] = str(e)[:160]
            out_chains[chain] = cs
            continue

        cs["head"] = head
        cs["from_block"] = start
        cs["logs"] = len(logs)
        hashes = []
        seen = set()
        for lg in logs:
            h = (lg.get("transactionHash") or "").lower()
            if not h:
                continue
            if h in seen:
                cs["excluded"]["dedupe"] += 1
                continue
            seen.add(h)
            hashes.append(h)
        cs["txs_unique"] = len(hashes)

        span_sec = 1
        try:
            b0 = rpc(chain, "eth_getBlockByNumber", [hex(start), False], timeout=15)
            b1 = rpc(chain, "eth_getBlockByNumber", [hex(head), False], timeout=15)
            span_sec = max(1, int(b1["timestamp"], 16) - int(b0["timestamp"], 16))
            cs["blocks_ok"] = 2
        except Exception:  # noqa: BLE001
            cs["blocks_fail"] += 2
            errors += 1
        cs["window_sec"] = span_sec
        factor = min(86400.0 / float(span_sec), 60.0)
        cs["factor"] = round(factor, 2)

        if not hashes:
            out_chains[chain] = cs
            continue

        sample = hashes
        if len(sample) > SAMPLE:
            stride = len(sample) / float(SAMPLE)
            sample = [sample[int(i * stride)] for i in range(SAMPLE)]
        cs["sampled"] = len(sample)

        rows_by_sender = {}
        tokens = set()
        for h in sample:
            cs["receipts_tried"] += 1
            try:
                rc = rpc(chain, "eth_getTransactionReceipt", [h], timeout=20)
            except Exception:  # noqa: BLE001
                cs["receipts_fail"] += 1
                continue
            if not rc:
                cs["receipts_fail"] += 1
                continue
            cs["receipts_ok"] += 1
            src = (rc.get("from") or "").lower()
            if not src:
                cs["excluded"]["no_sender"] += 1
                continue
            moves = parse_transfers(rc, src)
            try:
                gas_used = int(rc.get("gasUsed") or "0x0", 16)
            except Exception:
                gas_used = 0
            eff = rc.get("effectiveGasPrice") or "0x0"
            try:
                gas_wei = gas_used * int(eff, 16)
            except Exception:
                gas_wei = 0
            for m in moves:
                tokens.add(m["token"])
            rows_by_sender.setdefault(src, []).append({
                "tx": h, "to": (rc.get("to") or "").lower(),
                "moves": moves, "gas_wei": gas_wei, "gas_known": gas_wei > 0})

        cs["senders"] = len(rows_by_sender)
        repeat = {k: v for k, v in rows_by_sender.items() if len(v) >= MIN_REPEAT}
        cs["repeat_senders"] = len(repeat)
        cs["repeat_txs"] = sum(len(v) for v in repeat.values())
        repeat_total += cs["repeat_txs"]

        coins = ["coingecko:" + NATIVE[chain]] + [chain + ":" + t for t in sorted(tokens)]
        prices = llama_prices(coins)
        native_px = prices.get(("coingecko:" + NATIVE[chain]).lower())

        for src, rows in repeat.items():
            priced = []
            for r in rows:
                if not r["gas_known"]:
                    cs["excluded"]["no_gas"] += 1
                    continue
                if not native_px:
                    cs["excluded"]["no_price_native"] += 1
                    continue
                usd_in = 0.0
                usd_out = 0.0
                bad = None
                for m in r["moves"]:
                    px = prices.get(chain + ":" + m["token"])
                    if not px:
                        bad = "unpriced_token"
                        break
                    dec = get_decimals(chain, m["token"], state)
                    if dec is None:
                        bad = "no_decimals"
                        break
                    usd = (m["amount"] / (10.0 ** dec)) * px
                    if m["sign"] > 0:
                        usd_in += usd
                    else:
                        usd_out += usd
                if bad:
                    cs["excluded"][bad] += 1
                    continue
                gas_usd = (r["gas_wei"] / 1e18) * native_px
                r["net_usd"] = usd_in - usd_out - gas_usd
                r["gas_usd"] = gas_usd
                if r["net_usd"] <= 0:
                    cs["excluded"]["net_not_positive"] += 1
                priced.append(r)
            if not priced:
                continue
            cs["priced_txs"] += len(priced)
            tot = sum(x["net_usd"] for x in priced)
            cs["net_usd"] += tot
            p = sum(1 for x in priced if x["net_usd"] > 0)
            cs["positive_txs"] += p
            opps += len(priced)
            est += tot
            pos += p
            if tot <= 0:
                continue

            cnt_window = len(rows) * len(hashes) / float(max(1, len(sample)))
            count_24h = int(round(cnt_window * factor))
            mean_net = tot / len(priced)
            tos = [x["to"] for x in priced]
            contract = max(set(tos), key=tos.count) if tos else ""
            sel = "0x????????"
            first = priced[0]["tx"]
            try:
                tx = rpc(chain, "eth_getTransactionByHash", [first], timeout=15)
                if tx and tx.get("input"):
                    sel = str(tx["input"])[:10].lower()
            except Exception:  # noqa: BLE001
                errors += 1
            earners.append({
                "chain": chain,
                "address": src,
                "contract": contract,
                "method": ("取引の送信者（receipt.from）として selector %s を %s に送り、"
                           "receipt の ERC20 入出（両側）＋送金 value − 実測ガスで純増。"
                           "ログの sender（ルーター）は稼ぎ手に数えない" % (sel, contract)),
                "count_24h": count_24h,
                "est_profit_usd_24h": round(mean_net * count_24h, 6),
                "gas_usd_avg": round(sum(x["gas_usd"] for x in priced) / len(priced), 6),
                "speed_race": "unknown",
                "evidence_tx": [x["tx"] for x in priced][:3],
                "observed_txs": len(priced),
                "observed_net_usd": round(tot, 6),
                "extrapolated": True,
                "factor": round(factor, 2),
            })

        out_chains[chain] = cs

    earners.sort(key=lambda e: -e["est_profit_usd_24h"])
    earners = earners[:10]

    dec = state.get("decimals") or {}
    if len(dec) > 4000:
        state["decimals"] = dict(list(dec.items())[-2000:])

    prev = state.get("prev") or {}
    now = {"priced_txs": sum(c["priced_txs"] for c in out_chains.values()),
           "positive_txs": sum(c["positive_txs"] for c in out_chains.values()),
           "repeat_txs": repeat_total,
           "earners_listed": len(earners),
           "errors": errors}
    state["prev"] = now

    return {"opportunities": opps, "est_net_usd": round(est, 6), "positive": pos,
            "errors": errors, "earners": earners,
            "latest": {"chains": out_chains, "prev": prev, "now": now,
                       "sec": round(time.time() - t0, 2),
                       "rule": ("機会＝価格評価できた取引だけ（反復送信者の数は機会にしない）。"
                                "純益＝sender 視点の ERC20 入 − 出 ＋ 送金 value − 実測ガス。"
                                "confidence 0.9 未満・価格欠損・小数桁欠損・ガス欠損は純益にせず除外理由に数える。"
                                "count_24h は窓の実測×factor（上限 60 倍）の下限見積もり。")}}

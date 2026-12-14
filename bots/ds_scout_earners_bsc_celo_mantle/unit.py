"""ds_scout_earners_bsc_celo_mantle（v2）：bsc・celo・mantle の Swap から「取引の送信者」の稼ぎを測る。

ChatGPT 判定 2026-12-14 17:05 の指示 2 への修正:
- Swap イベントの sender（ふつうはルーター）を稼ぎ手にしない。稼ぎ手＝取引の送信者（tx.from）だけ。
- 取引ハッシュで重複を除く（txs_unique）。
- 両側（入る資産と出る資産）がそろった取引だけを純益として数える（one_sided は除外）。
- 価格欠損・低信頼価格（confidence<0.9）・小数桁欠損・ガス欠損・2,000 ドル超・ルーター風を
  除外理由に分けてチェーン別に数える。
- 反復した送信者の取引は repeat_txs として別に数える（機会＝価格評価できた取引）。
自己完結（他の bot・quantdesk を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_earners_bsc_celo_mantle"

CHAINS = {"bsc": 8, "celo": 10, "mantle": 20}
NATIVE_CG = {"bsc": "coingecko:binancecoin", "celo": "coingecko:celo", "mantle": "coingecko:mantle"}
SAMPLE = 20
MAX_NET_USD = 2000.0
MIN_CONF = 0.9


def _topic(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


SWAP_V2 = _topic("Swap(address,uint256,uint256,uint256,uint256,address)")
SWAP_V3 = _topic("Swap(address,address,int256,int256,uint160,uint128,int128)")
TRANSFER = _topic("Transfer(address,address,uint256)")


def _int(x, default=0):
    try:
        if isinstance(x, str):
            return int(x, 16) if x[:2].lower() == "0x" else int(x)
        return int(x)
    except Exception:  # noqa: BLE001
        return default


def _inc(d, k, n=1):
    d[k] = d.get(k, 0) + n


def rpc(chain, method, params, timeout=20):
    r = requests.post(f"{RELAY}/research/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if not isinstance(j, dict):
        raise RuntimeError("bad json")
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def _flows(receipt, who):
    """who 視点の ERC20 増減（トークンごとの raw 入・出）。"""
    flow = {}
    for lg in (receipt.get("logs") or []):
        tp = lg.get("topics") or []
        if len(tp) != 3:
            continue
        if (tp[0] or "").lower() != TRANSFER:
            continue
        try:
            frm = "0x" + tp[1][-40:].lower()
            to = "0x" + tp[2][-40:].lower()
        except Exception:  # noqa: BLE001
            continue
        amt = _int(lg.get("data"))
        if amt <= 0:
            continue
        tok = (lg.get("address") or "").lower()
        if not tok:
            continue
        cur = flow.setdefault(tok, [0, 0])
        if to == who:
            cur[0] += amt
        if frm == who:
            cur[1] += amt
    return {k: (v[0], v[1]) for k, v in flow.items() if v[0] or v[1]}


def _prices(chain, tokens, state):
    cache = state.setdefault("px", {}).setdefault(chain, {})
    missing = [t for t in tokens if t not in cache and t]
    for i in range(0, len(missing), 30):
        keys = [f"{chain}:{t}" for t in missing[i:i + 30]]
        try:
            j = requests.get("https://coins.llama.fi/prices/current/" + ",".join(keys),
                             params={"allowExtrapolation": "true"}, timeout=20).json()
            coins = (j or {}).get("coins") or {}
        except Exception:  # noqa: BLE001
            coins = {}
        for k, v in coins.items():
            t = str(k).split(":", 1)[-1].lower()
            cache[t] = {"price": v.get("price"), "dec": v.get("decimals"),
                        "conf": v.get("confidence", 0.0)}
    return cache


def _native(chain, state):
    n = state.setdefault("nat", {})
    if (n.get(chain) or {}).get("price"):
        return n[chain]
    try:
        j = requests.get("https://coins.llama.fi/prices/current/" + NATIVE_CG[chain], timeout=20).json()
        c = list(((j or {}).get("coins") or {}).values())
        n[chain] = {"price": c[0].get("price"), "conf": c[0].get("confidence", 0.0)} if c else {"price": None}
    except Exception:  # noqa: BLE001
        n.setdefault(chain, {"price": None})
    return n[chain]


def _decimals(chain, tok, state):
    c = state.setdefault("dec", {}).setdefault(chain, {})
    if tok in c:
        return c[tok]
    try:
        d = _int(rpc(chain, "eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"]), -1)
        if 0 <= d <= 36:
            c[tok] = d
            return d
    except Exception:  # noqa: BLE001
        pass
    return None


def scan_chain(chain, span, state):
    t_start = time.time()
    st = {"logs": 0, "logs_mode": "getLogs", "txs_unique": 0, "sampled": 0, "senders": 0,
          "repeat_senders": 0, "repeat_txs": 0, "receipts_tried": 0, "receipts_ok": 0,
          "receipts_fail": 0, "priced_txs": 0, "positive_txs": 0, "net_usd": 0.0,
          "net_pos_usd": 0.0, "window_sec": None, "factor": None, "blocks_ok": 0,
          "blocks_fail": 0, "excluded": {}, "errors": 0, "earners": []}
    try:
        head = _int(rpc(chain, "eth_blockNumber", []))
    except Exception as e:  # noqa: BLE001
        st["errors"] += 1
        st["error"] = str(e)[:140]
        return st
    from_block = max(0, head - span)

    cands = []
    try:
        logs = rpc(chain, "eth_getLogs", [{"fromBlock": hex(from_block), "toBlock": hex(head),
                                            "topics": [[SWAP_V2, SWAP_V3]]}]) or []
        st["logs"] = len(logs)
    except Exception as e:  # noqa: BLE001
        st["logs_mode"] = "blocks"
        st["logs_error"] = str(e)[:120]
        logs = []

    if logs:
        seen = set()
        for lg in logs:
            h = (lg.get("transactionHash") or "").lower()
            if not h or h in seen:
                continue
            seen.add(h)
            cands.append({"hash": h})
            if len(cands) >= SAMPLE:
                break
        st["txs_unique"] = len(seen)

    if not cands:
        if st["logs_mode"] == "getLogs":
            st["logs_mode"] = "blocks"
        for b in (head, head - 1):
            if b < from_block:
                break
            try:
                blk = rpc(chain, "eth_getBlockByNumber", [hex(b), True]) or {}
                st["blocks_ok"] += 1
            except Exception:  # noqa: BLE001
                st["blocks_fail"] += 1
                continue
            for tx in (blk.get("transactions") or []):
                if not isinstance(tx, dict):
                    continue
                if len((tx.get("input") or "0x")) <= 10:
                    continue
                cands.append({"hash": (tx.get("hash") or "").lower(), "tx": tx})
                if len(cands) >= SAMPLE:
                    break
            if len(cands) >= SAMPLE:
                break
        seen, uniq = set(), []
        for c in cands:
            if not c["hash"] or c["hash"] in seen:
                continue
            seen.add(c["hash"])
            uniq.append(c)
        cands = uniq
        st["txs_unique"] = len(cands)

    try:
        b1 = rpc(chain, "eth_getBlockByNumber", [hex(head), False]) or {}
        b0 = rpc(chain, "eth_getBlockByNumber", [hex(from_block), False]) or {}
        ws = max(1, _int(b1.get("timestamp")) - _int(b0.get("timestamp")))
        st["window_sec"] = ws
        st["factor"] = round(min(60.0, 86400.0 / ws), 2)
    except Exception:  # noqa: BLE001
        st["errors"] += 1

    recs, tok_all = [], set()
    for c in cands:
        if time.time() - t_start > 22:
            _inc(st["excluded"], "time_budget")
            break
        st["sampled"] += 1
        tx = c.get("tx")
        if tx is None:
            try:
                tx = rpc(chain, "eth_getTransactionByHash", [c["hash"]])
            except Exception:  # noqa: BLE001
                st["receipts_fail"] += 1
                _inc(st["excluded"], "tx_fetch_fail")
                continue
        if not tx:
            st["receipts_fail"] += 1
            _inc(st["excluded"], "tx_empty")
            continue
        sender = (tx.get("from") or "").lower()
        if not sender:
            _inc(st["excluded"], "no_sender")
            continue
        st["receipts_tried"] += 1
        try:
            rc = rpc(chain, "eth_getTransactionReceipt", [c["hash"]])
        except Exception:  # noqa: BLE001
            st["receipts_fail"] += 1
            _inc(st["excluded"], "receipt_fail")
            continue
        if not rc:
            st["receipts_fail"] += 1
            _inc(st["excluded"], "receipt_empty")
            continue
        st["receipts_ok"] += 1
        flows = _flows(rc, sender)
        gas_wei = _int(rc.get("gasUsed")) * _int(rc.get("effectiveGasPrice") or tx.get("gasPrice"))
        if gas_wei <= 0:
            _inc(st["excluded"], "no_gas")
            continue
        recs.append({"hash": c["hash"], "sender": sender, "to": (tx.get("to") or "").lower(),
                     "gas_wei": gas_wei, "value_wei": _int(tx.get("value")), "flows": flows})
        tok_all.update(flows.keys())

    px = _prices(chain, tok_all, state) if tok_all else {}
    nat_px = ((_native(chain, state) or {}).get("price")) or 0.0
    dec_left = [8]
    agg = {}

    for r in recs:
        inc_usd = out_usd = 0.0
        bad = set()
        n_in = n_out = 0
        for tok, (i_raw, o_raw) in r["flows"].items():
            p = px.get(tok) or {}
            if not p.get("price"):
                bad.add("unpriced_token")
                continue
            if (p.get("conf") or 0.0) < MIN_CONF:
                bad.add("low_confidence_price")
                continue
            dec = p.get("dec")
            if dec is None and dec_left[0] > 0:
                dec_left[0] -= 1
                dec = _decimals(chain, tok, state)
                if dec is not None:
                    p["dec"] = dec
            if dec is None:
                bad.add("no_decimals")
                continue
            unit = float(p["price"]) / (10 ** int(dec))
            if i_raw:
                inc_usd += i_raw * unit
                n_in += 1
            if o_raw:
                out_usd += o_raw * unit
                n_out += 1
        if r["value_wei"] > 0:
            out_usd += r["value_wei"] / 1e18 * nat_px
        if not nat_px:
            bad.add("no_price_native")
        gas_usd = r["gas_wei"] / 1e18 * nat_px
        if bad:
            for b in bad:
                _inc(st["excluded"], b)
            continue
        if n_in == 0 or n_out == 0:
            _inc(st["excluded"], "one_sided")
            continue
        net = inc_usd - out_usd - gas_usd
        if net > MAX_NET_USD:
            _inc(st["excluded"], "net_too_large")
            continue
        if r["to"] == r["sender"] or len(r["flows"]) > 6:
            _inc(st["excluded"], "router_like")
            continue
        st["priced_txs"] += 1
        if net > 0:
            st["positive_txs"] += 1
        st["net_usd"] += net
        a = agg.setdefault(r["sender"], {"nets": [], "gas": [], "to": r["to"], "ev": []})
        a["nets"].append(net)
        a["gas"].append(gas_usd)
        if len(a["ev"]) < 3:
            a["ev"].append(r["hash"])

    st["senders"] = len(agg)
    factor = st.get("factor") or 1.0
    for addr, a in agg.items():
        nets = a["nets"]
        cnt = len(nets)
        if cnt < 2:
            continue
        st["repeat_senders"] += 1
        st["repeat_txs"] += cnt
        tot = sum(nets)
        if tot <= 0:
            continue
        st["net_pos_usd"] += tot
        st["earners"].append({
            "chain": chain, "address": addr, "contract": a["to"],
            "method": "Swap を含む取引の送信者（tx.from）視点の ERC20 入−出−実測ガス",
            "count_24h": int(min(60, max(cnt, round(cnt * factor)))),
            "est_profit_usd_24h": round(min(MAX_NET_USD, tot * factor), 4),
            "gas_usd_avg": round(sum(a["gas"]) / cnt, 6),
            "speed_race": "unknown",
            "evidence_tx": a["ev"],
        })
    st["earners"].sort(key=lambda e: -float(e.get("est_profit_usd_24h") or 0))
    st["earners"] = st["earners"][:10]
    return st


def step(state):
    if not isinstance(state, dict):
        state = {}
    t0 = time.time()
    errors = 0
    per, earners = {}, []
    for chain, span in CHAINS.items():
        if time.time() - t0 > 45:
            per[chain] = {"errors": 1, "skipped": "time_budget"}
            errors += 1
            continue
        try:
            st = scan_chain(chain, span, state)
        except Exception as e:  # noqa: BLE001
            errors += 1
            per[chain] = {"errors": 1, "error": str(e)[:140]}
            continue
        errors += int(st.get("errors") or 0)
        earners.extend(st.pop("earners", []) or [])
        per[chain] = st
    earners.sort(key=lambda e: -float(e.get("est_profit_usd_24h") or 0))
    earners = earners[:10]
    opp = sum(int(v.get("priced_txs") or 0) for v in per.values())
    pos = sum(int(v.get("positive_txs") or 0) for v in per.values())
    est = round(sum(float(v.get("net_pos_usd") or 0.0) for v in per.values()), 4)
    return {"errors": errors, "opportunities": opp, "positive": pos, "est_net_usd": est,
            "earners_listed": len(earners), "earners": earners, "chains": per,
            "sec": round(time.time() - t0, 2),
            "rule": "稼ぎ手＝取引の送信者（tx.from）。Swap の sender（ルーター）は使わない。"
                    "機会＝価格評価できた取引。反復送信者の取引は repeat_txs として別に数える。"
                    "count_24h は窓の実測×factor（上限 60 倍）の下限見積もり。"}

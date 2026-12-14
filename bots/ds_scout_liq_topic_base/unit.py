"""ds_scout_liq_topic_base（scout）：Base の清算イベントを topic0 全走査で拾い、繰り返し利益を出している清算者（送信者と、その呼び出し先の契約）を earners として返す。

- アドレス一覧に依存しない：keccak で作った topic0（Aave 系 LiquidationCall / Compound 系
  LiquidateBorrow / Morpho Blue Liquidate / Comet AbsorbDebt）で research レーンの getLogs を引く。
  ノードが address 無しの getLogs を拒む場合は Aave v3 Pool(Base) と Morpho Blue に絞って再試行する。
- 利益は実際の値だけ：Aave 型は liquidatedCollateralAmount×api.llama.fi 価格 − debtToCover×同価格
  − 実測ガス（gasUsed×effectiveGasPrice×ETH 価格）。それ以外は receipt の ERC20 実 Transfer の
  純増×価格 − 実測ガス。価格の取れないトークンは 0 と数え、unpriced_tokens に件数を出す（下限）。
- 送信・署名・鍵・ファイル操作・他 bot の import はしない。
"""
import json
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_liq_topic_base"
CHAIN = "base"
CHUNK = 1000
MAX_CHUNKS = 2
MAX_TX = 8
LLAMA = "https://coins.llama.fi/prices/current/"
WETH = "0x4200000000000000000000000000000000000006"
AAVE_POOL_BASE = "0xa238dd80c259a72e81d7e4664a9801593f98d1c5"
MORPHO_BLUE = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"

AAVE_SIG = "LiquidationCall(address,address,address,uint256,uint256,address,bool)"
SIGS = {
    AAVE_SIG: "Aave系LiquidationCall",
    "LiquidateBorrow(address,address,uint256,address,uint256)": "Compound系LiquidateBorrow",
    "Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)": "MorphoLiquidate",
    "AbsorbDebt(address,address,uint256,uint256)": "CometAbsorbDebt",
}


def topic0(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


def rpc(method, params, timeout=25):
    r = requests.post(f"{RELAY}/research/{CHAIN}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if "error" in j:
        msg = (j.get("error") or {}).get("message") or str(j.get("error"))
        raise RuntimeError(f"{method}:{str(msg)[:120]}")
    return j.get("result")


def get_logs(frm, to, topics, address=None):
    flt = {"fromBlock": hex(frm), "toBlock": hex(to), "topics": topics}
    if address:
        flt["address"] = address
    return rpc("eth_getLogs", [flt]) or []


def llama_prices(addrs):
    out = {}
    addrs = [a.lower() for a in dict.fromkeys(addrs) if a and a.startswith("0x")]
    if not addrs:
        return out
    try:
        url = LLAMA + ",".join(f"{CHAIN}:{a}" for a in addrs[:25])
        j = requests.get(url, timeout=20).json()
        for k, v in (j.get("coins") or {}).items():
            a = k.split(":")[-1].lower()
            p = v.get("price")
            if p:
                out[a] = float(p)
    except Exception:  # noqa: BLE001
        pass
    return out


def decimals_of(state, tok):
    cache = state.setdefault("decimals", {})
    if tok in cache:
        return cache[tok]
    d = None
    try:
        res = rpc("eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"])
        if res and res != "0x":
            v = int(res, 16)
            if 0 <= v <= 36:
                d = v
    except Exception:  # noqa: BLE001
        d = None
    cache[tok] = d
    return d


def step(state):
    t_start = time.time()
    errors = []
    state.setdefault("last_block", {})
    tnames = {topic0(s): n for s, n in SIGS.items()}
    aave_topic = topic0(AAVE_SIG)
    transfer_topic = topic0("Transfer(address,address,uint256)")
    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception as e:  # noqa: BLE001
        return {"errors": 1, "error_detail": [f"blockNumber:{str(e)[:100]}"], "earners": [],
                "opportunities": 0, "est_net_usd": 0.0, "positive": 0}

    prev = state["last_block"].get(CHAIN)
    start = (prev + 1) if prev else (head - CHUNK + 1)
    if start < head - CHUNK * MAX_CHUNKS * 6:
        start = head - CHUNK * MAX_CHUNKS * 6
    if start >= head:
        start = head - CHUNK + 1
    start = max(1, start)

    events, scanned_to, chunks, ok_calls = [], start - 1, 0, 0
    for i in range(MAX_CHUNKS):
        frm = start + i * CHUNK
        if frm > head:
            break
        to = min(head, frm + CHUNK - 1)
        for tp, name in tnames.items():
            try:
                logs = get_logs(frm, to, [tp])
                ok_calls += 1
            except Exception as e:  # noqa: BLE001
                errors.append(f"logs:{name}:{str(e)[:70]}")
                continue
            for lg in logs:
                events.append({"tx": lg.get("transactionHash"),
                               "block": int(lg.get("blockNumber") or "0x0", 16),
                               "name": name, "tp": tp, "log": lg})
        scanned_to = to
        chunks += 1

    if ok_calls == 0 and errors:
        for i in range(MAX_CHUNKS):
            frm = start + i * CHUNK
            if frm > head:
                break
            to = min(head, frm + CHUNK - 1)
            for addr in (AAVE_POOL_BASE, MORPHO_BLUE):
                try:
                    logs = get_logs(frm, to, [aave_topic], address=addr)
                    ok_calls += 1
                except Exception as e:  # noqa: BLE001
                    errors.append(f"logs_fb:{addr[:10]}:{str(e)[:60]}")
                    continue
                for lg in logs:
                    events.append({"tx": lg.get("transactionHash"),
                                   "block": int(lg.get("blockNumber") or "0x0", 16),
                                   "name": "Aave系LiquidationCall", "tp": aave_topic, "log": lg})
            scanned_to = max(scanned_to, to)

    state["last_block"][CHAIN] = max(scanned_to, prev or 0)

    uniq, seen = [], set()
    for ev in sorted(events, key=lambda x: -x["block"]):
        tx = ev.get("tx")
        if not tx or tx in seen:
            continue
        seen.add(tx)
        uniq.append(ev)
        if len(uniq) >= MAX_TX:
            break

    recs = {}
    for ev in uniq:
        try:
            rec = rpc("eth_getTransactionReceipt", [ev["tx"]])
            if rec:
                recs[ev["tx"]] = rec
        except Exception as e:  # noqa: BLE001
            errors.append(f"receipt:{ev['tx'][:12]}:{str(e)[:60]}")

    aave_evs, toks = {}, set()
    for ev in uniq:
        if ev["tp"] == aave_topic:
            try:
                tps = ev["log"].get("topics") or []
                coll = "0x" + tps[1][-40:].lower()
                debt = "0x" + tps[2][-40:].lower()
                aave_evs[ev["tx"]] = (coll, debt, ev["log"].get("data") or "0x")
                toks.add(coll)
                toks.add(debt)
            except Exception:  # noqa: BLE001
                pass
        rec = recs.get(ev["tx"])
        if not rec:
            continue
        liq = (rec.get("from") or "").lower()
        ctr = (rec.get("to") or "").lower()
        for lg2 in rec.get("logs") or []:
            tps = lg2.get("topics") or []
            if len(tps) != 3 or (tps[0] or "").lower() != transfer_topic:
                continue
            try:
                src = "0x" + tps[1][-40:].lower()
                dst = "0x" + tps[2][-40:].lower()
            except Exception:  # noqa: BLE001
                continue
            if src in (liq, ctr) or dst in (liq, ctr):
                a = (lg2.get("address") or "").lower()
                if a:
                    toks.add(a)
    toks.add(WETH)
    px = llama_prices(sorted(toks))
    eth_usd = px.get(WETH, 0.0)

    per, profits, unpriced, pos = {}, [], 0, 0
    for ev in uniq:
        rec = recs.get(ev["tx"])
        if not rec:
            continue
        liq = (rec.get("from") or "").lower()
        ctr = (rec.get("to") or "").lower()
        try:
            gas_used = int(rec.get("gasUsed") or "0x0", 16)
            gas_price = int(rec.get("effectiveGasPrice") or rec.get("gasPrice") or "0x0", 16)
            gas_usd = gas_used * gas_price / 1e18 * eth_usd
        except Exception:  # noqa: BLE001
            gas_usd = 0.0
        profit = None
        if ev["tx"] in aave_evs:
            coll, debt, data = aave_evs[ev["tx"]]
            words = [data[i:i + 64] for i in range(2, len(data), 64)] if data.startswith("0x") else []
            try:
                debt_amt = int(words[0], 16)
                coll_amt = int(words[1], 16)
                dc, dd = decimals_of(state, coll), decimals_of(state, debt)
                pc, pd = px.get(coll), px.get(debt)
                if dc is not None and dd is not None and pc and pd:
                    profit = coll_amt / 10 ** dc * pc - debt_amt / 10 ** dd * pd - gas_usd
            except Exception:  # noqa: BLE001
                profit = None
        if profit is None:
            net, up = {}, 0
            for lg2 in rec.get("logs") or []:
                tps = lg2.get("topics") or []
                if len(tps) != 3 or (tps[0] or "").lower() != transfer_topic:
                    continue
                try:
                    src = "0x" + tps[1][-40:].lower()
                    dst = "0x" + tps[2][-40:].lower()
                    val = int(lg2.get("data") or "0x0", 16)
                except Exception:  # noqa: BLE001
                    continue
                tok = (lg2.get("address") or "").lower()
                if not tok:
                    continue
                if dst in (liq, ctr):
                    net[tok] = net.get(tok, 0) + val
                if src in (liq, ctr):
                    net[tok] = net.get(tok, 0) - val
            e = 0.0
            for tok, val in net.items():
                if val == 0:
                    continue
                p = px.get(tok)
                d = decimals_of(state, tok)
                if not p or d is None:
                    up += 1
                    continue
                e += val / 10 ** d * p
            profit = e - gas_usd
            unpriced += up
        profits.append(profit)
        if profit > 0:
            pos += 1
        cur = per.setdefault(liq or "(unknown)",
                             {"count": 0, "profit": 0.0, "gas": 0.0, "contract": ctr,
                              "tx": [], "names": set()})
        cur["count"] += 1
        cur["profit"] += profit
        cur["gas"] += gas_usd
        cur["names"].add(ev["name"])
        if len(cur["tx"]) < 3:
            cur["tx"].append(ev["tx"])

    bt = 2.0
    try:
        b1 = rpc("eth_getBlockByNumber", [hex(start), False])
        b2 = rpc("eth_getBlockByNumber", [hex(max(start, scanned_to)), False])
        dt = int(b2.get("timestamp") or "0x0", 16) - int(b1.get("timestamp") or "0x0", 16)
        dn = int(b2.get("number") or "0x0", 16) - int(b1.get("number") or "0x0", 16)
        if dn > 0 and dt > 0:
            bt = dt / dn
    except Exception as e:  # noqa: BLE001
        errors.append(f"block_time:{str(e)[:60]}")
    span = max(60.0, (max(1, scanned_to - start + 1)) * bt)
    factor = min(50.0, 86400.0 / span)

    earners = []
    for addr, v in sorted(per.items(), key=lambda kv: -kv[1]["profit"])[:10]:
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": v["contract"],
            "method": ("清算(" + "/".join(sorted(v["names"])) + ")を繰り返す清算者。利益＝Aave 型は"
                       "liquidatedCollateralAmount×llama 価格−debtToCover×同価格、それ以外は receipt の"
                       "ERC20 実 Transfer 純増×価格。いずれも実測ガス(USD)を控除"),
            "count_24h": int(round(v["count"] * factor)),
            "est_profit_usd_24h": round(v["profit"] * factor, 4),
            "gas_usd_avg": round(v["gas"] / max(1, v["count"]), 6),
            "speed_race": "unknown",
            "evidence_tx": v["tx"],
        })

    return {
        "opportunities": len(events),
        "est_net_usd": round(sum(profits), 6) if profits else 0.0,
        "positive": pos,
        "errors": len(errors),
        "error_detail": errors[:8],
        "earners": earners,
        "scanned": {CHAIN: {"from": start, "to": max(start, scanned_to), "chunks": chunks,
                            "events": len(events), "sampled_tx": len(uniq),
                            "block_time_sec": round(bt, 2), "factor": round(factor, 2),
                            "unpriced_tokens": unpriced, "calls_ok": ok_calls}},
        "eth_usd": round(eth_usd, 2),
        "sec": round(time.time() - t_start, 2),
        "note": ("Base の清算イベント(LiquidationCall/LiquidateBorrow/Liquidate/AbsorbDebt)を topic0 で"
                 "アドレス非依存に走査し、送信者とその呼び出し先を清算者として集計。利益は実額ベース"
                 "（Aave 型は担保額−返済額−実測ガス、他は ERC20 実 Transfer 純増−実測ガス）。24h 換算は"
                 "観測ブロック幅×実測ブロック秒の外挿（上限50倍）。送信・署名はしない。"),
    }

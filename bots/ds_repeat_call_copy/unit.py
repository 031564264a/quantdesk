"""ds_repeat_call_copy（runner の単位）：確認済みの稼ぎ手が「同じ契約・同じ関数を小さく繰り返す」手口を、
実測の純益と『後からでも同じ呼び出しが成立するか（スロットが残っているか）』で測る paper 単位。

まねる相手（notes/earners）:
- polygon-0x131a714d.md（本物と確認済み）: 呼び出し先 0x25a4b842cb200e9148ff5a11babf80488c8d8b07 / 関数 0xd9f0f7f5。
  24 時間 120 回・推定 +9.51 ドル・平均ガス 0.0034 ドル（＝小さく繰り返す手口）。
- polygon-0xafd2e429.md（u_earner_follow で plausible）: 同じ契約・同じ関数。追跡 36 件・純益中央値 +0.62 ドル・
  プラス率 91.7%。
- bsc-0x0a0f9f7b.md / bsc-0x9f842adb.md / bsc-0xe7cd22dd.md（本物と確認済み）: 別チェーンの同じ「小さく繰り返す」
  手口（0x0dac3134 / 0x50e003be / 0x67656e33、1 回 1〜1.5 ドル・ガス 0.004 ドル）。

測り方（すべて実際の値）:
1. 対象契約が直近に出すログから、対象関数を直接呼んだ取引を拾う（全送信者。mempool は見ない＝割り込みではない）。
2. 送信者視点の ERC20 純増×llama 実価格（小数桁は llama → トークンの decimals()）− 実測ガス
   （gasUsed×effectiveGasPrice×ネイティブ実価格）− 送ったネイティブ value で純益を出す。
3. 純益がプラスで、かつ何かを支払っている呼び出しだけを「機会」にする（無料の受け取り pure_receipt は
   まねできないので機会にせず件数だけ残す）。
4. 機会ごとに同じ calldata を latest で eth_call し、成立すれば race=won（後からでもスロットが残っていた）、
   リバートなら lost、中継の失敗なら unknown。won の実測純益だけを est_net_usd に足す。
送信・署名・鍵は扱わない（paper）。
"""
import time

import requests

INTERVAL_SEC = 300
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_repeat_call_copy"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
DECIMALS_SIG = "0x313ce567"
MAX_RECEIPTS = 12
MAX_CALL_TESTS = 4
MAX_LOGS = 400
PRICE_TTL = 900

TARGETS = [
    {"chain": "polygon", "contract": "0x25a4b842cb200e9148ff5a11babf80488c8d8b07", "selector": "0xd9f0f7f5",
     "span": 150},
    {"chain": "bsc", "contract": "0x278d858f05b94576c1e6f73285886876ff6ef8d2", "selector": "0x0dac3134",
     "span": 200},
    {"chain": "bsc", "contract": "0x2fba633d7b9bfe947cfa7d2d86aef05014b41024", "selector": "0x50e003be",
     "span": 200},
    {"chain": "bsc", "contract": "0xe2fa480bd15c45574ccd3e7d6c95dd911bc7a238", "selector": "0x67656e33",
     "span": 200},
]

NATIVE_KEYS = {
    "polygon": ["polygon:0x0000000000000000000000000000000000001010",
                "polygon:0x0000000000000000000000000000000000000000",
                "coingecko:polygon-ecosystem-token", "coingecko:matic-network"],
    "bsc": ["bsc:0x0000000000000000000000000000000000001010",
            "bsc:0x0000000000000000000000000000000000000000",
            "coingecko:binancecoin"],
}


def rpc(chain, method, params, timeout=25):
    r = requests.post(f"{RELAY}/paper/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def prices(state, keys):
    """llama の実価格。キーは小文字の 'chain:token' か 'coingecko:id'。"""
    cache = state.setdefault("price_cache", {})
    now = int(time.time())
    need = [k for k in dict.fromkeys([x.lower() for x in keys if x])
            if k not in cache or now - int(cache[k].get("ts", 0)) > PRICE_TTL]
    if need:
        try:
            j = requests.get("https://coins.llama.fi/prices/current/" + ",".join(need), timeout=20).json()
            for k, v in (j.get("coins") or {}).items():
                cache[k.lower()] = {"price": v.get("price"), "decimals": v.get("decimals"), "ts": now}
        except Exception:  # noqa: BLE001
            pass
        for k in need:
            cache.setdefault(k, {"price": None, "decimals": None, "ts": now})
    return cache


def native_usd(state, chain):
    keys = NATIVE_KEYS.get(chain, [])
    c = prices(state, keys)
    for k in keys:
        v = c.get(k.lower()) or {}
        if v.get("price"):
            return float(v["price"]), k
    return None, None


def decimals_of(chain, token, state):
    dc = state.setdefault("dec_cache", {})
    t = token.lower()
    if t in dc:
        return dc[t]
    try:
        res = rpc(chain, "eth_call", [{"to": t, "data": DECIMALS_SIG}, "latest"])
        dc[t] = int(res, 16) if res and res != "0x" else None
    except Exception:  # noqa: BLE001
        dc[t] = None
    return dc[t]


def token_flows(logs, who):
    """送信者視点の ERC20 純増（トークン→数量）。ERC-20 の Transfer（topics 3 本）だけを見る。"""
    flows = {}
    for lg in logs or []:
        tp = lg.get("topics") or []
        if len(tp) != 3 or str(tp[0]).lower() != TRANSFER:
            continue
        try:
            amt = int(lg.get("data") or "0x0", 16)
        except Exception:  # noqa: BLE001
            continue
        f = "0x" + str(tp[1])[-40:].lower()
        t = "0x" + str(tp[2])[-40:].lower()
        tok = str(lg.get("address") or "").lower()
        if not tok:
            continue
        if t == who:
            flows[tok] = flows.get(tok, 0) + amt
        if f == who:
            flows[tok] = flows.get(tok, 0) - amt
    return {k: v for k, v in flows.items() if v}


def gas_cost_usd(rc, tx, state, chain):
    try:
        gu = int(rc.get("gasUsed") or "0x0", 16)
    except Exception:  # noqa: BLE001
        return None
    gp = rc.get("effectiveGasPrice") or tx.get("gasPrice")
    if not gp or gu <= 0:
        return None
    try:
        gpi = int(gp, 16)
    except Exception:  # noqa: BLE001
        return None
    nat, _ = native_usd(state, chain)
    if nat is None:
        return None
    return gu * gpi / 1e18 * nat


def call_test(chain, who, to, data, value):
    """同じ calldata が latest でも成立するか（スロットが残っているか）。"""
    try:
        r = requests.post(f"{RELAY}/paper/{chain}",
                          json={"jsonrpc": "2.0", "id": 1, "method": "eth_call",
                                "params": [{"from": who, "to": to, "data": data,
                                            "value": value or "0x0"}, "latest"]},
                          headers={"X-QD-Caller": CALLER}, timeout=25)
        j = r.json()
        if isinstance(j, dict) and j.get("error"):
            msg = str(j["error"]).lower()
            if "revert" in msg or "insufficient" in msg:
                return "lost", str(j["error"])[:120]
            return "unknown", str(j["error"])[:120]
        return "won", None
    except Exception as e:  # noqa: BLE001
        return "unknown", str(e)[:120]


def step(state):
    t0 = time.time()
    cum = state.setdefault("cum", {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0})
    by_chain = {}
    for t in TARGETS:
        by_chain.setdefault(t["chain"], []).append(t)

    stats, races = {}, []
    opp, est, pos, errs = 0, 0.0, 0, 0

    for chain, tgts in by_chain.items():
        st = {"logs": 0, "txs_unique": 0, "matching": 0, "receipts_ok": 0, "receipts_fail": 0,
              "priced": 0, "profitable": 0, "pure_receipt": 0, "opportunities": 0,
              "won": 0, "lost": 0, "unknown": 0, "est_net_usd": 0.0,
              "excluded": {"not_direct": 0, "reverted": 0, "no_transfer": 0, "no_price": 0,
                           "no_gas": 0, "net_not_positive": 0}}
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception as e:  # noqa: BLE001
            st["error"] = "head:" + str(e)[:120]
            errs += 1
            cum["errors"] += 1
            stats[chain] = st
            continue

        cursor = state.setdefault("cursor", {})
        cur = cursor.get(chain)
        span = max(int(t.get("span", 120)) for t in tgts)
        lo = head - span + 1
        if cur is None:
            start, missed = max(0, lo), 0
        else:
            start = max(cur + 1, lo)
            missed = max(0, lo - (cur + 1))
        st.update({"head": head, "from_block": start, "to_block": head, "missed_blocks": missed})
        if start > head:
            st["note"] = "no_new_blocks"
            stats[chain] = st
            continue

        addrs = [t["contract"].lower() for t in tgts]
        selmap = {t["contract"].lower(): t["selector"].lower() for t in tgts}
        try:
            logs = rpc(chain, "eth_getLogs",
                       [{"address": addrs, "fromBlock": hex(start), "toBlock": hex(head)}], timeout=40) or []
        except Exception as e:  # noqa: BLE001
            st["error"] = "getLogs:" + str(e)[:120]
            errs += 1
            cum["errors"] += 1
            stats[chain] = st
            continue  # cursor は進めない

        st["logs"] = len(logs)
        if len(logs) > MAX_LOGS:
            st["logs_truncated"] = len(logs) - MAX_LOGS
            logs = logs[:MAX_LOGS]
        hashes = list(dict.fromkeys(str(l.get("transactionHash")) for l in logs if l.get("transactionHash")))
        st["txs_unique"] = len(hashes)
        if len(hashes) > MAX_RECEIPTS:
            st["receipts_skipped"] = len(hashes) - MAX_RECEIPTS
        cursor[chain] = head

        for h in hashes[:MAX_RECEIPTS]:
            try:
                tx = rpc(chain, "eth_getTransactionByHash", [h])
                rc = rpc(chain, "eth_getTransactionReceipt", [h])
            except Exception:  # noqa: BLE001
                st["receipts_fail"] += 1
                errs += 1
                cum["errors"] += 1
                continue
            if not tx or not rc:
                st["receipts_fail"] += 1
                continue
            to = (tx.get("to") or "").lower()
            data = tx.get("input") or "0x"
            if to not in selmap or not data.lower().startswith(selmap[to]):
                st["excluded"]["not_direct"] += 1
                continue
            st["receipts_ok"] += 1
            st["matching"] += 1
            if str(rc.get("status", "0x1")) not in ("0x1", "1"):
                st["excluded"]["reverted"] += 1
                continue

            who = (tx.get("from") or "").lower()
            flows = token_flows(rc.get("logs") or [], who)
            if not flows:
                st["excluded"]["no_transfer"] += 1
                continue

            cache = prices(state, [f"{chain}:{tok}" for tok in flows])
            erc20_usd, ok = 0.0, True
            for tok, amt in flows.items():
                v = cache.get(f"{chain}:{tok}") or {}
                p, d = v.get("price"), v.get("decimals")
                if d is None:
                    d = decimals_of(chain, tok, state)
                if p is None or d is None:
                    ok = False
                    break
                erc20_usd += amt / (10 ** int(d)) * float(p)
            if not ok:
                st["excluded"]["no_price"] += 1
                continue

            gas = gas_cost_usd(rc, tx, state, chain)
            if gas is None:
                st["excluded"]["no_gas"] += 1
                continue

            val_usd = 0.0
            try:
                val = int(tx.get("value") or "0x0", 16)
            except Exception:  # noqa: BLE001
                val = 0
            if val:
                nat, _ = native_usd(state, chain)
                if nat is None:
                    st["excluded"]["no_gas"] += 1
                    continue
                val_usd = val / 1e18 * nat

            net = erc20_usd - gas - val_usd
            st["priced"] += 1
            if net <= 0:
                st["excluded"]["net_not_positive"] += 1
                continue
            st["profitable"] += 1
            if not any(a < 0 for a in flows.values()):
                # 何も払わず受け取っただけ（資格が必要な受け取り）。まねできないので機会にしない。
                st["pure_receipt"] += 1
                continue

            st["opportunities"] += 1
            opp += 1
            race, note = "unknown", None
            if st["won"] + st["lost"] + st["unknown"] < MAX_CALL_TESTS:
                race, note = call_test(chain, who, to, data, tx.get("value") or "0x0")
            st[race] += 1
            if race == "won":
                st["est_net_usd"] += net
                est += net
                pos += 1
            try:
                wb = int(rc.get("blockNumber") or "0x0", 16)
            except Exception:  # noqa: BLE001
                wb = 0
            races.append({"chain": chain, "tx": h, "contract": to, "selector": selmap[to],
                          "winner_block": wb, "detect_block": head, "race": race,
                          "net_usd": round(net, 6), "gas_usd": round(gas, 6), "note": note})

        stats[chain] = st

    cum["opportunities"] += opp
    cum["est_net_usd"] = round(cum["est_net_usd"] + est, 6)
    cum["positive"] += pos
    state["races"] = (state.get("races") or []) + races
    state["races"] = state["races"][-40:]

    return {"errors": errs, "opportunities": opp, "est_net_usd": round(est, 6), "positive": pos,
            "chains": stats, "races": races[-8:], "cum": dict(cum), "sec": round(time.time() - t0, 2),
            "rule": "機会＝対象契約の確認済み関数を直接呼び、送信者視点の ERC20 純増（llama 実価格・小数桁）"
                    "−実測ガス（gasUsed×effectiveGasPrice×ネイティブ実価格）−送った value がプラスで、"
                    "かつ何かを支払っている呼び出し。est_net_usd は同じ calldata を latest で eth_call して"
                    "成立した（won）ものだけ。won=後からでもスロットが残っていた／lost=もう成立しない／"
                    "unknown=中継の失敗。pure_receipt は無料受け取りでまねできないため機会にしない。"}

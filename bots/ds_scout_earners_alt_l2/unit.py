"""ds_scout_earners_alt_l2（scout）：中継 research レーンの alt L2 で、ERC20 Transfer ログから
「同じ送信者が繰り返し両側の取引（スワップ等）でプラスを出している」相手を探す。

- 片側だけの取引（入金・出金・Claim・エアドロップ）は数えない（送信者の ERC20 純増に正と負の両方が必要）。
- 価格は DefiLlama（coins.llama.fi）、ガスは receipt の gasUsed×effectiveGasPrice×ネイティブ実価格。
- 同じ (チェーン, 送信者, 呼び出し先) が 24 時間の観測で 20 件以上・プラス率 6 割以上・合計プラスのときだけ earners に出す。
- 署名・送金・ファイル操作なし。中継は research レーンだけ。自己完結。
"""
import json
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_earners_alt_l2"
HEADERS = {"X-QD-Caller": CALLER, "Content-Type": "application/json"}

TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

WINDOW_BLOCKS = 40
MAX_CATCHUP = 400
CHAINS_PER_RUN = 3
MAX_TXS_PER_CHAIN = 40
MAX_LOGS = 3000
MIN_TXS = 20
MIN_POS_SHARE = 0.6
MAX_ENTRIES = 500
PRICE_TTL = 900
TIME_BUDGET = 45.0

# 中継チェーン名 -> DefiLlama のチェーン接頭辞（違うものだけ）
LLAMA_PREFIX = {"zksync": "era", "avalanche": "avax"}

# 中継チェーン名 -> ネイティブ（ガス）トークンの coingecko id
NATIVE_CG = {
    "scroll": "ethereum", "blast": "ethereum", "zksync": "ethereum", "linea": "ethereum",
    "unichain": "ethereum", "ink": "ethereum", "soneium": "ethereum", "taiko": "ethereum",
    "mode": "ethereum", "zora": "ethereum", "lisk": "ethereum", "worldchain": "ethereum",
    "bob": "ethereum", "shape": "ethereum", "manta": "ethereum",
    "gnosis": "xdai", "metis": "metis-token", "moonbeam": "moonbeam",
    "kava": "kava", "opbnb": "binancecoin", "mantle": "mantle",
}

PRIORITY = [
    "scroll", "blast", "unichain", "ink", "soneium", "zksync", "taiko", "worldchain",
    "linea", "bob", "mode", "lisk", "zora", "shape", "manta", "gnosis",
    "opbnb", "metis", "moonbeam", "kava", "mantle",
]


def _rpc(chain, method, params, timeout=20):
    r = requests.post(
        f"{RELAY}/research/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers=HEADERS, timeout=timeout,
    )
    j = r.json()
    if "result" not in j:
        raise RuntimeError(json.dumps(j.get("error"))[:200])
    return j["result"]


def _relay_chains():
    try:
        j = requests.get(f"{RELAY}/", headers=HEADERS, timeout=10).json()
    except Exception:
        return set()
    out = set()
    for c in j.get("chains", []) or []:
        if isinstance(c, str):
            out.add(c)
        elif isinstance(c, dict):
            n = c.get("net") or c.get("name")
            if n:
                out.add(n)
    return out


def _prices(keys, cache):
    now = time.time()
    out = {}
    need = []
    for k in keys:
        c = cache.get(k)
        if c and now - c[1] < PRICE_TTL:
            out[k] = c[0]
        else:
            need.append(k)
    for i in range(0, len(need), 40):
        chunk = need[i:i + 40]
        try:
            j = requests.get(
                "https://coins.llama.fi/prices/current/" + ",".join(chunk), timeout=20
            ).json()
            coins = j.get("coins", {}) or {}
            for k in chunk:
                p = (coins.get(k) or {}).get("price")
                if p:
                    out[k] = float(p)
                    cache[k] = [float(p), now]
        except Exception:
            pass
    return out


def step(state):
    t0 = time.time()
    errors = 0
    stats = state.setdefault("stats", {})
    cache = state.setdefault("prices", {})
    last = state.setdefault("last", {})

    avail = _relay_chains()
    base = [c for c in PRIORITY if c in NATIVE_CG]
    chains_all = [c for c in base if (not avail or c in avail)]
    if not chains_all:
        chains_all = base[:3]

    n_ch = max(1, len(chains_all))
    cursor = int(state.get("cursor", 0)) % n_ch
    todo = [chains_all[(cursor + i) % n_ch] for i in range(min(CHAINS_PER_RUN, len(chains_all)))]
    state["cursor"] = (cursor + len(todo)) % n_ch

    chains_ok = 0
    blocks_scanned = 0
    two_sided = 0
    priced = 0
    unpriced = 0
    tx_cap_hit = 0

    for chain in todo:
        if time.time() - t0 > TIME_BUDGET:
            break
        try:
            head = int(_rpc(chain, "eth_blockNumber", []), 16)
        except Exception:
            errors += 1
            continue
        prev = last.get(chain)
        if prev is None or prev >= head:
            start = max(0, head - WINDOW_BLOCKS + 1)
        else:
            start = max(prev + 1, head - MAX_CATCHUP)
        end = min(head, start + WINDOW_BLOCKS - 1)
        if end < start:
            continue
        try:
            logs = _rpc(chain, "eth_getLogs", [{
                "fromBlock": hex(start), "toBlock": hex(end), "topics": [TRANSFER_TOPIC]}])
        except Exception:
            mid = start + (end - start) // 2
            try:
                logs = _rpc(chain, "eth_getLogs", [{
                    "fromBlock": hex(start), "toBlock": hex(mid), "topics": [TRANSFER_TOPIC]}])
                end = mid
            except Exception:
                errors += 1
                continue
        last[chain] = end
        blocks_scanned += end - start + 1
        logs = logs or []
        if len(logs) > MAX_LOGS:
            logs = logs[:MAX_LOGS]
            tx_cap_hit += 1
        chains_ok += 1

        txs = {}
        for lg in logs:
            t = lg.get("topics") or []
            if len(t) < 3:
                continue
            data = lg.get("data") or "0x"
            try:
                val = int(data, 16) if len(data) > 2 else 0
            except Exception:
                continue
            if val <= 0:
                continue
            h = lg.get("transactionHash")
            if not h:
                continue
            txs.setdefault(h, []).append(
                ((lg.get("address") or "").lower(),
                 "0x" + t[1][-40:].lower(), "0x" + t[2][-40:].lower(), val))

        hashes = list(txs.keys())
        if len(hashes) > MAX_TXS_PER_CHAIN:
            hashes = hashes[:MAX_TXS_PER_CHAIN]
            tx_cap_hit += 1
        if not hashes:
            continue

        cands = []
        for h in hashes:
            if time.time() - t0 > TIME_BUDGET:
                break
            try:
                rec = _rpc(chain, "eth_getTransactionReceipt", [h])
            except Exception:
                errors += 1
                continue
            if not rec or rec.get("status") not in ("0x1", 1, "1"):
                continue
            sender = (rec.get("from") or "").lower()
            contract = (rec.get("to") or "").lower()
            if not sender or not contract:
                continue
            delta = {}
            for token, frm, to, val in txs[h]:
                if frm == sender:
                    delta[token] = delta.get(token, 0) - val
                if to == sender:
                    delta[token] = delta.get(token, 0) + val
            delta = {k: v for k, v in delta.items() if v != 0}
            if not any(v < 0 for v in delta.values()) or not any(v > 0 for v in delta.values()):
                continue  # 片側（入金・出金・Claim）は数えない
            two_sided += 1
            try:
                gas_used = int(rec.get("gasUsed") or "0x0", 16)
                gp = rec.get("effectiveGasPrice")
                gas_price = int(gp, 16) if gp else 0
                gas_wei = gas_used * gas_price
            except Exception:
                gas_wei = 0
            cands.append((h, sender, contract, delta, gas_wei))

        if not cands:
            continue

        prefix = LLAMA_PREFIX.get(chain, chain)
        native_key = "coingecko:" + NATIVE_CG[chain]
        keys = {native_key}
        for _, _, _, delta, _ in cands:
            for tok in delta:
                keys.add(f"{prefix}:{tok}")
        pr = _prices(keys, cache)
        if native_key not in pr:
            errors += 1
            continue
        native_usd = pr[native_key]
        now = time.time()
        for h, sender, contract, delta, gas_wei in cands:
            if time.time() - t0 > TIME_BUDGET:
                break
            missing = False
            gross = 0.0
            for tok, v in delta.items():
                p = pr.get(f"{prefix}:{tok}")
                if p is None:
                    missing = True
                    break
                gross += v / 1e18 * p
            if missing:
                unpriced += 1
                continue
            gas_usd = gas_wei / 1e18 * native_usd
            net = gross - gas_usd
            priced += 1
            k = f"{chain}|{sender}|{contract}"
            e = stats.get(k)
            if e is None:
                e = {"chain": chain, "address": sender, "contract": contract, "list": [], "evidence": []}
                stats[k] = e
            e["list"].append([round(now, 1), round(net, 6), round(gas_usd, 6)])
            if len(e["list"]) > 80:
                e["list"] = e["list"][-80:]
            if h not in e["evidence"]:
                e["evidence"].append(h)
                if len(e["evidence"]) > 5:
                    e["evidence"] = e["evidence"][-5:]

    now = time.time()
    for k in list(stats.keys()):
        e = stats[k]
        e["list"] = [x for x in e["list"] if now - x[0] < 86400]
        if not e["list"]:
            del stats[k]
    if len(stats) > MAX_ENTRIES:
        keep = sorted(stats.items(), key=lambda kv: -len(kv[1]["list"]))[:MAX_ENTRIES]
        state["stats"] = dict(keep)
        stats = state["stats"]
    if len(cache) > 800:
        state["prices"] = dict(sorted(cache.items(), key=lambda kv: -kv[1][1])[:400])
        cache = state["prices"]

    earners = []
    for k, e in stats.items():
        lst = e["list"]
        n = len(lst)
        if n < MIN_TXS:
            continue
        pos = sum(1 for x in lst if x[1] > 0)
        share = pos / n
        psum = sum(x[1] for x in lst)
        if share < MIN_POS_SHARE or psum <= 0:
            continue
        gas_avg = sum(x[2] for x in lst) / n
        earners.append({
            "chain": e["chain"], "address": e["address"], "contract": e["contract"],
            "method": "", "count_24h": n, "est_profit_usd_24h": round(psum, 4),
            "gas_usd_avg": round(gas_avg, 6), "speed_race": "unknown",
            "positive_share": round(share, 3),
            "evidence_tx": e["evidence"][:5],
        })
    earners.sort(key=lambda x: -x["est_profit_usd_24h"])
    earners = earners[:10]

    for e in earners:
        if time.time() - t0 > TIME_BUDGET + 10:
            break
        sel = None
        if e["evidence_tx"]:
            try:
                tx = _rpc(e["chain"], "eth_getTransactionByHash", [e["evidence_tx"][0]])
                inp = tx.get("input") or "0x"
                sel = inp[:10] if len(inp) >= 10 else None
            except Exception:
                errors += 1
        n = e["count_24h"]
        pos = round(e["positive_share"] * n)
        e["method"] = (
            f"selector {sel or '不明'}（{e['contract']} への反復呼び出し。送信者の ERC20 純増×llama 実価格"
            f" − 実測ガス。両側の取引のみ・{n} 件中プラス {pos} 件）"
        )

    return {
        "errors": errors,
        "chains_ok": chains_ok,
        "chains_scanned": todo,
        "blocks_scanned": blocks_scanned,
        "two_sided_txs": two_sided,
        "priced_txs": priced,
        "unpriced_txs": unpriced,
        "tx_cap_hit": tx_cap_hit,
        "earners": earners,
        "earners_count": len(earners),
        "opportunities": len(earners),
        "est_net_usd": round(sum(x["est_profit_usd_24h"] for x in earners), 4),
        "positive": len(earners),
        "sec": round(time.time() - t0, 2),
    }

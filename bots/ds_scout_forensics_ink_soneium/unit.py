"""ds_scout_forensics_ink_soneium（runner の scout）：ink・soneium の DEX Swap を 1 tx ずつ分解し、
同じ送信者が繰り返しプラスを出している相手を探す。自己完結（他の bot や quantdesk を import しない）。

手順は notes/sources/nomipoyo.md の bot-tx-forensics（型）:
1) research レーンで V2/V3 の Swap ログを拾う
2) receipt の Transfer ログから送信者のトークン正味増減を出す（wrap/unwrap は ERC20 側で拾う）
3) DefiLlama（無ければ Dexscreener の最流動プール）の実価格で USD 化し、実測ガスを引く
4) 送信者×呼び出し先ごとに集計し、プラスのものを上から 10 件返す（notes/earners に自動で書かれる）
"""
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_forensics_ink_soneium"
CHAINS = ["ink", "soneium"]
LLAMA_CHAIN = {"ink": "ink", "soneium": "soneium"}
DEX_CHAIN = {"ink": "ink", "soneium": "soneium"}

WINDOW_BLOCKS = 300
CHUNK = 100
MAX_TXS_PER_CHAIN = 12
DEADLINE_SEC = 45.0

SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

_PRICE = {}
_DEC = {}


def rpc(chain, method, params, timeout=15):
    r = requests.post(
        f"{RELAY}/research/{chain}",
        headers={"X-QD-Caller": CALLER},
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:120])
    return j.get("result")


def get_logs(chain, topic0, start, end):
    out, errs, cur, chunk = [], 0, start, CHUNK
    while cur <= end and errs < 6:
        hi = min(end, cur + chunk - 1)
        try:
            res = rpc(chain, "eth_getLogs", [{"fromBlock": hex(cur), "toBlock": hex(hi), "topics": [topic0]}])
            out.extend(res or [])
            cur = hi + 1
        except Exception:
            errs += 1
            if chunk > 10:
                chunk = max(10, chunk // 2)
            else:
                cur = hi + 1
    return out, errs


def llama_coin(key):
    try:
        j = requests.get(f"https://coins.llama.fi/prices/current/{key}", timeout=12).json()
        return (j.get("coins") or {}).get(key)
    except Exception:
        return None


def dexscreener_price(chain, addr):
    try:
        j = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{addr}", timeout=12).json()
        best = None
        want = DEX_CHAIN.get(chain, chain)
        for p in (j.get("pairs") or []):
            if (p.get("chainId") or "").lower() != want:
                continue
            try:
                pr = float(p.get("priceUsd"))
            except Exception:
                continue
            if pr <= 0:
                continue
            liq = float(((p.get("liquidity") or {}).get("usd") or 0))
            if best is None or liq > best[1]:
                best = (pr, liq)
        return best[0] if best else None
    except Exception:
        return None


def token_decimals(chain, addr):
    k = (chain, addr)
    if k in _DEC:
        return _DEC[k]
    dec = 18
    try:
        res = rpc(chain, "eth_call", [{"to": addr, "data": "0x313ce567"}, "latest"], timeout=10)
        if res and res != "0x":
            v = int(res, 16)
            if 0 < v <= 36:
                dec = v
    except Exception:
        pass
    _DEC[k] = dec
    return dec


def token_usd(chain, addr):
    """-> (price_usd, decimals) or None"""
    slug = LLAMA_CHAIN.get(chain, chain)
    key = f"{slug}:{addr}"
    if key in _PRICE:
        return _PRICE[key]
    val = None
    c = llama_coin(key)
    if c and c.get("price"):
        try:
            val = (float(c["price"]), int(c.get("decimals") or 18))
        except Exception:
            val = None
    if val is None:
        pr = dexscreener_price(chain, addr)
        if pr:
            val = (pr, token_decimals(chain, addr))
    _PRICE[key] = val
    return val


def native_usd():
    c = llama_coin("coingecko:ethereum")
    if c and c.get("price"):
        try:
            return float(c["price"])
        except Exception:
            pass
    pr = dexscreener_price("ink", "0x4200000000000000000000000000000000000006")
    return pr or 0.0


def step(state):
    _PRICE.clear()
    errors = 0
    deadline = time.monotonic() + DEADLINE_SEC
    eth_p = native_usd()
    if eth_p <= 0:
        eth_p = 3000.0  # 価格が取れないときの仮値（ガスは L2 で 0.001 ドル未満のため影響は小さい）

    earners = []
    explored = {}
    opps = 0
    pos_sum = 0.0
    pos_cnt = 0

    for chain in CHAINS:
        info = {"chain": chain}
        if time.monotonic() >= deadline:
            info["skipped"] = "deadline"
            explored[chain] = info
            continue
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception:
            errors += 1
            info["error"] = "eth_blockNumber"
            explored[chain] = info
            continue
        start = max(0, head - WINDOW_BLOCKS + 1)
        window_sec = 0.0
        try:
            b0 = rpc(chain, "eth_getBlockByNumber", [hex(start), False])
            b1 = rpc(chain, "eth_getBlockByNumber", [hex(head), False])
            window_sec = float(int(b1["timestamp"], 16) - int(b0["timestamp"], 16))
        except Exception:
            errors += 1
        if window_sec <= 0:
            window_sec = 60.0
        scale = 86400.0 / window_sec

        logs = []
        for t in (SWAP_V2, SWAP_V3):
            got, e = get_logs(chain, t, start, head)
            logs.extend(got)
            errors += e

        hashes, seen = [], set()
        for lg in logs:
            h = lg.get("transactionHash")
            if h and h not in seen:
                seen.add(h)
                hashes.append(h)
        info["swap_logs"] = len(logs)
        info["swap_txs"] = len(hashes)
        if len(hashes) > MAX_TXS_PER_CHAIN:
            k = len(hashes) / float(MAX_TXS_PER_CHAIN)
            hashes = [hashes[int(i * k)] for i in range(MAX_TXS_PER_CHAIN)]

        agg = {}
        priced = unpriced = failed = 0
        for h in hashes:
            if time.monotonic() >= deadline:
                break
            try:
                rc = rpc(chain, "eth_getTransactionReceipt", [h])
            except Exception:
                errors += 1
                failed += 1
                continue
            if not rc:
                failed += 1
                continue
            sender = (rc.get("from") or "").lower()
            contract = (rc.get("to") or "").lower()
            if not sender:
                failed += 1
                continue

            net = {}
            for lg in (rc.get("logs") or []):
                tp = lg.get("topics") or []
                if len(tp) < 3 or (tp[0] or "").lower() != TRANSFER:
                    continue
                try:
                    val = int(lg.get("data") or "0x0", 16)
                except Exception:
                    continue
                if val == 0:
                    continue
                frm = "0x" + (tp[1] or "")[-40:].lower()
                to = "0x" + (tp[2] or "")[-40:].lower()
                tok = (lg.get("address") or "").lower()
                if not tok:
                    continue
                if frm == sender:
                    net[tok] = net.get(tok, 0) - val
                if to == sender:
                    net[tok] = net.get(tok, 0) + val

            gas_usd = 0.0
            try:
                gu = int(rc.get("gasUsed") or "0x0", 16)
                gp = rc.get("effectiveGasPrice") or rc.get("gasPrice")
                if gp is None:
                    gp = rpc(chain, "eth_gasPrice", [], timeout=10)
                gpi = int(gp, 16) if isinstance(gp, str) else int(gp or 0)
                gas_usd = gu * gpi / 1e18 * eth_p
            except Exception:
                errors += 1

            usd = 0.0
            any_price = False
            toks_used = []
            for tok, amt in net.items():
                if amt == 0:
                    continue
                pr = token_usd(chain, tok)
                if not pr:
                    continue
                price, dec = pr
                v = amt / float(10 ** dec)
                usd += v * price
                any_price = True
                toks_used.append((tok, abs(v * price)))
            if net and not any_price:
                unpriced += 1
                continue
            priced += 1
            net_usd = usd - gas_usd
            if net_usd > 0:
                opps += 1
                pos_cnt += 1
                pos_sum += net_usd

            a = agg.setdefault((sender, contract),
                               {"n": 0, "usd": 0.0, "gas": 0.0, "txs": [], "tokens": {}, "pos": 0})
            a["n"] += 1
            a["usd"] += net_usd
            a["gas"] += gas_usd
            if net_usd > 0:
                a["pos"] += 1
            if len(a["txs"]) < 3:
                a["txs"].append(h)
            for tok, v in toks_used:
                a["tokens"][tok] = a["tokens"].get(tok, 0.0) + v

        info.update({
            "priced_txs": priced,
            "unpriced_txs": unpriced,
            "failed_txs": failed,
            "window_sec": round(window_sec, 1),
            "scale_to_24h": round(scale, 2),
        })
        explored[chain] = info

        for (sender, contract), a in agg.items():
            if a["usd"] <= 0:
                continue
            top_tokens = [t for t, _ in sorted(a["tokens"].items(), key=lambda kv: -kv[1])[:2]]
            method = ("DEX Swap 送信者（V2/V3 Swap ログ→receipt の Transfer を 1 tx ずつ分解。"
                      "送信者の ERC20 正味×DefiLlama 実価格 − 実測ガス。送付ネイティブは未計上。"
                      + ("top_tokens " + ",".join(top_tokens) if top_tokens else "") + "）")
            earners.append({
                "chain": chain,
                "address": sender,
                "contract": contract,
                "method": method,
                "count_24h": round(a["n"] * scale, 2),
                "est_profit_usd_24h": round(a["usd"] * scale, 4),
                "gas_usd_avg": round(a["gas"] / a["n"], 6) if a["n"] else 0.0,
                "speed_race": "unknown",
                "evidence_tx": a["txs"][:3],
                "count_window": a["n"],
                "est_profit_usd_window": round(a["usd"], 4),
                "positive_share": round(a["pos"] / a["n"], 3) if a["n"] else 0.0,
                "top_tokens": top_tokens,
            })

    earners.sort(key=lambda e: -e["est_profit_usd_24h"])
    earners = earners[:10]
    state["last"] = {"earners": len(earners), "errors": errors, "at": int(time.time())}
    return {
        "opportunities": opps,
        "est_net_usd": round(pos_sum, 4),
        "positive": pos_cnt,
        "errors": errors,
        "earners": earners,
        "explored": explored,
        "exploration_only": True,
        "chains": CHAINS,
        "eth_usd": round(eth_p, 2),
    }

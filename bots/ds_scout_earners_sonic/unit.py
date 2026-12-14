"""ds_scout_earners_sonic：Sonic で繰り返し利益を出している主体を探す scout。

手口（真似る対象の見つけ方）：
  - Sonic の Uniswap V2 / V3 系 Swap ログを中継 research から拾う。
  - 各 tx の receipt から Transfer を集計し、送信者にとっての ERC20 純増
    （受け取り − 支払い）をトークンごとに合計する。
  - llama の実価格・実 decimals で USD 換算し、実測ガス（gasUsed ×
    effectiveGasPrice × ネイティブ実価格）を差し引く。
  - 同じ (sender, to, selector) で 2 件以上プラスを出している主体を earners に残す。

自己完結・署名送金なし・RPC は中継のみ。
"""
from collections import defaultdict

import requests

INTERVAL_SEC = 900
ENABLED = True

CALLER = "ds_scout_earners_sonic"
CHAIN = "sonic"
RELAY = f"http://127.0.0.1:8545/research/{CHAIN}"

TOPIC_SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
TOPIC_SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TOPIC_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

WRAPPED_NATIVE = "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38"  # Wrapped Sonic (WS)
CG_NATIVE = "coingecko:sonic-3"


def _rpc(method, params):
    r = requests.post(
        RELAY,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=25,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(j["error"].get("message", "rpc_error"))
    return j["result"]


def _llama(keys):
    out = {}
    for i in range(0, len(keys), 20):
        chunk = keys[i : i + 20]
        url = "https://coins.llama.fi/prices/current/" + ",".join(chunk)
        try:
            j = requests.get(url, timeout=12).json()
            for k, v in (j.get("coins") or {}).items():
                a = k.split(":")[-1].lower()
                out[a] = {
                    "price": float(v.get("price") or 0),
                    "decimals": int(v.get("decimals") or 18),
                }
        except Exception:
            pass
    return out


def _native_price():
    p = _llama([f"{CHAIN}:{WRAPPED_NATIVE}"])
    px = p.get(WRAPPED_NATIVE, {}).get("price", 0.0)
    if px > 0:
        return px
    try:
        j = requests.get(
            f"https://coins.llama.fi/prices/current/{CG_NATIVE}", timeout=12
        ).json()
        for _k, v in (j.get("coins") or {}).items():
            x = float(v.get("price") or 0)
            if x > 0:
                return x
    except Exception:
        pass
    return 0.0


def step(state):
    errors = 0
    try:
        head = int(_rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"errors": 1, "chain": CHAIN}

    WINDOW = 200
    last = int(state.get("last_head") or 0)
    if last and 0 < head - last <= WINDOW + 5:
        start = last + 1
    else:
        start = max(0, head - WINDOW)
    to_block = head - 2

    if start > to_block - 5:
        return {
            "errors": 0,
            "chain": CHAIN,
            "earners": [],
            "note": "no_new_blocks",
            "opportunities": 0,
            "est_net_usd": 0.0,
            "positive": 0,
        }
    state["last_head"] = to_block

    # --- Swap txs ---
    swap_logs = []
    for topic in (TOPIC_SWAP_V2, TOPIC_SWAP_V3):
        cur = start
        while cur <= to_block:
            nxt = min(cur + 99, to_block)
            try:
                got = _rpc(
                    "eth_getLogs",
                    [
                        {
                            "fromBlock": hex(cur),
                            "toBlock": hex(nxt),
                            "topics": [topic],
                        }
                    ],
                )
                swap_logs.extend(got or [])
            except Exception:
                errors += 1
            cur = nxt + 1

    if not swap_logs:
        cum = state.setdefault(
            "cum",
            {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0},
        )
        cum["errors"] += errors
        return {
            "errors": errors,
            "chain": CHAIN,
            "earners": [],
            "blocks": [start, to_block],
            "txs_sampled": 0,
            "opportunities": 0,
            "est_net_usd": 0.0,
            "positive": 0,
            "cum": cum,
        }

    seen = set()
    tx_hashes = []
    for lg in swap_logs:
        h = (lg.get("transactionHash") or "").lower()
        if h and h not in seen:
            seen.add(h)
            tx_hashes.append(h)
    tx_hashes = tx_hashes[:100]

    # --- per-tx ERC20 flow for the sender ---
    groups = defaultdict(lambda: {"txs": [], "contracts": set()})
    token_addrs = set()
    for h in tx_hashes:
        try:
            tx = _rpc("eth_getTransactionByHash", [h])
            rx = _rpc("eth_getTransactionReceipt", [h])
        except Exception:
            errors += 1
            continue
        if not tx or not rx:
            errors += 1
            continue
        sender = (tx.get("from") or "").lower()
        target = (tx.get("to") or "").lower()
        sel = (tx.get("input") or "0x")[:10]
        if not sender:
            continue
        flow = defaultdict(int)
        for lg2 in rx.get("logs") or []:
            topics = lg2.get("topics") or []
            if len(topics) != 3:
                continue
            if (topics[0] or "").lower() != TOPIC_TRANSFER:
                continue
            taddr = (lg2.get("address") or "").lower()
            try:
                tfrom = "0x" + topics[1][-40:]
                tto = "0x" + topics[2][-40:]
            except Exception:
                continue
            d = lg2.get("data") or "0x0"
            try:
                amt = int(d, 16)
            except Exception:
                continue
            if tfrom == sender:
                flow[taddr] -= amt
            if tto == sender:
                flow[taddr] += amt
            token_addrs.add(taddr)
        try:
            gas_used = int(rx.get("gasUsed") or "0x0", 16)
            gas_price = int(
                rx.get("effectiveGasPrice") or rx.get("gasPrice") or "0x0", 16
            )
        except Exception:
            gas_used = 0
            gas_price = 0
        key = (sender, target, sel)
        groups[key]["txs"].append(
            {
                "hash": h,
                "block": int(rx.get("blockNumber") or "0x0", 16),
                "flow": dict(flow),
                "gas_used": gas_used,
                "gas_price": gas_price,
            }
        )
        groups[key]["contracts"].add(target)

    native_price = _native_price()
    if native_price <= 0:
        cum = state.setdefault(
            "cum",
            {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0},
        )
        cum["errors"] += errors + 1
        return {
            "errors": errors + 1,
            "chain": CHAIN,
            "earners": [],
            "note": "native_price_unavailable",
            "opportunities": 0,
            "est_net_usd": 0.0,
            "positive": 0,
            "cum": cum,
        }

    price_map = {}
    if token_addrs:
        price_map = _llama([f"{CHAIN}:{a}" for a in token_addrs])

    earners = []
    total_opp = 0
    total_net = 0.0
    total_pos = 0
    excluded = defaultdict(int)
    for (sender, target, sel), data in groups.items():
        if len(data["txs"]) < 2:
            excluded["thin"] += 1
            continue
        sum_net = 0.0
        sum_gas = 0.0
        n_priced = 0
        n_pos = 0
        for t in data["txs"]:
            ok = True
            net_usd = 0.0
            for tok, delta in t["flow"].items():
                if delta == 0:
                    continue
                pinfo = price_map.get(tok)
                if not pinfo or pinfo["price"] <= 0:
                    ok = False
                    continue
                net_usd += (delta / (10 ** pinfo["decimals"])) * pinfo["price"]
            if not ok:
                continue
            g_usd = 0.0
            if t["gas_used"] > 0 and t["gas_price"] > 0:
                g_usd = (t["gas_used"] * t["gas_price"] / 1e18) * native_price
            net_usd -= g_usd
            n_priced += 1
            sum_net += net_usd
            sum_gas += g_usd
            if net_usd > 0:
                n_pos += 1
        if n_priced == 0:
            excluded["unpriced"] += 1
            continue
        if sum_net <= 0:
            excluded["net_not_positive"] += 1
            continue
        earners.append(
            {
                "chain": CHAIN,
                "address": sender,
                "contract": target,
                "method": f"swap(selector {sel})",
                "count_24h": n_priced,
                "est_profit_usd_24h": round(sum_net, 4),
                "gas_usd_avg": round(sum_gas / n_priced, 6),
                "speed_race": "unknown",
                "evidence_tx": [t["hash"] for t in data["txs"][:3]],
            }
        )
        total_opp += n_priced
        total_net += sum_net
        total_pos += n_pos

    earners.sort(key=lambda x: -x["est_profit_usd_24h"])
    earners = earners[:10]

    cum = state.setdefault(
        "cum",
        {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0},
    )
    cum["opportunities"] += total_opp
    cum["est_net_usd"] = round(cum["est_net_usd"] + total_net, 6)
    cum["positive"] += total_pos
    cum["errors"] += errors

    return {
        "errors": errors,
        "chain": CHAIN,
        "blocks": [start, to_block],
        "txs_sampled": len(tx_hashes),
        "tokens_seen": len(token_addrs),
        "tokens_priced": len(price_map),
        "native_price_usd": native_price,
        "earners": earners,
        "opportunities": total_opp,
        "est_net_usd": round(total_net, 6),
        "positive": total_pos,
        "excluded": dict(excluded),
        "cum": cum,
    }

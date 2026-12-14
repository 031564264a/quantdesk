"""ds_scout_block_earners：eth_getLogs を使わずにブロックと receipt を直接読んで稼ぎ手を探す scout。

中継の research レーンで、各チェーンの直近ブロックを eth_getBlockByNumber(full tx) で取得し、
送信者 (from) ごとに取引を集める。eth_getTransactionReceipt の ERC-20 Transfer ログから
送信者のトークン純増を計算し、Dexscreener の実価格で USD に直し、実測ガスを引く。
同じ送信者が繰り返しプラスを出していれば earners に載せる。
getLogs を断るチェーン（method_not_supported・範囲制限）でも読めるのが狙い。
自己完結。取引の送信・署名・鍵・ファイル操作は一切しない。
"""
import json
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True

RELAY = "http://127.0.0.1:8545/research"
CALLER = "ds_scout_block_earners"
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

CHAINS = [
    "polygon", "mantle", "bsc", "celo", "gnosis", "scroll", "avalanche", "linea", "zksync", "sonic",
    "optimism", "base", "arbitrum", "mode", "ink", "soneium", "unichain", "blast",
]

BLOCKS_PER_CHAIN = 8
CHAINS_PER_RUN = 3
TOP_SENDERS = 4
TX_PER_SENDER = 2

# チェーンごとのラップドネイティブ（ガス代の USD 換算に使う）。無いチェーンはガス 0 扱い。
NATIVE = {
    "polygon": "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270",
    "bsc": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c",
    "arbitrum": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
    "optimism": "0x4200000000000000000000000000000000000006",
    "base": "0x4200000000000000000000000000000000000006",
    "linea": "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f",
    "avalanche": "0xb31f66aa3c1e7853638aeff751b74a7c9c78a4f5",
    "scroll": "0x5300000000000000000000000000000000000004",
    "mantle": "0x78c1b0c915c4faa5fffa6cabf0219da63d7f4cb8",
    "zksync": "0x5aea5775959fbc2557cc8789bc1bf90a239d9a91",
    "celo": "0x471ece3750da237f93b8e339c536989b8978a438",
    "gnosis": "0xe91d153e0b41518a2ce8dd3d7944fa863463a97d",
    "sonic": "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38",
    "mode": "0x4200000000000000000000000000000000000006",
    "ink": "0x4200000000000000000000000000000000000006",
    "soneium": "0x4200000000000000000000000000000000000006",
    "unichain": "0x4200000000000000000000000000000000000006",
    "blast": "0x4300000000000000000000000000000000000004",
}


def _rpc(chain, method, params, timeout=15):
    r = requests.post(
        f"{RELAY}/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def _price_usd(chain, token, cache):
    key = f"{chain}:{token}"
    if key in cache:
        return cache[key]
    best = 0.0
    try:
        j = requests.get(
            f"https://api.dexscreener.com/latest/dex/tokens/{token}", timeout=10
        ).json()
        for p in j.get("pairs") or []:
            if (p.get("chainId") or "").lower() != chain.lower():
                continue
            try:
                v = float(p.get("priceUsd") or 0)
            except Exception:
                v = 0.0
            if v > best:
                best = v
    except Exception:
        best = 0.0
    cache[key] = best
    return best


def _decimals(chain, token, cache):
    key = f"{chain}:{token}"
    if key in cache:
        return cache[key]
    d = 18
    try:
        res = _rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=10)
        v = int(res, 16)
        if 0 <= v <= 36:
            d = v
    except Exception:
        d = 18
    cache[key] = d
    return d


def _net_tokens(receipt, sender):
    s40 = sender.lower().replace("0x", "")[-40:]
    net = {}
    for lg in receipt.get("logs") or []:
        topics = lg.get("topics") or []
        if len(topics) < 3 or (topics[0] or "").lower() != TRANSFER_TOPIC:
            continue
        token = (lg.get("address") or "").lower()
        frm = (topics[1] or "").lower()[-40:]
        to = (topics[2] or "").lower()[-40:]
        try:
            val = int(lg.get("data") or "0x0", 16)
        except Exception:
            continue
        if to == s40:
            net[token] = net.get(token, 0) + val
        elif frm == s40:
            net[token] = net.get(token, 0) - val
    return net


def _gas_usd(chain, receipt, pcache):
    native = NATIVE.get(chain)
    if not native:
        return 0.0
    try:
        gu = int(receipt.get("gasUsed") or "0x0", 16)
        egp = int(receipt.get("effectiveGasPrice") or "0x0", 16)
    except Exception:
        return 0.0
    px = _price_usd(chain, native, pcache)
    if px <= 0:
        return 0.0
    return gu * egp / 1e18 * px


def step(state):
    t0 = time.time()
    cursor = int(state.get("cursor", 0))
    last_block = state.get("last_block") or {}
    earn = state.get("earn") or {}
    pcache = state.get("price_cache") or {}
    dcache = state.get("dec_cache") or {}

    errors = 0
    chains_ok = 0
    blocks_scanned = 0
    txs_seen = 0
    receipts_read = 0

    for i in range(CHAINS_PER_RUN):
        chain = CHAINS[(cursor + i) % len(CHAINS)]
        try:
            latest = int(_rpc(chain, "eth_blockNumber", []), 16)
        except Exception:
            errors += 1
            continue
        chains_ok += 1

        prev = last_block.get(chain)
        if prev is None:
            start = latest - BLOCKS_PER_CHAIN + 1
        else:
            start = max(prev + 1, latest - BLOCKS_PER_CHAIN * 2 + 1)
        if start > latest:
            last_block[chain] = latest
            continue

        senders = {}
        for b in range(start, latest + 1):
            try:
                blk = _rpc(chain, "eth_getBlockByNumber", [hex(b), True])
            except Exception:
                errors += 1
                continue
            blocks_scanned += 1
            for tx in (blk or {}).get("transactions") or []:
                frm = (tx.get("from") or "").lower()
                if not frm:
                    continue
                senders.setdefault(frm, []).append((tx.get("hash"), tx.get("to")))
                txs_seen += 1
        last_block[chain] = latest

        top = sorted(senders.items(), key=lambda kv: -len(kv[1]))[:TOP_SENDERS]
        for frm, items in top:
            profit = 0.0
            gas = 0.0
            ev = []
            tos = {}
            for txh, to in items[:TX_PER_SENDER]:
                try:
                    rc = _rpc(chain, "eth_getTransactionReceipt", [txh])
                except Exception:
                    errors += 1
                    continue
                receipts_read += 1
                if rc is None:
                    continue
                net = _net_tokens(rc, frm)
                for token, amt in net.items():
                    if amt == 0:
                        continue
                    px = _price_usd(chain, token, pcache)
                    if px <= 0:
                        continue
                    d = _decimals(chain, token, dcache)
                    profit += (amt / (10 ** d)) * px
                gas += _gas_usd(chain, rc, pcache)
                if txh:
                    ev.append(txh)
                if to:
                    tos[to.lower()] = tos.get(to.lower(), 0) + 1

            net_p = profit - gas
            key = f"{chain}:{frm}"
            e = earn.get(key)
            if e is None:
                e = {"chain": chain, "address": frm, "count": 0, "profit": 0.0, "gas": 0.0, "txs": [], "contract": ""}
                earn[key] = e
            e["count"] = int(e.get("count", 0)) + len(items)
            e["profit"] = float(e.get("profit", 0.0)) + net_p
            e["gas"] = float(e.get("gas", 0.0)) + gas
            e["txs"] = (list(e.get("txs") or []) + ev)[-5:]
            if tos:
                e["contract"] = max(tos.items(), key=lambda kv: kv[1])[0]

    if len(earn) > 400:
        keep = sorted(earn.items(), key=lambda kv: -float(kv[1].get("profit", 0.0)))[:400]
        earn = dict(keep)
    if len(pcache) > 600:
        pcache = dict(list(pcache.items())[-600:])
    if len(dcache) > 600:
        dcache = dict(list(dcache.items())[-600:])

    top_e = sorted(earn.values(), key=lambda e: (-float(e.get("profit", 0.0)), -int(e.get("count", 0))))[:10]
    earners = []
    for e in top_e:
        c = max(1, int(e.get("count", 1)))
        earners.append({
            "chain": e.get("chain", ""),
            "address": e.get("address", ""),
            "contract": e.get("contract", ""),
            "method": "block-walk: getLogs を使わずブロック内 tx の receipt から ERC-20 純増×Dexscreener実価格−実測ガス（ネイティブはラップドネイティブの実価格）",
            "count_24h": c,
            "est_profit_usd_24h": round(float(e.get("profit", 0.0)), 4),
            "gas_usd_avg": round(float(e.get("gas", 0.0)) / c, 6),
            "speed_race": "unknown",
            "evidence_tx": list(e.get("txs") or [])[-3:],
        })

    opportunities = len(earners)
    net_usd = round(sum(x["est_profit_usd_24h"] for x in earners), 4)
    positive = sum(1 for x in earners if x["est_profit_usd_24h"] > 0)

    state["cursor"] = (cursor + CHAINS_PER_RUN) % len(CHAINS)
    state["last_block"] = last_block
    state["earn"] = earn
    state["price_cache"] = pcache
    state["dec_cache"] = dcache

    return {
        "opportunities": opportunities,
        "est_net_usd": net_usd,
        "positive": positive,
        "errors": errors,
        "earners": earners,
        "earners_count": len(earners),
        "chains_ok": chains_ok,
        "blocks_scanned": blocks_scanned,
        "txs_seen": txs_seen,
        "receipts_read": receipts_read,
        "sec": round(time.time() - t0, 2),
    }

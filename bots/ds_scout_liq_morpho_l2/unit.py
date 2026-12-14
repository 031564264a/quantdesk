"""ds_scout_liq_morpho_l2 — Morpho Blue の清算者を Base・Optimism・Polygon で調べる scout。

research レーンで Morpho Blue（全チェーン同一アドレス 0xbbbb...ffcb）の Liquidate ログを topic0 と契約アドレスだけで絞って読み、
その tx の送信者（清算人）ごとに「清算で受け取った既知トークン − 返した既知トークン − 実測ガス」を 24h 積み上げて earners に返す。
価格は coins.llama.fi の実価格、既知トークン（USDC/USDT/DAI/WETH/wstETH/cbETH/cbBTC/OP/POL/WBTC）だけを評価する。
価格の取れないトークンは数えない（過大評価を避け、利益は下限寄りになる）。送信・署名・鍵・ファイル操作はしない。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_liq_morpho_l2"
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
CHAINS = ["base", "optimism", "polygon"]
MAXSPAN = 1500
MAX_TX_PER_CHAIN = 12
KEEP = 500

TOKENS = {
    "base": {
        "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913": ("USDC", 6),
        "0x4200000000000000000000000000000000000006": ("WETH", 18),
        "0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca": ("USDbC", 6),
        "0x50c5725949a6f0c72e6c4a641f24049a917db0cb": ("DAI", 18),
        "0xc1cba3fcea344f92d9239c08c0568f6f2f0ee452": ("wstETH", 18),
        "0x2ae3f1ec7f1f5012cfeab0185bfc7aa3cf0dec22": ("cbETH", 18),
        "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf": ("cbBTC", 8),
        "0xfde4c96c8593536e31f229ea8f37b2ada2699bb2": ("USDT", 6),
    },
    "optimism": {
        "0x0b2c639c533813f4aa9d7837caf62653d097ff85": ("USDC", 6),
        "0x7f5c764cbc14f9669b88837ca1490cca17c31607": ("USDC.e", 6),
        "0x4200000000000000000000000000000000000006": ("WETH", 18),
        "0x94b008aa00579c1307b0ef2c499ad98a8ce58e58": ("USDT", 6),
        "0xda10009cbd5d07dd0cecc66161fc93d7c9000da1": ("DAI", 18),
        "0x1f32b1c2345538c0c6f582fcb022739c4a194ebb": ("wstETH", 18),
        "0x4200000000000000000000000000000000000042": ("OP", 18),
    },
    "polygon": {
        "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359": ("USDC", 6),
        "0x2791bca1f2de4661ed88a30c99a7a9449aa84174": ("USDC.e", 6),
        "0xc2132d05d31c914a87c6611c10748aeb04b58e8f": ("USDT", 6),
        "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619": ("WETH", 18),
        "0x8f3cf7ad23cd3cadbd9735aff958023239c6a063": ("DAI", 18),
        "0x1bfd67037b42cf73acf2047067bd4f2c47d9bfd6": ("WBTC", 8),
        "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270": ("WPOL", 18),
        "0x03b54a6e9a984069379fae1a4fc4dbae93b3bccd": ("wstETH", 18),
    },
}
NATIVE = {
    "base": "0x4200000000000000000000000000000000000006",
    "optimism": "0x4200000000000000000000000000000000000006",
    "polygon": "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270",
}


def topic0():
    """Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256) の topic0。"""
    try:
        from Crypto.Hash import keccak
        k = keccak.new(digest_bits=256)
        k.update(b"Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256)")
        return "0x" + k.hexdigest()
    except Exception:  # noqa: BLE001
        return None


TOPIC_LIQ = topic0()


def rpc(chain, method, params, timeout=25):
    r = requests.post(RELAY + "/research/" + chain,
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:120])
    return j.get("result")


def prices(chain):
    toks = TOKENS.get(chain) or {}
    if not toks:
        return {}
    keys = ",".join(chain + ":" + a for a in toks)
    try:
        j = requests.get("https://coins.llama.fi/prices/current/" + keys, timeout=20).json()
        coins = j.get("coins") or {}
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for a in toks:
        c = coins.get(chain + ":" + a)
        if c and c.get("price"):
            out[a] = float(c["price"])
    return out


def one_event(chain, lg, tx, rc, px, toks):
    """1 件の清算 tx の純益（既知トークンの純増 − 実測ガス）。"""
    frm = (tx.get("from") or "").lower()
    to = (tx.get("to") or "").lower()
    nets = {frm: 0.0, to: 0.0}
    for l2 in rc.get("logs") or []:
        tp = l2.get("topics") or []
        if len(tp) < 3 or (tp[0] or "").lower() != TRANSFER:
            continue
        tok = (l2.get("address") or "").lower()
        if tok not in px:
            continue
        try:
            val = int(l2.get("data") or "0x0", 16)
        except Exception:  # noqa: BLE001
            continue
        amt = val / (10 ** toks[tok][1]) * px[tok]
        sf = "0x" + (tp[1] or "")[-40:].lower()
        st = "0x" + (tp[2] or "")[-40:].lower()
        if sf in nets:
            nets[sf] -= amt
        if st in nets:
            nets[st] += amt
    try:
        gas_eth = int(rc.get("gasUsed") or "0x0", 16) * int(rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16) / 1e18
    except Exception:  # noqa: BLE001
        gas_eth = 0.0
    gas_usd = gas_eth * (px.get(NATIVE.get(chain, "")) or 0.0)
    who = max(nets, key=lambda k: nets[k]) if nets else ""
    net = round(nets.get(who, 0.0) - gas_usd, 6)
    other = to if who == frm else frm
    topics = lg.get("topics") or []
    try:
        blk = int(lg.get("blockNumber") or "0x0", 16)
    except Exception:  # noqa: BLE001
        blk = 0
    return {"chain": chain, "tx": lg.get("transactionHash") or "", "block": blk,
            "market": topics[1] if len(topics) > 1 else "", "sender": frm,
            "address": who, "other": other, "net_usd": net, "gas_usd": round(gas_usd, 6)}


def step(state):
    if not TOPIC_LIQ:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "earners": [], "error_detail": ["Liquidate の topic0 を計算できない（Crypto.Hash 不在）"]}
    errors, err_detail, scanned, events = 0, [], {}, []
    px_all = {c: prices(c) for c in CHAINS}
    last_map = state.setdefault("last_block", {})
    for chain in CHAINS:
        try:
            latest = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception as e:  # noqa: BLE001
            errors += 1
            err_detail.append(chain + ":blockNumber:" + str(e)[:80])
            continue
        try:
            last = int(last_map.get(chain) or 0)
        except Exception:  # noqa: BLE001
            last = 0
        frm = latest - MAXSPAN + 1 if (last <= 0 or latest - last > MAXSPAN) else last + 1
        if frm > latest:
            frm = latest
        try:
            logs = rpc(chain, "eth_getLogs", [{"address": MORPHO, "fromBlock": hex(frm),
                                               "toBlock": hex(latest), "topics": [TOPIC_LIQ]}]) or []
        except Exception as e:  # noqa: BLE001
            errors += 1
            err_detail.append(chain + ":getLogs:" + str(e)[:80])
            continue
        last_map[chain] = latest
        scanned[chain] = {"from": frm, "to": latest, "logs": len(logs)}
        txs, seen = [], set()
        for lg in logs[::-1]:
            h = lg.get("transactionHash") or ""
            if h and h not in seen:
                seen.add(h)
                txs.append(lg)
            if len(txs) >= MAX_TX_PER_CHAIN:
                break
        px = px_all.get(chain) or {}
        toks = TOKENS.get(chain) or {}
        for lg in txs:
            h = lg.get("transactionHash")
            try:
                tx = rpc(chain, "eth_getTransactionByHash", [h])
                rc = rpc(chain, "eth_getTransactionReceipt", [h])
            except Exception as e:  # noqa: BLE001
                errors += 1
                err_detail.append(chain + ":receipt:" + str(e)[:60])
                continue
            if not tx or not rc:
                continue
            events.append(one_event(chain, lg, tx, rc, px, toks))

    now = int(time.time())
    hist = state.setdefault("hist", {})
    for e in events:
        key = e["chain"] + "|" + e["address"]
        rows = hist.setdefault(key, [])
        if any(r[3] == e["tx"] for r in rows):
            continue
        rows.append([now, e["net_usd"], e["gas_usd"], e["tx"]])
        hist[key] = rows[-KEEP:]

    # 同じ市場を同じブロックで 2 人以上が清算していれば速さ勝負とみなす（割り込みはしない）
    bm = {}
    for e in events:
        bm.setdefault((e["chain"], e["block"], e["market"]), set()).add(e["sender"])
    speed = {}
    for (ch, _blk, _mk), s in bm.items():
        if len(s) > 1:
            for a in s:
                speed[(ch, a)] = "yes"

    cutoff = now - 86400
    earners = []
    for key, rows in list(hist.items()):
        rows = [r for r in rows if r[0] >= cutoff]
        hist[key] = rows
        if not rows or "|" not in key:
            continue
        chain, addr = key.split("|", 1)
        if not addr:
            continue
        prof = sum(r[1] for r in rows)
        gas_avg = sum(r[2] for r in rows) / len(rows)
        ctr = ""
        for e in reversed(events):
            if e["chain"] == chain and e["address"] == addr:
                ctr = e["other"]
                break
        earners.append({"chain": chain, "address": addr, "contract": ctr,
                        "method": "Morpho Blue Liquidate（受け取った担保の既知トークン純増 − 返した債務 − 実測ガス）",
                        "count_24h": len(rows), "est_profit_usd_24h": round(prof, 4),
                        "gas_usd_avg": round(gas_avg, 6),
                        "speed_race": speed.get((chain, addr), "unknown"),
                        "evidence_tx": [r[3] for r in rows[-3:]]})
    earners.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)
    return {"opportunities": len(events),
            "est_net_usd": round(sum(e["net_usd"] for e in events), 6),
            "positive": sum(1 for e in events if e["net_usd"] > 0),
            "errors": errors,
            "earners": earners[:10],
            "scanned": scanned,
            "error_detail": err_detail[:10],
            "chains": CHAINS,
            "morpho": MORPHO,
            "note": "Morpho Blue の Liquidate（topic0 と契約アドレスだけで絞る）を research レーンで読み、tx.from/tx.to の既知トークン純増（llama 実価格）− 実測ガスで 1 件の純益を出す。価格の取れない担保は数えないので利益は下限寄り。同じ市場を同じブロックで 2 人以上が清算していれば speed_race=yes。割り込みはしない。"}

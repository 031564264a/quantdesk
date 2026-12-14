"""ds_scout_liq_newchains（scout・修正版）：新しめのチェーンで清算イベントを拾い、清算者ごとに実額の利益を出す。

修正点（前回 errors 26 → 今回）：必ず eth_blockNumber で head を取り、to を head 以下に丸めてから
200 ブロックずつ小分けに eth_getLogs する。取れなかったチャンクは chunks_fail に数え、成功した範囲だけで
利益を出す（範囲外エラーを『イベント0』と混同しない）。送信・署名はしない。
利益＝清算者の実 ERC20 純増（受取−払出）× api.llama.fi の実価格 − 実測ガス（gasUsed×effectiveGasPrice×native 価格）。
"""

import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
LANE = "research"
CALLER = "ds_scout_liq_newchains"
SPAN = 600
CHUNK = 200
CHAINS_PER_RUN = 4
MAX_TX_PER_CHAIN = 12
DEADLINE_SEC = 45


def _topic(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


TRANSFER_TOPIC = _topic("Transfer(address,address,uint256)")
TOPICS = {
    _topic("LiquidationCall(address,address,address,uint256,uint256,address,bool,uint256,uint256)"): "aave_v3",
    _topic("LiquidationCall(address,address,address,uint256,uint256,address,bool)"): "aave_v2",
    _topic("LiquidateBorrow(address,address,uint256,address,uint256)"): "compound_v2",
    _topic("AbsorbDebt(address,address,uint256,uint256)"): "comet",
    _topic("Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)"): "morpho_blue",
}
TOPIC_LIST = list(TOPICS.keys())

CHAINS = ["unichain", "ink", "soneium", "worldchain", "katana", "sonic", "mantle", "metis",
          "scroll", "linea", "zksync", "celo", "flare", "plasma"]

NATIVE = {
    "unichain": "0x4200000000000000000000000000000000000006",
    "ink": "0x4200000000000000000000000000000000000006",
    "soneium": "0x4200000000000000000000000000000000000006",
    "worldchain": "0x4200000000000000000000000000000000000006",
    "sonic": "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38",
    "mantle": "0x78c1b0c915c4faa5fffa6cabf0219da63d7f4cb8",
    "metis": "0x75cb093e4d61d2a2e65d8e0bbb01de8d89b53481",
    "scroll": "0x5300000000000000000000000000000000000004",
    "linea": "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f",
    "zksync": "0x5aea5775959fbc2557cc8789bc1bf90a239d9a91",
    "celo": "0x471ece3750da237f93b8e339c536989b8978a438",
}

LLAMA_CHAIN = {"zksync": "era"}


def rpc(chain, method, params, timeout=15):
    r = requests.post(f"{RELAY}/{LANE}/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def llama_prices(chain, tokens):
    """api.llama.fi で実価格を取る（取れないトークンは unpriced 扱い）。"""
    out = {}
    toks = [t for t in tokens if t][:20]
    if not toks:
        return out
    lc = LLAMA_CHAIN.get(chain, chain)
    url = "https://coins.llama.fi/prices/current/" + ",".join(f"{lc}:{t}" for t in toks)
    try:
        j = requests.get(url, timeout=15).json()
        for k, v in (j.get("coins") or {}).items():
            p = v.get("price")
            if p:
                out[k.split(":")[-1].lower()] = float(p)
    except Exception:  # noqa: BLE001
        pass
    return out


def step(state):
    t0 = time.time()
    errs = []
    scanned = {}
    agg = {}
    n_events = 0
    net_total = 0.0
    positive = 0
    dec_cache = state.setdefault("dec", {})
    idx = int(state.get("idx", 0))
    chain_list = [CHAINS[(idx + i) % len(CHAINS)] for i in range(min(CHAINS_PER_RUN, len(CHAINS)))]
    state["idx"] = (idx + CHAINS_PER_RUN) % len(CHAINS)

    for chain in chain_list:
        if time.time() - t0 > DEADLINE_SEC:
            break
        info = {"head": None, "from": None, "to": None, "chunks_ok": 0, "chunks_fail": 0,
                "events": 0, "priced_tx": 0, "unpriced_tx": 0, "block_sec": None, "factor": None}
        scanned[chain] = info
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception as e:  # noqa: BLE001
            info["error"] = str(e)[:110]
            errs.append(f"{chain}:blockNumber")
            continue
        to = head
        frm = max(0, head - SPAN)
        info["head"], info["from"], info["to"] = head, frm, to

        events = []
        start = frm
        while start <= to and time.time() - t0 <= DEADLINE_SEC:
            end = min(start + CHUNK - 1, to)
            try:
                logs = rpc(chain, "eth_getLogs",
                           [{"fromBlock": hex(start), "toBlock": hex(end), "topics": [TOPIC_LIST]}]) or []
                info["chunks_ok"] += 1
                for lg in logs:
                    t0h = (lg.get("topics") or [None])[0]
                    if t0h in TOPICS:
                        events.append((lg.get("transactionHash"), (lg.get("address") or "").lower(), TOPICS[t0h]))
            except Exception as e:  # noqa: BLE001
                info["chunks_fail"] += 1
                errs.append(f"{chain}:logs:{str(e)[:70]}")
            start = end + 1
        info["events"] = len(events)
        n_events += len(events)
        if not events:
            continue

        try:
            b1 = rpc(chain, "eth_getBlockByNumber", [hex(head), False])
            b0 = rpc(chain, "eth_getBlockByNumber", [hex(frm), False])
            sec = int(b1["timestamp"], 16) - int(b0["timestamp"], 16)
            if sec > 0:
                info["block_sec"] = sec
                info["factor"] = round(min(86400.0 / sec, 50.0), 2)
        except Exception:  # noqa: BLE001
            errs.append(f"{chain}:blockTime")
        factor = info["factor"] or 1.0

        tx_meta = {}
        for h, c, k in events:
            m = tx_meta.setdefault(h, {"contract": c, "kind": k})
        txs = list(tx_meta.keys())[:MAX_TX_PER_CHAIN]

        parsed = []
        tokens = set()
        for h in txs:
            if time.time() - t0 > DEADLINE_SEC:
                break
            try:
                tx = rpc(chain, "eth_getTransactionByHash", [h])
                rc = rpc(chain, "eth_getTransactionReceipt", [h])
            except Exception:  # noqa: BLE001
                info["unpriced_tx"] += 1
                errs.append(f"{chain}:receipt")
                continue
            if not tx or not rc:
                info["unpriced_tx"] += 1
                continue
            sender = (tx.get("from") or "").lower()
            try:
                gas_used = int(rc.get("gasUsed") or "0x0", 16)
                gp = rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
                gas_wei = gas_used * int(gp, 16)
            except Exception:  # noqa: BLE001
                gas_wei = 0
            tr = []
            for lg in rc.get("logs") or []:
                tp = lg.get("topics") or []
                if len(tp) >= 3 and (tp[0] or "").lower() == TRANSFER_TOPIC:
                    f = ("0x" + tp[1][-40:]).lower()
                    t = ("0x" + tp[2][-40:]).lower()
                    try:
                        amt = int(lg.get("data") or "0x0", 16)
                    except Exception:  # noqa: BLE001
                        continue
                    tok = (lg.get("address") or "").lower()
                    tr.append((tok, f, t, amt))
                    tokens.add(tok)
            parsed.append((h, sender, gas_wei, tr))
            if NATIVE.get(chain):
                tokens.add(NATIVE[chain].lower())

        decs = {}
        for tok in list(tokens)[:24]:
            if time.time() - t0 > DEADLINE_SEC:
                break
            key = chain + ":" + tok
            if key in dec_cache:
                decs[tok] = dec_cache[key]
                continue
            d = 18
            try:
                r = rpc(chain, "eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"], timeout=10)
                if r and r != "0x":
                    d = int(r, 16)
            except Exception:  # noqa: BLE001
                d = 18
            if not (0 <= d <= 36):
                d = 18
            decs[tok] = d
            dec_cache[key] = d

        prices = llama_prices(chain, list(tokens))
        native = NATIVE.get(chain)
        native_price = prices.get(native.lower()) if native else None

        for h, sender, gas_wei, tr in parsed:
            if not sender or not native_price:
                info["unpriced_tx"] += 1
                continue
            gas_usd = gas_wei / 1e18 * native_price
            inflow = 0.0
            outflow = 0.0
            for tok, f, t, amt in tr:
                p = prices.get(tok)
                if not p:
                    continue
                v = amt / (10 ** decs.get(tok, 18)) * p
                if t == sender:
                    inflow += v
                if f == sender:
                    outflow += v
            if inflow == 0.0 and outflow == 0.0:
                info["unpriced_tx"] += 1
                continue
            net = inflow - outflow - gas_usd
            info["priced_tx"] += 1
            net_total += net
            if net > 0:
                positive += 1
            a = agg.get((chain, sender))
            if a is None:
                a = {"chain": chain, "address": sender, "contract": tx_meta.get(h, {}).get("contract", ""),
                     "kind": tx_meta.get(h, {}).get("kind", ""), "count": 0, "net": 0.0, "gas": [], "tx": []}
                agg[(chain, sender)] = a
            a["count"] += 1
            a["net"] += net
            a["gas"].append(gas_usd)
            if net > 0 and len(a["tx"]) < 2:
                a["tx"].append(h)

    earners = []
    for a in agg.values():
        factor = (scanned.get(a["chain"]) or {}).get("factor") or 1.0
        earners.append({
            "chain": a["chain"],
            "address": a["address"],
            "contract": a["contract"],
            "method": a["kind"] + " の清算を実行（担保の実受取−返済の実払出−実測ガス）",
            "count_24h": int(round(a["count"] * factor)),
            "est_profit_usd_24h": round(a["net"] * factor, 4),
            "gas_usd_avg": round(sum(a["gas"]) / max(len(a["gas"]), 1), 6),
            "speed_race": "unknown",
            "evidence_tx": a["tx"],
        })
    earners.sort(key=lambda e: -e["est_profit_usd_24h"])

    return {
        "errors": len(errs),
        "error_detail": errs[:8],
        "opportunities": n_events,
        "est_net_usd": round(net_total, 6),
        "positive": positive,
        "earners": earners[:10],
        "scanned": scanned,
        "chains_scanned": list(scanned.keys()),
        "sec": round(time.time() - t0, 2),
        "note": ("research レーンの新しめのチェーンで Aave v3/v2・Compound v2・Comet・Morpho Blue の清算イベントを "
                 "topic0 で拾い、head 以下に丸めた範囲を 200 ブロックずつ読む（chunks_ok/chunks_fail を分離）。"
                 "利益は清算者の実 ERC20 純増×llama 実価格−実測ガス。24h 換算は観測ブロック幅の実時間の外挿"
                 "（上限50倍、factor を scanned に記載）。送信・署名はしない。"),
    }

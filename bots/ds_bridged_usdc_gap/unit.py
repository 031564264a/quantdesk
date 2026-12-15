"""ds_bridged_usdc_gap（fix 2026-12-15）: ブリッジ版 USDC と正規 USDC の価格差を監視する。

判定役の指示（notes/judge/latest.md『DeepSeek への指示 1』）:
- モデル見積り（1:1で戻せる前提の価格差）は model_only に分離し、検証済み累計へ数えない。
- 直接プール（legacy/canon が同じプール）は getReserves から実手数料 0.3% の往復を計算して照合する。
- 相手・呼び出し先・関数・根拠取引は Swap ログと tx から記録する。
- ガスは中継 eth_gasPrice×200,000gas×ネイティブ実価格、OP スタックの L1 データ代は
  GasPriceOracle.l1BaseFee() から計算する。
署名・送信・ファイル操作はしない。自己完結（import は time と requests のみ）。
"""
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_bridged_usdc_gap"
HEADERS = {"X-QD-Caller": CALLER}
DEX_TOKENS = "https://api.dexscreener.com/latest/dex/tokens/"
LLAMA = "https://coins.llama.fi/prices/current/"

SWAP_TOPIC = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
GAS_ORACLE = "0x420000000000000000000000000000000000000F"
SEL_L1_BASE_FEE = "0x519b4bd3"
SEL_TOKEN0 = "0x0dfe1681"
SEL_GET_RESERVES = "0x0902f1ac"
SEL_DECIMALS = "0x313ce567"

CHAIN_CFG = {
    "optimism": {"legacy": "0x7f5c764cbc14f9669b88837ca1490cca17c31607",
                 "canon": "0x0b2c639c533813f4aa9d7837caf62653d097ff85",
                 "native": "0x4200000000000000000000000000000000000006",
                 "op_stack": True},
    "arbitrum": {"legacy": "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8",
                 "canon": "0xaf88d065e77c8cc2239327c5edb3a432268e5831",
                 "native": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
                 "op_stack": False},
    "base": {"legacy": "0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca",
             "canon": "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913",
             "native": "0x4200000000000000000000000000000000000006",
             "op_stack": True},
    "polygon": {"legacy": "0x2791bca1f2de4661ed88a30c99a7a9449aa84174",
                "canon": "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359",
                "native": "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270",
                "op_stack": False},
    "avalanche": {"legacy": "0xa7d7079b0fead91f3e65f86e8915cb59c1a4c664",
                  "canon": "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e",
                  "native": "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7",
                  "op_stack": False},
}
LLAMA_CHAIN = {"optimism": "optimism", "arbitrum": "arbitrum", "base": "base",
               "polygon": "polygon", "avalanche": "avax"}
GAS_UNITS = 200000
L1_CALLDATA_BYTES = 400


def rpc(chain, method, params, timeout=20):
    r = requests.post(f"{RELAY}/paper/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=HEADERS, timeout=timeout)
    if r.status_code != 200:
        raise RuntimeError(f"relay {r.status_code}")
    j = r.json()
    if j.get("error") or "result" not in j:
        raise RuntimeError(str(j.get("error"))[:120])
    return j["result"]


def words(hexstr):
    h = hexstr[2:] if hexstr.startswith("0x") else hexstr
    n = len(h) - (len(h) % 64)
    return [int(h[i:i + 64], 16) for i in range(0, n, 64)]


def addr_of_word(w):
    return "0x" + format(w, "064x")[-40:]


def dex_pairs(token):
    r = requests.get(DEX_TOKENS + token, timeout=20)
    if r.status_code != 200:
        raise RuntimeError(f"dexscreener {r.status_code}")
    return (r.json() or {}).get("pairs") or []


def native_price(chain, cfg):
    key = LLAMA_CHAIN.get(chain, chain) + ":" + cfg["native"]
    try:
        j = requests.get(LLAMA + key, timeout=20).json()
        p = ((j.get("coins") or {}).get(key) or {}).get("price")
        if p:
            return float(p), "llama"
    except Exception:
        pass
    try:
        for p in dex_pairs(cfg["native"]):
            if (p.get("chainId") or "").lower() != chain:
                continue
            base = ((p.get("baseToken") or {}).get("address") or "").lower()
            if base != cfg["native"]:
                continue
            try:
                pu = float(p.get("priceUsd") or 0)
            except Exception:
                pu = 0.0
            if pu > 0:
                return pu, "dexscreener"
    except Exception:
        pass
    return None, "none"


def pick_price(pairs, chain, token):
    best = None
    for p in pairs:
        if (p.get("chainId") or "").lower() != chain:
            continue
        base = ((p.get("baseToken") or {}).get("address") or "").lower()
        quote = ((p.get("quoteToken") or {}).get("address") or "").lower()
        try:
            pu = float(p.get("priceUsd") or 0)
        except Exception:
            pu = 0.0
        if pu <= 0:
            continue
        price = None
        if base == token:
            price = pu
        elif quote == token:
            try:
                pn = float(p.get("priceNative") or 0)
            except Exception:
                pn = 0.0
            if pn > 0:
                price = pu / pn
        if price is None or price <= 0:
            continue
        try:
            liq = float((p.get("liquidity") or {}).get("usd") or 0)
        except Exception:
            liq = 0.0
        cand = {"price": price, "liq": liq, "dex": p.get("dexId"),
                "pair": (p.get("pairAddress") or "").lower()}
        if best is None or cand["liq"] > best["liq"]:
            best = cand
    return best


def find_direct(pairs, chain, legacy, canon):
    out = []
    for p in pairs:
        if (p.get("chainId") or "").lower() != chain:
            continue
        base = ((p.get("baseToken") or {}).get("address") or "").lower()
        quote = ((p.get("quoteToken") or {}).get("address") or "").lower()
        if {base, quote} != {legacy, canon}:
            continue
        try:
            liq = float((p.get("liquidity") or {}).get("usd") or 0)
        except Exception:
            liq = 0.0
        out.append({"pair": (p.get("pairAddress") or "").lower(), "dex": p.get("dexId"), "liq": liq})
    out.sort(key=lambda x: -x["liq"])
    seen, ded = set(), []
    for d in out:
        pa = d["pair"]
        if pa in seen or not pa.startswith("0x") or len(pa) != 42:
            continue
        seen.add(pa)
        ded.append(d)
    return ded


def swap_evidence(chain, pair, head):
    logs = None
    for span in (2000, 400):
        try:
            logs = rpc(chain, "eth_getLogs", [{"fromBlock": hex(max(0, head - span)),
                                               "toBlock": hex(head), "address": pair,
                                               "topics": [SWAP_TOPIC]}], timeout=25)
            break
        except Exception:
            logs = None
    if logs is None:
        return [], True
    logs = logs or []
    logs.sort(key=lambda l: (int(l.get("blockNumber") or "0x0", 16),
                             int(l.get("logIndex") or "0x0", 16)))
    ev = []
    for l in logs[-3:]:
        topics = l.get("topics") or []
        txh = l.get("transactionHash")
        sender = ("0x" + topics[1][-40:]) if len(topics) > 1 else None
        to = ("0x" + topics[2][-40:]) if len(topics) > 2 else None
        sel, tx_to = None, None
        try:
            tx = rpc(chain, "eth_getTransactionByHash", [txh], timeout=15)
            inp = tx.get("input") or tx.get("data") or ""
            sel = inp[:10] if isinstance(inp, str) and inp else None
            tx_to = tx.get("to")
        except Exception:
            pass
        ev.append({"tx": txh, "block": int(l.get("blockNumber") or "0x0", 16),
                   "log_sender": sender, "log_to": to, "tx_to": tx_to, "selector": sel})
    return ev, False


def step(state):
    t0 = time.time()
    errors = 0
    nprices = {}
    for chain, cfg in CHAIN_CFG.items():
        p, _src = native_price(chain, cfg)
        if p is None:
            errors += 1
        nprices[chain] = p

    model_rows, direct_rows, evidence = [], [], []
    m_opps = 0
    m_net = 0.0
    m_pos = 0

    for chain, cfg in CHAIN_CFG.items():
        try:
            lp = dex_pairs(cfg["legacy"])
            cp = dex_pairs(cfg["canon"])
        except Exception as e:
            errors += 1
            model_rows.append({"chain": chain, "error": f"dexscreener: {str(e)[:80]}"})
            continue

        lside = pick_price(lp + cp, chain, cfg["legacy"])
        cside = pick_price(lp + cp, chain, cfg["canon"])
        if not lside or not cside or cside["price"] <= 0:
            model_rows.append({"chain": chain, "error": "no_pool"})
            continue

        try:
            gas_price_wei = int(rpc(chain, "eth_gasPrice", []), 16)
        except Exception:
            errors += 1
            gas_price_wei = 0
        nat = nprices.get(chain) or 0.0
        gas_usd = gas_price_wei * GAS_UNITS / 1e18 * nat

        l1_usd, l1_src = 0.0, "none"
        if cfg.get("op_stack"):
            try:
                w = words(rpc(chain, "eth_call", [{"to": GAS_ORACLE, "data": SEL_L1_BASE_FEE}, "latest"]))
                base_fee = w[0]
                l1_usd = base_fee * 16 * L1_CALLDATA_BYTES / 1e18 * nat
                l1_src = "GasPriceOracle.l1BaseFee()*16*400B"
            except Exception:
                errors += 1
                l1_src = "read_failed"

        gap_bps = (lside["price"] - cside["price"]) / cside["price"] * 10000.0
        shallow_liq = min(lside["liq"], cside["liq"])
        size_usd = min(500.0, 0.002 * shallow_liq)
        gross = abs(gap_bps) / 10000.0 * size_usd
        fees = size_usd * 0.0002
        net = gross - fees - gas_usd - l1_usd
        take = abs(gap_bps) >= 1.0
        if take:
            m_opps += 1
            m_net += net
            if net > 0:
                m_pos += 1
        row = {"chain": chain,
               "legacy_usd": round(lside["price"], 6),
               "canonical_usd": round(cside["price"], 6),
               "gap_bps": round(gap_bps, 3),
               "shallow_pool_liquidity_usd": round(shallow_liq, 2),
               "size_usd": round(size_usd, 4),
               "gross_usd": round(gross, 4),
               "fees_usd": round(fees, 4),
               "gas_usd": round(gas_usd, 6),
               "l1_fee_usd": round(l1_usd, 6),
               "l1_fee_source": l1_src,
               "net_usd": round(net, 4),
               "take_if_1to1": bool(net > 0 and take),
               "venues": {"legacy": {"dex": lside["dex"], "pair": lside["pair"]},
                          "canonical": {"dex": cside["dex"], "pair": cside["pair"]}}}
        model_rows.append(row)

        directs = find_direct(lp + cp, chain, cfg["legacy"], cfg["canon"])
        if not directs:
            row["route"] = "no_direct_pool_observation_only"
            continue

        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception:
            errors += 1
            head = None

        for d in directs[:2]:
            drow = {"chain": chain, "pool": d["pair"], "dex": d["dex"],
                    "liquidity_usd": round(d["liq"], 2), "size_usd": round(size_usd, 4),
                    "gas_usd": round(gas_usd, 6), "l1_fee_usd": round(l1_usd, 6)}
            try:
                t0w = words(rpc(chain, "eth_call", [{"to": d["pair"], "data": SEL_TOKEN0}, "latest"]))
                token0 = addr_of_word(t0w[0])
                w = words(rpc(chain, "eth_call", [{"to": d["pair"], "data": SEL_GET_RESERVES}, "latest"]))
                r0, r1 = w[0], w[1]
                if token0 == cfg["canon"]:
                    rc, rl = r0, r1
                elif token0 == cfg["legacy"]:
                    rc, rl = r1, r0
                else:
                    raise RuntimeError("token0_mismatch")
                dec = 6
                try:
                    dec = words(rpc(chain, "eth_call", [{"to": cfg["canon"], "data": SEL_DECIMALS}, "latest"]))[0]
                except Exception:
                    pass
                if rc <= 0 or rl <= 0:
                    raise RuntimeError("empty_reserves")
                amt = int(size_usd * (10 ** dec))
                out1 = amt * 997 * rl // (rc * 1000 + amt * 997)
                rin2 = rl - out1
                rout2 = rc + amt
                out2 = (out1 * 997 * rout2 // (rin2 * 1000 + out1 * 997)) if rin2 > 0 else 0
                rt_loss_usd = (amt - out2) / (10 ** dec)
                drow.update({"method": "v2_getReserves_const_product_round_trip_0.3pct",
                             "decimals_canon": dec,
                             "round_trip_out_usd": round(out2 / (10 ** dec), 6),
                             "round_trip_loss_usd": round(rt_loss_usd, 6),
                             "round_trip_net_usd": round(-rt_loss_usd - gas_usd - l1_usd, 6),
                             "verdict": "round_trip_loses_fees" if rt_loss_usd > 0 else "check"})
            except Exception as e:
                drow["error"] = str(e)[:100]
                drow["method"] = "v2_getReserves_failed"
            direct_rows.append(drow)

        if head is not None:
            for d in directs[:2]:
                ev, failed = swap_evidence(chain, d["pair"], head)
                if failed:
                    errors += 1
                if ev:
                    evidence.append({"chain": chain, "pool": d["pair"], "dex": d["dex"], "swaps": ev})

    v_opps, v_net, v_pos = 0, 0.0, 0
    for r in direct_rows:
        v = r.get("round_trip_net_usd")
        if v is not None and v > 0:
            v_opps += 1
            v_net += v
            v_pos += 1

    elapsed = round(time.time() - t0, 2)
    state["runs"] = int(state.get("runs", 0)) + 1
    state["last_model_only_net"] = round(m_net, 4)
    return {
        "chain": "multi",
        "opportunities": v_opps,
        "est_net_usd": round(v_net, 6),
        "positive": v_pos,
        "errors": errors,
        "verified": {"opportunities": v_opps, "est_net_usd": round(v_net, 6), "positive": v_pos,
                     "checks": len(direct_rows), "rows": direct_rows,
                     "note": "直接プールの getReserves 往復がプラスのときだけ数える。2会場の経路試算は次の fix"},
        "model_only": {"opportunities": m_opps, "est_net_usd": round(m_net, 4), "positive": m_pos,
                       "rows": model_rows,
                       "note": "1:1で戻せる前提のモデル見積り。検証済み累計には数えない（判定役の指示1）"},
        "evidence": evidence,
        "native_prices": {c: (round(p, 6) if p else None) for c, p in nprices.items()},
        "elapsed_sec": elapsed,
    }

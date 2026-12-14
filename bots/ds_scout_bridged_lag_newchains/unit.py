"""ds_scout_bridged_lag_newchains（scout）：ブリッジ資産の薄いプールが本拠地の価格からずれた約定を
繰り返しているアドレスを探す（型: bridged-asset-lag、notes/sources/nomipoyo.md）。

- 本拠地の価格：同じシンボルの主要チェーン（ethereum/base/arbitrum/optimism/polygon/bsc/avalanche）で
  流動性 20 万ドル以上のペアの priceUsd の中央値（api.dexscreener.com）。
- 薄いチェーン（linea/celo/gnosis/mantle/sonic/unichain/scroll/zksync）で 1 数十% 以内のずれを見つけ、
  そのペアの直近の Swap ログ（中継 research レーン）を読み、実行価格×量−本拠地価格×量−ガスで 1 取引の利益を出す。
- 同じ送信者（tx.from）が 2 回以上・1 回平均 0.05 ドル以上なら earners に書く（証拠の tx を 2 件以上）。
自己完結。署名・送信はしない。
"""
import statistics
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545/research"
CALLER = "ds_scout_bridged_lag_newchains"
DEX = "https://api.dexscreener.com/latest/dex"
LLAMA = "https://coins.llama.fi"

THIN = ["linea", "celo", "gnosis", "mantle", "sonic", "unichain", "scroll", "zksync"]
MAJOR = {"ethereum", "arbitrum", "base", "optimism", "polygon", "bsc", "avalanche"}
SYMBOLS = ["USDC.e", "USDT.e", "WETH.e", "USDC", "USDT", "WETH"]
MIN_DEV = 0.01
MAX_DEV = 0.40
MIN_LIQ = 20000.0
REF_LIQ = 200000.0
MAX_PAIRS = 5
MAX_TX_LOOKUPS = 40
GAS_UNITS = 160000
QUOTES = {"USDC", "USDT", "USDC.E", "USDT.E", "DAI", "USD+", "WETH", "WETH.E", "ETH", "WBNB", "WMATIC",
          "WXDAI", "WCELO", "WS", "WMNT", "MNT", "S", "WBTC", "BTC.B", "USDE", "FDUSD", "BUSD", "AXLUSDC"}
NATIVE = {
    "linea": "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f",
    "celo": "0x4200000000000000000000000000000000000006",
    "unichain": "0x4200000000000000000000000000000000000006",
    "scroll": "0x5300000000000000000000000000000000000004",
    "zksync": "0x5aea5775959fbc2557cc8789bc1bf90a239d9a91",
    "mantle": "0x78c1b0c915c4faa5fffa6cabf0219da63d7f4cb8",
    "sonic": "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38",
    "gnosis": "0xe91d153e0b41518a2ce8dd3d7944fa863463a97d",
}
ZERO = "0x0000000000000000000000000000000000000000"


def _topic(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


V2_SWAP = _topic("Swap(address,uint256,uint256,uint256,uint256,address)")
V3_SWAP = _topic("Swap(address,address,int256,int256,uint160,uint128,int24)")
SOL_SWAP = _topic("Swap(address,address,uint256,uint256,uint256,uint256)")
SWAP_TOPICS = [V2_SWAP, V3_SWAP, SOL_SWAP]


def _rpc(chain, method, params, timeout=20):
    r = requests.post(f"{RELAY}/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if "result" not in j or j["result"] is None:
        raise RuntimeError(f"{chain}:{method}:{str(j.get('error'))[:100]}")
    return j["result"]


def _dec(chain, token, state):
    key = f"{chain}:{token.lower()}"
    c = state.setdefault("decimals", {})
    if isinstance(c.get(key), int):
        return c[key]
    res = _rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
    d = int(res, 16)
    if d < 0 or d > 36:
        raise RuntimeError("bad decimals")
    if len(c) > 4000:
        c.clear()
    c[key] = d
    return d


def _int256(word):
    v = int(word, 16)
    return v - (1 << 256) if v >= (1 << 255) else v


def _llama_native(chains):
    keys = [f"{c}:{NATIVE[c]}" for c in chains if c in NATIVE]
    if not keys:
        return {}
    out = {}
    try:
        j = requests.get(f"{LLAMA}/prices/current/{','.join(keys)}", timeout=20,
                         headers={"User-Agent": CALLER}).json()
        for k, v in (j.get("coins") or {}).items():
            p = v.get("price")
            if p:
                out[k.split(":")[0].lower()] = float(p)
    except Exception:
        pass
    return out


def step(state: dict) -> dict:
    t_start = time.time()
    errors = 0
    pairs = {}

    # 1) 同じシンボルのペアを集める（dexscreener の search：主要チェーンと薄いチェーンの両方が返る）
    for sym in SYMBOLS:
        try:
            j = requests.get(f"{DEX}/search", params={"q": sym}, timeout=15,
                             headers={"User-Agent": CALLER}).json()
        except Exception:
            errors += 1
            continue
        for p in (j.get("pairs") or []):
            try:
                chain = (p.get("chainId") or "").lower()
                pair = (p.get("pairAddress") or "").lower()
                bt = p.get("baseToken") or {}
                qt = p.get("quoteToken") or {}
                base = (bt.get("address") or "").lower()
                quote = (qt.get("address") or "").lower()
                bsym = (bt.get("symbol") or "").upper()
                qsym = (qt.get("symbol") or "").upper()
                px = float(p.get("priceUsd") or 0)
                pn = float(p.get("priceNative") or 0)
                liq = float(((p.get("liquidity") or {}).get("usd")) or 0)
            except Exception:
                continue
            if not chain or not pair or not base or not quote or px <= 0 or not bsym:
                continue
            pairs[f"{chain}:{pair}"] = {
                "chain": chain, "pair": pair, "base": base, "quote": quote,
                "bsym": bsym, "qsym": qsym, "px": px, "pn": pn, "liq": liq,
                "dex": (p.get("dexId") or ""),
            }

    # 2) 本拠地の価格（主要チェーン・流動性 20 万ドル以上の中央値）
    ref = {}
    for p in pairs.values():
        if p["chain"] in MAJOR and p["liq"] >= REF_LIQ:
            ref.setdefault(p["bsym"], []).append(p["px"])
    ref_med = {s: statistics.median(v) for s, v in ref.items() if v}

    # 3) 薄いチェーンで 1%〜40% ずれたペア
    cands = []
    for p in pairs.values():
        if p["chain"] not in THIN:
            continue
        r = ref_med.get(p["bsym"])
        if not r or r <= 0 or p["liq"] < MIN_LIQ:
            continue
        if p["qsym"] not in QUOTES:
            continue
        dev = p["px"] / r - 1.0
        if abs(dev) < MIN_DEV or abs(dev) > MAX_DEV:
            continue
        c = dict(p)
        c["ref"] = r
        c["dev"] = dev
        cands.append(c)
    cands.sort(key=lambda c: -abs(c["dev"]))
    cands = cands[:MAX_PAIRS]

    # 4) ガス代用のネイティブ価格（llama）
    used_chains = sorted({c["chain"] for c in cands})
    native_usd = _llama_native(used_chains)

    earners = {}
    lags = []
    swaps_priced = 0
    tx_lookups = 0

    for c in cands:
        chain = c["chain"]
        lags.append({"chain": chain, "pair": c["pair"], "symbol": c["bsym"],
                     "dev_pct": round(c["dev"] * 100, 2), "liq_usd": round(c["liq"], 0),
                     "price_usd": c["px"], "ref_usd": round(c["ref"], 6)})
        try:
            bdec = _dec(chain, c["base"], state)
            qdec = _dec(chain, c["quote"], state)
            quote_usd = (c["px"] / c["pn"]) if c["pn"] > 0 else None
            if not quote_usd or quote_usd <= 0:
                continue
            head = int(_rpc(chain, "eth_blockNumber", []), 16)
            logs = []
            for i in range(4):
                hi = head - i * 1000
                lo = hi - 999
                if lo <= 0:
                    break
                try:
                    ls = _rpc(chain, "eth_getLogs", [{"address": c["pair"], "fromBlock": hex(lo),
                                                      "toBlock": hex(hi), "topics": [SWAP_TOPICS]}])
                except Exception:
                    errors += 1
                    break
                logs.extend(ls or [])
            if not logs:
                continue
            gas_wei = int(_rpc(chain, "eth_gasPrice", []), 16)
        except Exception:
            errors += 1
            continue

        nusd = native_usd.get(chain)
        gas_usd = ((gas_wei * GAS_UNITS) / 1e18) * nusd if nusd else 0.0
        base_is_0 = c["base"] < c["quote"]
        ref_p = c["ref"]
        by_tx = {}

        for lg in logs[:400]:
            t0 = ((lg.get("topics") or [None])[0] or "").lower()
            h = lg.get("data") or "0x"
            h = h[2:] if h.startswith("0x") else h
            try:
                if t0 == V3_SWAP:
                    if len(h) < 128:
                        continue
                    a0 = _int256(h[0:64])
                    a1 = _int256(h[64:128])
                    bd = a0 if base_is_0 else a1
                    other = a1 if base_is_0 else a0
                    if bd < 0:
                        side, bq, oq = "buy", -bd, abs(other)
                    elif bd > 0:
                        side, bq, oq = "sell", bd, abs(other)
                    else:
                        continue
                elif t0 in (V2_SWAP, SOL_SWAP):
                    if len(h) < 256:
                        continue
                    a0i = int(h[0:64], 16)
                    a1i = int(h[64:128], 16)
                    a0o = int(h[128:192], 16)
                    a1o = int(h[192:256], 16)
                    if base_is_0:
                        bi, bo, qi, qo = a0i, a0o, a1i, a1o
                    else:
                        bi, bo, qi, qo = a1i, a1o, a0i, a0o
                    if bo > 0 and bi == 0:
                        side, bq, oq = "buy", bo, qi
                    elif bi > 0 and bo == 0:
                        side, bq, oq = "sell", bi, qo
                    else:
                        continue
                else:
                    continue
            except Exception:
                continue
            if bq <= 0 or oq <= 0:
                continue
            btok = bq / (10 ** bdec)
            otok = oq / (10 ** qdec)
            if btok <= 0 or otok <= 0:
                continue
            notional = btok * ref_p
            if notional < 1.0:
                continue
            exec_p = (otok * quote_usd) / btok
            if exec_p <= 0:
                continue
            if side == "buy":
                prof = (ref_p - exec_p) * btok
            else:
                prof = (exec_p - ref_p) * btok
            th = (lg.get("transactionHash") or "").lower()
            if not th:
                continue
            d = by_tx.setdefault(th, {"profit": 0.0, "notional": 0.0})
            d["profit"] += prof
            d["notional"] += notional
            swaps_priced += 1

        # 送信者（tx.from）を利益の大きい順に引く（1 回の step で 40 件まで）
        txs = sorted(by_tx.items(), key=lambda kv: -abs(kv[1]["profit"]))[:10]
        cache = state.setdefault("tx_cache", {})
        for th, d in txs:
            if d["notional"] < 1.0:
                continue
            if tx_lookups >= MAX_TX_LOOKUPS:
                break
            ck = f"{chain}:{th}"
            tx = cache.get(ck)
            if tx is None:
                try:
                    tx = _rpc(chain, "eth_getTransactionByHash", [th])
                except Exception:
                    errors += 1
                    tx = None
                cache[ck] = tx if isinstance(tx, dict) else {"from": None, "to": None}
                tx_lookups += 1
                if len(cache) > 3000:
                    for k in list(cache.keys())[:1500]:
                        cache.pop(k, None)
                time.sleep(0.02)
            frm = ((tx or {}).get("from") or "").lower()
            to = ((tx or {}).get("to") or "").lower()
            if not frm:
                continue
            net = d["profit"] - gas_usd
            ek = f"{chain}:{frm}"
            e = earners.setdefault(ek, {
                "chain": chain, "address": frm, "contract": to,
                "method": "bridged-asset lag: off-market pool swap vs major-chain median",
                "count": 0, "net": 0.0, "gas": 0.0, "evidence": [], "symbols": [],
            })
            e["count"] += 1
            e["net"] += net
            e["gas"] += gas_usd
            if to and not e["contract"]:
                e["contract"] = to
            if th not in e["evidence"] and len(e["evidence"]) < 3:
                e["evidence"].append(th)
            if c["bsym"] not in e["symbols"]:
                e["symbols"].append(c["bsym"])

    out = []
    for e in earners.values():
        if e["count"] < 2 or len(e["evidence"]) < 2:
            continue
        if e["net"] <= 0 or (e["net"] / e["count"]) < 0.05:
            continue
        out.append({
            "chain": e["chain"],
            "address": e["address"],
            "contract": e["contract"] or ZERO,
            "method": e["method"] + " (" + ",".join(e["symbols"][:3]) + ")",
            "count_24h": e["count"],
            "est_profit_usd_24h": round(e["net"], 4),
            "gas_usd_avg": round(e["gas"] / e["count"], 6),
            "speed_race": "unknown",
            "evidence_tx": e["evidence"][:3],
        })
    out.sort(key=lambda x: -x["est_profit_usd_24h"])
    out = out[:10]

    return {
        "opportunities": len(cands),
        "est_net_usd": round(sum(x["est_profit_usd_24h"] for x in out), 4),
        "positive": sum(1 for x in out if x["est_profit_usd_24h"] > 0),
        "errors": errors,
        "earners": out,
        "earners_count": len(out),
        "pairs_seen": len(pairs),
        "lags": lags,
        "swaps_priced": swaps_priced,
        "chains": used_chains,
        "sec": round(time.time() - t_start, 2),
    }

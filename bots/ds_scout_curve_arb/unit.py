"""ds_scout_curve_arb（scout）：Curve 系 stableswap のプール間裁定で繰り返し稼ぐアドレスを探す。

research レーンで TokenExchange / TokenExchangeUnderlying のログを topic0 だけで読み、同じ tx が
2 つ以上のプールを触っているもの（プール間裁定 or multi-hop）を候補にする。receipt を取って
送信者(tx.from)の ERC20 正味増分を coins.llama.fi の実価格で評価し、実測ガス
（gasUsed×effectiveGasPrice×ネイティブ実価格）を引いた額がプラスの送信者だけを earners に出す。
価格の取れないトークンが 1 つでも絡む tx と、ネイティブを入力にした tx（value>0、入力側を測れない）は
数えない（過大評価を避ける）。自己完結。送信・署名・鍵・ファイル操作はしない。
"""
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
NAME = "ds_scout_curve_arb"
CHAINS = ["ethereum", "arbitrum", "base", "optimism", "polygon"]
SPAN = 200
MAX_TX = 10
MIN_PROFIT = 0.02
HIST_SEC = 24 * 3600
NATIVE_KEY = {
    "ethereum": "coingecko:ethereum",
    "arbitrum": "coingecko:ethereum",
    "base": "coingecko:ethereum",
    "optimism": "coingecko:ethereum",
    "polygon": "coingecko:matic-network",
}


def _topic(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


TE = _topic("TokenExchange(address,int128,uint256,int128,uint256)")
TEU = _topic("TokenExchangeUnderlying(address,int128,uint256,int128,uint256)")
TRANSFER = _topic("Transfer(address,address,uint256)")


def rpc(chain, method, params, timeout=25):
    """中継の research レーンへ単発の JSON-RPC（配列のバッチは送らない）。"""
    r = requests.post(
        f"{RELAY}/research/{chain}",
        headers={"X-QD-Caller": NAME},
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j.get("error"))[:140])
    return j.get("result")


def get_logs(chain, frm, to, topics):
    """getLogs。区間が長すぎると拒否されるので、失敗したら窓を半分にして再試行。"""
    lo, hi = frm, to
    while hi >= lo:
        try:
            return rpc(chain, "eth_getLogs", [{"fromBlock": hex(lo), "toBlock": hex(hi), "topics": topics}]) or []
        except Exception:
            span = hi - lo + 1
            if span <= 4:
                raise
            hi = lo + span // 2 - 1
    return []


def llama_prices(keys):
    """coins.llama.fi の実価格。key は 'chain:0xaddr' か 'coingecko:ethereum'。"""
    keys = list(dict.fromkeys(k for k in keys if k))
    out = {}
    for i in range(0, len(keys), 40):
        chunk = keys[i:i + 40]
        try:
            j = requests.get("https://coins.llama.fi/prices/current/" + ",".join(chunk), timeout=20).json()
        except Exception:
            continue
        for k, v in (j.get("coins") or {}).items():
            try:
                out[k.lower()] = (float(v["price"]), int(v["decimals"]))
            except Exception:
                continue
    return out


def step(state):
    now = int(time.time())
    errors = 0
    detail = []
    scanned = {}
    cand = []

    # 1) Curve の TokenExchange を topic0 だけで読み、同一 tx が 2 プール以上を触るものを候補に
    for chain in CHAINS:
        try:
            latest = int(rpc(chain, "eth_blockNumber", []), 16)
            frm = max(0, latest - SPAN + 1)
            logs = get_logs(chain, frm, latest, [[TE, TEU]])
        except Exception as exc:  # noqa: BLE001
            errors += 1
            detail.append(f"{chain} getLogs: {str(exc)[:80]}")
            continue
        by_tx = {}
        for lg in logs:
            txh = (lg.get("transactionHash") or "").lower()
            if not txh:
                continue
            try:
                blk = int(lg.get("blockNumber") or "0x0", 16)
            except Exception:
                continue
            e = by_tx.setdefault(txh, {"block": blk, "pools": set()})
            e["pools"].add((lg.get("address") or "").lower())
        scanned[chain] = {"from": frm, "to": latest, "logs": len(logs), "tx": len(by_tx)}
        for txh, e in by_tx.items():
            if len(e["pools"]) >= 2:
                cand.append((chain, txh, e["block"], len(e["pools"])))

    cand.sort(key=lambda x: -x[3])

    # 2) 候補 tx の receipt を取り、tx.from の ERC20 正味増分と実測ガスを出す
    txs = []
    price_keys = list(NATIVE_KEY.values())
    for chain, txh, blk, npools in cand[:MAX_TX]:
        try:
            txo = rpc(chain, "eth_getTransactionByHash", [txh])
            if not txo:
                continue
            if int(txo.get("value") or "0x0", 16) != 0:
                continue  # ネイティブ入力は入力側を測れないので数えない
            sender = (txo.get("from") or "").lower()
            to_addr = (txo.get("to") or "").lower()
            if not sender or sender == to_addr:
                continue
            rc = rpc(chain, "eth_getTransactionReceipt", [txh], timeout=30)
            if not rc or str(rc.get("status")) not in ("0x1", "1"):
                continue
            deltas = {}
            for lg in (rc.get("logs") or []):
                topics = lg.get("topics") or []
                if len(topics) < 3 or (topics[0] or "").lower() != TRANSFER:
                    continue
                try:
                    src = "0x" + topics[1][-40:].lower()
                    dst = "0x" + topics[2][-40:].lower()
                    val = int(lg.get("data") or "0x0", 16)
                except Exception:
                    continue
                tok = (lg.get("address") or "").lower()
                if not tok:
                    continue
                if dst == sender:
                    deltas[tok] = deltas.get(tok, 0) + val
                if src == sender:
                    deltas[tok] = deltas.get(tok, 0) - val
            if not deltas:
                continue
            try:
                gas = int(rc.get("gasUsed") or "0x0", 16) * int(rc.get("effectiveGasPrice") or "0x0", 16)
            except Exception:
                gas = 0
            txs.append({"chain": chain, "tx": txh, "from": sender, "to": to_addr,
                        "deltas": deltas, "gas": gas, "block": blk})
            for tok in deltas:
                price_keys.append(f"{chain}:{tok}")
        except Exception as exc:  # noqa: BLE001
            errors += 1
            detail.append(f"{chain}/{txh[:10]}: {str(exc)[:70]}")

    prices = llama_prices(price_keys)

    # 3) 同じ block で 2 人以上が Curve を触っていれば速さ勝負の印
    per_block = {}
    for t in txs:
        per_block.setdefault((t["chain"], t["block"]), set()).add(t["from"])
    raced = {k for k, v in per_block.items() if len(v) >= 2}

    hist = [h for h in (state.get("hist") or []) if now - int(h.get("t", 0)) < HIST_SEC]
    n_prof = 0
    sum_prof = 0.0
    for t in txs:
        nat = prices.get(NATIVE_KEY.get(t["chain"], ""))
        if not nat:
            continue
        gas_usd = t["gas"] / 1e18 * nat[0]
        prof = 0.0
        unpriced = 0
        for tok, raw in t["deltas"].items():
            p = prices.get(f"{t['chain']}:{tok}")
            if not p:
                unpriced += 1
                continue
            prof += raw / (10 ** p[1]) * p[0]
        if unpriced:
            continue  # 価格の取れないトークンが絡むなら数えない（保守的）
        prof -= gas_usd
        if prof <= MIN_PROFIT:
            continue
        n_prof += 1
        sum_prof += prof
        hist.append({"t": now, "chain": t["chain"], "addr": t["from"], "contract": t["to"],
                     "p": round(prof, 6), "g": round(gas_usd, 6), "tx": t["tx"], "b": t["block"]})

    hist = hist[-3000:]
    state["hist"] = hist

    agg = {}
    for h in hist:
        a = agg.setdefault((h.get("chain"), h.get("addr")),
                           {"n": 0, "p": 0.0, "g": 0.0, "tx": [], "c": "", "raced": False})
        a["n"] += 1
        a["p"] += float(h.get("p") or 0)
        a["g"] += float(h.get("g") or 0)
        if h.get("contract"):
            a["c"] = h["contract"]
        if (h.get("chain"), h.get("b")) in raced:
            a["raced"] = True
        if h.get("tx") and len(a["tx"]) < 2:
            a["tx"].append(h["tx"])

    earners = []
    for (chain, addr), a in sorted(agg.items(), key=lambda kv: -kv[1]["p"])[:10]:
        earners.append({
            "chain": chain,
            "address": addr,
            "contract": a["c"],
            "method": "Curve stableswap の TokenExchange/TokenExchangeUnderlying を同一 tx で複数プール"
                      "（プール間裁定）。利益＝tx.from の ERC20 正味増分×coins.llama.fi 実価格−実測ガス",
            "count_24h": a["n"],
            "est_profit_usd_24h": round(a["p"], 6),
            "gas_usd_avg": round(a["g"] / max(a["n"], 1), 6),
            "speed_race": "yes" if a["raced"] else "unknown",
            "evidence_tx": a["tx"],
        })

    return {
        "errors": errors,
        "opportunities": n_prof,
        "est_net_usd": round(sum_prof, 6),
        "positive": n_prof,
        "earners": earners,
        "candidates": len(cand),
        "tx_checked": len(txs),
        "scanned": scanned,
        "error_detail": detail[:5],
        "note": "Curve の TokenExchange を topic0 のみで読み、同一 tx が 2 プール以上を触るものだけを候補に、"
                "tx.from の ERC20 正味増分を実価格で評価して実測ガスを引く。value>0（ネイティブ入力）と"
                "価格の取れないトークンが絡む tx は数えないので、利益は下限寄り。割り込みはしない。",
    }

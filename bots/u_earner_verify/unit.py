"""u_earner_verify（runner の単位）：notes/earners の「稼いでいる相手」の数字を、実際の取引記録（receipt）で確かめ直す。

なぜ（notes/2026-12-14-1230-why-profit-zero.md の D）：
  scout が自動で書いた推定利益の合計 14.6 万ドルのうち 11.9 万ドルが Optimism の 1 件（24時間に 3 回）で、
  借りた額や中継の残高移動を利益に数えている疑いがある。まねる相手の根拠が間違っていると、0→1 禁止の原則が空回りする。
やり方：推定利益の大きい順に最大 10 件、証拠の取引を最大 3 件ずつ読み、
  - 相手のアドレスと、取引の呼び出し先（tx.to）を「相手の財布」とみなし、その出入りの ERC20 Transfer を差し引きする
  - 価格は DeFiLlama の現在値、ガス代は receipt（gasUsed × effectiveGasPrice ＋ OP Stack の l1Fee）
  - 1 取引の実際の純益 × 24時間の回数 と、ノートの推定を比べる
  ネイティブ通貨（ETH）そのものの出入り（内部送金）は receipt に出ないので数えない（下限の値になる）。
自己完結。読むだけで、取引は送らない。中継の research レーンと DeFiLlama の価格 API だけを使う。
"""
import re
import time
from pathlib import Path

import requests
from eth_abi import decode

INTERVAL_SEC = 3600    # 1 時間に 1 回（12-14 14:30 Opus：6時間・毎回同じ上位10件だと新しい候補が確かめられない。P9）
ENABLED = True
RELAY = "http://127.0.0.1:8545/research/"
LLAMA = "https://coins.llama.fi/prices/current/"
HDR = {"X-QD-Caller": "u_earner_verify"}
EARNERS = Path(__file__).resolve().parents[2] / "notes" / "earners"
TOP_N = 10
TX_PER_EARNER = 3
T_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
NATIVE = {"polygon": "coingecko:polygon-ecosystem-token", "bsc": "coingecko:binancecoin", "avalanche": "coingecko:avalanche-2",
          "gnosis": "coingecko:xdai", "celo": "coingecko:celo", "mantle": "coingecko:mantle", "sonic": "coingecko:sonic-3"}
LLAMA_CHAIN = {"bnb": "bsc", "avalanche": "avax", "zksync": "era"}


def rpc(chain, method, params):
    j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=HDR, timeout=30).json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j["result"]


def prices(keys, cache):
    need = [k for k in keys if k not in cache]
    for i in range(0, len(need), 40):
        j = requests.get(LLAMA + ",".join(need[i:i + 40]), timeout=30).json().get("coins", {})
        for k in need[i:i + 40]:
            v = j.get(k) or j.get(k.lower()) or {}
            cache[k] = (v.get("price"), v.get("decimals"))
    return {k: cache[k] for k in keys}


def read_notes(done=None):
    done = done or {}
    out = []
    for f in EARNERS.glob("*.md"):
        t = f.read_text()
        m = re.search(r"推定利益 ([0-9.]+) ドル", t)
        head = re.match(r"# (\S+) (0x[0-9a-fA-F]{40})", t)
        if not (m and head):
            continue
        cnt = re.search(r"直近24時間：([0-9]+) 回", t)
        txs = re.findall(r"0x[0-9a-fA-F]{64}", t.split("証拠の取引：", 1)[-1])
        out.append({"note": f.name, "chain": head.group(1).lower(), "addr": head.group(2).lower(),
                    "claim_24h": float(m.group(1)), "count_24h": int(cnt.group(1)) if cnt else None, "txs": txs[:TX_PER_EARNER]})
    # 12-14 14:30：確かめ済み（同じ推定額）は飛ばし、まだのものを推定の大きい順に。unverified は 24 時間後にやり直す
    now = time.time()
    def fresh(x):
        d = done.get(x["note"])
        if not d or d.get("claim") != x["claim_24h"]:
            return True
        return d.get("verdict") == "unverified" and now - d.get("t", 0) > 86400
    return sorted([x for x in out if fresh(x)], key=lambda x: -x["claim_24h"])[:TOP_N]


def tx_net(chain, tx, addr, pcache):
    r = rpc(chain, "eth_getTransactionReceipt", [tx])
    t = rpc(chain, "eth_getTransactionByHash", [tx])
    wallet = {addr, (t.get("to") or "").lower(), (r.get("from") or "").lower()}
    wallet.discard("")
    flows = {}
    for lg in r.get("logs", []):
        tp = lg.get("topics") or []
        if len(tp) != 3 or tp[0] != T_TRANSFER or len(lg.get("data", "")) < 66:
            continue
        frm, to = "0x" + tp[1][-40:], "0x" + tp[2][-40:]
        amt = decode(["uint256"], bytes.fromhex(lg["data"][2:66]))[0]
        tok = lg["address"].lower()
        if to in wallet and frm not in wallet:
            flows[tok] = flows.get(tok, 0) + amt
        elif frm in wallet and to not in wallet:
            flows[tok] = flows.get(tok, 0) - amt
    lc = LLAMA_CHAIN.get(chain, chain)
    keys = [f"{lc}:{tok}" for tok in flows]
    nat_key = NATIVE.get(chain, "coingecko:ethereum")
    px = prices(keys + [nat_key], pcache)
    usd, unpriced = 0.0, 0
    for tok, amt in flows.items():
        p, dec = px.get(f"{lc}:{tok}", (None, None))
        if p is None or dec is None:
            unpriced += 1
            continue
        usd += amt / 10 ** dec * p
    wei = int(r.get("gasUsed", "0x0"), 16) * int(r.get("effectiveGasPrice", "0x0"), 16) + int(r.get("l1Fee") or "0x0", 16)
    gas = wei / 1e18 * (px[nat_key][0] or 0)
    return {"tx": tx, "net_usd": round(usd - gas, 4), "gas_usd": round(gas, 4), "tokens": len(flows), "unpriced": unpriced,
            "status": int(r.get("status", "0x1"), 16), "to": (t.get("to") or "").lower()}


def step(state):
    pcache = {}
    results, errors = [], 0
    done = state.setdefault("done", {})
    for e in read_notes(done):
        checked = []
        for tx in e["txs"]:
            try:
                checked.append(tx_net(e["chain"], tx, e["addr"], pcache))
            except Exception as ex:  # noqa: BLE001
                errors += 1
                checked.append({"tx": tx, "error": str(ex)[:120]})
        ok = [c for c in checked if "net_usd" in c]
        per_tx = sum(c["net_usd"] for c in ok) / len(ok) if ok else None
        est = per_tx * e["count_24h"] if per_tx is not None and e["count_24h"] else None
        if est is None:
            verdict = "unverified"
        elif est <= 0:
            verdict = "no_profit"
        elif e["claim_24h"] > 10 * est:
            verdict = "overstated"
        elif e["claim_24h"] < est / 10:
            verdict = "understated"
        else:
            verdict = "plausible"
        results.append({"note": e["note"], "chain": e["chain"], "claim_24h": e["claim_24h"], "count_24h": e["count_24h"],
                        "verified_per_tx_usd": None if per_tx is None else round(per_tx, 4),
                        "verified_24h_usd": None if est is None else round(est, 2), "verdict": verdict, "txs": checked})
    state["last"] = int(time.time())
    for r in results:
        done[r["note"]] = {"claim": r["claim_24h"], "verdict": r["verdict"], "t": state["last"],
                           "verified_24h_usd": r["verified_24h_usd"], "chain": r["chain"]}
    plausible = [r for r in results if r["verdict"] == "plausible"]
    allv = {}
    for d in done.values():
        allv[d["verdict"]] = allv.get(d["verdict"], 0) + 1
    return {"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": errors, "checked": len(results),
            "plausible": len(plausible), "overstated": sum(1 for r in results if r["verdict"] == "overstated"),
            "claim_sum_usd": round(sum(r["claim_24h"] for r in results), 2),
            "verified_sum_usd": round(sum(r["verified_24h_usd"] or 0 for r in results), 2), "earners": results,
            "cumulative": {"checked": len(done), "by_verdict": allv,
                           "plausible": sorted([k for k, d in done.items() if d["verdict"] == "plausible"])},
            "note": "verified_*＝receipt の ERC20 出入り（相手のアドレス・tx.to・送信者）の差し引き − ガス代。ETH の内部送金は数えない（下限）。"}

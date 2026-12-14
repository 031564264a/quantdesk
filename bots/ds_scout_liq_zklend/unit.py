"""ds_scout_liq_zklend: ZeroLend 系（Aave V3 互換）で実際に清算して稼いでいる liquidator を探す scout。

linea/scroll/mantle/blast/zksync/base で Aave V3 の
LiquidationCall(address,address,address,uint256,uint256,address,bool) を topic0 だけで読み
（プール住所を絞らない＝どのフォークでも拾う）、liquidator ごとにまとめる。
純益＝清算された担保額×価格 − 債務額×価格 − 実測ガス（gasUsed×effectiveGasPrice×ネイティブ価格）。
価格は coins.llama.fi。同じ借り手を 2 人以上の清算者が清算していれば speed_race=yes。割り込みはしない。自己完結。
"""
import json  # noqa: F401
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1200
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_liq_zklend"
LANE = "research"

CHAINS = ["linea", "scroll", "mantle", "blast", "zksync", "base"]
BLOCK_LADDER = [500, 200, 100, 50, 20, 10]
MAX_EVENTS_PER_CHAIN = 12
MAX_RECEIPTS_TOTAL = 48
DEC = "0x313ce567"

# ガス代を USD にするためのネイティブ（WETH）住所。価格は llama.fi。
WETH = {
    "linea": "0xe5D7C2a44FfDDf6b295A15c148167daaAf5Cf34f",
    "scroll": "0x5300000000000000000000000000000000000004",
    "mantle": "0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000",
    "blast": "0x4300000000000000000000000000000000000004",
    "zksync": "0x5AEa5775959fBC2557Cc8789bC1bf90A239D9a91",
    "base": "0x4200000000000000000000000000000000000006",
}
CHAINKEY = {"linea": "linea", "scroll": "scroll", "mantle": "mantle",
            "blast": "blast", "zksync": "zksync", "base": "base"}


def topic0(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


LIQ = topic0("LiquidationCall(address,address,address,uint256,uint256,address,bool)")


def rpc(chain, method, params, timeout=25):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    r = requests.post(f"{RELAY}/{LANE}/{chain}", json=body,
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and "error" in j:
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def to_int(h):
    if h is None or h == "0x":
        return 0
    return int(h, 16)


def word(data, i):
    s = data[2 + 64 * i: 2 + 64 * (i + 1)]
    return int(s, 16) if s else 0


def addr_word(data, i):
    s = data[2 + 64 * i: 2 + 64 * (i + 1)]
    return ("0x" + s[-40:]) if len(s) >= 40 else None


def parse_liq(log):
    t = log.get("topics") or []
    if len(t) < 4:
        return None
    collateral = "0x" + t[1][-40:]
    debt = "0x" + t[2][-40:]
    user = "0x" + t[3][-40:]
    d = log.get("data") or "0x"
    return {
        "collateral": collateral,
        "debt": debt,
        "user": user,
        "debt_amt": word(d, 0),
        "coll_amt": word(d, 1),
        "liquidator": addr_word(d, 2),
    }


def scan_chain(chain):
    """直近ウィンドウで LiquidationCall を読む。getLogs 上限に当たったら窓を縮める。"""
    latest = to_int(rpc(chain, "eth_blockNumber", []))
    last_err = None
    for span in BLOCK_LADDER:
        frm = max(0, latest - span + 1)
        try:
            logs = rpc(chain, "eth_getLogs",
                       [{"fromBlock": hex(frm), "toBlock": hex(latest), "topics": [LIQ]}])
            return {"latest": latest, "from": frm, "to": latest, "span": span, "logs": logs or []}
        except Exception as e:  # noqa: BLE001
            last_err = str(e)[:120]
    return {"latest": latest, "from": None, "to": latest, "span": 0, "logs": [], "error": last_err}


def decimals(chain, token, cache):
    k = (chain, token.lower())
    if k in cache:
        return cache[k]
    d = 18
    try:
        r = rpc(chain, "eth_call", [{"to": token, "data": DEC}, "latest"])
        if r and r != "0x":
            v = int(r, 16)
            if 0 < v <= 36:
                d = v
    except Exception:  # noqa: BLE001
        d = 18
    cache[k] = d
    return d


def fetch_prices(chain, tokens):
    tokens = [t for t in tokens if t]
    if not tokens:
        return {}
    ck = CHAINKEY.get(chain, chain)
    ids = ",".join(f"{ck}:{t.lower()}" for t in sorted(set(tokens)))
    try:
        j = requests.get("https://coins.llama.fi/prices/current/" + ids, timeout=20).json()
        out = {}
        for k, v in (j.get("coins") or {}).items():
            p = v.get("price")
            if p:
                out[k.split(":")[-1].lower()] = p
        return out
    except Exception:  # noqa: BLE001
        return {}


def step(state):
    dec_cache = state.setdefault("dec", {})
    hist = state.setdefault("hist", [])
    errors = 0
    error_detail = []
    scanned = {}
    new_records = []
    receipts_taken = 0

    for chain in CHAINS:
        try:
            res = scan_chain(chain)
        except Exception as e:  # noqa: BLE001
            errors += 1
            error_detail.append(f"{chain}:{str(e)[:100]}")
            continue
        scanned[chain] = {"from": res.get("from"), "to": res.get("to"),
                          "span": res["span"], "logs": len(res["logs"])}
        if "error" in res:
            errors += 1
            error_detail.append(f"{chain}:logs:{res['error']}")
            continue

        evs = []
        for lg in res["logs"][:MAX_EVENTS_PER_CHAIN]:
            p = parse_liq(lg)
            if p and p.get("liquidator"):
                p["tx"] = lg.get("transactionHash")
                evs.append(p)
        if not evs:
            continue

        toks = set()
        for e in evs:
            toks.add(e["collateral"])
            toks.add(e["debt"])
        pr = fetch_prices(chain, list(toks))
        weth_addr = WETH.get(chain, "")
        weth_price = fetch_prices(chain, [weth_addr]).get(weth_addr.lower()) if weth_addr else None
        gas_price_wei = None

        for e in evs:
            if receipts_taken >= MAX_RECEIPTS_TOTAL:
                break
            try:
                pc = pr.get(e["collateral"].lower())
                pd = pr.get(e["debt"].lower())
                if pc is None or pd is None:
                    continue
                dec_c = decimals(chain, e["collateral"], dec_cache)
                dec_d = decimals(chain, e["debt"], dec_cache)
                gross = (e["coll_amt"] / 10 ** dec_c) * pc - (e["debt_amt"] / 10 ** dec_d) * pd
                receipts_taken += 1
                receipt = rpc(chain, "eth_getTransactionReceipt", [e["tx"]]) or {}
                if gas_price_wei is None:
                    gas_price_wei = to_int(rpc(chain, "eth_gasPrice", []))
                gu = to_int(receipt.get("gasUsed"))
                gp = to_int(receipt.get("effectiveGasPrice") or hex(gas_price_wei))
                gas_usd = (gu * gp) / 1e18 * (weth_price or 0.0)
                net = gross - gas_usd
                new_records.append({"ts": time.time(), "chain": chain,
                                    "liquidator": e["liquidator"], "user": e["user"],
                                    "profit": net, "gas": gas_usd, "tx": e["tx"]})
            except Exception as ex:  # noqa: BLE001
                errors += 1
                error_detail.append(f"{chain}:ev:{str(ex)[:80]}")

    hist.extend(new_records)
    now = time.time()
    hist = [r for r in hist if now - r["ts"] <= 86400]
    dedup = {}
    for r in hist:
        dedup[(r["chain"], r["tx"])] = r
    hist = list(dedup.values())
    state["hist"] = hist

    by = {}
    users = {}
    for r in hist:
        k = (r["chain"], r["liquidator"])
        a = by.setdefault(k, {"count": 0, "profit": 0.0, "gas": [], "tx": []})
        a["count"] += 1
        a["profit"] += r["profit"]
        a["gas"].append(r["gas"])
        if len(a["tx"]) < 3:
            a["tx"].append(r["tx"])
        users.setdefault((r["chain"], r["user"]), set()).add(r["liquidator"])

    multi = {k for k, v in users.items() if len(v) > 1}
    liq_has_multi = {}
    for r in hist:
        liq_has_multi[(r["chain"], r["liquidator"])] = \
            liq_has_multi.get((r["chain"], r["liquidator"]), False) or \
            ((r["chain"], r["user"]) in multi)

    earners = []
    for (chain, liq), a in by.items():
        gas_avg = round(sum(a["gas"]) / len(a["gas"]), 6) if a["gas"] else 0.0
        earners.append({
            "chain": chain,
            "address": liq,
            "contract": "LiquidationCall pool (Aave V3 互換, 住所はログから)",
            "method": "清算(liquidationCall)を繰り返す liquidator",
            "count_24h": a["count"],
            "est_profit_usd_24h": round(a["profit"], 6),
            "gas_usd_avg": gas_avg,
            "speed_race": "yes" if liq_has_multi.get((chain, liq)) else "unknown",
            "evidence_tx": a["tx"],
        })
    earners.sort(key=lambda x: -x["est_profit_usd_24h"])
    earners = earners[:10]

    opps = len(new_records)
    pos = sum(1 for r in new_records if r["profit"] > 0)
    est = sum(r["profit"] for r in new_records if r["profit"] > 0)
    return {
        "errors": errors,
        "opportunities": opps,
        "est_net_usd": round(est, 6),
        "positive": pos,
        "earners": earners,
        "scanned": scanned,
        "error_detail": error_detail[:12],
        "sec_receipts": receipts_taken,
        "note": ("ZeroLend 系の清算者 scout。LiquidationCall を topic0 のみ・住所不問で読み、"
                 "liquidator ごとに 担保額×価格−債務額×価格−実測ガス を 24h 履歴で集計。"
                 "価格は coins.llama.fi（取れない資産の清算は数えない）。getLogs は 500→10 ブロックへ"
                 "段階的に縮める。同じ借り手を 2 人以上が清算していれば speed_race=yes、それ以外 unknown。"
                 "割り込み（サンドイッチ/フロントラン）はしない。"),
    }

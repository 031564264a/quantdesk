"""ds_scout_liq_minor_l2: minor L2 の清算イベント（LiquidationCall / LiquidateBorrow）を読み、
繰り返し稼いでいる清算人を見つける scout。自己完結。
判定役の修正指示5：価格・小数桁・実測ガスが欠けたら純益をデータなしにし、評価不能として分離。
チェーン別に取得件数・評価済み件数・errors・実測純益（修正前後）を残す。"""
import time
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545/research"
CALLER = "ds_scout_liq_minor_l2"
CHAINS = ["mantle", "mode", "linea", "scroll", "blast", "metis", "zksync"]
WIN = 1500
MAXREC = 10

NATIVE_WRAP = {
    "mantle": "0x78c1b0c915c4faa5fffa6cabf0219da63d7f4cb8",
    "mode": "0x4200000000000000000000000000000000000006",
    "linea": "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f",
    "scroll": "0x5300000000000000000000000000000000000004",
    "blast": "0x4300000000000000000000000000000000000004",
    "metis": "0x75cb093e4d61d2a2e65d8e0bbb01de8d89b53481",
    "zksync": "0x5aea5775959fbc2557cc8789bc1bf90a239d9a91",
}


def _topic(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


TOPICS = {
    "aave": _topic("LiquidationCall(address,address,address,uint256,uint256,address,bool)"),
    "compound": _topic("LiquidateBorrow(address,address,uint256,address,uint256)"),
}
TRANSFER = _topic("Transfer(address,address,uint256)")


def _hexint(h):
    if isinstance(h, int):
        return h
    if not h or h == "0x":
        return 0
    return int(h, 16)


def rpc(chain, method, params):
    r = requests.post(f"{RELAY}/{chain}", headers={"X-QD-Caller": CALLER},
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=25)
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:120])
    return j.get("result")


def prices(chain, tokens):
    toks = sorted({t.lower() for t in tokens if t})
    if not toks:
        return {}
    keys = ",".join(f"{chain}:{t}" for t in toks)
    try:
        j = requests.get(f"https://coins.llama.fi/prices/current/{keys}", timeout=20).json()
    except Exception:
        return {}
    out = {}
    for k, v in (j.get("coins") or {}).items():
        try:
            if v.get("confidence", 0) >= 0.9:
                out[k.split(":", 1)[1].lower()] = (float(v["price"]), int(v["decimals"]))
        except Exception:
            continue
    return out


def step(state):
    t0 = time.time()
    errors = 0
    per_chain = {}
    acc = {}

    for chain in CHAINS:
        if time.time() - t0 > 50:
            break
        pc = {"logs": 0, "txs": 0, "evaluated": 0, "unevaluable": 0,
              "no_price": 0, "no_gas": 0, "errors": 0,
              "net_before_usd": 0.0, "net_after_usd": 0.0}
        try:
            head = _hexint(rpc(chain, "eth_blockNumber", []))
        except Exception:
            pc["errors"] += 1; errors += 1; per_chain[chain] = pc; continue
        frm = max(0, head - WIN)
        seen = {}
        for tp in TOPICS.values():
            try:
                logs = rpc(chain, "eth_getLogs",
                           [{"fromBlock": hex(frm), "toBlock": hex(head), "topics": [tp]}])
                pc["logs"] += len(logs)
                for lg in logs:
                    seen.setdefault(lg["transactionHash"], []).append(lg)
            except Exception:
                pc["errors"] += 1; errors += 1
        txs = list(seen.keys())[:MAXREC]
        pc["txs"] = len(txs)
        for tx in txs:
            if time.time() - t0 > 55:
                break
            try:
                rc = rpc(chain, "eth_getTransactionReceipt", [tx])
            except Exception:
                pc["errors"] += 1; errors += 1; pc["unevaluable"] += 1; continue
            if not rc or rc.get("status") != "0x1":
                continue
            who = (rc.get("from") or "").lower()
            callto = (rc.get("to") or "").lower()
            moves = []
            tokens = set()
            for lg in rc.get("logs", []):
                tp = lg.get("topics", [])
                if not tp or tp[0].lower() != TRANSFER or len(tp) < 3:
                    continue
                try:
                    amt = _hexint(lg.get("data"))
                except Exception:
                    continue
                if amt <= 0:
                    continue
                f_ = ("0x" + tp[1][-40:]).lower()
                t_ = ("0x" + tp[2][-40:]).lower()
                if who in (f_, t_):
                    tok = (lg.get("address") or "").lower()
                    moves.append((tok, f_, t_, amt))
                    tokens.add(tok)
            if not moves:
                pc["unevaluable"] += 1; continue
            gas_usd = None
            nw = NATIVE_WRAP.get(chain)
            if nw:
                try:
                    gu = _hexint(rc["gasUsed"]); gp = _hexint(rc["effectiveGasPrice"])
                    prn = prices(chain, [nw])
                    if nw.lower() in prn:
                        gas_usd = (gu * gp / 1e18) * prn[nw.lower()][0]
                except Exception:
                    gas_usd = None
            pr = prices(chain, list(tokens))
            gross_len = 0.0; gross_strict = 0.0; strict_ok = True
            for tok, f_, t_, amt in moves:
                p = pr.get(tok)
                v = None if not p else (amt / (10 ** p[1])) * p[0]
                if t_ == who:
                    if v is None:
                        strict_ok = False
                    else:
                        gross_len += v; gross_strict += v
                elif f_ == who:
                    if v is None:
                        strict_ok = False
                    else:
                        gross_len -= v; gross_strict -= v
            net_before = gross_len - (gas_usd if gas_usd is not None else 0.0)
            pc["net_before_usd"] += net_before
            if gas_usd is None:
                pc["no_gas"] += 1; pc["unevaluable"] += 1; continue
            if not strict_ok:
                pc["no_price"] += 1; pc["unevaluable"] += 1; continue
            net_after = gross_strict - gas_usd
            pc["evaluated"] += 1
            pc["net_after_usd"] += net_after
            e = acc.setdefault((chain, who), {"chain": chain, "address": who, "contract": callto,
                                              "count": 0, "net": 0.0, "gas": 0.0, "txs": []})
            e["count"] += 1; e["net"] += net_after; e["gas"] += gas_usd
            if tx not in e["txs"]:
                e["txs"].append(tx)
        per_chain[chain] = pc

    elist = []
    for (chain, addr), e in acc.items():
        elist.append({
            "chain": chain, "address": addr, "contract": e["contract"],
            "method": "清算(LiquidationCall/LiquidateBorrow)を繰り返す清算人。利益＝清算人宛 ERC20 純増（llama 実価格・小数桁）−実測ガス。価格/ガス欠損は評価不能に分離。",
            "count_24h": e["count"],
            "est_profit_usd_24h": round(e["net"], 4),
            "gas_usd_avg": round(e["gas"] / max(1, e["count"]), 6),
            "speed_race": "unknown",
            "evidence_tx": e["txs"][:3],
        })
    elist.sort(key=lambda x: -x["est_profit_usd_24h"])
    for c in per_chain.values():
        c["net_before_usd"] = round(c["net_before_usd"], 4)
        c["net_after_usd"] = round(c["net_after_usd"], 4)

    total_eval = sum(c["evaluated"] for c in per_chain.values())
    total_un = sum(c["unevaluable"] for c in per_chain.values())
    return {
        "opportunities": total_eval,
        "est_net_usd": round(sum(c["net_after_usd"] for c in per_chain.values()), 4),
        "positive": sum(1 for c in per_chain.values() if c["net_after_usd"] > 0),
        "errors": errors,
        "evaluated": total_eval,
        "unevaluable": total_un,
        "per_chain": per_chain,
        "earners": elist[:10],
        "rule": "評価済み＝価格・小数桁・実測ガスがそろった自然発生の清算のみ。net_before は欠損を0埋めした旧来の見積もり（比較用）、net_after は strict。",
        "sec": round(time.time() - t0, 2),
    }

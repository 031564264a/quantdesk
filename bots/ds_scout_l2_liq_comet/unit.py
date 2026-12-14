"""ds_scout_l2_liq_comet（scout）: Compound III（Comet）の清算（absorb）で稼いでいる主体を research レーンで探す。

読み方: absorber が base 資産で借り手の債務（AbsorbDebt.basePaidOut）を肩代わりし、担保（AbsorbCollateral）を受け取る。
利益 = 受け取った担保×実価格（coins.llama.fi）− base 支払×実価格 − 実測ガス（gasUsed×effectiveGasPrice×ETH 価格）。
同じブロックに複数の absorber がいれば speed_race=yes。価格の取れないトークンが 1 つでもある tx は数えない（利益は下限）。
20,000 ドル超/1tx は会計ノイズとして捨てる。ファイルは書かない（runner が渡す state にだけ保存）。自己完結。
"""
import re
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True

RELAY = "http://127.0.0.1:8545"
LANE = "research"
CALLER = "ds_scout_l2_liq_comet"
MAX_REQ = 45
SUSPECT_USD = 20000.0
PRICE_URL = "https://coins.llama.fi/prices/current/"
CHAINS = {
    "base": {"lookback": 1800, "chunk": 300},
    "optimism": {"lookback": 1800, "chunk": 300},
    "arbitrum": {"lookback": 14400, "chunk": 1200},
    "polygon": {"lookback": 1800, "chunk": 300},
}
NOTE = ("Compound III(Comet) の清算は absorb: absorber が base 資産で借り手の債務を肩代わりし担保を受け取る。"
        "利益=担保(AbsorbCollateral)×実価格 − base 支払(AbsorbDebt)×実価格 − 実測ガス。"
        "価格の取れないトークンを含む tx は数えない(下限)。20,000 ドル超/1tx は捨てる。"
        "count_24h/est_profit_usd_24h は state.hist の 24h 実測(初回は 24h 未満=下限)。"
        "ガスは ETH 価格で換算(polygon は実際より高め=利益は下限)。割り込みはしない。")


def _kh(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


T_DEBT = _kh("AbsorbDebt(address,address,uint256,uint256)")
T_COLL = _kh("AbsorbCollateral(address,address,address,uint256,uint256)")
SEL_BASE = _kh("baseToken()")[:10]


def _word(data, i):
    s = data[2:] if isinstance(data, str) and data.startswith("0x") else ""
    w = s[i * 64:(i + 1) * 64]
    if len(w) < 64:
        return 0
    return int(w, 16)


def _addr(topic):
    return "0x" + (topic or "")[-40:].lower()


class Rl(object):
    def __init__(self):
        self.n = 0

    def rpc(self, chain, method, params):
        self.n += 1
        j = requests.post(
            "%s/%s/%s" % (RELAY, LANE, chain),
            json={"jsonrpc": "2.0", "id": self.n, "method": method, "params": params},
            headers={"X-QD-Caller": CALLER},
            timeout=20,
        ).json()
        if not isinstance(j, dict):
            raise RuntimeError("bad relay reply")
        if "error" in j:
            raise RuntimeError(str(j["error"]))
        return j.get("result")


def scan(chain, cfg, rl, errors):
    info = {"blocks": 0, "logs": 0, "truncated": False}
    try:
        head = int(rl.rpc(chain, "eth_blockNumber", []), 16)
    except Exception as e:  # noqa: BLE001
        info["error"] = str(e)[:160]
        errors.append("%s:head:%s" % (chain, str(e)[:140]))
        return [], info
    chunk = max(5, int(cfg.get("chunk") or 300))
    cur = max(0, head - int(cfg.get("lookback") or 1800))
    out = []
    tries = 0
    while cur <= head:
        if rl.n >= MAX_REQ:
            info["truncated"] = True
            break
        to = min(head, cur + chunk - 1)
        try:
            got = rl.rpc(chain, "eth_getLogs", [{
                "fromBlock": hex(cur),
                "toBlock": hex(to),
                "topics": [[T_DEBT, T_COLL]],
            }]) or []
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            errors.append("%s:logs:%s" % (chain, msg[:140]))
            tries += 1
            m = re.search(r"(\d+)\s*-\s*(\d+)\s*blocks", msg)
            if m:
                chunk = max(5, int(m.group(2)) - int(m.group(1)) + 1)
            elif "10000" in msg or "10K" in msg:
                chunk = 5000
            else:
                chunk = max(5, chunk // 4)
            cfg["chunk"] = chunk
            if tries > 12:
                info["error"] = msg[:160]
                break
            continue
        out.extend(got)
        info["blocks"] += to - cur + 1
        cur = to + 1
    cfg["chunk"] = chunk
    info["logs"] = len(out)
    return out, info


def prices_for(keys):
    out = {}
    ks = list(dict.fromkeys(list(keys) + ["coingecko:ethereum"]))
    try:
        j = requests.get(PRICE_URL + ",".join(ks), timeout=20).json()
        for k, v in (j.get("coins") or {}).items():
            if isinstance(v, dict) and v.get("price"):
                out[str(k).lower()] = v
    except Exception:  # noqa: BLE001
        pass
    return out


def receipt_gas(chain, rl, tx, eth_usd, errors):
    try:
        rc = rl.rpc(chain, "eth_getTransactionReceipt", [tx])
        if not rc:
            return 0.0
        gu = int(rc.get("gasUsed") or "0x0", 16)
        gp = rc.get("effectiveGasPrice") or rc.get("gasPrice") or "0x0"
        return int(gu) * int(gp, 16) / 1e18 * float(eth_usd)
    except Exception as e:  # noqa: BLE001
        errors.append("%s:receipt:%s" % (chain, str(e)[:140]))
        return 0.0


def step(state):
    started = time.time()
    rl = Rl()
    errors = []

    cfgs = state.get("chains")
    if not isinstance(cfgs, dict):
        cfgs = {}
    for c, v in CHAINS.items():
        old = cfgs.get(c) if isinstance(cfgs.get(c), dict) else {}
        cfgs[c] = {"lookback": int(old.get("lookback") or v["lookback"]),
                   "chunk": int(old.get("chunk") or v["chunk"])}
    state["chains"] = cfgs

    logs_by, scanned = {}, {}
    for chain in cfgs:
        lgs, info = scan(chain, cfgs[chain], rl, errors)
        scanned[chain] = info
        if lgs:
            logs_by[chain] = lgs

    comets, assets = set(), set()
    for chain, lgs in logs_by.items():
        for lg in lgs:
            tp = (lg.get("topics") or [""])[0]
            if tp == T_DEBT:
                comets.add((chain, (lg.get("address") or "").lower()))
            elif tp == T_COLL:
                assets.add((chain, _addr((lg.get("topics") or ["", "", "", ""])[3])))

    cache = state.get("comets")
    if not isinstance(cache, dict):
        cache = {}
    for chain, comet in sorted(comets):
        key = "%s:%s" % (chain, comet)
        if not comet or key in cache:
            continue
        if rl.n >= MAX_REQ + 12:
            break
        try:
            res = rl.rpc(chain, "eth_call", [{"to": comet, "data": SEL_BASE}, "latest"])
            cache[key] = _addr(res).lower() if isinstance(res, str) and len(res) >= 42 else ""
        except Exception as e:  # noqa: BLE001
            errors.append("%s:baseToken:%s" % (chain, str(e)[:140]))
    state["comets"] = cache

    keys = ["%s:%s" % (c, a) for c, a in assets]
    for chain, comet in comets:
        bt = (cache.get("%s:%s" % (chain, comet)) or "").lower()
        if bt:
            keys.append("%s:%s" % (chain, bt))
    px = prices_for(keys)
    eth_usd = float((px.get("coingecko:ethereum") or {}).get("price") or 0)

    gas_cache = state.get("gas")
    if not isinstance(gas_cache, dict):
        gas_cache = {}

    ops, fresh = [], []
    now = int(time.time())

    for chain, lgs in logs_by.items():
        blocks = {}
        for lg in lgs:
            if (lg.get("topics") or [""])[0] != T_DEBT:
                continue
            try:
                b = int(lg.get("blockNumber") or "0x0", 16)
            except Exception:  # noqa: BLE001
                continue
            blocks.setdefault(b, set()).add(_addr((lg.get("topics") or ["", "", ""])[1]))

        txmap = {}
        for lg in lgs:
            tx = (lg.get("transactionHash") or "").lower()
            if tx:
                txmap.setdefault(tx, []).append(lg)

        for tx, group in txmap.items():
            debt, coll, comet, block = {}, {}, "", 0
            for lg in group:
                tp = (lg.get("topics") or [""])[0]
                try:
                    block = int(lg.get("blockNumber") or "0x0", 16) or block
                except Exception:  # noqa: BLE001
                    pass
                if tp == T_DEBT:
                    a = _addr((lg.get("topics") or ["", "", ""])[1])
                    comet = (lg.get("address") or "").lower()
                    debt[a] = debt.get(a, 0) + _word(lg.get("data"), 0)
                elif tp == T_COLL:
                    a = _addr((lg.get("topics") or ["", "", ""])[1])
                    asset = _addr((lg.get("topics") or ["", "", "", ""])[3])
                    coll[(a, asset)] = coll.get((a, asset), 0) + _word(lg.get("data"), 0)
            if not debt or not comet:
                continue
            gk = "%s:%s" % (chain, tx)
            if gk in gas_cache:
                gas_usd = float(gas_cache[gk])
            else:
                gas_usd = receipt_gas(chain, rl, tx, eth_usd, errors)
                gas_cache[gk] = round(gas_usd, 6)
            share = gas_usd / max(1, len(debt))
            for a, paid_raw in debt.items():
                if paid_raw <= 0:
                    continue
                bt = (cache.get("%s:%s" % (chain, comet)) or "").lower()
                pb = px.get("%s:%s" % (chain, bt)) if bt else None
                if not pb:
                    continue
                gain, ok = 0.0, True
                for (who, asset), amt in coll.items():
                    if who != a:
                        continue
                    p = px.get("%s:%s" % (chain, asset))
                    if not p:
                        ok = False
                        break
                    gain += amt / 10 ** int(p.get("decimals") or 18) * float(p["price"])
                if not ok:
                    continue
                cost = float(paid_raw) / 10 ** int(pb.get("decimals") or 18) * float(pb["price"])
                profit = gain - cost - share
                if profit != profit or profit > SUSPECT_USD:
                    continue
                race = "yes" if len(blocks.get(block) or ()) > 1 else "unknown"
                ops.append({"chain": chain, "address": a, "contract": comet, "block": block,
                            "tx": tx, "profit": profit, "gas": share, "race": race})
                fresh.append({"ts": now, "k": "%s:%s" % (chain, a),
                              "p": round(profit, 6), "g": round(share, 6), "tx": tx})

    if len(gas_cache) > 4000:
        for k in list(gas_cache)[:1000]:
            gas_cache.pop(k, None)
    state["gas"] = gas_cache

    hist = state.get("hist")
    if not isinstance(hist, list):
        hist = []
    hist.extend(fresh)
    hist = [h for h in hist if isinstance(h, dict) and now - int(h.get("ts") or 0) <= 86400]
    if len(hist) > 3000:
        hist = hist[-3000:]
    state["hist"] = hist

    agg = {}
    for h in hist:
        k = str(h.get("k") or "")
        if not k:
            continue
        e = agg.setdefault(k, {"n": 0, "p": 0.0, "g": 0.0, "tx": []})
        e["n"] += 1
        e["p"] += float(h.get("p") or 0)
        e["g"] += float(h.get("g") or 0)
        t = str(h.get("tx") or "")
        if t and len(e["tx"]) < 3 and t not in e["tx"]:
            e["tx"].append(t)

    latest = {"%s:%s" % (o["chain"], o["address"]): o for o in ops}
    earners = []
    for k, e in agg.items():
        chain, _, addr = k.partition(":")
        o = latest.get(k) or {}
        earners.append({
            "chain": chain,
            "address": addr,
            "contract": o.get("contract") or "",
            "method": ("Compound III(Comet) の absorb で清算。absorber が base 資産で債務(AbsorbDebt)を肩代わりし"
                       "担保(AbsorbCollateral)を受け取る。利益＝担保×実価格−base 支払×実価格−実測ガス"),
            "count_24h": e["n"],
            "est_profit_usd_24h": round(e["p"], 6),
            "gas_usd_avg": round(e["g"] / max(1, e["n"]), 8),
            "speed_race": o.get("race") or "unknown",
            "evidence_tx": e["tx"][:3],
        })
    earners.sort(key=lambda x: -float(x["est_profit_usd_24h"]))
    earners = earners[:10]

    return {
        "earners": earners,
        "scanned": scanned,
        "absorbs_this_run": len(ops),
        "requests": rl.n,
        "eth_usd": eth_usd,
        "errors": len(errors),
        "error_detail": errors[:8],
        "sec": round(time.time() - started, 2),
        "opportunities": len(ops),
        "est_net_usd": round(sum(o["profit"] for o in ops), 6),
        "positive": sum(1 for o in ops if o["profit"] > 0),
        "note": NOTE,
    }

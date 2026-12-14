"""ds_scout_liq_priority_chains：優先チェーンの清算ログから「繰り返し稼いでいる清算人」を拾う scout。

中継の research レーンで Aave 互換プールの LiquidationCall（topic0 だけで住所は絞らない）を読み、
担保・債務の実額 × Coins.llama.fi の実価格 − 実測ガス（gasUsed × effectiveGasPrice × ネイティブ価格）で
1 件ごとの純益を出し、同じ清算人の繰り返しを earners にまとめる。署名・送金はしない。自己完結。
"""
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_liq_priority_chains"
HEAD = {"X-QD-Caller": CALLER}

PREFER = ["hyperevm", "hyperliquid", "katana", "worldchain", "flare", "robinhood",
          "plasma", "ink", "unichain", "soneium"]
FALLBACK = ["gnosis", "metis", "mantle", "linea", "scroll", "optimism", "polygon", "arbitrum", "base"]
CHUNK = {"bsc": 25, "avalanche": 100, "arbitrum": 200}
MAX_CHUNKS = 4
MAX_EVENTS = 60

NATIVE = {
    "ethereum": "coingecko:ethereum",
    "arbitrum": "coingecko:ethereum",
    "base": "coingecko:ethereum",
    "optimism": "coingecko:ethereum",
    "unichain": "coingecko:ethereum",
    "soneium": "coingecko:ethereum",
    "ink": "coingecko:ethereum",
    "scroll": "coingecko:ethereum",
    "linea": "coingecko:ethereum",
    "plasma": "coingecko:ethereum",
    "zksync": "coingecko:ethereum",
    "polygon": "coingecko:polygon-ecosystem-token",
    "gnosis": "coingecko:xdai",
    "metis": "coingecko:metis-token",
    "mantle": "coingecko:mantle",
    "celo": "coingecko:celo",
    "bsc": "coingecko:binancecoin",
    "avalanche": "coingecko:avalanche-2",
}

NOTE = ("優先チェーン（中継の / に hyperevm・katana・worldchain・flare・robinhood・plasma・ink・unichain・soneium が"
        "あればそれ、無ければ gnosis/metis/mantle など）で、Aave 互換プールの LiquidationCall（topic0 のみ、住所は絞らない）を"
        "research レーンで読み、担保実額×Coins.llama.fi 価格 − 債務実額×同価格 − 実測ガス"
        "（gasUsed×effectiveGasPrice×ネイティブ価格）で 1 件の純益を出す。同じ清算人の 24h 合計を earners に返す"
        "（count_24h/est_profit_usd_24h は state.hist の実測、重複は tx で除く）。価格が取れない資産の清算は数えない。"
        "売却の滑り・aToken 受け取りの評価差は引いていないので利益は上振れ側。同じ user を 2 人以上が清算していれば"
        "speed_race=yes、それ以外は unknown（割り込みはしない）。")


def topic0(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


LIQ = topic0("LiquidationCall(address,address,address,uint256,uint256,address,bool)")


def rpc(chain, method, params, timeout=8):
    r = requests.post(f"{RELAY}/research/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=HEAD, timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:140])
    if isinstance(j, dict):
        return j.get("result")
    raise RuntimeError("unexpected relay response")


def norm(s):
    return "".join(ch for ch in str(s).lower() if ch.isalnum())


def pick_chains():
    avail = set()
    try:
        j = requests.get(RELAY + "/", headers=HEAD, timeout=8).json()
        c = j.get("chains") if isinstance(j, dict) else None
        raw = []
        if isinstance(c, dict):
            raw = list(c.keys())
        elif isinstance(c, list):
            for it in c:
                if isinstance(it, str):
                    raw.append(it)
                elif isinstance(it, dict):
                    for k in ("net", "name", "chain"):
                        if isinstance(it.get(k), str):
                            raw.append(it[k])
                            break
        avail = {norm(x) for x in raw if isinstance(x, str)}
    except Exception:  # noqa: BLE001
        avail = set()
    if not avail:
        return ["ethereum"], []
    out = [c for c in PREFER if norm(c) in avail][:3]
    if not out:
        out = [c for c in FALLBACK if norm(c) in avail][:2]
    if not out:
        out = ["ethereum"] if "ethereum" in avail else [sorted(avail)[0]]
    return out, sorted(avail)


def parse_liq(log, chain):
    try:
        topics = log.get("topics") or []
        if len(topics) < 4:
            return None
        data = (log.get("data") or "0x")[2:]
        words = [data[i:i + 64] for i in range(0, len(data) - 63, 64)]
        if len(words) < 3:
            return None
        return {
            "chain": chain,
            "pool": (log.get("address") or "").lower(),
            "collateral": ("0x" + topics[1][-40:]).lower(),
            "debt": ("0x" + topics[2][-40:]).lower(),
            "user": ("0x" + topics[3][-40:]).lower(),
            "debt_amt": int(words[0], 16),
            "coll_amt": int(words[1], 16),
            "liquidator": ("0x" + words[2][-40:]).lower(),
            "tx": (log.get("transactionHash") or "").lower(),
            "block": int(log.get("blockNumber") or "0x0", 16),
        }
    except Exception:  # noqa: BLE001
        return None


def llama(ids):
    if not ids:
        return {}
    try:
        j = requests.get("https://coins.llama.fi/prices/current/" + ",".join(ids), timeout=12).json()
        return j.get("coins") or {}
    except Exception:  # noqa: BLE001
        return {}


def step(state):
    t0 = time.time()
    errors = 0
    chains, avail = pick_chains()
    events = []
    scanned = {}
    for chain in chains:
        if time.time() - t0 > 40:
            break
        try:
            latest = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        chunk = CHUNK.get(chain, 300)
        frm = max(1, latest - chunk * MAX_CHUNKS + 1)
        blocks = 0
        nlogs = 0
        tries = 0
        while frm <= latest and tries < 8 and time.time() - t0 < 45:
            to = min(frm + chunk - 1, latest)
            try:
                logs = rpc(chain, "eth_getLogs",
                           [{"fromBlock": hex(frm), "toBlock": hex(to), "topics": [LIQ]}], timeout=12)
            except Exception:  # noqa: BLE001
                errors += 1
                tries += 1
                if chunk > 30:
                    chunk = max(25, chunk // 2)
                else:
                    frm = to + 1
                continue
            logs = logs or []
            nlogs += len(logs)
            blocks += to - frm + 1
            for lg in logs:
                ev = parse_liq(lg, chain)
                if ev:
                    events.append(ev)
            frm = to + 1
        scanned[chain] = {"blocks": blocks, "logs": nlogs}
        if len(events) > MAX_EVENTS:
            events = events[-MAX_EVENTS:]

    ids, added = [], set()
    for ev in events:
        for a in (ev["collateral"], ev["debt"]):
            key = ev["chain"] + ":" + a
            if key not in added:
                added.add(key)
                ids.append(key)
    nat = {}
    for c in chains:
        nid = NATIVE.get(c)
        if nid and nid not in added:
            added.add(nid)
            ids.append(nid)
            nat[c] = nid
    px = llama(ids[:70])

    for ev in events:
        pc = px.get(ev["chain"] + ":" + ev["collateral"])
        pd = px.get(ev["chain"] + ":" + ev["debt"])
        if not pc or not pd:
            ev["net"] = None
            continue
        try:
            cv = ev["coll_amt"] / (10 ** int(pc.get("decimals", 18))) * float(pc["price"])
            dv = ev["debt_amt"] / (10 ** int(pd.get("decimals", 18))) * float(pd["price"])
        except Exception:  # noqa: BLE001
            ev["net"] = None
            continue
        ev["profit"] = cv - dv

    gas_by_liq = {}
    for ev in events:
        if ev.get("profit") is None or ev["liquidator"] in gas_by_liq:
            continue
        if len(gas_by_liq) >= 6 or time.time() - t0 > 50:
            break
        tx = ev["tx"]
        if not tx:
            continue
        try:
            rc = rpc(ev["chain"], "eth_getTransactionReceipt", [tx], timeout=10)
            if not rc:
                continue
            gas = int(rc.get("gasUsed") or "0x0", 16) * int(rc.get("effectiveGasPrice") or "0x0", 16)
            nid = nat.get(ev["chain"])
            npx = px.get(nid) if nid else None
            g = gas / 1e18 * float(npx["price"]) if (npx and gas > 0) else 0.0
            gas_by_liq[ev["liquidator"]] = g
        except Exception:  # noqa: BLE001
            errors += 1

    for ev in events:
        if ev.get("profit") is None:
            continue
        g = gas_by_liq.get(ev["liquidator"], 0.0)
        ev["gas"] = g
        ev["net"] = ev["profit"] - g

    now = int(time.time())
    seen = set(state.get("seen") or [])
    hist = state.get("hist") or []
    fresh = []
    for ev in events:
        if ev.get("net") is None:
            continue
        if ev["tx"] in seen:
            continue
        seen.add(ev["tx"])
        fresh.append(ev)
        hist.append([now, ev["chain"], ev["liquidator"], round(ev["net"], 6)])
    hist = [h for h in hist if isinstance(h, list) and len(h) == 4 and now - int(h[0]) <= 86400][-4000:]
    state["hist"] = hist
    state["seen"] = list(seen)[-3000:]

    agg, info, by_user = {}, {}, {}
    for ts, chain, addr, net in hist:
        a = agg.setdefault((chain, addr), {"n": 0, "net": 0.0})
        a["n"] += 1
        a["net"] += net
    for ev in events:
        k = (ev["chain"], ev["liquidator"])
        d = info.setdefault(k, {"pool": ev["pool"], "txs": [], "gas": []})
        if ev["tx"] and ev["tx"] not in d["txs"]:
            d["txs"].append(ev["tx"])
        if ev.get("gas") is not None:
            d["gas"].append(ev["gas"])
        by_user.setdefault((ev["chain"], ev["user"]), set()).add(ev["liquidator"])

    earners = []
    for (chain, addr), a in sorted(agg.items(), key=lambda kv: -kv[1]["net"])[:10]:
        meta = info.get((chain, addr), {})
        gas_l = meta.get("gas") or []
        raced = any(addr in v and len(v) > 1 for v in by_user.values())
        earners.append({
            "chain": chain,
            "address": addr,
            "contract": meta.get("pool") or "",
            "method": ("Aave 互換プールの liquidationCall（LiquidationCall の担保実額×実価格 − "
                       "債務実額×実価格 − 実測ガス）"),
            "count_24h": a["n"],
            "est_profit_usd_24h": round(a["net"], 6),
            "gas_usd_avg": round(sum(gas_l) / len(gas_l), 8) if gas_l else 0.0,
            "speed_race": "yes" if raced else "unknown",
            "evidence_tx": (meta.get("txs") or [])[:3],
        })

    nets = [ev["net"] for ev in fresh]
    return {"errors": errors, "opportunities": len(fresh), "est_net_usd": round(sum(nets), 6),
            "positive": sum(1 for x in nets if x > 0), "earners": earners, "scanned": scanned,
            "chains": chains, "relay_chains": len(avail), "note": NOTE}

"""ds_scout_liq_newchains（scout）: まだ見ていない新しいチェーンで清算を繰り返している主体を探す。

research レーンの中継で公開ログ（Aave v2/v3 の LiquidationCall、Compound v3 の AbsorbDebt）と、
その取引の receipt を読むだけ。送信・署名・鍵・ファイル操作はしない。価格は dexscreener のみ。
利益の推定： debtToCover × 借入トークンの USD 価格 × 清算ボーナス 0.07 ×(1−滑り 0.02) − ガス代(実測)。
"""
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_liq_newchains"

# Aave v2/v3 の LiquidationCall(address,address,address,uint256,uint256,address,bool) の topic0（既存 scout で実測済み）
AAVE_TOPIC = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"
BONUS = 0.07
SLIP = 0.02
WETH_OPSTACK = "0x4200000000000000000000000000000000000006"

CHAINS = ["plasma", "unichain", "ink", "soneium", "worldchain", "robinhood", "flare", "katana"]
ETH_GAS = {"unichain", "ink", "soneium", "worldchain", "robinhood"}
PER_STEP = 4
CHUNK = 90
DEADLINE = 45


def _topic0(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


COMET_TOPIC = _topic0("AbsorbDebt(address,address,uint256,uint256)")


def rpc(chain, method, params, timeout=10):
    try:
        j = requests.post(
            f"{RELAY}/research/{chain}",
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
            headers={"X-QD-Caller": CALLER},
            timeout=timeout,
        ).json()
        if "error" in j:
            return None, str(j["error"])[:140]
        return j.get("result"), None
    except Exception as e:  # noqa: BLE001
        return None, str(e)[:120]


def price_usd(chain, token, state):
    """dexscreener の最新価格。 liquidity が小さい pair は使わない。"""
    cache = state.setdefault("price_cache", {}).setdefault(chain, {})
    key = token.lower()
    hit = cache.get(key)
    if hit and time.time() - hit[1] < 1800:
        return hit[0]
    p = None
    try:
        j = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{token}", timeout=10).json()
        best = None
        for pair in (j.get("pairs") or []):
            if (pair.get("chainId") or "").lower() != chain:
                continue
            try:
                px = float(pair.get("priceUsd"))
                liq = float(((pair.get("liquidity") or {}).get("usd")) or 0)
            except Exception:  # noqa: BLE001
                continue
            if liq < 1000:
                continue
            if best is None or liq > best[1]:
                best = (px, liq)
        if best:
            p = best[0]
    except Exception:  # noqa: BLE001
        p = None
    cache[key] = (p, time.time())
    return p


def token_decimals(chain, token, state):
    cache = state.setdefault("dec_cache", {}).setdefault(chain, {})
    key = token.lower()
    if key in cache:
        return cache[key]
    res, _err = rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
    d = None
    if res and res not in ("0x", "0x0"):
        try:
            v = int(res, 16)
            if 0 < v <= 36:
                d = v
        except Exception:  # noqa: BLE001
            d = None
    cache[key] = d
    return d


def gas_usd(chain, tx, state, budget):
    """receipt の gasUsed × effectiveGasPrice を、ETH ガスのチェーンだけ USD にする。"""
    cache = state.setdefault("gas_cache", {})
    key = tx.lower()
    if key in cache:
        return cache[key]
    if budget[0] <= 0:
        return None
    budget[0] -= 1
    val = None
    rec, _err = rpc(chain, "eth_getTransactionReceipt", [tx])
    if rec:
        try:
            used = int(rec.get("gasUsed") or "0x0", 16)
            gp = rec.get("effectiveGasPrice") or rec.get("gasPrice") or "0x0"
            native = used * int(gp, 16) / 1e18
            if chain in ETH_GAS:
                px = price_usd(chain, WETH_OPSTACK, state)
                if px:
                    val = native * px
        except Exception:  # noqa: BLE001
            val = None
    cache[key] = val
    if len(cache) > 400:
        for k in list(cache.keys())[:100]:
            cache.pop(k, None)
    return val


def _decode(chain, kind, lg):
    topics = [str(t).lower() for t in (lg.get("topics") or [])]
    data = str(lg.get("data") or "0x")[2:]
    words = [data[i:i + 64] for i in range(0, max(0, len(data) - 63), 64)]
    try:
        block = int(lg.get("blockNumber") or "0x0", 16)
    except Exception:  # noqa: BLE001
        block = 0
    rec = {"chain": chain, "kind": kind, "tx": str(lg.get("transactionHash") or "").lower(),
           "block": block, "actor": None, "user": None, "debt_token": None, "debt_raw": None}
    if kind == "aave" and len(topics) >= 4 and len(words) >= 3:
        rec["debt_token"] = "0x" + topics[2][-40:]
        rec["user"] = "0x" + topics[3][-40:]
        rec["actor"] = "0x" + words[2][-40:]
        try:
            rec["debt_raw"] = int(words[0], 16)
        except Exception:  # noqa: BLE001
            rec["debt_raw"] = None
    elif kind == "comet" and len(topics) >= 3:
        rec["actor"] = "0x" + topics[1][-40:]
        rec["user"] = "0x" + topics[2][-40:]
    if not rec["actor"] or rec["actor"] == "0x" + "0" * 40:
        return None
    return rec


def step(state):
    t0 = time.time()
    errors = 0
    logs_errors = {}
    per_chain = {}
    events = []
    budget = [10]
    rr = int(state.get("rr", 0)) % len(CHAINS)
    picked = [CHAINS[(rr + i) % len(CHAINS)] for i in range(PER_STEP)]
    state["rr"] = (rr + PER_STEP) % len(CHAINS)

    for chain in picked:
        if time.time() - t0 > DEADLINE:
            break
        head, err = rpc(chain, "eth_blockNumber", [])
        if head is None:
            errors += 1
            logs_errors[chain] = err
            continue
        try:
            head = int(head, 16)
        except Exception:  # noqa: BLE001
            errors += 1
            logs_errors[chain] = "bad head"
            continue
        cur = state.setdefault("cursor", {}).get(chain)
        if cur is None or cur > head:
            cur = max(0, head - CHUNK)
        if cur is not None and head - cur > CHUNK * 20:
            cur = head - CHUNK  # 遅れすぎたら現在に寄せる
        start = max(0, cur)
        end = min(head, start + CHUNK - 1)
        found = []
        ok = True
        for topic, kind in ((AAVE_TOPIC, "aave"), (COMET_TOPIC, "comet")):
            res, err = rpc(chain, "eth_getLogs",
                           [{"fromBlock": hex(start), "toBlock": hex(end), "topics": [topic]}])
            if res is None:
                end = min(end, start + 24)
                res, err = rpc(chain, "eth_getLogs",
                               [{"fromBlock": hex(start), "toBlock": hex(end), "topics": [topic]}])
                if res is None:
                    errors += 1
                    logs_errors[chain] = err
                    ok = False
                    break
            found.extend((kind, lg) for lg in res)
        if not ok:
            continue
        state.setdefault("cursor", {})[chain] = end + 1
        per_chain[chain] = {"logs": len(found), "from": start, "to": end}
        for kind, lg in found:
            rec = _decode(chain, kind, lg)
            if rec:
                events.append(rec)

    for rec in events:
        rec["est"] = None
        rec["gas_usd"] = None
        if rec["tx"]:
            rec["gas_usd"] = gas_usd(rec["chain"], rec["tx"], state, budget)
        if rec["kind"] == "aave" and rec["debt_token"] and rec["debt_raw"]:
            dec = token_decimals(rec["chain"], rec["debt_token"], state)
            px = price_usd(rec["chain"], rec["debt_token"], state) if dec is not None else None
            if dec is not None and px:
                gross = (rec["debt_raw"] / (10.0 ** dec)) * px * BONUS * (1.0 - SLIP)
                rec["est"] = gross - (rec["gas_usd"] or 0.0)

    groups = {}
    for rec in events:
        groups.setdefault((rec["chain"], rec["block"], rec["user"]), set()).add(rec["actor"])
    for rec in events:
        rec["race"] = "yes" if len(groups.get((rec["chain"], rec["block"], rec["user"]), ())) > 1 else "no"

    now = time.time()
    cut = now - 86400
    agg = state.setdefault("earners", {})
    for rec in events:
        key = f"{rec['chain']}:{rec['actor']}"
        a = agg.setdefault(key, {"chain": rec["chain"], "address": rec["actor"], "kinds": [], "hits": [],
                                 "est": [], "gas": [], "tx": [], "races": []})
        a["hits"].append(now)
        if rec["kind"] not in a["kinds"]:
            a["kinds"].append(rec["kind"])
        if rec["est"] is not None:
            a["est"].append((now, rec["est"]))
        if rec["gas_usd"] is not None:
            a["gas"].append((now, rec["gas_usd"]))
        if rec["tx"]:
            a["tx"] = (a["tx"] + [rec["tx"]])[-5:]
        a["races"].append((now, rec["race"]))

    out = []
    for key in list(agg.keys()):
        a = agg[key]
        a["hits"] = [t for t in a["hits"] if t >= cut]
        a["est"] = [x for x in a["est"] if x[0] >= cut]
        a["gas"] = [x for x in a["gas"] if x[0] >= cut]
        a["races"] = [x for x in a["races"] if x[0] >= cut]
        if not a["hits"]:
            agg.pop(key, None)
            continue
        races = [r for _, r in a["races"]]
        speed = "unknown"
        if races:
            speed = "yes" if "yes" in races else "no"
        if len(a["kinds"]) > 1:
            method = "Aave v2/v3 Pool.liquidationCall と Comet.absorb"
        elif a["kinds"] and a["kinds"][0] == "aave":
            method = "Aave v2/v3 Pool.liquidationCall"
        else:
            method = "Compound v3 Comet.absorb（その後の buyCollateral で利益）"
        out.append({"chain": a["chain"], "address": a["address"], "contract": None,
                    "method": method, "count_24h": len(a["hits"]),
                    "est_profit_usd_24h": round(sum(v for _, v in a["est"]), 3) if a["est"] else None,
                    "gas_usd_avg": round(sum(v for _, v in a["gas"]) / len(a["gas"]), 4) if a["gas"] else None,
                    "speed_race": speed, "evidence_tx": a["tx"][-3:]})
    out.sort(key=lambda e: ((e["est_profit_usd_24h"] or 0), e["count_24h"]), reverse=True)

    est_step = [r["est"] for r in events if r["est"] is not None]
    return {"errors": errors, "opportunities": len(events),
            "est_net_usd": round(sum(est_step), 3), "positive": sum(1 for v in est_step if v > 0),
            "earners": out[:10], "chains": per_chain, "logs_errors": logs_errors,
            "priced": len(est_step), "elapsed_sec": round(time.time() - t0, 2),
            "note": "est は debtToCover×借入トークン価格(dexscreener)×ボーナス0.07×(1−滑り0.02)−ガス代(実測 receipt、ETH ガスのチェーンだけ USD)。価格が取れない・decimals が読めない分は None で数えない。count_24h は state に積んだ直近24hの件数。speed_race=yes は同じ block で同じ user を複数の清算者が争ったことを示す。"}

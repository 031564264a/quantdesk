"""u_liq_missed（runner の単位）：他者が取った清算を全部数え、「取れたはずの金額」と「必要な速さ」を測る。

なぜ（notes/2026-12-14-1230-why-profit-zero.md の A）：
  清算 bot は自分が先に見つけたものしか記録しないので、利益 0 が「機会が無い」のか「遅くて負けている」のかを区別できない。
  この単位は清算のログ（Aave v3 の LiquidationCall、Morpho Blue の Liquidate）をすべて読み、1 件ごとに
    - ボーナス（受け取った担保の価値 − 返済額、清算したブロックの価格）と、清算者が払ったガス代（receipt）
    - 何秒前から清算できる状態だったか（そのブロックの 1 ブロック前・12 秒前・60 秒前・300 秒前の健全性）
  を記録する。60 秒以上前から清算できたものは「数分おきに見て回る bot でも取れた可能性がある」機会。
  逆に 1 ブロック前に健全だったものは、価格更新の直後に同じブロックで取られた「速さ勝負」の機会。
まねる相手：notes/2026-12-13-2045-dune-liquidation-market-map.md（Morpho Base・Aave Polygon・Arbitrum の清算者）。
自己完結。読むだけで、取引は送らない。中継の paper レーンだけを使う。

成績表：
  opportunities / est_net_usd / positive … この回に新しく見つけた「60 秒以上前から取れた・ガス後プラス」の件数と純益（累計される）
  latest.summary_24h … 直近 24 時間のチェーン・プロトコル別の件数、ボーナス・純益の合計、速さの内訳、上位の清算者
"""
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 120
ENABLED = True
RELAY = "http://127.0.0.1:8545/paper/"
LLAMA = "https://coins.llama.fi/prices/current/"
HDR = {"X-QD-Caller": "u_liq_missed"}
STEP_BUDGET_SEC = 50
MAX_EVENTS_PER_SOURCE = 12      # 1 回で詳しく調べる清算の数（残りは件数とボーナスだけ）
OFFSETS_SEC = [0, 12, 60, 300]  # 0 = 1 ブロック前
WINDOW = 86400

# 監視する清算（アドレスは bots/liq_paper_aave/markets.json と bots/liq_paper_morpho_hilif/unit.py で確かめ済みのもの）
SOURCES = [
    {"id": "morpho_base", "chain": "base", "kind": "morpho", "addr": "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb",
     "block_sec": 2.0, "chunk": 2000, "native": "0x4200000000000000000000000000000000000006",
     "aave_pool": "0xA238Dd80C259a72e81d7e4664a9801593F98d1c5"},
    {"id": "aave_base", "chain": "base", "kind": "aave", "addr": "0xA238Dd80C259a72e81d7e4664a9801593F98d1c5",
     "block_sec": 2.0, "chunk": 2000, "native": "0x4200000000000000000000000000000000000006"},
    {"id": "aave_polygon", "chain": "polygon", "kind": "aave", "addr": "0x794a61358D6845594F94dc1DB02A252b5b4814aD",
     "block_sec": 2.0, "chunk": 2000, "native": "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270"},
    {"id": "aave_arbitrum", "chain": "arbitrum", "kind": "aave", "addr": "0x794a61358D6845594F94dc1DB02A252b5b4814aD",
     "block_sec": 0.25, "chunk": 5000, "native": "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1"},
]


def kec(s):
    k = keccak.new(digest_bits=256)
    k.update(s.encode())
    return k.digest()


def sel(sig):
    return kec(sig)[:4]


T_AAVE = "0x" + kec("LiquidationCall(address,address,address,uint256,uint256,address,bool)").hex()
T_MORPHO = "0x" + kec("Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()


def rpc(chain, method, params):
    j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=HDR, timeout=25).json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j["result"]


def call(chain, to, data, block="latest"):
    tag = hex(block) if isinstance(block, int) else block
    ret = rpc(chain, "eth_call", [{"to": to, "data": "0x" + data.hex()}, tag])
    return bytes.fromhex(ret[2:])


def get_logs(chain, addr, topic, frm, to, depth=0):
    try:
        return rpc(chain, "eth_getLogs", [{"address": addr, "topics": [topic], "fromBlock": hex(frm), "toBlock": hex(to)}])
    except RuntimeError as e:
        if to - frm >= 20 and depth < 7 and any(w in str(e).lower() for w in ("range", "limit", "too many", "block", "large")):
            mid = (frm + to) // 2
            return get_logs(chain, addr, topic, frm, mid, depth + 1) + get_logs(chain, addr, topic, mid + 1, to, depth + 1)
        raise


# ---------- 価格・小さな読み出し（state に覚える） ----------
def decimals(chain, token, cache):
    k = f"{chain}:{token.lower()}"
    if k not in cache:
        cache[k] = decode(["uint8"], call(chain, token, sel("decimals()")))[0]
    return cache[k]


def aave_oracle(chain, pool, cache):
    k = f"oracle:{chain}:{pool.lower()}"
    if k not in cache:
        prov = "0x" + call(chain, pool, sel("ADDRESSES_PROVIDER()"))[-20:].hex()
        cache[k] = "0x" + call(chain, prov, sel("getPriceOracle()"))[-20:].hex()
    return cache[k]


def aave_price(chain, oracle, asset, block):
    """Aave の価格（USD、8 桁）。"""
    return decode(["uint256"], call(chain, oracle, sel("getAssetPrice(address)") + encode(["address"], [asset]), block))[0] / 1e8


def llama_usd(chain, token, cache):
    k = f"usd:{chain}:{token.lower()}"
    hit = cache.get(k)
    if hit and time.time() - hit[1] < 3600:
        return hit[0]
    j = requests.get(LLAMA + f"{chain}:{token}", timeout=20).json()
    px = (j.get("coins", {}).get(f"{chain}:{token}") or {}).get("price")
    if px is None:
        j = requests.get(LLAMA + f"{chain}:{token.lower()}", timeout=20).json()
        px = (j.get("coins", {}).get(f"{chain}:{token.lower()}") or {}).get("price")
    cache[k] = (px, time.time())
    return px


def gas_usd(chain, tx, native_usd):
    r = rpc(chain, "eth_getTransactionReceipt", [tx])
    wei = int(r.get("gasUsed", "0x0"), 16) * int(r.get("effectiveGasPrice", "0x0"), 16)
    wei += int(r.get("l1Fee") or "0x0", 16)   # OP Stack（Base）の L1 分
    return wei / 1e18 * native_usd, r.get("from", "").lower()


# ---------- 健全性（何秒前から清算できたか） ----------
def aave_unhealthy(chain, pool, user, block):
    hf = decode(["uint256"] * 6, call(chain, pool, sel("getUserAccountData(address)") + encode(["address"], [user]), block)[:192])[5]
    return hf < 10 ** 18


def morpho_params(chain, morpho, mid, cache):
    k = f"mp:{chain}:{mid}"
    if k not in cache:
        loan, coll, oracle, _irm, lltv = decode(["address", "address", "address", "address", "uint256"],
                                               call(chain, morpho, sel("idToMarketParams(bytes32)") + bytes.fromhex(mid[2:]))[:160])
        cache[k] = [loan, coll, oracle, lltv]
    return cache[k]


def morpho_unhealthy(chain, morpho, mid, user, block, cache):
    _loan, _coll, oracle, lltv = morpho_params(chain, morpho, mid, cache)
    pos = decode(["uint256", "uint128", "uint128"], call(chain, morpho, sel("position(bytes32,address)") +
                                                          bytes.fromhex(mid[2:]) + encode(["address"], [user]), block)[:96])
    mk = decode(["uint128"] * 6, call(chain, morpho, sel("market(bytes32)") + bytes.fromhex(mid[2:]), block)[:192])
    price = decode(["uint256"], call(chain, oracle, sel("price()"), block))[0]
    borrow_shares, collateral = pos[1], pos[2]
    if borrow_shares == 0:
        return False
    tba, tbs = mk[2], mk[3]
    borrowed = (borrow_shares * (tba + 1) + (tbs + 10 ** 6) - 1) // (tbs + 10 ** 6)   # Morpho の toAssetsUp（仮想株込み）
    max_borrow = collateral * price // 10 ** 36 * lltv // 10 ** 18
    return borrowed > max_borrow


def visible_bucket(check, block, block_sec):
    """清算ブロックの何秒前から清算できたか。check(block) が True＝清算できる状態。"""
    last = None
    for s in OFFSETS_SEC:
        b = block - max(1, int(round(s / block_sec)))
        try:
            if not check(b):
                break
        except Exception:  # noqa: BLE001  古いブロックの状態を返さないノード（archive でない）
            return (f">={last}s" if last is not None else "unknown"), last
        last = s
    if last is None:
        return "same_block", None          # 1 ブロック前は健全 → 価格更新の直後に同じブロックで取られた
    if last == OFFSETS_SEC[-1]:
        return f">{last}s", last
    return f"{last}s+", last


# ---------- 1 件の清算を読む ----------
def read_aave(src, lg, cache):
    chain, pool = src["chain"], src["addr"]
    t = lg["topics"]
    coll, debt, user = "0x" + t[1][-40:], "0x" + t[2][-40:], "0x" + t[3][-40:]
    debt_amt, coll_amt, liquidator, _ = decode(["uint256", "uint256", "address", "bool"], bytes.fromhex(lg["data"][2:])[:128])
    b = int(lg["blockNumber"], 16)
    orc = aave_oracle(chain, pool, cache)
    coll_usd = coll_amt / 10 ** decimals(chain, coll, cache) * aave_price(chain, orc, coll, b)
    debt_usd = debt_amt / 10 ** decimals(chain, debt, cache) * aave_price(chain, orc, debt, b)
    native = aave_price(chain, orc, src["native"], b)
    return {"user": user.lower(), "liquidator": liquidator.lower(), "bonus_usd": coll_usd - debt_usd,
            "debt_usd": debt_usd, "native_usd": native, "bad_debt": False,
            "check": lambda blk: aave_unhealthy(chain, pool, user, blk)}


def read_morpho(src, lg, cache):
    chain, morpho = src["chain"], src["addr"]
    t = lg["topics"]
    mid, caller, borrower = t[1].lower(), "0x" + t[2][-40:], "0x" + t[3][-40:]
    repaid, _, seized, bad, _ = decode(["uint256"] * 5, bytes.fromhex(lg["data"][2:])[:160])
    b = int(lg["blockNumber"], 16)
    loan, _coll, oracle, _lltv = morpho_params(chain, morpho, mid, cache)
    price = decode(["uint256"], call(chain, oracle, sel("price()"), b))[0]
    bonus_raw = seized * price // 10 ** 36 - repaid
    loan_usd = llama_usd(chain, loan, cache) or 0.0
    ldec = decimals(chain, loan, cache)
    orc = aave_oracle(chain, src["aave_pool"], cache)
    native = aave_price(chain, orc, src["native"], b)
    return {"user": borrower.lower(), "liquidator": caller.lower(), "bonus_usd": bonus_raw / 10 ** ldec * loan_usd,
            "debt_usd": repaid / 10 ** ldec * loan_usd, "native_usd": native, "bad_debt": bad > 0, "priced": loan_usd > 0,
            "check": lambda blk: morpho_unhealthy(chain, morpho, mid, borrower, blk, cache)}


# ---------- まとめ ----------
def summarize(events, now):
    out = {}
    for e in events:
        if now - e["t"] > WINDOW:
            continue
        s = out.setdefault(e["src"], {"count": 0, "bonus_usd": 0.0, "net_usd": 0.0, "net_pos_usd": 0.0, "bad_debt": 0,
                                      "speed": {}, "slow_catchable": 0, "slow_catchable_net_usd": 0.0,
                                      "liquidators": {}, "max_net_usd": 0.0, "detailed": 0})
        s["count"] += 1
        s["bad_debt"] += 1 if e.get("bad_debt") else 0
        if e.get("bonus_usd") is not None:
            s["bonus_usd"] += e["bonus_usd"]
        if e.get("net_usd") is not None:
            s["detailed"] += 1
            s["net_usd"] += e["net_usd"]
            s["net_pos_usd"] += max(0.0, e["net_usd"])
            s["max_net_usd"] = max(s["max_net_usd"], e["net_usd"])
        s["speed"][e.get("bucket", "not_checked")] = s["speed"].get(e.get("bucket", "not_checked"), 0) + 1
        if e.get("slow"):
            s["slow_catchable"] += 1
            s["slow_catchable_net_usd"] += e.get("net_usd") or 0.0
        lq = e.get("liquidator", "?")
        s["liquidators"][lq] = s["liquidators"].get(lq, 0) + 1
    for s in out.values():
        for k in ("bonus_usd", "net_usd", "net_pos_usd", "slow_catchable_net_usd", "max_net_usd"):
            s[k] = round(s[k], 2)
        top = sorted(s["liquidators"].items(), key=lambda x: -x[1])[:5]
        s["top_liquidators"] = [{"addr": a, "count": c, "share": round(c / s["count"], 2)} for a, c in top]
        del s["liquidators"]
    return out


def step(state):
    t0 = time.time()
    cache = state.setdefault("cache", {})
    cur = state.setdefault("cursor", {})
    events = state.setdefault("events", [])
    errors, new_opps, new_net, new_pos = 0, 0, 0.0, 0
    errs = {}
    for src in SOURCES:
        if time.time() - t0 > STEP_BUDGET_SEC:
            break
        chain = src["chain"]
        topic = T_AAVE if src["kind"] == "aave" else T_MORPHO
        try:
            latest = int(rpc(chain, "eth_blockNumber", []), 16)
            frm = cur.get(src["id"], latest - int(1800 / src["block_sec"]))   # 初回は 30 分前から
            frm = max(frm, latest - int(3600 / src["block_sec"]))             # 遅れても 1 時間より古い分は飛ばす
            to = min(latest, frm + src["chunk"] * 3)
            logs = get_logs(chain, src["addr"], topic, frm, to) if to >= frm else []
            cur[src["id"]] = to + 1
        except Exception as e:  # noqa: BLE001
            errors += 1
            errs[src["id"]] = str(e)[:160]
            continue
        logs.sort(key=lambda x: -int(x["blockNumber"], 16))   # 新しい順（古いブロックの状態は読めないことがある）
        for i, lg in enumerate(logs):
            b = int(lg["blockNumber"], 16)
            ev = {"src": src["id"], "t": int(time.time() - (latest - b) * src["block_sec"]), "block": b, "tx": lg["transactionHash"]}
            detail = i < MAX_EVENTS_PER_SOURCE and time.time() - t0 < STEP_BUDGET_SEC
            try:
                r = (read_aave if src["kind"] == "aave" else read_morpho)(src, lg, cache)
                ev.update({"user": r["user"], "liquidator": r["liquidator"], "bonus_usd": round(r["bonus_usd"], 4),
                           "debt_usd": round(r["debt_usd"], 2), "bad_debt": r["bad_debt"]})
                if detail:
                    g, sender = gas_usd(chain, lg["transactionHash"], r["native_usd"])
                    ev["gas_usd"] = round(g, 4)
                    ev["net_usd"] = round(r["bonus_usd"] - g, 4)
                    ev["sender"] = sender
                    ev["bucket"], vis = visible_bucket(r["check"], b, src["block_sec"])
                    ev["slow"] = vis is not None and vis >= 60 and ev["net_usd"] > 0
                    if ev["slow"]:
                        new_opps += 1
                        new_net += ev["net_usd"]
                    if ev["net_usd"] > 0:
                        new_pos += 1
            except Exception as e:  # noqa: BLE001
                errors += 1
                errs[src["id"]] = str(e)[:160]
            events.append(ev)
    now = int(time.time())
    state["events"] = [e for e in events if now - e["t"] <= WINDOW][-3000:]
    return {"opportunities": new_opps, "est_net_usd": round(new_net, 4), "positive": new_pos, "errors": errors,
            "summary_24h": summarize(state["events"], now), "errors_detail": errs,
            "note": "slow_catchable＝清算の60秒以上前から清算できる状態で、ガス後プラスだったもの（数分おきに見る bot でも取れた可能性）。"
                    "speed の same_block＝1ブロック前は健全（価格更新と同じブロックで取られた速さ勝負）。"}

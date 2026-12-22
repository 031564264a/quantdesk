"""fb_liq_midnight_base：Base の Morpho Midnight（期限つきの貸し借り、0xadedd8ab6de832766fedf0fac4992e5c4d3ea18a）で、期限を過ぎた借り手を
まとめて清算する paper の単位。

作り手：earner（Claude Opus 5.6、2026-12-23）。実資金なし・送信なし・鍵なし。
まねた相手（調査役のノート notes/earners/2026-12-23-base-morpho-midnight-maturity.md。11-27 15:00 UTC の期限の直後）：
  0x66a753361034380a00f72974d470cce01d17f35d、取引 0xdea26c32e39095dbd8adede15625b7056bfd7832396a69caf37dd8dd85ffeec5
    USDC 17,318.83 を返済 → cbBTC 0.29497 を集中流動性のプール 0xfbb6eed8 で売る。残り 12.50 USDC、ガス 約 0.47 ドル。
  0x191a6821d1602984e3089c853c0a06e57610765f（87 人分を取った相手）。
しくみ：期限（毎月 最後の金曜 15:00 UTC）を過ぎると、返していない人は値段に関係なく清算でき、上乗せが時間で増える。
  だから機会の時刻が前もって分かる。次は 2026-12-25 15:00 UTC（12-26 00:00 JST）、Base の残り 約 216 万 USDC。
確かめたこと（公開 RPC、11-27 の期限のブロックでの eth_call。live/Contract.sol の実行後バイトコードを state override で置いた。ガス代の前）：
  相手の 1 つ前のブロック：1 人（17,319 USDC）で 15.65、3 人（26,201）で 15.84、10 人（34,745）で 11.04 USDC の利益。60 人では売り場が足りず取り消し。
  5・15・40 ブロック前（1〜8 秒前）：どの人数でも返す額に届かない。＝黒字になるのは期限から約 83 秒後で、そこから約 1 秒の取り合い。
正直な見通し：1 回の期限で全員分を足しても 11 月は 約 129 ドル（調査役が 44 件の受領書で確かめた額）。うちの取り分は 1 回 十数ドルが上限の見込み。
  本番の依頼（intents）は、出してから送るまで 6〜10 秒かかった実績がある（status/ai_live_sent.json の intent_age_ms）。そのままでは大きい分は間に合わない。
  この単位の目的は、12-25 の期限で「いつ・いくら黒字になり、誰に何秒で取られたか」を 1 秒おきに記録すること。

やること：ふだんは 30 秒ごとに借り手の一覧を増やすだけ。期限の 60 秒後から 10 分間は、1 回の中で約 1 秒おきに試算をくり返す。
他人の利益は est_net_usd に数えない。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_midnight_base"
CHAIN = "base"
RELAY = "http://127.0.0.1:8545/paper/base"

EARNERS = ("0x66a753361034380a00f72974d470cce01d17f35d", "0x191a6821d1602984e3089c853c0a06e57610765f")
EVIDENCE_TX = "0xdea26c32e39095dbd8adede15625b7056bfd7832396a69caf37dd8dd85ffeec5"
MIDNIGHT = "0xadedd8ab6de832766fedf0fac4992e5c4d3ea18a"
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"       # Morpho Blue。flashLoan は手数料なし
# 借金の残る市場（12-23 に調査役が totalUnits − withdrawable を読んだもの）。期限は 12-25・2027-01-29・2027-03-26
MARKET_IDS = ("0x9593c3a6dba45b6106af8dc8b45ba8c505d90d3d68a3d33f7c278dd921b637da",)
USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
EVIDENCE_POOL = "0xfbb6eed8e7aa03b138556eedaf5d271a5e1e43ef"   # cbBTC/USDC（相手が売った所）
UNI_FACTORY = "0x33128a8fc17869897dce68ed026d694621f6fdfd"     # Uniswap v3（Base）
UNI_FEES = (100, 500, 3000)
CL_TICKS = (1, 10, 50, 100, 200)                               # Aerodrome の集中流動性。工場は起動時に CL_FACTORIES から
CL_FACTORIES = ("0x5e7bb104d84c7cb9b682aac2f3d509f5f406809a",)
ETH_FEED = "0x71041dddad3595f9ced3dccfbe3d1f4b0a16bb70"        # Chainlink ETH/USD（Base）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"

DRY_ADDR = "0x00000000000000000000000000000000000fb1a5"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（鍵は無い。eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

MARKETS_TTL = 6 * 3600
LOG_CHUNK = 10_000
BACK_CHUNKS = 8
BACK_MAX = 30_000_000     # さかのぼる上限（約 70 日。Base は 1 秒に約 5 ブロック）
MC_CHUNK = 100
WATCH_FROM = 60           # 期限の何秒後から細かく見るか（11 月は 83 秒で黒字になった）
WATCH_TO = 660
WATCH_SEC = 24            # 細かく見る 1 回の長さ
WATCH_GAP = 0.8
BATCHES = (1, 3, 10, 30)  # まとめる人数
SMALL_BATCHES = ((3, 20), (10, 40))     # 大きい人を先に取られたあとの、小さい人だけの組（何番目から何番目まで）
MAX_POOLS = 3
SIM_GAS = 25_000_000
GAS_FALLBACK = 600_000
RESEND_SEC = 20           # 同じ組の依頼を出し直すまで
L1_FEE_USD = 0.001

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_SUPPLY = "0x968f3d07613cff19e0b1a7b034a330cfc3c90e73c1112e14495b79f436a4a074"      # 担保を入れた（topic は 市場・担保・借り手）
T_LIQ = "0xb137b989b9fd54b984273db8f16364f52f383aaca56076a320c1896e9fc2dad9"         # 清算（topic は 市場・担保・借り手、data は 呼んだ人・担保・返済 …）
LIQ_TYPES = ["bytes32", "uint256", "address[]", "uint256", "(address,address)[]", "uint256"]
S_LIQUIDATE = sel("liquidate(bytes32,uint256,address[],uint256,(address,address)[],uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_MARKET = sel("toMarket(bytes32)")
S_DEBT = sel("debt(bytes32,address)")
S_COLL = sel("collateral(bytes32,address,uint256)")
S_BALANCE = sel("balanceOf(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_CLPOOL = sel("getPool(address,address,int24)")
S_ANSWER = sel("latestAnswer()")
MARKET_ABI = "(uint256,address,address,(address,uint256,uint256,address)[],uint256,uint256,address,address)"
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("NothingLiquidated()").hex(): ("sim_revert_protocol", "NothingLiquidated"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("TokenCallFailed()").hex(): ("sim_revert_protocol", "TokenCallFailed"),
}


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:300])

    @property
    def data(self):
        d = self.err.get("data")
        if isinstance(d, dict):
            d = d.get("data")
        return d if isinstance(d, str) and d.startswith("0x") else ""


def rpc(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけ新しい接続でやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(to, data, frm=None, override=None, gas=None, block="latest"):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    if gas:
        tx["gas"] = hex(gas)
    return bytes.fromhex(rpc("eth_call", [tx, block] + ([override] if override else []))[2:])


def try_aggregate(part, block="latest"):
    ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), block=block)
    return list(decode(["(bool,bytes)[]"], ret)[0])


def too_heavy(e):
    m = str(e).lower()
    return "out of gas" in m or "gas required exceeds" in m


def _mc_part(part, block="latest"):
    try:
        return try_aggregate(part, block)
    except RpcError as e:
        if len(part) > 1 and too_heavy(e):       # 重すぎたら半分に割って読み直す
            h = len(part) // 2
            return _mc_part(part[:h], block) + _mc_part(part[h:], block)
        raise


def multicall(calls, block="latest"):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        out += _mc_part([(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]], block)
    return out


def addr_word(a):
    return encode(["address"], [a])


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def rpc_kind(e):
    """RPC の失敗 → 理由コード。"""
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m):
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    if too_heavy(e):
        return "sim_too_heavy", "out_of_gas"
    if "revert" in str(e).lower() or d:
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail", []) + [detail[:160]])[-6:]


def dry_override():
    """未デプロイの契約を仮のアドレスに置く state override（owner・morpho・midnight は slot 0〜2）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(MORPHO), slot(2): word(MIDNIGHT)}}}


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）。試算の利益の半分と、ガス代の 1.5 倍の大きい方（試算の利益は超えない）。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))


def id_bytes(i):
    return bytes.fromhex(i[2:])


def liq_data(mid, index, users, borrow, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, tokenOut), ...]（担保 → USDC）。"""
    return S_LIQUIDATE + encode(LIQ_TYPES, [id_bytes(mid), index, users, borrow, [tuple(h) for h in route], min_profit])


def parse_market(raw):
    m = decode([MARKET_ABI], raw)[0]
    return {"loan": m[2].lower(), "colls": [c[0].lower() for c in m[3]], "maturity": m[4]}


def load_markets(state, now):
    if state.get("markets") and now - state.get("markets_t", 0) < MARKETS_TTL:
        return
    out = {}
    for i in MARKET_IDS:
        m = parse_market(call(MIDNIGHT, S_MARKET + id_bytes(i)))
        if m["loan"] == USDC and m["colls"] and m["maturity"] > 1_700_000_000:
            m["pools"] = {str(k): find_pools(c) for k, c in enumerate(m["colls"]) if c != USDC}
            out[i] = m
    if not out:
        raise ValueError("market_config_bad")
    state["markets"], state["markets_t"] = out, now


def find_pools(coll):
    """coll/USDC の集中流動性のプール。USDC の残高が多い順。"""
    ab = encode(["address", "address"], [coll, USDC])
    qs = [(UNI_FACTORY, S_V3POOL + ab + encode(["uint24"], [f])) for f in UNI_FEES]
    qs += [(fac, S_CLPOOL + ab + encode(["int24"], [t])) for fac in CL_FACTORIES for t in CL_TICKS]
    found = [EVIDENCE_POOL] + [word_addr(r[:32]) for ok, r in multicall(qs) if ok and len(r) >= 32 and word_addr(r[:32]) != ZERO]
    found = list(dict.fromkeys(found))
    bal = multicall([(t, S_BALANCE + addr_word(p)) for p in found for t in (USDC, coll)])
    amt = lambda i: int.from_bytes(bal[i][1][:32], "big") if bal[i][0] and len(bal[i][1]) >= 32 else 0  # noqa: E731
    ok = [(amt(2 * i), p) for i, p in enumerate(found) if amt(2 * i) > 10 ** 9 and amt(2 * i + 1) > 0]      # 両方を持つものだけ
    return [p for _n, p in sorted(ok, reverse=True)[:MAX_POOLS]]


def get_logs(ids, topic, frm, to):
    return rpc("eth_getLogs", [{"address": MIDNIGHT, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [topic, list(ids)]}], 30) or []


def scan(state, head, res):
    """担保を入れた人を集める（新しい側と、古い側）。→ 新しい側で見えた清算"""
    ids = list(state["markets"])
    who = state.setdefault("users", {i: {} for i in ids})
    if "fwd" not in state:
        state["fwd"] = state["back"] = head
        state["back_floor"] = max(0, head - BACK_MAX)
    fresh = []

    def take(lo, hi, liqs):
        for lg in get_logs(ids, [T_SUPPLY, T_LIQ], lo, hi):
            t = lg["topics"]
            user, coll = "0x" + t[3][-40:].lower(), "0x" + t[2][-40:].lower()
            if t[0] == T_SUPPLY:
                who.setdefault(t[1].lower(), {})[user] = coll
            elif liqs:
                d = bytes.fromhex(lg["data"][2:])
                fresh.append({"block": int(lg["blockNumber"], 16), "tx": lg["transactionHash"], "by": word_addr(d[:32]),
                              "user": user, "repaid": int.from_bytes(d[64:96], "big") / 1e6})
    try:
        while state["fwd"] <= head:
            hi = min(state["fwd"] + LOG_CHUNK - 1, head)
            take(state["fwd"], hi, True)
            state["fwd"] = hi + 1
        for _ in range(BACK_CHUNKS):
            hi = state["back"] - 1
            lo = max(state["back_floor"], hi - LOG_CHUNK + 1)
            if hi < lo:
                break
            take(lo, hi, False)
            state["back"] = lo
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "logs:" + str(e)[:120])
    return fresh


def read_debts(mid, users):
    res = multicall([(MIDNIGHT, S_DEBT + id_bytes(mid) + addr_word(u)) for u in users])
    return {u: int.from_bytes(r[:32], "big") for u, (ok, r) in zip(users, res) if ok and len(r) >= 32}


def groups(debts, users, coll):
    """同じ担保の借り手を、借金の大きい順にまとめる組の候補。"""
    order = sorted((u for u, d in debts.items() if d > 0 and users.get(u) == coll), key=lambda u: -debts[u])
    out = [order[:n] for n in BATCHES] + [order[a:b] for a, b in SMALL_BATCHES]
    return [g for i, g in enumerate(out) if g and g not in out[:i]]


def try_group(mid, m, index, group, debts):
    """1 つの組を、プールごとに試算。→ (最良 or None, 失敗の名前)"""
    borrow = sum(debts[u] for u in group) + 1
    best, why = None, []
    for pool in m["pools"].get(str(index), []):
        route = [[pool, USDC]]
        try:
            p = decode(["uint256"], call(DRY_ADDR, liq_data(mid, index, group, borrow, route), frm=DRY_OWNER, override=dry_override(), gas=SIM_GAS))[0]
        except Exception as e:  # noqa: BLE001
            why.append(classify_revert(e))
            continue
        if best is None or p > best["profit"]:
            best = {"profit": p, "route": route, "users": group, "borrow": borrow, "index": index, "mid": mid}
    return best, why


def gas_usd(best, eth_usd, gas_price):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(best["mid"], best["index"], best["users"], best["borrow"], best["route"]).hex()}
    try:
        gas, src = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16), "estimate"
    except Exception:  # noqa: BLE001
        gas, src = GAS_FALLBACK * len(best["users"]), "fallback"
    return gas * gas_price / 1e18 * eth_usd + L1_FEE_USD, gas, src


def look(state, mid, m, now, res):
    """期限の後の 1 回分：残っている借金を読み、組ごとに試算し、いちばん良いものを数える。"""
    users = state["users"].get(mid, {})
    debts = read_debts(mid, [u for u in users if state.get("alive", {}).get(u, 1)])
    state["alive"] = {u: (1 if d > 0 else 0) for u, d in debts.items()}
    cands, whys = [], {}
    for index, coll in enumerate(m["colls"]):
        for g in groups(debts, users, coll):
            best, why = try_group(mid, m, index, g, debts)
            for kind, name in why:
                whys[name] = whys.get(name, 0) + 1
                if kind.startswith("rpc_"):
                    fail(res, kind)
            if best:
                cands.append(best)
    row = {"after_sec": round(now - m["maturity"], 1), "left_users": sum(1 for d in debts.values() if d > 0),
           "left_usd": round(sum(debts.values()) / 1e6, 2), "best_usd": None, "why": whys}
    if cands:
        best = max(cands, key=lambda b: b["profit"])
        eth = int.from_bytes(call(ETH_FEED, S_ANSWER)[:32], "big") / 1e8
        if not 100 < eth < 100_000:
            fail(res, "price_unreliable", "ETH の価格が読めない")
            return row
        cost, gas, src = gas_usd(best, eth, int(rpc("eth_gasPrice", []), 16))
        p = best["profit"] / 1e6
        net = p - cost
        row.update({"best_usd": round(p, 4), "gas_usd": round(cost, 4), "gas": gas, "gas_src": src, "net_usd": round(net, 4), "n": len(best["users"])})
        res["opportunities"] += 1
        if net <= 0:
            fail(res, "sim_negative")
            return row
        key = ",".join(best["users"])[:200]
        sent = state.setdefault("sent", {})
        if now - sent.get(key, 0) >= RESEND_SEC:
            first = key not in sent
            sent[key] = now
            res.setdefault("intents", []).append({
                "chain": CHAIN, "why": f"期限切れ {len(best['users'])} 人 純益 {net:.4f} ドル",
                "data": "0x" + liq_data(mid, best["index"], best["users"], best["borrow"], best["route"], min_profit_floor(best["profit"], p, cost)).hex()})
            if first and not any(u in state.setdefault("counted", {}) for u in best["users"]):      # 同じ借り手は 1 回だけ数える
                for u in best["users"]:
                    state["counted"][u] = int(now)
                res["sim_positive_step"] += 1
                res["positive"] += 1
                res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    return row


def _step(state, res):
    t0 = time.time()
    try:
        load_markets(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "Midnight の市場が読めない")
        res["errors"] += 1
        return
    head = int(rpc("eth_blockNumber", []), 16)
    fresh = scan(state, head, res)
    due = [(i, m) for i, m in state["markets"].items() if m["maturity"] + WATCH_FROM - WATCH_SEC <= t0 <= m["maturity"] + WATCH_TO]
    log = state.setdefault("watch_log", [])
    for i, m in due:
        while time.time() < t0 + WATCH_SEC:
            now = time.time()
            if now < m["maturity"] + WATCH_FROM:
                time.sleep(min(1.0, m["maturity"] + WATCH_FROM - now))
                continue
            row = look(state, i, m, now, res)
            log.append(row)
            if res.get("intents"):
                break                        # 依頼はこの回が終わると送る係に渡る。早く終えて渡す
            time.sleep(WATCH_GAP)
    if len(log) > 600:
        state["watch_log"] = log = log[-600:]
    if not due:
        fail(res, "no_opportunity")
        if t0 - state.get("debts_t", 0) > 1800:      # ふだんは 30 分ごとに残りを数える
            state["left"] = {i: summary(read_debts(i, list(state["users"].get(i, {})))) for i in state["markets"]}
            state["debts_t"] = t0
    takes = state.setdefault("takes", [])
    takes += fresh
    state["takes"] = takes = takes[-300:]
    good = [r for r in log if (r.get("net_usd") or 0) > 0]
    res.update({
        "head": head, "markets": len(state["markets"]), "users": sum(len(v) for v in state["users"].values()), "left": state.get("left"),
        "next": [{"market": i[:10], "maturity": m["maturity"], "in_sec": int(m["maturity"] - t0), "pools": m["pools"]} for i, m in state["markets"].items()],
        "scan": {"fwd": state["fwd"], "back": state["back"], "back_floor": state["back_floor"]},
        "third_party_liqs": len(fresh), "takes_n": len(takes), "takes_usd": round(sum(x["repaid"] for x in takes), 2),
        "earner_seen": sum(1 for x in takes if x["by"] in EARNERS), "first_take": takes[0] if takes else None,
        "first_positive": good[0] if good else None, "best_positive": max(good, key=lambda r: r["net_usd"]) if good else None,
        "watch_n": len(log), "watch_last": log[-3:], "sim_positive_now": 1 if log and due and (log[-1].get("net_usd") or 0) > 0 else 0,
        "sec": round(time.time() - t0, 2),
    })


def summary(debts):
    v = sorted((d / 1e6 for d in debts.values() if d > 0), reverse=True)
    return {"n": len(v), "usd": round(sum(v), 2), "top": [round(x, 2) for x in v[:5]]}


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        k = rpc_kind(e)
        res["fail_kind"][k] = res["fail_kind"].get(k, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# MidnightLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/test_fb_liq_midnight_base.py が、作り直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061007a575f3560e01c80638da5cb5b116100585780638da5cb5b146100d65780639120cb4e146100e8578063d8fbc83314610109578063fa461e331461011c575f80fd5b806331f570721461007e5780637372014e146100935780637a4e4ecf146100c3575b5f80fd5b61009161008c366004610de3565b61012f565b005b6002546100a6906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100916100d1366004610e42565b61044f565b5f546100a6906001600160a01b031681565b6100fb6100f6366004610ead565b610494565b6040519081526020016100ba565b6001546100a6906001600160a01b031681565b61009161012a366004610f68565b6107f0565b6001546001600160a01b03163314158061014c5750600354600114155b1561016a57604051630d84beff60e31b815260040160405180910390fd5b5f80808061017a8587018761112b565b600254604051633f08041b60e21b81526004810186905294985092965090945092505f916001600160a01b039091169063fc20106c906024015f60405180830381865afa1580156101cd573d5f803e3d5ffd5b505050506040513d5f823e601f3d908101601f191682016040526101f491908101906112ab565b6040810151600254919250610212916001600160a01b03168a610869565b5f805b845181101561025e5761024383888888858151811061023657610236611376565b602002602001015161095e565b1561025657816102528161139e565b9250505b600101610215565b50805f0361027f57604051636e902f5b60e11b815260040160405180910390fd5b5f8260600151868151811061029657610296611376565b6020908102919091010151516040516370a0823160e01b81523060048201529091505f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156102e9573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061030d91906113b6565b90505f5b855181101561036a5761033e86828151811061032f5761032f611376565b60200260200101518484610b2a565b915085818151811061035257610352611376565b60209081029190910181015101519250600101610311565b5060408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156103b3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103d791906113b6565b90508b8110156104095760405163ba0e3cc360e01b815260048101829052602481018d90526044015b60405180910390fd5b604085015160025461042591906001600160a01b03165f610869565b604085015160015461044191906001600160a01b03168e610869565b505050505050505050505050565b5f546001600160a01b03163314610479576040516330cd747160e01b815260040160405180910390fd5b5f546104909083906001600160a01b031683610d6f565b5050565b5f80546001600160a01b031633146104bf576040516330cd747160e01b815260040160405180910390fd5b600354156104e057604051633ef3337560e01b815260040160405180910390fd5b600254604051633f08041b60e21b8152600481018b90525f916001600160a01b03169063fc20106c906024015f60405180830381865afa158015610526573d5f803e3d5ffd5b505050506040513d5f823e601f3d908101601f1916820160405261054d91908101906112ab565b6040015190508315806105605750600384115b806105b057506001600160a01b038116858561057d6001826113cd565b81811061058c5761058c611376565b90506040020160200160208101906105a491906113e6565b6001600160a01b031614155b156105ce5760405163c4c321d160e01b815260040160405180910390fd5b60016003556040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610617573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061063b91906113b6565b905060015f9054906101000a90046001600160a01b03166001600160a01b031663e0232b4283898e8e8e8e8d8d60405160200161067d96959493929190611408565b6040516020818303038152906040526040518463ffffffff1660e01b81526004016106aa93929190611511565b5f604051808303815f87803b1580156106c1575f80fd5b505af11580156106d3573d5f803e3d5ffd5b50506040516370a0823160e01b81523060048201525f92506001600160a01b03851691506370a0823190602401602060405180830381865afa15801561071b573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061073f91906113b6565b905081811161074e575f610758565b61075882826113cd565b9350848410156107855760405163c7cdcdad60e01b81526004810185905260248101869052604401610400565b5f60035580156107a6575f546107a69084906001600160a01b031683610d6f565b604080518a8152602081018690528d917f80ac5fd24af441fabbc2cf0b40d6b9110c9c1637bd77dcb5f70b12dba26d1a65910160405180910390a250505098975050505050505050565b6004546001600160a01b03163314158061081357506004546001600160a01b0316155b806108215750600354600114155b1561083f57604051630d84beff60e31b815260040160405180910390fd5b600554610863906001600160a01b0316335f871361085d5785610d6f565b86610d6f565b50505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063095ea7b3906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b0383818316178352505050506040516108cd9190611540565b5f604051808303815f865af19150503d805f8114610906576040519150601f19603f3d011682016040523d82523d5f602084013e61090b565b606091505b50915091508115806109395750805115801590610939575080806020019051810190610937919061155b565b155b1561095757604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b6002546040516349d7a8e160e11b8152600481018590526001600160a01b0383811660248301525f9283929116906393af51c290604401602060405180830381865afa1580156109b0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109d491906113b6565b9050801580610a4d575060408087015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a26573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a4a91906113b6565b81115b15610a5b575f915050610b22565b600254604080516020810182525f80825291516001600160a01b0390931692634f2c004960e11b92610a9f928b928a929188918b91600191309186916024016115e0565b60408051601f198184030181529181526020820180516001600160e01b03166001600160e01b0319909416939093179092529051610add9190611540565b5f604051808303815f865af19150503d805f8114610b16576040519150601f19603f3d011682016040523d82523d5f602084013e610b1b565b606091505b5090925050505b949350505050565b5f811580610b4d5750826001600160a01b031684602001516001600160a01b0316145b15610b6b5760405163c4c321d160e01b815260040160405180910390fd5b60208401516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610bb3573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bd791906113b6565b60208601518651600480546001600160a01b03199081166001600160a01b03938416908117909255600580548a851692168217905593945091169091109063128acb0830838781610c3c5773fffd8963efd1fc6a506488495d951d5263988d25610c43565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610caa573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cce91906116e7565b5050600480546001600160a01b0319908116825560058054909116905560208701516040516370a0823160e01b8152309281019290925283916001600160a01b03909116906370a0823190602401602060405180830381865afa158015610d37573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d5b91906113b6565b610d6591906113cd565b9695505050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063a9059cbb90606401610894565b5f8083601f840112610dae575f80fd5b50813567ffffffffffffffff811115610dc5575f80fd5b602083019150836020828501011115610ddc575f80fd5b9250929050565b5f805f60408486031215610df5575f80fd5b83359250602084013567ffffffffffffffff811115610e12575f80fd5b610e1e86828701610d9e565b9497909650939450505050565b6001600160a01b0381168114610e3f575f80fd5b50565b5f8060408385031215610e53575f80fd5b8235610e5e81610e2b565b946020939093013593505050565b5f8083601f840112610e7c575f80fd5b50813567ffffffffffffffff811115610e93575f80fd5b6020830191508360208260061b8501011115610ddc575f80fd5b5f805f805f805f8060c0898b031215610ec4575f80fd5b8835975060208901359650604089013567ffffffffffffffff80821115610ee9575f80fd5b818b0191508b601f830112610efc575f80fd5b813581811115610f0a575f80fd5b8c60208260051b8501011115610f1e575f80fd5b6020830198508097505060608b0135955060808b0135915080821115610f42575f80fd5b50610f4f8b828c01610e6c565b999c989b50969995989497949560a00135949350505050565b5f805f8060608587031215610f7b575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115610f9f575f80fd5b610fab87828801610d9e565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b6040805190810167ffffffffffffffff81118282101715610fee57610fee610fb7565b60405290565b6040516080810167ffffffffffffffff81118282101715610fee57610fee610fb7565b604051610100810167ffffffffffffffff81118282101715610fee57610fee610fb7565b604051601f8201601f1916810167ffffffffffffffff8111828210171561106457611064610fb7565b604052919050565b5f67ffffffffffffffff82111561108557611085610fb7565b5060051b60200190565b5f82601f83011261109e575f80fd5b813560206110b36110ae8361106c565b61103b565b82815260069290921b840181019181810190868411156110d1575f80fd5b8286015b8481101561112057604081890312156110ec575f80fd5b6110f4610fcb565b81356110ff81610e2b565b81528185013561110e81610e2b565b818601528352918301916040016110d5565b509695505050505050565b5f805f806080858703121561113e575f80fd5b843593506020808601359350604086013567ffffffffffffffff80821115611164575f80fd5b818801915088601f830112611177575f80fd5b81356111856110ae8261106c565b81815260059190911b8301840190848101908b8311156111a3575f80fd5b938501935b828510156111ca5784356111bb81610e2b565b825293850193908501906111a8565b9650505060608801359250808311156111e1575f80fd5b50506111ef8782880161108f565b91505092959194509250565b805161120681610e2b565b919050565b5f82601f83011261121a575f80fd5b8151602061122a6110ae8361106c565b82815260079290921b84018101918181019086841115611248575f80fd5b8286015b848110156111205760808189031215611263575f80fd5b61126b610ff4565b815161127681610e2b565b815281850151858201526040808301519082015260608083015161129981610e2b565b9082015283529183019160800161124c565b5f602082840312156112bb575f80fd5b815167ffffffffffffffff808211156112d2575f80fd5b9083019061010082860312156112e6575f80fd5b6112ee611017565b825181526112fe602084016111fb565b602082015261130f604084016111fb565b6040820152606083015182811115611325575f80fd5b6113318782860161120b565b6060830152506080830151608082015260a083015160a082015261135760c084016111fb565b60c082015261136860e084016111fb565b60e082015295945050505050565b634e487b7160e01b5f52603260045260245ffd5b634e487b7160e01b5f52601160045260245ffd5b5f600182016113af576113af61138a565b5060010190565b5f602082840312156113c6575f80fd5b5051919050565b818103818111156113e0576113e061138a565b92915050565b5f602082840312156113f6575f80fd5b813561140181610e2b565b9392505050565b5f60808201888352602088818501526040608060408601528288845260a0860190508993505f5b8981101561145d57843561144281610e2b565b6001600160a01b03168252938301939083019060010161142f565b50858103606087015286815282019250865f5b878110156114b357813561148381610e2b565b6001600160a01b039081168652828501359061149e82610e2b565b16858501529382019390820190600101611470565b50929b9a5050505050505050505050565b5f5b838110156114de5781810151838201526020016114c6565b50505f910152565b5f81518084526114fd8160208601602086016114c4565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f61153760608301846114e6565b95945050505050565b5f82516115518184602087016114c4565b9190910192915050565b5f6020828403121561156b575f80fd5b81518015158114611401575f80fd5b5f815180845260208085019450602084015f5b838110156115d557815180516001600160a01b03908116895284820151858a0152604080830151908a015260609182015116908801526080909601959082019060010161158d565b509495945050505050565b6101208082528a519082015260208a01516001600160a01b0390811661014083015260408b01511661016082015260608a015161010061018083018190525f919061162f61022085018361157a565b915060808d01516101a085015260a08d01516101c085015260c08d01516116626101e08601826001600160a01b03169052565b5060e08d01516001600160a01b038116610200860152508b60208501528a60408501528960608501526116a0608085018a6001600160a01b03169052565b87151560a08501526001600160a01b03871660c08501526001600160a01b03861660e0850152838203908401526116d781856114e6565b9c9b505050505050505050505050565b5f80604083850312156116f8575f80fd5b50508051602090910151909290915056fea2646970667358221220e36cc8fb92b795d64ce5fc85df853992d1bc5763bd1809c6dcbc09841b216dec64736f6c63430008180033"

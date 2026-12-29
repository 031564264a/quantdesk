"""fb_liq_qidao_avax：QiDao（MAI の借金）の清算を、元手なしの 1 取引で取る単位（Avalanche）。paper。

作り手：earner（Claude Opus 5.6、2026-12-23）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
根拠：notes/earners/2026-12-23-avalanche-qidao-liquidation.md。骨組みは bots/fb_liq_qidao_op。
まねた相手（12-05。どれも元手なし：Balancer で WAVAX を借りる → MAI を買う → 清算 → Beefy の持ち分をほどく → 返す）：
  0x3bab7d89d4265d2c6fa73faf221858fd03e871d23a7b4ae03bd3554624c95272（233 番、ガスの後 +10.58 AVAX、約 2〜4 分開いていた）
  0xd1bdf7c12ff7d3a2fd76c9dd3f5f188b5598ebaaa5d32b4b5bbe46274aa52515（ブロック 102231013、2298 番、+4.20 AVAX、約 10〜18 分）
  0x6244c6a15d0782b7c508f87a9d7ecf8350e6f35cf41121ba10dbc3e85b4b9576（102232774、549 番、+1.54 AVAX、約 36〜42 分）
しくみ：担保率が下限（135%・130%）を割れた金庫は、だれでも借金の半分の MAI を払って、その 110% ぶんの担保を受け取れる。MAI は帳簿で 1 ドル、Avalanche の売り場では約 0.14 ドル。
  金庫の checkCost(id) は、健全なら 0、清算できるなら要る MAI を返す（12-23 に 2298 番を昔のブロックで読んで確かめた）。
やること：借金のある番号だけを毎回 checkCost で見る → 割れていたら MAI の安い売り場を選ぶ → 本番と同じ calldata を eth_call（契約が無い間は state override）→ ガスを引いてプラスなら依頼を出す。
  取られた清算は、1 つ前のブロックの状態で再現し（replay）、先に見えていたか（race）を記録する。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_qidao_avax"
CHAIN = "avalanche"
RELAY = "http://127.0.0.1:8545/paper/avalanche"

LENDER = "0xba12222222228d8ba445958a75a0704d566bf2c8"        # Balancer v2 の Vault（12-23 に WAVAX 約 1,538 枚。手数料 0）
WETH = "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7"          # WAVAX（ラップした native）
MAI = "0x5c49b268c9841aff1cc3b0a418ff5c3442ee3f3b"
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
FEED = "0x0a77230d17318075983913bc2145db16c7366156"          # Chainlink AVAX/USD（8 桁）
MAI_POOLS = ("0x23ddca8de11eccd8000263f008a92e10dc1f21e8", "0x01453e33819c732bf0f51863ca4b5ba15d565e65")   # MAI/WAVAX の v2 型の組。どちらも証拠の取引が使った。MAI が token0
POOL_FEE = 30                                                # どちらも 0.3%（Uniswap v2 型）
CASH = {WETH: 18}                                            # 利益の通貨
# 金庫：[番地, liquidateVault の引数が 2 つか, 担保を WAVAX に戻す段 (ほどく相手, 出てくる通貨)]
VAULTS = (
    ("0xfa19c1d104f4aefb8d5564f02b3adca1b515da58", False, (("0x1b156c5c75e9df4caab2a5cc5999ac58ff4f9090", WETH),)),     # Beefy の Aave の AVAX の持ち分
    ("0x73a755378788a4542a780002a75a7bae7f558730", False, ()),                                                          # WAVAX
)
EVIDENCE = ("0xd1bdf7c12ff7d3a2fd76c9dd3f5f188b5598ebaaa5d32b4b5bbe46274aa52515", 102231013)

DRY_ADDR = "0x00000000000000000000000000000000000fb1c9"      # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e3"
E18 = 10 ** 18
MIN_NET_USD = 0.05
MIN_DEBT = 10 ** 17                                          # 借金が 0.1 MAI より小さい番号は見ない
MIN_COST = 10 ** 17                                          # 払う MAI がこれより小さい（取り分が約 0.1 ドル）ものは試算しない
GAS_FALLBACK, SIM_GAS = 800_000, 8_000_000                   # 相手の受領書は 65 万・72 万ガス
LIST_EVERY_SEC = 6 * 3600                                    # 借金のある番号の読み直し
NEAR_EVERY_SEC = 300                                         # 担保率の読み直し（近い順の表示と、見る頻度を決めるため）
MIN_PCT = 55                                                 # 担保率がこれより低い金庫は清算が成り立たない（借金の半分 × 1.1 の担保が無い）。見ない
NEAR = 1.05                                                  # 担保率 ÷ 下限 がこれより小さい金庫があれば、1 回の中で新しいブロックを見続ける
WATCH_SEC = 18
# 1 回の multicall に入れる番号の数。12-23 11:00 paper-judge：1,000 → 200。1,000 個は要求が約 51 万文字になり、提供元が payload_too_large で断って 49 回中 49 回失敗した
CHUNK = 200
LIST_SEC = 15                                                # 番号の一覧を読むのに 1 回で使う秒数。残りは次の回に続きから読む
RESEND_BLOCKS = 35                                           # 約 30 秒（1 ブロック 約 0.8〜0.9 秒）
MAX_TRY = 6                                                  # 1 ブロックで試算する金庫の数（払う MAI の多い順）
LOG_CHUNK, MIN_CHUNK = 1000, 100
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


JOB = "(address,uint256,bool,address,uint256,uint256,(address,address)[])"
S_TAKE = sel(f"take({JOB},uint256)")
S_AGG = sel("aggregate3((address,bool,bytes)[])")
S_COST, S_PCT, S_DEBT = sel("checkCost(uint256)"), sel("checkCollateralPercentage(uint256)"), sel("vaultDebt(uint256)")
T_LIQ = "0x" + kec(b"LiquidateVault(uint256,address,address,uint256,uint256,uint256)").hex()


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
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


REVERTS = {sel("SwapShort(uint256,uint256)"): "sim_revert_swap", sel("NotEnoughProfit(uint256,uint256)"): "sim_negative",
           sel("Leftover(address,uint256)"): "sim_revert_route", sel("BadRoute()"): "sim_revert_route", sel("NotLiquidatable()"): "same_state"}


def classify(e):
    """試算の取り消し → 理由コード。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    if d[:4] in REVERTS:
        return REVERTS[d[:4]]
    return "sim_revert_protocol" if d or "revert" in str(e).lower() else rpc_kind(e)


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 読む ----------

def tag(b):
    return b if isinstance(b, str) else hex(b)


def word(i):
    return i.to_bytes(32, "big")


def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def num(b, k=0):
    return int.from_bytes(b[32 * k:32 * k + 32], "big")


def multi(calls, block="latest"):
    """[(番地, bytes)] → [戻り値。取り消しは b""]。"""
    data = S_AGG + encode(["(address,bool,bytes)[]"], [[(a, True, bytes(d)) for a, d in calls]])
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, tag(block)], 30)
    return [bytes(b) if ok else b"" for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


def in_parts(calls, block="latest"):
    out = []
    for k in range(0, len(calls), CHUNK):
        out += multi(calls[k:k + CHUNK], block)
    return out


def load(state):
    """借金のある番号 [[金庫の番号, id], …]・担保率の下限。LIST_SEC で切り、続きは次の回。読み終えたら True。"""
    t0, scan = time.time(), state.get("scan")
    if not scan:
        r = multi([(v[0], sel("vaultCount()")) for v in VAULTS] + [(v[0], sel("_minimumCollateralPercentage()")) for v in VAULTS])
        n = len(VAULTS)
        if any(len(x) < 32 for x in r):
            raise RuntimeError("金庫が読めない")
        scan = state["scan"] = {"counts": [num(x) + 1 for x in r[:n]], "min_pct": [num(x) for x in r[n:2 * n]],
                                "pos": 0, "ids": [], "debt": 0}
    keys = [(k, i) for k, c in enumerate(scan["counts"]) for i in range(c)]
    while scan["pos"] < len(keys):
        if time.time() - t0 > LIST_SEC:
            return False
        part = keys[scan["pos"]:scan["pos"] + CHUNK]
        for (k, i), b in zip(part, multi([(VAULTS[k][0], S_DEBT + word(i)) for k, i in part])):      # 存在しない番号は空（取り消し）か 0
            if len(b) >= 32:
                scan["debt"] += num(b)
                if num(b) >= MIN_DEBT:
                    scan["ids"].append([k, i])
        scan["pos"] += len(part)
    state.update({"ids": scan["ids"], "min_pct": scan["min_pct"], "debt_mai": round(scan["debt"] / E18, 1), "ids_all": len(keys),
                  "list_t": time.time()})
    del state["scan"]
    return True


def nearest(state):
    """下限にいちばん近い金庫（担保率 ÷ 下限）。"""
    ids = state["ids"]
    r = in_parts([(VAULTS[k][0], S_PCT + word(i)) for k, i in ids])
    pct = [(k, i, num(b)) for (k, i), b in zip(ids, r) if len(b) >= 32 and num(b)]
    # 12-23 15:36：担保がほぼ空の 4 つが割れたまま残っていて、毎回 19 秒見張り、試算 540 件が全部取り消しだった
    rows = sorted([round(x / state["min_pct"][k], 3), VAULTS[k][0][:10], i] for k, i, x in pct if x >= MIN_PCT)
    state.update({"near": rows[:5], "near_t": time.time(), "dead": [[k, i] for k, i, x in pct if x < MIN_PCT]})


def look(ids, block="latest", unread=None):
    """いま清算できる [(金庫の番号, id, 要る MAI)]。多い順。unread（集合）を渡すと、答えが無かった金庫を入れる。"""
    r = in_parts([(VAULTS[k][0], S_COST + word(i)) for k, i in ids], block)
    if unread is not None:
        unread.update((VAULTS[k][0], i) for (k, i), b in zip(ids, r) if len(b) < 32)
    return sorted([(k, i, num(b)) for (k, i), b in zip(ids, r) if len(b) >= 32 and num(b)], key=lambda x: -x[2])


def market(block="latest"):
    """(AVAX のドル, [MAI のプールの (WAVAX の残り, MAI の残り)])。12-27：片方のプールだけ読めないときは (0, 0)（案に入らない）。前は両方の道が止まっていた。"""
    r = multi([(FEED, sel("latestAnswer()"))] + [(p, sel("getReserves()")) for p in MAI_POOLS], block)
    usd = num(r[0]) / 1e8 if len(r[0]) >= 32 else 0
    if not 0.5 < usd < 5000 or all(len(x) < 64 for x in r[1:]):
        raise RuntimeError("値段かプールが読めない")
    return usd, [(0, 0) if len(x) < 64 else (num(x, 1), num(x)) if MAI < WETH else (num(x), num(x, 1)) for x in r[1:]]


# ---------- 案 ----------

def pay_for(out, r_in, r_out, fee):
    """MAI を out 買うのに払う量（契約の _buyMai と同じ式）。足りなければ None。"""
    if out >= r_out:
        return None
    return (out * r_in // (r_out - out) + 1) * 10000 // (10000 - fee) + 2


def plans(cost, reserves):
    """MAI の買い方の案 → [(払う WAVAX, プール)]。安い順。"""
    out = [(pay_for(cost + 1000, a, b, POOL_FEE), p) for p, (a, b) in zip(MAI_POOLS, reserves)]
    return sorted(x for x in out if x[0] is not None)


def take_data(k, i, plan, min_profit):
    """本番で送るのと同じ calldata。借りる WAVAX は、払う見込みの 1.3 倍（余りはそのまま返す）。"""
    pay, pool = plan
    v, two, route = VAULTS[k]
    return S_TAKE + encode([JOB, "uint256"], [(v, i, two, pool, POOL_FEE, pay * 13 // 10 + 10 ** 12, list(route)), min_profit])


def dry_override():
    """未デプロイの契約を仮の番地に置く（owner・lender・weth は slot 0〜2）。"""
    w = lambda x: "0x" + (x if isinstance(x, str) else hex(x))[2:].rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {w(0): w(DRY_OWNER), w(1): w(LENDER), w(2): w(WETH)}}}


def simulate(k, i, plan, avax_usd, gas_price, block="latest"):
    """案 1 つを本番と同じ形で動かす → 記録の行。取り消しは例外のまま。"""
    data = take_data(k, i, plan, 0)
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}
    profit = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), tag(block), dry_override()], 30), 16)
    row = {"vault": VAULTS[k][0], "id": i, "profit_raw": profit, "profit_usd": round(profit / E18 * avax_usd, 4)}
    try:
        gas = int(rpc("eth_estimateGas", [tx, tag(block), dry_override()], 30), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    cost = gas * gas_price
    row.update({"gas": gas, "cost_raw": cost, "gas_usd": round(cost / E18 * avax_usd, 5), "net_usd": round((profit - cost) / E18 * avax_usd, 4)})
    return row


def best_of(k, i, cost, avax_usd, reserves, gas_price, block="latest"):
    """MAI の安い売り場から順に試し、最初に通ったもの → (行, 案)。全部だめなら (None, 最後の理由)。"""
    why = "no_route"
    for p in plans(cost, reserves):
        try:
            return simulate(k, i, p, avax_usd, gas_price, block), p
        except RpcError as e:
            why = classify(e)
    return None, why


def min_profit_for(row):
    """契約に渡す最低利益：見込みの半分と、ガス代の 1.5 倍の大きい方（見込みは超えない）。"""
    return min(max(row["profit_raw"] // 2, row["cost_raw"] * 3 // 2), row["profit_raw"])


# ---------- 相手と見比べる ----------

def study(state, res, head):
    """取られた清算を読む。1 つ前のブロックの状態で再現し、先に見えていたかを残す。"""
    tip = head - 1
    state.setdefault("fwd", max(0, tip - 900))
    frm, to = state["fwd"], min(tip, state["fwd"] + state.get("chunk", LOG_CHUNK) - 1)
    if frm > to:
        return
    try:
        logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": [v[0] for v in VAULTS], "topics": [T_LIQ]}], 30) or []
    except Exception as e:  # noqa: BLE001
        kind = rpc_kind(e)
        fail(res, kind, "logs:" + str(e)[:120])
        if kind == "rpc_range":
            state["chunk"] = max(MIN_CHUNK, state.get("chunk", LOG_CHUNK) // 2)
        return
    state["fwd"] = to + 1
    index = {v[0]: k for k, v in enumerate(VAULTS)}
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    rep = state.setdefault("replay_cum", {})
    for lg in logs:
        k, blk, d = index.get(lg["address"].lower()), int(lg["blockNumber"], 16), bytes.fromhex(lg["data"][2:])
        if k is None:
            continue
        i = num(d)
        row = {"block": blk, "tx": lg["transactionHash"], "vault": VAULTS[k][0][:10], "id": i, "by": "0x" + d[76:96].hex(), "mai": round(num(d, 3) / E18, 4)}
        seen = [e for e in state.get("episodes", []) if e["vault"] == VAULTS[k][0] and e["id"] == i and e["block"] < blk <= e.get("gone_block", blk) + 1]
        race = "won_race" if seen else "lost_race" if state.get("first_block", head) < blk else "unknown"
        if num(d, 3) < MIN_COST:
            row["result"] = "dust"             # 塵は競争に数えない
        else:
            cum[race] += 1
            row["race"] = race
            if race == "lost_race":
                fail(res, "race_lost")
            try:
                op = look([[k, i]], blk - 1)
                if not op:
                    row["result"] = "same_block"        # 1 つ前のブロックではまだ清算できなかった
                else:
                    avax_usd, reserves = market(blk - 1)
                    base = int(rpc("eth_getBlockByNumber", [hex(blk), False])["baseFeePerGas"], 16)
                    r, why = best_of(k, i, op[0][2], avax_usd, reserves, base, blk - 1)
                    row["result"] = ("positive" if r["net_usd"] > 0 else "negative") if r else why
                    if r:
                        row["net_usd"] = r["net_usd"]
            except Exception as e:  # noqa: BLE001
                row["result"] = rpc_kind(e)
        rep[row["result"]] = rep.get(row["result"], 0) + 1
        state["takes"] = (state.get("takes") or [])[-19:] + [row]


# ---------- 1 回 ----------

def once(state, res, head):
    """1 ブロック分を見る。"""
    t0 = time.time()
    dead = {tuple(x) for x in state.get("dead", [])}
    unread = set()
    opens = look([x for x in state["ids"] if tuple(x) not in dead], unread=unread)
    eps = state.setdefault("episodes", [])
    now = {(VAULTS[k][0], i) for k, i, _ in opens} | unread      # 12-27：読めなかった金庫は終わりにしない（次に読めたとき、同じ機会を新しく数えて依頼も出し直していた）
    for e in eps:
        if "gone_block" not in e and (e["vault"], e["id"]) not in now:
            e["gone_block"] = head
    big = [o for o in opens if o[2] >= MIN_COST]
    res.update({"head": head, "open_now": len(opens), "big_now": len(big)})
    positive = 0
    if big:
        avax_usd, reserves = market()
        gas_price = int(rpc("eth_gasPrice", []), 16)
        res["avax_usd"] = round(avax_usd, 2)
    for k, i, cost in big[:MAX_TRY]:
        res["opportunities"] += 1
        row, p = best_of(k, i, cost, avax_usd, reserves, gas_price)
        if row is None:
            fail(res, p)
            continue
        if not res.get("candidate") or row["net_usd"] > res["candidate"]["net_usd"]:
            res["candidate"] = row
        if row["net_usd"] < MIN_NET_USD:
            fail(res, "sim_negative" if row["net_usd"] <= 0 else "dust_skipped")
            continue
        positive += 1
        ep = next((e for e in eps if e["vault"] == VAULTS[k][0] and e["id"] == i and "gone_block" not in e), None)
        # 同じ機会は、利益が 1 割以上増えるか RESEND_BLOCKS たつまで出し直さない（重なるとリバートのガス代になる）
        if ep is None or row["net_usd"] > 1.1 * ep["sent_net"] or head - ep["sent_block"] >= RESEND_BLOCKS:
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"QiDao の清算 {VAULTS[k][0][:10]} の {i} 番 純益 {row['net_usd']:.2f} ドル",
                                                  "data": "0x" + take_data(k, i, p, min_profit_for(row)).hex()})
            if ep:
                ep.update({"sent_net": row["net_usd"], "sent_block": head})
        if ep is None:                         # 続いている同じ機会は 1 回だけ数える
            eps.append({"vault": VAULTS[k][0], "id": i, "block": head, "net_usd": row["net_usd"], "sent_net": row["net_usd"], "sent_block": head})
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + row["net_usd"], 4)
    if not big:
        fail(res, "no_opportunity")
    state["episodes"] = [e for e in eps if "gone_block" not in e or head - e["gone_block"] < 5000][-60:]
    res.update({"sim_positive_now": positive, "decide_sec": round(time.time() - t0, 2)})


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    if "ids" not in state or t0 - state.get("list_t", 0) > LIST_EVERY_SEC:
        done = load(state)
        res["ids_read"] = state["ids_all"] if done else state["scan"]["pos"]
        if "ids" not in state:                 # 初めての一覧がまだ途中。読み直しの途中なら、前の一覧で見続ける
            res.update({"head": head, "listing": 1, "sec": round(time.time() - t0, 2)})
            return
    if t0 - state.get("near_t", 0) > NEAR_EVERY_SEC:
        nearest(state)
    res.update({"debtors": len(state["ids"]), "debt_mai": state["debt_mai"], "near": state["near"], "dead_n": len(state.get("dead", [])), "looks": 0})
    while True:
        once(state, res, head)
        res["looks"] += 1
        if res.get("intents") or not (res["big_now"] or (state["near"] and state["near"][0][0] < NEAR)):
            break                              # 依頼が出たらすぐ渡す。割れそうな金庫が無い静かな時は 1 回だけ見る
        new = head
        while time.time() - t0 < WATCH_SEC and new == head:
            time.sleep(0.5)
            new = int(rpc("eth_blockNumber", []), 16)
        if new == head:
            break
        head = new
    if not res.get("intents"):
        study(state, res, head)
    res.update({"race_cum": state.get("race_cum"), "replay_cum": state.get("replay_cum"), "last_takes": (state.get("takes") or [])[-5:],
                "last_episodes": state.get("episodes", [])[-3:], "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# QiDaoLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610060575f3560e01c80633fc8cef3146100645780637a4e4ecf146100945780638da5cb5b146100a9578063bcead63e146100bb578063f04f2707146100ce578063fb79c438146100e1575b5f80fd5b600254610077906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100a76100a2366004611005565b610102565b005b5f54610077906001600160a01b031681565b600154610077906001600160a01b031681565b6100a76100dc366004611077565b610147565b6100f46100ef36600461115c565b6103a2565b60405190815260200161008b565b5f546001600160a01b0316331461012c576040516330cd747160e01b815260040160405180910390fd5b5f546101439083906001600160a01b03168361078b565b5050565b6001546001600160a01b0316331415806101645750600354600114155b1561018257604051630d84beff60e31b815260040160405180910390fd5b6001871415806101ca57506002546001600160a01b031688885f816101a9576101a9611194565b90506020020160208101906101be91906111a8565b6001600160a01b031614155b156101e857604051630d84beff60e31b815260040160405180910390fd5b5f84845f8181106101fb576101fb611194565b9050602002013587875f81811061021457610214611194565b9050602002013561022591906111de565b90505f6102348385018561134b565b90505f815f01516001600160a01b031663d8dfeb456040518163ffffffff1660e01b8152600401602060405180830381865afa158015610276573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061029a9190611404565b90505f6102a78383610880565b90505f5b8360c0015151811015610310576102e08460c0015182815181106102d1576102d1611194565b60200260200101518484610b4c565b91508360c0015181815181106102f8576102f8611194565b602090810291909101810151015192506001016102ab565b506002546001600160a01b0383811691161461033f5760405163c4c321d160e01b815260040160405180910390fd5b5f61034983610c15565b90508481101561037b5760405163ba0e3cc360e01b815260048101829052602481018690526044015b60405180910390fd5b6001546103939084906001600160a01b03168761078b565b50505050505050505050505050565b5f80546001600160a01b031633146103cd576040516330cd747160e01b815260040160405180910390fd5b600354156103ee57604051633ef3337560e01b815260040160405180910390fd5b60016003556002546001600160a01b03165f61040d60208601866111a8565b6001600160a01b031663570b2b846040518163ffffffff1660e01b8152600401602060405180830381865afa158015610448573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061046c9190611404565b90505f61047c60208701876111a8565b6001600160a01b031663d8dfeb456040518163ffffffff1660e01b8152600401602060405180830381865afa1580156104b7573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104db9190611404565b90505f6104e784610c15565b90505f6104f384610c15565b90505f6104ff84610c15565b6040805160018082528183019092529192505f91906020808301908036833750506040805160018082528183019092529293505f92915060208083019080368337019050509050878b60a00135835f8151811061055e5761055e611194565b60200260200101835f8151811061057757610577611194565b6020026020010182815250826001600160a01b03166001600160a01b0316815250505060015f9054906101000a90046001600160a01b03166001600160a01b0316635c38449e3084848f6040516020016105d191906114c3565b6040516020818303038152906040526040518563ffffffff1660e01b81526004016105ff94939291906115a1565b5f604051808303815f87803b158015610616575f80fd5b505af1158015610628573d5f803e3d5ffd5b505050505f61063689610c15565b9050858111610645575f61064f565b61064f8682611646565b99508a8a108061065d575089155b156106855760405163c7cdcdad60e01b8152600481018b9052602481018c9052604401610372565b8461068f89610c15565b11156106d45787856106a08a610c15565b6106aa9190611646565b604051634f6f40a360e01b81526001600160a01b0390921660048301526024820152604401610372565b886001600160a01b0316876001600160a01b0316141580156106fd5750836106fb88610c15565b115b1561070d5786846106a089610c15565b5f600381905554610729908a906001600160a01b03168361078b565b60208c0180359061073a908e6111a8565b6001600160a01b03167ff25ffbdbb245ede7458d6aacfc7c294f48f80d42bbceb2bb32cee106bcccda468c60405161077491815260200190565b60405180910390a350505050505050505092915050565b6040516001600160a01b038381166024830152604482018390525f91829186169063a9059cbb906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b0383818316178352505050506040516107ef9190611659565b5f604051808303815f865af19150503d805f8114610828576040519150601f19603f3d011682016040523d82523d5f602084013e61082d565b606091505b509150915081158061085b575080511580159061085b5750808060200190518101906108599190611674565b155b1561087957604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b5f80835f015190505f816001600160a01b031663570b2b846040518163ffffffff1660e01b8152600401602060405180830381865afa1580156108c5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108e99190611404565b90505f6108f582610c15565b90505f836001600160a01b03166311b4a83288602001516040518263ffffffff1660e01b815260040161092a91815260200190565b602060405180830381865afa158015610945573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610969919061168f565b9050805f0361098b57604051636ef5bcdd60e11b815260040160405180910390fd5b6109a1878461099c6103e8856111de565b610c7d565b5f6109ab87610c15565b88519091506109c79085906109c26103e8866111de565b610faf565b876040015115610a37576020880151604051634a96643560e11b815260048101919091525f60248201526001600160a01b0386169063952cc86a906044015f604051808303815f87803b158015610a1c575f80fd5b505af1158015610a2e573d5f803e3d5ffd5b50505050610a93565b602088015160405163486785dd60e11b815260048101919091526001600160a01b038616906390cf0bba906024015f604051808303815f87803b158015610a7c575f80fd5b505af1158015610a8e573d5f803e3d5ffd5b505050505b610aa184895f01515f610faf565b846001600160a01b031663cf41d6f86040518163ffffffff1660e01b81526004015f604051808303815f87803b158015610ad9575f80fd5b505af1158015610aeb573d5f803e3d5ffd5b505050505f83610afa86610c15565b610b049190611646565b90505f81118015610b1757506103e88111155b15610b2957610b298561dead8361078b565b81610b3389610c15565b610b3d9190611646565b96505050505050505b92915050565b5f811580610b6f5750826001600160a01b031684602001516001600160a01b0316145b15610b8d5760405163c4c321d160e01b815260040160405180910390fd5b5f610b9b8560200151610c15565b8551604051632e1a7d4d60e01b8152600481018690529192506001600160a01b031690632e1a7d4d906024015f604051808303815f87803b158015610bde575f80fd5b505af1158015610bf0573d5f803e3d5ffd5b5050505080610c028660200151610c15565b610c0c9190611646565b95945050505050565b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610c59573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b46919061168f565b5f836060015190505f836001600160a01b0316826001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610ccc573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cf09190611404565b6001600160a01b03161490505f81610d6757826001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d3e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d629190611404565b610dc7565b826001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610da3573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dc79190611404565b90505f80846001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610e07573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2b91906116a6565b50915091505f8085610e3e578383610e41565b82845b915091508088101580610e5a57506127108a6080015110155b15610e785760405163c4c321d160e01b815260040160405180910390fd5b5f610e838983611646565b610e8d848b6116d1565b610e9791906116e8565b610ea29060016111de565b90505f8b60800151612710610eb79190611646565b610ec3836127106116d1565b610ecd91906116e8565b610ed89060026111de565b6002549091506001600160a01b03888116911614610f095760405163c4c321d160e01b815260040160405180910390fd5b610f14878a8361078b565b886001600160a01b031663022c0d9f89610f2e575f610f30565b8b5b8a610f3b578c610f3d565b5f5b6040516001600160e01b031960e085901b16815260048101929092526024820152306044820152608060648201525f608482015260a4015f604051808303815f87803b158015610f8b575f80fd5b505af1158015610f9d573d5f803e3d5ffd5b50505050505050505050505050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063095ea7b3906064016107b6565b6001600160a01b0381168114610ff2575f80fd5b50565b803561100081610fde565b919050565b5f8060408385031215611016575f80fd5b823561102181610fde565b946020939093013593505050565b5f8083601f84011261103f575f80fd5b50813567ffffffffffffffff811115611056575f80fd5b6020830191508360208260051b8501011115611070575f80fd5b9250929050565b5f805f805f805f806080898b03121561108e575f80fd5b883567ffffffffffffffff808211156110a5575f80fd5b6110b18c838d0161102f565b909a50985060208b01359150808211156110c9575f80fd5b6110d58c838d0161102f565b909850965060408b01359150808211156110ed575f80fd5b6110f98c838d0161102f565b909650945060608b0135915080821115611111575f80fd5b818b0191508b601f830112611124575f80fd5b813581811115611132575f80fd5b8c6020828501011115611143575f80fd5b6020830194508093505050509295985092959890939650565b5f806040838503121561116d575f80fd5b823567ffffffffffffffff811115611183575f80fd5b830160e08186031215611021575f80fd5b634e487b7160e01b5f52603260045260245ffd5b5f602082840312156111b8575f80fd5b81356111c381610fde565b9392505050565b634e487b7160e01b5f52601160045260245ffd5b80820180821115610b4657610b466111ca565b634e487b7160e01b5f52604160045260245ffd5b6040805190810167ffffffffffffffff81118282101715611228576112286111f1565b60405290565b60405160e0810167ffffffffffffffff81118282101715611228576112286111f1565b604051601f8201601f1916810167ffffffffffffffff8111828210171561127a5761127a6111f1565b604052919050565b8015158114610ff2575f80fd5b803561100081611282565b5f82601f8301126112a9575f80fd5b8135602067ffffffffffffffff8211156112c5576112c56111f1565b6112d3818360051b01611251565b82815260069290921b840181019181810190868411156112f1575f80fd5b8286015b84811015611340576040818903121561130c575f80fd5b611314611205565b813561131f81610fde565b81528185013561132e81610fde565b818601528352918301916040016112f5565b509695505050505050565b5f6020828403121561135b575f80fd5b813567ffffffffffffffff80821115611372575f80fd5b9083019060e08286031215611385575f80fd5b61138d61122e565b61139683610ff5565b8152602083013560208201526113ae6040840161128f565b60408201526113bf60608401610ff5565b60608201526080830135608082015260a083013560a082015260c0830135828111156113e9575f80fd5b6113f58782860161129a565b60c08301525095945050505050565b5f60208284031215611414575f80fd5b81516111c381610fde565b5f808335601e19843603018112611434575f80fd5b830160208101925035905067ffffffffffffffff811115611453575f80fd5b8060061b3603821315611070575f80fd5b8183525f60208085019450825f5b858110156114b857813561148581610fde565b6001600160a01b03908116885282840135906114a082610fde565b16878401526040968701969190910190600101611472565b509495945050505050565b602081525f82356114d381610fde565b60018060a01b03808216602085015260208501356040850152604085013591506114fc82611282565b81151560608501526060850135915061151482610fde565b80821660808501525050608083013560a083015260a083013560c083015261153f60c084018461141f565b60e080850152610c0c61010085018284611464565b5f5b8381101561156e578181015183820152602001611556565b50505f910152565b5f815180845261158d816020860160208601611554565b601f01601f19169290920160200192915050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b818110156115ee5785518516835294830194918301916001016115d0565b505085810360408701528751808252908201935091508087015f5b8381101561162557815185529382019390820190600101611609565b50505050828103606084015261163b8185611576565b979650505050505050565b81810381811115610b4657610b466111ca565b5f825161166a818460208701611554565b9190910192915050565b5f60208284031215611684575f80fd5b81516111c381611282565b5f6020828403121561169f575f80fd5b5051919050565b5f805f606084860312156116b8575f80fd5b8351925060208401519150604084015190509250925092565b8082028115828204841417610b4657610b466111ca565b5f8261170257634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220f36113550a3d851eb6fefb2aa3a403774de6d3ea90b6aa6888c457510caf032e64736f6c63430008180033"

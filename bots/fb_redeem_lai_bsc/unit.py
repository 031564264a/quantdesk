"""fb_redeem_lai_bsc：BSC の Liquity v1 型 TroveManager 0x6fae359e…47ec の「償還の裁定」（LAI が額面より安いときだけ）。paper。

作り手：稼ぎ手（earner-pc、2026-12-22）。実資金なし・送信なし・鍵なし。
まねた相手（12-22 22:00 に公開 RPC の受領書で確かめた。tools/rpc_quick.py）：
  0x0000000000ca71457bf50a9abea888ee650a89ce（契約 0x000000000093c087816cc8565178a60f39c2c3d2）
    取引 0x24764f150fa8e25cb9021895b591fdf38a790891c5d7f104cbde8a82ff70f6f0（ブロック 139,973,699・位置 1）：
    PancakeSwap v2 のペア 0x6812e830…5e24 から 20 LAI を受け取り、TroveManager.redeemCollateral で 0.045037 BNB に替え、0.041950 WBNB を払い、
    0.003087 BNB が残った（プロトコルの値段 439.22 ドルで 約 1.36 ドル。ガス 0.0000407 BNB）。
  0xd980f56851398ff33014ebf85ae5fdaaca1e53ef（契約 0x81d356c103ab00e164ae5cdf5509a3b5f67de62e）
    取引 0xcda989edb816b04ca24f30f6e12ab34f9dcfc5a344a99bd187acb7ed26f83b82（ブロック 139,987,494）：1.5 LAI、残り 0.0000262 BNB。台帳で 7 日に 5 回。
速さを競わない根拠：最初の取引の前、ペアの残高（0.5759 WBNB・295.25 LAI）は少なくともブロック 139,000,000 から変わらず、
  プロトコルの値段は 422〜449 ドルだった ＝ 1 LAI が 0.82〜0.88 ドルのまま約 97 万ブロック、誰も取っていなかった。
仕組み：ペアの値段は誰かが売買するまで BNB 建てで止まっている。BNB が下がると LAI のドル建ての買値が額面（1 − 手数料）を下回り、差が開く。
やること（1 回 = 60 秒ごと）：
  1. ペアの残高・プロトコルの値段・償還の手数料・Trove の並びを読む（eth_call 2〜3 本）。
  2. 利益（受け取る BNB − 払う WBNB − 借りる手数料）がいちばん大きい量を式で選ぶ。マイナスならそこで終わる（差だけ記録）。
  3. プラスなら、本番で送るのと同じ取引（PairRedeemArb.redeem、live/Contract.sol、未デプロイ）を state override で eth_call する。
  4. ガス後プラスなら positive に数え（同じ機会は 1 回だけ）、本番の依頼（intents）を出す。
  5. TroveManager の Redemption のログを読み、相手が取ったとき、こちらが先に見ていたか（won_race / lost_race / unknown）を記録する。
利益は WBNB そのもので数える。ドルにするのはガス代と比べるためだけ。割り込み（サンドイッチ・フロントラン）はしない。未確定の取引は見ない。
自己完結（ほかの bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_redeem_lai_bsc"
CHAIN = "bsc"
RELAY = "http://127.0.0.1:8545/paper/bsc"

TROVE_MANAGER = "0x6fae359ed9e6a4eba8943010f001cd4b0c6547ec"
STABLE = "0xca78eaae9378288b8bc281e29d0c3202781b44be"     # LAI（TroveManager.lusdToken()）
SORTED = "0xe953661ac1f4f8980ed83f2cd0184e5d30d6c952"     # sortedTroves()
FEED = "0xd37665f49bb19e32fbb3a90c80cbd6d2179cf4c5"       # priceFeed()
PAIR = "0x6812e8306e6379a6216a3e70441774e6d5d55e24"       # PancakeSwap v2 WBNB/LAI（token0 = WBNB、factory 0xca143ce3…）
PAIR_FEE_BPS = 25
WNATIVE = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"
LENDER = "0x47a90a2d92a8367a91efa1906bfc8c1e05bf10c4"     # Uniswap v3 USDT/WBNB 0.01%（12-22 の WBNB 残高 約 668）
LENDER_FEE_PPM = 100                                      # flash の手数料（100 万分の 1）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
EARNERS = ("0x0000000000ca71457bf50a9abea888ee650a89ce", "0xd980f56851398ff33014ebf85ae5fdaaca1e53ef")

DRY_ADDR = "0x00000000000000000000000000000000000fb1a1"   # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"  # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

E18 = 10 ** 18
WALK = 4                  # 償還の順に読む Trove の数
MAX_ITER = 10
MAX_FEE = E18             # maxFeePercentage。損は契約の「WBNB が増えなければ取り消し」で止める
MIN_LOT = E18 // 10       # 0.1 LAI 未満は見ない
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 500, 100, 3, 5      # 12-22：2,000 では中継が 30 秒で時間切れ（BSC は 10 分で約 1,340 ブロック）
FWD_START = 2_000
LOG_REGROW_SEC = 3600     # 12-27：縮めたログの幅を、倍に戻して試すまでの間（前は縮むだけだった）
STUDY_EVERY_SEC = 600     # 相手の償還のログを読む間隔
EPISODE_GAP_SEC = 600
GAS_FALLBACK = 600_000
SIM_GAS = 3_000_000

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_REDEMPTION = "0x" + kec(b"Redemption(uint256,uint256,uint256,uint256)").hex()
PLAN = "(address,address,uint256,address,address,uint256,address,address,address,uint256,uint256,uint256)"
S_REDEEM = sel("redeem(" + PLAN + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_RESERVES, S_FETCH = sel("getReserves()"), sel("fetchPrice()")
S_RATE, S_DEBT = sel("getRedemptionRateWithDecay()"), sel("getEntireSystemDebt()")
S_MCR, S_GAS_COMP, S_MIN_NET = sel("MCR()"), sel("LUSD_GAS_COMPENSATION()"), sel("MIN_NET_DEBT()")
S_GETLAST, S_GETPREV = sel("getLast()"), sel("getPrev(address)")
S_ICR, S_DEBTCOLL = sel("getCurrentICR(address,uint256)"), sel("getEntireDebtAndColl(address)")
REVERT_KIND = {
    "0x" + sel("RepayShort(uint256,uint256)").hex(): ("sim_revert_swap", "RepayShort"),
    "0x" + sel("RedeemShort(uint256,uint256)").hex(): ("sim_revert_protocol", "RedeemShort"),
    "0x" + sel("BadPlan()").hex(): ("sim_revert_route", "BadPlan"),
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
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def aggregate_data(calls):
    return S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls]])


def read_many(calls):
    """まとめて読む。→ [bytes か None]"""
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + aggregate_data(calls).hex()}, "latest"])
    return [bytes(r) if ok and len(r) >= 32 else None for ok, r in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。プロトコルの require の文はそのまま。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    if d[:10] == "0x08c379a0":
        try:
            return "sim_revert_protocol", "req:" + decode(["string"], bytes.fromhex(d[10:]))[0][:60]
        except Exception:  # noqa: BLE001
            return "sim_revert_protocol", "req:?"
    if "revert" in str(e).lower() or d:
        return "sim_revert_protocol", d[:10] if len(d) >= 10 else "revert_no_data"
    return rpc_kind(e), "rpc"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 計算（通信なし） ----------

def pay_for(r_stable, r_native, out):
    """ステーブルを out 買うのに払う WBNB（契約の _payFor と同じ式）。"""
    if out <= 0 or out >= r_stable:
        return None
    return r_native * out * 10000 // ((r_stable - out) * (10000 - PAIR_FEE_BPS)) + 1


def flash_fee(pay):
    return (pay * LENDER_FEE_PPM + 999_999) // 1_000_000


def redeem_out(amount, price, rate, debt):
    """amount を償還して受け取る native の見込み（Liquity v1：手数料 ＝ いまの率 ＋ 償還額 ÷ 全体の負債 ÷ 2）。"""
    gross = amount * E18 // price
    fee = min(E18, rate + (amount * E18 // debt) // 2) if debt > 0 else E18
    return gross - gross * fee // E18


def est_profit(amount, s):
    pay = pay_for(s["r_stable"], s["r_native"], amount)
    if pay is None:
        return None
    return redeem_out(amount, s["price"], s["rate"], s["debt"]) - pay - flash_fee(pay)


def best_amount(s, cap):
    """利益がいちばん大きい量（山が 1 つの形なので 3 分探索）。→ (量, 利益の見込み)"""
    lo, hi = MIN_LOT, min(cap, s["r_stable"] * 9 // 10)
    if hi <= lo:
        return 0, None
    while hi - lo > E18 // 1000:
        a, b = lo + (hi - lo) // 3, hi - (hi - lo) // 3
        if est_profit(a, s) < est_profit(b, s):
            lo = a
        else:
            hi = b
    x = (lo + hi) // 2
    return x, est_profit(x, s)


def edge_bps(s):
    """ごく小さい量での利ざや（bps）。プラスなら差が開いている。"""
    p = est_profit(MIN_LOT, s)
    return None if p is None else round(p * 10000 / (MIN_LOT * E18 // s["price"]), 1)


def plan_hints(tail, price, amount, s):
    """Liquity v1 の HintHelpers と同じ式。tail は担保率の低い順。→ {first, upper, lower, nicr, amount} か None"""
    i = 0
    while i < len(tail) and tail[i]["icr"] < s["mcr"]:
        i += 1
    if i >= len(tail) or price <= 0 or amount <= 0:
        return None
    out = {"first": tail[i]["addr"], "upper": ZERO, "lower": ZERO, "nicr": 0}
    remaining = amount
    while i < len(tail) and remaining > 0:
        t = tail[i]
        net = t["debt"] - s["gas_comp"]
        if net <= 0:
            break
        if net > remaining:
            if net > s["min_net"]:
                lot = min(remaining, net - s["min_net"])
                coll, debt = t["coll"] - lot * E18 // price, t["debt"] - lot
                if coll <= 0 or debt <= 0:
                    return None
                out["nicr"] = coll * 10 ** 20 // debt
                out["upper"] = out["lower"] = tail[i + 1]["addr"] if i + 1 < len(tail) else ZERO
                remaining -= lot
            break
        remaining -= net
        i += 1
    out["amount"] = amount - remaining
    return out if out["amount"] > 0 else None


def cap_of(tail, s):
    """読めた Trove から償還できる量の上限。最後の 1 つは閉じられないので、その 1 つは最小の負債まで。"""
    ok = [t for t in tail if t["icr"] >= s["mcr"]]
    if not ok:
        return 0
    return sum(max(0, t["debt"] - s["gas_comp"]) for t in ok[:-1]) + max(0, ok[-1]["debt"] - s["gas_comp"] - s["min_net"])


def redeem_data(hints, min_profit=1):
    """本番で送るのと同じ calldata。"""
    plan = (LENDER, PAIR, PAIR_FEE_BPS, TROVE_MANAGER, STABLE, hints["amount"], hints["first"], hints["upper"], hints["lower"],
            hints["nicr"], MAX_ITER, MAX_FEE)
    return S_REDEEM + encode([PLAN, "uint256"], [plan, min_profit])


def dry_override(owner=DRY_OWNER):
    """未デプロイの契約を仮のアドレスに置く state override（owner・weth は slot 0・1）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {"0x" + "0" * 64: word(owner), "0x" + "0" * 63 + "1": word(WNATIVE)}}}


def min_profit_for(profit, cost_native):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, cost_native * 3 // 2)))


# ---------- 読む ----------

STATE_CALLS = [(PAIR, S_RESERVES), (FEED, S_FETCH), (TROVE_MANAGER, S_RATE), (TROVE_MANAGER, S_DEBT), (TROVE_MANAGER, S_MCR),
               (TROVE_MANAGER, S_GAS_COMP), (TROVE_MANAGER, S_MIN_NET), (SORTED, S_GETLAST)]


def parse_state(r):
    """STATE_CALLS の答え → 状態。どれか読めなければ None。token0 が WBNB（アドレスの小さい方）のペアだけ。"""
    if any(x is None for x in r):
        return None
    r0, r1 = word_int(r[0], 0), word_int(r[0], 1)
    r_native, r_stable = (r0, r1) if WNATIVE < STABLE else (r1, r0)
    s = {"r_native": r_native, "r_stable": r_stable, "price": word_int(r[1]), "rate": word_int(r[2]), "debt": word_int(r[3]),
         "mcr": word_int(r[4]), "gas_comp": word_int(r[5]), "min_net": word_int(r[6]), "last": word_addr(r[7])}
    return s if s["price"] > 0 and r_native > 0 and r_stable > 0 else None


def trove_calls(addr, price):
    return [(SORTED, S_GETPREV + encode(["address"], [addr])), (TROVE_MANAGER, S_ICR + encode(["address", "uint256"], [addr, price])),
            (TROVE_MANAGER, S_DEBTCOLL + encode(["address"], [addr]))]


def read_tail(s):
    out, cur = [], s["last"]
    for _ in range(WALK):
        if cur == ZERO:
            break
        r = read_many(trove_calls(cur, s["price"]))
        if any(x is None for x in r):
            s["cut"] = True          # 12-27：ここから先が読めなかっただけ（余地が無いのとは違う）
            break
        out.append({"addr": cur, "icr": word_int(r[1]), "debt": word_int(r[2], 0), "coll": word_int(r[2], 1)})
        cur = word_addr(r[0])
    return out


def scan(state, head, res):
    """TroveManager の Redemption のログを新しい側へ読む。→ 取引ごとの [(ブロック, 取引)]"""
    tip = max(0, head - LOG_LAG)
    state.setdefault("fwd", max(0, tip - FWD_START))
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    if chunk < LOG_CHUNK and time.time() - state.get("chunk_t", 0) >= LOG_REGROW_SEC:
        chunk = min(LOG_CHUNK, chunk * 2)
        state.update(chunk=chunk, chunk_t=time.time())
    got, ok = {}, True
    for _ in range(FWD_CHUNKS):
        frm, to = state["fwd"], min(state["fwd"] + chunk - 1, tip)
        if frm > to:
            break
        try:
            logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": TROVE_MANAGER, "topics": [T_REDEMPTION]}], 10) or []
        except Exception as e:  # noqa: BLE001
            k = rpc_kind(e)
            fail(res, k, "logs:" + str(e)[:120])
            if k == "rpc_range" or "timed out" in str(e).lower():
                state.update(chunk=max(MIN_CHUNK, chunk // 2), chunk_t=time.time())
            ok = False
            break
        for lg in logs:
            got[lg["transactionHash"]] = int(lg["blockNumber"], 16)
        state["fwd"] = to + 1
    # 12-27：幅が 100 まで縮むと 10 分に 500 ブロックしか進めず、約 1,340 に追いつけない。遅れを残し、遅れている間は次の回も続きを読む（失敗した回は間隔を空ける）
    state["log_behind"] = max(0, tip + 1 - state["fwd"])
    state["log_more"] = ok and state["log_behind"] > 0
    state["seen_n"] = state.get("seen_n", 0) + len(got)
    return sorted((b, h) for h, b in got.items())


def judge_races(state, events, res):
    """相手の償還と見比べる。先にガス後プラスを見ていた → won、見張っていたのに見ていなかった → lost、見張る前 → unknown。
    lost には、LAI を持っている人の手持ちの償還（裁定でない）も混ざる。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for blk, tx in events:
        eps = [e for e in state.get("episodes", []) if e["block"] < blk <= e.get("gone_block", blk)]
        if eps:
            k = "won_race"
            state["won"] = (state.get("won") or [])[-9:] + [{"our_block": eps[-1]["block"], "their_block": blk, "their_tx": tx, "our_net_usd": eps[-1]["net_usd"]}]
        elif 0 < state.get("first_block", 0) < blk:
            k = "lost_race"
            fail(res, "race_lost")
        else:
            k = "unknown"
        cum[k] += 1


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    res.update({"head": head, "sim_positive_now": 0, "best_edge_bps": state.get("best_edge_bps")})
    state.setdefault("first_block", head)
    if t0 - state.get("study_t", 0) >= STUDY_EVERY_SEC or state.get("log_more"):
        state["study_t"] = t0
        judge_races(state, scan(state, head, res), res)
    res.update({"redemptions_seen": state.get("seen_n", 0), "log_behind": state.get("log_behind", 0), "race_cum": state.get("race_cum"), "won_examples": (state.get("won") or [])[-3:]})
    s = parse_state(read_many(STATE_CALLS))
    if s is None:
        fail(res, "no_opportunity", "TroveManager かペアが読めない")
        return
    edge = edge_bps(s)
    if edge is not None and (state.get("best_edge_bps") is None or edge > state["best_edge_bps"]):
        state["best_edge_bps"] = edge
    res.update({"edge_bps": edge, "best_edge_bps": state.get("best_edge_bps"), "price": round(s["price"] / E18, 2), "redeem_fee_bps": round(s["rate"] / 1e14, 1),
                "stable_px": round(s["r_native"] / s["r_stable"] * s["price"] / E18, 4), "pair": [round(s["r_native"] / E18, 4), round(s["r_stable"] / E18, 2)],
                # この値段まで BNB が下がれば差が開く（ペアの残高と手数料が今のままなら）
                "opens_below_usd": round(s["price"] / E18 * (1 + (edge or 0) / 10000), 2)})
    live = False
    if edge is None or edge <= 0:
        fail(res, "no_opportunity")
    else:
        live = attempt(state, res, s, head, t0)
    eps = state.setdefault("episodes", [])
    if eps and live is False:                # 12-27：None（読めなかった）では、消えたと決めない
        eps[-1].setdefault("gone_block", head)
    state["episodes"] = eps[-20:]
    res["open_episodes"] = [e for e in state["episodes"] if "gone_block" not in e]
    res["last_episodes"] = state["episodes"][-3:]
    res["sec"] = round(time.time() - t0, 2)


def attempt(state, res, s, head, t0):
    """差が開いているとき：量を選び、本番と同じ取引を試算する。ガス後プラスなら True、違えば False、読めなくて分からないときは None。"""
    tail = read_tail(s)
    res["tail"] = [{"trove": t["addr"], "icr_pct": round(t["icr"] / 1e16, 1), "debt": round(t["debt"] / E18, 2)} for t in tail]
    amount, est = best_amount(s, cap_of(tail, s))
    hints = plan_hints(tail, s["price"], amount, s) if amount else None
    if not hints or not est or est <= 0:
        if s.get("cut"):
            fail(res, "rpc_denied", "Trove の並びが途中から読めない")
            return None
        fail(res, "no_opportunity", "償還できる量が無い")
        return False
    res["opportunities"] += 1
    row = {"amount": round(hints["amount"] / E18, 4), "est_bnb": round(est / E18, 8)}
    res["candidate"] = row
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + redeem_data(hints).hex()}
    try:
        profit = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), "latest", dry_override()]), 16)
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        row["result"] = name
        fail(res, kind, name)
        return None if kind.startswith("rpc_") else False
    try:
        gas = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas = GAS_FALLBACK
    gp = int(rpc("eth_gasPrice", []), 16)
    if gp <= 0:                              # 12-27：0 は読めなかった値。ガス代 0 の黒字として数えない・依頼を出さない
        fail(res, "price_unreliable", "ガス単価が 0")
        return None
    cost = gas * gp
    usd = s["price"] / E18 / E18
    net = (profit - cost) * usd
    row.update({"result": "sim_ok", "profit_bnb": round(profit / E18, 8), "gas": gas, "gas_usd": round(cost * usd, 6), "net_usd": round(net, 6)})
    if net <= 0:
        fail(res, "sim_negative")
        return False
    res["sim_positive_now"] = 1
    # 本番の依頼。送り先は送る係（固定のプログラム）がデプロイした契約に決まる。minProfit に届かなければ契約が取り消す
    res.setdefault("intents", []).append({"chain": CHAIN, "why": f"償還 {row['amount']:.2f} LAI 純益 {net:.4f} ドル",
                                          "data": "0x" + redeem_data(hints, min_profit_for(profit, cost)).hex()})
    eps = state.setdefault("episodes", [])
    # 12-27：間は、最後にプラスを見た時から測る（前は始まりから測り、10 分より長く続いた機会が 1 回欠けただけで、新しい機会として二重に数えた）
    if eps and "gone_block" in eps[-1] and t0 - eps[-1].get("last", eps[-1]["t"]) <= EPISODE_GAP_SEC:
        eps[-1].pop("gone_block")            # 少し消えて戻っただけ：同じ機会
    if not eps or "gone_block" in eps[-1]:   # 同じ機会は 1 回だけ数える
        eps.append({"block": head, "t": int(t0), "net_usd": round(net, 6)})
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    eps[-1]["last"] = int(t0)
    return True


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# PairRedeemArb の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x60806040526004361061004c575f3560e01c80633fc8cef3146100575780637a4e4ecf146100935780638da5cb5b146100b4578063a4f91d01146100d2578063e9cbafb0146100ff575f80fd5b3661005357005b5f80fd5b348015610062575f80fd5b50600154610076906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b34801561009e575f80fd5b506100b26100ad366004610d0e565b61011e565b005b3480156100bf575f80fd5b505f54610076906001600160a01b031681565b3480156100dd575f80fd5b506100f16100ec366004610d38565b610163565b60405190815260200161008a565b34801561010a575f80fd5b506100b2610119366004610d67565b6105fa565b5f546001600160a01b03163314610148576040516330cd747160e01b815260040160405180910390fd5b5f5461015f9083906001600160a01b031683610ae2565b5050565b5f80546001600160a01b0316331461018e576040516330cd747160e01b815260040160405180910390fd5b6002546001600160a01b0316156101b857604051633ef3337560e01b815260040160405180910390fd5b6001546001600160a01b031660a084013515806101f557506001600160a01b0381166101ea60a0860160808701610de0565b6001600160a01b0316145b8061021757505f61020c6040860160208701610de0565b6001600160a01b0316145b8061023657505f61022b6020860186610de0565b6001600160a01b0316145b8061026d575061024c6040850160208601610de0565b6001600160a01b03166102626020860186610de0565b6001600160a01b0316145b8061027e5750612710846040013510155b1561029c57604051632171b80b60e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156102e0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103049190610e02565b90505f6001600160a01b03831661032160a0880160808901610de0565b6001600160a01b03161090505f6103516103416040890160208a01610de0565b8860400135848a60a00135610bce565b90505f6001600160a01b03851661036b60208a018a610de0565b6001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa1580156103a6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103ca9190610e19565b6001600160a01b03161490506103e36020890189610de0565b600280546001600160a01b0319166001600160a01b03929092169190911790556104106020890189610de0565b6001600160a01b031663490e6cbc308361042a575f61042c565b845b846104375785610439565b5f5b8c898860405160200161044e93929190610e34565b6040516020818303038152906040526040518563ffffffff1660e01b815260040161047c9493929190610f5d565b5f604051808303815f87803b158015610493575f80fd5b505af11580156104a5573d5f803e3d5ffd5b5050600280546001600160a01b031916905550506040516370a0823160e01b81523060048201525f906001600160a01b038716906370a0823190602401602060405180830381865afa1580156104fd573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105219190610e02565b9050848111610530575f61053a565b61053a8582610fc0565b965086158061054857508787105b156105755760405163c7cdcdad60e01b815260048101889052602481018990526044015b60405180910390fd5b5f5461058c9087906001600160a01b031683610ae2565b61059c60808a0160608b01610de0565b6040805160a08c01358152602081018690529081018990526001600160a01b0391909116907f484c40561359f3e3b8be9101897f8680aa82fbe1df9fd9038e0dbc62840326469060600160405180910390a250505050505092915050565b6002546001600160a01b03163314158061061d57506002546001600160a01b0316155b1561063b57604051630d84beff60e31b815260040160405180910390fd5b5f808061064a8486018661100f565b60015460808401516040516370a0823160e01b81523060048201529497509295509093506001600160a01b03908116925f9291909116906370a0823190602401602060405180830381865afa1580156106a5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106c99190610e02565b90506106da82866020015185610ae2565b5f826001600160a01b031686608001516001600160a01b031610905085602001516001600160a01b031663022c0d9f82610714575f61071a565b8760a001515b83610729578860a0015161072b565b5f5b6040516001600160e01b031960e085901b16815260048101929092526024820152306044820152608060648201525f608482015260a4015f604051808303815f87803b158015610779575f80fd5b505af115801561078b573d5f803e3d5ffd5b5050505060808601516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156107d7573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107fb9190610e02565b90508660a001518361080d91906110f9565b81101561084757808760a001518461082591906110f9565b60405163aa29bcb160e01b81526004810192909252602482015260440161056c565b606087015160a088015160c089015160e08a01516101008b01516101208c01516101408d01516101608e0151604051635e69ba9360e11b815260048101979097526001600160a01b03958616602488015293851660448701529184166064860152608485015260a484015260c48301529091169063bcd375269060e4015f604051808303815f87803b1580156108db575f80fd5b505af11580156108ed573d5f803e3d5ffd5b5050505060808701516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610939573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061095d9190610e02565b9050818860a001518261097091906110f9565b111561099f5760a088015160405163aa29bcb160e01b815261056c918391600401918252602082015260400190565b4780156109f757856001600160a01b031663d0e30db0826040518263ffffffff1660e01b81526004015f604051808303818588803b1580156109df575f80fd5b505af11580156109f1573d5f803e3d5ffd5b50505050505b6040516370a0823160e01b81523060048201525f906001600160a01b038816906370a0823190602401602060405180830381865afa158015610a3b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a5f9190610e02565b90505f8d8f8a610a6f91906110f9565b610a7991906110f9565b9050610a85818b6110f9565b821015610ab95781610a97828c6110f9565b60405163641518db60e11b81526004810192909252602482015260440161056c565b600254610ad19089906001600160a01b031683610ae2565b505050505050505050505050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610b3d919061110c565b5f604051808303815f865af19150503d805f8114610b76576040519150601f19603f3d011682016040523d82523d5f602084013e610b7b565b606091505b5091509150811580610ba95750805115801590610ba9575080806020019051810190610ba79190611127565b155b15610bc757604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b5f805f866001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610c0d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c31919061115c565b50915091505f8086610c5657826001600160701b0316846001600160701b0316610c6b565b836001600160701b0316836001600160701b03165b91509150818610610c8f57604051632171b80b60e01b815260040160405180910390fd5b610c9b88612710610fc0565b610ca58784610fc0565b610caf91906111a8565b610cb987836111a8565b610cc5906127106111a8565b610ccf91906111bf565b610cda9060016110f9565b9998505050505050505050565b6001600160a01b0381168114610cfb575f80fd5b50565b8035610d0981610ce7565b919050565b5f8060408385031215610d1f575f80fd5b8235610d2a81610ce7565b946020939093013593505050565b5f808284036101a0811215610d4b575f80fd5b61018080821215610d5a575f80fd5b9395938601359450505050565b5f805f8060608587031215610d7a575f80fd5b8435935060208501359250604085013567ffffffffffffffff80821115610d9f575f80fd5b818701915087601f830112610db2575f80fd5b813581811115610dc0575f80fd5b886020828501011115610dd1575f80fd5b95989497505060200194505050565b5f60208284031215610df0575f80fd5b8135610dfb81610ce7565b9392505050565b5f60208284031215610e12575f80fd5b5051919050565b5f60208284031215610e29575f80fd5b8151610dfb81610ce7565b6101c08101610e5382610e4687610cfe565b6001600160a01b03169052565b610e5f60208601610cfe565b6001600160a01b0316602083015260408581013590830152610e8360608601610cfe565b6001600160a01b03166060830152610e9d60808601610cfe565b6001600160a01b0316608083015260a08581013590830152610ec160c08601610cfe565b6001600160a01b031660c0830152610edb60e08601610cfe565b6001600160a01b031660e0830152610100610ef7868201610cfe565b6001600160a01b0316908301526101208581013590830152610140808601359083015261016094850135948201949094526101808101929092526101a09091015290565b5f5b83811015610f55578181015183820152602001610f3d565b50505f910152565b60018060a01b0385168152836020820152826040820152608060608201525f8251806080840152610f958160a0850160208701610f3b565b601f01601f19169190910160a00195945050505050565b634e487b7160e01b5f52601160045260245ffd5b81810381811115610fd357610fd3610fac565b92915050565b604051610180810167ffffffffffffffff8111828210171561100957634e487b7160e01b5f52604160045260245ffd5b60405290565b5f805f8385036101c0811215611023575f80fd5b61018080821215611032575f80fd5b61103a610fd9565b915061104586610cfe565b825261105360208701610cfe565b60208301526040860135604083015261106e60608701610cfe565b606083015261107f60808701610cfe565b608083015260a086013560a083015261109a60c08701610cfe565b60c08301526110ab60e08701610cfe565b60e08301526101006110be818801610cfe565b9083015261012086810135908301526101408087013590830152610160808701359083015290969085013595506101a0909401359392505050565b80820180821115610fd357610fd3610fac565b5f825161111d818460208701610f3b565b9190910192915050565b5f60208284031215611137575f80fd5b81518015158114610dfb575f80fd5b80516001600160701b0381168114610d09575f80fd5b5f805f6060848603121561116e575f80fd5b61117784611146565b925061118560208501611146565b9150604084015163ffffffff8116811461119d575f80fd5b809150509250925092565b8082028115828204841417610fd357610fd3610fac565b5f826111d957634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220a70b0a45ca748fdba288eba96df4b5677dbad72f5d531760901625bd5730d84d64736f6c63430008180033"

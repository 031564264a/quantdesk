"""fb_redeem_zkusd_linea：Linea の Liquity v1 型 TroveManager 0xe06f4754…4a61 の「償還の裁定」（ZKUSD が額面より安いときだけ）。paper。

作り手：builder-pc（2026-12-22）。実資金なし・送信なし・鍵なし。
まねた相手（12-22 に公開 RPC の受領書で確かめた。どれも iZiSwap のプール 0xb105e462 で ZKUSD を買い、redeemCollateral で ETH に替えた）：
  0x4caddfcd11ad90db5c30f675043c4ad43ce76d16（契約 0x50acbd20ebc407acc3b87b4ab68e36f95a285b5f。WETH を借りる形）
    0xf779d9c52d8775cbd7b9c8359110d4c27e10c27ee77536835aa727b419980990（ブロック 32,600,679）：100 ZKUSD、+0.0015070 WETH（ガス 0.0001598 ETH）
    0x996259909c9a4775013383e7cea054ac06380dd21718142e058bd8bd64c5b498（32,603,063）：100 ZKUSD、+0.0014708 WETH（ガス 0.0001841 ETH）
  0xef787a3483e5db8e00c7d59cc7de8541a727dd45（取引の中で契約を作り、ヒントも中で計算する形）
    0xcccb32b6610d740a72b88f2d0c24e3426d6d69a811249d5db0b6146f03912e96（32,941,385）：9.12 ZKUSD、+0.0012086 WETH（ガス 0.0001347 ETH）
    0x7c7dabcb545ca2c32684b13e9ece1ad04ed1c46195f2ceb3aeb95b033742d859（32,908,260）：0.872 ZKUSD、+0.0001941 WETH
差が残る時間は 2 通り（notes/fb/2026-12-22-2310-fb_redeem_zkusd_linea.md）：
  ETH が下がって開く差は、プールに ZKUSD が残っていれば長く残る（11 月中ごろの下げでは最初に取られるまで 1 万ブロック以上、残りは 3 万ブロック近く）。
  誰かが ZKUSD をプールに売って開く差は、1〜2 ブロック（8〜16 秒）で取られた ＝ 30 秒おきのこの単位では、たいてい負ける。
いまは売りに出ている ZKUSD が 0（12-22 22:54）。次に誰かが売るまで機会は無い。
やること（1 回 = 30 秒ごと）：
  1. プールの値段・ZKUSD の残高・プロトコルの値段・償還の手数料を読む（eth_call 1 本）。差が無ければそこで終わる。
  2. 差があれば Trove の並びを読み、償還できる量（一部だけの償還は負債 5 を残す）の中で利益がいちばん大きい量を式で選ぶ。
  3. 本番で送るのと同じ取引（IziRedeemArb.redeem、live/Contract.sol、未デプロイ）を state override で eth_call する。
  4. ガス後プラスなら positive に数え（同じ機会は 1 回だけ）、本番の依頼（intents）を出す。
  5. Redemption のログを読み、相手が取ったとき、こちらが先に見ていたか（won_race / lost_race / unknown）を記録する。
利益は WETH そのもので数える。ドルにするのはガス代と比べるためだけ。割り込みはしない。未確定の取引は見ない。プールの値段を動かして差を作ることもしない。
自己完結（ほかの bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_redeem_zkusd_linea"
CHAIN = "linea"
RELAY = "http://127.0.0.1:8545/paper/linea"

TROVE_MANAGER = "0xe06f4754e94e2b6a462e616ca3ec78c6f4674a61"
STABLE = "0x3cdef3c187b271d8c2d71091d3a6506bc929f8b9"     # ZKUSD（TroveManager.zkusdToken()）
SORTED = "0xa42d52149fbf58f10a1456ced86039494fb048a9"     # sortedTroves()
FEED = "0xf015b0c17d5be09a7d2d9d0615249602ecfbf786"       # priceFeed()
POOL = "0xb105e4624b5f69dac13e34e95bcd2b7135708973"       # iZiSwap ZKUSD（tokenX）/ WETH（tokenY）
POOL_FEE = 500                                            # 0.05%（100 万分の 1）
ROUTER = "0x032b241de86a8660f1ae0691a4760b426ea246d7"     # iZiSwap のルーター（factory() はプールと同じ 0x45e5f264…）
WNATIVE = "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f"
LENDER = "0xc48622190a6b91d64ee7459c62fade9abe61b48a"     # Uniswap v3 USDC/WETH 0.05%（12-22 の WETH 残高 約 0.225）
LENDER_FEE_PPM = 500
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
EARNERS = ("0x4caddfcd11ad90db5c30f675043c4ad43ce76d16", "0xef787a3483e5db8e00c7d59cc7de8541a727dd45")

DRY_ADDR = "0x00000000000000000000000000000000000fb1a1"   # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"  # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

E18 = 10 ** 18
MCR = 11 * 10 ** 17       # TroveManager.MCR()
MIN_NET = 5 * E18         # MIN_NET_DEBT()。ZKUSD_GAS_COMPENSATION() は 0
STUCK = 2_415_926_838_378_727_525   # 売り切れた後もプールの残高に残る ZKUSD（引き出されていない手数料など。ブロック 32,800,000 と 32,941,385 で同じ）
WALK = 24                 # 償還の順に読む Trove の数（契約は 25 まで。読むのは差が開いているときだけ）
MIN_LOT = E18 // 10       # 0.1 ZKUSD 未満は見ない
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 1_000, 100, 2, 3    # Linea は約 8〜9 秒に 1 ブロック
FWD_START = 2_000
STUDY_EVERY_SEC = 600     # 相手の償還のログを読む間隔
EPISODE_GAP_SEC = 600
INTENT_AGAIN_SEC = 600    # 同じ機会の依頼を出し直すまでの間
GAS_FALLBACK = 3_000_000
SIM_GAS = 8_000_000

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_REDEMPTION = "0x" + kec(b"Redemption(uint256,uint256,uint256,uint256)").hex()
PLAN = "(address,address,uint256,address,address,address,address,uint256,uint256,uint256,uint256)"
S_REDEEM = sel("redeem(" + PLAN + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_STATE, S_FETCH, S_BAL = sel("state()"), sel("fetchPrice()"), sel("balanceOf(address)")
S_RATE, S_DEBT = sel("getRedemptionRateWithDecay()"), sel("getEntireSystemDebt()")
S_GETLAST, S_GETPREV = sel("getLast()"), sel("getPrev(address)")
S_ICR, S_DEBTCOLL = sel("getCurrentICR(address,uint256)"), sel("getEntireDebtAndColl(address)")
REVERT_KIND = {
    "0x" + sel("RepayShort(uint256,uint256)").hex(): ("sim_revert_swap", "RepayShort"),
    "0x" + sel("RedeemShort(uint256)").hex(): ("sim_revert_protocol", "RedeemShort"),
    "0x" + sel("BadSize(uint256)").hex(): ("sim_revert_protocol", "BadSize"),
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

def pool_price(s, amount=0):
    """ZKUSD 1 枚の値段（WETH、手数料なし）。amount を買い終わるときまでの平均。1 ポイント（0.01%）ごとに liq ÷ √値段 枚ある。"""
    p = 1.0001 ** s["point"]
    per_point = s["liq"] / p ** 0.5
    return p * (1 + (0.00005 * amount / per_point if per_point > 0 else 0))


def pay_for(amount, s):
    """amount 買うのに払う WETH の見込み（契約には少し多めの上限を渡す。余りは返済に回る）。"""
    return int(amount * pool_price(s, amount) / (1 - POOL_FEE / 1e6)) + 1


def pay_cap(amount, s):
    """払う WETH の上限を、これより払えば赤字になる所まで広げたもの（12-27）。見積もりが当てにならないときに使う。余りは返済に回り、利益の下限は契約が見る。"""
    return redeem_out(amount, s) * 1_000_000 // (1_000_000 + LENDER_FEE_PPM)


def redeem_out(amount, s):
    """amount を償還して受け取る native の見込み（Liquity v1：手数料 ＝ いまの率 ＋ 償還額 ÷ 全体の負債 ÷ 2）。"""
    gross = amount * E18 // s["price"]
    fee = min(E18, s["rate"] + (amount * E18 // s["debt"]) // 2) if s["debt"] > 0 else E18
    return gross - gross * fee // E18


def est_profit(amount, s):
    pay = pay_for(amount, s)
    return redeem_out(amount, s) - pay - pay * LENDER_FEE_PPM // 1_000_000


def edge_bps(s):
    """ごく小さい量での利ざや（bps）。プラスなら差が開いている。"""
    return round(est_profit(MIN_LOT, s) * 10000 / (MIN_LOT * E18 // s["price"]), 1)


def fit(amount, tail):
    """償還が満額通る量に切り下げる（通らなければ 0）。Trove は丸ごと閉じるか、負債を MIN_NET 残す一部だけ。端は 1 wei のずれで落ちないよう少し内側。"""
    done, good = 0, 0
    for t in tail:
        if t["icr"] < MCR:
            continue
        part = min(amount - done, t["debt"] - MIN_NET - 10 ** 12)
        if part > 0:
            good = done + part
        if amount - done <= t["debt"]:
            break
        done += t["debt"]
    return good


def best_amount(s, tail):
    """償還が通る量のうち、利益の見込みがいちばん大きいもの。→ (量, 利益の見込み)"""
    cap = s["avail"]
    if cap <= MIN_LOT:
        return 0, None
    edges, acc = [], 0
    for t in tail:
        if t["icr"] >= MCR:
            edges += [acc + t["debt"] - MIN_NET - 10 ** 12, acc + t["debt"] + 10 ** 15]     # 一部だけの上限と、丸ごと閉じた少し先
            acc += t["debt"]
    best = (0, None)
    for a in [cap * i // 60 for i in range(1, 61)] + [e for e in edges if e <= cap]:
        x = fit(a, tail)
        if x >= MIN_LOT:
            p = est_profit(x, s)
            if best[1] is None or p > best[1]:
                best = (x, p)
    return best


def redeem_data(amount, max_pay, min_profit=1):
    """本番で送るのと同じ calldata（ヒントは契約がその場で計算する）。"""
    plan = (LENDER, ROUTER, POOL_FEE, TROVE_MANAGER, SORTED, FEED, STABLE, amount, max_pay, MCR, MIN_NET)
    return S_REDEEM + encode([PLAN, "uint256"], [plan, min_profit])


def dry_override(owner=DRY_OWNER):
    """未デプロイの契約を仮のアドレスに置く state override（owner・weth は slot 0・1）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {"0x" + "0" * 64: word(owner), "0x" + "0" * 63 + "1": word(WNATIVE)}}}


def min_profit_for(profit, cost_native):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, cost_native * 3 // 2)))


# ---------- 読む ----------

def state_calls():
    return [(POOL, S_STATE), (STABLE, S_BAL + encode(["address"], [POOL])), (FEED, S_FETCH), (TROVE_MANAGER, S_RATE), (TROVE_MANAGER, S_DEBT), (SORTED, S_GETLAST)]


def parse_state(r):
    """state_calls の答え → 状態。どれか読めなければ None。"""
    if any(x is None for x in r):
        return None
    point = word_int(r[0], 1)
    s = {"point": point - 2 ** 256 if point >= 2 ** 255 else point, "liq": word_int(r[0], 6), "balance": word_int(r[1]), "price": word_int(r[2]),
         "rate": word_int(r[3]), "debt": word_int(r[4]), "last": word_addr(r[5])}
    s["avail"] = max(0, s["balance"] - STUCK - 10 ** 12)     # ちょうど全部は、数 wei の端数で買えない
    return s if s["price"] > 0 else None


def read_tail(s):
    out, cur = [], s["last"]
    for _ in range(WALK):
        if cur == ZERO:
            break
        a = encode(["address"], [cur])
        r = read_many([(SORTED, S_GETPREV + a), (TROVE_MANAGER, S_ICR + encode(["address", "uint256"], [cur, s["price"]])), (TROVE_MANAGER, S_DEBTCOLL + a)])
        if any(x is None for x in r):
            s["cut"] = True         # 12-27：ここから先が読めなかっただけ（余地が無いのとは違う）
            break
        out.append({"addr": cur, "icr": word_int(r[1]), "debt": word_int(r[2], 0)})
        cur = word_addr(r[0])
        if sum(t["debt"] for t in out if t["icr"] >= MCR) > s["avail"] + MIN_NET:
            break                # 売りに出ている量より先は読まなくてよい
    return out


def scan(state, head, res):
    """TroveManager の Redemption のログを新しい側へ読む。→ 取引ごとの [(ブロック, 取引)]"""
    tip = max(0, head - LOG_LAG)
    state.setdefault("fwd", max(0, tip - FWD_START))
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    got = {}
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
                state["chunk"] = max(MIN_CHUNK, chunk // 2)
            break
        for lg in logs:
            got[lg["transactionHash"]] = int(lg["blockNumber"], 16)
        state["fwd"] = to + 1
    state["seen_n"] = state.get("seen_n", 0) + len(got)
    return sorted((b, h) for h, b in got.items())


def judge_races(state, events, res):
    """相手の償還と見比べる。先にガス後プラスを見ていた → won、見張っていたのに見ていなかった → lost、見張る前 → unknown。
    lost には、ZKUSD を持っている人の手持ちの償還（裁定でない）も混ざる。"""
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
    if t0 - state.get("study_t", 0) >= STUDY_EVERY_SEC:
        state["study_t"] = t0
        judge_races(state, scan(state, head, res), res)
    res.update({"redemptions_seen": state.get("seen_n", 0), "race_cum": state.get("race_cum"), "won_examples": (state.get("won") or [])[-3:]})
    s = parse_state(read_many(state_calls()))
    if s is None:
        fail(res, "no_opportunity", "TroveManager かプールが読めない")
        return
    # 12-27：プールに残るだけの ZKUSD（STUCK）は、手数料が引き出されると減る。残高がそれより少ないのを見たら、それより多くは引かない（前は固定で、減った後の売り物を 2.4 枚まで見落とした）
    state["stuck"] = min(state.get("stuck", STUCK), s["balance"])
    s["avail"] = max(0, s["balance"] - state["stuck"] - 10 ** 12)
    edge = edge_bps(s)
    px = pool_price(s)
    res.update({"edge_bps": edge, "price": round(s["price"] / E18, 2), "redeem_fee_bps": round(s["rate"] / 1e14, 1), "stable_px": round(px * s["price"] / E18, 4),
                "for_sale": round(s["avail"] / E18, 3), "point": s["point"],
                # この値段まで ETH が下がれば差が開く（プールの値段が今のままなら。売り物が 0 のときは次の売り手の値段しだい）
                "opens_below_usd": round((1 - s["rate"] / E18) / (px * (1 + (POOL_FEE + LENDER_FEE_PPM) / 1e6)), 2)})
    if s["avail"] > MIN_LOT and (state.get("best_edge_bps") is None or edge > state["best_edge_bps"]):
        state["best_edge_bps"] = edge
    res["best_edge_bps"] = state.get("best_edge_bps")
    live = False
    if edge <= 0 or s["avail"] <= MIN_LOT:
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
    amount, est = best_amount(s, tail)
    if not amount or not est or est <= 0:
        if s.get("cut"):
            fail(res, "rpc_denied", "Trove の並びが途中から読めない")
            return None
        fail(res, "no_opportunity", "償還できる量が無い")
        return False
    res["opportunities"] += 1
    row = {"amount": round(amount / E18, 4), "est_eth": round(est / E18, 8)}
    res["candidate"] = row
    # 12-27：式は、いまの値段の所にある流動性（liq）が続くと見ている。0 なら当てにならないので使わない。通らなければ、払う上限を広げ、量を半分・4 分の 1 にして試す
    # （前は 1 つの量だけ。それが通らないと、小さい量なら黒字でも終わっていた）。ふだんは今までどおり試算 1 回
    plans = [(amount, pay_for(amount, s) * 1005 // 1000)] if s["liq"] > 0 else []
    plans += [(x, pay_cap(x, s)) for x in dict.fromkeys([amount, fit(amount // 2, tail), fit(amount // 4, tail)]) if x >= MIN_LOT]
    best, bad = None, []
    for n, (x, cap) in enumerate(plans):
        data = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + redeem_data(x, cap).hex()}
        try:
            got = int(rpc("eth_call", [dict(data, gas=hex(SIM_GAS)), "latest", dry_override()]), 16)
        except Exception as e:  # noqa: BLE001
            bad.append(classify_revert(e))
            if sum(k.startswith("rpc_") for k, _ in bad) > 1:
                break                        # 通信の失敗が続く：次の回に
            continue
        if best and got <= best[0]:
            break                            # 量を減らして利益も減った：山は過ぎた
        best = (got, x, cap, data)
        if n == 0 and s["liq"] > 0:
            break                            # 見積もりどおりに通った
    if not best:
        kind, name = next((b for b in bad if b[0].startswith("rpc_")), bad[0])
        row["result"] = name
        fail(res, kind, name)
        return None if kind.startswith("rpc_") else False
    profit, amount, max_pay, tx = best
    row["amount"] = round(amount / E18, 4)
    try:
        gas = int(rpc("eth_estimateGas", [dict(tx, gas=hex(SIM_GAS)), "latest", dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas = GAS_FALLBACK
    gp = int(rpc("eth_gasPrice", []), 16)
    if gp <= 0:                              # 12-27：0 は読めなかった値。ガス代 0 の黒字として数えない・依頼を出さない
        fail(res, "price_unreliable", "ガス単価が 0")
        return None
    cost = gas * gp
    usd = s["price"] / E18 / E18
    net = (profit - cost) * usd
    row.update({"result": "sim_ok", "profit_eth": round(profit / E18, 8), "gas": gas, "gas_usd": round(cost * usd, 6), "net_usd": round(net, 6)})
    if net <= 0:
        fail(res, "sim_negative")
        return False
    res["sim_positive_now"] = 1
    # 本番の依頼。送り先は送る係（固定のプログラム）がデプロイした契約に決まる。minProfit に届かなければ契約が取り消す。同じ機会は間を空ける
    old = state.get("intent") or {"t": 0, "amount": 0}
    if t0 - old["t"] >= INTENT_AGAIN_SEC or abs(amount - old["amount"]) > old["amount"] // 10:
        state["intent"] = {"t": t0, "amount": amount}
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"償還 {row['amount']:.2f} ZKUSD 純益 {net:.4f} ドル",
                                              "data": "0x" + redeem_data(amount, max_pay, min_profit_for(profit, cost)).hex()})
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


# IziRedeemArb の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x60806040526004361061004c575f3560e01c80633fc8cef3146100575780636ce0b351146100935780637a4e4ecf146100c05780638da5cb5b146100e1578063e9cbafb0146100ff575f80fd5b3661005357005b5f80fd5b348015610062575f80fd5b50600154610076906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b34801561009e575f80fd5b506100b26100ad36600461107c565b61011e565b60405190815260200161008a565b3480156100cb575f80fd5b506100df6100da3660046110d2565b61050f565b005b3480156100ec575f80fd5b505f54610076906001600160a01b031681565b34801561010a575f80fd5b506100df6101193660046110fc565b610554565b5f80546001600160a01b03163314610149576040516330cd747160e01b815260040160405180910390fd5b6002546001600160a01b03161561017357604051633ef3337560e01b815260040160405180910390fd5b6001546001600160a01b031660e084013515806101935750610100840135155b806101be57506001600160a01b0381166101b360e0860160c08701611175565b6001600160a01b0316145b806101dd57505f6101d26020860186611175565b6001600160a01b0316145b156101fb57604051632171b80b60e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa15801561023f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102639190611197565b90505f6001600160a01b03831661027d6020880188611175565b6001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa1580156102b8573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102dc91906111ae565b6001600160a01b03161490506102f56020870187611175565b600280546001600160a01b0319166001600160a01b03929092169190911790556103226020870187611175565b6001600160a01b031663490e6cbc308361033c575f610343565b8861010001355b8461035357896101000135610355565b5f5b8a876040516020016103689291906111c9565b6040516020818303038152906040526040518563ffffffff1660e01b815260040161039694939291906112f7565b5f604051808303815f87803b1580156103ad575f80fd5b505af11580156103bf573d5f803e3d5ffd5b5050600280546001600160a01b031916905550506040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa158015610417573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061043b9190611197565b905082811161044a575f610454565b6104548382611341565b945084158061046257508585105b1561048f5760405163c7cdcdad60e01b815260048101869052602481018790526044015b60405180910390fd5b5f546104a69085906001600160a01b0316836108cb565b6104b66080880160608901611175565b6001600160a01b03167ff3a670cd3af7d64b488926880889d08a8585a138ff455227af6737339a1ec2628860e00135876040516104fd929190918252602082015260400190565b60405180910390a25050505092915050565b5f546001600160a01b03163314610539576040516330cd747160e01b815260040160405180910390fd5b5f546105509083906001600160a01b0316836108cb565b5050565b6002546001600160a01b03163314158061057757506002546001600160a01b0316155b1561059557604051630d84beff60e31b815260040160405180910390fd5b5f806105a383850185611390565b60015460208301516101008401519395509193506001600160a01b0316916105cc91839161092a565b82602001516001600160a01b031663115ff67e6040518060a001604052808660c0015187604001518660405160200161063d93929190606093841b6bffffffffffffffffffffffff19908116825260e89390931b6001600160e81b0319166014820152921b166017820152602b0190565b6040516020818303038152906040528152602001306001600160a01b031681526020018660e001516001600160801b031681526020018661010001518152602001428152506040518263ffffffff1660e01b815260040161069e919061145c565b60408051808303815f875af11580156106b9573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106dd91906114bc565b50506106ee8184602001515f61092a565b6106f783610957565b60c08301516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa15801561073f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107639190611197565b905080156107875760405163617d951d60e01b815260048101829052602401610486565b4780156107df57826001600160a01b031663d0e30db0826040518263ffffffff1660e01b81526004015f604051808303818588803b1580156107c7575f80fd5b505af11580156107d9573d5f803e3d5ffd5b50505050505b6040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa158015610823573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108479190611197565b90505f898b88610100015161085c91906114de565b61086691906114de565b905061087281876114de565b8210156108a6578161088482886114de565b60405163641518db60e11b815260048101929092526024820152604401610486565b6002546108be9086906001600160a01b0316836108cb565b5050505050505050505050565b6040516001600160a01b03831660248201526044810182905261092590849063a9059cbb906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050610fd2565b505050565b6040516001600160a01b03831660248201526044810182905261092590849063095ea7b3906064016108f4565b60c08101516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa15801561099f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109c39190611197565b90508160e001518110156109ea57604051632171b80b60e01b815260040160405180910390fd5b5f826060015190505f836080015190505f8460a001516001600160a01b0316630fdb11cf6040518163ffffffff1660e01b81526004016020604051808303815f875af1158015610a3c573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a609190611197565b90505f826001600160a01b0316634d6228316040518163ffffffff1660e01b8152600401602060405180830381865afa158015610a9f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ac391906111ae565b90505b6001600160a01b03811615801590610b505750610120860151604051630d293c7160e41b81526001600160a01b0383811660048301526024820185905286169063d293c71090604401602060405180830381865afa158015610b2a573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b4e9190611197565b105b15610bc457604051632dc9c0eb60e21b81526001600160a01b03828116600483015284169063b72703ac90602401602060405180830381865afa158015610b99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bbd91906111ae565b9050610ac6565b805f8087815b601981108015610be257506001600160a01b03861615155b8015610bed57505f82115b15610f0057604051632e46be5f60e21b81526001600160a01b0387811660048301525f9182918c169063b91af97c90602401608060405180830381865afa158015610c3a573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c5e91906114f1565b505091509150838211610cea57610c758285611341565b604051632dc9c0eb60e21b81526001600160a01b038a81166004830152919550908b169063b72703ac90602401602060405180830381865afa158015610cbd573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ce191906111ae565b97505050610eee565b6101408d0151610cfa8584611341565b1015610d1c57604051633df37c2b60e11b815260048101859052602401610486565b610d268483611341565b89610d3986670de0b6b3a7640000611524565b610d43919061153b565b610d4d9083611341565b610d609068056bc75e2d63100000611524565b610d6a919061153b565b604051632dc9c0eb60e21b81526001600160a01b038a811660048301529196505f9550908b169063b72703ac90602401602060405180830381865afa158015610db5573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dd991906111ae565b95505f5b601e81108015610df557506001600160a01b03871615155b8015610e69575060405163b0d8e18160e01b81526001600160a01b0388811660048301528791908e169063b0d8e18190602401602060405180830381865afa158015610e43573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e679190611197565b105b15610eea57604051632dc9c0eb60e21b81526001600160a01b0388811660048301528c169063b72703ac90602401602060405180830381865afa158015610eb2573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ed691906111ae565b965080610ee28161155a565b915050610ddd565b5050505b80610ef88161155a565b915050610bca565b508015610f2357604051633df37c2b60e11b815260048101829052602401610486565b6001600160a01b03881663472b286f8a86865f8781670de0b6b3a764000081604051908082528060200260200182016040528015610f7557816020015b6060815260200190600190039081610f605790505b506040518963ffffffff1660e01b8152600401610f99989796959493929190611572565b5f604051808303815f87803b158015610fb0575f80fd5b505af1158015610fc2573d5f803e3d5ffd5b5050505050505050505050505050565b5f80836001600160a01b031683604051610fec919061161d565b5f604051808303815f865af19150503d805f8114611025576040519150601f19603f3d011682016040523d82523d5f602084013e61102a565b606091505b509150915081158061105857508051158015906110585750808060200190518101906110569190611638565b155b1561107657604051631fa04fcd60e11b815260040160405180910390fd5b50505050565b5f8082840361018081121561108f575f80fd5b6101608082121561109e575f80fd5b9395938601359450505050565b6001600160a01b03811681146110bf575f80fd5b50565b80356110cd816110ab565b919050565b5f80604083850312156110e3575f80fd5b82356110ee816110ab565b946020939093013593505050565b5f805f806060858703121561110f575f80fd5b8435935060208501359250604085013567ffffffffffffffff80821115611134575f80fd5b818701915087601f830112611147575f80fd5b813581811115611155575f80fd5b886020828501011115611166575f80fd5b95989497505060200194505050565b5f60208284031215611185575f80fd5b8135611190816110ab565b9392505050565b5f602082840312156111a7575f80fd5b5051919050565b5f602082840312156111be575f80fd5b8151611190816110ab565b61018081016111e8826111db866110c2565b6001600160a01b03169052565b6111f4602085016110c2565b6001600160a01b0316602083015260408481013590830152611218606085016110c2565b6001600160a01b03166060830152611232608085016110c2565b6001600160a01b0316608083015261124c60a085016110c2565b6001600160a01b031660a083015261126660c085016110c2565b6001600160a01b031660c083015260e08481013590830152610100808501359083015261012080850135908301526101409384013593820193909352610160015290565b5f5b838110156112c45781810151838201526020016112ac565b50505f910152565b5f81518084526112e38160208601602086016112aa565b601f01601f19169290920160200192915050565b60018060a01b0385168152836020820152826040820152608060608201525f61132360808301846112cc565b9695505050505050565b634e487b7160e01b5f52601160045260245ffd5b818103818111156113545761135461132d565b92915050565b604051610160810167ffffffffffffffff8111828210171561138a57634e487b7160e01b5f52604160045260245ffd5b60405290565b5f808284036101808112156113a3575f80fd5b610160808212156113b2575f80fd5b6113ba61135a565b91506113c5856110c2565b82526113d3602086016110c2565b6020830152604085013560408301526113ee606086016110c2565b60608301526113ff608086016110c2565b608083015261141060a086016110c2565b60a083015261142160c086016110c2565b60c083015260e08581013590830152610100808601359083015261012080860135908301526101408086013590830152909593013593505050565b602081525f825160a0602084015261147760c08401826112cc565b905060018060a01b0360208501511660408401526001600160801b03604085015116606084015260608401516080840152608084015160a08401528091505092915050565b5f80604083850312156114cd575f80fd5b505080516020909101519092909150565b808201808211156113545761135461132d565b5f805f8060808587031215611504575f80fd5b505082516020840151604085015160609095015191969095509092509050565b80820281158282048414176113545761135461132d565b5f8261155557634e487b7160e01b5f52601260045260245ffd5b500490565b5f6001820161156b5761156b61132d565b5060010190565b8881526001600160a01b03888116602080840191909152888216604084015290871660608301526080820186905260a0820185905260c0820184905261010060e0830181905283519083018190525f9161012080850192600581901b86019091019190868201855b828110156116095761011f198886030186526115f78583516112cc565b958401959450908301906001016115da565b50929e9d5050505050505050505050505050565b5f825161162e8184602087016112aa565b9190910192915050565b5f60208284031215611648575f80fd5b81518015158114611190575f80fdfea26469706673582212202adb6952dd07282e97304ec16e79e87b73ae257b193ce15a9a1d9c1de3228e0d64736f6c63430008180033"

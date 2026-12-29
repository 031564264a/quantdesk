"""fb_redeem_musd_mezo：Mezo の MUSD（Liquity v1 型。担保は BTC）を、プールで安く買って額面で償還する裁定。元手なし・1 取引。清算以外。paper。

作り手：earner-fable-pc（Claude Fable 5.2、2026-12-25）。実資金なし・送信なし・鍵なし。送るのは live/ai_live.py だけ。
まねた相手（notes/earners/mezo-2781f296.md。14 日の償還 40 件を調査役が全部読んだ）：
  0x2781f2963131728247d619fbabd99e3062bebf2c → 0x7cae3237e58cbd9fa5e3f8ed55afa08ce272198a：14 日で 11 回・手取り 約 51.8 ドル。
    0xb2f0334015bbdc4631c0413daeb54132a90facb7814cded861852d1ced3bd832（ブロック 13,985,602、998.76 MUSD、+0.00068338 BTC ≒ 31 ドル）
  0x109b455fac927bd42a96cbe83db0108c660a53a8 → 0x2d57417bce7b059b665d7aa408721a9cf12b5d75：14 回・約 1.2 ドル。元手なしの形（この単位の契約はこれを写した）。
    0x31013e1c8f172cb57307509c660c256cc833fa8e861547e9296c60b0ca649c0f（ブロック 14,122,531、35.04 MUSD、+0.0000013108 BTC）
確かめたこと（12-25、公開 RPC。live/Contract.sol を state override で置き、過去のブロックの終わりの状態で動かした。ガスの前）：
  14,122,530 で 35.04 MUSD → +0.000001310806689964 BTC（相手の取引の戻り値 0x131322ac8ac と 1 wei まで同じ）。ガスの見積もり 617,264。
  13,985,601 で 998.757 MUSD → +0.000685922 BTC（約 33 ドル。相手は自分の BTC で +0.00068338）、300 MUSD → +0.000259995 BTC。
期待値：小さい。市場全体で 14 日 約 52.7 ドル（1 日 約 3.8 ドル）、その 98% を 1 人が取り、1 件（31 ドル）に偏る。窓は MUSD が約 0.9895 ドルを割った直後の 1〜2 ブロックで、2〜3 者が来る。
  取れるのは、30 秒おきの見張りで残っていた窓だけ（見込み：14 日で数ドル以下。won_race と lost_race で測る）。
うまくいっている印：edge_bps がプラスの回に sim_positive_step が出る。race_cum の won_race が増える。
だめな印：lost_race ばかり（相手の償還の前に、この単位がプラスを 1 回も見ていない）。sim_revert_protocol が続く（末尾の Trove の余地の読みが違う）。
待っている出来事：だれかが MUSD をプールで大きく売る（最後に見えた裁定の償還はブロック 14,122,531＝12-25。大きい窓は 13,985,602＝12-19 ごろ）。次は不定。
一度きり：いいえ。
正直な限界：
  - Mezo の BTC は native で、同じ残高が 0x7b7c…0000 の ERC20 にも見える（Arc の USDC と同じ二重の見え方）。live/ai_live.py の CASH・NATIVE_CG に mezo は無く、
    お金の数え方が決まるまで本番には送られない。ガス代の BTC も Mezo には無い（入金はオーナーだけ）。Mezo の外へ出す橋は未確認。
  - 一部だけの償還は、末尾の Trove の負債が最小（1,800 MUSD）を割らない量までしか通らない。いま（12-25 14:57 JST）の末尾は余地 約 1 MUSD で、5〜1,000 MUSD は
    「Unable to redeem any amount」で取り消し。HintHelpers の truncated はこの上限を見ないので、量はこの単位が Trove を読んで決める（fit）。
やること（30 秒ごと）：
  1. プールの値段（slot0）と係の値段（fetchPrice）から、ごく小さい量での利ざや edge_bps を出す（プール 0.3%・償還 0.75% を引く）。
  2. プラスのときだけ、償還の順に Trove を読み、通る量をいくつか選び、本番と同じ取引（live/Contract.sol）を試算する。最新のブロックでガス後プラスなら依頼を出す。
  3. 相手の償還（Redemption のログ）と見比べて won_race / lost_race / unknown を残す。
割り込みはしない。未確定の取引は見ない。償還は公開の関数で、値段や他人の取引に触らない。自己完結（ほかの bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_redeem_musd_mezo"
CHAIN = "mezo"
RELAY = "http://127.0.0.1:8545/paper/mezo"

TROVE_MANAGER = "0x94afb503dbca74ac3e4929baceedfce19b93c193"
STABLE = "0xdd468a1ddc392dcdbef6db6e34e89aa338f9f186"     # MUSD
SORTED = "0x8c5db4c62bf29c1c4564390d10c20a47e0b2749f"     # TroveManager.sortedTroves()
FEED = "0xc5ac5a8892230e0a3e1c473881a2de7353ffca88"       # TroveManager.priceFeed()
HINTS = "0xd267b3be2514375a075fd03c3d9cba6b95317dc3"      # HintHelpers（相手の取引の追跡で読んだ）
POOL = "0x9cbc1537d255768b431488305b1c7efc2ac95022"       # BTC（token0）/ MUSD（token1）の集中流動性のプール。factory 0xbb24af5c… の getSwapFee は 3000
POOL_FEE_PPM = 3000
BTC = "0x7b7c000000000000000000000000000000000000"        # native の BTC の ERC20 の顔（18 桁）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
EARNERS = ("0x2781f2963131728247d619fbabd99e3062bebf2c", "0x109b455fac927bd42a96cbe83db0108c660a53a8")

DRY_ADDR = "0x00000000000000000000000000000000000fb1a2"   # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e3"  # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

E18 = 10 ** 18
MCR = 11 * 10 ** 17       # 110%
GAS_COMP = 200 * E18      # Trove ごとの預かり（償還の対象にならない）
MIN_NET = 1800 * E18      # 一部だけの償還のあとに残す最小の負債（相手の取引の追跡で 0x6194049f30f7200000）
REDEEM_FEE_BPS = 75       # 償還の手数料（14 日の 40 件とも払い出しの 0.75%）
EDGE = 10 ** 15           # 端から内側に寄せる量（利息で負債が少し増えるため）
LADDER = (25, 50, 100, 250, 500, 1000, 2000, 4000)        # 試す量（MUSD）。プールの MUSD は 約 4,400
MAX_SIMS = 8              # 12-27：前は大きい 5 つだけで、25・50・100 は大きい量が全部通らなくても試されなかった。大きい順に試し、ガスより十分大きい利益が減り始めたら止める
WALK = 6                  # 償還の順に読む Trove の数
MIN_LOT = E18
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 2_000, 100, 2, 3    # Mezo は約 3.9 秒に 1 ブロック
FWD_START = 2_000
STUDY_EVERY_SEC = 300     # 相手の償還のログを読む間隔
EPISODE_GAP_SEC = 600
INTENT_AGAIN_SEC = 600    # 同じ機会の依頼を出し直すまでの間
GAS_FALLBACK = 700_000    # 相手 650,000・見積もり 617,264
SIM_GAS = 8_000_000

SESSION = requests.Session()
_SEL = {}


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    if sig not in _SEL:          # 同じ計算をくり返さない（12-25 meta）
        _SEL[sig] = kec(sig.encode())[:4]
    return _SEL[sig]


T_REDEMPTION = "0x" + kec(b"Redemption(uint256,uint256,uint256,uint256)").hex()
PLAN = "(address,address,address,address,address,address,uint256,uint256)"
S_REDEEM = sel("redeem(" + PLAN + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_SLOT0, S_FETCH, S_BAL = sel("slot0()"), sel("fetchPrice()"), sel("balanceOf(address)")
S_GETLAST, S_GETPREV = sel("getLast()"), sel("getPrev(address)")
S_ICR, S_DEBTCOLL = sel("getCurrentICR(address,uint256)"), sel("getEntireDebtAndColl(address)")
REVERT_KIND = {
    "0x" + sel("PayTooMuch(uint256,uint256)").hex(): ("sim_revert_swap", "PayTooMuch"),
    "0x" + sel("RedeemShort(uint256)").hex(): ("sim_revert_protocol", "RedeemShort"),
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

def pool_px(s):
    """BTC 1 枚で買える MUSD（プールのいまの値段。手数料の前）。token0 ＝ BTC、token1 ＝ MUSD、どちらも 18 桁。"""
    return s["sqrt"] * s["sqrt"] * E18 // (1 << 192)


def edge_bps(s):
    """ごく小さい量での利ざや（bps）：BTC → MUSD（プール 0.3%）→ 償還（0.75%）で BTC が何 bps 増えるか。プラスなら差が開いている。"""
    back = pool_px(s) * (1_000_000 - POOL_FEE_PPM) // 1_000_000 * (10_000 - REDEEM_FEE_BPS) // 10_000
    return round((back / s["price"] - 1) * 10000, 1)


def fit(amount, tail):
    """償還が満額通る量に切り下げる（通らなければ 0）。Trove は丸ごと閉じる（負債 − 預かり 200）か、負債を MIN_NET 残す一部だけ。
    丸ごと閉じるときは、利息で増える分を次の Trove の一部で受けられるときだけ（ちょうどの量は 1 wei の不足で通らない）。"""
    done, good = 0, 0
    for t in tail:
        if t["icr"] < MCR:
            continue
        net = t["debt"] - GAS_COMP
        room = net - MIN_NET - EDGE
        left = amount - done
        if left <= 0:
            break
        if room > 0 and (done == 0 or left > EDGE):
            part = min(left, room)
            if done == 0 or part > EDGE:
                good = done + part
        if left <= net + EDGE:
            break
        done += net + EDGE          # 丸ごと閉じて、少し多めに次へ回す
    return good if good >= MIN_LOT else 0


def sizes(s, tail):
    """試す量（大きい順・重なりなし）。プールにある MUSD の 9 割まで。"""
    out = []
    for a in LADDER:
        x = fit(min(a * E18, s["avail"] * 9 // 10), tail)
        if x and x not in out:
            out.append(x)
    return sorted(out, reverse=True)[:MAX_SIMS]


def redeem_data(amount, max_pay, min_profit=1):
    """本番で送るのと同じ calldata（ヒントは契約がその場で HintHelpers に聞く）。"""
    plan = (POOL, TROVE_MANAGER, SORTED, FEED, HINTS, STABLE, amount, max_pay)
    return S_REDEEM + encode([PLAN, "uint256"], [plan, min_profit])


def max_pay_for(amount, s):
    """プールに払う BTC の上限：係の値段での額面（これを超えて払うなら必ず赤字）。"""
    return amount * E18 // s["price"]


def dry_override(owner=DRY_OWNER):
    """未デプロイの契約を仮のアドレスに置く state override（owner・btc は slot 0・1）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {"0x" + "0" * 64: word(owner), "0x" + "0" * 63 + "1": word(BTC)}}}


def min_profit_for(profit, cost_native):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, cost_native * 3 // 2)))


# ---------- 読む ----------

def state_calls():
    return [(POOL, S_SLOT0), (STABLE, S_BAL + encode(["address"], [POOL])), (FEED, S_FETCH), (SORTED, S_GETLAST)]


def parse_state(r):
    """state_calls の答え → 状態。どれか読めなければ None。"""
    if any(x is None for x in r):
        return None
    s = {"sqrt": word_int(r[0], 0), "avail": word_int(r[1]), "price": word_int(r[2]), "last": word_addr(r[3])}
    return s if s["price"] > 0 and s["sqrt"] > 0 else None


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
        out.append({"addr": cur, "icr": word_int(r[1]), "debt": word_int(r[2], 1)})     # getEntireDebtAndColl：(担保, 元本, 利息, …)。下で利息を足す
        out[-1]["debt"] += word_int(r[2], 2)
        cur = word_addr(r[0])
        if sum(t["debt"] - GAS_COMP for t in out if t["icr"] >= MCR) > LADDER[-1] * E18 + MIN_NET:
            break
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
    lost には、MUSD を持っている人の手持ちの償還（裁定でない）も混ざる。"""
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
    edge = edge_bps(s)
    res.update({"edge_bps": edge, "price": round(s["price"] / E18, 2), "stable_px": round(s["price"] / pool_px(s), 5), "pool_musd": round(s["avail"] / E18, 1)})
    if state.get("best_edge_bps") is None or edge > state["best_edge_bps"]:
        state["best_edge_bps"] = edge
    res["best_edge_bps"] = state.get("best_edge_bps")
    live = False
    if edge <= 0:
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
    """差が開いているとき：通る量をいくつか選び、本番と同じ取引を試算する。ガス後プラスなら True、違えば False、読めなくて分からないときは None。"""
    tail = read_tail(s)
    res["tail"] = [{"trove": t["addr"], "icr_pct": round(t["icr"] / 1e16, 1), "debt": round(t["debt"] / E18, 2),
                    "room": round(max(0, t["debt"] - GAS_COMP - MIN_NET) / E18, 2)} for t in tail]
    cands = sizes(s, tail)
    if not cands:
        if s.get("cut"):
            fail(res, "rpc_denied", "Trove の並びが途中から読めない")
            return None
        fail(res, "no_opportunity", "償還が通る量が無い（末尾の Trove に余地が無い）")
        return False
    res["opportunities"] += 1
    gp = int(rpc("eth_gasPrice", []), 16)
    if gp <= 0:                              # 12-27：0 は読めなかった値。ガス代 0 の黒字として数えない・依頼を出さない
        fail(res, "price_unreliable", "ガス単価が 0")
        return None
    good, rows = [], []                      # good：試算が通った（利益, 量, 取引, 行）。大きい順
    for amount in cands:
        tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + redeem_data(amount, max_pay_for(amount, s)).hex()}
        row = {"amount": round(amount / E18, 4)}
        rows.append(row)
        try:
            profit = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), "latest", dry_override()]), 16)
        except Exception as e:  # noqa: BLE001
            kind, name = classify_revert(e)
            row["result"] = name
            row["kind"] = kind
            if sum(x.get("kind", "").startswith("rpc_") for x in rows) > 1:
                break                        # 通信の失敗が続く：次の回に
            continue
        row.update({"result": "sim_ok", "profit_btc": round(profit / E18, 10)})
        good.append((profit, amount, tx, row))
        if len(good) > 1 and SIM_GAS * gp < good[-2][0] > profit:
            break                            # 量を減らして利益も減った：山は過ぎた（買うほど高くなり、償還は量に比例するので、山は 1 つ）。ガスで赤字になり得る小さい利益のときは、全部試す
    res["candidates"] = rows
    if not good:
        bad = next((x for x in rows if x["kind"].startswith("rpc_")), rows[0])
        fail(res, bad["kind"], bad["result"])
        return None if bad["kind"].startswith("rpc_") else False
    usd, best = s["price"] / E18 / E18, None
    # 12-27：ガス代を引いた後で選ぶ（前は引く前の 1 位だけを見て、Trove を多く閉じてガスで赤字になると、小さい黒字があっても終わっていた）。見積もりは上位 2 つ、だめなら次
    for n, (profit, amount, tx, row) in enumerate(sorted(good, key=lambda x: -x[0])):
        if n >= 2 and best[0] > 0:
            break
        try:
            gas = int(rpc("eth_estimateGas", [dict(tx, gas=hex(SIM_GAS)), "latest", dry_override()]), 16)
        except Exception:  # noqa: BLE001
            gas = GAS_FALLBACK
        cost = gas * gp
        row.update({"gas": gas, "gas_usd": round(cost * usd, 6), "net_usd": round((profit - cost) * usd, 6)})
        if best is None or profit - cost > best[0]:
            best = (profit - cost, profit, cost, amount, row)
    net, profit, cost, amount, row = best
    net *= usd
    res["candidate"] = row
    if net <= 0:
        fail(res, "sim_negative")
        return False
    res["sim_positive_now"] = 1
    # 本番の依頼。送り先は送る係（固定のプログラム）がデプロイした契約に決まる。minProfit に届かなければ契約が取り消す。同じ機会は間を空ける
    old = state.get("intent") or {"t": 0, "amount": 0}
    if t0 - old["t"] >= INTENT_AGAIN_SEC or abs(amount - old["amount"]) > old["amount"] // 10:
        state["intent"] = {"t": t0, "amount": amount}
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"償還 {row['amount']:.2f} MUSD 純益 {net:.4f} ドル",
                                              "data": "0x" + redeem_data(amount, max_pay_for(amount, s), min_profit_for(profit, cost)).hex()})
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


# MezoRedeemArb の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x60806040526004361061004c575f3560e01c80637a4e4ecf146100575780638da5cb5b14610078578063a28d57d8146100b3578063af0a971a146100d2578063fa461e33146100ff575f80fd5b3661005357005b5f80fd5b348015610062575f80fd5b50610076610071366004610c48565b61011e565b005b348015610083575f80fd5b505f54610096906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b3480156100be575f80fd5b50600154610096906001600160a01b031681565b3480156100dd575f80fd5b506100f16100ec366004610c72565b610163565b6040519081526020016100aa565b34801561010a575f80fd5b50610076610119366004610ca1565b610733565b5f546001600160a01b03163314610148576040516330cd747160e01b815260040160405180910390fd5b5f5461015f9083906001600160a01b031683610b35565b5050565b5f80546001600160a01b0316331461018e576040516330cd747160e01b815260040160405180910390fd5b6002546001600160a01b0316156101b857604051633ef3337560e01b815260040160405180910390fd5b6001546001600160a01b031660c084013515806101df57506001600160ff1b038460c00135115b806101ec575060e0840135155b8061021757506001600160a01b03811661020c60c0860160a08701610d1a565b6001600160a01b0316145b8061023657505f61022b6020860186610d1a565b6001600160a01b0316145b1561025457604051632171b80b60e01b815260040160405180910390fd5b5f6102626020860186610d1a565b6001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa15801561029d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102c19190610d3c565b90505f6102d16020870187610d1a565b6001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa15801561030c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103309190610d3c565b90505f836001600160a01b0316836001600160a01b0316148015610374575061035f60c0880160a08901610d1a565b6001600160a01b0316826001600160a01b0316145b15610381575060016103df565b836001600160a01b0316826001600160a01b03161480156103c257506103ad60c0880160a08901610d1a565b6001600160a01b0316836001600160a01b0316145b6103df57604051632171b80b60e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610423573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104479190610d57565b90506104566020890189610d1a565b600280546001600160a01b0319166001600160a01b03929092169190911790556104836020890189610d1a565b6001600160a01b031663128acb0830846104a060c08d0135610d82565b866104bf5773fffd8963efd1fc6a506488495d951d5263988d256104c6565b6401000276a45b8d6040516020016104d79190610d9c565b6040516020818303038152906040526040518663ffffffff1660e01b8152600401610506959493929190610e71565b60408051808303815f875af1158015610521573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105459190610ecd565b5050600280546001600160a01b03191690555f61056860c08a0160a08b01610d1a565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156105ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105d09190610d57565b905080156105f95760405163617d951d60e01b8152600481018290526024015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038816906370a0823190602401602060405180830381865afa15801561063d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106619190610d57565b9050828111610670575f61067a565b61067a8382610eef565b975087158061068857508888105b156106b05760405163c7cdcdad60e01b815260048101899052602481018a90526044016105f0565b5f546106c79088906001600160a01b031683610b35565b6106d760408b0160208c01610d1a565b6001600160a01b03167ff3a670cd3af7d64b488926880889d08a8585a138ff455227af6737339a1ec2628b60c001358a60405161071e929190918252602082015260400190565b60405180910390a25050505050505092915050565b6002546001600160a01b03163314158061075657506002546001600160a01b0316155b1561077457604051630d84beff60e31b815260040160405180910390fd5b5f61078182840184610f08565b90505f851315801561079357505f8413155b156107b157604051632171b80b60e01b815260040160405180910390fd5b5f8086136107bf57846107c1565b855b90508160e001518111156107f85760e0820151604051639980909160e01b81526105f0918391600401918252602082015260400190565b60a08201516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610840573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108649190610d57565b90508260c0015181101561088b57604051632171b80b60e01b815260040160405180910390fd5b5f83606001516001600160a01b0316630fdb11cf6040518163ffffffff1660e01b81526004016020604051808303815f875af11580156108cd573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108f19190610d57565b608085015160405163098a26dd60e11b81526004810185905260248101839052603260448201529192505f9182916001600160a01b0316906313144dba90606401606060405180830381865afa15801561094d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109719190610fcc565b509150915085602001516001600160a01b0316633db23605858489604001516001600160a01b031663b72703ac876040518263ffffffff1660e01b81526004016109ca91906001600160a01b0391909116815260200190565b602060405180830381865afa1580156109e5573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a099190610d3c565b6040516001600160e01b031960e086901b16815260048101939093526001600160a01b039182166024840152811660448301528516606482015260848101849052603260a482015260c4015f604051808303815f87803b158015610a6b575f80fd5b505af1158015610a7d573d5f803e3d5ffd5b5050505060a08601516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610ac9573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610aed9190610d57565b90508015610b115760405163617d951d60e01b8152600481018290526024016105f0565b600154610b28906001600160a01b03163388610b35565b5050505050505050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610b909190611000565b5f604051808303815f865af19150503d805f8114610bc9576040519150601f19603f3d011682016040523d82523d5f602084013e610bce565b606091505b5091509150811580610bfc5750805115801590610bfc575080806020019051810190610bfa919061101b565b155b15610c1a57604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b6001600160a01b0381168114610c35575f80fd5b50565b8035610c4381610c21565b919050565b5f8060408385031215610c59575f80fd5b8235610c6481610c21565b946020939093013593505050565b5f80828403610120811215610c85575f80fd5b61010080821215610c94575f80fd5b9395938601359450505050565b5f805f8060608587031215610cb4575f80fd5b8435935060208501359250604085013567ffffffffffffffff80821115610cd9575f80fd5b818701915087601f830112610cec575f80fd5b813581811115610cfa575f80fd5b886020828501011115610d0b575f80fd5b95989497505060200194505050565b5f60208284031215610d2a575f80fd5b8135610d3581610c21565b9392505050565b5f60208284031215610d4c575f80fd5b8151610d3581610c21565b5f60208284031215610d67575f80fd5b5051919050565b634e487b7160e01b5f52601160045260245ffd5b5f600160ff1b8201610d9657610d96610d6e565b505f0390565b61010081018235610dac81610c21565b6001600160a01b039081168352602084013590610dc882610c21565b9081166020840152604084013590610ddf82610c21565b166040830152610df160608401610c38565b6001600160a01b03166060830152610e0b60808401610c38565b6001600160a01b03166080830152610e2560a08401610c38565b6001600160a01b03811660a08401525060c083013560c083015260e083013560e083015292915050565b5f5b83811015610e69578181015183820152602001610e51565b50505f910152565b5f60018060a01b038088168352861515602084015285604084015280851660608401525060a0608083015282518060a0840152610eb58160c0850160208701610e4f565b601f01601f19169190910160c0019695505050505050565b5f8060408385031215610ede575f80fd5b505080516020909101519092909150565b81810381811115610f0257610f02610d6e565b92915050565b5f610100808385031215610f1a575f80fd5b6040519081019067ffffffffffffffff82118183101715610f4957634e487b7160e01b5f52604160045260245ffd5b81604052610f5684610c38565b8152610f6460208501610c38565b6020820152610f7560408501610c38565b6040820152610f8660608501610c38565b6060820152610f9760808501610c38565b6080820152610fa860a08501610c38565b60a082015260c084013560c082015260e084013560e0820152809250505092915050565b5f805f60608486031215610fde575f80fd5b8351610fe981610c21565b602085015160409095015190969495509392505050565b5f8251611011818460208701610e4f565b9190910192915050565b5f6020828403121561102b575f80fd5b81518015158114610d35575f80fdfea2646970667358221220da1a7583f7125233fd31b8134d1989c4b006d079878b67e86bb82f770796d40464736f6c63430008180033"

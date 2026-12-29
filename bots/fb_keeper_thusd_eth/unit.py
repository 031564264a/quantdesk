"""fb_keeper_thusd_eth：Threshold の thUSD（Ethereum。Liquity v1 の分家・担保は tBTC）の、割れた Trove の清算を呼び、呼んだ人への報酬を受け取る。元手なし・1 取引。paper。

作り手：builder-fable-pc（Claude Fable 5.2、2026-12-25）。実資金なし・送信なし・鍵なし。送るのは live/ai_live.py だけ（共有の実行契約 live/shared/Executor.sol を使う）。
まねた相手（notes/earners/2026-12-23-ethereum-liquity1-forks-thusd-lcny.md。受領書は 12-25 15:23 JST に公開 RPC で読み直した）：
  0xc0ffeebabe5d496b2dde509f9fa189c25cf29671（契約 0xe08d97e1…、関数 0x1d23a9c4）：0xd0db1c4df95bd13677da400508fdf2513b3f9a6d6e372740ce41970bcf151d63
    （ブロック 26568830。TroveManager.liquidate で 0.012847 tBTC ＋ 200 thUSD を受け取り、同じ取引で 0.549128 WETH に。ガス 0.000143 ETH）。
  0x4d04f9fad7e0f8ac42ce685c44f721e2088025cf（契約 0xbc034f23…、関数 0xd95c43e9）：0x769ec5cf007e6f96517f0437cd98e85d3cfc710b5d7ec6efff70ca21456a8a5a
    （ブロック 26568589。0.000279 tBTC ＋ 200 thUSD → プールから 0.151331 WETH。うち 0.075605 は 0x9a14c2e7… へ、0.075726 は ETH に戻して使い、送り主に残ったのは +0.00003 ETH
     ＝ ほぼ全部をだれかに払って勝っている（払い先がブロックの作り手かは未確認）。1 件目も 0.549128 のうち送り主に残ったのは +0.4945 ETH）。換金の道はこの取引を写した：
    thUSD → crvUSD（Curve 0x9e641187）→ USDC（Curve 0x4dece678）→ WETH（Uniswap v3 0xe0554a47、0.01%）、tBTC → WBTC（Uniswap v3 0x73a38006、0.01%）→ WETH（Uniswap v3 0x4585fe77、0.05%）。
    tBTC → WBTC は 1 件目の相手の道（Curve 0xb7ecb2aa）も試し、多い方を使う。
確かめたこと（12-25 15:27 JST、公開 RPC・ブロック 26,705,576。共有の実行契約を state override で仮の番地に置き、PriceFeed の中身だけ「決めた値段を返す」に置き換えた予行）：
  いまの値段（49,732 ドル）：「TroveManager: nothing to liquidate」で取り消し（正しい）。
  割れる値段の 97% と仮に置く：0xe052aa9b…（22,645 ドル）→ +3.0767 WETH、0x53c9acab…（20,768 ドル）→ +0.2904 WETH、0xc6a8f231…（3,676 ドル）→ +0.4409 WETH。2 つの道の差は 0.0001% 未満。
  ただし予行はオラクルだけを下げるので、tBTC は今日の値段（約 49,700 ドル）で売れている。本当に BTC が半分になった日の受け取りは、およそ半分（1 件目で 約 1.5 WETH）になる見込み。
期待値：ふだんは 0。BTC が 約 53% 下がった日に 1〜2 回（1 件目は担保 18.71 tBTC の 0.5% ＝ 0.0936 tBTC ＋ 200 thUSD）。取れる見込みは低い：
  借り手は 3 人だけ。相手 2 者は割れて 0〜1 ブロックで取り、利益の 1〜10 割を払って順番を買っている（30 秒おきの見張り・払わない形では遅い）。値下がりの前に持ち主が返す・足すと消える。
うまくいっている印：nearest の drop_pct が毎回出る。rehearsal の result が sim_ok で profit_weth が 約 3（仮の値段での予行）。
だめな印：rehearsal が sim_revert_route（Curve・Uniswap のプールが空・形が変わった）。broken_now が 1 以上なのに sim_revert が続く。race_cum の lost_race。
待っている出来事：係の BTC の値段が 23,345 ドル（12-25 15:27 の 49,732 ドルから −53.1%）を割る。最後に起きた日時とブロック：12-05〜06 の値下がりの日、ブロック 26568589 と 26568830。
  次に起きうる時刻：不定（BTC の大きな値下がりの時だけ）。
一度きり：いいえ（値下がりのたびに、その時割れた Trove の数だけ起きる）。
正直な限界：
  - 全体が回復の状態（全体の担保の割合 150% 未満）の時は、110% より上の Trove も清算できる。候補には入れるが、通るかは試算で決める（予行は 110% 未満の形だけ確かめた）。
  - 取り合い：割れたブロックで公開の口に出すと、ほかの見張りに写される恐れがある。送る係の「公開の口に出さない単位」の表（live/ai_live.py の PRIVATE）に足すかは判定役の判断（この単位では触らない）。
  - 見張る Trove は先頭から 40 個まで（いまは 3 個）。
やること（30 秒ごと）：
  1. 係の値段と全部の Trove（借金・担保・担保の割合）を読み、割れる値段までの距離（drop_pct）を出す。
  2. 割れた Trove があれば、本番と同じ取引（共有の実行契約の run：清算 → thUSD を売る → tBTC を売る → WETH の増分が足りなければ取り消し）を試算する。ガス後プラスなら依頼を出す。
  3. 割れていない間は、30 分に 1 回、値段だけ仮に下げた予行（rehearsal）で、手順が今のプールでも通ることを確かめる（依頼は出さない・成績に数えない）。
  4. 見ていた Trove が消えた時、先にプラスを見ていたか（won_race / lost_race / unknown）を残す。
割り込みはしない。未確定の取引は見ない。清算は公開の関数で、値段や他人の取引に触らない。自己完結（ほかの bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_keeper_thusd_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

TROVE_MANAGER = "0xfc7d41a684b7db7c817a9ddd028f9a31c2f6f893"
FEED = "0x83ae3931c5d03773755311372c0737f856657a43"       # TroveManager.priceFeed()
THUSD = "0xcfc5bd99915aaa815401c5a41a927ab7a38d29cf"
TBTC = "0x18084fba666a33d37592fa2633fd49a74dd93a88"
WBTC = "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599"
CRVUSD = "0xf939e0a03fb07f59a73314e73794be0e57ac1b4e"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
PROFIT = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"     # WETH（利益を数える通貨。ガスの通貨と同じ単位）
CURVE_THUSD = "0x9e641187391b7a5fe9ee193359408ca3894f68a2"    # Curve：coins(0)=thUSD、coins(1)=crvUSD
CURVE_CRVUSD = "0x4dece678ceceb27446b35c672dc7d61f30bad69e"   # Curve：coins(0)=USDC、coins(1)=crvUSD
CURVE_TBTC = "0xb7ecb2aa52aa64a717180e030241bc75cd946726"     # Curve：coins(0)=WBTC、coins(1)=tBTC
V3_USDC_WETH = "0xe0554a476a092703abdb3ef35c80e0d76d32939f"   # Uniswap v3 0.01%：token0=USDC
V3_TBTC_WBTC = "0x73a38006d23517a1d383c88929b2014f8835b38b"   # Uniswap v3 0.01%：token0=tBTC
V3_WBTC_WETH = "0x4585fe77225b41b697c938b018e2ac67ac5a20c0"   # Uniswap v3 0.05%：token0=WBTC
ROUTES = ("v3", "curve")                                      # tBTC → WBTC の 2 つの道。多い方を使う
SWEEP = sorted((THUSD, CRVUSD, USDC, TBTC, WBTC))             # 売り残しは owner に戻す（契約に残さない）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
MODELS = ("0xc0ffeebabe5d496b2dde509f9fa189c25cf29671", "0x4d04f9fad7e0f8ac42ce685c44f721e2088025cf")   # まねた相手

DRY_ADDR = "0x00000000000000000000000000000000000fb1e4"   # 仮の置き場所（試算はいつもここ。本番の番地は依頼を作る時だけ使う）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"  # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

E18 = 10 ** 18
MCR = 11 * 10 ** 17       # 110%（TroveManager.MCR() を 12-25 に読んだ）
CCR = 15 * 10 ** 17       # 150%（TroveManager.CCR()）
WALK = 40                 # 読む Trove の数の上限
OWNERS_TTL = 600          # Trove の名簿の読み直し（数が変わればすぐ読み直す）
REHEARSE_EVERY_SEC = 1800
REHEARSE_PCT = 97         # 予行の値段：割れる値段の 97%
INTENT_AGAIN_SEC = 120    # 同じ Trove の依頼を出し直すまでの間
GAS_FALLBACK = 1_300_000  # 相手の取引は 956,100〜1,258,168
SIM_GAS = 8_000_000
MIN_NET_USD = 0.05
MIN_SQRT = 4295128740

SESSION = requests.Session()
_SEL = {}


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    if sig not in _SEL:
        _SEL[sig] = kec(sig.encode())[:4]
    return _SEL[sig]


def cd(sig, *a):
    t = sig[sig.index("(") + 1:-1]
    return sel(sig) + (encode(t.split(","), list(a)) if t else b"")


S_RUN = sel("run((address,address,address,uint256,bytes)[],address,uint256,address[])")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
E_NOPROFIT = sel("NoProfit(uint256,uint256)")
E_STEP = sel("StepFailed(uint256,bytes)")
RUN_TYPES = ["(address,address,address,uint256,bytes)[]", "address", "uint256", "address[]"]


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


def read_many(calls):
    """まとめて読む。→ [bytes か None]"""
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls]])
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex(), "gas": hex(SIM_GAS)}, "latest"])
    return [bytes(r) if ok and len(r) >= 32 else None for ok, r in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。清算そのものの取り消しは protocol、換金の手順の取り消しは route。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] == "0x" + E_STEP.hex():
        try:
            i, ret = decode(["uint256", "bytes"], bytes.fromhex(d[10:]))
        except Exception:  # noqa: BLE001
            return "sim_revert_protocol", "StepFailed:?"
        why = ""
        if ret[:4] == bytes.fromhex("08c379a0"):
            try:
                why = ":" + decode(["string"], ret[4:])[0][:50]
            except Exception:  # noqa: BLE001
                pass
        return ("sim_revert_protocol" if i == 0 else "sim_revert_route"), f"step{i}{why}"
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

def liq_price(t):
    """この Trove が割れる（担保の割合 110% を切る）係の値段。"""
    return t["debt"] * MCR // t["coll"] if t["coll"] else 0


def drop_pct(t, price):
    """割れるまでに要る値下がり（%）。もう割れていれば 0 以下。"""
    return round((1 - liq_price(t) / price) * 100, 2)


def view(t, price):
    return {"trove": t["addr"], "icr_pct": round(t["icr"] / 1e16, 2), "debt": round(t["debt"] / E18, 2), "coll_tbtc": round(t["coll"] / E18, 6),
            "liq_price": round(liq_price(t) / E18, 1), "drop_pct": drop_pct(t, price)}


def is_candidate(t, tcr):
    """清算できそうか：110% 未満、または全体が回復の状態（150% 未満）で全体より低い（tcr が None ＝ 読めない間は、110% 未満だけ）。通るかは試算で決める。"""
    return t["icr"] < MCR or (tcr is not None and tcr < CCR and t["icr"] < tcr)


def v3_sell(pool, tok, me):
    """Uniswap v3 で token0 を全部売る（額は実行時の残高を差し込む。支払いは共有の契約の呼び返し）。"""
    return (pool, pool, tok, 68, cd("swap(address,bool,int256,uint160,bytes)", me, True, 0, MIN_SQRT, b""))


def curve_sell(pool, tok, i, j):
    """Curve で全部売る：承認（額は残高）→ exchange(i, j, 残高, 0)。"""
    return [(tok, ZERO, tok, 36, cd("approve(address,uint256)", pool, 0)), (pool, ZERO, tok, 68, cd("exchange(int128,int128,uint256,uint256)", i, j, 0, 0))]


def steps_for(borrower, route, me):
    """清算 → thUSD を WETH へ → tBTC を WETH へ。"""
    s = [(TROVE_MANAGER, ZERO, ZERO, 0, cd("liquidate(address)", borrower))]
    s += curve_sell(CURVE_THUSD, THUSD, 0, 1) + curve_sell(CURVE_CRVUSD, CRVUSD, 1, 0) + [v3_sell(V3_USDC_WETH, USDC, me)]
    s += [v3_sell(V3_TBTC_WBTC, TBTC, me)] if route == "v3" else curve_sell(CURVE_TBTC, TBTC, 1, 0)
    return s + [v3_sell(V3_WBTC_WETH, WBTC, me)]


def run_data(borrower, route, min_profit, me=DRY_ADDR):
    """本番で送るのと同じ calldata（共有の実行契約の run）。"""
    return S_RUN + encode(RUN_TYPES, [steps_for(borrower, route, me), PROFIT, min_profit, SWEEP])


def const_feed_code(price):
    """「fetchPrice() が決めた値段を返すだけ」の実行後バイトコード（予行で PriceFeed に仮に置く。本番では使わない）。"""
    return "0x7f" + price.to_bytes(32, "big").hex() + "5f5260205ff3"


def dry_override(feed_price=None):
    """共有の契約を仮の番地に置く state override。feed_price を渡すと、予行用に係の値段も仮に置く。"""
    ov = {DRY_ADDR: {"code": RUNTIME}}
    if feed_price:
        ov[FEED] = {"code": const_feed_code(feed_price)}
    return ov


def min_profit_for(profit, cost):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。ガス代の 1.5 倍に届かなければ None（依頼を出さない）。"""
    low = cost * 3 // 2 + 1
    return None if profit < low else max(profit // 2, low)


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


# ---------- 読む ----------

def read_troves(state, now):
    """係の値段・全体の担保の割合・全部の Trove。→ (値段, 全体の割合（読めなければ None）, [Trove], {読めなかった番地}) 。値段か名簿が読めなければ (None, 0, [], 空)"""
    r = read_many([(FEED, cd("fetchPrice()")), (TROVE_MANAGER, cd("getTroveOwnersCount()"))])
    if any(x is None for x in r) or word_int(r[0]) == 0:
        return None, 0, [], set()
    price, n = word_int(r[0]), word_int(r[1])
    if n != state.get("owners_n") or now - state.get("owners_t", 0) >= OWNERS_TTL:
        got = read_many([(TROVE_MANAGER, cd("TroveOwners(uint256)", i)) for i in range(min(n, WALK))]) if n else []
        if any(x is None for x in got):
            return None, 0, [], set()
        state.update({"owners": ["0x" + x[12:32].hex() for x in got], "owners_n": n, "owners_t": now})
    owners = state.get("owners") or []
    if not owners:
        return price, 0, [], set()
    q = read_many([(TROVE_MANAGER, cd("getTCR(uint256)", price))] + [(TROVE_MANAGER, cd("getEntireDebtAndColl(address)", a)) for a in owners])
    out, unread = [], set()
    for a, x in zip(owners, q[1:]):
        if x is None or len(x) < 64:
            state["owners_t"] = 0          # 名簿が古い。次の回に読み直す
            unread.add(a)                  # 12-27：読めないだけの建玉を、消えたと数えない
            continue
        debt, coll = word_int(x, 0), word_int(x, 1)      # Liquity v1：(借金, 担保, 配られた借金, 配られた担保)。上の 2 つは配られた分を含む
        if debt:
            out.append({"addr": a, "debt": debt, "coll": coll, "icr": coll * price // debt})
    tcr = q[0]
    if not tcr:                                                                      # 12-27：読めない時は 0 とせず、その場で 1 回だけ読み直す
        try:
            tcr = read_many([(TROVE_MANAGER, cd("getTCR(uint256)", price))])[0]
        except Exception:  # noqa: BLE001
            tcr = None                                                               # 12-29：読み直しが落ちても、110% 未満の試算と依頼は止めない
    return price, word_int(tcr) if tcr else None, out, unread


def simulate(borrower, feed_price=None):
    """本番と同じ手順を仮の番地で動かす。最低利益を大きくして呼び、NoProfit に出る額を儲けとして読む。→ (利益の wei, 道) 。取り消しは例外。"""
    best, err = None, None
    for route in ROUTES:
        tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(borrower, route, 2 ** 200).hex(), "gas": hex(SIM_GAS)}
        try:
            rpc("eth_call", [tx, "latest", dry_override(feed_price)])
            err = err or RpcError({"message": "execution reverted", "data": "0x"})      # 通るはずが無い（最低利益が大きすぎる）
        except RpcError as e:
            if e.data[:10] == "0x" + E_NOPROFIT.hex():
                got = int(e.data[10:74], 16)
                if best is None or got > best[0]:
                    best = (got, route)
            else:
                err = err or e
    if best is None:
        raise err
    return best


def rehearse(state, t, now):
    """割れていない間の予行：係の値段だけ仮に下げて、手順が今のプールで通るかを見る。依頼は出さない・成績に数えない。"""
    p = liq_price(t) * REHEARSE_PCT // 100
    row = {"t": int(now), "trove": t["addr"], "at_price": round(p / E18, 1)}
    try:
        profit, route = simulate(t["addr"], feed_price=p)
        row.update({"result": "sim_ok", "profit_weth": round(profit / E18, 6), "route": route})
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        row.update({"result": name, "kind": kind})
    state["rehearsal"] = row
    state["rehearse_t"] = now


def native_usd():
    """ETH のドルの値段（Uniswap v3 の USDC/WETH）。取れなければ 0。"""
    b = bytes.fromhex(rpc("eth_call", [{"to": V3_USDC_WETH, "data": "0x" + sel("slot0()").hex()}, "latest"])[2:])
    s = word_int(b)
    p = 1e12 / (s / 2 ** 96) ** 2 if s else 0
    return p if 1 < p < 1e6 else 0.0


def judge_gone(state, troves, head, res, unread=()):
    """前の回に見ていた Trove が消えた：先にプラスを見ていた → won、割れていたのにプラスを見ていない → lost、割れる前に消えた → unknown（返済・償還）。読めなかった番地（unread）は決めずに残す。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    here = {t["addr"] for t in troves} | set(unread)
    for addr, w in list(state.get("watch", {}).items()):
        if addr in here:
            continue
        k = "won_race" if w.get("positive_block") else ("lost_race" if w.get("broken_block") else "unknown")
        cum[k] += 1
        if k == "lost_race":
            fail(res, "race_lost")
        state["gone"] = (state.get("gone") or [])[-9:] + [{"trove": addr, "kind": k, "block": head, "broken_block": w.get("broken_block"), "positive_block": w.get("positive_block")}]
        state["watch"].pop(addr)


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    res.update({"head": head, "sim_positive_now": 0, "broken_now": 0, "executor": executor()})
    price, tcr, troves, unread = read_troves(state, t0)
    if price is None:
        fail(res, "rpc_denied", "PriceFeed か Trove の名簿が読めない")      # 12-27：「機会なし」と数えると、見えていないことが分からない
        return
    if "watch" in state:
        judge_gone(state, troves, head, res, unread)
    watch = state.setdefault("watch", {})
    for t in troves:
        watch.setdefault(t["addr"], {"first_block": head})
    res.update({"price": round(price / E18, 2), "tcr_pct": None if tcr is None else round(tcr / 1e16, 2), "troves": [view(t, price) for t in troves][:10], "n_troves": len(troves),
                "race_cum": state.get("race_cum"), "gone": (state.get("gone") or [])[-3:]})
    if unread:
        fail(res, "rpc_denied", f"Trove が {len(unread)} 個読めない（次の回に読み直す）")
    elif tcr is None:
        fail(res, "rpc_denied", "全体の担保の割合が読めない（110% 未満だけを候補にする）")
    if not troves:
        if not unread:
            fail(res, "no_opportunity", "Trove が無い（全部閉じた）")
        res["rehearsal"] = state.get("rehearsal")
        return
    res["nearest"] = min((view(t, price) for t in troves), key=lambda v: v["drop_pct"])
    broken = [t for t in troves if is_candidate(t, tcr)]
    res["broken_now"] = len(broken)
    if not broken:
        if tcr is not None:
            fail(res, "no_opportunity")
        if t0 - state.get("rehearse_t", 0) >= REHEARSE_EVERY_SEC:
            rehearse(state, min(troves, key=lambda t: t["icr"]), t0)
        res["rehearsal"] = state.get("rehearsal")
        res["sec"] = round(time.time() - t0, 2)
        return
    res["rehearsal"] = state.get("rehearsal")
    usd = gas_price = None
    for t in sorted(broken, key=lambda t: t["icr"]):
        w = watch[t["addr"]]
        new = "broken_block" not in w
        w.setdefault("broken_block", head)
        if new:
            res["opportunities"] += 1
        row = {"trove": t["addr"], "icr_pct": round(t["icr"] / 1e16, 2)}
        res.setdefault("candidates", []).append(row)
        try:
            profit, route = simulate(t["addr"])
        except Exception as e:  # noqa: BLE001
            kind, name = classify_revert(e)
            row.update({"result": name, "kind": kind})
            fail(res, kind, name)
            continue
        try:
            tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(t["addr"], route, 1).hex(), "gas": hex(SIM_GAS)}
            gas, guess = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16), 0
        except Exception:  # noqa: BLE001
            gas, guess = GAS_FALLBACK, 1
        if gas_price is None:
            gas_price, usd = int(rpc("eth_gasPrice", []), 16), native_usd()
        cost = gas * gas_price
        row.update({"result": "sim_ok", "route": route, "profit_raw": profit, "profit_weth": round(profit / E18, 6), "gas": gas, "gas_guess": guess, "gas_weth": round(cost / E18, 6)})
        if not usd:
            fail(res, "price_unreliable")
            continue
        net = (profit - cost) / E18 * usd
        row["net_usd"] = round(net, 4)
        if net < MIN_NET_USD:
            fail(res, "sim_negative" if net <= 0 else "dust_skipped")
            continue
        res["sim_positive_now"] += 1
        # 本番の依頼。共有の契約がまだ無い間は、プラスを数えるだけで出さない。minProfit に届かなければ契約が取り消す
        me, mp = executor(), min_profit_for(profit, cost)
        if me and mp and t0 - w.get("intent_t", 0) >= INTENT_AGAIN_SEC:
            w["intent_t"] = t0
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"thUSD の清算の報酬 {t['addr'][:10]} 純益 {net:.2f} ドル",
                                                  "data": "0x" + run_data(t["addr"], route, mp, me).hex()})
        if not w.get("positive_block"):      # 同じ Trove は 1 回だけ数える
            w["positive_block"] = head
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    res["sec"] = round(time.time() - t0, 2)


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"

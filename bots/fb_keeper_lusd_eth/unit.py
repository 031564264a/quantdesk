"""fb_keeper_lusd_eth：Liquity v1（Ethereum、LUSD。担保は ETH）の、割れた Trove の清算を呼び、呼んだ人への報酬を受け取る。元手なし・1 取引。paper。

作り手：earner-fable-pc（Claude Fable 5.2、2026-12-25）。実資金なし・送信なし・鍵なし。送るのは live/ai_live.py だけ。
まねた相手（notes/earners/2026-12-23-ethereum-liquity1-forks-thusd-lcny.md。Liquity v1 の分家 thUSD・LCNY の 12-05〜06 の清算）：
  0xc0ffeebabe5d496b2dde509f9fa189c25cf29671：0xd0db1c4df95bd13677da400508fdf2513b3f9a6d6e372740ce41970bcf151d63（ブロック 26,568,830。担保の 0.5% ＋ 200 thUSD → +0.4945 ETH）。
  0x3671d59291423c6151eb61205385aa11c541ae0a：0x3e754002c341574ec0cebf59ada8ac4002b636f3e80d3878c1e957cc65af740d（LCNY。割れてから約 30 分残っていた）。
  同じ関数（TroveManager.liquidate）・同じ報酬の形（担保の 0.5% ＋ 200 枚）の本家に当てた（まねた型を全部のチェーン・本家に当てる。earner.md の優先順 0e）。
  型 × チェーンの表では「Liquity V1 ＠ Ethereum（預かり 約 1.05 億ドル）」が fb_keeper_liquity2_eth の名前で「単位あり」と出ていたが、あれは v2 だけで、本家 v1 の清算を見る単位は無かった。
確かめたこと（12-25 15:35 JST、公開 RPC・ブロック 26,705,608。live/Contract.sol を state override で仮の番地に置き、PriceFeed 0x4c517d4e… の中身だけ「決めた値段を返す」に置き換えた）：
  いまの値段（ETH 1,571.7 ドル）：「TroveManager: nothing to liquidate」で取り消し（正しい）。
  1,006 ドルと仮に置く：通る。末尾の Trove 0x6cc60a0b…（担保 40 ETH・負債 37,716 LUSD）で、WETH +0.2（担保の 0.5%）と USDC +200.91（LUSD 200 を Uniswap v3 の LUSD/USDC 0.05% で売った分）。
  ガスの見積もり 701,231・gasPrice 約 0.076 gwei → 1 回 約 0.000053 ETH（約 0.08 ドル）。
期待値：1 回 約 400 ドル（末尾の Trove。ETH 1,037 ドル＝いまから −34% で割れる）。2 番目の Trove 0xe3935519…（担保 2,380.5 ETH）は ETH 851 ドル（−46%）で、報酬は 11.9 ETH ＋ 200 LUSD。
  取れる見込みは低い：本家の清算は昔から同じブロックの取り合い（非公開の口を使う相手）。30 秒おきの見張りでは遅い。割れる前に返済・償還されることも多い。
うまくいっている印：rehearsal の result が sim_ok で、weth が 約 0.2・out が 約 200（仮の値段での予行）。nearest の drop_pct が毎回出る。
だめな印：rehearsal が sim_revert_*（プールが空・清算の形が変わった）。broken_now が 1 以上なのに sim_revert が続く。race_cum の lost_race ばかり。
待っている出来事：係の ETH の値段が 約 1,037 ドル（12-25 の 1,571.7 ドルから 約 −34%）を割る。最後に起きた日時とブロック：本家では未確認
  （12-05 の値下がりの日に分家の thUSD・LCNY で 3 件＝ブロック 26,565,122〜26,568,830。本家の清算の実例は読んでいない）。次に起きうる時刻：不定。
一度きり：いいえ（Trove は 65 個。割れるたびに 1 回）。
正直な限界：
  - Ethereum は live/limits.yaml のガス価格の上限しだいで送れないことがある（この単位では触らない）。
  - 全体が回復の状態（全体の健全度 150% 未満）の時だけ通る清算は見ない（いまは全体 約 457%）。安定プールの LUSD（約 585 万）が尽きた時の清算（分け直し）でも報酬は同じ形だが、未確認。
  - 予行はオラクルだけを仮に下げるので、LUSD のプールの値段はいまのまま。本当に下がった時の LUSD の売値は未確認（minOut で守る）。
  - 見るのは健全度の低い順に 6 個だけ（一覧は 10 分に 1 回読み直す）。
やること（60 秒ごと。呼び出しは 1 回 2〜3 本）：
  1. 係の値段と、健全度の低い順の Trove（6 つまで）を読み、割れる値段までの距離（drop_pct）を出す。
  2. 健全度 110% 未満の Trove があれば、本番と同じ取引（live/Contract.sol の keep）を試算する。ガス後プラスなら依頼を出す。
  3. 割れていない間は、30 分に 1 回、値段だけ仮に下げた予行（rehearsal）で、契約が今の状態でも通ることを確かめる（依頼は出さない・成績に数えない）。
  4. 見ていた Trove が消えた時、先にプラスを見ていたか（won_race / lost_race / unknown）を残す。
割り込みはしない。未確定の取引は見ない。清算は公開の関数で、値段や他人の取引に触らない。自己完結（ほかの bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_keeper_lusd_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

TROVE_MANAGER = "0xa39739ef8b0231dbfa0dcda07d7e29faabcf4bb2"   # Liquity v1 の本家（lusdToken()・sortedTroves()・priceFeed() を 12-25 に読んで下の 3 つと合うことを確かめた）
STABLE = "0x5f98805a4e8be255a32880fdec7f6728c6568ba0"     # LUSD
SORTED = "0x8fdd3fbfeb32b28fb73555518f8b361bcea741a6"     # TroveManager.sortedTroves()
FEED = "0x4c517d4e2c851ca76d7ec94b805269df0f2201de"       # TroveManager.priceFeed()
POOL = "0x4e0924d3a751be199c426d52fb1f2337fa96f736"       # Uniswap v3 の LUSD（token0）/ USDC（token1）0.05%。12-25 の中身は LUSD 1,045・USDC 27,089
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
OUT_DECIMALS = 6                                          # プールのもう片方（USDC）の桁
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
MODEL = "0xc0ffeebabe5d496b2dde509f9fa189c25cf29671"      # まねた相手（分家 thUSD の清算の勝者）

DRY_ADDR = "0x00000000000000000000000000000000000fb1a4"   # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e3"  # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

E18 = 10 ** 18
MCR = 11 * 10 ** 17       # 110%
WALK = 6                  # 健全度の低い順に読む Trove の数
TAIL_EVERY_SEC = 600      # Trove の一覧（下から WALK 個）を読み直す間隔
REHEARSE_EVERY_SEC = 1800
REHEARSE_PCT = 97         # 予行の値段：割れる値段の 97%
INTENT_AGAIN_SEC = 120    # 同じ Trove の依頼を出し直すまでの間（取り合いなので短め）
GAS_FALLBACK = 850_000    # 見積もり 701,231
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


S_KEEP = sel("keep(address,address,address,address,uint256,uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_FETCH, S_GETLAST, S_GETPREV = sel("fetchPrice()"), sel("getLast()"), sel("getPrev(address)")
S_ICR, S_DEBTCOLL = sel("getCurrentICR(address,uint256)"), sel("getEntireDebtAndColl(address)")
S_STATUS = sel("getTroveStatus(address)")     # 1 開いている・2 持ち主が閉じた・3 清算・4 償還
REVERT_KIND = {
    "0x" + sel("SellShort(uint256)").hex(): ("sim_revert_swap", "SellShort"),
    "0x" + sel("BadPlan()").hex(): ("sim_revert_route", "BadPlan"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("NotEnoughOut(uint256,uint256)").hex(): ("sim_negative", "NotEnoughOut"),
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


def read_many(calls):
    """まとめて読む。→ [bytes か None]"""
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls]])
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"])
    return [bytes(r) if ok and len(r) >= 32 else None for ok, r in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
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

def liq_price(t, price):
    """この Trove が割れる（健全度 110% を切る）係の値段。"""
    return price * MCR // t["icr"] if t["icr"] else 0


def drop_pct(t, price):
    """割れるまでに要る値下がり（%）。もう割れていれば 0 以下。"""
    return round((1 - liq_price(t, price) / price) * 100, 2)


def view(t, price):
    return {"trove": t["addr"], "icr_pct": round(t["icr"] / 1e16, 2), "debt": round(t["debt"] / E18, 2), "coll_eth": round(t["coll"] / E18, 4),
            "liq_price": round(liq_price(t, price) / E18, 1), "drop_pct": drop_pct(t, price)}


def keep_data(borrower, min_weth=1, min_out=1):
    """本番で送るのと同じ calldata。"""
    return S_KEEP + encode(["address", "address", "address", "address", "uint256", "uint256"], [POOL, TROVE_MANAGER, STABLE, borrower, min_weth, min_out])


def const_feed_code(price):
    """「fetchPrice() が決めた値段を返すだけ」の実行後バイトコード（予行で PriceFeed に仮に置く。本番では使わない）。"""
    return "0x7f" + price.to_bytes(32, "big").hex() + "5f5260205ff3"


def dry_override(owner=DRY_OWNER, feed_price=None):
    """未デプロイの契約を仮のアドレスに置く state override（owner・weth は slot 0・1）。feed_price を渡すと、予行用に係の値段も仮に置く。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    ov = {DRY_ADDR: {"code": RUNTIME, "stateDiff": {"0x" + "0" * 64: word(owner), "0x" + "0" * 63 + "1": word(WETH)}}}
    if feed_price:
        ov[FEED] = {"code": const_feed_code(feed_price)}
    return ov


def min_profit_for(profit, cost_native):
    """本番の minWeth：試算の WETH の増分の半分と、ガス代の 1.5 倍の大きい方。試算の増分は超えない。"""
    return max(1, min(profit, max(profit // 2, cost_native * 3 // 2)))


def min_out_for(out, short=0):
    """本番の minOut：試算で売れた額の 9 割（LUSD の値段が動いても、1 割より多く欠けたら取り消す）。
    12-27：minWeth は試算の WETH で頭打ちになるので、ガス代の 1.5 倍に足りない分（short）をこちらで補う。試算の額は超えない。"""
    return max(1, min(out, max(out * 9 // 10, short)))


def usd_of(weth, out, price):
    """WETH の増分（係の値段で）＋ 売って得た USDC。"""
    return weth * price / E18 / E18 + out / 10 ** OUT_DECIMALS


# ---------- 読む ----------

def read_tail():
    """健全度の低い順に、下から WALK 個の Trove の番地。"""
    r = read_many([(SORTED, S_GETLAST)])
    if r[0] is None:
        return None
    cur, out = word_addr(r[0]), []
    for _ in range(WALK):
        if cur == ZERO:
            break
        out.append(cur)
        q = read_many([(SORTED, S_GETPREV + encode(["address"], [cur]))])
        if q[0] is None:
            break
        cur = word_addr(q[0])
    return out


def read_troves(state=None, now=0):
    """係の値段と、健全度の低い順の Trove。→ (値段, [Trove]) 。読めなければ (None, [])。一覧は TAIL_EVERY_SEC ごとか、末尾が変わった時に読み直す。"""
    state = {} if state is None else state
    r = read_many([(FEED, S_FETCH), (SORTED, S_GETLAST)])
    if any(x is None for x in r) or word_int(r[0]) == 0:
        return None, []
    price, last = word_int(r[0]), word_addr(r[1])
    tail = state.get("tail")
    if not tail or tail[0] != last or now - state.get("tail_t", 0) >= TAIL_EVERY_SEC:
        tail = read_tail()
        if tail is None:
            return None, []
        state["tail"], state["tail_t"] = tail, now
    if not tail:
        return price, []
    calls = []
    for a in tail:
        calls += [(TROVE_MANAGER, S_ICR + encode(["address", "uint256"], [a, price])), (TROVE_MANAGER, S_DEBTCOLL + encode(["address"], [a]))]
    q = read_many(calls)
    out = []
    for i, a in enumerate(tail):
        icr, dc = q[2 * i], q[2 * i + 1]
        if icr is None or dc is None or word_int(dc, 0) == 0:
            continue                       # 閉じた Trove
        # 本家の getEntireDebtAndColl：(負債, 担保, 負債の分け直し待ち, 担保の分け直し待ち)。負債・担保は待ちの分を含む
        out.append({"addr": a, "icr": word_int(icr), "debt": word_int(dc, 0), "coll": word_int(dc, 1)})
    return price, sorted(out, key=lambda t: t["icr"])


def simulate(borrower, feed_price=None):
    """本番と同じ取引を仮の番地で動かす。→ (WETH の増分, 売って得た額, 取引) 。取り消しは例外。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + keep_data(borrower).hex()}
    raw = bytes.fromhex(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), "latest", dry_override(feed_price=feed_price)])[2:])
    return word_int(raw, 0), word_int(raw, 1), tx


def rehearse(state, t, price, now):
    """割れていない間の予行：係の値段だけ仮に下げて、契約が今の状態で通るかを見る。依頼は出さない・成績に数えない。"""
    p = liq_price(t, price) * REHEARSE_PCT // 100
    row = {"t": int(now), "trove": t["addr"], "at_price": round(p / E18, 1)}
    try:
        weth, out, _ = simulate(t["addr"], feed_price=p)
        row.update({"result": "sim_ok", "weth": round(weth / E18, 6), "out": round(out / 10 ** OUT_DECIMALS, 2), "usd_at_price": round(usd_of(weth, out, p), 2)})
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        row.update({"result": name, "kind": kind})
    state["rehearsal"] = row
    state["rehearse_t"] = now


def recheck(state, troves, price):
    """見ていたのに今回の一覧に無い Trove だけを読み直す（12-27：1 回読めなかっただけ・順位が上がっただけのものを「消えた」と数えない）。
    → {番地: "wait"（読めない・割れたまま開いている＝見張りを続ける）/ "open"（割れずに開いている＝順位が上がっただけ）/ "repaid"（返済・償還で閉じた）/ "closed"（閉じた）}"""
    here, calls = {t["addr"] for t in troves}, []
    miss = [a for a in state["watch"] if a not in here]
    for a in miss:
        calls += [(TROVE_MANAGER, S_ICR + encode(["address", "uint256"], [a, price])), (TROVE_MANAGER, S_STATUS + encode(["address"], [a]))]
    try:
        q = read_many(calls) if calls else []
    except Exception:  # noqa: BLE001
        q = [None] * len(calls)                # 読み直しが落ちても、この回の試算と依頼は止めない
    out = {}
    for i, a in enumerate(miss):
        icr, status = (None if x is None else word_int(x) for x in q[2 * i:2 * i + 2])
        if icr is None or icr < MCR:
            out[a] = "wait"
        elif icr < 2 ** 256 - 1:
            out[a] = "open"
        else:                                  # 負債 0 の健全度は 2^256 − 1 ＝閉じている
            out[a] = "repaid" if status in (2, 4) else "closed"
    return out


def judge_gone(state, troves, head, res, how=None):
    """前の回に見ていた Trove が消えた：割れていて先にプラスを見ていた → won、割れていたのにプラスを見ていない → lost、割れる前に消えた・返済か償還で閉じた → unknown。
    how は recheck の答え（渡さなければ、一覧に無いものは全部閉じたとみなす）。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    here = {t["addr"] for t in troves}
    for addr, w in list(state.get("watch", {}).items()):
        x = (how or {}).get(addr, "closed")
        if addr in here or x == "wait":
            continue
        if x == "open":
            state["watch"].pop(addr)
            continue
        k = "unknown" if x == "repaid" else "won_race" if w.get("positive_block") else ("lost_race" if w.get("broken_block") else "unknown")
        cum[k] += 1
        if k == "lost_race":
            fail(res, "race_lost")
        state["gone"] = (state.get("gone") or [])[-9:] + [{"trove": addr, "kind": k, "block": head, "broken_block": w.get("broken_block"), "positive_block": w.get("positive_block")}]
        state["watch"].pop(addr)


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    res.update({"head": head, "sim_positive_now": 0, "broken_now": 0})
    price, troves = read_troves(state, t0)
    if price is None:
        fail(res, "rpc_denied", "PriceFeed か SortedTroves が読めない")      # 12-27：「機会なし」と数えると、見えていないことが分からない
        return
    if "watch" in state:
        judge_gone(state, troves, head, res, recheck(state, troves, price))
    watch = state.setdefault("watch", {})
    for t in troves:
        watch.setdefault(t["addr"], {"first_block": head})
    res.update({"price": round(price / E18, 2), "troves": [view(t, price) for t in troves], "race_cum": state.get("race_cum"), "gone": (state.get("gone") or [])[-3:]})
    if not troves:
        fail(res, "no_opportunity", "Trove が無い（全部閉じた）")
        res["rehearsal"] = state.get("rehearsal")
        return
    res["nearest"] = min(res["troves"], key=lambda v: v["drop_pct"])
    broken = [t for t in troves if t["icr"] < MCR]
    res["broken_now"] = len(broken)
    if not broken:
        fail(res, "no_opportunity")
        if t0 - state.get("rehearse_t", 0) >= REHEARSE_EVERY_SEC:
            rehearse(state, min(troves, key=lambda t: t["icr"]), price, t0)
        res["rehearsal"] = state.get("rehearsal")
        res["sec"] = round(time.time() - t0, 2)
        return
    res["rehearsal"] = state.get("rehearsal")
    gas_price = None
    for t in sorted(broken, key=lambda t: t["icr"]):
        w = watch[t["addr"]]
        new = "broken_block" not in w
        w.setdefault("broken_block", head)
        if new:
            res["opportunities"] += 1
        row = {"trove": t["addr"], "icr_pct": round(t["icr"] / 1e16, 2)}
        res.setdefault("candidates", []).append(row)
        try:
            weth, out, tx = simulate(t["addr"])
        except Exception as e:  # noqa: BLE001
            kind, name = classify_revert(e)
            row.update({"result": name, "kind": kind})
            fail(res, kind, name)
            continue
        try:
            gas = int(rpc("eth_estimateGas", [dict(tx, gas=hex(SIM_GAS)), "latest", dry_override()]), 16)
        except Exception:  # noqa: BLE001
            gas = GAS_FALLBACK
        if gas_price is None:
            gas_price = int(rpc("eth_gasPrice", []), 16)
        cost = gas * gas_price
        net = usd_of(weth, out, price) - usd_of(cost, 0, price)
        row.update({"result": "sim_ok", "weth": round(weth / E18, 6), "out": round(out / 10 ** OUT_DECIMALS, 2), "gas": gas,
                    "gas_usd": round(usd_of(cost, 0, price), 6), "net_usd": round(net, 4)})
        if net <= 0:
            fail(res, "sim_negative")
            continue
        res["sim_positive_now"] += 1
        # 本番の依頼。送り先は送る係（固定のプログラム）がデプロイした契約に決まる。minProfit に届かなければ契約が取り消す
        if t0 - w.get("intent_t", 0) >= INTENT_AGAIN_SEC:
            w["intent_t"] = t0
            mp = min_profit_for(weth, cost)
            short = int((usd_of(cost * 3 // 2, 0, price) - usd_of(mp, 0, price)) * 10 ** OUT_DECIMALS)
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"清算の報酬 {t['addr'][:10]} 純益 {net:.2f} ドル",
                                                  "data": "0x" + keep_data(t["addr"], mp, min_out_for(out, short)).hex()})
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


# LiquityLiquidateKeeper の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x60806040526004361061004c575f3560e01c80633fc8cef3146100575780637a4e4ecf1461009357806386e45031146100b45780638da5cb5b146100e8578063fa461e3314610106575f80fd5b3661005357005b5f80fd5b348015610062575f80fd5b50600154610076906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b34801561009e575f80fd5b506100b26100ad366004610b9d565b610125565b005b3480156100bf575f80fd5b506100d36100ce366004610bc7565b61016a565b6040805192835260208301919091520161008a565b3480156100f3575f80fd5b505f54610076906001600160a01b031681565b348015610111575f80fd5b506100b2610120366004610c31565b610587565b5f546001600160a01b0316331461014f576040516330cd747160e01b815260040160405180910390fd5b5f546101669083906001600160a01b03168361062e565b5050565b5f805481906001600160a01b03163314610197576040516330cd747160e01b815260040160405180910390fd5b6002546001600160a01b0316156101c157604051633ef3337560e01b815260040160405180910390fd5b6001546001600160a01b0390811690891615806101e557506001600160a01b038816155b806102015750806001600160a01b0316876001600160a01b0316145b8061021357506001600160a01b038716155b1561023157604051632171b80b60e01b815260040160405180910390fd5b5f8061023d8b8a610713565b91509150826001600160a01b0316816001600160a01b03160361027357604051632171b80b60e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa1580156102b7573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102db9190610caa565b6040516370a0823160e01b81523060048201529091505f906001600160a01b038416906370a0823190602401602060405180830381865afa158015610322573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103469190610caa565b90506103538c8b8761088d565b5f61035f8e8d87610952565b6040516370a0823160e01b81523060048201529091505f906001600160a01b038816906370a0823190602401602060405180830381865afa1580156103a6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103ca9190610caa565b6040516370a0823160e01b81523060048201529091505f906001600160a01b038716906370a0823190602401602060405180830381865afa158015610411573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104359190610caa565b9050848211610444575f61044e565b61044e8583610cc1565b995083811161045d575f610467565b6104678482610cc1565b985089158061047557508b8a105b156104a25760405163c7cdcdad60e01b8152600481018b9052602481018d90526044015b60405180910390fd5b8815806104ae57508a89105b156104d65760405163509b42c960e01b8152600481018a9052602481018c9052604401610499565b5f546104ed9089906001600160a01b03168461062e565b5f546105049087906001600160a01b03168361062e565b8c6001600160a01b03168f6001600160a01b03167f23311233078e44e331ff8235147cab03e7e131122ad6adb898e06c40c1564d8d8c898d8860405161056c94939291909384526001600160a01b039290921660208401526040830152606082015260800190565b60405180910390a35050505050505050965096945050505050565b6003546002546001600160a01b039182169116331415806105b157506002546001600160a01b0316155b806105c357506001600160a01b038116155b156105e157604051630d84beff60e31b815260040160405180910390fd5b5f85131580156105f157505f8413155b1561060f57604051632171b80b60e01b815260040160405180910390fd5b61062781335f8813610621578661062e565b8761062e565b5050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916106899190610ce6565b5f604051808303815f865af19150503d805f81146106c2576040519150601f19603f3d011682016040523d82523d5f602084013e6106c7565b606091505b50915091508115806106f557508051158015906106f55750808060200190518101906106f39190610d12565b155b1561062757604051631fa04fcd60e11b815260040160405180910390fd5b5f805f846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610752573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107769190610d38565b90505f856001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa1580156107b5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107d99190610d38565b9050846001600160a01b0316826001600160a01b0316149350831580156108125750846001600160a01b0316816001600160a01b031614155b1561083057604051632171b80b60e01b815260040160405180910390fd5b8361083b578161083d565b805b9250846001600160a01b0316836001600160a01b0316148061086657506001600160a01b038316155b1561088457604051632171b80b60e01b815260040160405180910390fd5b50509250929050565b6040516305f0caad60e31b81526001600160a01b038381166004830152479190851690632f865568906024015f604051808303815f87803b1580156108d0575f80fd5b505af11580156108e2573d5f803e3d5ffd5b505050505f81476108f39190610cc1565b9050801561062757826001600160a01b031663d0e30db0826040518263ffffffff1660e01b81526004015f604051808303818588803b158015610934575f80fd5b505af1158015610946573d5f803e3d5ffd5b50505050505050505050565b6040516370a0823160e01b81523060048201525f906001600160a01b038416906370a0823190602401602060405180830381865afa158015610996573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109ba9190610caa565b90508015806109cf57506001600160ff1b0381115b156109ed57604051632171b80b60e01b815260040160405180910390fd5b600280546001600160a01b038087166001600160a01b03199283168117909355600380549187169190921617905563128acb0830848481610a425773fffd8963efd1fc6a506488495d951d5263988d25610a49565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610ab0573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ad49190610d53565b5050600280546001600160a01b03199081169091556003805490911690556040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa158015610b36573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b5a9190610caa565b90508015610b7e57604051632d1350cb60e11b815260048101829052602401610499565b509392505050565b6001600160a01b0381168114610b9a575f80fd5b50565b5f8060408385031215610bae575f80fd5b8235610bb981610b86565b946020939093013593505050565b5f805f805f8060c08789031215610bdc575f80fd5b8635610be781610b86565b95506020870135610bf781610b86565b94506040870135610c0781610b86565b93506060870135610c1781610b86565b9598949750929560808101359460a0909101359350915050565b5f805f8060608587031215610c44575f80fd5b8435935060208501359250604085013567ffffffffffffffff80821115610c69575f80fd5b818701915087601f830112610c7c575f80fd5b813581811115610c8a575f80fd5b886020828501011115610c9b575f80fd5b95989497505060200194505050565b5f60208284031215610cba575f80fd5b5051919050565b81810381811115610ce057634e487b7160e01b5f52601160045260245ffd5b92915050565b5f82515f5b81811015610d055760208186018101518583015201610ceb565b505f920191825250919050565b5f60208284031215610d22575f80fd5b81518015158114610d31575f80fd5b9392505050565b5f60208284031215610d48575f80fd5b8151610d3181610b86565b5f8060408385031215610d64575f80fd5b50508051602090910151909290915056fea2646970667358221220222f2ec386b421008093603f98b12c70303ca21fde7c6005f4cb22294121991a64736f6c63430008180033"

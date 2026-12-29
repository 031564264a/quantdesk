"""fb_keeper_musd_mezo：Mezo の MUSD（Liquity v1 型。担保は BTC）の、割れた Trove の清算を呼び、呼んだ人への報酬を受け取る。元手なし・1 取引。paper。

作り手：earner-fable-pc（Claude Fable 5.2、2026-12-25）。実資金なし・送信なし・鍵なし。送るのは live/ai_live.py だけ。
まねた型（競争の無い古い場所・一度きりの型。行き先のチェーンに勝者はまだいない）：
  Liquity 型の「清算を呼んだ人への報酬」。元のチェーンの勝者は Ethereum の Liquity v2 の 0x48d7fd4cfaf3a05c2ba9beba63eef700227c3dd7
  （0x020913b28107f415cb80b2acdac5ffce851c72fb90710fa73f8cc01c9259ce9b。単位 fb_keeper_liquity2_eth・fb_keeper_quill_scroll・fb_keeper_nerite_arb と同じ型）。
  Mezo の場所は、償還の相手（notes/earners/mezo-2781f296.md、0x2781f2963131728247d619fbabd99e3062bebf2c）を調べた時に見つけた。Mezo での清算の実例は無い。
確かめたこと（12-25 15:15 JST、公開 RPC・ブロック 14,129,537。live/Contract.sol を state override で仮の番地に置き、PriceFeed の中身だけ「決めた値段を返す」に置き換えた）：
  いまの値段（49,7xx ドル）：「TroveManager: nothing to liquidate」で取り消し（正しい）。
  46,000 ドル・40,000 ドルと仮に置く：通る。利益 0.004189043 BTC（MUSD 200 をプールで売った分 約 0.00396 ＋ 担保の 0.5% の 0.000233）≒ 193〜208 ドル。
  ガスの見積もり 763,289・gasPrice 1,462,500 wei → 1 回 約 0.0000011 BTC（約 0.055 ドル）。
期待値：1 回 約 190〜210 ドル × 1 回きり（末尾の Trove 0xa7f5dc59… が割れた時だけ。もう 1 つの Trove は健全度 約 359% で、割れるのは BTC が約 15,200 ドルの時）。
  取れる見込みは低い：値下がりの前に持ち主が返す・だれかが丸ごと償還する（1,801 MUSD）と消える。割れたブロックでは、ほかの見張りと取り合いになる（30 秒おきの見張りでは遅い）。
うまくいっている印：rehearsal の result が sim_ok で、profit_btc が 約 0.004（仮の値段での予行）。nearest の drop_pct が毎回出る。
だめな印：rehearsal が sim_revert_*（プールが空・清算の形が変わった）。broken_now が 1 以上なのに sim_revert が続く。race_cum の lost_race。
待っている出来事：係の BTC の値段が 約 47,180 ドル（12-25 15:15 の値段 49,7xx ドルから 約 −5.1%）を割る。最後に起きた日時とブロック：この Trove では起きたことが無い
  （12-05 の値下がりの日も清算 0 件）。次に起きうる時刻：不定（BTC が 5% 下がった時）。
一度きり：はい。
正直な限界：
  - Mezo の BTC は native で、同じ残高が 0x7b7c…0000 の ERC20 にも見える。live/ai_live.py の CASH・NATIVE_CG に mezo は無く、お金の数え方が決まるまで本番には送られない。
    ガス代の BTC も Mezo には無い（入金はオーナーだけ）。Mezo の外へ出す橋は未確認。先に審査が要るなら notes/judge/review_queue.md の行を見る。
  - 全体が回復の状態（全体の健全度 150% 未満）の時だけ通る清算は見ない（いまは全体 約 264%）。
  - 予行はオラクルだけを仮に下げるので、プールの値段はいまのまま。本当に下がった時は、プールの BTC が安くなる分だけ受け取る BTC は増える見込み（未確認）。
やること（30 秒ごと）：
  1. 係の値段と、健全度の低い順に Trove（6 つまで）を読み、割れる値段までの距離（drop_pct）を出す。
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

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_keeper_musd_mezo"
CHAIN = "mezo"
RELAY = "http://127.0.0.1:8545/paper/mezo"

TROVE_MANAGER = "0x94afb503dbca74ac3e4929baceedfce19b93c193"
STABLE = "0xdd468a1ddc392dcdbef6db6e34e89aa338f9f186"     # MUSD
SORTED = "0x8c5db4c62bf29c1c4564390d10c20a47e0b2749f"     # TroveManager.sortedTroves()
FEED = "0xc5ac5a8892230e0a3e1c473881a2de7353ffca88"       # TroveManager.priceFeed()
POOL = "0x9cbc1537d255768b431488305b1c7efc2ac95022"       # BTC（token0）/ MUSD（token1）の集中流動性のプール。手数料 0.3%
BTC = "0x7b7c000000000000000000000000000000000000"        # native の BTC の ERC20 の顔（18 桁）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
MODEL = "0x48d7fd4cfaf3a05c2ba9beba63eef700227c3dd7"      # まねた型の勝者（Ethereum の Liquity v2）

DRY_ADDR = "0x00000000000000000000000000000000000fb1a3"   # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e3"  # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

E18 = 10 ** 18
MCR = 11 * 10 ** 17       # 110%
WALK = 6                  # 健全度の低い順に読む Trove の数
REHEARSE_EVERY_SEC = 1800
REHEARSE_PCT = 97         # 予行の値段：割れる値段の 97%
INTENT_AGAIN_SEC = 120    # 同じ Trove の依頼を出し直すまでの間（取り合いなので短め）
GAS_FALLBACK = 900_000    # 見積もり 763,289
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


S_KEEP = sel("keep(address,address,address,address,uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_FETCH, S_GETLAST, S_GETPREV = sel("fetchPrice()"), sel("getLast()"), sel("getPrev(address)")
S_ICR, S_DEBTCOLL = sel("getCurrentICR(address,uint256)"), sel("getEntireDebtAndColl(address)")
S_STATUS = sel("getTroveStatus(address)")     # 1 開いている・2 持ち主が閉じた・3 清算・4 償還
REVERT_KIND = {
    "0x" + sel("SellShort(uint256)").hex(): ("sim_revert_swap", "SellShort"),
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
    return {"trove": t["addr"], "icr_pct": round(t["icr"] / 1e16, 2), "debt": round(t["debt"] / E18, 2), "coll_btc": round(t["coll"] / E18, 6),
            "liq_price": round(liq_price(t, price) / E18, 1), "drop_pct": drop_pct(t, price)}


def keep_data(borrower, min_profit=1):
    """本番で送るのと同じ calldata。"""
    return S_KEEP + encode(["address", "address", "address", "address", "uint256"], [POOL, TROVE_MANAGER, STABLE, borrower, min_profit])


def const_feed_code(price):
    """「fetchPrice() が決めた値段を返すだけ」の実行後バイトコード（予行で PriceFeed に仮に置く。本番では使わない）。"""
    return "0x7f" + price.to_bytes(32, "big").hex() + "5f5260205ff3"


def dry_override(owner=DRY_OWNER, feed_price=None):
    """未デプロイの契約を仮のアドレスに置く state override（owner・btc は slot 0・1）。feed_price を渡すと、予行用に係の値段も仮に置く。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    ov = {DRY_ADDR: {"code": RUNTIME, "stateDiff": {"0x" + "0" * 64: word(owner), "0x" + "0" * 63 + "1": word(BTC)}}}
    if feed_price:
        ov[FEED] = {"code": const_feed_code(feed_price)}
    return ov


def min_profit_for(profit, cost_native):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, cost_native * 3 // 2)))


# ---------- 読む ----------

def read_troves():
    """係の値段と、健全度の低い順の Trove。→ (値段, [Trove]) 。読めなければ (None, [])"""
    r = read_many([(FEED, S_FETCH), (SORTED, S_GETLAST)])
    if any(x is None for x in r) or word_int(r[0]) == 0:
        return None, []
    price, cur, out = word_int(r[0]), word_addr(r[1]), []
    for _ in range(WALK):
        if cur == ZERO:
            break
        a = encode(["address"], [cur])
        q = read_many([(SORTED, S_GETPREV + a), (TROVE_MANAGER, S_ICR + encode(["address", "uint256"], [cur, price])), (TROVE_MANAGER, S_DEBTCOLL + a)])
        # getEntireDebtAndColl：(担保, 元本, 利息, …)。12-27：この人だけ読めないときは飛ばして先へ進む（後ろの人まで消えた扱いにしない）
        if q[1] is not None and q[2] is not None:
            out.append({"addr": cur, "icr": word_int(q[1]), "coll": word_int(q[2], 0), "debt": word_int(q[2], 1) + word_int(q[2], 2)})
        if q[0] is None:
            break
        cur = word_addr(q[0])
    return price, out


def simulate(borrower, feed_price=None):
    """本番と同じ取引を仮の番地で動かす。→ (利益の wei, 取引) 。取り消しは例外。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + keep_data(borrower).hex()}
    return int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), "latest", dry_override(feed_price=feed_price)]), 16), tx


def rehearse(state, t, price, now):
    """割れていない間の予行：係の値段だけ仮に下げて、契約が今の状態で通るかを見る。依頼は出さない・成績に数えない。"""
    p = liq_price(t, price) * REHEARSE_PCT // 100
    row = {"t": int(now), "trove": t["addr"], "at_price": round(p / E18, 1)}
    try:
        profit, _ = simulate(t["addr"], feed_price=p)
        row.update({"result": "sim_ok", "profit_btc": round(profit / E18, 9), "profit_usd_at_price": round(profit * p / E18 / E18, 2)})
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
    price, troves = read_troves()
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
    usd = price / E18 / E18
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
            profit, tx = simulate(t["addr"])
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
        net = (profit - cost) * usd
        row.update({"result": "sim_ok", "profit_btc": round(profit / E18, 9), "gas": gas, "gas_usd": round(cost * usd, 6), "net_usd": round(net, 4)})
        if net <= 0:
            fail(res, "sim_negative")
            continue
        res["sim_positive_now"] += 1
        # 本番の依頼。送り先は送る係（固定のプログラム）がデプロイした契約に決まる。minProfit に届かなければ契約が取り消す
        if t0 - w.get("intent_t", 0) >= INTENT_AGAIN_SEC:
            w["intent_t"] = t0
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"清算の報酬 {t['addr'][:10]} 純益 {net:.2f} ドル",
                                                  "data": "0x" + keep_data(t["addr"], min_profit_for(profit, cost)).hex()})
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


# MezoLiquidateKeeper の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x60806040526004361061004c575f3560e01c80637a4e4ecf146100575780638da5cb5b146100785780639e04bc63146100b3578063a28d57d8146100e0578063fa461e33146100ff575f80fd5b3661005357005b5f80fd5b348015610062575f80fd5b50610076610071366004610946565b61011e565b005b348015610083575f80fd5b505f54610096906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b3480156100be575f80fd5b506100d26100cd366004610970565b610163565b6040519081526020016100aa565b3480156100eb575f80fd5b50600154610096906001600160a01b031681565b34801561010a575f80fd5b506100766101193660046109d0565b6107a3565b5f546001600160a01b03163314610148576040516330cd747160e01b815260040160405180910390fd5b5f5461015f9083906001600160a01b03168361084a565b5050565b5f80546001600160a01b0316331461018e576040516330cd747160e01b815260040160405180910390fd5b6002546001600160a01b0316156101b857604051633ef3337560e01b815260040160405180910390fd5b6001546001600160a01b0390811690871615806101dc57506001600160a01b038616155b806101f85750806001600160a01b0316856001600160a01b0316145b8061020a57506001600160a01b038516155b1561022857604051632171b80b60e01b815260040160405180910390fd5b5f876001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610265573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102899190610a49565b90505f886001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa1580156102c8573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102ec9190610a49565b90505f876001600160a01b0316836001600160a01b03161480156103215750836001600160a01b0316826001600160a01b0316145b1561032e5750600161037d565b876001600160a01b0316826001600160a01b03161480156103605750836001600160a01b0316836001600160a01b0316145b61037d57604051632171b80b60e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa1580156103c1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103e59190610a6b565b6040516305f0caad60e31b81526001600160a01b038a81166004830152919250908b1690632f865568906024015f604051808303815f87803b158015610429575f80fd5b505af115801561043b573d5f803e3d5ffd5b50506040516370a0823160e01b81523060048201525f92506001600160a01b038c1691506370a0823190602401602060405180830381865afa158015610483573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104a79190610a6b565b90506001600160ff1b038111156104d157604051632171b80b60e01b815260040160405180910390fd5b801561066f57600280546001600160a01b03808f166001600160a01b0319928316811790935560038054918e169190921617905563128acb083085848161052c5773fffd8963efd1fc6a506488495d951d5263988d25610533565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af115801561059a573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105be9190610a82565b5050600280546001600160a01b03199081169091556003805490911690556040516370a0823160e01b81523060048201525f906001600160a01b038c16906370a0823190602401602060405180830381865afa158015610620573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106449190610a6b565b9050801561066d57604051632d1350cb60e11b8152600481018290526024015b60405180910390fd5b505b6040516370a0823160e01b81523060048201525f906001600160a01b038816906370a0823190602401602060405180830381865afa1580156106b3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106d79190610a6b565b90508281116106e6575f6106f0565b6106f08382610aa4565b97508715806106fe57508888105b156107265760405163c7cdcdad60e01b815260048101899052602481018a9052604401610664565b5f5461073d9088906001600160a01b03168361084a565b896001600160a01b03168c6001600160a01b03167fe6a62bd05c4e44d028e610cd5db779813285aefd3aecaa283db1afdbfeba7f2b848b60405161078b929190918252602082015260400190565b60405180910390a35050505050505095945050505050565b6003546002546001600160a01b039182169116331415806107cd57506002546001600160a01b0316155b806107df57506001600160a01b038116155b156107fd57604051630d84beff60e31b815260040160405180910390fd5b5f851315801561080d57505f8413155b1561082b57604051632171b80b60e01b815260040160405180910390fd5b61084381335f881361083d578661084a565b8761084a565b5050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916108a59190610ac9565b5f604051808303815f865af19150503d805f81146108de576040519150601f19603f3d011682016040523d82523d5f602084013e6108e3565b606091505b5091509150811580610911575080511580159061091157508080602001905181019061090f9190610af5565b155b1561084357604051631fa04fcd60e11b815260040160405180910390fd5b6001600160a01b0381168114610943575f80fd5b50565b5f8060408385031215610957575f80fd5b82356109628161092f565b946020939093013593505050565b5f805f805f60a08688031215610984575f80fd5b853561098f8161092f565b9450602086013561099f8161092f565b935060408601356109af8161092f565b925060608601356109bf8161092f565b949793965091946080013592915050565b5f805f80606085870312156109e3575f80fd5b8435935060208501359250604085013567ffffffffffffffff80821115610a08575f80fd5b818701915087601f830112610a1b575f80fd5b813581811115610a29575f80fd5b886020828501011115610a3a575f80fd5b95989497505060200194505050565b5f60208284031215610a59575f80fd5b8151610a648161092f565b9392505050565b5f60208284031215610a7b575f80fd5b5051919050565b5f8060408385031215610a93575f80fd5b505080516020909101519092909150565b81810381811115610ac357634e487b7160e01b5f52601160045260245ffd5b92915050565b5f82515f5b81811015610ae85760208186018101518583015201610ace565b505f920191825250919050565b5f60208284031215610b05575f80fd5b81518015158114610a64575f80fdfea264697066735822122043ec180ab4194aab3ea4095006c5dd6e2f16f9c4930e46255414b9351f4b444b64736f6c63430008180033"

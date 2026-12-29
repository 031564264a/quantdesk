"""fb_redeem_etherfi_eth：ether.fi の即時の引き出し（weETH → stETH、手数料 0.1%）と市場の値段の差。元手なし・1 取引。清算以外。paper。

作り手：earner-pc（2026-12-24）。実資金なし・送信なし・鍵なし。
しくみ：weETH が市場で安くなったとき、WETH を借りて weETH を買い、EtherFiRedemptionManager.redeemWeEth（誰でも呼べる）で stETH に戻し、Curve で ETH に売って返す。
まねた相手（くわしくは notes/earners/2026-12-24-ethereum-etherfi-instant-redeem-arb.md。19 日で契約 18・残った額の合計 0.424 ETH）：
  0x4d16ebd8a910425aa05d52385cf4ec3a05e1be30 の 0xc73bbaa2ea7d7c0ff520759d9721850db478b22413c2a4ca74f733aaf40cf64b（ブロック 26559974、残り +0.1704 ETH）
  0x1b878f3af0a7420ef87899696caad92e63e5c4ae の 0x7f18de78434ca116aef96d046d9066c862c9ed5a16e7609420c22e1f49acdd6b（ブロック 26577595、残り +0.0361 ETH）
  0x7096c6f3705d8209749653ab36efe885ab28c3cd の 0xf7596305e506844c5435481fe737ae98cd64cedc748ac784848c7435c8364d23（ブロック 26559883、残り +0.0352 ETH）
確かめたこと（12-24、公開 RPC。live/Contract.sol をそのまま state override で動かした。ガスと作り手への払いの前）：
  26559881 の終わりの状態で 500 ETH → +0.5737 ETH、26559882 で +0.4965 ETH、26559883（取られた後）は返せずに取り消し。eth_simulateV1 のログで weETH・stETH の残りは 0。ガスは 72 万〜90 万。
正直な限界：窓は値下がりの日に固まり、多くは開いた次のブロックで取られる。12-05 の大きい窓の基本料は 16〜170 gwei で、今の上限（2 gwei・1 回 5 ドル）では送れない。
  静かな日の 26577595（0.14 gwei、相手 2 者が +0.0361・+0.0208 ETH）は、この単位で 26577594 の終わりを計算すると −0.0007 ETH＝同じブロックの中で開いて閉じた。
  上限に収まって次のブロックの前に見えていた窓は、確かめた中では 26559600（12-05 07:00 JST ごろ、1.32 gwei、256 WETH で +0.0686 ETH、払いとガスの後 約 31 ドル。未実現）。
  全部で何回あるかは back（過去の引き出し全部の 1 つ前のブロック）が数える。
やること：
  1. 前の回から後のブロックを 1 つずつ（MAX_BLOCKS まで）、買う所 3 つ・売る所 2 つの見積もり（Multicall 2 回）で計算する。
  2. 見積もりがガス代を越えたブロックだけ、本番と同じ取引（live/Contract.sol）を試算する。最新のブロックで黒字なら依頼を出す。
  3. 窓ごとに、次のブロックまで残ったか（won / lost / unknown）を残す。
  4. 時間が余れば、過去の引き出し（Redeemed のログ）の 1 つ前のブロックを同じ計算に通し、取れた窓の数・額・その時の基本料を数える（observed_*。自分の成績には入れない）。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_redeem_etherfi_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

MULTICALL = "0xca11bde05977b3631167028862be2a173976ca11"
QUOTER = "0x61ffe014ba17989e743c5f6cb21bf9697530b21e"          # Uniswap の QuoterV2
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
WEETH = "0xcd5fe23c85820f7b72d0926fc9b05b43e359b7ee"
REDEEMER = "0xdadef1ffbfeaab4f68a9fd181395f68b4e4e7ae0"        # EtherFiRedemptionManager
STETH = "0xae7ab96520de3a18e5e111b5eaab095312d7fe84"
CURVE_BUY = "0xdb74dfdd3bb46be8ce6c33dc9d82777bcfc3ded5"       # WETH / weETH
SELL_A = "0xdc24316b9ae028f1497c275eb9192a3ea0f67022"          # Curve ETH / stETH
SELL_B = "0x21e27a5e5513d6e65c4f830167390997aa84843a"          # Curve ETH / stETH（新しい型）
UW5 = "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640"             # ETH の値段（Uniswap v3 USDC/WETH 0.05%）
BUYS = [("0x202a6012894ae5c288ea824cbc8a9bfb26a49b93", 100), ("0x7a415b19932c0105c82fdb6b720bb01b0cc2cae3", 500), (CURVE_BUY, 0)]     # 0 は Curve

E18 = 10 ** 18
SIZES = [2 ** i for i in range(1, 11)]                          # 2〜1,024 WETH（倍々。半分ずつ 2 か所で買う形は、1 つ下の見積もりを足して作る）
FEE_KEEP = 999                                                 # 窓口の手数料 0.1%（1/1000 単位）
REFINE = [(1.0, 0), (0.7, 0), (1.4, 0), (1.0, 2500), (1.0, -2500)]      # いちばん良い見積もりのまわりの（量の倍率, sellB の割合の増減）
# 利益のうち minProfit を越えた分の何割を作り手に払うか（1 万分率）。相手 7 件の「差 − ガス」のうち手元に残した割合は 90・90・85・37・14・7・5%。
# 7 割は fb_keeper_fxusd_bid_eth と同じ。1〜6 割を払う相手（4 件）に勝ち、3 割が残る。86% 以上払う相手（3 件）には負ける。
BID_BPS = 7_000
DRY_ADDR = "0x00000000000000000000000000000000000fb1e8"        # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e2"       # 仮の owner（eth_call の from に使うだけ）

MIN_NET_USD = 0.5
SIM_GAS = 8_000_000
GAS_GUESS = 900_000                                            # eth_estimateGas：894,246（26559881）・900,136（26559882）
MAX_BLOCKS = 6
STEP_SEC = 20
RESEND_SEC = 60
KEEP = 20
BACK_FROM = 26_559_600                                         # 12-05 07:00 JST（調査役が全件を読んだ範囲の始め）
BACK_SEC, BACK_SPAN = 8, 2_000

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


TAKE_TYPES = ["(address,uint256)[]", "uint256", "uint256", "uint256"]
S_TAKE = sel("take((address,uint256)[],uint256,uint256,uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_QUOTE = sel("quoteExactInputSingle((address,address,uint256,uint24,uint160))")
S_DY = sel("get_dy(int128,int128,uint256)")
T_REDEEMED = "0xc733e5de6c9a33d3ad4494396148842e6b8788ce5161d4d96ff548de6019fc60"      # 窓口の引き出しの印（調査役が 271 件で確かめた）
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_negative", "SwapShort"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("NotAllSold(uint256)").hex(): ("sim_revert_route", "NotAllSold"),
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
    if j.get("result") is None:
        raise RpcError({"message": f"{method} の答えが空"})
    return j["result"]


def classify(e):
    """失敗 → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    if not isinstance(e, (RpcError, requests.RequestException)):
        return "bug", (type(e).__name__ + ": " + str(e))[:80]
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_protocol", d[:10] if len(d) >= 10 else "revert_no_data"
    if "range" in m or "too many results" in m:
        return "rpc_range", m[:80]
    if "beyond" in m or "not found" in m or "missing trie" in m:
        return "rpc_lag", m[:80]
    return "rpc_denied", m[:80]


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_") or kind == "bug":
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 見積もり（Multicall 2 回） ----------

def multi(calls, block):
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls])
    out = decode(["(bool,bytes)[]"], bytes.fromhex(rpc("eth_call", [{"to": MULTICALL, "data": "0x" + data.hex()}, hex(block)], 25)[2:]))[0]
    if len(out) != len(calls):
        raise RpcError({"message": "Multicall の答えの数が合わない"})
    return [int.from_bytes(v[:32], "big") if ok and len(v) >= 32 else 0 for ok, v in out]


def dy(pool, i, j, amount):
    return pool, S_DY + encode(["int128", "int128", "uint256"], [i, j, amount])


def buy_call(k, amount):
    pool, fee = BUYS[k]
    if not fee:
        return dy(pool, 0, 1, amount)
    return QUOTER, S_QUOTE + encode(["(address,address,uint256,uint24,uint160)"], [(WETH, WEETH, amount, fee, 0)])


def buy_plans(q):
    """量ごとの、いちばん多く weETH を買える買い方。q[k][i] は k 番の所で SIZES[i] を使った答え → [(weETH, [(k, WETH)])]"""
    out = []
    for i, s in enumerate(SIZES):
        rows = [(q[k][i], [(k, s * E18)]) for k in range(len(BUYS)) if q[k][i]]
        if i:
            rows += [(q[a][i - 1] + q[b][i - 1], [(a, s * E18 // 2), (b, s * E18 // 2)])
                     for a in range(len(BUYS)) for b in range(a + 1, len(BUYS)) if q[a][i - 1] and q[b][i - 1]]
        out.append(max(rows, key=lambda x: x[0]) if rows else None)
    return out


def quote(block):
    """ブロックの終わりの状態での、いちばん良い見積もり。→ {gross（wei、ガスの前）, size, legs, sell_b, usd, cap}。size が None なら買えない。"""
    calls = [(WEETH, sel("getRate()")), (REDEEMER, sel("totalRedeemableAmount(address)") + encode(["address"], [STETH])), (UW5, sel("slot0()"))]
    calls += [buy_call(k, s * E18) for k in range(len(BUYS)) for s in SIZES]
    v = multi(calls, block)
    rate, cap, sq, n = v[0], v[1], v[2], len(SIZES)
    if not rate or not sq:
        raise RpcError({"message": f"ブロック {block} の状態が読めない"})
    usd = 1e12 / (sq / 2 ** 96) ** 2
    plans = [(s, p, p[0] * rate // E18 * FEE_KEEP // 1000) for s, p in zip(SIZES, buy_plans([v[3 + k * n:3 + (k + 1) * n] for k in range(len(BUYS))])) if p]
    plans = [x for x in plans if x[2] <= cap]                   # 窓口に残っている分まで
    best = {"gross": None, "size": None, "usd": usd, "cap": cap}
    if not plans:
        return best
    w = multi([c for _, _, st in plans for c in (dy(SELL_A, 1, 0, st), dy(SELL_B, 1, 0, st), dy(SELL_A, 1, 0, st - st // 2), dy(SELL_B, 1, 0, st // 2))], block)
    for i, (s, p, _) in enumerate(plans):
        a, b, ha, hb = w[4 * i:4 * i + 4]
        got, share = max((a, 0), (b, 10_000), (ha + hb if ha and hb else 0, 5_000))
        if got and (best["gross"] is None or got - s * E18 > best["gross"]):
            best.update(gross=got - s * E18, size=s, legs=p[1], sell_b=share)
    return best


# ---------- 本番と同じ取引の試算 ----------

def take_data(legs, sell_b, min_profit, bid=0):
    """本番で送るのと同じ calldata（探すときは min_profit 0・払い 0＝払う前の利益が返る）。"""
    return S_TAKE + encode(TAKE_TYPES, [[(BUYS[k][0], a) for k, a in legs], sell_b, min_profit, bid])


def dry_override():
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slots = (DRY_OWNER, MORPHO, WETH, WEETH, REDEEMER, STETH, CURVE_BUY, SELL_A, SELL_B)
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {word(hex(i)): word(a) for i, a in enumerate(slots)}}}


def simulate(legs, sell_b, block, min_profit=0, bid=0):
    """本番と同じ取引を試す。→ owner に残る WETH（wei。bid が 0 なら払う前の利益）"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(legs, sell_b, min_profit, bid).hex(), "gas": hex(SIM_GAS)}
    r = rpc("eth_call", [tx, hex(block), dry_override()], 30)
    if len(r) != 66:
        raise RpcError({"message": "override is not applied"})      # state override を知らない提供元は空を返す
    return int(r, 16)


def gas_of(legs, sell_b, block):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(legs, sell_b, 1, BID_BPS).hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, hex(block), dry_override()], 30), 16)
    except Exception:  # noqa: BLE001
        return GAS_GUESS


def min_profit_for(got, cost):
    """本番の下限（wei、作り手に払った後に owner に残る額）：ガス代の 1.5 倍。届かないときは None（依頼を出さない）。"""
    return None if got < cost * 3 // 2 + 1 else cost * 3 // 2 + 1


def kept_after_bid(got, mp):
    """作り手に払った後に owner に残る見込み（wei）。"""
    return got - (got - mp) * BID_BPS // 10_000 if mp and got >= mp else got


def evaluate(block, base_fee, res):
    """→ (見積もり, 試算の結果か None)。試算は、見積もりがガス代を越えたときだけ。"""
    q = quote(block)
    price = int(base_fee * 1.05) + 10 ** 7                      # 次のブロックの上がりと、いちばん小さいチップ
    if q["size"] is None or q["gross"] <= GAS_GUESS * price:
        return q, None
    best = None
    for f, d in REFINE:
        share = min(10_000, max(0, q["sell_b"] + d))
        if d and share == q["sell_b"]:
            continue
        legs = [(k, int(a * f)) for k, a in q["legs"]]
        try:
            got = simulate(legs, share, block)
        except Exception as e:  # noqa: BLE001
            fail(res, *classify(e))
            continue
        if best is None or got > best["got"]:
            best = {"got": got, "legs": legs, "sell_b": share}
    if not best:
        return q, None
    cost = gas_of(best["legs"], best["sell_b"], block) * price
    mp = min_profit_for(best["got"], cost)
    kept = kept_after_bid(best["got"], mp)
    best.update(cost=cost, mp=mp, kept=kept, net=kept - cost, net_usd=round((kept - cost) / E18 * q["usd"], 3), size=sum(a for _, a in best["legs"]) / E18,
                usd=q["usd"], gwei=round(price / 1e9, 4))
    return q, best


# ---------- 窓の続き・勝ち負け ----------

def good(b):
    return bool(b and b["mp"] and b["net_usd"] >= MIN_NET_USD)


def track(state, res, block, b, is_head):
    """最新で見えた黒字が次のブロックの終わりにも残っていれば won_race（次のブロックで取れた）、消えていれば lost_race、途中から見たものは unknown。"""
    ep = state.get("ep")
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    if ep and ep["race"] is None:
        if ep["seen"] is None:
            ep["race"] = None if good(b) else "unknown"          # 最新で見る前に消えた
        else:
            ep["race"] = "unknown" if block != ep["seen"] + 1 else "won_race" if good(b) else "lost_race"
        if ep["race"]:
            cum[ep["race"]] += 1
        if ep["race"] == "won_race":
            ep["won_usd"] = min(ep["seen_usd"], b["net_usd"])
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + ep["won_usd"], 4)
        elif ep["race"] == "lost_race":
            fail(res, "race_lost")
    if good(b):
        if not ep:
            ep = state["ep"] = {"open": block, "seen": None, "race": None, "best_usd": 0.0}
            res["opportunities"] += 1
        if is_head and ep["seen"] is None and ep["race"] is None:
            ep.update(seen=block, seen_usd=b["net_usd"])
        ep.update(last=block, best_usd=max(ep["best_usd"], b["net_usd"]), gwei=b["gwei"], size=b["size"])
    elif ep:
        state["episodes"] = (state.get("episodes") or [])[-(KEEP - 1):] + [ep]
        state["ep"] = None


def base_fees(head, n):
    """head までの n ブロックの基本料 {ブロック: wei}。"""
    r = rpc("eth_feeHistory", [hex(n), hex(head), []])
    lo = int(r["oldestBlock"], 16)
    return {lo + i: int(x, 16) for i, x in enumerate(r["baseFeePerGas"])}


# ---------- 過去の窓 ----------

def sendable(w):
    """窓の中で、今の上限（2 gwei・1 回 5 ドル）に収まるいちばん良い時点。無ければ None。"""
    return w.get("send") or (w if w["gwei"] <= 2 and w["gas_usd"] <= 5 else None)


def look_back(state, res, head, t_end):
    """過去の引き出しの 1 つ前のブロックを同じ計算に通す。黒字なら、さらに前へ何ブロック続いていたかも見る（5 まで）。"""
    bk = state.setdefault("back", {"log": BACK_FROM, "to": head, "todo": [], "read": 0, "wins": [], "skipped": 0, "fails": 0})
    while time.time() < t_end:
        if not bk["todo"]:
            if bk["log"] > bk["to"]:
                return
            hi = min(bk["log"] + BACK_SPAN - 1, bk["to"])
            logs = rpc("eth_getLogs", [{"address": REDEEMER, "topics": [T_REDEEMED], "fromBlock": hex(bk["log"]), "toBlock": hex(hi)}], 30)
            bk["todo"], bk["log"] = sorted({int(x["blockNumber"], 16) - 1 for x in logs}), hi + 1
            continue
        b, quiet = bk["todo"][0], {"fail_kind": {}, "errors": 0}      # 過去の試算の失敗は、いまの成績に混ぜない
        try:
            fees = base_fees(b, 6)                                  # 12-27：前のブロックは、その時の基本料で見る（前は b の基本料を使い回し、続いた長さがずれた）
            _, x = evaluate(b, fees[b + 1], quiet)
            if good(x):
                n = 1
                while n < 6 and good(evaluate(b - n, fees[b - n + 1], quiet)[1]):
                    n += 1
                w = {"block": b, "blocks": n, "gross_eth": round(x["got"] / E18, 5), "kept_usd": x["net_usd"], "gwei": x["gwei"], "gas_usd": round(x["cost"] / E18 * x["usd"], 2), "size": x["size"]}
                old = bk["wins"][-1] if bk["wins"] else None
                if old and b - n <= old["block"]:                   # 前の窓の続き（取られた後の残り）。1 つの窓として、大きい方の額で数える
                    # 12-27：上限に収まる時点は別に残す（前は、上限を超える時点のほうが額が大きいと、送れた時点が消えていた）
                    send = max((x for x in (sendable(old), sendable(w)) if x), key=lambda x: x["kept_usd"], default=None)
                    w = {**(w if w["kept_usd"] > old["kept_usd"] else old), "block": b, "blocks": b - old["block"] + old["blocks"],
                         "send": send and {k: v for k, v in send.items() if k != "send"}}
                    bk["wins"].pop()
                bk["wins"].append(w)
        except (RpcError, requests.RequestException) as e:            # 古い状態を持たない提供元。3 回続けば 1 つ飛ばす
            bk["fails"], res["back_error"] = bk["fails"] + 1, str(e)[:160]
            if bk["fails"] < 3:
                return
            bk["skipped"] += 1
        bk["fails"], bk["read"] = 0, bk["read"] + 1
        bk["todo"].pop(0)


def back_report(bk):
    w = bk["wins"]
    ok = [x for x in map(sendable, w) if x]
    return {"read": bk["read"], "left_blocks": max(0, bk["to"] - bk["log"]) + len(bk["todo"]), "skipped": bk["skipped"], "observed_windows": len(w),
            "observed_kept_usd": round(sum(x["kept_usd"] for x in w), 2), "observed_2plus": sum(x["blocks"] >= 2 for x in w),
            "observed_sendable": len(ok), "observed_sendable_kept_usd": round(sum(x["kept_usd"] for x in ok), 2),
            "top": sorted(w, key=lambda x: -x["kept_usd"])[:5], "top_sendable": sorted(ok, key=lambda x: -x["kept_usd"])[:5]}


def _step(state, res, t0):
    head = int(rpc("eth_blockNumber", []), 16)
    last = state.get("last")
    if last is not None and head <= last:
        res["same_block"] = 1
    else:
        first = head if last is None else max(last + 1, head - MAX_BLOCKS + 1)
        if last is not None and first > last + 1:
            state["skipped_blocks"] = state.get("skipped_blocks", 0) + first - last - 1
        fees = base_fees(head, head - first + 1)
        for b in range(first, head + 1):
            if time.time() - t0 > STEP_SEC:
                break
            q, x = evaluate(b, fees[b + 1], res)
            track(state, res, b, x, b == head)
            state["last"], state["blocks_read"] = b, state.get("blocks_read", 0) + 1
            res["latest"] = {"block": b, "eth_usd": round(q["usd"], 2), "gwei": round(fees[b + 1] / 1e9, 4), "window_left_steth": round(q["cap"] / E18, 1),
                             "gross_eth": None if q["gross"] is None else round(q["gross"] / E18, 6), "size": q["size"]}
            if state.get("best_gross") is None or (q["gross"] is not None and q["gross"] / E18 > state["best_gross"]):
                state["best_gross"] = None if q["gross"] is None else round(q["gross"] / E18, 6)
            if not x:
                fail(res, "no_opportunity")
                continue
            res["latest"].update(sim_eth=round(x["got"] / E18, 6), kept_usd=x["net_usd"], gas_usd=round(x["cost"] / E18 * x["usd"], 3))
            if not good(x):
                fail(res, "sim_negative" if not x["mp"] or x["net_usd"] <= 0 else "dust_skipped")
                continue
            res["sim_positive_step"] += 1
            old = state.get("asked")
            if b == head and not (old and t0 - old["t"] < RESEND_SEC and x["got"] < old["got"] * 1.2):
                state["asked"] = {"t": t0, "got": x["got"]}
                res["sim_positive_now"] = 1
                res.setdefault("intents", []).append({
                    "chain": CHAIN, "why": f"ether.fi の即時の引き出し {x['size']:.0f} WETH 純益 {x['net_usd']:.2f} ドル（作り手へ {(x['got'] - x['kept']) / E18 * x['usd']:.2f} 払った後）",
                    "data": "0x" + take_data(x["legs"], x["sell_b"], x["mp"], BID_BPS).hex()})
    if "intents" not in res and time.time() - t0 < BACK_SEC:          # 今のブロックを読み終えて、時間が余った時だけ
        try:
            look_back(state, res, head, t0 + BACK_SEC)
        except (RpcError, requests.RequestException) as e:
            res["back_error"] = str(e)[:160]


def step(state: dict) -> dict:
    t0 = time.time()
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "sim_positive_now": 0, "fail_kind": {}}
    try:
        _step(state, res, t0)
    except Exception as e:  # noqa: BLE001
        fail(res, *classify(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    res["race_cum"] = dict(state.get("race_cum") or {})
    res["episodes"] = (state.get("episodes") or [])[-5:]
    res.update({k: state.get(k, 0) for k in ("blocks_read", "skipped_blocks", "best_gross")})
    if state.get("back"):
        res["back"] = back_report(state["back"])
    res["sec"] = round(time.time() - t0, 2)
    return res


# EtherFiRedeem の実行後のコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。テストがソースと一致することを確かめる）
RUNTIME = "0x6080604052600436106100c2575f3560e01c8063482c529a1161007c578063953d7ee211610057578063953d7ee214610210578063d8fbc8331461022f578063e225c3a71461024e578063fa461e331461026d575f80fd5b8063482c529a146101b4578063839006f2146101d35780638da5cb5b146101f2575f80fd5b80631b1e6295146100cd5780632ba29d381461010957806331f57072146101285780633b04186c146101495780633fc8cef314610168578063419cb8f114610187575f80fd5b366100c957005b5f80fd5b3480156100d8575f80fd5b506008546100ec906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b348015610114575f80fd5b506004546100ec906001600160a01b031681565b348015610133575f80fd5b50610147610142366004611283565b61028c565b005b348015610154575f80fd5b506006546100ec906001600160a01b031681565b348015610173575f80fd5b506002546100ec906001600160a01b031681565b348015610192575f80fd5b506101a66101a13660046112cb565b61069a565b604051908152602001610100565b3480156101bf575f80fd5b506007546100ec906001600160a01b031681565b3480156101de575f80fd5b506101476101ed366004611369565b610a1c565b3480156101fd575f80fd5b505f546100ec906001600160a01b031681565b34801561021b575f80fd5b506005546100ec906001600160a01b031681565b34801561023a575f80fd5b506001546100ec906001600160a01b031681565b348015610259575f80fd5b506003546100ec906001600160a01b031681565b348015610278575f80fd5b50610147610287366004611389565b610ae2565b6001546001600160a01b0316331415806102a95750600954600114155b156102c757604051630d84beff60e31b815260040160405180910390fd5b5f8080806102d785870187611446565b92965090945092509050475f5b85518110156103385761033086828151811061030257610302611528565b60200260200101515f015187838151811061031f5761031f611528565b602002602001015160200151610b85565b6001016102e4565b506003546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa15801561037f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103a3919061153c565b6003546004549192506103c3916001600160a01b03918216911683610e35565b600480546005546040516328669ba160e11b81529283018490523060248401526001600160a01b03908116604484015216906350cd3742906064015f604051808303815f87803b158015610415575f80fd5b505af1158015610427573d5f803e3d5ffd5b5050505061043485610e62565b6003546040516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa15801561047a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061049e919061153c565b156104c45760405163214876d360e11b8152600481018290526024015b60405180910390fd5b5f6104cf8347611567565b9050898110156104fc5760405163ba0e3cc360e01b815260048101829052602481018b90526044016104bb565b5f6105078b83611567565b9050858110156105345760405163c7cdcdad60e01b815260048101829052602481018790526044016104bb565b5f612710866105438985611567565b61054d9190611580565b6105579190611597565b6002549091506001600160a01b031663d0e30db06105758386611567565b6040518263ffffffff1660e01b81526004015f604051808303818588803b15801561059e575f80fd5b505af11580156105b0573d5f803e3d5ffd5b5050505050805f14610624576040515f90419083908381818185875af1925050503d805f81146105fb576040519150601f19603f3d011682016040523d82523d5f602084013e610600565b606091505b505090508061062257604051632121f3dd60e01b815260040160405180910390fd5b505b600254600154610641916001600160a01b0390811691168e610e35565b7f87efe79f362036cc4820341f6a35939a512b18c3432c5e367a6cfd09d41d74838c61066d8385611567565b604080519283526020830191909152810183905260600160405180910390a1505050505050505050505050565b5f80546001600160a01b031633146106c5576040516330cd747160e01b815260040160405180910390fd5b600954156106e657604051633ef3337560e01b815260040160405180910390fd5b8415806106f35750600385115b806106ff575061271084115b1561071d5760405163c4c321d160e01b815260040160405180910390fd5b6126ac82111561074057604051632121f3dd60e01b815260040160405180910390fd5b5f805b868110156107ed5787878281811061075d5761075d611528565b905060400201602001355f148061079e57506fffffffffffffffffffffffffffffffff88888381811061079257610792611528565b90506040020160200135115b156107bc5760405163c4c321d160e01b815260040160405180910390fd5b8787828181106107ce576107ce611528565b90506040020160200135826107e391906115b6565b9150600101610743565b5060016009556002546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610839573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061085d919061153c565b6001546002546040519293506001600160a01b039182169263e0232b4292909116908590610897908d908d908d908d908d906020016115c9565b6040516020818303038152906040526040518463ffffffff1660e01b81526004016108c493929190611654565b5f604051808303815f87803b1580156108db575f80fd5b505af11580156108ed573d5f803e3d5ffd5b50506002546040516370a0823160e01b81523060048201525f93506001600160a01b0390911691506370a0823190602401602060405180830381865afa158015610939573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061095d919061153c565b905081811161096c575f610976565b6109768282611567565b9350858410156109a35760405163c7cdcdad60e01b815260048101859052602481018790526044016104bb565b5f6009558015610a10576002545f546040516001600160a01b03918216602482015260448101849052610a1092919091169063a9059cbb906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050611142565b50505095945050505050565b5f546001600160a01b03163314610a46576040516330cd747160e01b815260040160405180910390fd5b5f546040516370a0823160e01b8152306004820152610adf91839163a9059cbb916001600160a01b0390811691908416906370a0823190602401602060405180830381865afa158015610a9b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610abf919061153c565b6040516001600160a01b03909216602483015260448201526064016109df565b50565b600a546001600160a01b031633141580610aff5750600954600114155b15610b1d57604051630d84beff60e31b815260040160405180910390fd5b5f808513610b2b5783610b2d565b845b90505f8113610b4f57604051630d84beff60e31b815260040160405180910390fd5b60025460405133602482015260448101839052610b7e916001600160a01b03169063a9059cbb906064016109df565b5050505050565b6006546001600160a01b0390811690831603610c3457600254610bb2906001600160a01b03168383610e35565b604051630f7c084960e21b81525f60048201819052600160248301526044820183905260648201526001600160a01b03831690633df02124906084015b6020604051808303815f875af1158015610c0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c2f919061153c565b505050565b6002546040516370a0823160e01b81523060048201525f9183916001600160a01b03909116906370a0823190602401602060405180830381865afa158015610c7e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ca2919061153c565b610cac9190611567565b600354600254600a80546001600160a01b0319166001600160a01b038881169182179092559394509182169116109063128acb0830838681610d025773fffd8963efd1fc6a506488495d951d5263988d25610d09565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610d70573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d94919061169c565b5050600a80546001600160a01b03191690556002546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610dec573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e10919061153c565b9050828114610b7e5760405163214876d360e11b8152600481018290526024016104bb565b6040516001600160a01b038316602482015260448101829052610c2f90849063095ea7b3906064016109df565b6005546040516370a0823160e01b81523060048201525f916127109184916001600160a01b0316906370a0823190602401602060405180830381865afa158015610eae573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ed2919061153c565b610edc9190611580565b610ee69190611597565b90508015801590610ef957508161271014155b15610f1457600854610f14906001600160a01b0316826111e6565b600554604051633d7ad0b760e21b81523060048201525f916001600160a01b03169063f5eb42dc90602401602060405180830381865afa158015610f5a573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f7e919061153c565b6005546040516370a0823160e01b81523060048201529192505f916001600160a01b03909116906370a0823190602401602060405180830381865afa158015610fc9573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610fed919061153c565b610ff89060026115b6565b90505b600554604051631920845160e01b81526004810183905283916001600160a01b031690631920845190602401602060405180830381865afa158015611042573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611066919061153c565b111561107e5780611076816116be565b915050610ffb565b6110ae846127101461109b576007546001600160a01b03166110a8565b6008546001600160a01b03165b826111e6565b600554604051633d7ad0b760e21b81523060048201526001600160a01b039091169063f5eb42dc90602401602060405180830381865afa1580156110f4573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611118919061153c565b9150811561113c5760405163214876d360e11b8152600481018390526024016104bb565b50505050565b5f80836001600160a01b03168360405161115c91906116d3565b5f604051808303815f865af19150503d805f8114611195576040519150601f19603f3d011682016040523d82523d5f602084013e61119a565b606091505b50915091508115806111c857508051158015906111c85750808060200190518101906111c691906116ee565b155b1561113c57604051631fa04fcd60e11b815260040160405180910390fd5b6005546111fd906001600160a01b03168383610e35565b604051630f7c084960e21b8152600160048201525f602482018190526044820183905260648201526001600160a01b03831690633df0212490608401610bef565b5f8083601f84011261124e575f80fd5b50813567ffffffffffffffff811115611265575f80fd5b60208301915083602082850101111561127c575f80fd5b9250929050565b5f805f60408486031215611295575f80fd5b83359250602084013567ffffffffffffffff8111156112b2575f80fd5b6112be8682870161123e565b9497909650939450505050565b5f805f805f608086880312156112df575f80fd5b853567ffffffffffffffff808211156112f6575f80fd5b818801915088601f830112611309575f80fd5b813581811115611317575f80fd5b8960208260061b850101111561132b575f80fd5b60209283019a909950918801359760408101359750606001359550909350505050565b80356001600160a01b0381168114611364575f80fd5b919050565b5f60208284031215611379575f80fd5b6113828261134e565b9392505050565b5f805f806060858703121561139c575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156113c0575f80fd5b6113cc8782880161123e565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b6040805190810167ffffffffffffffff8111828210171561140f5761140f6113d8565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561143e5761143e6113d8565b604052919050565b5f805f8060808587031215611459575f80fd5b843567ffffffffffffffff80821115611470575f80fd5b818701915087601f830112611483575f80fd5b8135602082821115611497576114976113d8565b6114a5818360051b01611415565b828152818101935060069290921b84018101918a8311156114c4575f80fd5b938101935b8285101561150c576040858c0312156114e0575f80fd5b6114e86113ec565b6114f18661134e565b815285830135838201528452604090940193928101926114c9565b9a90890135995060408901359860600135975095505050505050565b634e487b7160e01b5f52603260045260245ffd5b5f6020828403121561154c575f80fd5b5051919050565b634e487b7160e01b5f52601160045260245ffd5b8181038181111561157a5761157a611553565b92915050565b808202811582820484141761157a5761157a611553565b5f826115b157634e487b7160e01b5f52601260045260245ffd5b500490565b8082018082111561157a5761157a611553565b608080825281018590525f8660a08301825b88811015611613576001600160a01b036115f48461134e565b16825260208381013590830152604092830192909101906001016115db565b5060208401969096525050604081019290925260609091015292915050565b5f5b8381101561164c578181015183820152602001611634565b50505f910152565b60018060a01b0384168152826020820152606060408201525f8251806060840152611686816080850160208701611632565b601f01601f191691909101608001949350505050565b5f80604083850312156116ad575f80fd5b505080516020909101519092909150565b5f816116cc576116cc611553565b505f190190565b5f82516116e4818460208701611632565b9190910192915050565b5f602082840312156116fe575f80fd5b81518015158114611382575f80fdfea264697066735822122079ddb17995c5c9e6fb1f75d522fc1b90f90297a6796eee47a5df22edc9c7261f64736f6c63430008180033"

"""fb_liq_bastion_aurora：Aurora の Bastion（Compound v2 型）で、値段の更新を先に呼ぶと割れている借り手の清算を見る。paper（見張りと見積もりだけ）。

作り手：earner-fable-pc（Claude Fable 5.2、2026-12-25）。鍵なし・送信なし・live/ なし。
まねた相手（notes/earners/2026-12-25-aurora-bastion-pull-price.md、scout-pc が受領書で確かめた 3 者。どれも自分の取引の中で先に値段を更新してから清算している）：
  - 送り主 0xc5999b11cd40f4112d8f3df6ef438506e68108bc → 契約 0x195ff98801a8ad1f73f1c31ada472b3ab320ab54：
    0xf88bcd4151941293adb60a8f6508ace31af6d3237f4202d94ed10e1a0fc7d510（12-06。3,282.77 USDT ＋ 197.10 USDC を返して、送り主の ETH が +0.16487＝約 233 ドル、ガスの後）
  - 送り主 0x4c1fb129c6b156245bd21ed8a4185d343e1f96c1 → 契約 0xdb1d36024f226a014aeb07d3ef639dc1b9fe10b2：
    0x0f7f8409c14ed2a403aa55b662bf008ecf495a337be7852ccee00702ba256f11（12-15。616.57 USDT を返して +8.7879 wNEAR＝約 20 ドル。約 4 時間以上残っていた）
  - 送り主 0x416b45645effc2fcb125f3b2073c2bf3864f88f3 → 契約 0x6ea598e27d47cc6484d703d1fbd8aca7cb32a7e8：
    0xdb0a4ddc20b03fae4179e06db5e06763578d94492a69390f838d933876cf7799（12-17。693.64 USDT を返して +3.0859 USDT。10 分以上残っていた）
期待値：ふだんは 0。BTC が約 12% 下がった日に 1 件 約 3〜30 ドル（いちばん大きい借り手は借金 約 4,866 USDT・担保 WBTC。今の売り場の深さでは、返済 約 850 USDT で約 34 ドルが上限で、借金の半分まで返すと約 −122 ドル。12-25 01:27 の見積もり）。相手の 3 件のうち 2 件は 10 分以上残っていた
うまくいっている印：nearest が出て、covered_pct（見つけた借り手の借金 ÷ 市場の借金）が 1 日ほどで 90% を超える。値下がりの日に hidden_open が 1 以上になり、plan の net_usd がプラス、won_race が付く
だめな印：update_fail が毎回 5（更新の関数が呼べなくなった）。covered_pct が 2 日たっても 60% 未満（借り手の探し方が足りない）。unhealthy_accounts が 1 以上なのに quote_fail が続く（売り場が切れた）
待っている出来事：BTC の約 12% の値下がり（更新後の値段 約 47,855 → 約 42,240 ドル）。最後に起きた清算は 2026-12-17 00:40 JST（ブロック 229,313,267）、その前は 12-15・12-06
一度きり：いいえ（値下がりのたびに起きる）
純益は見積もり（Trisolaris の getAmountsOut の値。本番と同じ取引の試算ではない）。positive_verified には数えない。
本番に出していない理由（12-25 00:21、earner-pc が公開ノードで確かめた）：Aurora では送る係の閉じ込めの確認（eth_simulateV1・debug_traceCall・eth_createAccessList）が通らない。ガスの ETH も無い。

しくみ：
  - Bastion の値段の契約（0xca3f5f5a…）は、だれかが更新の関数（番号 0x207c64fb、引数は cToken）を呼ぶまで値段が動かない。値は Trisolaris のプールの時間平均で、
    呼ぶ人は値を選べない（決められた関数で本物の平均を書くだけ。オラクルの操作ではない）。保存された値段では健全に見える人が、更新すると割れていることがある。
  - 清算は Compound v2 と同じ：借金の半分まで返せて、担保を 1.10 倍ぶん受け取る。
やること（1 回）：
  1. Borrow と LiquidateBorrow のログを前へ（新しい分）と後ろへ（古い分を少しずつ）読み、借り手の一覧を作る。
  2. Multicall3 の 1 回の eth_call で「5 市場の更新 → 値段 → 借り手ごとの余り・不足と各市場の残高」を読む（状態は変えない）。更新なしの読みも 1 回して、差（hidden_open）を数える。
  3. 更新後に不足がある借り手は、返す額を 6 通り試し、受け取る担保を Trisolaris で借金の通貨に売った見積もりから、返す額とガス代を引く
     （担保と借金が同じ通貨のときは、別に借りる手数料 0.3% も引く）。清算でプロトコルの取り分は引かれない（相手の 0xdb0a4ddc… の受領書：借り手から出た cWBTC 8,823,268 が全部 WBTC に替わった）。
  4. 清算のログから、だれがいつ取ったかを残す（先に見積もりでプラスを出していた → won_race、見ていたのに出せていなかった → lost_race、見ていなかった → unknown）。
割り込みはしない。未確定の取引は見ない。自己完結（ほかの bot を import しない）。
"""
import time

import requests
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_bastion_aurora"
CHAIN = "aurora"
RELAY = "http://127.0.0.1:8545/paper/aurora"

COMPTROLLER = "0x6de54724e128274520606f038591a00c5e94a1f6"
ORACLE = "0xca3f5f5a16ec993f933c9dcc40b929a26ef9ce0d"
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
ROUTER = "0x2cb45edb4517d5947afde3beabf95a582506858b"      # Trisolaris（Uniswap v2 型、手数料 0.3%）
WNEAR = "0xc42c30ac6cc15fac9bd938618bcaa1a1fae8501d"
WETH = "0xc9bdeed33cd01541e1eed10f90519d2c06fe3feb"
DEAD = "0x000000000000000000000000000000000000dead"
# 市場：（cToken, 名前, 売るときのトークン, 桁）。12-25 01:24 ごろに getAllMarkets()・underlying()・symbol()・decimals() を公開ノードで読んだ。cETH の中身は native なので WETH として売る
MARKETS = (
    ("0x4e8fe8fd314cfc09bdb0942c5adcc37431abdcd0", "ETH", WETH, 18),
    ("0x8c14ea853321028a7bb5e4fb0d0147f183d3b677", "NEAR", WNEAR, 24),
    ("0xe5308dc623101508952948b141fd9eabd3337d99", "USDC", "0xb12bfca5a55806aaf64e99521918a4bf0fc40802", 6),
    ("0x845e15a441cfc1871b7ac610b0e922019bad9826", "USDT", "0x4988a896b1227218e4a686fde5eabdcabd91571f", 6),
    ("0xfa786bac375d8806185555149235acdb182c033b", "WBTC", "0xf4eb217ba2454613b15dbdea6e5f22276410e89e", 8),
)
CTOKENS = [m[0] for m in MARKETS]
HUBS = (WNEAR, "0xb12bfca5a55806aaf64e99521918a4bf0fc40802", "0x4988a896b1227218e4a686fde5eabdcabd91571f", WETH)
# 清算のログに出た借り手（依頼 scout-pc-20261224-1955-tbc-comp2-liq-aurora の答え、12-05〜12-24）。残りはログから足す
SEED = (
    "0xf7fcdb7663519e40a4d0dd2eb60870d4daf96f8e", "0xd003c9f640c1bbb3cdf00efc43a274d08c18be58", "0x494af6433554340df1d737b9c68451617aacdf35",
    "0xa968c0c044e33a65dee84623d4e6a0f96261af4b", "0xb565058eeeec6e55eb7d99ee658ca0ed7a3bde94", "0x777480683bd8fc46cbbdff407364d9e6a71c6184",
    "0x7d212ce199459eb212ffbd1f45fd7b332b76d953", "0x56720818a91418972e457910b5449b9085e185a8", "0xd68f38033011175619a81c18147e1d6e130c74c5",
    "0x6487dd02cc69915e0deafbb0844285173cbc4c31",
)
T_BORROW = "0x13ed6866d4e1ee6da46f845c46d7e54120883d75c5ea9a2dacc1c4ca8984ab80"      # Borrow(address,uint256,uint256,uint256)、indexed なし
T_LIQ = "0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52"         # LiquidateBorrow(address,address,uint256,address,uint256)、indexed なし
S_UPDATE, S_PRICE, S_LIQUIDITY, S_SNAPSHOT, S_BORROWS = "0x207c64fb", "0xfc57d4df", "0x5ec88c79", "0xc37f68e2", "0x47bd3718"
S_AGG3, S_AMOUNTS_OUT = "0x82ad56cb", "0xd06ca61f"

E18 = 10 ** 18
SIM_GAS = 30_000_000
CLOSE_FACTOR, INCENTIVE, FLASH_FEE = 0.5, 1.10, 0.003      # closeFactorMantissa 0.5e18・liquidationIncentiveMantissa 1.1e18（12-25 01:24 ごろに読んだ）
FRACTIONS = (1.0, 0.6, 0.35, 0.2, 0.1, 0.05)               # 返せる上限（借金の半分）に掛ける。売り場が浅いので、小さく返すほうが残ることがある
GAS_UNITS = 1_200_000                                      # 相手の取引のガスの目安（0.0003 ETH 前後）より多めに置く
DUST_USD = 1.0                                             # これ未満の借金は毎回は読まない
MIN_DEBT_USD = 5.0                                         # これ未満の借金の不足は見積もらない（dust_skipped）
MAX_READ, ROTATE = 60, 20                                  # 1 回に読む借り手（近い順）と、順番に読み直す残り
# 中継の Aurora の道はログを 100 ブロックずつ・1 回 40 個まで（＝4,000 ブロック）しか読まない（12-25 01:41 の成績表：「log range 5000 needs more than 40 chunks of 100」）
FWD_MAX, BACK_CALLS, BACK_CHUNK, BACK_MIN = 3_000, 3, 4_000, 500
BACK_FLOOR = 60_000_000                                    # 本体のコードは 60,000,000 では空、62,000,000 ではある（12-25 01:34、公開ノードの eth_getCode）。これより前は読まない
SESSION = requests.Session()


class RpcError(Exception):
    pass


def rpc(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(str(j["error"])[:300])
    return j["result"]


def rpc_kind(e):
    m = str(e).lower()
    if "range" in m or "too many results" in m or "limit" in m or "exceed" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def pad(a):
    return a[2:].lower().rjust(64, "0")


def agg3(calls, block="latest"):
    """Multicall3.aggregate3（失敗を許す）を 1 回の eth_call で。calls＝[(宛先, データ)]。返り値＝[(成否, bytes)]。Aurora は宛先の無い eth_call を正しく動かさないので、必ずこれを通す。"""
    data = S_AGG3 + encode(["(address,bool,bytes)[]"], [[(t, True, bytes.fromhex(d[2:])) for t, d in calls]]).hex()
    out = rpc("eth_call", [{"from": DEAD, "to": MULTICALL3, "data": data, "gas": hex(SIM_GAS)}, block])
    return decode(["(bool,bytes)[]"], bytes.fromhex(out[2:]))[0]


def word(ret, i=0):
    ok, b = ret
    return int.from_bytes(b[32 * i:32 * i + 32], "big") if ok and len(b) >= 32 * (i + 1) else None


def price_usd(mantissa, dec):
    """getUnderlyingPrice の値（1e(36−桁)）→ 1 枚のドル。"""
    return mantissa / 10 ** (36 - dec)


def read_accounts(users, update, block="latest"):
    """（更新した市場の数, 値段[5], 市場の借金[5], {借り手: (余り, 不足, [(cToken の残高, 借金, 換算率)×5])}）。update＝True なら先に 5 市場の値段を更新する（eth_call の中だけ）。"""
    calls = [(ORACLE, S_UPDATE + pad(c)) for c in CTOKENS] if update else []
    n0 = len(calls)
    calls += [(ORACLE, S_PRICE + pad(c)) for c in CTOKENS] + [(c, S_BORROWS) for c in CTOKENS]
    for u in users:
        calls.append((COMPTROLLER, S_LIQUIDITY + pad(u)))
        calls += [(c, S_SNAPSHOT + pad(u)) for c in CTOKENS]
    ret = agg3(calls, block)
    upd = sum(1 for r in ret[:n0] if r[0])
    prices = [word(r) for r in ret[n0:n0 + 5]]
    borrows = [word(r) for r in ret[n0 + 5:n0 + 10]]
    acc, p = {}, n0 + 10
    for u in users:
        liq = ret[p]
        if liq[0] and len(liq[1]) >= 96 and word(liq, 0) == 0:
            snaps = [(word(r, 1), word(r, 2), word(r, 3)) for r in ret[p + 1:p + 6] if r[0] and len(r[1]) >= 128 and word(r, 0) == 0]
            if len(snaps) == len(CTOKENS):              # 12-27：1 市場でも読めなければ、この回は前の記録を残す（前は残高 0・借金 0 と数えた）
                acc[u] = (word(liq, 1) / E18, word(liq, 2) / E18, snaps)
        p += 6
    return upd, prices, borrows, acc


def debt_usd_of(snaps, prices):
    return sum(s[1] * (prices[i] or 0) / 1e36 for i, s in enumerate(snaps))


def paths(src, dst):
    out = [[src, dst]]
    for h in HUBS:
        if h not in (src, dst):
            out.append([src, h, dst])
    return out


def plan(user, snaps, prices, gas_usd):
    """不足のある借り手 1 人の、いちばん残る返し方。売り場の見積もり（getAmountsOut）を 1 回の eth_call にまとめる。返り値＝dict（quote_fail のときは net_usd なし）。"""
    di = max(range(5), key=lambda i: snaps[i][1] * (prices[i] or 0))
    ci = max(range(5), key=lambda i: snaps[i][0] * snaps[i][2] * (prices[i] or 0))
    coll_under = snaps[ci][0] * snaps[ci][2] // E18
    pd, pc = prices[di], prices[ci]
    out = {"user": user, "debt": MARKETS[di][1], "coll": MARKETS[ci][1]}
    if not pd or not pc or not snaps[di][1] or not coll_under:
        return {**out, "why": "no_price_or_balance"}
    cands = []
    for f in FRACTIONS:
        repay = int(snaps[di][1] * CLOSE_FACTOR * f)
        seize = int(repay * INCENTIVE * pd / pc)
        if seize > coll_under:                      # 担保が足りないぶんは、返す額を担保に合わせる
            repay, seize = int(coll_under * pc / pd / INCENTIVE), coll_under
        if repay > 0 and seize > 0 and (repay, seize) not in cands:
            cands.append((repay, seize))
    src, dst = MARKETS[ci][2], MARKETS[di][2]
    ps = [] if src == dst else paths(src, dst)
    quotes = agg3([(ROUTER, S_AMOUNTS_OUT + encode(["uint256", "address[]"], [seize, p]).hex()) for _, seize in cands for p in ps]) if ps else []
    best = None
    for k, (repay, seize) in enumerate(cands):
        got, via = (seize, "same") if src == dst else (0, None)
        for j, p in enumerate(ps):
            ok, b = quotes[k * len(ps) + j]
            if ok and len(b) >= 64:
                amt = decode(["uint256[]"], b)[0][-1]
                if amt > got:
                    got, via = amt, "direct" if len(p) == 2 else next(m[1] for m in MARKETS if m[2] == p[1])
        if via is None:
            continue
        unit_usd = price_usd(pd, MARKETS[di][3]) / 10 ** MARKETS[di][3]
        # 借りる元：売る道の最後のプールから借金の通貨を先に受け取り、担保で払う（相手の 0xdb0a4ddc… と同じ。手数料は売り値に入っている）。
        # 担保と借金が同じ通貨のときだけ、別のプールから借りる手数料 0.3% を引く
        net = (got - repay * (1 + (FLASH_FEE if via == "same" else 0))) * unit_usd - gas_usd
        if best is None or net > best["net_usd"]:
            best = {"repay": repay, "repay_usd": round(repay * unit_usd, 2), "seize": seize, "got": got, "via": via, "net_usd": round(net, 4)}
    return {**out, **best} if best else {**out, "why": "quote_fail"}


def scan(state, res, head):
    """ログを前へ・後ろへ読む。借り手を足し、清算のログを返す。"""
    b = state.setdefault("b", {})
    for u in SEED:
        b.setdefault(u, {})
    sc = state.setdefault("scan", {})
    if "fwd" not in sc:
        sc.update({"fwd": head - 1, "back": head, "chunk": BACK_CHUNK})
    liqs = []

    def read(lo, hi):
        logs = rpc("eth_getLogs", [{"address": CTOKENS, "topics": [[T_BORROW, T_LIQ]], "fromBlock": hex(lo), "toBlock": hex(hi)}], timeout=30)
        for lg in logs:
            d = lg["data"][2:]
            if lg["topics"][0] == T_BORROW and len(d) >= 64:
                b.setdefault("0x" + d[24:64], {})
            elif lg["topics"][0] == T_LIQ and len(d) >= 320:
                who = "0x" + d[88:128]
                b.setdefault(who, {})
                liqs.append({"block": int(lg["blockNumber"], 16), "borrower": who, "liquidator": "0x" + d[24:64], "tx": lg.get("transactionHash"), "market": lg["address"].lower()})

    lo = sc["fwd"] + 1
    if head - lo > FWD_MAX:                         # 長く止まっていた分は「空白」に積み、後ろへの読みが先に埋める
        sc.setdefault("gaps", []).append([lo, head - FWD_MAX - 1])
        sc["gaps"] = sc["gaps"][-50:]
        lo = head - FWD_MAX
        sc["fwd"] = lo - 1                          # 空白は 1 回だけ積む（下の読みが断られても、次の回に同じ空白を積み直さない）
    if lo <= head:
        try:
            read(lo, head)
            sc["fwd"] = head
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "fwd " + str(e))
    fresh = list(liqs)
    for _ in range(BACK_CALLS):
        gaps = sc.get("gaps") or []
        if not gaps and sc["back"] <= BACK_FLOOR:
            break
        hi = gaps[-1][1] if gaps else sc["back"] - 1
        lo = max(gaps[-1][0] if gaps else BACK_FLOOR, hi - sc["chunk"] + 1)
        try:
            read(lo, hi)
            if not gaps:
                sc["back"] = lo
            elif lo <= gaps[-1][0]:
                gaps.pop()
            else:
                gaps[-1][1] = lo - 1
        except Exception as e:  # noqa: BLE001
            k = rpc_kind(e)
            fail(res, k, "back " + str(e))
            if k == "rpc_range" and sc["chunk"] > BACK_MIN:
                sc["chunk"] = max(BACK_MIN, sc["chunk"] // 2)
            break
    return fresh


def judge_race(state, res, liqs, now):
    """だれがいつ取ったか。古いログ（後ろへの読み）は数えない。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    opened = state.setdefault("open", {})
    for lg in liqs:
        o = opened.pop(lg["borrower"], None)
        seen = state["b"].get(lg["borrower"], {}).get("t", 0)
        if o and o.get("best_net", 0) > 0 and o["since_block"] < lg["block"]:
            k = "won_race"
            ex = {"borrower": lg["borrower"], "tx": lg["tx"], "block": lg["block"], "open_since_block": o["since_block"], "open_sec": int(now - o["since_t"]), "best_net_usd": o["best_net"]}
            state["won_examples"] = (state.get("won_examples") or [])[-4:] + [ex]
        elif now - seen < 3 * INTERVAL_SEC:
            k = "lost_race"
        else:
            k = "unknown"
        race[k] += 1
        cum[k] += 1
        tl = state.setdefault("top_liquidators", {})
        tl[lg["liquidator"]] = tl.get(lg["liquidator"], 0) + 1
    res["third_party_liqs"] = len(liqs)
    res["race"], res["race_cum"] = race, dict(cum)
    res["won_examples"] = state.get("won_examples") or []
    res["top_liquidators"] = sorted((state.get("top_liquidators") or {}).items(), key=lambda x: -x[1])[:5]


def _step(state, res):
    t0 = now = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    liqs = scan(state, res, head)
    b = state["b"]
    judge_race(state, res, liqs, now)               # 借り手を読み直す前に判定する（清算された人は、読み直すと健全に戻って「開いていた」印が消える）
    # 読む借り手：まだ読んでいない人 → 健全度の低い順 → 残りを順番に
    fresh = [u for u, v in b.items() if "t" not in v]
    known = sorted((u for u, v in b.items() if "t" in v and v.get("debt", 0) >= DUST_USD), key=lambda u: b[u].get("hf", 9))
    hot = (fresh + known)[:MAX_READ]
    rest = sorted((u for u, v in b.items() if "t" in v and u not in set(hot)), key=lambda u: b[u]["t"])      # 小口と、近い 60 人に入らなかった人を古い順に
    users = hot + rest[:ROTATE]
    # 12-27：更新ありとなしを同じブロックで読む（前は別々の latest。間の返済や値動きまで hidden_open に入った）。そのブロックを持つノードに当たらない回は、前と同じく最新で読む
    def read(update):
        if not res.get("pin_lost"):
            try:
                return read_accounts(users, update, hex(head))
            except RpcError:
                res["pin_lost"] = 1
        return read_accounts(users, update)

    upd, prices, borrows, acc = read(True)
    if any(p is None for p in prices):
        fail(res, "rpc_denied", "値段が読めない")
        return
    if upd < len(CTOKENS):
        res["update_fail"] = len(CTOKENS) - upd
    _, prices0, _, acc0 = read(False)
    gas_price = int(rpc("eth_gasPrice", []), 16)
    gas_usd = gas_price * GAS_UNITS / E18 * price_usd(prices[0], 18)
    opened = state.setdefault("open", {})
    unhealthy, hidden, plans = 0, 0, []
    for u, (liq, short, snaps) in acc.items():
        debt = debt_usd_of(snaps, prices)
        hf = (debt + liq - short) / debt if debt > 0 else 9.0
        b[u] = {"t": now, "debt": round(debt, 2), "hf": round(hf, 4)}
        if short <= 0:
            opened.pop(u, None)
            continue
        if debt < MIN_DEBT_USD:
            fail(res, "dust_skipped")
            continue
        unhealthy += 1
        if u in acc0 and acc0[u][1] <= 0:
            hidden += 1                              # 保存された値段では健全に見える＝値段の更新を自分で呼ぶ人だけが取れる
        try:
            p = plan(u, snaps, prices, gas_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "plan " + str(e))
            continue
        p["shortfall_usd"], p["debt_usd"] = round(short, 2), round(debt, 2)
        plans.append(p)
        if "net_usd" not in p:
            fail(res, "no_route", p.get("why"))
            continue
        if gas_usd <= 0:                                 # 12-27：ガス単価か ETH の値段が 0 の回は、費用 0 の黒字を作らない（次の回に見直す）
            fail(res, "price_unreliable")
            continue
        res["opportunities"] += 1
        o = opened.setdefault(u, {"since_block": head, "since_t": now, "best_net": p["net_usd"]})
        o["best_net"] = max(o["best_net"], p["net_usd"])
        if p["net_usd"] > 0:
            fail(res, "model_only")                      # 12-27：売り場の見積もりだけ（本番と同じ取引の試算ではない）。sim_positive_step には数えない
            if not o.get("counted"):                     # 12-27：同じ機会は 1 回だけ数える（前は割れたままの間、30 秒ごとに足した）
                o["counted"] = 1
                res["positive"] += 1
                res["est_net_usd"] += p["net_usd"]
        else:
            fail(res, "net_negative")
    if not res["opportunities"]:
        fail(res, "no_opportunity")
    with_debt = [v for v in b.values() if v.get("debt", 0) >= DUST_USD]
    total = None if None in borrows else sum(borrows[i] * prices[i] / 1e36 for i in range(5))      # 12-27：読めない市場がある回は、合計も率も出さない
    known_usd = sum(v.get("debt", 0) for v in b.values())
    res.update({
        "head": head, "markets": len(MARKETS), "borrowers": len(b), "with_debt": len(with_debt), "read_now": len(users),
        "debt_total_usd": None if total is None else round(total, 2), "debt_known_usd": round(known_usd, 2), "covered_pct": round(100 * known_usd / total, 1) if total else None,
        "unhealthy_accounts": unhealthy, "hidden_open": hidden, "open_episodes": len(opened),
        "open_longest_sec": int(max((now - o["since_t"] for o in opened.values()), default=0)),
        "price_gap_pct": {MARKETS[i][1]: round(100 * (prices[i] / prices0[i] - 1), 2) for i in range(5) if prices0[i]},
        "nearest": [{"user": u, "hf": b[u]["hf"], "debt_usd": b[u]["debt"]} for u in sorted((u for u, v in b.items() if v.get("debt", 0) >= 20), key=lambda u: b[u]["hf"])[:3]],
        "candidates": sorted(plans, key=lambda p: -p.get("net_usd", -1e9))[:3],
        "scan": dict(state["scan"]), "est_kind": "quote", "gas_price_gwei": round(gas_price / 1e9, 4), "gas_usd": round(gas_usd, 4),
        "native_usd": round(price_usd(prices[0], 18), 2), "sec": round(time.time() - t0, 2),
    })
    res["est_net_usd"] = round(res["est_net_usd"], 4)


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res

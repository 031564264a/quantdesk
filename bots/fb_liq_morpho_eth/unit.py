"""fb_liq_morpho_eth：Ethereum の Morpho Blue の清算を、元手なし・同じ取引の中で担保を売って返す形で試算する paper の単位。

作り手：会話の Opus（2026-12-22 21:10 JST、オーナー指示「morpho の eth の bot を paper で作って試して」）。この単位は鍵を持たず送信もしない。
  試算がプラスなら依頼（intents）を出す。本番へのデプロイと送信は live/ai_live.py（live/live.yaml）。
まねた相手：契約 0x41e8e31ee3f52c3b9f5a971c0c7be27950b9732e の取引 0x02e0753a9f13a31f86797115e3c9147194630a304fc5277234d2725c987b66c2。
  Morpho の ONDO/USDC を清算し、同じ取引の中で ONDO → WETH → USDC を Uniswap v3 の 2 つのプールで売って返し、約 126 ドルの WETH を残した
  （ブロックの作り手への支払いは 0.63 ドル。wiki status/markets.json の morpho_ethereum と debug_traceTransaction で確認）。
形：fb_liq_morpho_arb の写し（契約のコードは本番の liq_morpho_base の MorphoLiquidator に、12-24 に 1:1 の包みをほどく段 kind 4 を足したもの。まねた相手は 0x274ebb1d9a56d19570f1e8e92ced4dec6c427e4a の 0x107a53ef7f88941a7a88b981ef49bc480ad1016b4b5c22be1dd4fe48b8fc2cee）。違うのはチェーン・交換先（Uniswap v2 も）・下の「再現」。
再現（replay）：他人の清算を見つけるたびに、その 1 つ前のブロックの状態で同じ借り手を試算する。
  healthy_before ＝ 1 つ前ではまだ清算できない（値段の更新と同じブロックで取られた。ブロックを見てから動く形では届かない）。
  positive ＝ 1 つ前で清算でき、ガス代を引いてもプラス（先に送れていれば取れた）。12-27 から、通常の試算と同じく作り手への払いの後の額・そのブロックのガス単価で数える。
  unread ＝ 1 つ前の残高か値段が読めず、清算できたかどうか分からない（12-27。前は healthy_before に混ざっていた）。
限界：Curve・Pendle・償還でしか売れない担保は no_route か sim_revert_swap。純益は、利益の 85% を作り手に払った後の額（12-24 17:48 から。それより前の行は払う前）。相手がもっと払えば負けるので、まだ上限の見積もり。
割り込み（サンドイッチ・フロントラン）はしない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_morpho_eth"
CHAIN = "ethereum"
CHAIN_ID = 1
RELAY = "http://127.0.0.1:8545/paper/ethereum"
API = "https://api.morpho.org/graphql"

# ---------- 市場ごとの設定 ----------
MORPHO = "0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb"       # Morpho Blue（Ethereum）
EARNERS = ("0x41e8e31ee3f52c3b9f5a971c0c7be27950b9732e",)
EARNER_CONTRACT = "0x41e8e31ee3f52c3b9f5a971c0c7be27950b9732e"
EVIDENCE_TX = "0x02e0753a9f13a31f86797115e3c9147194630a304fc5277234d2725c987b66c2"
WNATIVE = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
USDC = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"
V3_FACTORY = "0x1F98431c8aD98523631AE4a59f267346ea31F984"   # Uniswap v3（ルート探しと、ETH のドル価格＝WETH/USDC 0.05% のプール）
V3_FEES = (100, 500, 3000, 10000)
MIDS = (WNATIVE, USDC, "0xdAC17F958D2ee523a2206206994597C13D831ec7")    # 2 段のルートで挟む通貨
USDT = "0xdAC17F958D2ee523a2206206994597C13D831ec7"
V2_FACTORY = "0x5C69bEe701ef814a2B6a3EDD4B1652CB9cc5aA6f"
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
L1_FEE_USD = 0.0
LOG_CHUNK = 2000
LOG_CHUNK_MIN = 100       # 中継の提供元でいちばん狭い幅（logs_range_too_large の上限）
FWD_START = 60

WATCH_HF = 1.02
WATCH_PAGES = 1           # 全体（借入の大きい順）。12-22：2 → 1。2,000 人のうち 1,608 人が誰も取れない不良債権で、枠を使い切っていた
NEAR_HF = (0.95, 1.03)    # 12-22：いま清算できるようになる所の借り手は、不良債権に枠を取られないよう別に読む
NEAR_PAGES = 2
MIN_POTENTIAL_USD = 0.5  # 清算報酬の見込み（返済できる額 ×（倍率 − 1））がこれ未満は塵として試算しない
MAX_CANDIDATES = 6
MAX_ROUTES = 5            # 1 件ずつ試すとき（まとめ読みが使えないとき）のルートの数
# 12-23（稼ぎ手）：道は 5 本・額は 3 つだけで、深い WBTC・cbBTC 経由や 2 番目に深いプールが落ちていた。届かない最低利益を渡すと、取り消しの中身
# NotEnoughProfit(実際の利益, …) に利益が入って返るので、Multicall3 で何通りもまとめて読む（契約の owner の欄だけ、読み取りの中で Multicall3 に見せる）。
# 12-05 の大きい順 30 件のうち 1 つ前で割れていた 14 件：黒字 6 → 10 件、合計 2,765 → 5,828 ドル（ガスの前）。notes/fb/2026-12-23-1200-morpho-eth-all-routes.md
LAST_POOLS = 3            # 最後の段（挟む通貨 → 借入）は残高の多い順にこの本数。12-24：2 → 3（WETH/USDT 0.05% が残高 3 番目で外れていた。0xf7de8a の 1 つ前の再現で 239 → 358 USDT、ガスの前。notes/fb/2026-12-24-1210-morpho-eth-last-pools.md）
MAX_ROUTES_BATCH = 64
WIDE_MIDS = ("0x2260FAC5E5542a773Aa44fBCfeDf7C193bc2C599", "0xcbB7C0000aB88B473b1f5aFd9ef808440eed33Bf")   # WBTC・cbBTC も挟む
# 1:1 で中身に戻せる包み（担保 → 中身）。12-24：dCOMP はプールが無く no_route だったが、withdrawTo で COMP に戻る（契約の kind 4）。
# 12-05 はこの市場だけで 618 件・返済 983 万ドル（1 人の大口を 141 ブロックかけて）。notes/fb/2026-12-24-1745-morpho-eth-dcomp.md
WRAPPED = {"0x91d14789071e5e195ffc9f745348736677de3292": "0xc00e94cb662c3520282e6f5717214004a7f26888"}
# 大口は借金の 1/100 でも売り切れない（12-05 は借金 1,485 万ドルに、勝者は 1 回 3〜15 万ドル）。道も額も、ドルで決めた小さい分で試す
PROBE_USD, SIZE_USD = 10_000, (5_000, 15_000, 40_000, 100_000)
PROBE_DIV = 50            # 1 段目：借金の 1/50 で全部の道
TOP_ROUTES = 5            # 2 段目：良い順にこの本数だけ、全部の額で試す
SHARE_DIVS = (2, 3, 8, 30, 100)
FRESH_SEC, FRESH_MIN_USD = 1800, 5.0      # 割れてからこの間は、売り切れなくても長く飛ばさない（前は 2 時間。値下がりの最中は次のブロックで黒字になる）
SIZE_DIVS = (4, 16)       # 売り切れないとき、担保のこの分の 1 だけ取る形でも試す
ROUTE_TTL = 3600
MC_CHUNK = 150
PROBE_CHUNK, PROBE_GAS = 6, 45_000_000      # 1 回に試す数と、そのガス上限
LOG_LAG = 0
FWD_CHUNKS = 5
STEP_BUDGET_SEC = 40
# 利益がこのお金で残るときだけプラスと数える（live/ai_live.py の CASH と同じ。値段の怪しいトークンで本番に出さない）
CASH = {WNATIVE.lower(), USDC.lower(), USDT.lower(), "0x6b175474e89094c44da98b954eedeac495271d0f"}
# 作り手への払い（12-24 オーナー決定「利益からだけ block.coinbase に払う契約を本番に出してよい」）。Ethereum の清算は、払わない取引が選ばれない。
# 割合はまねた相手と同じ 85%（0x107a53ef7f88941a7a88b981ef49bc480ad1016b4b5c22be1dd4fe48b8fc2cee の次の取引：5.4426 ETH の利益から 4.6262 ETH）。
BID_BPS, BID_GAS = 8500, 170_000
BID_POOLS = {WNATIVE.lower(): "0x" + "0" * 40, USDC.lower(): "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640", USDT.lower(): "0x11b815efb8f581194ae79006d24e0d814b7697f6",
             "0x6b175474e89094c44da98b954eedeac495271d0f": "0x60594a405d53811d3bc4766596efd80fd545a270"}     # 借入の資産 → WETH の 0.05% のプール（12-24 に token0・token1 を読んだ）
REPLAY_MAX = 3            # 1 回に再現する他人の清算の数
SKIP_FAIL_SEC = 900
SKIP_LONG_SEC = {"sim_revert_protocol": 21600, "dust_skipped": 21600, "no_route": 21600, "sim_revert_swap": 7200}   # 変わりにくい理由は長く飛ばす（売り先の無い担保が数百あり、同じ上位だけを見直し続けないため）
GAS_FALLBACK = 600_000
SIM_GAS = 3_000_000      # 試算 1 回のガス上限（無いと中継に断られて revert_no_data に化ける）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
DRY_ADDR = "0x00000000000000000000000000000000000fb0e2"    # 仮の契約アドレス（state override で本番と同じコードを置く）
ZERO = "0x" + "0" * 40

Q = """query($c:[Int!]){ marketPositions(first:1000, orderBy: BorrowShares, orderDirection: Desc,
  where:{healthFactor_lte:%s, chainId_in:$c}) { items { healthFactor user{address}
  market{marketId lltv loanAsset{address decimals} collateralAsset{address decimals}}
  state{borrowAssets borrowAssetsUsd collateralUsd} } } }""" % WATCH_HF

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


MP = "(address,address,address,address,uint256)"
T_LIQ = "0x" + kec(b"Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
S_LIQUIDATE = sel("liquidate(" + MP + ",address,uint256,uint256,bytes)")     # 相手が呼んだ関数（0xd8eabcb8）
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_PARAMS = sel("idToMarketParams(bytes32)")
S_POS, S_MKT, S_PRICE = sel("position(bytes32,address)"), sel("market(bytes32)"), sel("price()")
MK = "(uint128,uint128,uint128,uint128,uint128,uint128)"
S_RATE, S_MC_TS = sel("borrowRateView(" + MP + "," + MK + ")"), sel("getCurrentBlockTimestamp()")
S_BALANCE, S_ALLOWANCE = sel("balanceOf(address)"), sel("allowance(address,address)")
S_V2PAIR = sel("getPair(address,address)")
S_V3POOL, S_SLOT0 = sel("getPool(address,address,uint24)"), sel("slot0()")
HOP = "(address,uint8,address)"
S_RUN = sel("liquidate(" + MP + ",address,uint256,uint256," + HOP + "[],uint256)")     # 払わない形の入口（試算で利益を数えるため）
S_BID = sel("liquidateBid(" + MP + ",address,uint256,uint256," + HOP + "[],(address,address,uint256,uint256))")     # 本番の入口：利益の一部を作り手に払う
REVERTS = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): "sim_revert_swap",
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): "sim_negative",
    "0x" + sel("BadRoute()").hex(): "sim_revert_swap",
    "0x" + sel("TokenCallFailed()").hex(): "sim_revert_swap",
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


# ---------- 12-25：1 回の読み取りと試算を同じブロックに固定し、待ちを残り時間までにする（notes/fb/2026-12-25-mantle-agni-feedback.md の直しの写し） ----------
PIN = {"block": None, "until": None, "read": set(), "lost": 0}      # 1 回の間だけ：読むブロック・待ってよい時刻・健全度を読めた借り手
NO_STATE = ("no available upstreams", "header not found", "missing trie", "state not available", "state is not available", "unknown block", "block not found",
            "historical state", "latest consensus block", "beyond current head", "greater than latest", "after last accepted", "unfinalized",
            "block does not exist", "could not find block", "block is out of range", "future block")      # 固定したブロックをまだ（もう）持っていないノードの返事
PIN_GRACE_SEC = 24           # STEP_BUDGET_SEC を過ぎても待つのはここまで（試算の 14 秒と、重い回の読み取りの分）


def rpc(method, params, timeout=20):
    if PIN["until"] is not None:
        left = PIN["until"] - time.time()
        if left <= 0.2:
            raise requests.exceptions.ReadTimeout("timed out: この回の持ち時間が終わった")
        timeout = min(timeout, left)
    if PIN["block"] and method in ("eth_call", "eth_estimateGas") and len(params) > 1 and params[1] == "latest":
        for again in (0, 1):
            try:
                return _rpc_send(method, [params[0], PIN["block"], *params[2:]], timeout)
            except RpcError as e:
                if not any(x in str(e).lower() for x in NO_STATE):
                    raise
                if not again:
                    time.sleep(0.3)
        PIN["block"], PIN["lost"] = None, PIN["lost"] + 1      # そのブロックの状態を持つノードが無い → この回の残りは今までどおり最新で読む
    return _rpc_send(method, params, timeout)


def _rpc_send(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.ConnectionError:      # 中継の接続切れは 1 回だけやり直す
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def api(query, variables):
    r = SESSION.post(API, json={"query": query, "variables": variables}, timeout=30).json()
    if r.get("errors"):
        raise RuntimeError("api: " + json.dumps(r["errors"])[:200])
    return r.get("data") or {}


BLOCK = ["latest"]        # 再現のときだけ 1 つ前のブロックにする


def call(to, data, frm=None, override=None, gas=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    if gas:
        tx["gas"] = hex(gas)
    return bytes.fromhex(rpc("eth_call", [tx, BLOCK[0]] + ([override] if override else []))[2:])


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        part = [(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]]
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]))
        out += decode(["(bool,bytes)[]"], ret)[0]
    return out


def addr_word(a):
    return encode(["address"], [a])


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def rpc_kind(e):
    """RPC・API の失敗 → 理由コード。"""
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m):
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


# ---------- Morpho の計算（live/bots/liq_morpho_base から写した） ----------

def to_assets_up(shares, total_assets, total_shares):
    """Morpho の toAssetsUp（借入）と同じ丸め。"""
    return (shares * (total_assets + 1) + (total_shares + 10 ** 6) - 1) // (total_shares + 10 ** 6)


def lif_of(lltv):
    """Morpho の清算報酬の倍率：min(1.15, 1 / (0.3 × LLTV + 0.7))。"""
    return min(1.15, 1 / (0.3 * lltv / 1e18 + 0.7))


def with_interest(total_assets, rate, dt):
    """前の更新から dt 秒たった今の借入の合計（Morpho の _accrueInterest と同じ）。12-22：足さないと、利息だけで割れた借り手が見えない
    （notes/fb/2026-12-22-2345-morpho-interest.md）。"""
    if rate <= 0 or dt <= 0:
        return total_assets
    a = rate * dt
    b = a * a // (2 * 10 ** 18)
    return total_assets + total_assets * (a + b + b * a // (3 * 10 ** 18)) // 10 ** 18


def liquidatable(borrowed, collateral, price, lltv):
    """Morpho：借入 > 担保 × 価格 / 1e36 × lltv / 1e18 なら清算できる。"""
    return borrowed > collateral * price // 10 ** 36 * lltv // 10 ** 18


def plan(borrowed, shares, collateral, price, lltv, cap_loan):
    """試算する 2 通り → {"cap": (seized, repaidShares), "full": (...)}。どちらか一方だけを 0 でなくする（Morpho の決まり）。
    full：担保で返済を賄えるなら借入の全部（shares）、足りなければ担保の全部。cap：返済が cap_loan（借入の資産の量）を超えない担保の量。"""
    lif = lif_of(lltv)
    coll_in_loan = collateral * price // 10 ** 36
    full = (0, shares) if coll_in_loan / lif >= borrowed else (collateral, 0)
    full_repay = borrowed if full[0] == 0 else int(coll_in_loan / lif)
    if cap_loan >= full_repay:
        return {"cap": full, "full": full, "full_repay": full_repay}
    seized = min(collateral, int(cap_loan * lif * 10 ** 36 / max(price, 1)))
    return {"cap": (seized, 0) if seized > 0 else None, "full": full, "full_repay": full_repay}


def net_usd(profit_usd, gas, gas_price_wei, native_usd):
    cost = gas * gas_price_wei / 1e18 * native_usd + L1_FEE_USD
    return cost, profit_usd - cost


# ---------- ルート ----------

def find_routes(state, coll, loan, now):
    """担保 → 借入の資産のルート候補 [[(pool, 0, tokenOut), ...], ...]。直のプール、そのあと WETH・USDC などを挟む 2 段、WBTC から WETH・USDT を挟む 3 段。
    プールは Uniswap v3 の工場の getPool が返すものだけ、受け取る側の通貨の残高が多い順。1 時間覚える。"""
    coll, loan = coll.lower(), loan.lower()
    if coll == loan:
        return [[]]
    if coll in WRAPPED:                                   # 契約の上限は 3 段なので、中身からの道は 2 段まで
        return [[(coll, 4, WRAPPED[coll])] + r for r in find_routes(state, WRAPPED[coll], loan, now) if len(r) < 3]
    memo = state.setdefault("routes", {})
    c = memo.get(coll + ":" + loan)
    if c and now - c["t"] < ROUTE_TTL:
        return c["r"]
    mids = [m.lower() for m in MIDS + WIDE_MIDS]
    legs = [(coll, loan)] + [x for m in mids if m.lower() not in (coll, loan) for x in ((coll, m.lower()), (m.lower(), loan))]
    # 12-23 15:35：BTC の仲間は WBTC → USDC の直が 0.3% のプールしか深くない。WBTC の後に WETH か USDT をはさむ 3 段も候補にする（契約の上限は 3 段）
    wbtc = WIDE_MIDS[0].lower()
    vias = [m.lower() for m in (WNATIVE, MIDS[2]) if m.lower() not in (coll, loan)] if wbtc not in (coll, loan) else []
    legs += [(wbtc, v) for v in vias]
    n = len(V3_FEES) + 1
    res = multicall([c for a, b in legs for c in [(V3_FACTORY, S_V3POOL + encode(["address", "address", "uint24"], [a, b, f])) for f in V3_FEES]
                     + [(V2_FACTORY, S_V2PAIR + encode(["address", "address"], [a, b]))]])
    flat = []                                             # (leg, プール, 種類：0 = v3・3 = v2)
    for i, leg in enumerate(legs):
        for j, (ok, r) in enumerate(res[n * i:n * i + n]):
            if ok and len(r) >= 32 and word_addr(r[:32]) != ZERO:
                flat.append((leg, word_addr(r[:32]), 0 if j < len(V3_FEES) else 3))
    bal = multicall([(leg[1], S_BALANCE + addr_word(p)) for leg, p, _ in flat]) if flat else []
    best = {leg: [] for leg in legs}
    for (leg, p, k), (ok, r) in zip(flat, bal):
        if ok and len(r) >= 32 and word_int(r) > 0:
            best[leg].append((word_int(r), p, k))
    for v in best.values():
        v.sort(key=lambda x: -x[0])
    # 先頭の MAX_ROUTES 本は前と同じ並び（まとめ読みが使えないときはここだけを試す）。そのあとに残り
    direct = [[(p, k, loan)] for _, p, k in best[(coll, loan)][:4]]
    first, rest = direct[:2], direct[2:]
    for m in mids:
        if m in (coll, loan) or not best.get((coll, m)) or not best.get((m, loan)):
            continue
        two = [[(p1, k1, m), (p2, k2, loan)] for _, p1, k1 in best[(coll, m)][:3] for _, p2, k2 in best[(m, loan)][:LAST_POOLS]]
        first.append(two[0])
        rest += two[1:]
    three = [[(best[(coll, wbtc)][0][1], best[(coll, wbtc)][0][2], wbtc), (p2, k2, v), (p3, k3, loan)]
             for v in vias if best[(coll, wbtc)] for _, p2, k2 in best[(wbtc, v)][:2] for _, p3, k3 in best[(v, loan)][:LAST_POOLS]]
    routes = (first + three + rest)[:MAX_ROUTES_BATCH]
    memo[coll + ":" + loan] = {"t": now, "r": routes}
    if len(memo) > 120:
        state["routes"] = dict(sorted(memo.items(), key=lambda kv: -kv[1]["t"])[:60])
    return routes


# ---------- 試算する取引 ----------

def liq_data(mp, borrower, seized, shares, route, min_profit):
    """払わない形（契約 MorphoLiquidator.liquidate。route は担保 → 借入の資産）。利益と道を選ぶ試算に使う。"""
    return S_RUN + encode([MP, "address", "uint256", "uint256", HOP + "[]", "uint256"],
                          [tuple(mp), borrower, seized, shares, [tuple(h) for h in route], min_profit])


def bid_data(mp, borrower, seized, shares, route, keep):
    """本番で送るのと同じ calldata（liquidateBid）。利益のうち keep を越えた分の BID_BPS を作り手に払い、keep が残らなければ全部取り消し。"""
    return S_BID + encode([MP, "address", "uint256", "uint256", HOP + "[]", "(address,address,uint256,uint256)"],
                          [tuple(mp), borrower, seized, shares, [tuple(h) for h in route], (BID_POOLS[mp[0].lower()], WNATIVE.lower(), BID_BPS, keep)])


def keep_for(profit, cost_usd, px, decimals):
    """払った後に必ず残す量（借入の資産）：ガス代の 1.5 倍。試算の利益は超えない（利益がそれ以下なら払いは 0）。"""
    return max(1, min(profit, int(cost_usd * 1.5 / px * 10 ** decimals) if px > 0 else profit))


def sim_override():
    """仮の契約アドレスに本番と同じコードを置く。slot 0 = owner（仮の送り主）、slot 1 = Morpho。"""
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(MORPHO)}}}


def simulate(mp, borrower, seized, shares, route):
    """→ (借入の資産で数えた利益, calldata)。リバートなら RpcError。"""
    data = liq_data(mp, borrower, seized, shares, route, 1)
    ret = call(DRY_ADDR, data, frm=DRY_OWNER, override=sim_override(), gas=SIM_GAS)
    return word_int(ret), data


def gas_of(data):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, BLOCK[0], sim_override()]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


def revert_kind(e):
    """試算のリバート → 理由コード（契約のエラーの番号から）。"""
    return REVERTS.get(e.data[:10], "sim_revert_protocol")


NO_PROFIT = 2 ** 255
S_NEP = sel("NotEnoughProfit(uint256,uint256)")


def probe(p, trials):
    """[(ルート, seized, shares)] をまとめて試す → ({番号: 利益}, リバートの理由の数, 契約が答えた数)。"""
    ov = sim_override()
    ov[DRY_ADDR]["stateDiff"]["0x" + "0" * 64] = "0x" + MULTICALL3[2:].lower().rjust(64, "0")
    calls = [(DRY_ADDR, liq_data(p["mp"], p["user"], seized, shares, route, NO_PROFIT)) for route, seized, shares in trials]
    got, kinds = {}, {}

    def ask(lo, hi):
        try:
            ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls[lo:hi]]), override=ov, gas=PROBE_GAS)
        except RpcError as e:
            if "gas" not in str(e).lower():
                raise
            if hi - lo == 1:
                return []                     # 1 つでも重すぎる試算は飛ばす
            mid = (lo + hi) // 2
            return ask(lo, mid) + ask(mid, hi)
        return [(lo + i, bytes(d)) for i, (_, d) in enumerate(decode(["(bool,bytes)[]"], ret)[0])]

    rows = [x for i in range(0, len(calls), PROBE_CHUNK) for x in ask(i, min(i + PROBE_CHUNK, len(calls)))]
    answered = 0
    for i, d in rows:
        if d[:4] == S_NEP and len(d) >= 36:
            answered += 1
            if word_int(d[4:]) > 0:
                got[i] = word_int(d[4:])
                continue
        elif "0x" + d[:4].hex() in REVERTS:
            answered += 1
        k = REVERTS.get("0x" + d[:4].hex(), "sim_revert_protocol")
        kinds[k] = kinds.get(k, 0) + 1
    return got, kinds, answered


def best_batch(p, routes):
    """全部の道と、多めの額を試す。→ (best か None, 理由の数)。契約が 1 つも答えなければ None（まとめ読みが使えない）。"""
    sh, coll = p["shares"], p["collateral"]
    usd = p["borrowed"] / 10 ** p["ldec"] * p["lpx"] if p.get("lpx") else 0.0
    part = lambda v: int(sh * v / usd)  # noqa: E731    # v ドル分の借金
    got, kinds, answered = probe(p, [(r, 0, max(1, min(sh // PROBE_DIV, part(PROBE_USD)) if usd > PROBE_USD else sh // PROBE_DIV)) for r in routes])
    if not answered:
        return None
    full = plan(p["borrowed"], sh, coll, p["price"], p["lltv"], 10 ** 60)["full"]
    sizes = [("full", full)] + [("1/%d" % d, (coll // d, 0)) for d in SIZE_DIVS if coll // d] + [("debt/%d" % d, (0, sh // d)) for d in SHARE_DIVS if sh // d]
    sizes += [("$%d" % v, (0, part(v))) for v in SIZE_USD if v < usd / SHARE_DIVS[-1]]
    top = [routes[i] for i in sorted(got, key=lambda i: -got[i])[:TOP_ROUTES]]
    top += [r for r in routes[:2] if r not in top]        # 1/50 でも最低の手数料に負ける小さな借金のため、直の道は全額でも試す
    trials = [(r, *z, label) for r in top for label, z in sizes]
    got, k2, _ = probe(p, [x[:3] for x in trials])
    for k, n in k2.items():
        kinds[k] = kinds.get(k, 0) + n
    for i in sorted(got, key=lambda i: -got[i])[:2]:
        route, seized, shares, label = trials[i]
        try:
            profit, data = simulate(p["mp"], p["user"], seized, shares, route)     # 本番と同じ呼び方で確かめる
        except RpcError as e:
            if not (e.data or "revert" in str(e).lower()):
                raise
            continue
        return {"profit": profit, "data": data, "route": route, "seized": seized, "shares": shares, "size": label}, kinds
    return None, kinds


def best_sim(p, routes):
    """まとめ読みで全部の道を試す。断られたら、前からの 1 件ずつの形（best_one）に戻る。"""
    try:
        r = best_batch(p, routes)
    except Exception:  # noqa: BLE001
        r = None
    return r if r is not None else best_one(p, routes[:MAX_ROUTES])


def best_one(p, routes):
    """清算できる最大の分から試し、売り切れなければ担保の一部だけ取る形で試す。
    → ({"profit", "data", "route", "seized", "shares", "size"} か None, リバートの理由の数)"""
    full = plan(p["borrowed"], p["shares"], p["collateral"], p["price"], p["lltv"], 10 ** 60)["full"]
    sizes = [("full", full)] + [("1/%d" % d, (p["collateral"] // d, 0)) for d in SIZE_DIVS if p["collateral"] // d > 0]
    kinds = {}
    for label, (seized, shares) in sizes:
        best = None
        for route in routes:
            try:
                profit, data = simulate(p["mp"], p["user"], seized, shares, route)
            except RpcError as e:
                if not (e.data or "revert" in str(e).lower()):
                    raise
                k = revert_kind(e)
                kinds[k] = kinds.get(k, 0) + 1
                continue
            if best is None or profit > best["profit"]:
                best = {"profit": profit, "data": data, "route": route, "seized": seized, "shares": shares, "size": label}
        if best:
            return best, kinds
    return None, kinds


def native_price(state, now):
    """ETH のドル価格（Uniswap v3 の WETH/USDC 0.05% の slot0）。ガス代の換算にだけ使う。取れなければ 0。"""
    c = state.get("native")
    if c and now - c["t"] < 300:
        return c["p"]
    p = 0.0
    try:
        pool = word_addr(call(V3_FACTORY, S_V3POOL + encode(["address", "address", "uint24"], [WNATIVE, USDC, 500]))[:32])
        if pool != ZERO:
            sq = word_int(call(pool, S_SLOT0))
            raw = (sq / 2 ** 96) ** 2                     # token1 / token0（最小単位）
            p = raw * 1e12 if WNATIVE.lower() < USDC.lower() else 1e12 / raw
    except Exception:  # noqa: BLE001
        p = 0.0
    p = p if 100 < p < 100000 else 0.0
    state["native"] = {"t": now, "p": p}
    return p


# ---------- 見張り・ログ ----------

def refresh_watch(state):
    """API から healthFactor ≤ WATCH_HF の借り手。→ {user:market: {...}}"""
    items = []
    near = Q.replace(f"healthFactor_lte:{WATCH_HF},", f"healthFactor_gte:{NEAR_HF[0]}, healthFactor_lte:{NEAR_HF[1]},")
    for base, pages in ((near, NEAR_PAGES), (Q, WATCH_PAGES)):
        for page in range(pages):
            q = base if page == 0 else base.replace("marketPositions(first:1000,", f"marketPositions(first:1000, skip:{page * 1000},")
            got = (api(q, {"c": [CHAIN_ID]}).get("marketPositions") or {}).get("items", [])
            items += got
            if len(got) < 1000:
                break
        if base is near:
            state["near_n"] = len(items)
    w = {}
    for it in items:
        m = it.get("market") or {}
        la, ca = m.get("loanAsset") or {}, m.get("collateralAsset") or {}
        stt = it.get("state") or {}
        if not la.get("address") or not ca.get("address") or not m.get("marketId"):
            continue
        ldec = int(la.get("decimals") or 18)
        bamt = float(stt.get("borrowAssets") or 0) / 10 ** ldec
        if bamt <= 0:
            continue
        user, mid = it["user"]["address"].lower(), m["marketId"].lower()
        state.setdefault("loan_px", {})[la["address"].lower()] = [ldec, float(stt.get("borrowAssetsUsd") or 0) / bamt]
        w[user + ":" + mid] = {"market": mid, "user": user, "ldec": ldec, "lpx": float(stt.get("borrowAssetsUsd") or 0) / bamt}
    state["watch"] = w
    return w


def parse_liqs(logs):
    out = []
    for lg in logs:
        t = lg.get("topics") or []
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        if len(t) >= 4 and t[0] == T_LIQ and len(d) >= 96:
            out.append({"block": int(lg["blockNumber"], 16), "tx": lg.get("transactionHash"), "market": t[1].lower(),
                        "liquidator": "0x" + t[2][-40:].lower(), "user": "0x" + t[3][-40:].lower(),
                        "repaid": word_int(d, 0), "seized": word_int(d, 2)})
    return out


def scan(state, head, res):
    """他人の清算（Liquidate）のログを新しい側へ読む。"""
    tip = max(0, head - LOG_LAG)
    if "fwd" not in state:
        state["fwd"] = max(0, tip - FWD_START)
    # 12-19 13:45：Arbitrum の中継には eth_getLogs の幅が 100 ブロックまでの提供元がある（logs_range_too_large。RPC の答え
    # fb-20261219-1255-silo1-arb-dryrun で確認）。幅 10000 のままだと毎回断られて他人の清算を読めない（rpc_range）。
    # 断られたら幅を 1/4 にして覚え（下限 LOG_CHUNK_MIN）、その幅では追いつけない古い分は読み飛ばす（飛ばした数を log_skipped に出す）。
    chunk = max(LOG_CHUNK_MIN, min(LOG_CHUNK, int(state.get("log_chunk") or LOG_CHUNK)))
    if tip - state["fwd"] > chunk * FWD_CHUNKS * 4:
        state["log_skipped"] = state.get("log_skipped", 0) + (tip - chunk * FWD_CHUNKS) - state["fwd"]
        state["fwd"] = tip - chunk * FWD_CHUNKS
    fresh = []
    for _ in range(FWD_CHUNKS):
        frm = state["fwd"]
        to = min(frm + chunk - 1, tip)
        if frm > to:
            break
        try:
            logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": MORPHO, "topics": [T_LIQ]}], 30) or []
        except Exception as e:  # noqa: BLE001
            kind = rpc_kind(e)
            fail(res, kind, "logs:" + str(e)[:120])
            if kind == "rpc_range" and chunk > LOG_CHUNK_MIN:
                state["log_chunk"] = max(LOG_CHUNK_MIN, chunk // 4)
            break
        fresh += parse_liqs(logs)
        state["fwd"] = to + 1
    return fresh


def read_positions(state, watch):
    """見張りの借り手を multicall で読む。→ [{key, user, market, mp, borrowed, shares, collateral, price, lltv, ldec, lpx}]（清算できるものだけ）"""
    params = state.setdefault("params", {})
    need = sorted({w["market"] for w in watch.values()} - set(params))
    if need:
        for m, (ok, b) in zip(need, multicall([(MORPHO, S_PARAMS + bytes.fromhex(m[2:])) for m in need])):
            if ok and len(b) >= 160:
                loan, coll, oracle, irm, lltv = decode(["address", "address", "address", "address", "uint256"], b[:160])
                params[m] = [loan.lower(), coll.lower(), oracle.lower(), irm.lower(), lltv]
    keys = [k for k, w in watch.items() if w["market"] in params]
    mids = sorted({watch[k]["market"] for k in keys})
    oracles = sorted({params[m][2] for m in mids})
    res = multicall([(MORPHO, S_MKT + bytes.fromhex(m[2:])) for m in mids] + [(o, S_PRICE) for o in oracles]
                    + [(MORPHO, S_POS + bytes.fromhex(watch[k]["market"][2:]) + addr_word(watch[k]["user"])) for k in keys])
    mkt = {m: r for m, (ok, r) in zip(mids, res[:len(mids)]) if ok and len(r) >= 128}
    px = {o: word_int(r) for o, (ok, r) in zip(oracles, res[len(mids):len(mids) + len(oracles)]) if ok and len(r) >= 32}
    live = [m for m in mids if m in mkt and len(mkt[m]) >= 192 and int(params[m][3], 16)]
    ext = multicall([(MULTICALL3, S_MC_TS)] + [(params[m][3], S_RATE + encode([MP, MK], [tuple(params[m]), tuple(decode(["uint256"] * 6, mkt[m][:192]))])) for m in live])
    ts = word_int(ext[0][1]) if ext[0][0] and len(ext[0][1]) >= 32 else 0
    rate = {m: word_int(r) for m, (ok, r) in zip(live, ext[1:]) if ok and len(r) >= 32}
    kept = state.setdefault("rate", {})                   # 12-27：金利が読めない回は 0 でなく前に読めた値を使う（0 だと、利息で割れた人を見落とす）
    kept.update(rate)
    by_interest = 0
    unread = len(watch) - len(keys)                       # 12-27：市場・残高・値段が読めなかった人の数。健全と混ぜない
    out = []
    for k, (ok, r) in zip(keys, res[len(mids) + len(oracles):]):
        w = watch[k]
        mp = params[w["market"]]
        if not ok or len(r) < 96 or w["market"] not in mkt or not px.get(mp[2]):
            unread += 1
            continue
        shares, collateral = word_int(r, 1), word_int(r, 2)
        mk = mkt[w["market"]]
        stored = to_assets_up(shares, word_int(mk, 2), word_int(mk, 3))
        borrowed = to_assets_up(shares, with_interest(word_int(mk, 2), kept.get(w["market"], 0), ts - word_int(mk, 4)), word_int(mk, 3))
        if shares > 0 and collateral > 0 and liquidatable(borrowed, collateral, px[mp[2]], mp[4]):
            by_interest += not liquidatable(stored, collateral, px[mp[2]], mp[4])
            out.append({"key": k, "user": w["user"], "market": w["market"], "mp": mp, "borrowed": borrowed, "shares": shares,
                        "collateral": collateral, "price": px[mp[2]], "lltv": mp[4], "ldec": w["ldec"], "lpx": w["lpx"]})
    state["unread"] = unread
    state["interest"] = {"rates": len(rate), "markets": len(mids), "by_interest": by_interest}      # by_interest：利息を足さなければ見えなかった借り手の数
    return out


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


def judge_races(state, fresh, watched_before, res):
    """他人の清算と見比べる：先にプラスの試算ができていた → won_race、見張っていたが試算できていなかった → lost_race。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        key = lq["user"] + ":" + lq["market"]
        ep = eps.get(key)
        if ep and lq["block"] > ep["block"]:
            race["won_race"] += 1
            state.setdefault("won", []).append({"user": lq["user"], "our_block": ep["block"], "their_block": lq["block"],
                                               "their_tx": lq["tx"], "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"]})
            state["won"] = state["won"][-10:]
            eps.pop(key, None)
        elif key in watched_before:
            race["lost_race"] += 1
            fail(res, "race_lost")
        else:
            race["unknown"] += 1
    if len(by) > 200:
        state["liquidators"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:100])
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race


def fee_at(block):
    """再現するブロックのガス単価（baseFee）。読めなければ今の単価。"""
    try:
        fee = int((rpc("eth_getBlockByNumber", [block, False]) or {}).get("baseFeePerGas") or "0x0", 16)
    except Exception:  # noqa: BLE001
        fee = 0
    return fee or int(rpc("eth_gasPrice", []), 16)


def replay(state, fresh, res):
    """他人の清算を、1 つ前のブロックの状態で自分の契約でも試算する。"""
    cum = state.setdefault("replay_cum", {})
    out = state.setdefault("replay", [])
    for lq in fresh[-REPLAY_MAX:]:
        e = {"tx": lq["tx"], "block": lq["block"], "user": lq["user"], "market": lq["market"][:18], "liquidator": lq["liquidator"]}
        BLOCK[0] = hex(lq["block"] - 1)
        try:
            pos = read_positions(state, {"x": {"market": lq["market"], "user": lq["user"], "ldec": None, "lpx": 0.0}})
            if not pos:
                e["result"] = "unread" if state.get("unread") else "healthy_before"
            else:
                p = pos[0]
                p["ldec"], p["lpx"] = (state.get("loan_px") or {}).get(p["mp"][0].lower(), (None, 0.0))   # 清算された人は見張りから消えるので、値段は貸付の資産ごとに覚える
                routes = find_routes(state, p["mp"][1], p["mp"][0], time.time())
                best, kinds = best_sim(p, routes) if routes else (None, {"no_route": 1})
                if not best:
                    e["result"] = max(kinds, key=kinds.get)
                else:
                    e["profit_loan"], e["loan"] = str(best["profit"]), p["mp"][0]
                    eth = native_price(state, time.time())
                    if p["lpx"] and p["ldec"] is not None and eth > 0:
                        # 12-27：通常の試算（_step）と同じ条件。前は作り手への払いとその分のガスを引かず、今のガス単価で数えていた
                        gas, _ = gas_of(best["data"])
                        cash, unit = p["mp"][0].lower() in CASH and p["mp"][0].lower() in BID_POOLS, p["lpx"] / 10 ** p["ldec"]
                        cost, net = net_usd(best["profit"] * unit, gas + (BID_GAS if cash else 0), fee_at(BLOCK[0]), eth)
                        if cash and net > 0:
                            final = bid_data(p["mp"], p["user"], best["seized"], best["shares"], best["route"], keep_for(best["profit"], cost, p["lpx"], p["ldec"]))
                            net = word_int(call(DRY_ADDR, final, frm=DRY_OWNER, override=sim_override(), gas=SIM_GAS)) * unit - cost
                        e["net_usd"] = round(net, 4)
                        e["result"] = "negative" if net <= 0 else "positive" if cash else "loan_not_cash"
                    else:
                        e["result"] = "sim_ok_unpriced"
        except Exception as ex:  # noqa: BLE001
            e["result"] = revert_kind(ex) if isinstance(ex, RpcError) and (ex.data or "revert" in str(ex).lower()) else rpc_kind(ex)     # 払う形だけ取り消されたときは、その理由
        finally:
            BLOCK[0] = "latest"
        cum[e["result"]] = cum.get(e["result"], 0) + 1
        out.append(e)
    state["replay"] = out[-20:]
    res["replay_cum"], res["replay_last"] = cum, state["replay"][-5:]


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    PIN["block"] = hex(head)
    watched_before = set(state.get("watch", {}))
    try:
        watch = refresh_watch(state)
    except Exception as e:  # noqa: BLE001
        fail(res, "rpc_denied", str(e)[:140])
        watch = state.get("watch", {})
    fresh = scan(state, head, res)
    race = judge_races(state, fresh, watched_before, res)
    liq = read_positions(state, watch) if watch else []
    interest, unread = state.get("interest"), state.get("unread", 0)
    eps = state.setdefault("episodes", {})
    live_keys = {p["key"] for p in liq}
    for k in [k for k in eps if k not in live_keys]:
        eps.pop(k)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    native_usd = native_price(state, t0) if liq else 0.0
    gas_price = int(rpc("eth_gasPrice", []), 16) if liq else 0
    skip = {k: u for k, u in state.get("skip", {}).items() if u > t0 and k in live_keys}
    state["skip"] = skip
    # 不良債権（借金が担保より大きく誰も清算しない）が千件以上あるので、前の回には無かった＝今清算できるようになった人を先に見る
    first_run = "unhealthy" not in state
    old = set(state.get("unhealthy", []))
    since = state.get("since", {})
    state["since"] = since = {k: since.get(k, 0 if first_run or k in old else t0) for k in live_keys}      # 0 は起動の時点で割れていた人（不良債権）
    liq.sort(key=lambda p: (p["key"] in old, -p["borrowed"] / 10 ** p["ldec"] * p["lpx"]))
    state["unhealthy"] = sorted(live_keys)
    res["new_unhealthy"] = len(live_keys - old)
    res["near_watch"] = state.get("near_n", 0)      # 健全度 0.95〜1.03 の借り手（ここが 2,000 に張り付いたら枠が足りない）
    todo = [p for p in liq if p["key"] not in skip][:MAX_CANDIDATES]
    cands, reverts, positive_now = [], {}, 0
    read_sec = time.time() - t0
    # 12-19 13:50：試算の時間は、読み終わったここから数える（前は step の始めから。読みに 40 秒近くかかる回は 1 件しか試算できなかった）
    deadline = time.time() + STEP_BUDGET_SEC
    for p in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        mp, user, lpx, ldec = p["mp"], p["user"], p["lpx"], p["ldec"]
        if lpx <= 0 or native_usd <= 0:
            fail(res, "price_unreliable")
            continue
        pl = plan(p["borrowed"], p["shares"], p["collateral"], p["price"], p["lltv"], 10 ** 60)
        potential = pl["full_repay"] * (lif_of(p["lltv"]) - 1) / 10 ** ldec * lpx
        if potential < MIN_POTENTIAL_USD:
            fail(res, "dust_skipped")
            skip[p["key"]] = t0 + SKIP_LONG_SEC["dust_skipped"]
            continue
        fresh_one = t0 - since.get(p["key"], 0) < FRESH_SEC and potential >= FRESH_MIN_USD
        c = {"user": user, "market": p["market"][:18], "loan": mp[0], "coll": mp[1], "block": head,
             "debt_usd": round(p["borrowed"] / 10 ** ldec * lpx, 4), "potential_usd": round(potential, 4)}
        try:
            routes = find_routes(state, mp[1], mp[0], t0)
            if not routes:
                fail(res, "no_route")
                c["result"] = "no_route"
                note_unsold(state, mp[1], "no_route", c["debt_usd"], c["potential_usd"])
                cands.append(c)
                skip[p["key"]] = t0 + SKIP_LONG_SEC["no_route"]
                continue
            res["opportunities"] += 1
            best, kinds = best_sim(p, routes)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        for k, n in kinds.items():
            reverts[k] = reverts.get(k, 0) + n
        if not best:
            top = max(kinds, key=kinds.get) if kinds else "sim_revert_protocol"
            fail(res, top)
            c["result"] = top
            if top == "sim_revert_swap":
                note_unsold(state, mp[1], top, c["debt_usd"], c["potential_usd"])
            cands.append(c)
            if not fresh_one:
                skip[p["key"]] = t0 + SKIP_LONG_SEC.get(top, SKIP_FAIL_SEC)
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd = best["profit"] / 10 ** ldec * lpx          # 借入の資産で数えた利益（オラクルの評価ではない）をドルに直す
        cash = mp[0].lower() in CASH and mp[0].lower() in BID_POOLS
        cost, net = net_usd(p_usd, gas + (BID_GAS if cash else 0), gas_price, native_usd)
        kept, final = p_usd, b""
        if cash and net > 0:                               # 本番と同じ入口で、作り手に払った後に残る額を数える
            final = bid_data(mp, user, best["seized"], best["shares"], best["route"], keep_for(best["profit"], cost, lpx, ldec))
            try:
                kept = word_int(call(DRY_ADDR, final, frm=DRY_OWNER, override=sim_override(), gas=SIM_GAS)) / 10 ** ldec * lpx
            except Exception as e:  # noqa: BLE001
                kind = revert_kind(e) if isinstance(e, RpcError) and (e.data or "revert" in str(e).lower()) else rpc_kind(e)
                fail(res, kind, "bid:" + str(e)[:120])
                continue
            net = kept - cost
        c.update({"result": "sim_ok", "size": best["size"], "hops": len(best["route"]), "profit_loan": str(best["profit"]),
                  "profit_usd": round(p_usd, 6), "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6), "bid_usd": round(p_usd - kept, 6),
                  "calldata": {"to": "MorphoLiquidator（未デプロイ）", "selector": "0x" + final[:4].hex(), "bytes": len(final)}})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            if not fresh_one:
                skip[p["key"]] = t0 + SKIP_FAIL_SEC
            continue
        if not cash:
            fail(res, "loan_not_cash")
            skip[p["key"]] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        res.setdefault("intents", []).append({"chain": CHAIN, "data": "0x" + final.hex(), "why": "%s 純益 %.4f ドル" % (user[:10], net)})
        if p["key"] not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[p["key"]] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        break                        # 依頼が新しいうちに送る係へ渡す（残りは次の回）
    if not res.get("intents"):
        replay(state, fresh, res)    # 数えるだけの再現は、試算の後に（依頼を遅らせない）
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    res.update({
        "head": head, "log_chunk": state.get("log_chunk", LOG_CHUNK), "log_skipped": state.get("log_skipped", 0),
        "interest": interest, "unread": unread, "watching": len(watch), "liquidatable": len(liq), "skipped_positions": len(liq) - len(todo),
        "mark": "callback_atomic（元手なし。live/Contract.sol のコードで、清算 → プールで売る → 返す の 1 取引を eth_call。利益は借入の資産の増分）",
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": reverts,
        "native_usd": round(native_usd, 2), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2), "read_sec": round(read_sec, 2),
        "unsold_colls": [[k, v["kind"], v["n"], v["debt_usd"], v["potential_usd"]]
                         for k, v in sorted(state.get("unsold", {}).items(), key=lambda kv: -kv[1]["potential_usd"])[:8]],
    })


def note_unsold(state, coll, kind, debt_usd, potential_usd):
    """Uniswap v3 で売れなかった担保を覚える（12-19 13:58：長く飛ばすと candidates から消えるので、どの担保に売り場が要るかを成績に残す）。"""
    m = state.setdefault("unsold", {})
    e = m.setdefault(coll.lower(), {"n": 0, "kind": kind, "debt_usd": 0.0, "potential_usd": 0.0})
    e["n"] += 1
    e["kind"] = kind
    e["debt_usd"] = max(e["debt_usd"], round(debt_usd, 2))
    e["potential_usd"] = max(e["potential_usd"], round(potential_usd, 4))
    if len(m) > 200:
        state["unsold"] = dict(sorted(m.items(), key=lambda kv: -kv[1]["potential_usd"])[:100])


def step(state: dict) -> dict:
    PIN.update(block=None, until=time.time() + STEP_BUDGET_SEC + PIN_GRACE_SEC, read=set(), lost=0)
    try:
        res = _step_run(state)
        if PIN["lost"]:
            res["pin_lost"] = PIN["lost"]
        return res
    finally:
        PIN.update(block=None, until=None, read=set())


def _step_run(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        k = rpc_kind(e)
        res["fail_kind"][k] = res["fail_kind"].get(k, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# live/Contract.sol の MorphoLiquidator の実行後のコード（solc 0.8.24・optimizer 200。テストがソースと一致することを確かめる）
RUNTIME = "0x608060405260043610610071575f3560e01c8063cf7ea1961161004c578063cf7ea19614610105578063d6d5b90d14610124578063d8fbc83314610143578063fa461e3314610162575f80fd5b80637a4e4ecf1461007c5780638da5cb5b1461009d578063b8dde51b146100d8575f80fd5b3661007857005b5f80fd5b348015610087575f80fd5b5061009b610096366004611676565b610181565b005b3480156100a8575f80fd5b505f546100bb906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b3480156100e3575f80fd5b506100f76100f23660046116fe565b6101c6565b6040519081526020016100cf565b348015610110575f80fd5b5061009b61011f3660046117bd565b610577565b34801561012f575f80fd5b506100f761013e366004611805565b610747565b34801561014e575f80fd5b506001546100bb906001600160a01b031681565b34801561016d575f80fd5b5061009b61017c366004611899565b610ac1565b5f546001600160a01b031633146101ab576040516330cd747160e01b815260040160405180910390fd5b5f546101c29083906001600160a01b031683610b41565b5050565b5f80546001600160a01b031633146101f1576040516330cd747160e01b815260040160405180910390fd5b6002541561021257604051633ef3337560e01b815260040160405180910390fd5b60038311156102345760405163c4c321d160e01b815260040160405180910390fd5b82156102945761024760208901896118e8565b6001600160a01b0316848461025d600182611917565b81811061026c5761026c61192a565b905060600201604001602081019061028491906118e8565b6001600160a01b031614156102c6565b6102a160208901896118e8565b6001600160a01b03166102ba60408a0160208b016118e8565b6001600160a01b031614155b156102e45760405163c4c321d160e01b815260040160405180910390fd5b60016002555f6102f760208a018a6118e8565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa15801561033b573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061035f919061193e565b6001549091506001600160a01b031663d8eabcb88a8a8a8a61038760408501602086016118e8565b8b8b60405160200161039b9392919061196a565b6040516020818303038152906040526040518663ffffffff1660e01b81526004016103ca959493929190611a3b565b60408051808303815f875af11580156103e5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104099190611ade565b505f905061041a60208b018b6118e8565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa15801561045e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610482919061193e565b9050818111610491575f61049b565b61049b8282611917565b9250838310156104cd5760405163c7cdcdad60e01b815260048101849052602481018590526044015b60405180910390fd5b5f60025580156104f8576104f86104e760208c018c6118e8565b5f546001600160a01b031683610b41565b6001600160a01b0389167fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b361053060208d018d6118e8565b61054060408e0160208f016118e8565b604080516001600160a01b039384168152929091166020830152810186905260600160405180910390a25050979650505050505050565b6001546001600160a01b0316331415806105945750600254600114155b156105b257604051630d84beff60e31b815260040160405180910390fd5b5f806105c083850185611b6e565b6040516370a0823160e01b815230600482015291935091505f906001600160a01b038416906370a0823190602401602060405180830381865afa158015610609573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061062d919061193e565b9050825f5b835181101561068f5761065f8482815181106106505761065061192a565b60200260200101518685610c26565b92508381815181106106735761067361192a565b6020908102919091010151604001519450849150600101610632565b506040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156106d4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106f8919061193e565b9050878110156107255760405163ba0e3cc360e01b815260048101829052602481018990526044016104c4565b60015461073d9083906001600160a01b03168a6112da565b5050505050505050565b5f80546001600160a01b03163314610772576040516330cd747160e01b815260040160405180910390fd5b6002541561079357604051633ef3337560e01b815260040160405180910390fd5b60038311806107a757506126ac8260400135115b156107c55760405163c4c321d160e01b815260040160405180910390fd5b8215610825576107d860208901896118e8565b6001600160a01b031684846107ee600182611917565b8181106107fd576107fd61192a565b905060600201604001602081019061081591906118e8565b6001600160a01b03161415610857565b61083260208901896118e8565b6001600160a01b031661084b60408a0160208b016118e8565b6001600160a01b031614155b156108755760405163c4c321d160e01b815260040160405180910390fd5b60016002555f61088860208a018a6118e8565b6040516370a0823160e01b81523060048201529091505f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156108cf573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108f3919061193e565b6001549091506001600160a01b031663d8eabcb88b8b8b8b61091b60408501602086016118e8565b8c8c60405160200161092f9392919061196a565b6040516020818303038152906040526040518663ffffffff1660e01b815260040161095e959493929190611a3b565b60408051808303815f875af1158015610979573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061099d9190611ade565b50506109a9828261148d565b925083606001358310156109dd5760405163c7cdcdad60e01b815260048101849052606085013560248201526044016104c4565b610a11848361271060408301356109f8606085013589611917565b610a029190611c69565b610a0c9190611c80565b61151a565b610a1b828261148d565b92508360600135831015610a4f5760405163c7cdcdad60e01b815260048101849052606085013560248201526044016104c4565b5f6002819055610a5f8483611c9f565b1115610a85575f54610a859083906001600160a01b0316610a808685611c9f565b610b41565b6001600160a01b0389167fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b38361054060408e0160208f016118e8565b6003546001600160a01b031633141580610ae457506003546001600160a01b0316155b80610af25750600254600114155b15610b1057604051630d84beff60e31b815260040160405180910390fd5b5f808513610b1e5783610b20565b845b600454909150610b3a906001600160a01b03163383610b41565b5050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610b9c9190611cb2565b5f604051808303815f865af19150503d805f8114610bd5576040519150601f19603f3d011682016040523d82523d5f602084013e610bda565b606091505b5091509150811580610c085750805115801590610c08575080806020019051810190610c069190611ccd565b155b15610b3a57604051631fa04fcd60e11b815260040160405180910390fd5b5f811580610c495750826001600160a01b031684604001516001600160a01b0316145b15610c675760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610caf573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cd3919061193e565b9050846020015160ff16600403610ea457836001600160a01b0316855f01516001600160a01b0316141580610d7d575084604001516001600160a01b0316846001600160a01b0316636f307dc36040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d4d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d719190611cec565b6001600160a01b031614155b15610d9b5760405163c4c321d160e01b815260040160405180910390fd5b60405163040b850f60e31b8152306004820152602481018490526001600160a01b0385169063205c2878906044016020604051808303815f875af1158015610de5573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e099190611ccd565b610e2657604051631fa04fcd60e11b815260040160405180910390fd5b60408086015190516370a0823160e01b815230600482015282916001600160a01b0316906370a0823190602401602060405180830381865afa158015610e6e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e92919061193e565b610e9c9190611917565b9150506112d3565b5f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610fde578551600380546001600160a01b039283166001600160a01b0319918216811790925560048054938916939091169290921790915563128acb0830838781610f295773fffd8963efd1fc6a506488495d951d5263988d25610f30565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610f97573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610fbb9190611ade565b5050600380546001600160a01b0319908116909155600480549091169055611258565b856020015160ff166001036110675785516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a906044015b602060405180830381865afa15801561103c573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611060919061193e565b92506111c0565b856020015160ff166002036110ae578551604051630ea099c160e01b8152600481018690526001600160a01b03878116602483015290911690630ea099c190604401611021565b856020015160ff166003036111a7575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa1580156110fe573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111229190611d1d565b50915091505f808461114757826001600160701b0316846001600160701b031661115c565b836001600160701b0316836001600160701b03165b90925090505f61116e896103e5611c69565b90508061117d846103e8611c69565b6111879190611c9f565b6111918383611c69565b61119b9190611c80565b975050505050506111c0565b60405163c4c321d160e01b815260040160405180910390fd5b6111ce85875f015186610b41565b5f80826111dc57845f6111df565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b15801561123f575f80fd5b505af1158015611251573d5f803e3d5ffd5b5050505050505b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa1580156112a0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112c4919061193e565b6112ce9190611917565b925050505b9392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b179052925183929187169161133391611cb2565b5f604051808303815f865af19150503d805f811461136c576040519150601f19603f3d011682016040523d82523d5f602084013e611371565b606091505b509150915081158061139f575080511580159061139f57508080602001905181019061139d9190611ccd565b155b156113bd57604051631fa04fcd60e11b815260040160405180910390fd5b825f036113cb575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b1790529151918716916114229190611cb2565b5f604051808303815f865af19150503d805f811461145b576040519150601f19603f3d011682016040523d82523d5f602084013e611460565b606091505b509092509050811580610c085750805115801590610c08575080806020019051810190610c069190611ccd565b6040516370a0823160e01b81523060048201525f9081906001600160a01b038516906370a0823190602401602060405180830381865afa1580156114d3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906114f7919061193e565b9050828111611506575f611510565b6115108382611917565b9150505b92915050565b805f0361152657505050565b5f61153760408501602086016118e8565b90505f816001600160a01b0316846001600160a01b031614611597576040805160608101909152611592908061157060208901896118e8565b6001600160a01b0390811682525f602083015285166040909101528585610c26565b611599565b825b604051632e1a7d4d60e01b8152600481018290529091506001600160a01b03831690632e1a7d4d906024015f604051808303815f87803b1580156115db575f80fd5b505af11580156115ed573d5f803e3d5ffd5b50506040515f925041915083908381818185875af1925050503d805f8114611630576040519150601f19603f3d011682016040523d82523d5f602084013e611635565b606091505b50509050806116575760405163197121f560e01b815260040160405180910390fd5b505050505050565b6001600160a01b0381168114611673575f80fd5b50565b5f8060408385031215611687575f80fd5b82356116928161165f565b946020939093013593505050565b5f60a082840312156116b0575f80fd5b50919050565b5f8083601f8401126116c6575f80fd5b50813567ffffffffffffffff8111156116dd575f80fd5b6020830191508360206060830285010111156116f7575f80fd5b9250929050565b5f805f805f805f610140888a031215611715575f80fd5b61171f89896116a0565b965060a088013561172f8161165f565b955060c0880135945060e0880135935061010088013567ffffffffffffffff811115611759575f80fd5b6117658a828b016116b6565b989b979a5095989497959661012090950135949350505050565b5f8083601f84011261178f575f80fd5b50813567ffffffffffffffff8111156117a6575f80fd5b6020830191508360208285010111156116f7575f80fd5b5f805f604084860312156117cf575f80fd5b83359250602084013567ffffffffffffffff8111156117ec575f80fd5b6117f88682870161177f565b9497909650939450505050565b5f805f805f805f8789036101a081121561181d575f80fd5b6118278a8a6116a0565b975060a08901356118378161165f565b965060c0890135955060e0890135945061010089013567ffffffffffffffff811115611861575f80fd5b61186d8b828c016116b6565b909550935050608061011f1982011215611885575f80fd5b506101208801905092959891949750929550565b5f805f80606085870312156118ac575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156118d0575f80fd5b6118dc8782880161177f565b95989497509550505050565b5f602082840312156118f8575f80fd5b81356112d38161165f565b634e487b7160e01b5f52601160045260245ffd5b8181038181111561151457611514611903565b634e487b7160e01b5f52603260045260245ffd5b5f6020828403121561194e575f80fd5b5051919050565b803560ff81168114611965575f80fd5b919050565b6001600160a01b038481168252604060208084018290528382018590525f9260609182860188865b898110156119de5781356119a58161165f565b8516835260ff6119b6838601611955565b1684840152868201356119c88161165f565b8516838801529185019190850190600101611992565b50909a9950505050505050505050565b5f5b83811015611a085781810151838201526020016119f0565b50505f910152565b5f8151808452611a278160208601602086016119ee565b601f01601f19169290920160200192915050565b5f6101208735611a4a8161165f565b6001600160a01b039081168452602089013590611a668261165f565b9081166020850152604089013590611a7d8261165f565b9081166040850152606089013590611a948261165f565b166060840152608088810135908401526001600160a01b03871660a08401528560c08401528460e084015280610100840152611ad281840185611a10565b98975050505050505050565b5f8060408385031215611aef575f80fd5b505080516020909101519092909150565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff81118282101715611b3757611b37611b00565b60405290565b604051601f8201601f1916810167ffffffffffffffff81118282101715611b6657611b66611b00565b604052919050565b5f806040808486031215611b80575f80fd5b8335611b8b8161165f565b925060208481013567ffffffffffffffff80821115611ba8575f80fd5b818701915087601f830112611bbb575f80fd5b813581811115611bcd57611bcd611b00565b611bdb848260051b01611b3d565b8181528481019250606091820284018501918a831115611bf9575f80fd5b938501935b82851015611c585780858c031215611c14575f80fd5b611c1c611b14565b8535611c278161165f565b8152611c34868801611955565b8782015287860135611c458161165f565b8189015284529384019392850192611bfe565b508096505050505050509250929050565b808202811582820484141761151457611514611903565b5f82611c9a57634e487b7160e01b5f52601260045260245ffd5b500490565b8082018082111561151457611514611903565b5f8251611cc38184602087016119ee565b9190910192915050565b5f60208284031215611cdd575f80fd5b815180151581146112d3575f80fd5b5f60208284031215611cfc575f80fd5b81516112d38161165f565b80516001600160701b0381168114611965575f80fd5b5f805f60608486031215611d2f575f80fd5b611d3884611d07565b9250611d4660208501611d07565b9150604084015163ffffffff81168114611d5e575f80fd5b80915050925092509256fea26469706673582212205ca14cd3863009f73e9eecc9085c6ad478b5bbaa207ccbc4a9faf65fb1ff6d7064736f6c63430008180033"

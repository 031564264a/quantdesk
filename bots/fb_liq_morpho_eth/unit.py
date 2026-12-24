"""fb_liq_morpho_eth：Ethereum の Morpho Blue の清算を、元手なし・同じ取引の中で担保を売って返す形で試算する paper の単位。

作り手：会話の Opus（2026-12-22 21:10 JST、オーナー指示「morpho の eth の bot を paper で作って試して」）。この単位は鍵を持たず送信もしない。
  試算がプラスなら依頼（intents）を出す。本番へのデプロイと送信は live/ai_live.py（live/live.yaml）。
まねた相手：契約 0x41e8e31ee3f52c3b9f5a971c0c7be27950b9732e の取引 0x02e0753a9f13a31f86797115e3c9147194630a304fc5277234d2725c987b66c2。
  Morpho の ONDO/USDC を清算し、同じ取引の中で ONDO → WETH → USDC を Uniswap v3 の 2 つのプールで売って返し、約 126 ドルの WETH を残した
  （ブロックの作り手への支払いは 0.63 ドル。wiki status/markets.json の morpho_ethereum と debug_traceTransaction で確認）。
形：fb_liq_morpho_arb の写し（契約のコードは本番の liq_morpho_base の MorphoLiquidator に、12-24 に 1:1 の包みをほどく段 kind 4 を足したもの。まねた相手は 0x274ebb1d9a56d19570f1e8e92ced4dec6c427e4a の 0x107a53ef7f88941a7a88b981ef49bc480ad1016b4b5c22be1dd4fe48b8fc2cee）。違うのはチェーン・交換先（Uniswap v2 も）・下の「再現」。
再現（replay）：他人の清算を見つけるたびに、その 1 つ前のブロックの状態で同じ借り手を試算する。
  healthy_before ＝ 1 つ前ではまだ清算できない（値段の更新と同じブロックで取られた。ブロックを見てから動く形では届かない）。
  positive ＝ 1 つ前で清算でき、ガス代を引いてもプラス（先に送れていれば取れた）。
限界：Curve・Pendle・償還でしか売れない担保は no_route か sim_revert_swap。競りの支払いは入れていないので、純益は上限の見積もり。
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
S_RUN = sel("liquidate(" + MP + ",address,uint256,uint256," + HOP + "[],uint256)")     # 契約 MorphoLiquidator の入口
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


def rpc(method, params, timeout=20):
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


def min_profit_for(profit, cost_usd, px, decimals):
    """本番の minProfit（借入の資産の量）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    gas_units = int(cost_usd * 1.5 / px * 10 ** decimals) if px > 0 else 0
    return max(1, min(profit, max(profit // 2, gas_units)))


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
    """本番で送るのと同じ calldata（契約 MorphoLiquidator.liquidate。route は担保 → 借入の資産）。"""
    return S_RUN + encode([MP, "address", "uint256", "uint256", HOP + "[]", "uint256"],
                          [tuple(mp), borrower, seized, shares, [tuple(h) for h in route], min_profit])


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
    by_interest = 0
    out = []
    for k, (ok, r) in zip(keys, res[len(mids) + len(oracles):]):
        w = watch[k]
        mp = params[w["market"]]
        if not ok or len(r) < 96 or w["market"] not in mkt or not px.get(mp[2]):
            continue
        shares, collateral = word_int(r, 1), word_int(r, 2)
        mk = mkt[w["market"]]
        stored = to_assets_up(shares, word_int(mk, 2), word_int(mk, 3))
        borrowed = to_assets_up(shares, with_interest(word_int(mk, 2), rate.get(w["market"], 0), ts - word_int(mk, 4)), word_int(mk, 3))
        if shares > 0 and collateral > 0 and liquidatable(borrowed, collateral, px[mp[2]], mp[4]):
            by_interest += not liquidatable(stored, collateral, px[mp[2]], mp[4])
            out.append({"key": k, "user": w["user"], "market": w["market"], "mp": mp, "borrowed": borrowed, "shares": shares,
                        "collateral": collateral, "price": px[mp[2]], "lltv": mp[4], "ldec": w["ldec"], "lpx": w["lpx"]})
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
                e["result"] = "healthy_before"
            else:
                p = pos[0]
                p["ldec"], p["lpx"] = (state.get("loan_px") or {}).get(p["mp"][0].lower(), (None, 0.0))   # 清算された人は見張りから消えるので、値段は貸付の資産ごとに覚える
                routes = find_routes(state, p["mp"][1], p["mp"][0], time.time())
                best, kinds = best_sim(p, routes) if routes else (None, {"no_route": 1})
                if not best:
                    e["result"] = max(kinds, key=kinds.get)
                else:
                    e["profit_loan"], e["loan"] = str(best["profit"]), p["mp"][0]
                    if p["lpx"] and p["ldec"] is not None:
                        gas, _ = gas_of(best["data"])
                        price = int(rpc("eth_gasPrice", []), 16)
                        _, net = net_usd(best["profit"] / 10 ** p["ldec"] * p["lpx"], gas, price, native_price(state, time.time()))
                        e["net_usd"] = round(net, 4)
                        e["result"] = "positive" if net > 0 else "negative"
                    else:
                        e["result"] = "sim_ok_unpriced"
        except Exception as ex:  # noqa: BLE001
            e["result"] = rpc_kind(ex)
        finally:
            BLOCK[0] = "latest"
        cum[e["result"]] = cum.get(e["result"], 0) + 1
        out.append(e)
    state["replay"] = out[-20:]
    res["replay_cum"], res["replay_last"] = cum, state["replay"][-5:]


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    watched_before = set(state.get("watch", {}))
    try:
        watch = refresh_watch(state)
    except Exception as e:  # noqa: BLE001
        fail(res, "rpc_denied", str(e)[:140])
        watch = state.get("watch", {})
    fresh = scan(state, head, res)
    race = judge_races(state, fresh, watched_before, res)
    liq = read_positions(state, watch) if watch else []
    interest = state.get("interest")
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
        cost, net = net_usd(p_usd, gas, gas_price, native_usd)
        final = liq_data(mp, user, best["seized"], best["shares"], best["route"], min_profit_for(best["profit"], cost, lpx, ldec))
        c.update({"result": "sim_ok", "size": best["size"], "hops": len(best["route"]), "profit_loan": str(best["profit"]),
                  "profit_usd": round(p_usd, 6), "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6),
                  "calldata": {"to": "MorphoLiquidator（未デプロイ）", "selector": "0x" + final[:4].hex(), "bytes": len(final)}})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            if not fresh_one:
                skip[p["key"]] = t0 + SKIP_FAIL_SEC
            continue
        if mp[0].lower() not in CASH:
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
        "interest": interest, "watching": len(watch), "liquidatable": len(liq), "skipped_positions": len(liq) - len(todo),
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
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610060575f3560e01c80637a4e4ecf146100645780638da5cb5b14610079578063b8dde51b146100a8578063cf7ea196146100c9578063d8fbc833146100dc578063fa461e33146100ef575b5f80fd5b6100776100723660046110ab565b610102565b005b5f5461008b906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100bb6100b63660046110d5565b610147565b60405190815260200161009f565b6100776100d73660046111d1565b6104f8565b60015461008b906001600160a01b031681565b6100776100fd366004611219565b6106c8565b5f546001600160a01b0316331461012c576040516330cd747160e01b815260040160405180910390fd5b5f546101439083906001600160a01b031683610748565b5050565b5f80546001600160a01b03163314610172576040516330cd747160e01b815260040160405180910390fd5b6002541561019357604051633ef3337560e01b815260040160405180910390fd5b60038311156101b55760405163c4c321d160e01b815260040160405180910390fd5b8215610215576101c86020890189611268565b6001600160a01b031684846101de600182611297565b8181106101ed576101ed6112b0565b90506060020160400160208101906102059190611268565b6001600160a01b03161415610247565b6102226020890189611268565b6001600160a01b031661023b60408a0160208b01611268565b6001600160a01b031614155b156102655760405163c4c321d160e01b815260040160405180910390fd5b60016002555f61027860208a018a611268565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156102bc573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102e091906112c4565b6001549091506001600160a01b031663d8eabcb88a8a8a8a6103086040850160208601611268565b8b8b60405160200161031c939291906112f0565b6040516020818303038152906040526040518663ffffffff1660e01b815260040161034b9594939291906113c1565b60408051808303815f875af1158015610366573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061038a9190611464565b505f905061039b60208b018b611268565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156103df573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061040391906112c4565b9050818111610412575f61041c565b61041c8282611297565b92508383101561044e5760405163c7cdcdad60e01b815260048101849052602481018590526044015b60405180910390fd5b5f60025580156104795761047961046860208c018c611268565b5f546001600160a01b031683610748565b6001600160a01b0389167fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b36104b160208d018d611268565b6104c160408e0160208f01611268565b604080516001600160a01b039384168152929091166020830152810186905260600160405180910390a25050979650505050505050565b6001546001600160a01b0316331415806105155750600254600114155b1561053357604051630d84beff60e31b815260040160405180910390fd5b5f80610541838501856114f4565b6040516370a0823160e01b815230600482015291935091505f906001600160a01b038416906370a0823190602401602060405180830381865afa15801561058a573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105ae91906112c4565b9050825f5b8351811015610610576105e08482815181106105d1576105d16112b0565b6020026020010151868561082d565b92508381815181106105f4576105f46112b0565b60209081029190910101516040015194508491506001016105b3565b506040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610655573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061067991906112c4565b9050878110156106a65760405163ba0e3cc360e01b81526004810182905260248101899052604401610445565b6001546106be9083906001600160a01b03168a610ee1565b5050505050505050565b6003546001600160a01b0316331415806106eb57506003546001600160a01b0316155b806106f95750600254600114155b1561071757604051630d84beff60e31b815260040160405180910390fd5b5f8085136107255783610727565b845b600454909150610741906001600160a01b03163383610748565b5050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916107a391906115ef565b5f604051808303815f865af19150503d805f81146107dc576040519150601f19603f3d011682016040523d82523d5f602084013e6107e1565b606091505b509150915081158061080f575080511580159061080f57508080602001905181019061080d919061160a565b155b1561074157604051631fa04fcd60e11b815260040160405180910390fd5b5f8115806108505750826001600160a01b031684604001516001600160a01b0316145b1561086e5760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156108b6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108da91906112c4565b9050846020015160ff16600403610aab57836001600160a01b0316855f01516001600160a01b0316141580610984575084604001516001600160a01b0316846001600160a01b0316636f307dc36040518163ffffffff1660e01b8152600401602060405180830381865afa158015610954573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109789190611629565b6001600160a01b031614155b156109a25760405163c4c321d160e01b815260040160405180910390fd5b60405163040b850f60e31b8152306004820152602481018490526001600160a01b0385169063205c2878906044016020604051808303815f875af11580156109ec573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a10919061160a565b610a2d57604051631fa04fcd60e11b815260040160405180910390fd5b60408086015190516370a0823160e01b815230600482015282916001600160a01b0316906370a0823190602401602060405180830381865afa158015610a75573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a9991906112c4565b610aa39190611297565b915050610eda565b5f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610be5578551600380546001600160a01b039283166001600160a01b0319918216811790925560048054938916939091169290921790915563128acb0830838781610b305773fffd8963efd1fc6a506488495d951d5263988d25610b37565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610b9e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bc29190611464565b5050600380546001600160a01b0319908116909155600480549091169055610e5f565b856020015160ff16600103610c6e5785516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a906044015b602060405180830381865afa158015610c43573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c6791906112c4565b9250610dc7565b856020015160ff16600203610cb5578551604051630ea099c160e01b8152600481018690526001600160a01b03878116602483015290911690630ea099c190604401610c28565b856020015160ff16600303610dae575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610d05573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d29919061165a565b50915091505f8084610d4e57826001600160701b0316846001600160701b0316610d63565b836001600160701b0316836001600160701b03165b90925090505f610d75896103e56116a6565b905080610d84846103e86116a6565b610d8e91906116bd565b610d9883836116a6565b610da291906116d0565b97505050505050610dc7565b60405163c4c321d160e01b815260040160405180910390fd5b610dd585875f015186610748565b5f8082610de357845f610de6565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610e46575f80fd5b505af1158015610e58573d5f803e3d5ffd5b5050505050505b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610ea7573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ecb91906112c4565b610ed59190611297565b925050505b9392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610f3a916115ef565b5f604051808303815f865af19150503d805f8114610f73576040519150601f19603f3d011682016040523d82523d5f602084013e610f78565b606091505b5091509150811580610fa65750805115801590610fa6575080806020019051810190610fa4919061160a565b155b15610fc457604051631fa04fcd60e11b815260040160405180910390fd5b825f03610fd2575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b17905291519187169161102991906115ef565b5f604051808303815f865af19150503d805f8114611062576040519150601f19603f3d011682016040523d82523d5f602084013e611067565b606091505b50909250905081158061080f575080511580159061080f57508080602001905181019061080d919061160a565b6001600160a01b03811681146110a8575f80fd5b50565b5f80604083850312156110bc575f80fd5b82356110c781611094565b946020939093013593505050565b5f805f805f805f8789036101408112156110ed575f80fd5b60a08112156110fa575f80fd5b5087965060a088013561110c81611094565b955060c0880135945060e0880135935061010088013567ffffffffffffffff80821115611137575f80fd5b818a0191508a601f83011261114a575f80fd5b813581811115611158575f80fd5b8b602060608302850101111561116c575f80fd5b602083019550809450505050610120880135905092959891949750929550565b5f8083601f84011261119c575f80fd5b50813567ffffffffffffffff8111156111b3575f80fd5b6020830191508360208285010111156111ca575f80fd5b9250929050565b5f805f604084860312156111e3575f80fd5b83359250602084013567ffffffffffffffff811115611200575f80fd5b61120c8682870161118c565b9497909650939450505050565b5f805f806060858703121561122c575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611250575f80fd5b61125c8782880161118c565b95989497509550505050565b5f60208284031215611278575f80fd5b8135610eda81611094565b634e487b7160e01b5f52601160045260245ffd5b818103818111156112aa576112aa611283565b92915050565b634e487b7160e01b5f52603260045260245ffd5b5f602082840312156112d4575f80fd5b5051919050565b803560ff811681146112eb575f80fd5b919050565b6001600160a01b038481168252604060208084018290528382018590525f9260609182860188865b8981101561136457813561132b81611094565b8516835260ff61133c8386016112db565b16848401528682013561134e81611094565b8516838801529185019190850190600101611318565b50909a9950505050505050505050565b5f5b8381101561138e578181015183820152602001611376565b50505f910152565b5f81518084526113ad816020860160208601611374565b601f01601f19169290920160200192915050565b5f61012087356113d081611094565b6001600160a01b0390811684526020890135906113ec82611094565b908116602085015260408901359061140382611094565b908116604085015260608901359061141a82611094565b166060840152608088810135908401526001600160a01b03871660a08401528560c08401528460e08401528061010084015261145881840185611396565b98975050505050505050565b5f8060408385031215611475575f80fd5b505080516020909101519092909150565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff811182821017156114bd576114bd611486565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156114ec576114ec611486565b604052919050565b5f806040808486031215611506575f80fd5b833561151181611094565b925060208481013567ffffffffffffffff8082111561152e575f80fd5b818701915087601f830112611541575f80fd5b81358181111561155357611553611486565b611561848260051b016114c3565b8181528481019250606091820284018501918a83111561157f575f80fd5b938501935b828510156115de5780858c03121561159a575f80fd5b6115a261149a565b85356115ad81611094565b81526115ba8688016112db565b87820152878601356115cb81611094565b8189015284529384019392850192611584565b508096505050505050509250929050565b5f8251611600818460208701611374565b9190910192915050565b5f6020828403121561161a575f80fd5b81518015158114610eda575f80fd5b5f60208284031215611639575f80fd5b8151610eda81611094565b80516001600160701b03811681146112eb575f80fd5b5f805f6060848603121561166c575f80fd5b61167584611644565b925061168360208501611644565b9150604084015163ffffffff8116811461169b575f80fd5b809150509250925092565b80820281158282048414176112aa576112aa611283565b808201808211156112aa576112aa611283565b5f826116ea57634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220bcfc35a02f0bc5f19afd6ff7a86e6e0ab8248bbb1815ea14b2d6d6a98bb36ab964736f6c63430008180033"

"""fb_liq_morpho_op：Optimism の Morpho（0xce95afbb…64af92）の清算を、元手なし・同じ取引の中で担保を売って返す形で試算する paper の単位。

作り手：作り手（2026-12-23、builder-pc）。この単位は鍵を持たず送信もしない。
まねた相手（Morpho の liquidate で WBTC を受け取り、同じ取引の中で WETH を挟んで USDC に売って返している。公開 RPC の受領書で確認）：
  0x500be2fd1023b21ccbb9f1efa8a7425929c3dd1bd712badfe4cc5bc9e878540c（清算者 0x598e3212…、返済 12,802.22 USDC、+185.60 USDC、ガス 0.0687 ETH）
  0xe729e1508c04b4270fbaa6d14b9df0f15a6e48162cbc5eb1b5856c41bb18aa44（清算者 0xf000042d…、返済 8,702.25 USDC、+0.0373 WETH、ガス 0.0003 ETH）
  0x63fa9625b08f28f6c35c408c65ee09ff21761162975d9ac8c0e1f1681ffa0c8f（同じ清算者、返済 4,899.78 USDC、+0.0421 WETH、ガス 0.0003 ETH）
再現と、割れていた時間：notes/fb/2026-12-23-0100-fb_liq_morpho_op.md。
この市場は 1 人の大きい借り手を何十回にも分けて清算していた（売り場が浅く、全部は一度に売れない）。だから返す割合をいくつも並べて試し、利益がいちばん大きい大きさを探す。
静かな日は機会 0 が普通（清算は値下がりの日に固まる）。
借り手は Morpho の API（健全度 1.10 以下）と、Morpho のログの Borrow（約 60 日さかのぼる）から取り、持ち高・市場・値段・利率はチェーンで読む。健全度は前の更新からの利息を足して見る。
割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_morpho_op"
CHAIN = "optimism"
RELAY = "http://127.0.0.1:8545/paper/optimism"

CHAIN_ID = 10
API = "https://api.morpho.org/graphql"

MORPHO = "0xce95afbb8ea029495c66020883f87aae8864af92"
USDC = "0x0b2c639c533813f4aa9d7837caf62653d097ff85"
USDCE = "0x7f5c764cbc14f9669b88837ca1490cca17c31607"
USDT = "0x94b008aa00579c1307b0ef2c499ad98a8ce58e58"
WETH = "0x4200000000000000000000000000000000000006"
DECIMALS = {USDC: 6, USDCE: 6, USDT: 6, WETH: 18}          # 借入（＝利益を残す通貨）。どれも live/ai_live.py の CASH にある
# 工場 →（getPool の 3 番目の引数の型、値の一覧）。どのプールも uniswapV3SwapCallback で払いを求める
SEED = {"0x8e77af0efaf4a3d59f37126c77f6f0ee7b56bcb1363c0986b8f6087b93ba833e":      # 証拠の市場（WBTC 担保・USDC 借入、86%）と、その日に清算された 2 人
        ["0x88cd0d18e608b689fbab5644b83b08f7a267b6e8", "0x649bbc82359d6d1408b17463b400d6044a5bc01a"]}
FACTORIES = {"0x1f98431c8ad98523631ae4a59f267346ea31f984": ("uint24", (100, 500, 3000, 10000)),                  # Uniswap v3
             "0xfeab42d90055db3a0616249f76b6002d72266778": ("int24", (1, 10, 50, 100, 150, 200, 250)),            # Velodrome の集中流動性（証拠のプール 0x2a7606f1 の factory()、刻みは tickSpacings()）
             "0xcc0bddb707055e04e497ab22a59c2af4391cd12f": ("int24", (1, 50, 100, 200, 2000))}                    # 同じ型の前の工場（証拠のプール 0x84ce89b4 の factory()）
MIDS = (WETH, USDC, USDT)
PRICE_POOL = "0x1fb3cf6e48f1e7b10213e7b6d87d4c073c7fdb7b"  # USDC/WETH 0.05%（token0 = USDC）。ETH のドル換算
L1_ORACLE = "0x420000000000000000000000000000000000000f"   # OP Stack の L1 手数料
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
WATCH_HF, API_EVERY_SEC, API_PAGES = 1.10, 60, 5

DRY_ADDR = "0x00000000000000000000000000000000000fb0e4"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e3"   # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40
E18, E36 = 10 ** 18, 10 ** 36
MIN_NET_USD = 0.05
MIN_DEBT_USD = 10.0            # これより小さい借金は見張らない（塵）
NEAR_HF = 1.02                 # これ未満の借り手が居る間は、1 回の中で 1 秒おきに読み直す（1 ブロック 2 秒）
NEAR_SEC, NEAR_GAP = 24, 1.0
SIM_GAS, GAS_FALLBACK = 5_000_000, 900_000
L1_FALLBACK = 2 * 10 ** 13      # 読めないときの L1 手数料（wei）。証拠の 2 件は 6.6e12〜9.3e12
NEAR_DEBT_USD = 50.0           # 寸前の見張り直しは、借入がドル建てで、この額以上の借り手だけ（wstETH/WETH のような組は値段がほとんど動かない）
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 10_000, 100, 40, 8
SCAN_EVERY_SEC, POOL_TTL = 60, 6 * 3600
BACK_BLOCKS, BACK_CHUNKS = 2_600_000, 3    # 借り手を探しに昔のログも読む（約 60 日、1 回に 3 つずつ）
FULL_EVERY_SEC = 600           # ログで見つけた借り手の全員を読み直す間隔
MC_CHUNK = 200
COARSE = (1, 4, 16, 64, 256, 1024)   # まず全部の道を、借金の 1/これ の大きさで試す
FINE = 3                       # 次に良かった道を、いちばん良い大きさの 1/8〜8 倍まで 2 倍きざみで試す
LAST = ((5, 4), (3, 2), (7, 4), (5, 8), (3, 4), (7, 8))   # 最後に、いちばん良い大きさのこの倍率も試す
ONE = 65_536                    # 割合の単位（1 = 全部）
BATCH, BATCH_GAS = 8, 20_000_000   # 1 回の eth_call で試す数（contracts/Prober.sol。1 つ 220 万ガスまで）
MAX_DIRECT, MAX_MID_LEG, TOP_ROUTES = 4, 2, 3
REISSUE_BLOCKS, REISSUE_UP = 30, 1.2   # 同じ持ち高のままなら、30 ブロック（約 60 秒）か利益が 2 割増えるまで依頼を出し直さない
MAX_CANDIDATES = 4

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


MP = "(address,address,address,address,uint256)"
MK = "(uint128,uint128,uint128,uint128,uint128,uint128)"
HOP = "(address,uint8,address)"
S_RUN = sel("liquidate(" + MP + ",address,uint256,uint256," + HOP + "[],uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_PARAMS, S_MKT, S_POS = sel("idToMarketParams(bytes32)"), sel("market(bytes32)"), sel("position(bytes32,address)")
S_PRICE, S_RATE, S_TS = sel("price()"), sel("borrowRateView(" + MP + "," + MK + ")"), sel("getCurrentBlockTimestamp()")
S_SLOT0, S_BAL, S_L1 = sel("slot0()"), sel("balanceOf(address)"), sel("getL1Fee(bytes)")
S_MANY = sel("many(address,bytes[])")
T_BORROW = "0x" + kec(b"Borrow(bytes32,address,address,address,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
REVERTS = {"0x" + sel(s).hex(): k for s, k in (("SwapShort(uint256,uint256)", "sim_revert_swap"), ("NotEnoughProfit(uint256,uint256)", "sim_negative"),
                                               ("BadRoute()", "sim_revert_swap"), ("TokenCallFailed()", "sim_revert_swap"))}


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


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "limit" in m or "too complex" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "does not exist" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls[i:i + MC_CHUNK]]])
        raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"])
        out += [bytes(b) if ok and len(b) >= 32 else None for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    return out


def word(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


# ---------- Morpho の計算 ----------

def with_interest(total, rate, dt):
    """前の更新から dt 秒たった今の借入の合計（Morpho の _accrueInterest・wTaylorCompounded と同じ）。"""
    if rate <= 0 or dt <= 0:
        return total
    a = rate * dt
    b = a * a // (2 * E18)
    return total + total * (a + b + b * a // (3 * E18)) // E18


def debt_of(shares, total, total_shares):
    """Morpho の toAssetsUp。"""
    return (shares * (total + 1) + total_shares + 10 ** 6 - 1) // (total_shares + 10 ** 6)


def limit_of(coll, price, lltv):
    """借りてよい上限（借入の通貨）。借金がこれを超えると清算できる。"""
    return coll * price // E36 * lltv // E18


def cross_in(p, ts, horizon=90 * 86400):
    """値段が動かないとき、あと何秒で利息だけで割れるか。割れていれば 0、horizon までに割れなければ None。"""
    def over(t):
        return debt_of(p["shares"], with_interest(p["tba"], p["rate"], ts + t - p["last"]), p["tbs"]) > p["limit"]
    if over(0):
        return 0
    if not over(horizon):
        return None
    lo, hi = 0, horizon
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if over(mid) else (mid, hi)
    return hi


def min_profit_for(profit, cost_units):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, cost_units * 3 // 2)))


# ---------- 読む ----------

Q = """query($c:[Int!],$s:Int){ marketPositions(first:1000, skip:$s, orderBy: BorrowShares, orderDirection: Desc,
  where:{healthFactor_lte:%s, chainId_in:$c}) { items { user{address} market{marketId} } } }""" % WATCH_HF


def api(query, variables):
    j = SESSION.post(API, json={"query": query, "variables": variables}, timeout=20).json()
    if j.get("errors") or not j.get("data"):
        raise ValueError("morpho_api:" + json.dumps(j.get("errors"))[:120])
    return j["data"]


def refresh_users(state, now, res):
    """API から健全度 WATCH_HF 以下の借り手を取り直す。読めなければ前の一覧のまま続ける。"""
    if now - state.get("api_t", 0) < API_EVERY_SEC and state.get("users"):
        return
    try:
        got = {}
        for page in range(API_PAGES):
            items = api(Q, {"c": [CHAIN_ID], "s": page * 1000})["marketPositions"]["items"]
            for it in items:
                got.setdefault(it["market"]["marketId"].lower(), set()).add(it["user"]["address"].lower())
            if len(items) < 1000:
                break
        state["users"] = {m: sorted(us) for m, us in got.items()}
        state["api_t"] = now
    except Exception as e:  # noqa: BLE001
        fail(res, "api_error", "api:" + str(e)[:110])


def known(state, every=True):
    """見張る借り手 {市場: [借り手]}。API の一覧に、ログの Borrow で見つけた人を足す（API が落ちても・Optimism を返さなくても見えるように）。
    ログの人は多いので、ふだんは前に健全度 WATCH_HF 以下だった人だけ、FULL_EVERY_SEC ごとに全員を読む。"""
    out = {m: set(us) for m, us in state.get("users", {}).items()}
    more = state.setdefault("seen", {m: list(us) for m, us in SEED.items()}) if every else state.get("hot", {})
    for m, us in more.items():
        out.setdefault(m, set()).update(us)
    return {m: sorted(us) for m, us in out.items()}


def load_markets(state, now):
    """市場の中身（変わらない）を、知らない市場の分だけ読む。"""
    ps = state.setdefault("params", {})
    need = [m for m in known(state) if m not in ps]
    for m, b in zip(need, multicall([(MORPHO, S_PARAMS + bytes.fromhex(m[2:])) for m in need]) if need else []):
        if b and len(b) >= 160:
            v = decode(["address", "address", "address", "address", "uint256"], b[:160])
            ps[m] = [v[0].lower(), v[1].lower(), v[2].lower(), v[3].lower(), v[4]]
    return ps


def eth_usd(state, now):
    c = state.get("eth")
    if c and now - c["t"] < 60:
        return c["p"]
    b = multicall([(PRICE_POOL, S_SLOT0)])[0]
    p = 1e12 / (word(b) / 2 ** 96) ** 2 if b and word(b) else 0.0
    p = p if 100 < p < 100_000 else 0.0
    if p:
        state["eth"] = {"t": now, "p": p}
    return p


def usd(token, amount, eth):
    return amount / 10 ** DECIMALS[token] * (eth if token == WETH else 1.0)


def read(state, ps, every=True):
    """見張りの借り手を読む。→ (ブロックの時刻, [{key, market, user, debt, limit, hf, …}])"""
    users = known(state, every)
    ms = [m for m in users if m in ps and ps[m][0] in DECIMALS]
    pairs = [(m, x) for m in ms for x in users[m]]
    r = multicall([(MULTICALL3, S_TS)] + [(MORPHO, S_MKT + bytes.fromhex(m[2:])) for m in ms] + [(ps[m][2], S_PRICE) for m in ms]
                  + [(MORPHO, S_POS + bytes.fromhex(m[2:]) + pad(x)) for m, x in pairs])
    ts, n = word(r[0]) if r[0] else int(time.time()), len(ms)
    mk = {m: decode(["uint256"] * 6, b[:192]) for m, b in zip(ms, r[1:1 + n]) if b and len(b) >= 192}
    px = {m: word(b) for m, b in zip(ms, r[1 + n:1 + 2 * n]) if b}
    live = [m for m in mk if mk[m][2] and ps[m][3] != ZERO]
    rate = {m: word(b) for m, b in zip(live, multicall([(ps[m][3], S_RATE + encode([MP, MK], [tuple(ps[m]), tuple(mk[m])])) for m in live]) if live else []) if b}
    out, lost = [], set()
    for (m, x), b in zip(pairs, r[1 + 2 * n:]):
        if not b or len(b) < 96 or m not in mk or not px.get(m):
            lost.add((m, x))
            continue
        shares, coll = word(b, 1), word(b, 2)
        if not shares or not coll:
            continue
        p = {"key": x + m, "market": m, "user": x, "mp": ps[m], "shares": shares, "coll": coll, "tba": mk[m][2], "tbs": mk[m][3], "last": mk[m][4],
             "rate": rate.get(m, 0), "limit": limit_of(coll, px[m], ps[m][4])}
        p["debt"] = debt_of(shares, with_interest(p["tba"], p["rate"], ts - p["last"]), p["tbs"])
        p["raw_debt"] = debt_of(shares, p["tba"], p["tbs"])
        p["hf"] = p["limit"] / max(p["debt"], 1)
        out.append(p)
    if every:
        hot = {}
        for m, us in state.get("hot", {}).items():                # 読めなかった人は健全とみなさず、前の一覧に居たなら残す（最大 10 分見落としていた、12-27）
            for x in us:
                if (m, x) in lost:
                    hot.setdefault(m, []).append(x)
        for p in out:
            if p["hf"] < WATCH_HF:
                hot.setdefault(p["market"], []).append(p["user"])
        state["hot"] = hot
    return ts, out


def pool_call(factory, kind, a, b, x):
    return factory, sel(f"getPool(address,address,{kind})") + encode(["address", "address", kind], [a, b, x])


def routes(state, now, coll, loan):
    """担保 → 借入の通貨の道。3 つの工場が返すプールだけ、受け取る側の残高が多い順。直の道と、WETH・USDC・USDT を挟む道。"""
    memo = state.setdefault("routes", {})
    c = memo.get(coll + loan)
    if c and now - c["t"] < POOL_TTL:
        return c["r"]
    mids = [m for m in MIDS if m not in (coll, loan)]
    legs = [(coll, loan)] + [(coll, m) for m in mids] + [(m, loan) for m in mids]
    q = [(a, b, x, kind, v) for a, b in legs for x, (kind, vs) in FACTORIES.items() for v in vs]
    raw = multicall([pool_call(x, kind, a, b, v) for a, b, x, kind, v in q])
    got = [("0x" + x[12:32].hex()) if x else ZERO for x in raw]
    real = [(a, b, p) for (a, b, *_), p in zip(q, got) if p != ZERO]
    held = multicall([(b, S_BAL + pad(p)) for _, b, p in real]) if real else []
    bal = [word(b) if b else 0 for b in held]
    best = {leg: [p for _, p in sorted(((v, p) for (a, b, p), v in zip(real, bal) if (a, b) == leg and v), reverse=True)] for leg in legs}
    rs = [[[p, 0, loan]] for p in best[legs[0]][:MAX_DIRECT]]
    for m in mids:
        rs += [[[p, 0, m], [x, 0, loan]] for p in best[(coll, m)][:MAX_MID_LEG] for x in best[(m, loan)][:MAX_MID_LEG]]
    if None in raw + held:                                       # 応答が欠けた：空や途中までの一覧を 6 時間使わない。前の一覧があればそれ、無ければ読めた分を今回だけ（12-27）
        return (c or {}).get("r") or rs
    if rs:
        memo[coll + loan] = {"t": now, "r": rs}
    return rs


# ---------- 試算 ----------

def liq_data(p, seized, shares, route, min_profit):
    """本番で送るのと同じ calldata（live/Contract.sol の liquidate）。"""
    return S_RUN + encode([MP, "address", "uint256", "uint256", HOP + "[]", "uint256"],
                          [tuple(p["mp"]), p["user"], seized, shares, [tuple(h) for h in route], min_profit])


def dry_override():
    """仮のアドレスに本番用の契約のコードを置く。slot 0 = owner、slot 1 = Morpho。"""
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): "0x" + pad(DRY_OWNER).hex(), slot(1): "0x" + pad(MORPHO).hex()}}}


def simulate(p, seized, shares, route):
    """→ 利益（借入の通貨）。取り消しは RpcError。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, seized, shares, route, 1).hex(), "gas": hex(SIM_GAS)}
    return int(rpc("eth_call", [tx, "latest", dry_override()]), 16)


def sizes_of(p, f):
    """借金の f/ONE を返す形（Morpho は持分か担保のどちらかで数える）。担保が足りない人は担保の側で数える。全部のときは両方を試す。"""
    lltv = p["mp"][4]
    lif = min(1.15, 1 / (1 - 0.3 * (1 - lltv / E18)))
    by_debt, by_coll = (0, p["shares"] * f // ONE), (p["coll"] * f // ONE, 0)
    short = p["limit"] * E18 / lltv < p["debt"] * lif            # 担保の値打ち < 借金と割引
    if f == ONE:
        return [by_debt, by_coll]
    return [by_coll if short else by_debt]


def probe(p, asks, kinds):
    """asks [(担保の量, 持分, 道)] を同じ状態からそれぞれ試す。→ [利益 か None]"""
    out, over = [], dry_override()
    over[DRY_OWNER] = {"code": PROBER}
    for i in range(0, len(asks), BATCH):
        cs = [liq_data(p, s, sh, r, 1) for s, sh, r in asks[i:i + BATCH]]
        data = S_MANY + encode(["address", "bytes[]"], [DRY_ADDR, cs])
        raw = rpc("eth_call", [{"from": DRY_OWNER, "to": DRY_OWNER, "data": "0x" + data.hex(), "gas": hex(BATCH_GAS)}, "latest", over])
        for ok, v in zip(*decode(["uint256[]", "uint256[]"], bytes.fromhex(raw[2:]))):
            if ok:
                out.append(v)
                continue
            k = REVERTS.get("0x" + (v >> 224).to_bytes(4, "big").hex(), "sim_revert_protocol")
            kinds[k] = kinds.get(k, 0) + 1
            out.append(None)
    return out


def best_size(p, rs, kinds, spare=None):
    """道と大きさを選ぶ。売り場が浅いと全部は売れないので、利益がいちばん大きい割合を探す。→ (利益, 担保の量, 持分, 道, 割合) か None。
    spare には、選んだ案だけが落ちたときに試す案（別の道のいちばんと、同じ道の半分以下の大きさ）を足す。"""
    memo = {}

    def look(pairs):
        """pairs [(道の番号, 割合)] のうち、まだ試していないものを試す。"""
        todo = [(i, f, s, sh) for i, f in dict.fromkeys(pairs) if (i, f) not in memo for s, sh in sizes_of(p, f) if s or sh]
        for (i, f, s, sh), v in zip(todo, probe(p, [(s, sh, rs[i]) for i, _, s, sh in todo], kinds)):
            if (i, f) not in memo or (v is not None and v > (memo[(i, f)] or (-1,))[0]):
                memo[(i, f)] = None if v is None else (v, s, sh, rs[i], f / ONE)
        return sorted((k for k, v in memo.items() if v), key=lambda k: -memo[k][0])

    good = look([(i, ONE // d) for d in COARSE for i in range(len(rs))])
    if not good:
        return None
    tops = {}
    for i, f in good:                                            # 道ごとのいちばん良い大きさ（良い順）
        tops.setdefault(i, f)
    good = look([(i, f * 2 ** (h + FINE) // 2 ** FINE) for i, f in list(tops.items())[:TOP_ROUTES] for h in range(-FINE, FINE + 1) if f * 2 ** (h + FINE) // 2 ** FINE <= ONE])
    i, f = good[0]
    good = look([(i, f * a // b) for a, b in LAST if f * a // b < ONE])
    if spare is not None:
        i, f = good[0]
        spare += [memo[k] for k in (next((k for k in good if k[0] != i), None), next((k for k in good if k[0] == i and k[1] * 2 <= f), None)) if k]
    return memo[good[0]]


def l1_fee(data):
    """L1 に載せる分の手数料（wei）。読めなければ None。"""
    try:
        return int(rpc("eth_call", [{"to": L1_ORACLE, "data": "0x" + (S_L1 + encode(["bytes"], [data])).hex()}, "latest"]), 16)
    except Exception:  # noqa: BLE001
        return None


def ask(state, p, profit, head):
    """依頼を出してよいか。同じ持ち高のままなら、しばらく（または利益が増えるまで）出し直さない。"""
    asked = state.setdefault("asked", {})
    for k in [k for k, v in asked.items() if head - v["block"] > 5000]:
        del asked[k]
    a = asked.get(p["key"])
    if a and a["shares"] == p["shares"] and head - a["block"] < REISSUE_BLOCKS and profit < a["profit"] * REISSUE_UP:
        return 0
    asked[p["key"]] = {"shares": p["shares"], "block": head, "profit": profit}
    return 1


def evaluate(state, res, p, head, now, eth):
    loan, coll = p["mp"][0], p["mp"][1]
    row = {"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 6), "debt_usd": round(usd(loan, p["debt"], eth), 2), "by_interest": int(p["raw_debt"] <= p["limit"])}
    res["candidates"].append(row)
    res["opportunities"] += 1
    rs = routes(state, now, coll, loan)
    if not rs:
        row["result"] = "no_route"
        return fail(res, "no_route")
    kinds, spare = {}, []
    best = best_size(p, rs, kinds, spare)
    if not best:
        # 大きすぎる形は Morpho の計算で落ちる。1 つでも売値の不足で落ちていれば、理由は売り場
        k = next((x for x in ("sim_negative", "sim_revert_swap") if x in kinds), "sim_revert_protocol")
        row["result"] = k
        return fail(res, k)
    for _, seized, shares, r, part in [best] + spare:            # 選んだ 1 つを、本番と同じ取引の形でもう一度。取り消しなら次の案（通信の失敗はそのまま外へ、12-27）
        try:
            profit = simulate(p, seized, shares, r)
            break
        except RpcError as e:
            if not (e.data or "revert" in str(e).lower()):
                raise
            k = REVERTS.get(e.data[:10], "sim_revert_protocol")
    else:
        row["result"] = k
        return fail(res, k)
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, seized, shares, r, 1).hex()}
    try:
        gas = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    l1 = l1_fee(liq_data(p, seized, shares, r, 1))
    if l1 is None:
        l1, row["l1_guess"] = L1_FALLBACK, 1
    gp = int(rpc("eth_gasPrice", []), 16)
    if not gp:                                                   # ガス単価が分からないのに費用 0 の黒字にしない（12-27）
        return fail(res, "price_unreliable")
    cost = (gas * gp + l1) / E18 * eth
    net = usd(loan, profit, eth) - cost
    row.update({"result": "sim_ok", "profit": profit, "in": loan[:8], "sells": coll[:10], "route": [h[0][:10] for h in r], "gas": gas, "gas_usd": round(cost, 5), "net_usd": round(net, 5), "part": round(part, 5)})
    if net < MIN_NET_USD:
        return fail(res, "sim_negative" if net <= 0 else "dust_skipped")
    res["sim_positive_now"] += 1
    row["sent_like"] = ask(state, p, profit, head)
    units = int(cost / usd(loan, 10 ** DECIMALS[loan], eth) * 10 ** DECIMALS[loan])
    if row["sent_like"]:
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Optimism の Morpho の清算 {p['user'][:10]} 純益 {net:.3f} ドル",
                                              "data": "0x" + liq_data(p, seized, shares, r, min_profit_for(profit, units)).hex()})
    eps = state.setdefault("episodes", {})
    if p["key"] not in eps:                                 # 同じ機会は 1 回だけ数える
        eps[p["key"]] = {"block": head, "net_usd": round(net, 5)}
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)


# ---------- 他人の清算 ----------

def fetch(state, frm, to, res, back=False):
    """Morpho のログを読む。topics では絞らず手元で選ぶ（中継の paper レーンは topics の入れ子で空を返したことがある）。読めなければ None。"""
    try:
        logs = rpc("eth_getLogs", [{"address": MORPHO, "fromBlock": hex(frm), "toBlock": hex(to)}]) or []
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "logs:" + str(e)[:110])
        state["chunk"] = max(MIN_CHUNK, (to - frm + 1) // 4)
        return None
    state["chunk"] = min(LOG_CHUNK, max(state.get("chunk", LOG_CHUNK), to - frm + 1) * 2)
    seen = {m: set(us) for m, us in state.setdefault("seen", {m: list(us) for m, us in SEED.items()}).items()}
    hot = state.setdefault("hot", {})
    for lg in logs:
        if lg["topics"][0] == T_BORROW:                          # Borrow(id, onBehalf, receiver が indexed)
            m, x = lg["topics"][1].lower(), "0x" + lg["topics"][2][-40:].lower()
            seen.setdefault(m, set()).add(x)
            if not back and x not in hot.setdefault(m, []):      # 借りたばかりの人は、全員の読み直し（最大 10 分後）を待たずに次から見る（12-27）
                hot[m].append(x)
    state["seen"] = {m: sorted(us) for m, us in seen.items()}
    return [lg for lg in logs if lg["topics"][0] == T_LIQ]


def scan(state, head, res):
    """新しい側のログを読み、残りで昔の側の借り手を集める。→ 他人の清算 [(ブロック, 取引, 清算者, 借り手 + 市場)]"""
    tip, liqs = head - LOG_LAG, []
    state.setdefault("fwd", max(0, tip - 1000))
    state.setdefault("back", state["fwd"] - 1)
    state.setdefault("floor", max(0, tip - BACK_BLOCKS))
    for _ in range(FWD_CHUNKS):
        frm, to = state["fwd"], min(state["fwd"] + max(MIN_CHUNK, state.get("chunk", LOG_CHUNK)) - 1, tip)
        if frm > to:
            break
        logs = fetch(state, frm, to, res)
        if logs is None:
            return liqs
        for lg in logs:
            t = lg["topics"]
            liqs.append((int(lg["blockNumber"], 16), lg["transactionHash"], "0x" + t[2][-40:].lower(), "0x" + t[3][-40:].lower() + t[1].lower()))
        state["fwd"] = to + 1
    for _ in range(BACK_CHUNKS):
        to = state["back"]
        frm = max(state["floor"], to - max(MIN_CHUNK, state.get("chunk", LOG_CHUNK)) + 1)
        if to < state["floor"] or fetch(state, frm, to, res, True) is None:
            break
        state["back"] = frm - 1
    return liqs


def judge(state, liqs, res):
    """先に依頼を出せる試算をしていた → won、見張っていたのに出せていなかった → lost、見張りの外 → unknown。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    eps = state.setdefault("episodes", {})
    for b, tx, by, key in liqs:
        e = eps.get(key)
        if e and e["block"] < b:
            r = "won_race"
        elif key in state.get("watched", []) and b > state.get("first_block", b):
            r = "lost_race"
            fail(res, "race_lost")
        else:
            r = "unknown"
        cum[r] += 1
        eps.pop(key, None)
        state["takes"] = (state.get("takes") or [])[-14:] + [{"block": b, "tx": tx, "by": by, "user": key[:42], "race": r, "ours": e}]


def _step(state, res):
    now = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    res.update({"head": head, "sim_positive_now": 0, "candidates": []})
    state.setdefault("first_block", head)
    if now - state.get("scan_t", 0) >= SCAN_EVERY_SEC:
        state["scan_t"] = now
        judge(state, scan(state, head, res), res)
    refresh_users(state, now, res)
    ps = load_markets(state, now)
    eth = eth_usd(state, now)
    if not eth:
        return fail(res, "price_unreliable")
    looks, stuck = 0, list(state.get("stuck") or [])            # 試して利益が出なかった人（古く試した順）
    while True:
        every = now - state.get("full_t", 0) >= FULL_EVERY_SEC and not looks
        ts, rows = read(state, ps, every)
        if every:
            state["full_t"] = now
        looks += 1
        rows = [p for p in rows if usd(p["mp"][0], p["debt"], eth) >= MIN_DEBT_USD]
        bad = sorted((p for p in rows if p["debt"] > p["limit"]), key=lambda p: -usd(p["mp"][0], p["debt"], eth))
        near = min((p["hf"] for p in rows if p["mp"][0] != WETH and p["debt"] <= p["limit"] and usd(p["mp"][0], p["debt"], eth) >= NEAR_DEBT_USD), default=9.0)
        # 割れる寸前の人が居る間は、次の回を待たずに読み直す
        # 前の回に試して売れなかった人（焦げ付きなど）が残っていても、見張りは続ける
        if any(p["key"] not in stuck for p in bad) or near >= NEAR_HF or time.time() - now > NEAR_SEC:
            break
        time.sleep(NEAR_GAP)
    if looks > 1:
        head = res["head"] = int(rpc("eth_blockNumber", []), 16)
    state["watched"] = sorted({p["key"] for p in rows})
    # 新しく割れた人が先、次に前に試したのが古い人（9 人目からは一度も試されなかった）。売れない人・赤字の人は割れている間ずっと覚え、寸前の見張りを止めさせない（12-27）
    turn = {k: i for i, k in enumerate(stuck)}
    picks = sorted(bad, key=lambda p: turn.get(p["key"], -1))[:MAX_CANDIDATES]
    state["stuck"] = [k for k in stuck if k in {p["key"] for p in bad} - {p["key"] for p in picks}]
    for p in picks:
        try:
            evaluate(state, res, p, head, now, eth)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:110])
        row = (res["candidates"] or [{}])[-1]
        if row.get("result") and "sent_like" not in row:         # 通信の失敗は、試したことにしない
            state["stuck"].append(p["key"])
    if not bad:
        fail(res, "no_opportunity")
    eps, keys = state.setdefault("episodes", {}), {p["key"] for p in bad}
    for k in list(eps):
        if k in keys:
            eps[k].pop("gone_block", None)
        elif "gone_block" not in eps[k]:
            eps[k]["gone_block"] = head                     # 健全に戻った・取られた（取られた分は次のログ読みで数える）
        elif head - eps[k]["gone_block"] > 5000:
            del eps[k]
    close = sorted(rows, key=lambda p: p["hf"])[:5]
    res.update({"watching": len(rows), "liquidatable": len(bad), "looks": looks, "eth_usd": round(eth, 6), "race_cum": state.get("race_cum"),
                "last_takes": (state.get("takes") or [])[-5:], "episodes": dict(list(eps.items())[-5:]), "n_known": sum(len(x) for x in known(state).values()),
                "nearest": [{"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 5), "debt_usd": round(usd(p["mp"][0], p["debt"], eth), 2),
                             "next_cross_sec": cross_in(p, ts)} for p in close],
                "n_seen": sum(len(x) for x in state.get("seen", {}).values()), "scan": {k: state.get(k) for k in ("fwd", "back", "floor", "chunk")}, "sec": round(time.time() - now, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# live/Contract.sol の実行後のコード（solc 0.8.24・optimizer 200。テストがソースと一致することを確かめる）
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061007a575f3560e01c8063b8dde51b11610058578063b8dde51b146100d5578063cf7ea196146100f6578063d8fbc83314610109578063fa461e331461007e575f80fd5b806323a69e751461007e5780637a4e4ecf146100935780638da5cb5b146100a6575b5f80fd5b61009161008c366004610f22565b61011c565b005b6100916100a1366004610f88565b61019c565b5f546100b8906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100e86100e3366004610fb2565b6101e1565b6040519081526020016100cc565b610091610104366004611069565b610592565b6001546100b8906001600160a01b031681565b6003546001600160a01b03163314158061013f57506003546001600160a01b0316155b8061014d5750600254600114155b1561016b57604051630d84beff60e31b815260040160405180910390fd5b5f808513610179578361017b565b845b600454909150610195906001600160a01b03163383610762565b5050505050565b5f546001600160a01b031633146101c6576040516330cd747160e01b815260040160405180910390fd5b5f546101dd9083906001600160a01b031683610762565b5050565b5f80546001600160a01b0316331461020c576040516330cd747160e01b815260040160405180910390fd5b6002541561022d57604051633ef3337560e01b815260040160405180910390fd5b600383111561024f5760405163c4c321d160e01b815260040160405180910390fd5b82156102af5761026260208901896110b1565b6001600160a01b031684846102786001826110e7565b81811061028757610287611100565b905060600201604001602081019061029f91906110b1565b6001600160a01b031614156102e1565b6102bc60208901896110b1565b6001600160a01b03166102d560408a0160208b016110b1565b6001600160a01b031614155b156102ff5760405163c4c321d160e01b815260040160405180910390fd5b60016002555f61031260208a018a6110b1565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610356573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061037a9190611114565b6001549091506001600160a01b031663d8eabcb88a8a8a8a6103a260408501602086016110b1565b8b8b6040516020016103b693929190611140565b6040516020818303038152906040526040518663ffffffff1660e01b81526004016103e5959493929190611211565b60408051808303815f875af1158015610400573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061042491906112b4565b505f905061043560208b018b6110b1565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610479573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061049d9190611114565b90508181116104ac575f6104b6565b6104b682826110e7565b9250838310156104e85760405163c7cdcdad60e01b815260048101849052602481018590526044015b60405180910390fd5b5f60025580156105135761051361050260208c018c6110b1565b5f546001600160a01b031683610762565b6001600160a01b0389167fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b361054b60208d018d6110b1565b61055b60408e0160208f016110b1565b604080516001600160a01b039384168152929091166020830152810186905260600160405180910390a25050979650505050505050565b6001546001600160a01b0316331415806105af5750600254600114155b156105cd57604051630d84beff60e31b815260040160405180910390fd5b5f806105db83850185611344565b6040516370a0823160e01b815230600482015291935091505f906001600160a01b038416906370a0823190602401602060405180830381865afa158015610624573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106489190611114565b9050825f5b83518110156106aa5761067a84828151811061066b5761066b611100565b60200260200101518685610847565b925083818151811061068e5761068e611100565b602090810291909101015160400151945084915060010161064d565b506040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156106ef573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107139190611114565b9050878110156107405760405163ba0e3cc360e01b815260048101829052602481018990526044016104df565b6001546107589083906001600160a01b03168a610d2a565b5050505050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916107bd919061143f565b5f604051808303815f865af19150503d805f81146107f6576040519150601f19603f3d011682016040523d82523d5f602084013e6107fb565b606091505b50915091508115806108295750805115801590610829575080806020019051810190610827919061145a565b155b1561019557604051631fa04fcd60e11b815260040160405180910390fd5b5f81158061086a5750826001600160a01b031684604001516001600160a01b0316145b156108885760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156108d0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108f49190611114565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610a30578551600380546001600160a01b039283166001600160a01b0319918216811790925560048054938916939091169290921790915563128acb083083878161097b5773fffd8963efd1fc6a506488495d951d5263988d25610982565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af11580156109e9573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a0d91906112b4565b5050600380546001600160a01b0319908116909155600480549091169055610caa565b856020015160ff16600103610ab95785516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a906044015b602060405180830381865afa158015610a8e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ab29190611114565b9250610c12565b856020015160ff16600203610b00578551604051630ea099c160e01b8152600481018690526001600160a01b03878116602483015290911690630ea099c190604401610a73565b856020015160ff16600303610bf9575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610b50573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b74919061148f565b50915091505f8084610b9957826001600160701b0316846001600160701b0316610bae565b836001600160701b0316836001600160701b03165b90925090505f610bc0896103e56114db565b905080610bcf846103e86114db565b610bd991906114f2565b610be383836114db565b610bed9190611505565b97505050505050610c12565b60405163c4c321d160e01b815260040160405180910390fd5b610c2085875f015186610762565b5f8082610c2e57845f610c31565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610c91575f80fd5b505af1158015610ca3573d5f803e3d5ffd5b5050505050505b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610cf2573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d169190611114565b610d2091906110e7565b9695505050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610d839161143f565b5f604051808303815f865af19150503d805f8114610dbc576040519150601f19603f3d011682016040523d82523d5f602084013e610dc1565b606091505b5091509150811580610def5750805115801590610def575080806020019051810190610ded919061145a565b155b15610e0d57604051631fa04fcd60e11b815260040160405180910390fd5b825f03610e1b575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610e72919061143f565b5f604051808303815f865af19150503d805f8114610eab576040519150601f19603f3d011682016040523d82523d5f602084013e610eb0565b606091505b5090925090508115806108295750805115801590610829575080806020019051810190610827919061145a565b5f8083601f840112610eed575f80fd5b50813567ffffffffffffffff811115610f04575f80fd5b602083019150836020828501011115610f1b575f80fd5b9250929050565b5f805f8060608587031215610f35575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115610f59575f80fd5b610f6587828801610edd565b95989497509550505050565b6001600160a01b0381168114610f85575f80fd5b50565b5f8060408385031215610f99575f80fd5b8235610fa481610f71565b946020939093013593505050565b5f805f805f805f878903610140811215610fca575f80fd5b60a0811215610fd7575f80fd5b5087965060a0880135610fe981610f71565b955060c0880135945060e0880135935061010088013567ffffffffffffffff80821115611014575f80fd5b818a0191508a601f830112611027575f80fd5b813581811115611035575f80fd5b8b6020606083028501011115611049575f80fd5b602083019550809450505050610120880135905092959891949750929550565b5f805f6040848603121561107b575f80fd5b83359250602084013567ffffffffffffffff811115611098575f80fd5b6110a486828701610edd565b9497909650939450505050565b5f602082840312156110c1575f80fd5b81356110cc81610f71565b9392505050565b634e487b7160e01b5f52601160045260245ffd5b818103818111156110fa576110fa6110d3565b92915050565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611124575f80fd5b5051919050565b803560ff8116811461113b575f80fd5b919050565b6001600160a01b038481168252604060208084018290528382018590525f9260609182860188865b898110156111b457813561117b81610f71565b8516835260ff61118c83860161112b565b16848401528682013561119e81610f71565b8516838801529185019190850190600101611168565b50909a9950505050505050505050565b5f5b838110156111de5781810151838201526020016111c6565b50505f910152565b5f81518084526111fd8160208601602086016111c4565b601f01601f19169290920160200192915050565b5f610120873561122081610f71565b6001600160a01b03908116845260208901359061123c82610f71565b908116602085015260408901359061125382610f71565b908116604085015260608901359061126a82610f71565b166060840152608088810135908401526001600160a01b03871660a08401528560c08401528460e0840152806101008401526112a8818401856111e6565b98975050505050505050565b5f80604083850312156112c5575f80fd5b505080516020909101519092909150565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff8111828210171561130d5761130d6112d6565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561133c5761133c6112d6565b604052919050565b5f806040808486031215611356575f80fd5b833561136181610f71565b925060208481013567ffffffffffffffff8082111561137e575f80fd5b818701915087601f830112611391575f80fd5b8135818111156113a3576113a36112d6565b6113b1848260051b01611313565b8181528481019250606091820284018501918a8311156113cf575f80fd5b938501935b8285101561142e5780858c0312156113ea575f80fd5b6113f26112ea565b85356113fd81610f71565b815261140a86880161112b565b878201528786013561141b81610f71565b81890152845293840193928501926113d4565b508096505050505050509250929050565b5f82516114508184602087016111c4565b9190910192915050565b5f6020828403121561146a575f80fd5b815180151581146110cc575f80fd5b80516001600160701b038116811461113b575f80fd5b5f805f606084860312156114a1575f80fd5b6114aa84611479565b92506114b860208501611479565b9150604084015163ffffffff811681146114d0575f80fd5b809150509250925092565b80820281158282048414176110fa576110fa6110d3565b808201808211156110fa576110fa6110d3565b5f8261151f57634e487b7160e01b5f52601260045260245ffd5b50049056fea26469706673582212209fb125b4f5dfdbb871190de9cd061fc6f48ce1c40befcb4da9d641abeff26b7f64736f6c63430008180033"

# contracts/Prober.sol の実行後のコード（同じ条件でコンパイル）
PROBER = "0x608060405234801561000f575f80fd5b5060043610610034575f3560e01c80632621b175146100385780634472f21d14610062575b5f80fd5b61004b6100463660046102fc565b610077565b6040516100599291906103b5565b60405180910390f35b6100756100703660046103e2565b61021d565b005b6060808267ffffffffffffffff8111156100935761009361044b565b6040519080825280602002602001820160405280156100bc578160200160208202803683370190505b5091508267ffffffffffffffff8111156100d8576100d861044b565b604051908082528060200260200182016040528015610101578160200160208202803683370190505b5090505f5b838110156102145730634472f21d878787858181106101275761012761045f565b90506020028101906101399190610473565b6040518463ffffffff1660e01b8152600401610157939291906104bd565b5f604051808303815f87803b15801561016e575f80fd5b505af192505050801561017f575060015b61020c573d8080156101ac576040519150601f19603f3d011682016040523d82523d5f602084013e6101b1565b606091505b50805160400361020a57808060200190518101906101cf91906104fc565b8584815181106101e1576101e161045f565b602002602001018585815181106101fa576101fa61045f565b6020908102919091010191909152525b505b600101610106565b50935093915050565b33301461025e5760405162461bcd60e51b81526004016102559060208082526004908201526339b2b63360e11b604082015260600190565b60405180910390fd5b5f80846001600160a01b0316622191c0858560405161027e92919061051e565b5f604051808303815f8787f1925050503d805f81146102b8576040519150601f19603f3d011682016040523d82523d5f602084013e6102bd565b606091505b5091509150815f525f6020526003815111156102dc5760208101516020525b60405ffd5b80356001600160a01b03811681146102f7575f80fd5b919050565b5f805f6040848603121561030e575f80fd5b610317846102e1565b9250602084013567ffffffffffffffff80821115610333575f80fd5b818601915086601f830112610346575f80fd5b813581811115610354575f80fd5b8760208260051b8501011115610368575f80fd5b6020830194508093505050509250925092565b5f815180845260208085019450602084015f5b838110156103aa5781518752958201959082019060010161038e565b509495945050505050565b604081525f6103c7604083018561037b565b82810360208401526103d9818561037b565b95945050505050565b5f805f604084860312156103f4575f80fd5b6103fd846102e1565b9250602084013567ffffffffffffffff80821115610419575f80fd5b818601915086601f83011261042c575f80fd5b81358181111561043a575f80fd5b876020828501011115610368575f80fd5b634e487b7160e01b5f52604160045260245ffd5b634e487b7160e01b5f52603260045260245ffd5b5f808335601e19843603018112610488575f80fd5b83018035915067ffffffffffffffff8211156104a2575f80fd5b6020019150368190038213156104b6575f80fd5b9250929050565b6001600160a01b03841681526040602082018190528101829052818360608301375f818301606090810191909152601f909201601f1916010192915050565b5f806040838503121561050d575f80fd5b505080516020909101519092909150565b818382375f910190815291905056fea2646970667358221220e1a5d2605cf2802f96554eb05cabd70f2bd6bf54d178c75bb355e1ca438090ca64736f6c63430008180033"

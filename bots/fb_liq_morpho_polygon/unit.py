"""fb_liq_morpho_polygon：Polygon の Morpho（0x1bf0c254…a25f67）の清算を、元手なし・同じ取引の中で担保を売って返す形で試算する paper の単位。

作り手：作り手（2026-12-23、builder-pc）。この単位は鍵を持たず送信もしない。
まねた相手（Morpho の liquidate で WBTC を受け取り、同じ取引の中で Uniswap v3 に売って USDC を返している。公開 RPC の受領書で確認）：
  0xf1be16254ee4ca9466e5a757690e9a49eb6d696e9fb8b1825b8ed1c0c3bf4fc0（清算者 0xa0000470…、返済 1,791.01 USDC、+35.98 USDC、ガス 0.45 POL）
  0x16f954f9108cbd378095ca27ac34e73c376e0a649024351a5d795a41a7d1856a（清算者 0xde9c0a7c…、返済 2,907.92 USDC、+113.19 USDC（受け取りは 1,514 POL）、ガス 0.32 POL）
  0x06e91d3865137b35ee30e28d9812948fae29669b014995723c0876ae6f99c4db（清算者 0xf1840144…、WETH 担保、返済 399.93 USDC、+16.93 USDC、ガス 0.29 POL）
再現と、割れていた時間：notes/fb/2026-12-23-0230-fb_liq_morpho_polygon.md。
見る市場は、担保が WBTC・WETH・WPOL・wstETH、借入が USDC・USDC.e・USDT0・WETH・WPOL のものだけ（COLLS・DECIMALS）。
この Morpho には予測市場の持ち分を担保にした市場が多くある。CLAUDE.md の 3 により関わらない（名前で除くのではなく、上の 4 つの担保だけを通す）。
JPYC を借りる市場は、利益が JPYC で残り、換金できるお金の表に無いので見ない。
大きい値下がりの日は、売り場の値段が値段の元より安く、割れたまま何分も残る。返す割合をいくつも並べて試し、利益がいちばん大きい大きさを探す。
静かな日は機会 0 が普通（清算は値下がりの日に固まる）。
借り手は Morpho の API（健全度 1.10 以下）と、Morpho のログの Borrow から取り、持ち高・市場・値段・利率はチェーンで読む。健全度は前の更新からの利息を足して見る。
割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_morpho_polygon"
CHAIN = "polygon"
RELAY = "http://127.0.0.1:8545/paper/polygon"

CHAIN_ID = 137
API = "https://api.morpho.org/graphql"

MORPHO = "0x1bf0c2541f820e775182832f06c0b7fc27a25f67"
USDC = "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359"
USDCE = "0x2791bca1f2de4661ed88a30c99a7a9449aa84174"
USDT = "0xc2132d05d31c914a87c6611c10748aeb04b58e8f"
WETH = "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619"
WPOL = "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"
DECIMALS = {USDC: 6, USDCE: 6, USDT: 6, WETH: 18, WPOL: 18}   # 借入（＝利益を残す通貨）。どれも live/ai_live.py の CASH にある
COLLS = {"0x1bfd67037b42cf73acf2047067bd4f2c47d9bfd6": "WBTC", WETH: "WETH", WPOL: "WPOL", "0x03b54a6e9a984069379fae1a4fc4dbae93b3bccd": "wstETH"}   # 担保はこれだけ（予測市場の持ち分などは通さない）
# 最初に見る借り手（2026-12-23 に借金が約 10 ドル以上あった人。過去の清算と Borrow のログから。API とログで見つけた人はあとから足す）
SEED = {
    "0x1cfe584af3db05c7f39d60e458a87a8b2f6b5d8c6125631984ec489f1d13553b": [   # WBTC → USDC
        "0x01eadacba5af16337cd5df65a7f614af683187c2", "0x0af11de52b8dc8bdafa9e10764d2b08202939a6a", "0x0b6cf43cefbaca14c483752989282a87e784e27a",
        "0x0e6e9800717470ef1c8d68a47bdb9c3b65bac27b", "0x106e299627dab4d8354aa65e6665f8d8412cbbf0", "0x1b212423c834a8af674f480097b3226ba8d84a5e",
        "0x1df73ecc10e40467427d41520138eaf98e878d20", "0x2062d7174b25164e23610c572c7a042486371b9c", "0x2086b91e7d2461be65d0be9ccd993262f5613129",
        "0x2788ea54859eef15fa1bd77c4bb9a408c5c150d1", "0x27e0d938f6323c14f0a4f67d185fecd8caea94e4", "0x295acd9bea6a4df0bc808c2100fcb87899297b00",
        "0x2bcef432133ad377485c508a68171f92467cf8a9", "0x2ead6333ec2164aeca49c7234cf7f238eb04d388", "0x33d52f039be29105ffd741c28d1fca5ad7e8f46e",
        "0x33fffa8f891fc30c0c7a9721a14d1a89e7cee2ac", "0x353785944e45b8cf8c6ef1bd15661a76fa6be9b5", "0x354634859b17402560f9817dd48f0c2359c989b6",
        "0x3632ff2fc03c4d13e2416e1458c529e12aa70607", "0x3b373f828a60ea824ba43c0a0ddfd65e06cbfdc5", "0x3bab6a763c178b2b2b8dbd100c96a1b5d59dd547",
        "0x3e5d03757b27da1e7f94093cfd5cce6eb4bbf07e", "0x42d772f6323134d227d008fbb96423332ac39d8c", "0x44c92aff4a82cc88ade6b9d79458aa02bc56e387",
        "0x44f0534c5f7e829b97a2d5bbf47df15e972ffb74", "0x49107f570c6d817f03efd673d3bb53be262246a9", "0x4a3d6d41b109d760b8fcf5817d8071a9a00f252a",
        "0x4d48e9601209de8f9abf7a0bea1c3abd83a8ee07", "0x61da7178c38b16f7409b37eec1eb99b479e3e142", "0x641a386619ae586bccb0d07ac907e6aa97af00ff",
        "0x6514dc46c0efd01a05a074e53b6ea418cf06f88c", "0x6b60096ab32074bbed5d8b53d5cc6c106e12c044", "0x6cd051e44430ce87df7e51ccd1cecd94a60d6f45",
        "0x6cfd8d9c19676dccc43bf33543fbfb22addd730e", "0x7638413f553c955769ff2ba69f9267e81ab93e38", "0x76384f57c002221fe09fc52c0d6f99ce21f45102",
        "0x7e8393dbedf8b49e338d2e4f708ce4b62121a7a6", "0x80e247b09a55971fe38dec867b2a7ba371e2f1e8", "0x84516cebef06332a1021f2a2826f2ad98f74ccad",
        "0x8520a04b5bf4fce98caae2e1d34d65db33ad4e5a", "0x9c0d740c787d12c06d7abf7b0fb811ea304ad409", "0x9ca841efccc415c234feadc287b9548eaa44bbb5",
        "0x9d4c276a796f4a2fb057774d7fc8a5e12c1b9d53", "0x9f214852231eaad91978a4397f74900e87738bc8", "0xa25aa28d1b189af57dbd5d524f099225daa02f8a",
        "0xa3a3f717252dc15caeb784d4a6c6dcdfffa39741", "0xa509142f08a2fd124541907a88d60b6219a7182b", "0xa8abd8001e37596b6b520c132e794dbacdff9ebc",
        "0xaf1b779bbd3aedd5b4fad54098487f481b34d928", "0xb3b25e74ad47fed433b4056ef3a49045270fbc39", "0xc0a34f024f96d7260a32865bc301b5f2beb6e816",
        "0xc5d698218c0b4ba5240cba04ebc6114f875f90b9", "0xc7b37ff9283636dcb574abfdd7be77250c2d455e", "0xcb7bf9b13fc3047e0480690973f28a15e3e8a95e",
        "0xcc7af44cd00826a727c59ca4bdf1449c9dceeb45", "0xcea47e0280c29c5d27003d6bb1706cb359a9106a", "0xd2c5a9a571e02350665d25550edd9d440658d639",
        "0xd3af63bf3d58f2142e544f72551181ec72ccf10d", "0xd43125ce80944f227d674fdef6d75bb3487cd72c", "0xd85b3b7141e0fcccb001e3e644f3c60d17ca9564",
        "0xda2f7d0c0ebc150c35abf717286bb4b9e367a7a8", "0xe9e9e86bc30b6f829567a2076e08edfe373f4f69", "0xebe1ef7e7564e31c31b7f59fb6ce41b8b34bfa98",
        "0xefc0e4d2e5896fb9d59b2f514cd4535008d25af9", "0xf36da5c1b7569b0a01144d56e1d9713d67f8a8b0", "0xf90276289416c88e24fe3cc3f7ab0b372cad8d25",
        "0xfaf5c93d6a7a0899c53a5cc79cb8a7751e947282", "0xff145a0f7b62d94776b57418f891581db3a7c99e",
    ],
    "0x267f344f5af0d85e95f253a2f250985a9fb9fca34a3342299e20c83b6906fc80": [   # WPOL → USDT0
        "0x21b4c5b761aca74cf7091148cff8257ffa29adc7", "0x6251056ce19cccaddc020724d8d612d591285477",
    ],
    "0x2476bb905e3d94acd7b402b3d70d411eeb6ace82afd3007da69a0d5904dfc998": [   # WBTC → USDT0
        "0xf56ddfaff5af502ca6b7fab109d5cdb92db2dff9",
    ],
}
# 工場 →（getPool の 3 番目の引数の型、値の一覧）。どのプールも uniswapV3SwapCallback で払いを求める
FACTORIES = {"0x1f98431c8ad98523631ae4a59f267346ea31f984": ("uint24", (100, 500, 3000, 10000)),                  # Uniswap v3（証拠のプール 0xeef1a950・0xa4d8c89f）
             "0x917933899c6a5f8e37f31e19f92cdbff7e8ff0e2": ("uint24", (100, 500, 3000, 10000))}                  # SushiSwap v3（同じ形）
MIDS = (WETH, USDCE, USDC, USDT, WPOL)
PRICE_POOL = "0xa4d8c89f0c20efbe54cba9e7e7a7e509056228d9"   # USDC/WETH 0.05%（token0 = USDC）。ETH のドル換算
POL_POOL = "0xb6e57ed85c4c9dbfef2a68711e9d6f36c56e0fcb"     # WPOL/USDC 0.05%（token0 = WPOL）。POL のドル換算（ガス代）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
WATCH_HF, API_EVERY_SEC, API_PAGES = 1.10, 60, 5

DRY_ADDR = "0x00000000000000000000000000000000000fb0e4"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e3"   # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40
E18, E36 = 10 ** 18, 10 ** 36
MIN_NET_USD = 0.05
MIN_DEBT_USD = 10.0            # これより小さい借金は見張らない（塵）
NEAR_HF = 1.02                 # これ未満の借り手が居る間は、1 回の中で 1 秒おきに読み直す（1 ブロック 約 1.5 秒）
NEAR_SEC, NEAR_GAP = 24, 1.0
WAIT_HF, MAX_WAIT, WAKE_DIV = 0.9, 2, 128   # 割れたまま売れない人を、1 回の中で見張り直す（0.9 以下は担保が借金と割引に足りないので待たない）
SIM_GAS, GAS_FALLBACK = 5_000_000, 1_000_000
NEAR_DEBT_USD = 50.0           # 寸前の見張り直しは、借入がドル建てで、この額以上の借り手だけ（wstETH/WETH のような組は値段がほとんど動かない）
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 10_000, 100, 40, 8
SCAN_EVERY_SEC, POOL_TTL = 60, 6 * 3600
BACK_BLOCKS, BACK_CHUNKS = 2_600_000, 3    # 借り手を探しに昔のログも読む（約 45 日、1 回に 3 つずつ）
BACK_WAIT_SEC = 3600           # 昔のログを断られたら、この間は昔の側を読まない（新しい側は続ける）
FULL_EVERY_SEC = 600           # ログで見つけた借り手の全員を読み直す間隔
MC_CHUNK = 200
COARSE = (1, 4, 16, 64, 256, 1024)   # まず全部の道を、借金の 1/これ の大きさで試す
FINE = 3                       # 次に良かった道を、いちばん良い大きさの 1/8〜8 倍まで 2 倍きざみで試す
LAST = ((5, 4), (3, 2), (7, 4), (5, 8), (3, 4), (7, 8))   # 最後に、いちばん良い大きさのこの倍率も試す
ONE = 65_536                    # 割合の単位（1 = 全部）
BATCH, BATCH_GAS = 8, 20_000_000   # 1 回の eth_call で試す数（contracts/Prober.sol。1 つ 220 万ガスまで）
MAX_DIRECT, MAX_MID_LEG, MAX_LAST_LEG, TOP_ROUTES = 4, 2, 1, 3   # 2 段目は残高のいちばん多いプールだけ（試す数を減らして速く終える）
REISSUE_BLOCKS, REISSUE_UP = 30, 1.2   # 同じ持ち高のままなら、30 ブロック（約 45 秒）か利益が 2 割増えるまで依頼を出し直さない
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
S_SLOT0, S_BAL = sel("slot0()"), sel("balanceOf(address)")
S_MANY = sel("many(address,bytes[])")
T_BORROW = "0x" + kec(b"Borrow(bytes32,address,address,address,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
REVERTS = {"0x" + sel(s).hex(): k for s, k in (("SwapShort(uint256,uint256)", "sim_revert_swap"), ("NotEnoughProfit(uint256,uint256)", "sim_negative"),
                                               ("BadRoute()", "sim_revert_swap"), ("Unsold(uint256,uint256)", "sim_revert_swap"), ("TokenCallFailed()", "sim_revert_swap"))}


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
    """見張る借り手 {市場: [借り手]}。API の一覧に、ログの Borrow で見つけた人を足す（API が落ちても見えるように）。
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


def prices(state, now):
    """→ {通貨: ドル}。読めなければ None。"""
    c = state.get("px")
    if not c or now - c["t"] >= 60:
        e, w = multicall([(PRICE_POOL, S_SLOT0), (POL_POOL, S_SLOT0)])
        eth = 1e12 / (word(e) / 2 ** 96) ** 2 if e and word(e) else 0.0
        pol = (word(w) / 2 ** 96) ** 2 * 1e12 if w else 0.0
        if not (100 < eth < 100_000 and 0.005 < pol < 50):
            return None
        c = state["px"] = {"t": now, "eth": eth, "pol": pol}
    return {USDC: 1.0, USDCE: 1.0, USDT: 1.0, WETH: c["eth"], WPOL: c["pol"]}


def usd(token, amount, px):
    return amount / 10 ** DECIMALS[token] * px[token]


def read(state, ps, every=True):
    """見張りの借り手を読む。→ (ブロックの時刻, [{key, market, user, debt, limit, hf, …}])"""
    users = known(state, every)
    ms = [m for m in users if m in ps and ps[m][0] in DECIMALS and ps[m][1] in COLLS]
    pairs = [(m, x) for m in ms for x in users[m]]
    r = multicall([(MULTICALL3, S_TS)] + [(MORPHO, S_MKT + bytes.fromhex(m[2:])) for m in ms] + [(ps[m][2], S_PRICE) for m in ms]
                  + [(MORPHO, S_POS + bytes.fromhex(m[2:]) + pad(x)) for m, x in pairs])
    ts, n = word(r[0]) if r[0] else int(time.time()), len(ms)
    mk = {m: decode(["uint256"] * 6, b[:192]) for m, b in zip(ms, r[1:1 + n]) if b and len(b) >= 192}
    ora = {m: word(b) for m, b in zip(ms, r[1 + n:1 + 2 * n]) if b}
    live = [m for m in mk if mk[m][2] and ps[m][3] != ZERO]
    rate = {m: word(b) for m, b in zip(live, multicall([(ps[m][3], S_RATE + encode([MP, MK], [tuple(ps[m]), tuple(mk[m])])) for m in live]) if live else []) if b}
    out, lost = [], set()
    for (m, x), b in zip(pairs, r[1 + 2 * n:]):
        if not b or len(b) < 96 or m not in mk or not ora.get(m):
            lost.add((m, x))
            continue
        shares, coll = word(b, 1), word(b, 2)
        if not shares or not coll:
            continue
        p = {"key": x + m, "market": m, "user": x, "mp": ps[m], "shares": shares, "coll": coll, "tba": mk[m][2], "tbs": mk[m][3], "last": mk[m][4],
             "rate": rate.get(m, 0), "limit": limit_of(coll, ora[m], ps[m][4])}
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
    """担保 → 借入の通貨の道。2 つの工場が返すプールだけ、受け取る側の残高が多い順。直の道と、MIDS を挟む道。"""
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
        rs += [[[p, 0, m], [x, 0, loan]] for p in best[(coll, m)][:MAX_MID_LEG] for x in best[(m, loan)][:MAX_LAST_LEG]]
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


def wake(state, res, p, now):
    """売れなかった人を、いちばん使われる道（直と、WETH・USDC.e を挟む道）で小さく 1 回の eth_call で試す。どれかで利益が出れば True。
    利益がガス代に届かなかった人は、小さい利益では起こさない。前に選んだ形の 1〜8 倍と、ほかの道の同じ大きさのどれかが、要る額に届いたら True（12-27）。"""
    try:
        rs = routes(state, now, p["mp"][1], p["mp"][0])[:BATCH]
        red = state.get("red", {}).get(p["key"])
        if red:
            s, sh, way, need = red
            asks = [(min(s * k, p["coll"]), min(sh * k, p["shares"]), way) for k in (1, 2, 4, 8)] + [(s, sh, x) for x in rs if x != way]
            return any(v and v >= need for v in probe(p, asks[:BATCH], {}))
        return any(v for v in probe(p, [(*sizes_of(p, ONE // WAKE_DIV)[0], x) for x in rs], {}))
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "wake:" + str(e)[:110])
        return False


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


def evaluate(state, res, p, head, now, px):
    loan, coll = p["mp"][0], p["mp"][1]
    row = {"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 6), "debt_usd": round(usd(loan, p["debt"], px), 2), "by_interest": int(p["raw_debt"] <= p["limit"])}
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
    gp = int(rpc("eth_gasPrice", []), 16)
    if not gp:                                                   # ガス単価が分からないのに費用 0 の黒字にしない（12-27）
        return fail(res, "price_unreliable")
    cost = gas * gp / E18 * px[WPOL]
    net = usd(loan, profit, px) - cost
    row.update({"result": "sim_ok", "profit": profit, "in": loan[:8], "sells": COLLS[coll], "route": [h[0][:10] for h in r], "gas": gas, "gas_usd": round(cost, 5), "net_usd": round(net, 5), "part": round(part, 5)})
    if net < MIN_NET_USD:                                        # 次からは、同じ形で要る額（ガス代 + 最低の純益）に届いたときに起こす（12-27）
        state.setdefault("red", {})[p["key"]] = [seized, shares, r, int((cost + MIN_NET_USD) / usd(loan, 10 ** DECIMALS[loan], px) * 10 ** DECIMALS[loan])]
        return fail(res, "sim_negative" if net <= 0 else "dust_skipped")
    res["sim_positive_now"] += 1
    row["sent_like"] = ask(state, p, profit, head)
    units = int(cost / usd(loan, 10 ** DECIMALS[loan], px) * 10 ** DECIMALS[loan])
    if row["sent_like"]:
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Polygon の Morpho の清算 {p['user'][:10]} 純益 {net:.3f} ドル",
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
        if back and (to - frm < 1000 or any(w in str(e).lower() for w in ("histor", "archive", "recent blocks"))):   # 狭くしても断られるのは、昔のログを持たない提供元。新しい側の幅は変えずに、しばらく休む
            fail(res, "back_logs_denied", "back:" + str(e)[:110])
            if not (isinstance(e, requests.RequestException) or any(w in str(e).lower() for w in ("no capacity", "rate limit", "timed out"))):   # 通信の失敗・中継の混雑なら休まず、次の回に続ける（12-27）
                state["back_wait"] = time.time() + BACK_WAIT_SEC
            return None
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
        if to < state["floor"] or time.time() < state.get("back_wait", 0) or fetch(state, frm, to, res, True) is None:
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
    px = prices(state, now)
    if not px:
        return fail(res, "price_unreliable")
    looks, stuck = 0, list(state.get("stuck") or [])            # 試して利益が出なかった人（古く試した順）
    while True:
        every = now - state.get("full_t", 0) >= FULL_EVERY_SEC and not looks
        ts, rows = read(state, ps, every)
        if every:
            state["full_t"] = now
        looks += 1
        rows = [p for p in rows if usd(p["mp"][0], p["debt"], px) >= MIN_DEBT_USD]
        bad = sorted((p for p in rows if p["debt"] > p["limit"]), key=lambda p: -usd(p["mp"][0], p["debt"], px))
        near = min((p["hf"] for p in rows if p["mp"][0] != WETH and p["debt"] <= p["limit"] and usd(p["mp"][0], p["debt"], px) >= NEAR_DEBT_USD), default=9.0)
        # 割れる寸前の人が居る間は、次の回を待たずに読み直す
        # 前の回に売れなかった人（割れたまま、売り場の値段が安い）は、小さく 1 回だけ試して、利益が出るようになったらすぐ全部を試す
        waiting = [p for p in bad if p["key"] in stuck and p["hf"] > WAIT_HF and usd(p["mp"][0], p["debt"], px) >= NEAR_DEBT_USD][:MAX_WAIT]
        if any(p["key"] not in stuck for p in bad) or (near >= NEAR_HF and not waiting) or time.time() - now > NEAR_SEC:
            break
        woke = {p["key"] for p in waiting if wake(state, res, p, now)}
        if woke:
            stuck = [k for k in stuck if k not in woke]
            res["woke"] = len(woke)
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
            evaluate(state, res, p, head, now, px)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:110])
        row = (res["candidates"] or [{}])[-1]
        if row.get("result") and "sent_like" not in row:         # 通信の失敗は、試したことにしない
            state["stuck"].append(p["key"])
    state["red"] = {k: v for k, v in state.get("red", {}).items() if k in state["stuck"]}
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
    res.update({"watching": len(rows), "liquidatable": len(bad), "looks": looks, "eth_usd": round(px[WETH], 4), "pol_usd": round(px[WPOL], 6), "race_cum": state.get("race_cum"),
                "last_takes": (state.get("takes") or [])[-5:], "episodes": dict(list(eps.items())[-5:]), "n_known": sum(len(x) for x in known(state).values()),
                "nearest": [{"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 5), "debt_usd": round(usd(p["mp"][0], p["debt"], px), 2),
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
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061007a575f3560e01c8063b8dde51b11610058578063b8dde51b146100d5578063cf7ea196146100f6578063d8fbc83314610109578063fa461e331461007e575f80fd5b806323a69e751461007e5780637a4e4ecf146100935780638da5cb5b146100a6575b5f80fd5b61009161008c366004611032565b61011c565b005b6100916100a1366004611098565b61019c565b5f546100b8906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100e86100e33660046110c2565b6101e1565b6040519081526020016100cc565b610091610104366004611179565b610592565b6001546100b8906001600160a01b031681565b6003546001600160a01b03163314158061013f57506003546001600160a01b0316155b8061014d5750600254600114155b1561016b57604051630d84beff60e31b815260040160405180910390fd5b5f808513610179578361017b565b845b600454909150610195906001600160a01b03163383610762565b5050505050565b5f546001600160a01b031633146101c6576040516330cd747160e01b815260040160405180910390fd5b5f546101dd9083906001600160a01b031683610762565b5050565b5f80546001600160a01b0316331461020c576040516330cd747160e01b815260040160405180910390fd5b6002541561022d57604051633ef3337560e01b815260040160405180910390fd5b600383111561024f5760405163c4c321d160e01b815260040160405180910390fd5b82156102af5761026260208901896111c1565b6001600160a01b031684846102786001826111f7565b81811061028757610287611210565b905060600201604001602081019061029f91906111c1565b6001600160a01b031614156102e1565b6102bc60208901896111c1565b6001600160a01b03166102d560408a0160208b016111c1565b6001600160a01b031614155b156102ff5760405163c4c321d160e01b815260040160405180910390fd5b60016002555f61031260208a018a6111c1565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610356573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061037a9190611224565b6001549091506001600160a01b031663d8eabcb88a8a8a8a6103a260408501602086016111c1565b8b8b6040516020016103b693929190611250565b6040516020818303038152906040526040518663ffffffff1660e01b81526004016103e5959493929190611321565b60408051808303815f875af1158015610400573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061042491906113c4565b505f905061043560208b018b6111c1565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610479573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061049d9190611224565b90508181116104ac575f6104b6565b6104b682826111f7565b9250838310156104e85760405163c7cdcdad60e01b815260048101849052602481018590526044015b60405180910390fd5b5f60025580156105135761051361050260208c018c6111c1565b5f546001600160a01b031683610762565b6001600160a01b0389167fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b361054b60208d018d6111c1565b61055b60408e0160208f016111c1565b604080516001600160a01b039384168152929091166020830152810186905260600160405180910390a25050979650505050505050565b6001546001600160a01b0316331415806105af5750600254600114155b156105cd57604051630d84beff60e31b815260040160405180910390fd5b5f806105db83850185611454565b6040516370a0823160e01b815230600482015291935091505f906001600160a01b038416906370a0823190602401602060405180830381865afa158015610624573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106489190611224565b9050825f5b83518110156106aa5761067a84828151811061066b5761066b611210565b60200260200101518685610847565b925083818151811061068e5761068e611210565b602090810291909101015160400151945084915060010161064d565b506040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156106ef573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107139190611224565b9050878110156107405760405163ba0e3cc360e01b815260048101829052602481018990526044016104df565b6001546107589083906001600160a01b03168a610e3a565b5050505050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916107bd919061154f565b5f604051808303815f865af19150503d805f81146107f6576040519150601f19603f3d011682016040523d82523d5f602084013e6107fb565b606091505b50915091508115806108295750805115801590610829575080806020019051810190610827919061156a565b155b1561019557604051631fa04fcd60e11b815260040160405180910390fd5b5f81158061086a5750826001600160a01b031684604001516001600160a01b0316145b156108885760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156108d0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108f49190611224565b6040516370a0823160e01b81523060048201529091505f9084906001600160a01b038716906370a0823190602401602060405180830381865afa15801561093d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109619190611224565b61096b91906111f7565b90505f86604001516001600160a01b0316866001600160a01b0316109050866020015160ff165f03610aa7578651600380546001600160a01b039283166001600160a01b0319918216811790925560048054938a16939091169290921790915563128acb08308388816109f25773fffd8963efd1fc6a506488495d951d5263988d256109f9565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610a60573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a8491906113c4565b5050600380546001600160a01b0319908116909155600480549091169055610d21565b866020015160ff16600103610b305786516040516378a051ad60e11b8152600481018790526001600160a01b0388811660248301529091169063f140a35a906044015b602060405180830381865afa158015610b05573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b299190611224565b9350610c89565b866020015160ff16600203610b77578651604051630ea099c160e01b8152600481018790526001600160a01b03888116602483015290911690630ea099c190604401610aea565b866020015160ff16600303610c70575f80885f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610bc7573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610beb919061159f565b50915091505f8084610c1057826001600160701b0316846001600160701b0316610c25565b836001600160701b0316836001600160701b03165b90925090505f610c378a6103e56115eb565b905080610c46846103e86115eb565b610c509190611602565b610c5a83836115eb565b610c649190611615565b98505050505050610c89565b60405163c4c321d160e01b815260040160405180910390fd5b610c9786885f015187610762565b5f8082610ca557855f610ca8565b5f865b8a5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610d08575f80fd5b505af1158015610d1a573d5f803e3d5ffd5b5050505050505b60408088015190516370a0823160e01b815230600482015284916001600160a01b0316906370a0823190602401602060405180830381865afa158015610d69573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d8d9190611224565b610d9791906111f7565b6040516370a0823160e01b81523060048201529094505f906001600160a01b038816906370a0823190602401602060405180830381865afa158015610dde573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e029190611224565b905082811115610e2f576040516334addc6760e01b815260048101829052602481018490526044016104df565b505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610e939161154f565b5f604051808303815f865af19150503d805f8114610ecc576040519150601f19603f3d011682016040523d82523d5f602084013e610ed1565b606091505b5091509150811580610eff5750805115801590610eff575080806020019051810190610efd919061156a565b155b15610f1d57604051631fa04fcd60e11b815260040160405180910390fd5b825f03610f2b575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610f82919061154f565b5f604051808303815f865af19150503d805f8114610fbb576040519150601f19603f3d011682016040523d82523d5f602084013e610fc0565b606091505b5090925090508115806108295750805115801590610829575080806020019051810190610827919061156a565b5f8083601f840112610ffd575f80fd5b50813567ffffffffffffffff811115611014575f80fd5b60208301915083602082850101111561102b575f80fd5b9250929050565b5f805f8060608587031215611045575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611069575f80fd5b61107587828801610fed565b95989497509550505050565b6001600160a01b0381168114611095575f80fd5b50565b5f80604083850312156110a9575f80fd5b82356110b481611081565b946020939093013593505050565b5f805f805f805f8789036101408112156110da575f80fd5b60a08112156110e7575f80fd5b5087965060a08801356110f981611081565b955060c0880135945060e0880135935061010088013567ffffffffffffffff80821115611124575f80fd5b818a0191508a601f830112611137575f80fd5b813581811115611145575f80fd5b8b6020606083028501011115611159575f80fd5b602083019550809450505050610120880135905092959891949750929550565b5f805f6040848603121561118b575f80fd5b83359250602084013567ffffffffffffffff8111156111a8575f80fd5b6111b486828701610fed565b9497909650939450505050565b5f602082840312156111d1575f80fd5b81356111dc81611081565b9392505050565b634e487b7160e01b5f52601160045260245ffd5b8181038181111561120a5761120a6111e3565b92915050565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611234575f80fd5b5051919050565b803560ff8116811461124b575f80fd5b919050565b6001600160a01b038481168252604060208084018290528382018590525f9260609182860188865b898110156112c457813561128b81611081565b8516835260ff61129c83860161123b565b1684840152868201356112ae81611081565b8516838801529185019190850190600101611278565b50909a9950505050505050505050565b5f5b838110156112ee5781810151838201526020016112d6565b50505f910152565b5f815180845261130d8160208601602086016112d4565b601f01601f19169290920160200192915050565b5f610120873561133081611081565b6001600160a01b03908116845260208901359061134c82611081565b908116602085015260408901359061136382611081565b908116604085015260608901359061137a82611081565b166060840152608088810135908401526001600160a01b03871660a08401528560c08401528460e0840152806101008401526113b8818401856112f6565b98975050505050505050565b5f80604083850312156113d5575f80fd5b505080516020909101519092909150565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff8111828210171561141d5761141d6113e6565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561144c5761144c6113e6565b604052919050565b5f806040808486031215611466575f80fd5b833561147181611081565b925060208481013567ffffffffffffffff8082111561148e575f80fd5b818701915087601f8301126114a1575f80fd5b8135818111156114b3576114b36113e6565b6114c1848260051b01611423565b8181528481019250606091820284018501918a8311156114df575f80fd5b938501935b8285101561153e5780858c0312156114fa575f80fd5b6115026113fa565b853561150d81611081565b815261151a86880161123b565b878201528786013561152b81611081565b81890152845293840193928501926114e4565b508096505050505050509250929050565b5f82516115608184602087016112d4565b9190910192915050565b5f6020828403121561157a575f80fd5b815180151581146111dc575f80fd5b80516001600160701b038116811461124b575f80fd5b5f805f606084860312156115b1575f80fd5b6115ba84611589565b92506115c860208501611589565b9150604084015163ffffffff811681146115e0575f80fd5b809150509250925092565b808202811582820484141761120a5761120a6111e3565b8082018082111561120a5761120a6111e3565b5f8261162f57634e487b7160e01b5f52601260045260245ffd5b50049056fea264697066735822122055cb22947acb3b3e23074a9b51b86c4105c16996df5c3b48d374d91d30dfbec564736f6c63430008180033"

# contracts/Prober.sol の実行後のコード（同じ条件でコンパイル）
PROBER = "0x608060405234801561000f575f80fd5b5060043610610034575f3560e01c80632621b175146100385780634472f21d14610062575b5f80fd5b61004b6100463660046102fc565b610077565b6040516100599291906103b5565b60405180910390f35b6100756100703660046103e2565b61021d565b005b6060808267ffffffffffffffff8111156100935761009361044b565b6040519080825280602002602001820160405280156100bc578160200160208202803683370190505b5091508267ffffffffffffffff8111156100d8576100d861044b565b604051908082528060200260200182016040528015610101578160200160208202803683370190505b5090505f5b838110156102145730634472f21d878787858181106101275761012761045f565b90506020028101906101399190610473565b6040518463ffffffff1660e01b8152600401610157939291906104bd565b5f604051808303815f87803b15801561016e575f80fd5b505af192505050801561017f575060015b61020c573d8080156101ac576040519150601f19603f3d011682016040523d82523d5f602084013e6101b1565b606091505b50805160400361020a57808060200190518101906101cf91906104fc565b8584815181106101e1576101e161045f565b602002602001018585815181106101fa576101fa61045f565b6020908102919091010191909152525b505b600101610106565b50935093915050565b33301461025e5760405162461bcd60e51b81526004016102559060208082526004908201526339b2b63360e11b604082015260600190565b60405180910390fd5b5f80846001600160a01b0316622191c0858560405161027e92919061051e565b5f604051808303815f8787f1925050503d805f81146102b8576040519150601f19603f3d011682016040523d82523d5f602084013e6102bd565b606091505b5091509150815f525f6020526003815111156102dc5760208101516020525b60405ffd5b80356001600160a01b03811681146102f7575f80fd5b919050565b5f805f6040848603121561030e575f80fd5b610317846102e1565b9250602084013567ffffffffffffffff80821115610333575f80fd5b818601915086601f830112610346575f80fd5b813581811115610354575f80fd5b8760208260051b8501011115610368575f80fd5b6020830194508093505050509250925092565b5f815180845260208085019450602084015f5b838110156103aa5781518752958201959082019060010161038e565b509495945050505050565b604081525f6103c7604083018561037b565b82810360208401526103d9818561037b565b95945050505050565b5f805f604084860312156103f4575f80fd5b6103fd846102e1565b9250602084013567ffffffffffffffff80821115610419575f80fd5b818601915086601f83011261042c575f80fd5b81358181111561043a575f80fd5b876020828501011115610368575f80fd5b634e487b7160e01b5f52604160045260245ffd5b634e487b7160e01b5f52603260045260245ffd5b5f808335601e19843603018112610488575f80fd5b83018035915067ffffffffffffffff8211156104a2575f80fd5b6020019150368190038213156104b6575f80fd5b9250929050565b6001600160a01b03841681526040602082018190528101829052818360608301375f818301606090810191909152601f909201601f1916010192915050565b5f806040838503121561050d575f80fd5b505080516020909101519092909150565b818382375f910190815291905056fea2646970667358221220e1a5d2605cf2802f96554eb05cabd70f2bd6bf54d178c75bb355e1ca438090ca64736f6c63430008180033"

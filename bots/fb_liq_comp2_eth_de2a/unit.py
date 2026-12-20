"""fb_liq_comp2_eth_de2a：Ethereum の Compound v2 型の貸し出し（cToken 0xde2af899…b4a4 の市場とその Comptroller）の、
誰も取らずに残っている小さな清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：Fable（2026-12-18 03:30 JST、定期の bot 作り）。実資金なし・送信なし・鍵なし。
まねた相手：Ethereum の契約 0x8b81de2db756a980fbdc36ea1658c33cb73dd46b（関数 0x024181a6、送信者 0xfe836081738af7cc0b7c7e5edc5127a3f62602e1）。
  Morpho Blue のフラッシュローン → cToken 0xde2af899040536884e062d3a334f2dd36f34b4a4 の liquidateBorrow（借入も担保も同じ資産
  0x0bc529c00c6401aef6d220be8c6ea1667f6ad93e。担保の市場も同じ cToken）→ 換金の記録なし（同じ資産なので売らずに返せる）→ 返す。
  清算できる状態になってから 300 秒より後（速さ勝負ではない）。この市場の 24 時間の清算者はこの 1 人だけ。
  証拠の取引（wiki status/markets.json の comp2_ethereum_0xde2af8、12-18 03:15 JST の版。数字はサーバーの u_liq_missed）：
    0x930db483ee477bf94912e6eacb24c24a728d9cd6d05ea2b269232fd0d600d3f2（ブロック 26645488、借入の資産を 0.003433562463258648 返済、
      借り手 0x3f7c10cbbb1ea1046a80b738b9eaf3217410c7f6、手元に残った分：借入の資産 0.000165186 と WETH 0.000172864、ガス後 +0.2652 ドル）
  u_earner_verify の plausible_evented には入っていない。証拠は 1 件だけ。私（Fable）はこの作業場からチェーンを読めていない（受領書は未確認）。
やること（1 回 = 60 秒ごと）：
  1. 証拠の市場 0xde2af899… の comptroller() から Comptroller を引き、getAllMarkets() で市場を読む（アドレスを記憶から書かない）。
  2. Borrow・LiquidateBorrow のログで借り手を集める（新しい側へ進む＋古い側へ少しずつさかのぼる）。
  3. getAccountLiquidity で shortfall > 0 の借り手を見つけ、借入が最大の市場・担保が最大の市場を選ぶ（同じ市場でもよい＝相手の形）。
  4. CForkLiquidator（live/Contract.sol、未デプロイ。fb_liq_moonwell_base の契約と 1 字も違わない写し）の実行後バイトコードを state override で
     仮のアドレスに置き、liquidate(...) を eth_call する。＝ 借りる → liquidateBorrow → redeem →（別の資産ならプール直で換金）→ 返す、の全部を 1 回で試算。
     戻り値（借入の資産で数えた利益）を市場のオラクル価格でドルにし、ガス代（見積もり × gasPrice）を引く。
     オラクルの目盛り（ドル建てか ETH 建てか）は USDC の市場の価格から毎回決める（unit_src に出る）。
  5. ガス後プラスなら sim_positive_step に数える（同じ借り手の同じ機会は 1 回だけ）。失敗は理由コード（fail_kind）で返す。
  6. 他人の清算（LiquidateBorrow）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。
片側だけの見積もりは est_net_usd に入れない（入れるのは 4 の試算がガス後プラスだったものだけ）。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して試算するだけ。
自己完結（他の bot を import しない）。コードは fb_liq_comp2_base_fd68 を写し、Ethereum に合わせて変えた（notes/fb/2026-12-18-0330-fb_liq_comp2_eth_de2a.md）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60    # 相手は 300 秒より後に拾っている。60 秒おきで足りる（遅ければ lost_race に出る）
ENABLED = True
NAME = "fb_liq_comp2_eth_de2a"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

# まねた相手（契約と送信者）。LiquidateBorrow の liquidator に出るのは契約の方。
EARNER_CONTRACT = "0x8b81de2db756a980fbdc36ea1658c33cb73dd46b"
EARNER = "0xfe836081738af7cc0b7c7e5edc5127a3f62602e1"
EVIDENCE_TX = "0x930db483ee477bf94912e6eacb24c24a728d9cd6d05ea2b269232fd0d600d3f2"
# 証拠の市場（wiki status/markets.json の comp2_ethereum_0xde2af8 の addr・c_coll。借入も担保もこの cToken）。
# Comptroller のアドレスは書かず、comptroller() から毎回引く（引けない・一致しない → fail_kind の market_config_bad で止まる）。
# プロトコルの名前は未確認（このクラウドの作業場からはチェーンを読めなかった）。
EVIDENCE_TARGETS = ("0xde2af899040536884e062d3a334f2dd36f34b4a4",)
EVIDENCE_UNDERLYING = "0x0bc529c00c6401aef6d220be8c6ea1667f6ad93e"   # 表の coll・debt（相手が返して受け取った資産）

MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"      # Morpho Blue（Ethereum。表の flash の lender）。flashLoan は手数料なし（src 0）
AAVE_POOL = "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2"   # Aave v3（Ethereum）の Pool。flashLoanSimple（src 1。bots/fb_liq_aave2_eth と同じ）
WETH = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
USDC = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
# プールを探す工場（bots/fb_liq_aave2_eth と同じ。種類：0=集中流動性（uniswapV3SwapCallback）、3=Uniswap v2 型・手数料 0.3%）
UNI_V3_FACTORY = "0x1F98431c8aD98523631AE4a59f267346ea31F984"
UNI_V3_FEES = (100, 500, 3000, 10000)
UNI_V2_FACTORIES = ("0x5C69bEe701ef814a2B6a3EDF4B1652C8cc6d9C6f",)
ETH_USD_FEE = 500         # ETH のドル価格を読む WETH/USDC の集中流動性のプール（工場から引く）

DRY_ADDR = "0x00000000000000000000000000000000000fb1a5"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（鍵は無い。eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

MARKETS_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
LOG_CHUNK = 2000
FWD_CHUNKS = 5            # 新しい側：1 回に最大 1 万ブロック
BACK_CHUNKS = 4           # 古い側：1 回に 8,000 ブロックずつさかのぼる
BACK_MAX = 650_000        # さかのぼる上限（約 90 日。古い貸し出しは借り手が古い）
FWD_START = 3000          # 初回は 3,000 ブロック前から
SCAN_BUDGET_SEC = 60      # ログ読みに使う時間の上限（市場が多い Comptroller で試算の時間を食わないように）
MAX_BORROWERS = 4000
MC_CHUNK = 150
MAX_CANDIDATES = 6        # 1 回に試算する借り手の数
MAX_ROUTES = 8
SIZES = ((1, 1), (1, 2), (1, 5), (1, 10))   # 返済額：上限の全部・半分・2 割・1 割
MIN_REPAY_USD = 2.0       # Ethereum のガス（数十万ガス）に届かない塵は試算しない。相手の証拠は返済 0.0034 枚で +0.27 ドル
STEP_BUDGET_SEC = 150
SKIP_DUST_SEC = 6 * 3600  # 塵・価格なしの借り手を次に見るまで
SKIP_FAIL_SEC = 1800      # 試算が全部リバート・ガス後マイナスだった借り手を次に見るまで
GAS_FALLBACK = 700_000    # eth_estimateGas が使えないときの見積もり

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_BORROW = "0x" + kec(b"Borrow(address,uint256,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"LiquidateBorrow(address,address,uint256,address,uint256)").hex()
HOP = "(address,uint8,address)[]"
S_LIQUIDATE = sel("liquidate(uint8,address,address,address,uint256," + HOP + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_ALL = sel("getAllMarkets()")
S_CF = sel("closeFactorMantissa()")
S_INC = sel("liquidationIncentiveMantissa()")
S_ORACLE = sel("oracle()")
S_LIQUIDITY = sel("getAccountLiquidity(address)")
S_ASSETS = sel("getAssetsIn(address)")
S_SNAP = sel("getAccountSnapshot(address)")
S_UNDERLYING = sel("underlying()")
S_COMPTROLLER = sel("comptroller()")
S_PRICE = sel("getUnderlyingPrice(address)")
S_SLOT0 = sel("slot0()")
S_BALANCE = sel("balanceOf(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_PAIR = sel("getPair(address,address)")
# 契約のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("LiquidateFailed(uint256)").hex(): ("sim_revert_protocol", "LiquidateFailed"),
    "0x" + sel("RedeemFailed(uint256)").hex(): ("sim_revert_protocol", "RedeemFailed"),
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
        time.sleep(0.2)          # 12-20：中継の接続切れは 1 回だけ新しい接続でやり直す（fb_liq_aave2_poly_3f4a と同じ）
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(to, data, frm=None, override=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + ([override] if override else []))[2:])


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


def rpc_kind(e):
    """RPC の失敗 → 理由コード。"""
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m):
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def dry_override():
    """未デプロイの契約を仮のアドレスに置く state override（owner・morpho・aavePool・wnative は slot 0〜3）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(MORPHO),
                                                      slot(2): word(AAVE_POOL), slot(3): word(WETH)}}}



def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）。12-18 P69（オーナー指示「P69 を直す」）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。
    試算の利益は超えない。前は半分だけで、通っても半分がガス代より少なければガス後マイナスになりえた。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))

def liq_data(src, m_debt, m_coll, borrower, repay, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut), ...]（担保の資産 → 借入の資産）。"""
    return S_LIQUIDATE + encode(["uint8", "address", "address", "address", "uint256", HOP, "uint256"],
                                [src, m_debt, m_coll, borrower, repay, [tuple(h) for h in route], min_profit])


def usd(amount, price):
    """Compound 型のオラクル価格（1e36 / 10^小数桁 の目盛り）でドルにする。"""
    return amount * price / 1e36


def net_usd(profit, debt_price, gas, gas_price_wei, eth_usd, scale=1.0):
    """(利益のドル, ガス代のドル, 純益)。scale はオラクルの目盛り 1 つ分のドル（ドル建てなら 1）。Ethereum なので L1 に載せる分は無い。"""
    p = usd(profit, debt_price) * scale
    cost = gas * gas_price_wei / 1e18 * eth_usd
    return p, cost, p - cost


def eth_from_sqrt(sqrt_price_x96, usdc_is_token0):
    """WETH/USDC の集中流動性のプールの sqrtPriceX96 → ETH のドル価格（USDC 6 桁・WETH 18 桁）。"""
    if sqrt_price_x96 <= 0:
        return 0.0
    ratio = (sqrt_price_x96 / 2 ** 96) ** 2          # token1 ÷ token0（最小単位どうし）
    return 1e12 / ratio if usdc_is_token0 else ratio * 1e12


def quote_scale(markets, prices, eth_usd):
    """オラクルの目盛り 1 つ分が何ドルか → (scale, 出どころ)。
    USDC の市場があれば、その価格（1 USDC の値）の逆数。無ければ WETH の市場の価格が 1 前後なら ETH 建て。どちらも無ければドル建てとみなす。"""
    for m, under in markets.items():
        if under == USDC.lower() and prices.get(m, 0) > 0:
            v = prices[m] / 1e30                      # 1 USDC の値（オラクルの目盛り）
            return (1.0, "usdc_market_usd") if 0.9 < v < 1.1 else (1.0 / v, "usdc_market")
    for m, under in markets.items():
        if under == WETH.lower() and prices.get(m, 0) > 0:
            v = prices[m] / 1e18
            if 0.9 < v < 1.1 and eth_usd > 0:
                return eth_usd, "weth_is_one"
    return 1.0, "default"


def pick_pair(positions, close_factor, incentive, scale=1.0):
    """借り手の建玉から（借入の市場, 担保の市場, 返済の上限）を選ぶ。
    positions：[{"m": cToken, "bal": cToken 残高, "borrow": 借入, "rate": exchangeRate, "price": オラクル価格}]
    借入はドルで最大の市場、担保はドルで最大の市場（同じ市場でもよい。相手の証拠は借入も担保も同じ cToken）。scale はオラクルの目盛り 1 つ分のドル。返済は closeFactor まで、かつ取れる担保（ボーナス込み）が担保の 98% を超えない額。"""
    debts = [p for p in positions if p["borrow"] > 0 and p["price"] > 0]
    colls = [p for p in positions if p["bal"] > 0 and p["price"] > 0]
    if not debts or not colls:
        return None
    d = max(debts, key=lambda p: usd(p["borrow"], p["price"]))
    c = max(colls, key=lambda p: usd(p["bal"] * p["rate"] // 10 ** 18, p["price"]))
    coll_usd = usd(c["bal"] * c["rate"] // 10 ** 18, c["price"])
    repay = d["borrow"] * close_factor // 10 ** 18
    cap_usd = coll_usd * 0.98 * 1e18 / max(incentive, 10 ** 18)
    if usd(repay, d["price"]) > cap_usd:
        repay = int(cap_usd * 1e36 / d["price"])
    repay = repay * 999 // 1000
    return {"m_debt": d["m"], "m_coll": c["m"], "repay": repay, "repay_usd": round(usd(repay, d["price"]) * scale, 6),
            "coll_usd": round(coll_usd * scale, 6), "debt_price": d["price"]}


# ---------- プール探し（fb_liq_comp2_base_fd68 から写し、工場を Ethereum の 2 つにした） ----------

def pool_queries(a, b):
    out = []
    ab = encode(["address", "address"], [a, b])
    for f in UNI_V3_FEES:
        out.append((UNI_V3_FACTORY, S_V3POOL + ab + encode(["uint24"], [f]), 0))
    for fac in UNI_V2_FACTORIES:
        out.append((fac, S_PAIR + ab, 3))
    return out


def direct_pools(a, b):
    qs = pool_queries(a, b)
    res = multicall([(f, d) for f, d, _ in qs])
    seen, out = set(), []
    for (_, _, kind), (ok, ret) in zip(qs, res):
        if not ok or len(ret) < 32:
            continue
        p = word_addr(ret[:32])
        if p == ZERO or p in seen:
            continue
        seen.add(p)
        out.append((p, kind))
    return out


def find_routes(coll, debt):
    """担保の資産 → 借入の資産のルート候補。同じ資産なら空（売らずに返す＝相手の形）。別なら直のプール、そのあと WETH・USDC 経由の 2 段。"""
    if coll.lower() == debt.lower():
        return [[]]
    routes = [[[p, k, debt]] for p, k in direct_pools(coll, debt)]
    for mid in (WETH, USDC):
        if mid.lower() in (coll.lower(), debt.lower()):
            continue
        first = direct_pools(coll, mid)
        second = direct_pools(mid, debt) if first else []
        for p1, k1 in first[:3]:
            for p2, k2 in second[:2]:
                routes.append([[p1, k1, mid], [p2, k2, debt]])
    return routes[:MAX_ROUTES]


def routes_for(state, coll, debt, now):
    key = coll.lower() + "|" + debt.lower()
    c = state.setdefault("routes", {}).get(key)
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    r = find_routes(coll, debt)
    state["routes"][key] = {"t": now, "r": r}
    return r


# ---------- 市場・借り手 ----------

def load_markets(state, now):
    """相手が清算した cToken の comptroller() → その市場を読む。comptroller() が一致し underlying() を持つ cToken だけ使う。"""
    if state.get("markets") and now - state.get("markets_t", 0) < MARKETS_TTL:
        return
    try:
        raw_c = call(EVIDENCE_TARGETS[0], S_COMPTROLLER)
    except RpcError as e:
        if not (e.data or "revert" in str(e).lower()):
            raise
        raise ValueError("market_config_bad") from None
    comptroller = word_addr(raw_c[:32]) if len(raw_c) >= 32 else ZERO
    if comptroller == ZERO:
        raise ValueError("market_config_bad")
    try:
        ms = [m.lower() for m in decode(["address[]"], call(comptroller, S_ALL))[0]]
    except RpcError as e:
        if not (e.data or "revert" in str(e).lower()):
            raise
        raise ValueError("market_config_bad") from None
    except Exception:  # noqa: BLE001
        raise ValueError("market_config_bad") from None
    res = multicall([(m, S_COMPTROLLER) for m in ms] + [(m, S_UNDERLYING) for m in ms]
                    + [(comptroller, S_CF), (comptroller, S_INC), (comptroller, S_ORACLE)])
    n = len(ms)
    markets, skipped = {}, 0
    for i, m in enumerate(ms):
        okc, rc = res[i]
        oku, ru = res[n + i]
        if not (okc and len(rc) >= 32 and word_addr(rc[:32]) == comptroller and oku and len(ru) >= 32):
            skipped += 1
            continue
        markets[m] = word_addr(ru[:32])
    tail = res[2 * n:]
    # 証拠の市場（相手が返済した市場）が一覧に無ければ、別のものを見ている
    if EVIDENCE_TARGETS[0].lower() not in markets or not all(ok and len(r) >= 32 for ok, r in tail):
        raise ValueError("market_config_bad")
    state["markets"] = markets
    state["comptroller"] = comptroller
    state["markets_skipped"] = skipped
    state["cf"] = int.from_bytes(tail[0][1][:32], "big")
    state["inc"] = int.from_bytes(tail[1][1][:32], "big")
    state["oracle"] = word_addr(tail[2][1][:32])
    state["markets_t"] = now


ADDR_PER_CALL = 10   # 12-16 06:59 サーバーの初回：公開ノード（allnodes）が「A maximum of 10 addresses is allowed」で断った（市場は 21）


def get_logs(markets, frm, to):
    """市場のアドレスを 10 個ずつに分けて読み、つなぐ（ブロック順）。"""
    ms, out = sorted(markets), []
    for i in range(0, len(ms), ADDR_PER_CALL):
        out += rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": ms[i:i + ADDR_PER_CALL],
                                    "topics": [[T_BORROW, T_LIQ]]}], 30) or []
    out.sort(key=lambda lg: (int(lg["blockNumber"], 16), int(lg.get("logIndex", "0x0"), 16)))
    return out


def parse_logs(logs):
    """→ (借り手 {addr: block}, 清算 [{block, tx, liquidator, borrower, m_debt, m_coll, repay}])"""
    borrowers, liqs = {}, []
    for lg in logs:
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        blk = int(lg["blockNumber"], 16)
        t0 = (lg.get("topics") or [""])[0]
        if t0 == T_BORROW and len(d) >= 32:
            b = word_addr(d[:32])
            borrowers[b] = max(borrowers.get(b, 0), blk)
        elif t0 == T_LIQ and len(d) >= 160:
            b = word_addr(d[32:64])
            borrowers[b] = max(borrowers.get(b, 0), blk)
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "liquidator": word_addr(d[:32]), "borrower": b,
                         "m_debt": (lg.get("address") or "").lower(), "m_coll": word_addr(d[96:128]),
                         "repay": int.from_bytes(d[64:96], "big")})
    return borrowers, liqs


def scan(state, head, res, deadline=None):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす）。→ 新しい側の清算の一覧"""
    markets = list(state["markets"])
    known = state.setdefault("borrowers", {})
    if "fwd" not in state:
        state["fwd"] = max(0, head - FWD_START)
        state["back"] = state["fwd"]
        state["back_floor"] = max(0, head - BACK_MAX)
    fresh = []
    deadline = deadline or time.time() + SCAN_BUDGET_SEC
    for _ in range(FWD_CHUNKS):
        frm = state["fwd"]
        to = min(frm + LOG_CHUNK - 1, head)
        if frm > to:
            break
        try:
            b, liqs = parse_logs(get_logs(markets, frm, to))
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs_fwd:" + str(e)[:120])
            break
        known.update({k: max(v, known.get(k, 0)) for k, v in b.items()})
        fresh += liqs
        state["fwd"] = to + 1
    for _ in range(BACK_CHUNKS):
        if time.time() > deadline:
            res["scan_cut"] = 1
            break
        to = state["back"] - 1
        frm = max(state["back_floor"], to - LOG_CHUNK + 1)
        if to < frm:
            break
        try:
            b, _liqs = parse_logs(get_logs(markets, frm, to))
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs_back:" + str(e)[:120])
            break
        for k, v in b.items():
            known.setdefault(k, v)
        state["back"] = frm
    if len(known) > MAX_BORROWERS:
        keep = sorted(known.items(), key=lambda kv: -kv[1])[:MAX_BORROWERS]
        state["borrowers"] = dict(keep)
    return fresh


def shortfalls(state):
    """getAccountLiquidity で shortfall > 0 の借り手 [(addr, shortfall)]（大きい順）。"""
    bs = list(state.get("borrowers", {}))
    out = []
    res = multicall([(state["comptroller"], S_LIQUIDITY + addr_word(b)) for b in bs])
    for b, (ok, ret) in zip(bs, res):
        if ok and len(ret) >= 96:
            err, _liq, sf = decode(["uint256", "uint256", "uint256"], ret[:96])
            if err == 0 and sf > 0:
                out.append((b, sf))
    return sorted(out, key=lambda x: -x[1])


def positions_of(state, borrower):
    ret = call(state["comptroller"], S_ASSETS + addr_word(borrower))
    ms = [m.lower() for m in decode(["address[]"], ret)[0] if m.lower() in state["markets"]]
    res = multicall([(m, S_SNAP + addr_word(borrower)) for m in ms]
                    + [(state["oracle"], S_PRICE + addr_word(m)) for m in ms])
    out = []
    for i, m in enumerate(ms):
        oks, rs = res[i]
        okp, rp = res[len(ms) + i]
        if not (oks and len(rs) >= 128 and okp and len(rp) >= 32):
            continue
        err, bal, borrow, rate = decode(["uint256", "uint256", "uint256", "uint256"], rs[:128])
        if err != 0:
            continue
        out.append({"m": m, "bal": bal, "borrow": borrow, "rate": rate, "price": int.from_bytes(rp[:32], "big")})
    return out


def eth_price(state):
    """ETH のドル価格。WETH/USDC の集中流動性のプール（工場から引く）の slot0 から。読めなければ、WETH を裏付けにする市場のオラクル価格。→ (価格, 出どころ)"""
    try:
        pool = state.get("eth_pool")
        if not pool:
            ret = call(UNI_V3_FACTORY, S_V3POOL + encode(["address", "address", "uint24"], [WETH, USDC, ETH_USD_FEE]))
            pool = word_addr(ret[:32]) if len(ret) >= 32 else ZERO
            if pool != ZERO:
                state["eth_pool"] = pool
        if pool and pool != ZERO:
            ret = call(pool, S_SLOT0)
            p = eth_from_sqrt(int.from_bytes(ret[:32], "big"), USDC.lower() < WETH.lower()) if len(ret) >= 32 else 0.0
            if 100 < p < 100000:
                return p, "pool"
    except Exception:  # noqa: BLE001
        pass
    for m, u in state["markets"].items():
        if u == WETH.lower():
            try:
                p = int.from_bytes(call(state["oracle"], S_PRICE + addr_word(m))[:32], "big") / 1e18
            except Exception:  # noqa: BLE001
                p = 0.0
            if 100 < p < 100000:
                return p, "market_oracle"
    return 0.0, "none"


def market_prices(state):
    """市場ごとのオラクル価格（目盛りを決めるのに使う）。読めない市場は入れない。"""
    ms = list(state["markets"])
    res = multicall([(state["oracle"], S_PRICE + addr_word(m)) for m in ms])
    return {m: int.from_bytes(r[:32], "big") for m, (ok, r) in zip(ms, res) if ok and len(r) >= 32}


def lender_has(token, amount):
    """Morpho がその資産を amount 以上持っているか（持っていなければ src 0 のフラッシュは通らない）。読めなければ None。"""
    try:
        ret = call(token, S_BALANCE + addr_word(MORPHO))
        return int.from_bytes(ret[:32], "big") >= amount if len(ret) >= 32 else None
    except Exception:  # noqa: BLE001
        return None


def simulate(state, borrower, pair, now, deadline, reverts):
    """本番と同じ取引を eth_call。→ 最良の {src, route, repay, profit}（全部リバートなら None）"""
    coll_u, debt_u = state["markets"][pair["m_coll"]], state["markets"][pair["m_debt"]]
    routes = routes_for(state, coll_u, debt_u, now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    best = None
    override = dry_override()
    for src in (0, 1):
        for route in routes:
            for num, den in SIZES:
                if time.time() > deadline:
                    return best
                repay = pair["repay"] * num // den
                if repay <= 0:
                    continue
                data = liq_data(src, pair["m_debt"], pair["m_coll"], borrower, repay, route)
                try:
                    profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override))[0]
                except Exception as e:  # noqa: BLE001
                    reverts.append(classify_revert(e))
                    continue
                if best is None or profit > best["profit"]:
                    best = {"src": src, "route": route, "repay": repay, "profit": profit, "data": data}
        if best is not None:
            break
    return best


def gas_of(data):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


def judge_races(state, fresh, known_before, res):
    """他人の清算と見比べる：先にガス後プラスの試算ができていた → won_race、借り手は知っていたが試算できていなかった → lost_race。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep = eps.get(lq["borrower"])
        if ep and lq["block"] > ep["block"]:
            race["won_race"] += 1
            state.setdefault("won", []).append({"borrower": lq["borrower"], "our_block": ep["block"], "their_block": lq["block"],
                                               "their_tx": lq["tx"], "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"]})
            state["won"] = state["won"][-10:]
            eps.pop(lq["borrower"], None)
        elif lq["borrower"] in known_before:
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


def _step(state, res):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    head = int(rpc("eth_blockNumber", []), 16)
    try:
        load_markets(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "Comptroller の市場が読めない・一致しない")
        res["errors"] += 1
        return
    known_before = set(state.get("borrowers", {}))
    fresh = scan(state, head, res, t0 + SCAN_BUDGET_SEC)
    race = judge_races(state, fresh, known_before, res)
    short = shortfalls(state)
    eps = state.setdefault("episodes", {})
    short_set = {b for b, _ in short}
    for b in [b for b in eps if b not in short_set]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    eth_usd, eth_src = eth_price(state) if short else (0.0, "none")
    gas_price = int(rpc("eth_gasPrice", []), 16) if short else 0
    scale, unit_src = quote_scale(state["markets"], market_prices(state), eth_usd) if short else (1.0, "none")
    cands, revert_detail, positive_now = [], {}, 0
    # 不良債権や塵の借り手が毎回の枠を埋めないよう、だめだった借り手はしばらく飛ばす
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in short_set}
    state["skip"] = skip
    todo = [(b, sf) for b, sf in short if b not in skip][:MAX_CANDIDATES]
    for borrower, sf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        try:
            pair = pick_pair(positions_of(state, borrower), state["cf"], state["inc"], scale)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        if pair is None or pair["repay"] <= 0:
            fail(res, "price_unreliable")
            skip[borrower] = t0 + SKIP_DUST_SEC
            continue
        if pair["repay_usd"] < MIN_REPAY_USD:
            fail(res, "dust_skipped")
            skip[borrower] = t0 + SKIP_DUST_SEC
            continue
        if eth_usd <= 0:
            fail(res, "price_unreliable", "ETH の価格が取れない")
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            best = simulate(state, borrower, pair, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        c = {"borrower": borrower, "shortfall_usd": round(sf / 1e18 * scale, 4), "m_debt": pair["m_debt"], "m_coll": pair["m_coll"],
             "same_asset": state["markets"][pair["m_debt"]] == state["markets"][pair["m_coll"]],
             "repay_usd": pair["repay_usd"], "block": head}
        if best is None:
            c["morpho_has"] = lender_has(state["markets"][pair["m_debt"]], pair["repay"])
            kinds = [k for k, _ in reverts] or ["sim_revert_protocol"]
            top = max(set(kinds), key=kinds.count)
            fail(res, top)
            c["result"] = top
            cands.append(c)
            skip[borrower] = t0 + SKIP_FAIL_SEC
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd, cost, net = net_usd(best["profit"], pair["debt_price"], gas, gas_price, eth_usd, scale)
        c.update({"result": "sim_ok", "src": best["src"], "hops": len(best["route"]), "profit_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[borrower] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        # 12-17 00:00 オーナー指示：本番の依頼。送り先は送る係（live/ai_live.py）がデプロイした契約に決まる。
        # minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方（それ未満なら契約が取り消す。12-18 P69）
        res.setdefault("intents", []).append({
            "chain": CHAIN, "why": f"{borrower[:10]} 純益 {net:.4f} ドル",
            "data": "0x" + liq_data(best["src"], pair["m_debt"], pair["m_coll"], borrower, best["repay"], best["route"],
                                    min_profit_floor(best["profit"], p_usd, cost)).hex()})
        if borrower not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[borrower] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    res.update({
        "head": head, "comptroller": state.get("comptroller"), "markets": len(state["markets"]),
        "markets_skipped": state.get("markets_skipped", 0),
        "evidence_underlying_match": state["markets"].get(EVIDENCE_TARGETS[0]) == EVIDENCE_UNDERLYING,
        "evidence_markets_match": [t for t in EVIDENCE_TARGETS if t in state["markets"]],
        "borrowers": len(state.get("borrowers", {})), "shortfall_accounts": len(short), "skipped_accounts": len(short) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor")},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": by.get(EARNER, 0) + by.get(EARNER_CONTRACT, 0),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": revert_detail,
        "eth_usd": round(eth_usd, 2), "eth_src": eth_src, "unit_scale": round(scale, 6), "unit_src": unit_src, "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
    })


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


# CForkLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/test_fb_liq_comp2_eth_de2a.py が、fb_liq_moonwell_base に埋め込んだものと同じこと、solc があれば今コンパイルした結果と一致することを確かめる）。
RUNTIME = "0x608060405260043610610087575f3560e01c80638da5cb5b116100575780638da5cb5b1461013d578063a03e4bc31461015b578063c5f40d4d1461017a578063d8fbc833146101a7578063fa461e33146101c6575f80fd5b80631b11d0ff146100925780632cebdeb2146100c657806331f57072146100fd5780637a4e4ecf1461011e575f80fd5b3661008e57005b5f80fd5b34801561009d575f80fd5b506100b16100ac366004611367565b6101e5565b60405190151581526020015b60405180910390f35b3480156100d1575f80fd5b506003546100e5906001600160a01b031681565b6040516001600160a01b0390911681526020016100bd565b348015610108575f80fd5b5061011c6101173660046113de565b610258565b005b348015610129575f80fd5b5061011c610138366004611426565b6102a4565b348015610148575f80fd5b505f546100e5906001600160a01b031681565b348015610166575f80fd5b506002546100e5906001600160a01b031681565b348015610185575f80fd5b50610199610194366004611465565b6102e9565b6040519081526020016100bd565b3480156101b2575f80fd5b506001546100e5906001600160a01b031681565b3480156101d1575f80fd5b5061011c6101e036600461152d565b6106cc565b6002545f906001600160a01b03163314158061020a57506001600160a01b0384163014155b806102185750600454600114155b1561023657604051630d84beff60e31b815260040160405180910390fd5b61024b866102448782611590565b858561074c565b5060019695505050505050565b6001546001600160a01b0316331415806102755750600454600114155b1561029357604051630d84beff60e31b815260040160405180910390fd5b61029f8384848461074c565b505050565b5f546001600160a01b031633146102ce576040516330cd747160e01b815260040160405180910390fd5b5f546102e59083906001600160a01b031683610b90565b5050565b5f80546001600160a01b03163314610314576040516330cd747160e01b815260040160405180910390fd5b6004541561033557604051633ef3337560e01b815260040160405180910390fd5b60038311156103575760405163c4c321d160e01b815260040160405180910390fd5b5f886001600160a01b0316636f307dc36040518163ffffffff1660e01b8152600401602060405180830381865afa158015610394573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103b891906115a9565b9050831580159061040e57506001600160a01b03811685856103db6001826115cb565b8181106103ea576103ea6115de565b905060600201604001602081019061040291906115f2565b6001600160a01b031614155b1561042c5760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610479573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061049d919061160d565b90505f828b8b8b8a8a6040516020016104bb96959493929190611624565b60405160208183030381529060405290508b60ff165f0361053c5760015460405163701195a160e11b81526001600160a01b039091169063e0232b429061050a9086908c908690600401611714565b5f604051808303815f87803b158015610521575f80fd5b505af1158015610533573d5f803e3d5ffd5b50505050610598565b8b60ff1660010361057f576002546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c9061050a90309087908d9087905f90600401611743565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa1580156105dc573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610600919061160d565b905082811161060f575f610619565b61061983826115cb565b94508585101561064b5760405163c7cdcdad60e01b815260048101869052602481018790526044015b60405180910390fd5b5f600455801561066c575f5461066c9085906001600160a01b031683610b90565b604080516001600160a01b038e811682528d81166020830152918101879052908b16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a25050505098975050505050505050565b6005546001600160a01b0316331415806106ef57506005546001600160a01b0316155b806106fd5750600454600114155b1561071b57604051630d84beff60e31b815260040160405180910390fd5b5f808513610729578361072b565b845b600654909150610745906001600160a01b03163383610b90565b5050505050565b5f8080808061075d868801886117f9565b9450945094509450945061077285858b610c75565b604051637af1e23160e11b81526001600160a01b038381166004830152602482018b905284811660448301525f919086169063f5e3c462906064016020604051808303815f875af11580156107c9573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107ed919061160d565b9050801561081157604051631fc9a2c360e21b815260048101829052602401610642565b61081c86865f610c75565b6040516370a0823160e01b81523060048201526001600160a01b0385169063db006a759082906370a0823190602401602060405180830381865afa158015610866573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061088a919061160d565b6040518263ffffffff1660e01b81526004016108a891815260200190565b6020604051808303815f875af11580156108c4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108e8919061160d565b9050801561090c5760405163eeddaac560e01b815260048101829052602401610642565b47156109775760035f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b15801561095f575f80fd5b505af1158015610971573d5f803e3d5ffd5b50505050505b5f846001600160a01b0316636f307dc36040518163ffffffff1660e01b8152600401602060405180830381865afa1580156109b4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109d891906115a9565b905082515f1480156109fc5750866001600160a01b0316816001600160a01b031614155b15610a1a5760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610a5e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a82919061160d565b90505f5b8451811015610ae057610ab3858281518110610aa457610aa46115de565b60200260200101518484610e28565b9150848181518110610ac757610ac76115de565b6020908102919091010151604001519250600101610a86565b506040516370a0823160e01b81523060048201525f906001600160a01b038a16906370a0823190602401602060405180830381865afa158015610b25573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b49919061160d565b90508b811015610b765760405163ba0e3cc360e01b815260048101829052602481018d9052604401610642565b610b8189338e610c75565b50505050505050505050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610beb919061192b565b5f604051808303815f865af19150503d805f8114610c24576040519150601f19603f3d011682016040523d82523d5f602084013e610c29565b606091505b5091509150811580610c575750805115801590610c57575080806020019051810190610c559190611946565b155b1561074557604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610cce9161192b565b5f604051808303815f865af19150503d805f8114610d07576040519150601f19603f3d011682016040523d82523d5f602084013e610d0c565b606091505b5091509150811580610d3a5750805115801590610d3a575080806020019051810190610d389190611946565b155b15610d5857604051631fa04fcd60e11b815260040160405180910390fd5b825f03610d66575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610dbd919061192b565b5f604051808303815f865af19150503d805f8114610df6576040519150601f19603f3d011682016040523d82523d5f602084013e610dfb565b606091505b509092509050811580610c575750805115801590610c57575080806020019051810190610c559190611946565b5f811580610e4b5750826001600160a01b031684604001516001600160a01b0316145b15610e695760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610eb1573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ed5919061160d565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03611011578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb0830838781610f5c5773fffd8963efd1fc6a506488495d951d5263988d25610f63565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610fca573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610fee9190611965565b5050600580546001600160a01b031990811690915560068054909116905561128b565b856020015160ff1660010361109a5785516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a906044015b602060405180830381865afa15801561106f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611093919061160d565b92506111f3565b856020015160ff166002036110e1578551604051630ea099c160e01b8152600481018690526001600160a01b03878116602483015290911690630ea099c190604401611054565b856020015160ff166003036111da575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015611131573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611155919061199d565b50915091505f808461117a57826001600160701b0316846001600160701b031661118f565b836001600160701b0316836001600160701b03165b90925090505f6111a1896103e56119e9565b9050806111b0846103e86119e9565b6111ba9190611590565b6111c483836119e9565b6111ce9190611a00565b975050505050506111f3565b60405163c4c321d160e01b815260040160405180910390fd5b61120185875f015186610b90565b5f808261120f57845f611212565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015611272575f80fd5b505af1158015611284573d5f803e3d5ffd5b5050505050505b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa1580156112d3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112f7919061160d565b61130191906115cb565b9695505050505050565b6001600160a01b038116811461131f575f80fd5b50565b5f8083601f840112611332575f80fd5b50813567ffffffffffffffff811115611349575f80fd5b602083019150836020828501011115611360575f80fd5b9250929050565b5f805f805f8060a0878903121561137c575f80fd5b86356113878161130b565b9550602087013594506040870135935060608701356113a58161130b565b9250608087013567ffffffffffffffff8111156113c0575f80fd5b6113cc89828a01611322565b979a9699509497509295939492505050565b5f805f604084860312156113f0575f80fd5b83359250602084013567ffffffffffffffff81111561140d575f80fd5b61141986828701611322565b9497909650939450505050565b5f8060408385031215611437575f80fd5b82356114428161130b565b946020939093013593505050565b803560ff81168114611460575f80fd5b919050565b5f805f805f805f8060e0898b03121561147c575f80fd5b61148589611450565b975060208901356114958161130b565b965060408901356114a58161130b565b955060608901356114b58161130b565b94506080890135935060a089013567ffffffffffffffff808211156114d8575f80fd5b818b0191508b601f8301126114eb575f80fd5b8135818111156114f9575f80fd5b8c602060608302850101111561150d575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b5f805f8060608587031215611540575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611564575f80fd5b61157087828801611322565b95989497509550505050565b634e487b7160e01b5f52601160045260245ffd5b808201808211156115a3576115a361157c565b92915050565b5f602082840312156115b9575f80fd5b81516115c48161130b565b9392505050565b818103818111156115a3576115a361157c565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611602575f80fd5b81356115c48161130b565b5f6020828403121561161d575f80fd5b5051919050565b5f60a0820160018060a01b03808a1684526020818a1660208601526040828a1660408701526060838a16606088015260a060808801528488865260c0880190508995505f5b898110156116b557863561167c8161130b565b8616825260ff61168d888701611450565b16858301528387013561169f8161130b565b8616828501529582019590820190600101611669565b509d9c50505050505050505050505050565b5f5b838110156116e15781810151838201526020016116c9565b50505f910152565b5f81518084526117008160208601602086016116c7565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f61173a60608301846116e9565b95945050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611775908301856116e9565b905061ffff831660808301529695505050505050565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff811182821017156117c2576117c261178b565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156117f1576117f161178b565b604052919050565b5f805f805f60a0868803121561180d575f80fd5b85356118188161130b565b94506020868101356118298161130b565b945060408781013561183a8161130b565b945060608881013561184b8161130b565b9450608089013567ffffffffffffffff80821115611867575f80fd5b818b0191508b601f83011261187a575f80fd5b81358181111561188c5761188c61178b565b61189a868260051b016117c8565b8181528681019250606090910283018601908d8211156118b8575f80fd5b928601925b818410156119175784848f0312156118d3575f80fd5b6118db61179f565b84356118e68161130b565b81526118f3858901611450565b88820152868501356119048161130b565b81880152835292840192918601916118bd565b809750505050505050509295509295909350565b5f825161193c8184602087016116c7565b9190910192915050565b5f60208284031215611956575f80fd5b815180151581146115c4575f80fd5b5f8060408385031215611976575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611460575f80fd5b5f805f606084860312156119af575f80fd5b6119b884611987565b92506119c660208501611987565b9150604084015163ffffffff811681146119de575f80fd5b809150509250925092565b80820281158282048414176115a3576115a361157c565b5f82611a1a57634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220a75e360dc5225931adfb552bc825739d5d25b24b7ce49ae31758bf7bdd14456164736f6c63430008180033"

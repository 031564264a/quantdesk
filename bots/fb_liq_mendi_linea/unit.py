"""fb_liq_mendi_linea：Linea の Mendi（Compound v2 型、Comptroller 0x1b4d3b0421ddc1eb216d230bc01527422fb93103）の清算を、
本番で送るのと同じ取引の eth_call で試算する paper の単位（fb_liq_moonwell_op の写し。チェーンの定数・相手・塵の決まりだけ変えた）。

作り手：builder-fable-pc（Claude Fable 5.2、2026-12-24）。実資金なし・送信なし・鍵なし。
まねた相手（notes/earners/2026-12-24-linea-mendi-liquidators.md。約 6.5 日で清算 753 件・返済 約 9,697 ドル・取り手 21 者）：
  - 0x7eaa6066b53bfc82ac878d414379759d42853888（関数 0x00000000）。証拠の取引 0x1186d567e9d6fd0fdda23062e550a92f779d8c5e4091921577053d9522f4cc73：
    返済 401.97 USDT・受け取り 16.71 USDT・ガス 919,062・残り +14.58 ドル。
  - 0x5a043bce5543d2a80f5ae4b008b8bee7e1cf3230（関数 0x09c5eabe、塵を毎日取る）。証拠の取引 0xb4da5b5d57404bb457b5355d84eff56fb81634adc974f4951e458b0ce4b659c3
    （ブロック 32,796,161、ガス 624,845）：借り手 0xade62b4cb00d520407b416a139d075f24a8e17c8 の meUSDC の借金 60.141855 USDC を返し、meWETH 207725275 を取って
    0.043418827 WETH に redeem、0.041587563 WETH を Etherex の集中流動性 WETH/USDC プール 0x90e8a5b881d211f418d77ba8978788b62544914b
    （工場 0xae334f70…、fee 1000、tickSpacing 50）に払って USDC 60.141855 を受け取る（プールの swap の中で清算する形）。残り 0.001831264 WETH（約 +2.71 ドル）。
    受領書は 12-24 03:05 JST に tools/rpc_quick.py（公開ノード linea-rpc.publicnode.com）で読んだ。
相手との違い：相手はプールの swap の中で借りる（手数料なし）。この単位は Aave v3（Linea）の Pool の flashLoanSimple（src 1、手数料 0.05%）で借り、
  同じ Etherex のプール（と Uniswap v3）で担保を全部売って返す。利益は借入の資産（USDC・USDT・WETH）で残る。
やること（1 回 = 30 秒ごと）：
  1. Comptroller.getAllMarkets() で市場を読む（各 meToken の comptroller() が一致するものだけ使う）。
  2. Borrow・LiquidateBorrow（indexed なし・data から読む）のログで借り手を集める。
  3. getAccountLiquidity で shortfall > 0 の借り手を見つけ、借入が最大の市場・担保が最大の市場を選ぶ。
  4. CForkLiquidator（fb_liq_moonwell_base の契約と 1 字も違わない）の実行後バイトコードを state override で仮のアドレスに置き、
     liquidate(...) を eth_call する（SIM_GAS つき）。＝ Aave v3 で借りる → liquidateBorrow → redeem → プール直で換金 → 返す。
  5. ガス後の残りが MIN_NET_USD 以上なら sim_positive_step（同じ借り手の同じ機会は 1 回だけ）。依頼 intents は、利益が残る借入の資産が
     CASH（WETH・USDC・USDT。live/ai_live.py の linea と同じ 3 つ）のときだけ出す。返済 MIN_REPAY_USD 未満・残り MIN_NET_USD 未満は dust_skipped。
  6. 他人の清算と見比べて won_race / lost_race / unknown を記録する。
他人の利益は est_net_usd に数えない。割り込み（サンドイッチ・フロントラン）はしない。自己完結。
定数の確かめ（12-24 03:05 JST、tools/rpc_quick.py linea、latest）：getAllMarkets() = 9 市場（meUSDC・meUSDT・meWETH・meDAI・meWBTC・mewstETH・meezETH・meweETH・mewrsETH）、
  closeFactorMantissa = 0.5e18、liquidationIncentiveMantissa = 1.08e18、oracle = 0x05b1b5b09251355fdeb13c768987ab750d2c6865、
  meUSDC.comptroller() 一致、underlying()：meUSDC → USDC 0x17621186…、meWETH → WETH 0xe5d7c2a4…、meUSDT → USDT 0xa2194392…、
  meUSDC.protocolSeizeShareMantissa() = 0.028e18（取った担保の 2.8% は市場の取り分。試算は本物の契約を通るので引かれた後の数字になる）、
  Multicall3 0xca11bde0… にコードあり。Aave v3 の Pool・Uniswap v3 の工場・Etherex の工場は fb_liq_aave3_linea と同じ番地。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30    # 12-17 02:17 オーナー指示「moonwell はやくできない？」：runner の最短の 30 秒ごと（前は 2 分。先を越された 10 回）
ENABLED = True
NAME = "fb_liq_mendi_linea"
CHAIN = "linea"
RELAY = "http://127.0.0.1:8545/paper/linea"

# Mendi（Linea）の Comptroller。起動のたびにオンチェーンで確かめる
# （getAllMarkets が空・各 meToken の comptroller() が違う → fail_kind の market_config_bad で止まる）。
COMPTROLLER = "0x1b4d3b0421ddc1eb216d230bc01527422fb93103"
# まねた相手（LiquidateBorrow の liquidator に出る番地）。市場の一覧に証拠の市場が入っているかを毎回出す。
EARNER = "0x7eaa6066b53bfc82ac878d414379759d42853888"
EARNER_CONTRACT = "0x5a043bce5543d2a80f5ae4b008b8bee7e1cf3230"
EVIDENCE_TARGETS = ('0x333d8b480bdb25ea7be4dd87eeb359988ce1b30d', '0xad7f33984bed10518012013d4ab0458d37fee6f3')   # meUSDC・meWETH

MORPHO = "0x0000000000000000000000000000000000000000"      # Linea では使わない（src 0 は試さない）
AAVE_POOL = "0xc47b8C00b0f69a36fa203Ffeac0334874574a8Ac"   # Aave v3（Linea）の Pool。flashLoanSimple（src 1、手数料 0.05%）
SRCS = (1,)
WETH = "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f"
USDC = "0x176211869ca2b568f2a7d4ee941e073a821ee1ff"
USDT = "0xa219439258ca9da29e9cc4ce5596924745e12b93"
CASH = (WETH, USDC, USDT)   # 利益がこの 3 つで残る組だけ依頼に出す（live/ai_live.py の CASH の linea と同じ）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
# プールを探す工場（種類 0 = 集中流動性だけ。Linea には Aerodrome 型・Uniswap v2 型の工場を置かない）
UNI_V3_FACTORY = "0x31fafd4889fa1269f7a13a66ee0fb458f27d72a9"   # Uniswap v3（Linea）
UNI_V3_FEES = (100, 500, 2500, 3000, 10000)
CL_FACTORIES = ('0xae334f70a7fc44fcc2df9e6a37bc032497cf80f1',)   # Etherex（getPool(a,b,int24)・uniswapV3SwapCallback。相手のプール 0x90e8a5b8 の factory()）
CL_TICKS = (1, 5, 10, 50, 100, 200)
AERO_V2_FACTORY = ""      # 無い
AERO_NEW_FACTORIES = ()
UNI_V2_FACTORY = ""       # 無い

DRY_ADDR = "0x00000000000000000000000000000000000fb1a5"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（鍵は無い。eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

MARKETS_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
LOG_CHUNK = 2000
FWD_CHUNKS = 5            # 新しい側：1 回に最大 1 万ブロック
BACK_CHUNKS = 8           # 古い側：1 回に 16,000 ブロックずつさかのぼる
# 12-24 07:00 paper-judge：130 万（約 30 日）→ 始まりまで。30 日を読み切っても見えた借金は 31,047 ドルで、市場の 約 197,375 ドルの 16% だった（昔に借りたままの人が見えない）
BACK_MAX = 99_000_000
KEEP_BLOCKS = 5000        # 借りたばかりの人は、借金の読みが古い提供元に当たっても捨てないよう、約 3 時間は残す
UNREAD_MAX = 600          # 借金をまだ読んでいない人がこれより多い間は、さかのぼりを待つ（読む前に MAX_BORROWERS で捨てないため）
BACK_REST_SEC = 3 * 3600  # 古いログを「鍵が要る」と断られたら、さかのぼりを 3 時間休む（fb_liq_aavefork_bsc_cb06 の写し）
FWD_START = 3000          # 初回は 3,000 ブロック前から
MAX_BORROWERS = 4000
MC_CHUNK = 150
ASK_GAP, ASK_MAX = 30, 10  # 割れたままの人の依頼を出し直す間隔（秒）と、同じ機会の回数の上限（空振りのガス代を抑える）
MAX_CANDIDATES = 8        # 1 回に試算する借り手の数
MAX_ROUTES = 8
SIZES = ((1, 1), (1, 2), (1, 5), (1, 10))
SIM_GAS = 3_000_000          # 12-18：試算 1 回のガス上限（中継の既定 1,000 万で「重すぎる」と断られていた。清算＋換金は 100 万前後）
REDEEM_BLOCK_SEC = 1800      # 12-18：担保の引き出し（redeem）が失敗した市場は 30 分外し、別の担保の市場で試す   # 返済額：上限の全部・半分・2 割・1 割（12-17 小口を足す）
MIN_REPAY_USD = 2.0       # これ未満の返済は塵として試算しない（相手の塵は返済 0.39〜0.83 ドルで残り 約 2 セント。ガスの方が大きい）
MIN_NET_USD = 0.05        # ガス後の残りがこれ未満なら塵（依頼を出さない・プラスに数えない）
STEP_BUDGET_SEC = 150
SKIP_DUST_SEC = 6 * 3600  # 塵・価格なしの借り手を次に見るまで
SKIP_FAIL_SEC = 1800      # 試算が全部リバート・ガス後マイナスだった借り手を次に見るまで
GAS_FALLBACK = 900_000    # eth_estimateGas が使えないときの見積もり
L1_FEE_USD = 0.0          # Linea は L1 の分がガス価格に入っている（受領書に別の欄が無い。fb_liq_aave3_linea と同じ）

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
S_DEBT = sel("borrowBalanceStored(address)")
S_SNAP = sel("getAccountSnapshot(address)")
S_CASH = sel("getCash()")   # 12-18 07:20：担保の市場に残っている現金（引き出せる上限）
S_UNDERLYING = sel("underlying()")
S_COMPTROLLER = sel("comptroller()")
S_PRICE = sel("getUnderlyingPrice(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_CLPOOL = sel("getPool(address,address,int24)")
S_AEROPOOL = sel("getPool(address,address,bool)")
S_NEWPOOL = sel("getPool(address,address)")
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
    except requests.exceptions.ConnectionError:
        # 12-18 05:00：中継の接続切れ（Connection reset）で借り手の読み取りが落ち、回の大半が空振りしていた（rpc_denied 153 回）。
        # 本番 bot と同じく 1 回だけ新しい接続でやり直す
        time.sleep(0.2)
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(to, data, frm=None, override=None, gas=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    if gas:
        tx["gas"] = hex(gas)
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + ([override] if override else []))[2:])


def _mc_part(part):
    """まとめ読み 1 回。12-20：中継の既定のガス上限（1,000 万）を超えると「out of gas」で回ごと落ちていた
    （成績表の last_error）。そのときは半分に割って読み直す（1 件まで割っても重いならそのまま失敗を上げる）。"""
    try:
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]))
        return decode(["(bool,bytes)[]"], ret)[0]
    except RpcError as e:
        m = str(e).lower()
        if len(part) > 1 and ("out of gas" in m or "gas required exceeds" in m):
            h = len(part) // 2
            return list(_mc_part(part[:h])) + list(_mc_part(part[h:]))
        raise


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        part = [(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]]
        out += _mc_part(part)
    return out


def addr_word(a):
    return encode(["address"], [a])


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def rpc_kind(e):
    """RPC の失敗 → 理由コード。"""
    m = str(e).lower()
    if "only the latest" in m and "blocks are served" in m:
        return "provider_window"       # 提供元の窓の話。単位の誤りではないので errors に数えない（rpc_ で始めない）
    if "archive requests require" in m or "personal token" in m:
        return "provider_archive"      # 古いログを鍵の無い提供元が断る。errors に数えず、さかのぼりを BACK_REST_SEC 休む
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
        kind, name = REVERT_KIND[d[:10]]
        if name in ("RedeemFailed", "LiquidateFailed") and len(d) >= 74:
            name += ":" + str(int(d[10:74], 16))       # 12-18：Compound 型の失敗コード（14＝金庫の現金不足 など）を残す
        return kind, name
    if "out of gas" in str(e).lower() or "gas required exceeds" in str(e).lower():
        return "sim_too_heavy", "out_of_gas"            # 12-18：試算が重すぎる（ガス上限 3M で打ち切る）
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


def net_usd(profit, debt_price, gas, gas_price_wei, eth_usd):
    """(利益のドル, ガス代のドル, 純益)。"""
    p = usd(profit, debt_price)
    cost = gas * gas_price_wei / 1e18 * eth_usd + L1_FEE_USD
    return p, cost, p - cost


def pick_pair(positions, close_factor, incentive, exclude=()):
    """借り手の建玉から（借入の市場, 担保の市場, 返済の上限）を選ぶ。
    positions：[{"m": mToken, "bal": mToken 残高, "borrow": 借入, "rate": exchangeRate, "price": オラクル価格}]
    借入はドルで最大の市場、担保はドルで最大の市場。返済は closeFactor まで、かつ取れる担保（ボーナス込み）が担保の 98% を超えない額。"""
    debts = [p for p in positions if p["borrow"] > 0 and p["price"] > 0]
    colls = [p for p in positions if p["bal"] > 0 and p["price"] > 0 and p["m"] not in exclude]   # 12-18：引き出せない担保の市場は外す
    if not debts or not colls:
        return None
    d = max(debts, key=lambda p: usd(p["borrow"], p["price"]))
    # 12-18 07:20：取れる担保は「借り手の担保」と「その市場に残っている現金」の小さい方まで。
    # 現金を超えると担保の引き出しで取り消される（RedeemFailed:14＝現金不足。Base の 4 市場で 960 回）。
    # 持ち続ける形にはしない（売れない・評価が違って損をする、を避ける）。
    def takeable(p):
        v = usd(p["bal"] * p["rate"] // 10 ** 18, p["price"])
        return min(v, usd(p["cash"], p["price"])) if "cash" in p else v
    c = max(colls, key=takeable)
    coll_usd = takeable(c)
    # 12-18 16:30 profit-fix：返済が「担保の市場の現金」で抑えられたかを返す（塵の理由が借り手の小ささか、現金不足かを分ける）
    full_usd = usd(c["bal"] * c["rate"] // 10 ** 18, c["price"])
    cash_capped = "cash" in c and coll_usd < full_usd
    repay = d["borrow"] * close_factor // 10 ** 18
    cap_usd = coll_usd * 0.98 * 1e18 / max(incentive, 10 ** 18)
    if usd(repay, d["price"]) > cap_usd:
        repay = int(cap_usd * 1e36 / d["price"])
    repay = repay * 999 // 1000
    return {"m_debt": d["m"], "m_coll": c["m"], "repay": repay, "repay_usd": round(usd(repay, d["price"]), 6),
            "coll_usd": round(coll_usd, 6), "debt_price": d["price"],
            "cash_capped": cash_capped, "cash": c.get("cash", 0), "coll_price": c["price"]}


# ---------- プール探し（liq_morpho_base から写した） ----------

def pool_queries(a, b):
    out = []
    ab = encode(["address", "address"], [a, b])
    for f in UNI_V3_FEES:
        out.append((UNI_V3_FACTORY, S_V3POOL + ab + encode(["uint24"], [f]), 0))
    for fac in CL_FACTORIES:
        for t in CL_TICKS:
            out.append((fac, S_CLPOOL + ab + encode(["int24"], [t]), 0))
    for st in ((False, True) if AERO_V2_FACTORY else ()):
        out.append((AERO_V2_FACTORY, S_AEROPOOL + ab + encode(["bool"], [st]), 1))
    for fac in AERO_NEW_FACTORIES:
        out.append((fac, S_NEWPOOL + ab, 2))
    if UNI_V2_FACTORY:
        out.append((UNI_V2_FACTORY, S_PAIR + ab, 3))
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


S_BALANCE = sel("balanceOf(address)")
DIRECT_KEEP = 5   # 直のプールは深い順にここまで。残りの枠は 2 段の道に使う


def deep_first(pools, token):
    """プールを「受け取る通貨の残高」の多い順に並べる（読めなければ元の順のまま）。
    12-24 10:25：前は工場の順（Uniswap v3 の手数料の小さい順 → Etherex）で先頭を取っていたので、2 段の道の後半が
    USDC 172 ドルしか無い Uniswap v3 のプールになり、相手が使う Etherex の 0x90e8a5b8（USDC 約 9,758 ドル）が外れていた。"""
    if len(pools) < 2:
        return pools
    try:
        res = multicall([(token, S_BALANCE + encode(["address"], [p])) for p, _ in pools])
        bal = [int.from_bytes(bytes(ret)[:32], "big") if ok and len(ret) >= 32 else 0 for ok, ret in res]
    except Exception:
        return pools
    if len(bal) != len(pools):
        return pools
    order = sorted(range(len(pools)), key=lambda i: -bal[i])
    return [pools[i] for i in order]


def find_routes(coll, debt):
    """担保の資産 → 借入の資産のルート候補。直のプール（深い順）、そのあと WETH・USDC・USDT 経由の 2 段（深い順）。
    2 段の道は、経由する通貨ごとにいちばん深い組から 1 本ずつ順に入れる（1 つの経由だけで枠を使い切らない）。"""
    if coll.lower() == debt.lower():
        return [[]]
    direct = [[[p, k, debt]] for p, k in deep_first(direct_pools(coll, debt), debt)]
    routes = direct[:DIRECT_KEEP]
    per_mid = []
    for mid in (WETH, USDC, USDT):
        if mid.lower() in (coll.lower(), debt.lower()):
            continue
        first = deep_first(direct_pools(coll, mid), mid)
        second = deep_first(direct_pools(mid, debt), debt) if first else []
        combos = [(i + j, i, j) for i in range(len(first[:3])) for j in range(len(second[:2]))]
        per_mid.append([[[first[i][0], first[i][1], mid], [second[j][0], second[j][1], debt]] for _, i, j in sorted(combos)])
    n = 0
    while any(n < len(c) for c in per_mid):
        for c in per_mid:
            if n < len(c):
                routes.append(c[n])
        n += 1
    routes += direct[DIRECT_KEEP:]   # 2 段の道が少なくて枠が余れば、残りの直のプールも入れる（前と同じ本数を保つ）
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
    """Comptroller から市場を読む。comptroller() が一致し underlying() を持つ mToken だけ使う。"""
    if state.get("markets") and now - state.get("markets_t", 0) < MARKETS_TTL:
        return
    raw = call(COMPTROLLER, S_ALL)
    try:
        ms = [m.lower() for m in decode(["address[]"], raw)[0]]
    except Exception:  # noqa: BLE001
        raise ValueError("market_config_bad") from None
    res = multicall([(m, S_COMPTROLLER) for m in ms] + [(m, S_UNDERLYING) for m in ms]
                    + [(COMPTROLLER, S_CF), (COMPTROLLER, S_INC), (COMPTROLLER, S_ORACLE)])
    n = len(ms)
    markets, skipped = {}, 0
    for i, m in enumerate(ms):
        okc, rc = res[i]
        oku, ru = res[n + i]
        if not (okc and len(rc) >= 32 and word_addr(rc[:32]) == COMPTROLLER.lower() and oku and len(ru) >= 32):
            skipped += 1
            continue
        markets[m] = word_addr(ru[:32])
    tail = res[2 * n:]
    if not markets or not all(ok and len(r) >= 32 for ok, r in tail):
        raise ValueError("market_config_bad")
    state["markets"] = markets
    state["markets_skipped"] = skipped
    state["cf"] = int.from_bytes(tail[0][1][:32], "big")
    state["inc"] = int.from_bytes(tail[1][1][:32], "big")
    state["oracle"] = word_addr(tail[2][1][:32])
    state["markets_t"] = now


BACK_ADDR_SEC = 3600  # 古い側で「市場の数 × 幅が大きすぎる」と断られた後、少ない数で聞き続ける長さ
ADDR_PER_CALL = 10   # 12-16 06:59 サーバーの初回：公開ノード（allnodes）が「A maximum of 10 addresses is allowed」で断った（市場は 21）


def get_logs(markets, frm, to, per=ADDR_PER_CALL):
    """市場のアドレスを per 個（ふだん 10 個）ずつに分けて読み、つなぐ（ブロック順）。"""
    ms, out = sorted(markets), []
    for i in range(0, len(ms), per):
        out += rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": ms[i:i + per],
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


# 12-20 オーナー指示「全ての bot が同じブロックに届くように」：本番の単位は新しいブロックごとに動く（runner の fast）。
# さかのぼり（古い借り手を増やす）は急がないので BACK_EVERY_SEC に 1 回だけにし、毎ブロックの回を短くする（前は毎回 4 秒前後）
BACK_EVERY_SEC = 30
DEBT_EVERY_SEC = 30       # 見えている借金を数える間隔
# 12-25 06:50：1 回に 1 組（15 人）だけだったので、読み残しが UNREAD_MAX を超えてさかのぼりが止まっていた（5 時間で 99 万ブロック、残り 1,163 万＝58 時間の見込み）
DEBT_BATCHES, DEBT_BUDGET_SEC = 12, 6.0
DEBT_WAIT_SEC = 1800      # 12-27：値段か残高が欠けて借金を数え切れなかった人を、次に聞き直すまで


def back_due(state):
    now = time.time()
    if now - state.get("back_t", 0) < BACK_EVERY_SEC:
        return False
    state["back_t"] = now
    return True


def scan(state, head, res):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす）。→ 新しい側の清算の一覧"""
    markets = list(state["markets"])
    known = state.setdefault("borrowers", {})
    if "fwd" not in state:
        state["fwd"] = max(0, head - FWD_START)
        state["back"] = state["fwd"]
    state["back_floor"] = max(0, head - BACK_MAX)      # 毎回計算する（BACK_MAX を広げたら、覚えてある底も下がる）
    miss = state.get("debt_miss", {})                  # 12-27：聞いたが読めなかった人は数えない（その人たちだけで、さかのぼりが止まり続けていた）
    unread = sum(1 for b in known if b not in state.get("debt", {}) and b not in miss)
    fresh = []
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
    resting = time.time() < state.get("back_rest_until", 0)      # 古いログを断られた後は休む（新しい側と清算の見張りは続ける）
    for _ in range(BACK_CHUNKS if not resting and unread <= UNREAD_MAX and back_due(state) else 0):
        to = state["back"] - 1
        frm = max(state["back_floor"], to - LOG_CHUNK + 1)
        if to < frm:
            break
        per = state.get("back_addr", ADDR_PER_CALL) if time.time() - state.get("back_addr_t", 0) < BACK_ADDR_SEC else ADDR_PER_CALL
        try:
            b, _liqs = parse_logs(get_logs(markets, frm, to, per) if per != ADDR_PER_CALL else get_logs(markets, frm, to))
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs_back:" + str(e)[:120])
            if rpc_kind(e) == "provider_archive":
                state["back_rest_until"] = time.time() + BACK_REST_SEC
                state["back_rest_n"] = state.get("back_rest_n", 0) + 1
            elif rpc_kind(e) == "rpc_range":
                # 12-24 07:20：「getLogs scan work too large: addresses x blocks exceeds this endpoint」で同じ区間を聞き直し続けていた（466 回で rpc_range 28）。
                # 断られたら 1 回に渡す市場の数を半分にする（幅は変えない）。BACK_ADDR_SEC たったら元の数に戻して試す
                state["back_addr"], state["back_addr_t"] = max(1, per // 2), time.time()
            break
        state.pop("back_rest_until", None)
        for k, v in b.items():
            known.setdefault(k, v)
        state["back"] = frm
    if len(known) > MAX_BORROWERS:
        debt = state.get("debt", {})                    # まだ読んでいない人と、借金の大きい人を残す（前は新しい順で、昔に借りた大口から捨てていた）
        keep = sorted(known.items(), key=lambda kv: (-debt.get(kv[0], float("inf")), -kv[1]))[:MAX_BORROWERS]
        state["borrowers"] = dict(keep)
    return fresh


def shortfalls(state):
    """getAccountLiquidity で shortfall > 0 の借り手 [(addr, shortfall)]（大きい順）。"""
    bs = list(state.get("borrowers", {}))
    out = []
    res = multicall([(COMPTROLLER, S_LIQUIDITY + addr_word(b)) for b in bs])
    for b, (ok, ret) in zip(bs, res):
        if ok and len(ret) >= 96:
            err, _liq, sf = decode(["uint256", "uint256", "uint256"], ret[:96])
            if err == 0:
                PIN["read"].add(b)
            if err == 0 and sf > 0:
                out.append((b, sf))
    return sorted(out, key=lambda x: -x[1])


def note_debts(state, res, now):
    """見えている借金の合計（ドル。最後に利息を足した時の値）を少しずつ数える。市場全体の借金と比べて、知らない借り手がどれだけ居るかを見るため。
    DEBT_EVERY_SEC に 1 回。まだ読んでいない人が居る間は DEBT_BATCHES 組まで続けて読み（DEBT_BUDGET_SEC で切る）、居なければ 1 組だけ読んで 1 周ずつ。
    試算の後に呼び、失敗しても回を止めない（読めた組の分は残る）。
    12-27：値段か残高が欠けた人は後ろへ回し、DEBT_WAIT_SEC 後に聞き直す（前は先頭の組が読めないと、次の回も同じ組で止まった）。"""
    debt, known, ms = state.setdefault("debt", {}), state.get("borrowers", {}), list(state["markets"])
    if now - state.get("debt_t", 0) >= DEBT_EVERY_SEC and ms:
        state["debt_t"] = now
        for b in [b for b in debt if b not in known]:
            debt.pop(b)
        miss = state["debt_miss"] = {b: u for b, u in state.get("debt_miss", {}).items() if b in known}
        n = max(1, MC_CHUNK // len(ms) - 1)
        start = time.time()
        try:
            for i in range(DEBT_BATCHES):
                todo = ([b for b in known if b not in debt and b not in miss] + [b for b, u in miss.items() if u <= now])[:n]
                if i and (not todo or time.time() - start > DEBT_BUDGET_SEC):
                    break
                if not todo and debt:
                    ks, at = list(debt), state.get("debt_at", 0) % len(debt)
                    todo = ks[at:at + n]
                    state["debt_at"] = at + len(todo)
                if not read_debts(state, ms, todo, now):      # 1 人も読めなければ、その回は続けない
                    break
        except Exception as e:  # noqa: BLE001
            res["debt_error"] = str(e)[:120]
    res["small_dropped"] = state.get("small_dropped", 0)
    res["debts_unread"] = sum(1 for b in known if b not in debt)
    res["debts_known"], res["debt_total_usd"] = len(debt), round(sum(debt.values()), 2)


def read_debts(state, ms, todo, now):
    """todo の人の借金を 1 回のまとめ読みで読み、state に入れる。→ 読めた人数。値段か残高が欠けた人は、前の額より下げない（欠けた分を 0 と数えない）"""
    debt, known, miss, done = state["debt"], state["borrowers"], state["debt_miss"], 0
    got = multicall([(state["oracle"], S_PRICE + addr_word(m)) for m in ms] + [(m, S_DEBT + addr_word(b)) for b in todo for m in ms])
    px = [int.from_bytes(r[:32], "big") if ok and len(r) >= 32 else 0 for ok, r in got[:len(ms)]]
    for i, b in enumerate(todo):
        rows = got[(i + 1) * len(ms):(i + 2) * len(ms)]
        got_b = [(int.from_bytes(r[:32], "big"), p) for (ok, r), p in zip(rows, px) if ok and len(r) >= 32]
        owed = round(sum(usd(x, p) for x, p in got_b), 2)
        miss.pop(b, None)
        if len(got_b) < len(ms) or not all(p for x, p in got_b if x):
            miss[b] = now + DEBT_WAIT_SEC
            if owed > debt.get(b, 0):
                debt[b] = owed
            continue
        done += 1
        debt[b] = owed
        # 借金の合計が最小の返済に届かない人は清算の対象にならない。見張りから外して毎回の読み取りを減らす（また借りれば新しい側のログで戻る）
        # 12-27：値段は、その人が借りている市場の分だけ確かめる（前は、どこか 1 つの市場の値段が 0 だと誰も外れなかった）
        if owed < MIN_REPAY_USD and known[b] < state.get("fwd", 0) - KEEP_BLOCKS:
            known.pop(b)
            debt.pop(b)
            state["small_dropped"] = state.get("small_dropped", 0) + 1
    return done


def positions_of(state, borrower):
    ret = call(COMPTROLLER, S_ASSETS + addr_word(borrower))
    ms = [m.lower() for m in decode(["address[]"], ret)[0] if m.lower() in state["markets"]]
    res = multicall([(m, S_SNAP + addr_word(borrower)) for m in ms]
                    + [(state["oracle"], S_PRICE + addr_word(m)) for m in ms]
                    + [(m, S_CASH) for m in ms])
    out = []
    for i, m in enumerate(ms):
        oks, rs = res[i]
        okp, rp = res[len(ms) + i]
        if not (oks and len(rs) >= 128 and okp and len(rp) >= 32):
            continue
        err, bal, borrow, rate = decode(["uint256", "uint256", "uint256", "uint256"], rs[:128])
        if err != 0:
            continue
        okc, rc = res[2 * len(ms) + i]
        p = {"m": m, "bal": bal, "borrow": borrow, "rate": rate, "price": int.from_bytes(rp[:32], "big")}
        if okc and len(rc) >= 32:
            p["cash"] = int.from_bytes(rc[:32], "big")
        out.append(p)
    return out


def eth_price(state):
    """ETH のドル価格（WETH を裏付けにする市場のオラクル価格）。取れなければ 0。"""
    for m, u in state["markets"].items():
        if u == WETH.lower():
            p = int.from_bytes(call(state["oracle"], S_PRICE + addr_word(m))[:32], "big") / 1e18
            return p if 100 < p < 100000 else 0.0
    return 0.0


def simulate(state, borrower, pair, now, deadline, reverts):
    """本番と同じ取引を eth_call。→ 最良の {src, route, repay, profit}（全部リバートなら None）"""
    coll_u, debt_u = state["markets"][pair["m_coll"]], state["markets"][pair["m_debt"]]
    routes = routes_for(state, coll_u, debt_u, now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    best = None
    override = dry_override()
    for src in SRCS:
        for route in routes:
            for num, den in SIZES:
                if time.time() > deadline:
                    return best
                repay = pair["repay"] * num // den
                if repay <= 0:
                    continue
                data = liq_data(src, pair["m_debt"], pair["m_coll"], borrower, repay, route)
                try:
                    profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override, gas=SIM_GAS))[0]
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


def release_cash_wait(state, skip, res):
    """12-18 16:30 profit-fix：現金不足で塵になった借り手は、担保の市場の現金が MIN_REPAY_USD 分以上戻ったら飛ばすのをやめる。
    前は 6 時間飛ばしていたので、現金が戻った間に他者が取った（24h で 0xceb3fe7e が cbBTC 担保を +10.93 ドル、>=60s）。
    07:20 の現金の上限のあと、機会は 9 時間で 1,183→1,187、dust_skipped 2,410→2,955。"""
    cw = {b: v for b, v in state.get("cash_wait", {}).items() if b in skip}
    state["cash_wait"] = cw
    if not cw:
        return
    ms = sorted({v[0] for v in cw.values()})
    try:
        rs = multicall([(m, S_CASH) for m in ms])
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "cash_wait:" + str(e)[:120])
        return
    now_cash = {m: int.from_bytes(r[:32], "big") for m, (ok, r) in zip(ms, rs) if ok and len(r) >= 32}
    n = 0
    for b, (m, cash0, price) in list(cw.items()):
        if m in now_cash and usd(now_cash[m] - cash0, price) >= MIN_REPAY_USD:
            skip.pop(b, None)
            cw.pop(b, None)
            n += 1
    res["cash_released"] = n
    res["cash_waiting"] = len(cw)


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


def ask_ok(state, eps, user, now):
    """この借り手の依頼を（もう一度）出すか。12-25：前は同じ機会に 1 回だけだった。送る係は 1 本送ると、同じチェーンの結果待ちと 60 秒の間隔で
    残りの依頼を捨てるので、同時に割れた 2 人目からは二度と送られなかった（一時的な読み取りの失敗で捨てられた依頼も同じ）。
    割れたままで試算がプラスの間だけ、ASK_GAP 秒ごとに ASK_MAX 回まで出し直す。送る直前の試算・閉じ込めの確認・間隔・金額の上限は送る係が今までどおり守る。"""
    asked = state.setdefault("asked", {})
    for u in [u for u in asked if u not in eps]:      # 終わった機会（と、初めて見る機会）は数え直す
        asked.pop(u)
    t, n = asked.get(user, (0, 0))
    if n >= ASK_MAX or now - t < ASK_GAP:
        return False
    asked[user] = [int(now), n + 1]
    return True


def _step(state, res):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    head = int(rpc("eth_blockNumber", []), 16)
    PIN["block"] = hex(head)
    try:
        load_markets(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "Comptroller の市場が読めない・一致しない")
        res["errors"] += 1
        return
    known_before = set(state.get("borrowers", {}))
    parts = {"markets": round(time.time() - t0, 2)}     # 12-19 18:20：1 回 58〜93 秒（30 秒おきの倍以上）がどこで掛かっているかを出す
    t1 = time.time()
    fresh = scan(state, head, res)
    race = judge_races(state, fresh, known_before, res)
    parts["logs"] = round(time.time() - t1, 2)
    t1 = time.time()
    short = shortfalls(state)
    parts["accounts"] = round(time.time() - t1, 2)
    eps = state.setdefault("episodes", {})
    short_set = {b for b, _ in short}
    for b in [b for b in eps if b not in short_set and (b in PIN["read"] or b not in state["borrowers"])]:      # 12-27：健全度を読めなかっただけの人は消さない（同じ機会を二度数えていた）
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    eth_usd = eth_price(state) if short else 0.0
    gas_price = int(rpc("eth_gasPrice", []), 16) if short else 0
    cands, revert_detail, positive_now = [], {}, 0
    # 不良債権や塵の借り手が毎回の枠を埋めないよう、だめだった借り手はしばらく飛ばす
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in short_set}
    state["skip"] = skip
    t1 = time.time()
    release_cash_wait(state, skip, res)
    parts["cash_wait"] = round(time.time() - t1, 2)
    t1 = time.time()
    asked = state.get("asked", {})
    # 12-29：通信の失敗だけで決まらない人は、休ませずに列の後ろへ回す（毎回失敗する人が枠を占めて、ほかの人に順番が来なかった）
    tried = state["tried"] = {b: t for b, t in state.get("tried", {}).items() if 0 <= t0 - t < 1800}
    todo = sorted(((b, sf) for b, sf in short if b not in skip), key=lambda x: max(asked.get(x[0], [0])[0], tried.get(x[0], 0)))[:MAX_CANDIDATES]      # まだ頼んでいない人・頼んでから長い人が先
    for borrower, sf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        blocked = {m for m, u in state.setdefault("redeem_block", {}).items() if u > t0}
        try:
            positions = positions_of(state, borrower)
            pair = pick_pair(positions, state["cf"], state["inc"], exclude=blocked)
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
            if pair.get("cash_capped"):
                # 借り手は小さくない。担保の市場の現金が戻ったら（release_cash_wait）すぐ見直す
                state.setdefault("cash_wait", {})[borrower] = [pair["m_coll"], pair["cash"], pair["coll_price"]]
            continue
        if eth_usd <= 0 or gas_price <= 0:      # 12-27：ガス単価 0 は読み違い（費用 0 の黒字にしない）
            fail(res, "price_unreliable", "ETH の価格かガス単価が取れない")
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            best = simulate(state, borrower, pair, t0, deadline, reverts)
            if best is None and any(n.startswith("RedeemFailed") for _, n in reverts):
                # 担保の引き出しで取り消された → その担保の市場を 30 分外し、同じ借り手の別の担保で 1 回だけ試す
                state["redeem_block"][pair["m_coll"]] = t0 + REDEEM_BLOCK_SEC
                alt = pick_pair(positions, state["cf"], state["inc"], exclude=blocked | {pair["m_coll"]})
                if alt and alt["repay_usd"] >= MIN_REPAY_USD:
                    pair = alt
                    best = simulate(state, borrower, pair, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            tried[borrower] = t0
            continue
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
            # 12-18 05:00：担保の市場ごとの失敗の累計（どの市場で・なぜ取り消されるかを数字で見る）
            rk = pair["m_coll"][:10] + ":" + name
            rt = state.setdefault("revert_totals", {})
            rt[rk] = rt.get(rk, 0) + 1
        c = {"borrower": borrower, "shortfall_usd": round(sf / 1e18, 4), "m_debt": pair["m_debt"], "m_coll": pair["m_coll"],
             "repay_usd": pair["repay_usd"], "block": head}
        if best is None:
            kinds = [k for k, _ in reverts] or ["sim_revert_protocol"]
            top = max(set(kinds), key=kinds.count)
            fail(res, top)
            c["result"] = top
            cands.append(c)
            # 12-27：1 本も答えが出ていない（中継の失敗・時間切れ）なら休ませない。前は「取れない」と同じ 30 分の休みにしていた
            if any(not k.startswith("rpc_") for k, _ in reverts):
                skip[borrower] = t0 + SKIP_FAIL_SEC
            else:
                tried[borrower] = t0
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd, cost, net = net_usd(best["profit"], pair["debt_price"], gas, gas_price, eth_usd)
        c.update({"result": "sim_ok", "src": best["src"], "hops": len(best["route"]), "profit_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[borrower] = t0 + SKIP_FAIL_SEC
            continue
        if net < MIN_NET_USD:        # 残りが塵（相手の塵は 1 件 約 2 セント）→ 依頼を出さない・プラスに数えない
            fail(res, "dust_skipped")
            c["result"] = "dust_net"
            skip[borrower] = t0 + SKIP_FAIL_SEC
            continue
        cash_ok = state["markets"][pair["m_debt"]].lower() in [x.lower() for x in CASH]
        c["cash_ok"] = cash_ok
        if not cash_ok:              # 利益が DAI・WBTC・wstETH などで残る組は、paper では数えるが依頼は出さない
            res["non_cash_no_intent"] = res.get("non_cash_no_intent", 0) + 1
        positive_now += 1
        # 12-17 00:00 オーナー指示：本番の依頼。送り先は送る係（live/ai_live.py）がデプロイした契約に決まる。
        # minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方（それ未満なら契約が取り消す。12-18 P69）
        if cash_ok and ask_ok(state, eps, borrower, t0):      # 利益が CASH で残る組だけ
          res.setdefault("intents", []).append({
            "chain": CHAIN, "why": f"{borrower[:10]} 純益 {net:.4f} ドル",
            "data": "0x" + liq_data(best["src"], pair["m_debt"], pair["m_coll"], borrower, best["repay"], best["route"],
                                    min_profit_floor(best["profit"], p_usd, cost)).hex()})
        if borrower not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[borrower] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        if res.get("intents"):      # 12-25：残りの人の試算を待たずに送る係へ渡す（残りは次の回が先に見る）
            break
    if not todo:
        fail(res, "no_opportunity")
    parts["candidates"] = round(time.time() - t1, 2)
    note_debts(state, res, t0)
    by = state.get("liquidators", {})
    res.update({
        "sec_parts": parts,
        "head": head, "markets": len(state["markets"]), "markets_skipped": state.get("markets_skipped", 0),
        "evidence_markets_match": [t for t in EVIDENCE_TARGETS if t in state["markets"]],
        "borrowers": len(state.get("borrowers", {})), "shortfall_accounts": len(short), "skipped_accounts": len(short) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "back_rest_until": int(state.get("back_rest_until", 0)), "back_rest_n": state.get("back_rest_n", 0)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": by.get(EARNER, 0) + by.get(EARNER_CONTRACT, 0),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": revert_detail,
        "revert_totals": dict(sorted(state.get("revert_totals", {}).items(), key=lambda x: -x[1])[:15]),
        "eth_usd": round(eth_usd, 2), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
    })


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


# CForkLiquidator の実行後バイトコード（contracts/src/CForkLiquidator.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/test_fb_liq_moonwell_base.py が forge build の結果と一致することを確かめる）。
RUNTIME = "0x608060405260043610610087575f3560e01c80638da5cb5b116100575780638da5cb5b1461013d578063a03e4bc31461015b578063c5f40d4d1461017a578063d8fbc833146101a7578063fa461e33146101c6575f80fd5b80631b11d0ff146100925780632cebdeb2146100c657806331f57072146100fd5780637a4e4ecf1461011e575f80fd5b3661008e57005b5f80fd5b34801561009d575f80fd5b506100b16100ac366004611367565b6101e5565b60405190151581526020015b60405180910390f35b3480156100d1575f80fd5b506003546100e5906001600160a01b031681565b6040516001600160a01b0390911681526020016100bd565b348015610108575f80fd5b5061011c6101173660046113de565b610258565b005b348015610129575f80fd5b5061011c610138366004611426565b6102a4565b348015610148575f80fd5b505f546100e5906001600160a01b031681565b348015610166575f80fd5b506002546100e5906001600160a01b031681565b348015610185575f80fd5b50610199610194366004611465565b6102e9565b6040519081526020016100bd565b3480156101b2575f80fd5b506001546100e5906001600160a01b031681565b3480156101d1575f80fd5b5061011c6101e036600461152d565b6106cc565b6002545f906001600160a01b03163314158061020a57506001600160a01b0384163014155b806102185750600454600114155b1561023657604051630d84beff60e31b815260040160405180910390fd5b61024b866102448782611590565b858561074c565b5060019695505050505050565b6001546001600160a01b0316331415806102755750600454600114155b1561029357604051630d84beff60e31b815260040160405180910390fd5b61029f8384848461074c565b505050565b5f546001600160a01b031633146102ce576040516330cd747160e01b815260040160405180910390fd5b5f546102e59083906001600160a01b031683610b90565b5050565b5f80546001600160a01b03163314610314576040516330cd747160e01b815260040160405180910390fd5b6004541561033557604051633ef3337560e01b815260040160405180910390fd5b60038311156103575760405163c4c321d160e01b815260040160405180910390fd5b5f886001600160a01b0316636f307dc36040518163ffffffff1660e01b8152600401602060405180830381865afa158015610394573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103b891906115a9565b9050831580159061040e57506001600160a01b03811685856103db6001826115cb565b8181106103ea576103ea6115de565b905060600201604001602081019061040291906115f2565b6001600160a01b031614155b1561042c5760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610479573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061049d919061160d565b90505f828b8b8b8a8a6040516020016104bb96959493929190611624565b60405160208183030381529060405290508b60ff165f0361053c5760015460405163701195a160e11b81526001600160a01b039091169063e0232b429061050a9086908c908690600401611714565b5f604051808303815f87803b158015610521575f80fd5b505af1158015610533573d5f803e3d5ffd5b50505050610598565b8b60ff1660010361057f576002546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c9061050a90309087908d9087905f90600401611743565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa1580156105dc573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610600919061160d565b905082811161060f575f610619565b61061983826115cb565b94508585101561064b5760405163c7cdcdad60e01b815260048101869052602481018790526044015b60405180910390fd5b5f600455801561066c575f5461066c9085906001600160a01b031683610b90565b604080516001600160a01b038e811682528d81166020830152918101879052908b16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a25050505098975050505050505050565b6005546001600160a01b0316331415806106ef57506005546001600160a01b0316155b806106fd5750600454600114155b1561071b57604051630d84beff60e31b815260040160405180910390fd5b5f808513610729578361072b565b845b600654909150610745906001600160a01b03163383610b90565b5050505050565b5f8080808061075d868801886117f9565b9450945094509450945061077285858b610c75565b604051637af1e23160e11b81526001600160a01b038381166004830152602482018b905284811660448301525f919086169063f5e3c462906064016020604051808303815f875af11580156107c9573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107ed919061160d565b9050801561081157604051631fc9a2c360e21b815260048101829052602401610642565b61081c86865f610c75565b6040516370a0823160e01b81523060048201526001600160a01b0385169063db006a759082906370a0823190602401602060405180830381865afa158015610866573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061088a919061160d565b6040518263ffffffff1660e01b81526004016108a891815260200190565b6020604051808303815f875af11580156108c4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108e8919061160d565b9050801561090c5760405163eeddaac560e01b815260048101829052602401610642565b47156109775760035f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b15801561095f575f80fd5b505af1158015610971573d5f803e3d5ffd5b50505050505b5f846001600160a01b0316636f307dc36040518163ffffffff1660e01b8152600401602060405180830381865afa1580156109b4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109d891906115a9565b905082515f1480156109fc5750866001600160a01b0316816001600160a01b031614155b15610a1a5760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610a5e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a82919061160d565b90505f5b8451811015610ae057610ab3858281518110610aa457610aa46115de565b60200260200101518484610e28565b9150848181518110610ac757610ac76115de565b6020908102919091010151604001519250600101610a86565b506040516370a0823160e01b81523060048201525f906001600160a01b038a16906370a0823190602401602060405180830381865afa158015610b25573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b49919061160d565b90508b811015610b765760405163ba0e3cc360e01b815260048101829052602481018d9052604401610642565b610b8189338e610c75565b50505050505050505050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610beb919061192b565b5f604051808303815f865af19150503d805f8114610c24576040519150601f19603f3d011682016040523d82523d5f602084013e610c29565b606091505b5091509150811580610c575750805115801590610c57575080806020019051810190610c559190611946565b155b1561074557604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610cce9161192b565b5f604051808303815f865af19150503d805f8114610d07576040519150601f19603f3d011682016040523d82523d5f602084013e610d0c565b606091505b5091509150811580610d3a5750805115801590610d3a575080806020019051810190610d389190611946565b155b15610d5857604051631fa04fcd60e11b815260040160405180910390fd5b825f03610d66575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610dbd919061192b565b5f604051808303815f865af19150503d805f8114610df6576040519150601f19603f3d011682016040523d82523d5f602084013e610dfb565b606091505b509092509050811580610c575750805115801590610c57575080806020019051810190610c559190611946565b5f811580610e4b5750826001600160a01b031684604001516001600160a01b0316145b15610e695760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610eb1573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ed5919061160d565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03611011578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb0830838781610f5c5773fffd8963efd1fc6a506488495d951d5263988d25610f63565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610fca573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610fee9190611965565b5050600580546001600160a01b031990811690915560068054909116905561128b565b856020015160ff1660010361109a5785516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a906044015b602060405180830381865afa15801561106f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611093919061160d565b92506111f3565b856020015160ff166002036110e1578551604051630ea099c160e01b8152600481018690526001600160a01b03878116602483015290911690630ea099c190604401611054565b856020015160ff166003036111da575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015611131573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611155919061199d565b50915091505f808461117a57826001600160701b0316846001600160701b031661118f565b836001600160701b0316836001600160701b03165b90925090505f6111a1896103e56119e9565b9050806111b0846103e86119e9565b6111ba9190611590565b6111c483836119e9565b6111ce9190611a00565b975050505050506111f3565b60405163c4c321d160e01b815260040160405180910390fd5b61120185875f015186610b90565b5f808261120f57845f611212565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015611272575f80fd5b505af1158015611284573d5f803e3d5ffd5b5050505050505b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa1580156112d3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112f7919061160d565b61130191906115cb565b9695505050505050565b6001600160a01b038116811461131f575f80fd5b50565b5f8083601f840112611332575f80fd5b50813567ffffffffffffffff811115611349575f80fd5b602083019150836020828501011115611360575f80fd5b9250929050565b5f805f805f8060a0878903121561137c575f80fd5b86356113878161130b565b9550602087013594506040870135935060608701356113a58161130b565b9250608087013567ffffffffffffffff8111156113c0575f80fd5b6113cc89828a01611322565b979a9699509497509295939492505050565b5f805f604084860312156113f0575f80fd5b83359250602084013567ffffffffffffffff81111561140d575f80fd5b61141986828701611322565b9497909650939450505050565b5f8060408385031215611437575f80fd5b82356114428161130b565b946020939093013593505050565b803560ff81168114611460575f80fd5b919050565b5f805f805f805f8060e0898b03121561147c575f80fd5b61148589611450565b975060208901356114958161130b565b965060408901356114a58161130b565b955060608901356114b58161130b565b94506080890135935060a089013567ffffffffffffffff808211156114d8575f80fd5b818b0191508b601f8301126114eb575f80fd5b8135818111156114f9575f80fd5b8c602060608302850101111561150d575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b5f805f8060608587031215611540575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611564575f80fd5b61157087828801611322565b95989497509550505050565b634e487b7160e01b5f52601160045260245ffd5b808201808211156115a3576115a361157c565b92915050565b5f602082840312156115b9575f80fd5b81516115c48161130b565b9392505050565b818103818111156115a3576115a361157c565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611602575f80fd5b81356115c48161130b565b5f6020828403121561161d575f80fd5b5051919050565b5f60a0820160018060a01b03808a1684526020818a1660208601526040828a1660408701526060838a16606088015260a060808801528488865260c0880190508995505f5b898110156116b557863561167c8161130b565b8616825260ff61168d888701611450565b16858301528387013561169f8161130b565b8616828501529582019590820190600101611669565b509d9c50505050505050505050505050565b5f5b838110156116e15781810151838201526020016116c9565b50505f910152565b5f81518084526117008160208601602086016116c7565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f61173a60608301846116e9565b95945050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611775908301856116e9565b905061ffff831660808301529695505050505050565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff811182821017156117c2576117c261178b565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156117f1576117f161178b565b604052919050565b5f805f805f60a0868803121561180d575f80fd5b85356118188161130b565b94506020868101356118298161130b565b945060408781013561183a8161130b565b945060608881013561184b8161130b565b9450608089013567ffffffffffffffff80821115611867575f80fd5b818b0191508b601f83011261187a575f80fd5b81358181111561188c5761188c61178b565b61189a868260051b016117c8565b8181528681019250606090910283018601908d8211156118b8575f80fd5b928601925b818410156119175784848f0312156118d3575f80fd5b6118db61179f565b84356118e68161130b565b81526118f3858901611450565b88820152868501356119048161130b565b81880152835292840192918601916118bd565b809750505050505050509295509295909350565b5f825161193c8184602087016116c7565b9190910192915050565b5f60208284031215611956575f80fd5b815180151581146115c4575f80fd5b5f8060408385031215611976575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611460575f80fd5b5f805f606084860312156119af575f80fd5b6119b884611987565b92506119c660208501611987565b9150604084015163ffffffff811681146119de575f80fd5b809150509250925092565b80820281158282048414176115a3576115a361157c565b5f82611a1a57634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220a75e360dc5225931adfb552bc825739d5d25b24b7ce49ae31758bf7bdd14456164736f6c63430008180033"

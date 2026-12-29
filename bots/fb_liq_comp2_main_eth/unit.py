"""fb_liq_comp2_main_eth：Ethereum の Compound v2 本家（Comptroller 0x3d9819210a31b4961b30ef54be2aed79b9c9cd3b、市場 20 個、借金 約 866 万ドル）の清算を、
元手なしの 1 取引で取る単位。本番で送るのと同じ取引の eth_call で試算する。paper。

作り手：earner-pc（Claude Opus 5.6、2026-12-25）。鍵なし・送信なし。送るのは live/ai_live.py だけ（非公開の口だけ）。コードは bots/fb_liq_moonwell_op の写し（チェーンの定数・cETH・相手だけ変えた）。
なぜ：この市場を見る単位が 0 本だった（12-18 に「静かな日のプラス 0」で止めた fb_liq_comp2_eth_de2a だけ。しかも見ていたのは別の Comptroller の小さい市場）。
まねた相手：契約 0xfe6e8f41f37e5ae914e830637260d4f222cb91b4（送り主 0x3b1d9c7f9cf8568af1c4aa8c2723fe008be1f97c）
  取引 0x86d8c1e5f88be653475adc90ab9eb74a24930d1f4b6ab4f49dd1cbb38ffb5258（ブロック 26,559,894、番目 28）：借り手 0x63f82739895035809a493e81e69c7c8244b04a79 の cDAI の借金 5,965.5 DAI を
  Uniswap のプールから先に受け取って返し、cETH 担保を ETH に戻して売る。送り主の ETH の残高は +0.06376（ガス 0.0604 ETH を払った後。約 99 ドル）。借り手は 2 ブロック前（26,559,892）にはもう割れていた。
期待値：小さい（値下がりの日に 1 件 数ドル〜数十ドル）。上の 1 件は、うちの手順を 1 つ前のブロック 26,559,893 の状態で試算して +214.56 DAI（ガスの前。未実現）。ブロック 26,545,001〜26,594,999（約 7 日。12-05 ごろの急落を含む）で清算 525 件、直近の 5 万ブロックは 20 件・清算者は合わせて 23 者。
  返済 100 ドル以上は 80 件。大きい順の 18 件のうち、1 つ前のブロックでもう割れていたのは 3 件だけ（残り 15 件は値段の更新と同じブロックで取られ、間に合わない）。
  その 3 件の勝者の手残りは +99 ドル・+4 ドル・−66 ドル（ETH の残高の差。3 つ目は別の番地に WBTC 0.0087 枚が渡り、差し引き 約 0）。
うまくいっている印：shortfall_accounts が増えた回に sim_positive_step が出る。race_cum の won_race が増える。
だめな印：third_party_liqs が出たのに unknown ばかり（借り手を知らない。さかのぼりの途中）。lost_race ばかり（同じブロックで取られている）。
待っている出来事：値下がりの日（最後は 12-05 ごろ、ブロック 26,558,448〜26,564,112）と、利息で割れる人。
一度きり：いいえ。
やること（1 回 = 30 秒ごと）：
  1. Comptroller.getAllMarkets() で市場を読む（各 cToken の comptroller() が一致するものだけ）。cETH は underlying() が無いので WETH とみなし、担保にだけ使う（ETH の借金は扱わない）。
  2. Borrow・LiquidateBorrow（indexed なし・data から読む）のログで借り手を集める（新しい側へ進む＋古い側へさかのぼる）。
  3. getAccountLiquidity で shortfall > 0 の借り手を見つけ、借入が最大の市場・担保が最大の市場を選ぶ。
  4. CompoundV2Liquidator（live/Contract.sol、未デプロイ）の実行後バイトコードを state override で仮のアドレスに置き、liquidate(...) を eth_call する。
     ＝ Morpho / Aave v3 で借りる → liquidateBorrow → redeem（ETH は WETH に包む）→ プール直で換金 → 返す。
  5. ガス後プラスなら sim_positive_step（同じ機会は 1 回だけ）と依頼（intents）。最低利益に届かなければ取引の全部が取り消し。
  6. 他人の清算と見比べて won_race / lost_race / unknown を記録する。
値段の係の数字だけでプラスと数えない：12-05 の WBTC 担保の 1 件は、係の値段が DEX より 約 6% 高いままで、割れてから 30 分だれも取らなかった（売ると残らない）。試算は DEX で売り切った額で数える。
割り込み（サンドイッチ・フロントラン）はしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30    # runner の最短

ENABLED = True
NAME = "fb_liq_comp2_main_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

# Compound v2 本家の Comptroller（市場 20 個。12-25 に公開ノードで getAllMarkets・getCash・totalBorrows を読んだ）。起動のたびにオンチェーンで確かめる
# （getAllMarkets が空・各 mToken の comptroller() が違う → fail_kind の market_config_bad で止まる）。
COMPTROLLER = "0x3d9819210a31b4961b30ef54be2aed79b9c9cd3b"
CETH = "0x4ddc2d193948926d02f9b1fe9e1daa0718270ed5"          # 中身が ETH そのもの。underlying() が無いので WETH とみなす。担保にだけ使う
# まねた相手と、その仲間のノート（notes/earners/base-0x7094b06e・base-0x075a5571）の呼び出し先。市場の一覧に入っているかを毎回出す。
EARNER = "0x3b1d9c7f9cf8568af1c4aa8c2723fe008be1f97c"
EARNER_CONTRACT = "0xfe6e8f41f37e5ae914e830637260d4f222cb91b4"
EVIDENCE_TARGETS = ("0x5d3a536e4d6dbd6114cc1ead35777bab948e3643", "0x39aa39c021dfbae8fac545936693ac917d5e7563")

MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"      # Morpho Blue。flashLoan は手数料なし（src 0）
AAVE_POOL = "0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2"   # Aave v3 の Pool。flashLoanSimple（src 1）
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
# プールを探す工場（liq_morpho_base と同じ。種類：0=集中流動性、1=Aerodrome 旧プール、2=Aero 新プール、3=Uniswap v2）
UNI_V3_FACTORY = "0x1F98431c8aD98523631AE4a59f267346ea31F984"
UNI_V3_FEES = (100, 500, 3000, 10000)
CL_FACTORIES = ()   # Ethereum には無い
CL_TICKS = (1, 10, 50, 100, 200, 2000)
AERO_V2_FACTORY = ""   # Ethereum には無い
AERO_NEW_FACTORIES = ()
UNI_V2_FACTORY = "0x5c69bee701ef814a2b6a3edd4b1652cb9cc5aa6f"

DRY_ADDR = "0x00000000000000000000000000000000000fb1a5"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（鍵は無い。eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

MARKETS_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
LOG_CHUNK = 2000
FWD_CHUNKS = 5            # 新しい側：1 回に最大 1 万ブロック
BACK_CHUNKS = 4           # 古い側：1 回に BACK_CHUNK ×4 ブロックずつさかのぼる
BACK_CHUNK, BACK_CHUNK_MIN = 20_000, 2000    # 古い側の幅。広すぎると断られたら半分にする
BACK_MAX = 19_300_000      # Compound v2 の始まり（ブロック 7,710,000 ごろ）まで。古くから借りている人を知らないと取り逃す（fb_liq_moonwell_op の 12-24 の例）
HOT_SHARE = 0.10          # 余裕（ドル）が借金のこの割合より小さい人は毎回読む
HOT_ROOM_USD = 500.0      # 借金がまだ分からない人は、余裕がこれより小さい時だけ毎回読む
SWEEP_CHUNKS = 1          # ほかの人は 1 回にこの数のまとめ読みずつ、順ぐりに読む
FWD_START = 3000          # 初回は 3,000 ブロック前から
MAX_BORROWERS = 20_000    # 12-24：4,000 → 20,000。超えたら借金の小さい人から外す（12-27。前は古い借り手から捨てていた）
MC_CHUNK = 150
ASK_GAP, ASK_MAX = 30, 10  # 割れたままの人の依頼を出し直す間隔（秒）と、同じ機会の回数の上限（空振りのガス代を抑える）
MAX_CANDIDATES = 8        # 1 回に試算する借り手の数
MAX_ROUTES = 8
SIZES = ((1, 1), (1, 2), (1, 5), (1, 10))
SIM_GAS = 3_000_000          # 12-18：試算 1 回のガス上限（中継の既定 1,000 万で「重すぎる」と断られていた。清算＋換金は 100 万前後）
REDEEM_BLOCK_SEC = 1800      # 12-18：担保の引き出し（redeem）が失敗した市場は 30 分外し、別の担保の市場で試す   # 返済額：上限の全部・半分・2 割・1 割（12-17 小口を足す）
MIN_REPAY_USD = 20.0      # これ未満は試算しない（取り分は返済の 約 5%＝1 ドル。ガスが 0.1 gwei でも 0.1 ドル、混んだ日は赤字）
STEP_BUDGET_SEC = 150
SKIP_DUST_SEC = 6 * 3600  # 塵・価格なしの借り手を次に見るまで
SKIP_FAIL_SEC = 1800      # 試算が全部リバート・ガス後マイナスだった借り手を次に見るまで
GAS_FALLBACK = 900_000    # eth_estimateGas が使えないときの見積もり
L1_FEE_USD = 0.0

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
                                                      slot(2): word(AAVE_POOL), slot(3): word(WETH), slot(7): word(CETH)}}}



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
    debts = [p for p in positions if p["borrow"] > 0 and p["price"] > 0 and p["m"] != CETH]      # ETH の借金は返せない（契約が扱わない）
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
    for st in (False, True) if AERO_V2_FACTORY else ():
        out.append((AERO_V2_FACTORY, S_AEROPOOL + ab + encode(["bool"], [st]), 1))
    for fac in AERO_NEW_FACTORIES:
        out.append((fac, S_NEWPOOL + ab, 2))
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
    12-24（fb_liq_moonwell_base の同じ直しの写し）：前は工場の順（Uniswap v3 の手数料の小さい順 → Slipstream → Velodrome）で
    先頭を取っていたので、深いプールが外れていた（OP → USDC：いちばん深い道 10,565 → 51,893 ドル。wstETH → USDC：16,951 → 24,542。
    notes/fb/2026-12-24-1045-moonwell-op-deep-routes.md）。"""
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
    """担保の資産 → 借入の資産のルート候補。直のプール（深い順）、そのあと WETH・USDC 経由の 2 段（深い順）。
    2 段の道は、経由する通貨ごとにいちばん深い組から 1 本ずつ順に入れる（1 つの経由だけで枠を使い切らない）。"""
    if coll.lower() == debt.lower():
        return [[]]
    direct = [[[p, k, debt]] for p, k in deep_first(direct_pools(coll, debt), debt)]
    routes = direct[:DIRECT_KEEP]
    per_mid = []
    for mid in (WETH, USDC):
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
    res = multicall([(m, S_COMPTROLLER) for m in ms] + [(COMPTROLLER, S_ORACLE) if m == CETH else (m, S_UNDERLYING) for m in ms]      # cETH に underlying() を聞くとガスを食い尽くすことがある
                    + [(COMPTROLLER, S_CF), (COMPTROLLER, S_INC), (COMPTROLLER, S_ORACLE)])
    n = len(ms)
    markets, skipped = {}, 0
    for i, m in enumerate(ms):
        okc, rc = res[i]
        oku, ru = res[n + i]
        if not (okc and len(rc) >= 32 and word_addr(rc[:32]) == COMPTROLLER.lower() and oku and len(ru) >= 32):
            skipped += 1
            continue
        markets[m] = WETH if m == CETH else word_addr(ru[:32])
    tail = res[2 * n:]
    if not markets or not all(ok and len(r) >= 32 for ok, r in tail):
        raise ValueError("market_config_bad")
    state["markets"] = markets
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


# 12-20 オーナー指示「全ての bot が同じブロックに届くように」：本番の単位は新しいブロックごとに動く（runner の fast）。
# 借り手の種。12-25 11:15、依頼 earner-pc-20261225-1050-comp2-main-borrowers-p1・p2 の答え（Borrow のログ。480 区間のうち 231 区間が読めた）のうち、いま借金 50 ドル以上の 28 人・約 184 万ドル。
# 新しい借り入れは 2,400 万ブロックより前で止まっているので、直近からのさかのぼりだけでは何時間も見えない
SEED = (
    "0x73dc936eb57cc024f2a21c2ba3549e7328baa3f1", "0x970014692673c12f735103f58f2c683e1f45bf51", "0x22da378980c493d101ce057e3c9a9126b3b80a0e",
    "0x9a568bfeb8cb19e4bafcb57ee69498d57d9591ca", "0x342bf4e93930b576b24df05b44dd845305d87e0d", "0x4c69939dd51fb2a265a1619677a3522fb782a8e5",
    "0x9bebc5bcea7c5fe51aaa33d25b8bc832c6feef16", "0xb35bc14eb3b326b4f8aa856d91c133a8750852c5", "0xc85793b756ccf04f2bdfed1fc3a551cad8dd340e",
    "0x06d7438cc3e810411751362efc42266ab1a27802", "0x7812b54ced140bcd19abb8a765378a4402c640e1", "0x61503239088dece13b3da0da8c07de8605274f4e",
    "0x79f74f8b96718657ab317cea3eb76e1e5e95519e", "0x2104d8ea71937b1d03d9cb3b69c00fa1bf0273ad", "0x0c907310c8570026bf2ef59a97a6d190a1e5a27e",
    "0x63f82739895035809a493e81e69c7c8244b04a79", "0x36fdfdb25d942ac1900dadd8ac38bfa8480fb5b0", "0x8aed839290acf85269e1658e68302ba0e4b8e4c3",
    "0x22b32585ce86c57f5d9487f07e3cae08b65c9548", "0x0db2f818f034d022c42d5380725aaf16fd557b7f", "0x1c742eef96bef8c63cda7b2b7d62620d42adfbbb",
    "0xb07421eecdb730794b3a7e76e54e7683c3687d8b", "0x21f836ef326abed3ebf2eac9817c9ed1022c7716", "0xfbfcc709abe8ebc1c029238eee6459d2905311a9",
    "0x95215ed0244c66b740a18da00d29496591390969", "0x489bf60a8a0d3884286816d9d1e9bc266064d5fb", "0xa98e339f5a0f135792286d481b4e23d91a667d3f",
    "0x6f11473ff193bc902f067413757ce1f6b016a13b",
)

# さかのぼり（古い借り手を増やす）は急がないので BACK_EVERY_SEC に 1 回だけにし、毎ブロックの回を短くする（前は毎回 4 秒前後）
BACK_EVERY_SEC = 30
DEBT_EVERY_SEC = 30       # 見えている借金を数える間隔（まとめ読み 1 回ずつ）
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
    seed_sig = kec("".join(SEED).encode()).hex()[:16]      # 12-27：前は人数だけを比べ、同じ人数で差し替えた種が入らなかった
    if state.get("seed_sig") != seed_sig:             # 種を足した版に替わった時に 1 回だけ入れる（動いている単位にも入る）
        for a in SEED:
            known.setdefault(a, 0)
        state["seed_sig"] = seed_sig
    if "fwd" not in state:
        state["fwd"] = max(0, head - FWD_START)
        state["back"] = state["fwd"]
        state["back_floor"] = max(0, head - BACK_MAX)
    state["back_floor"] = min(state["back_floor"], max(0, state["fwd"] - BACK_MAX))      # 前の上限で読み終わっていた分の続きを読む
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
    for _ in range(BACK_CHUNKS if back_due(state) else 0):
        to = state["back"] - 1
        width = state.get("back_chunk", BACK_CHUNK)
        frm = max(state["back_floor"], to - width + 1)
        if to < frm:
            break
        try:
            b, _liqs = parse_logs(get_logs(markets, frm, to))
        except Exception as e:  # noqa: BLE001
            kind = rpc_kind(e)
            fail(res, kind, "logs_back:" + str(e)[:120])
            if kind == "rpc_range" or "timed out" in str(e).lower():      # 時間切れも幅が広すぎる合図（12-25：同じ 2 万ブロックを頼み続け、1 回 30 秒を使っていた）
                state["back_chunk"] = max(BACK_CHUNK_MIN, width // 2)
            break
        for k, v in b.items():
            known.setdefault(k, v)
        state["back"] = frm
    if len(known) > MAX_BORROWERS:
        # 12-27：前は新しい順に残し、さかのぼりで見つけた古い人を、読む前に捨てていた。借金の大きい順に残す。借金がまだ分からない人は HOT_ROOM_USD とみなし、
        # 余裕も読んでいない人（この回のうちに読む）を先に残す。余裕が 0 の人は担保も借金も無い。並びは変えない（順ぐりに読む位置がずれるため）
        debt, room = state.get("debt", {}), state.get("room", {})
        keep = set(sorted(known, key=lambda b: (-debt.get(b, HOT_ROOM_USD if room.get(b, 1) else 0), b in room, -known[b]))[:MAX_BORROWERS])
        state["borrowers"] = {b: v for b, v in known.items() if b in keep}
    return fresh


def shortfalls(state, info=None):
    """getAccountLiquidity で shortfall > 0 の借り手 [(addr, shortfall)]（大きい順）。
    12-24：全期間の借り手を見るので、fb_liq_moonwell_base と同じ読み方にした。割れそうな人・読んだことが無い人は毎回、ほかの人は順ぐりに読む。
    借金がまだ分からない人は、余裕が HOT_ROOM_USD より小さい時だけ毎回読む。"""
    known, room, debt = state.get("borrowers", {}), state.setdefault("room", {}), state.get("debt", {})
    for b in [b for b in room if b not in known]:
        room.pop(b)
    now = time.time()
    skip = {b for b, u in state.get("skip", {}).items() if u > now and room.get(b, 0) < 0}      # 今は試さない人（塵・取り尽くした不良債権）は順ぐりで足りる
    hot = [b for b in known if b not in skip and (b not in room or room[b] < (HOT_SHARE * debt[b] if b in debt else HOT_ROOM_USD))]
    hs = set(hot)
    cold = [b for b in known if b not in hs]
    at = state.get("room_at", 0) % len(cold) if cold else 0
    more = cold[at:at + SWEEP_CHUNKS * MC_CHUNK]
    state["room_at"] = at + len(more)
    bs = hot + more
    ms = set(more)
    out = [(b, -room[b]) for b in skip if b in known and b not in ms]        # 読まない回も「不足あり」のまま扱う
    if info is not None:
        info.update({"hot": len(hot), "read_now": len(bs)})
    res = multicall([(COMPTROLLER, S_LIQUIDITY + addr_word(b)) for b in bs])
    for b, (ok, ret) in zip(bs, res):
        if ok and len(ret) >= 96:
            err, liq, sf = decode(["uint256", "uint256", "uint256"], ret[:96])
            if err == 0:
                room[b] = round((liq - sf) / 1e18, 2)
                PIN["read"].add(b)
            if err == 0 and sf > 0:
                out.append((b, sf))
    return sorted(out, key=lambda x: -x[1])


def note_debts(state, res, now):
    """見えている借金の合計（ドル。最後に利息を足した時の値）を少しずつ数える。市場全体の借金と比べて、知らない借り手がどれだけ居るかを見るため。
    DEBT_EVERY_SEC に 1 回、まとめ読み 1 回ぶんの人数だけ。まだ読んでいない人が先、そのあとは 1 周ずつ。試算の後に呼び、失敗しても回を止めない。
    12-27：値段か残高が欠けた人は、前の額より下げず（前は欠けた分を 0 と数え、大口が毎回読む組から外れた）、後ろへ回して DEBT_WAIT_SEC 後に聞き直す。"""
    debt, known, ms = state.setdefault("debt", {}), state.get("borrowers", {}), list(state["markets"])
    if now - state.get("debt_t", 0) >= DEBT_EVERY_SEC and ms:
        state["debt_t"] = now
        for b in [b for b in debt if b not in known]:
            debt.pop(b)
        miss = state["debt_miss"] = {b: u for b, u in state.get("debt_miss", {}).items() if b in known}
        n = max(1, MC_CHUNK // len(ms) - 1)
        todo = ([b for b in known if b not in debt and b not in miss] + [b for b, u in miss.items() if u <= now])[:n]
        if not todo and debt:
            ks, at = list(debt), state.get("debt_at", 0) % len(debt)
            todo = ks[at:at + n]
            state["debt_at"] = at + len(todo)
        try:
            got = multicall([(state["oracle"], S_PRICE + addr_word(m)) for m in ms] + [(m, S_DEBT + addr_word(b)) for b in todo for m in ms])
            px = [int.from_bytes(r[:32], "big") if ok and len(r) >= 32 else 0 for ok, r in got[:len(ms)]]
            for i, b in enumerate(todo):
                rows = got[(i + 1) * len(ms):(i + 2) * len(ms)]
                got_b = [(int.from_bytes(r[:32], "big"), p) for (ok, r), p in zip(rows, px) if ok and len(r) >= 32]
                owed = round(sum(usd(x, p) for x, p in got_b), 2)
                miss.pop(b, None)
                if len(got_b) == len(ms) and all(p for x, p in got_b if x):
                    debt[b] = owed
                    continue
                miss[b] = now + DEBT_WAIT_SEC
                if owed > debt.get(b, 0):
                    debt[b] = owed
        except Exception as e:  # noqa: BLE001
            res["debt_error"] = str(e)[:120]
    res["debts_known"], res["debt_total_usd"] = len(debt), round(sum(debt.values()), 2)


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
    short = shortfalls(state, res)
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
        positive_now += 1
        # 12-17 00:00 オーナー指示：本番の依頼。送り先は送る係（live/ai_live.py）がデプロイした契約に決まる。
        # minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方（それ未満なら契約が取り消す。12-18 P69）
        if ask_ok(state, eps, borrower, t0):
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
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor")},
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




# CompoundV2Liquidator の実行後バイトコード（contracts/src の写し＝live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/test_fb_liq_comp2_main_eth.py が forge build の結果と一致することを確かめる）。
RUNTIME = "0x608060405260043610610092575f3560e01c8063a03e4bc311610057578063a03e4bc314610166578063c5f40d4d14610185578063d8fbc833146101b2578063fa461e33146101d1578063fea4bc2e146101f0575f80fd5b80631b11d0ff1461009d5780632cebdeb2146100d157806331f57072146101085780637a4e4ecf146101295780638da5cb5b14610148575f80fd5b3661009957005b5f80fd5b3480156100a8575f80fd5b506100bc6100b73660046113b9565b61020f565b60405190151581526020015b60405180910390f35b3480156100dc575f80fd5b506003546100f0906001600160a01b031681565b6040516001600160a01b0390911681526020016100c8565b348015610113575f80fd5b50610127610122366004611430565b610282565b005b348015610134575f80fd5b50610127610143366004611478565b6102ce565b348015610153575f80fd5b505f546100f0906001600160a01b031681565b348015610171575f80fd5b506002546100f0906001600160a01b031681565b348015610190575f80fd5b506101a461019f3660046114b7565b610313565b6040519081526020016100c8565b3480156101bd575f80fd5b506001546100f0906001600160a01b031681565b3480156101dc575f80fd5b506101276101eb36600461157f565b6106f6565b3480156101fb575f80fd5b506007546100f0906001600160a01b031681565b6002545f906001600160a01b03163314158061023457506001600160a01b0384163014155b806102425750600454600114155b1561026057604051630d84beff60e31b815260040160405180910390fd5b6102758661026e87826115e2565b8585610776565b5060019695505050505050565b6001546001600160a01b03163314158061029f5750600454600114155b156102bd57604051630d84beff60e31b815260040160405180910390fd5b6102c983848484610776565b505050565b5f546001600160a01b031633146102f8576040516330cd747160e01b815260040160405180910390fd5b5f5461030f9083906001600160a01b031683610be2565b5050565b5f80546001600160a01b0316331461033e576040516330cd747160e01b815260040160405180910390fd5b6004541561035f57604051633ef3337560e01b815260040160405180910390fd5b60038311156103815760405163c4c321d160e01b815260040160405180910390fd5b5f886001600160a01b0316636f307dc36040518163ffffffff1660e01b8152600401602060405180830381865afa1580156103be573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103e291906115fb565b9050831580159061043857506001600160a01b038116858561040560018261161d565b81811061041457610414611630565b905060600201604001602081019061042c9190611644565b6001600160a01b031614155b156104565760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104a3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104c7919061165f565b90505f828b8b8b8a8a6040516020016104e596959493929190611676565b60405160208183030381529060405290508b60ff165f036105665760015460405163701195a160e11b81526001600160a01b039091169063e0232b42906105349086908c908690600401611766565b5f604051808303815f87803b15801561054b575f80fd5b505af115801561055d573d5f803e3d5ffd5b505050506105c2565b8b60ff166001036105a9576002546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c9061053490309087908d9087905f90600401611795565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa158015610606573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061062a919061165f565b9050828111610639575f610643565b610643838261161d565b9450858510156106755760405163c7cdcdad60e01b815260048101869052602481018790526044015b60405180910390fd5b5f6004558015610696575f546106969085906001600160a01b031683610be2565b604080516001600160a01b038e811682528d81166020830152918101879052908b16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a25050505098975050505050505050565b6005546001600160a01b03163314158061071957506005546001600160a01b0316155b806107275750600454600114155b1561074557604051630d84beff60e31b815260040160405180910390fd5b5f8085136107535783610755565b845b60065490915061076f906001600160a01b03163383610be2565b5050505050565b5f808080806107878688018861184b565b9450945094509450945061079c85858b610cc7565b604051637af1e23160e11b81526001600160a01b038381166004830152602482018b905284811660448301525f919086169063f5e3c462906064016020604051808303815f875af11580156107f3573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610817919061165f565b9050801561083b57604051631fc9a2c360e21b81526004810182905260240161066c565b61084686865f610cc7565b6040516370a0823160e01b81523060048201526001600160a01b0385169063db006a759082906370a0823190602401602060405180830381865afa158015610890573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108b4919061165f565b6040518263ffffffff1660e01b81526004016108d291815260200190565b6020604051808303815f875af11580156108ee573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610912919061165f565b905080156109365760405163eeddaac560e01b81526004810182905260240161066c565b47156109a15760035f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b158015610989575f80fd5b505af115801561099b573d5f803e3d5ffd5b50505050505b6007545f906001600160a01b03868116911614610a1d57846001600160a01b0316636f307dc36040518163ffffffff1660e01b8152600401602060405180830381865afa1580156109f4573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a1891906115fb565b610a2a565b6003546001600160a01b03165b905082515f148015610a4e5750866001600160a01b0316816001600160a01b031614155b15610a6c5760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610ab0573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ad4919061165f565b90505f5b8451811015610b3257610b05858281518110610af657610af6611630565b60200260200101518484610e7a565b9150848181518110610b1957610b19611630565b6020908102919091010151604001519250600101610ad8565b506040516370a0823160e01b81523060048201525f906001600160a01b038a16906370a0823190602401602060405180830381865afa158015610b77573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b9b919061165f565b90508b811015610bc85760405163ba0e3cc360e01b815260048101829052602481018d905260440161066c565b610bd389338e610cc7565b50505050505050505050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610c3d919061197d565b5f604051808303815f865af19150503d805f8114610c76576040519150601f19603f3d011682016040523d82523d5f602084013e610c7b565b606091505b5091509150811580610ca95750805115801590610ca9575080806020019051810190610ca79190611998565b155b1561076f57604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610d209161197d565b5f604051808303815f865af19150503d805f8114610d59576040519150601f19603f3d011682016040523d82523d5f602084013e610d5e565b606091505b5091509150811580610d8c5750805115801590610d8c575080806020019051810190610d8a9190611998565b155b15610daa57604051631fa04fcd60e11b815260040160405180910390fd5b825f03610db8575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610e0f919061197d565b5f604051808303815f865af19150503d805f8114610e48576040519150601f19603f3d011682016040523d82523d5f602084013e610e4d565b606091505b509092509050811580610ca95750805115801590610ca9575080806020019051810190610ca79190611998565b5f811580610e9d5750826001600160a01b031684604001516001600160a01b0316145b15610ebb5760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610f03573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f27919061165f565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03611063578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb0830838781610fae5773fffd8963efd1fc6a506488495d951d5263988d25610fb5565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af115801561101c573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061104091906119b7565b5050600580546001600160a01b03199081169091556006805490911690556112dd565b856020015160ff166001036110ec5785516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a906044015b602060405180830381865afa1580156110c1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110e5919061165f565b9250611245565b856020015160ff16600203611133578551604051630ea099c160e01b8152600481018690526001600160a01b03878116602483015290911690630ea099c1906044016110a6565b856020015160ff1660030361122c575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015611183573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111a791906119ef565b50915091505f80846111cc57826001600160701b0316846001600160701b03166111e1565b836001600160701b0316836001600160701b03165b90925090505f6111f3896103e5611a3b565b905080611202846103e8611a3b565b61120c91906115e2565b6112168383611a3b565b6112209190611a52565b97505050505050611245565b60405163c4c321d160e01b815260040160405180910390fd5b61125385875f015186610be2565b5f808261126157845f611264565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b1580156112c4575f80fd5b505af11580156112d6573d5f803e3d5ffd5b5050505050505b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015611325573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611349919061165f565b611353919061161d565b9695505050505050565b6001600160a01b0381168114611371575f80fd5b50565b5f8083601f840112611384575f80fd5b50813567ffffffffffffffff81111561139b575f80fd5b6020830191508360208285010111156113b2575f80fd5b9250929050565b5f805f805f8060a087890312156113ce575f80fd5b86356113d98161135d565b9550602087013594506040870135935060608701356113f78161135d565b9250608087013567ffffffffffffffff811115611412575f80fd5b61141e89828a01611374565b979a9699509497509295939492505050565b5f805f60408486031215611442575f80fd5b83359250602084013567ffffffffffffffff81111561145f575f80fd5b61146b86828701611374565b9497909650939450505050565b5f8060408385031215611489575f80fd5b82356114948161135d565b946020939093013593505050565b803560ff811681146114b2575f80fd5b919050565b5f805f805f805f8060e0898b0312156114ce575f80fd5b6114d7896114a2565b975060208901356114e78161135d565b965060408901356114f78161135d565b955060608901356115078161135d565b94506080890135935060a089013567ffffffffffffffff8082111561152a575f80fd5b818b0191508b601f83011261153d575f80fd5b81358181111561154b575f80fd5b8c602060608302850101111561155f575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b5f805f8060608587031215611592575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156115b6575f80fd5b6115c287828801611374565b95989497509550505050565b634e487b7160e01b5f52601160045260245ffd5b808201808211156115f5576115f56115ce565b92915050565b5f6020828403121561160b575f80fd5b81516116168161135d565b9392505050565b818103818111156115f5576115f56115ce565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611654575f80fd5b81356116168161135d565b5f6020828403121561166f575f80fd5b5051919050565b5f60a0820160018060a01b03808a1684526020818a1660208601526040828a1660408701526060838a16606088015260a060808801528488865260c0880190508995505f5b898110156117075786356116ce8161135d565b8616825260ff6116df8887016114a2565b1685830152838701356116f18161135d565b86168285015295820195908201906001016116bb565b509d9c50505050505050505050505050565b5f5b8381101561173357818101518382015260200161171b565b50505f910152565b5f8151808452611752816020860160208601611719565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f61178c606083018461173b565b95945050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f906117c79083018561173b565b905061ffff831660808301529695505050505050565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff81118282101715611814576118146117dd565b60405290565b604051601f8201601f1916810167ffffffffffffffff81118282101715611843576118436117dd565b604052919050565b5f805f805f60a0868803121561185f575f80fd5b853561186a8161135d565b945060208681013561187b8161135d565b945060408781013561188c8161135d565b945060608881013561189d8161135d565b9450608089013567ffffffffffffffff808211156118b9575f80fd5b818b0191508b601f8301126118cc575f80fd5b8135818111156118de576118de6117dd565b6118ec868260051b0161181a565b8181528681019250606090910283018601908d82111561190a575f80fd5b928601925b818410156119695784848f031215611925575f80fd5b61192d6117f1565b84356119388161135d565b81526119458589016114a2565b88820152868501356119568161135d565b818801528352928401929186019161190f565b809750505050505050509295509295909350565b5f825161198e818460208701611719565b9190910192915050565b5f602082840312156119a8575f80fd5b81518015158114611616575f80fd5b5f80604083850312156119c8575f80fd5b505080516020909101519092909150565b80516001600160701b03811681146114b2575f80fd5b5f805f60608486031215611a01575f80fd5b611a0a846119d9565b9250611a18602085016119d9565b9150604084015163ffffffff81168114611a30575f80fd5b809150509250925092565b80820281158282048414176115f5576115f56115ce565b5f82611a6c57634e487b7160e01b5f52601260045260245ffd5b50049056fea264697066735822122027444d6ba68e9706a94cfe7d669b33c382bddeb2724cc059b25b094d1162fa2e64736f6c63430008180033"

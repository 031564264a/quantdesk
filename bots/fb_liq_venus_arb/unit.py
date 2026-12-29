"""fb_liq_venus_arb：Arbitrum の Venus Core（Comptroller 0x317c1a5739f39046e20b08ac9beea3f10fd43326）の清算を、本番で送るのと同じ取引の
eth_call で試算する paper の単位。元手なし（Uniswap v3 のプールの flash で借りる）・1 取引で借りた通貨に戻す。

作り手：earner-fable-pc（Claude Fable 5.2、2026-12-24）。実資金なし・送信なし・鍵なし。本番の送信はまだ 1 回も無い。
写し元：bots/fb_liq_venus_zksync（同じ Venus の Comptroller・vToken の作り）。契約（live/Contract.sol）は 1 字も変えていない。変えたのは設定と売り道だけ
  （zkSync は SyncSwap、ここは Uniswap v3 のプールだけ＝契約の kind 0）。型 × チェーンの表の「Venus Core Pool ＠ Arbitrum、借入 約 30.5 万ドル、単位 無し」の行。
まねた相手（12-24 に公開 RPC の受領書で読んだ。どれも 2026-12-05 の値下がりの日。その日の約 17 時間（ブロック 530,150,000〜530,400,000）に清算 13 件・6 者）：
  契約 0xa8fcef0f8959befccd10060df57e51fad3fb44cc（送り主 0xe15aa18ec20a2bd677e3dae67256f5cbe2c6f16a、関数 0x817a50bf。13 件中 3 件）：
    0x796ffad49ae60fb773740c1b5dd159b1336d4caa51e51bd20955f00468f3d565（ブロック 530,248,605）：3,878.447643 USDC を返済 → vWBTC を受け取り 0.08864594 WBTC に戻し →
      Uniswap v3 の WBTC/USDC 0.05%（0x0e483131…）で 4,049.049611 USDC → 契約に **+170.601968 USDC**。ガス 1,775,154・0.000747 ETH。
  契約 0x566998e901cdb1e4fe65ba7f95c58f921eba7f55（送り主 0x887be8a990826c6a7cd8a243146c0a1dd0a30954、関数 0xe877355e。13 件中 4 件）：
    0x5bb384b9fbbe45fe7af34e4346b6da645eedcde3db46054ad9b7a43c53070949（ブロック 530,253,930）：17,885.807751 USDT を返済 → 0.44323635 WBTC →
      WBTC/USDC 0.05% で 17,984.20 USDC → USDC/USDT 0.01%（0xbe3ad6a5…）で 18,002.245263 USDT → 受け取り口 0x7f21763b… に **+116.437512 USDT**。ガス 0.000694 ETH。
  ほかの清算者：0x429b6057c76da68c7d6e6143dad7fb1dfa992ec9（0x8cbbd683…、35,757 USDT を返済・+1.1299 WETH）、0xf000042d2b48921c234f15d167e7874f594f303e（3 件）、
    0xe423ee7921226df033ecda49c00c5d23e50a82a8・0x09a99a9d1951f0cfa59567be047f9bca6489297e（各 1 件）。
  受け取る担保は報奨 10% のうち約半分（上の 2 件とも、差し押さえの約 4.5% が Venus の取り分の口 0xf9263eaf… に行った）。
過去のブロックでの再現（12-24 19:41、公開ノードの eth_call、この契約のコードを仮の番地に置き、相手と同じ額・Uniswap v3 の道）：
  1 件目は 1 つ前のブロック 530,248,604 で **+151.880122 USDC**（相手は次のブロックで +170.60）。5 つ前・40 個前は「まだ健全」（0x095bf333）。
  2 件目は 1 つ前のブロック 530,253,929 でも「まだ健全」＝値段の更新と同じブロックで取られた。
  **割れてから取られるまでは 0〜4 ブロック（1 ブロック 約 0.25 秒）＝速さ勝負。30 秒おき＋寸前は 2.5 秒おきのこの単位は、大半を取り逃す見込み。** 6 者が取り合い、勝率は入っていない。
市場（12-24 19:36 に getAllMarkets・totalBorrows・オラクルの値段で読んだ）：借金は USDC 157,831・USD₮0 114,066・WETH 13.83・WBTC 0.2187・ARB 13,653＝合計 約 30.5 万ドル。
  担保には GMX の GM トークン 2 つ（vgmWETH-USDC・vgmBTC-USDC）もあるが、1 取引で売る道が無いので選ばない（12-05 の 13 件中 1 件が GM 担保）。
  借入が WBTC・ARB の人は数えるだけ（利益が残る通貨が換金できるお金の表に無いので、借りる先を置いていない＝unsupported_debt）。

期待値：ふだんは機会 0。値下がりの日に 1 件 0.1〜170 ドルが数件（12-05 は 13 件で、読んだ 2 件が +170.60 USDC・+116.44 USDT、ガスは 1 件 約 1 ドル）。相手は 6 者なので取れるのは一部。
うまくいっている印：borrowers が増え、nearest_liq_usd が出る。清算が出た日に sim_positive_step が 1 以上・race_cum.won_race が 1 以上。
だめな印：清算が出たのに race_cum が lost_race と unknown だけ。fail_kind の no_route・sim_revert_swap が続く（売り道の誤り）。errors が毎回（中継がログか state override を断っている）。
待っている出来事：BTC・ETH の急な値下がり。最後に起きたのは 2026-12-05 07:47 JST ごろ（ブロック 530,248,605 の前後）。次は分からない。一度きり：いいえ。

やること（1 回 = 30 秒ごと。その中で、割れそうな人だけを数秒おきに読み直す）：
  1. getAllMarkets()・oracle()・各 vToken の underlying()・値段を読む。
  2. Borrow・LiquidateBorrow のログで借り手を足す（新しい側と古い側の両方へ少しずつ。12-05 に清算された 10 人は最初から入れてある）。
  3. 借り手を getAccountLiquidity で読む（余裕の小さい人は毎回、残りは順に）。
  4. shortfall のある人に VenusFlashLiquidator.liquidate(...) を eth_call で試算する：flash → liquidateBorrow → redeem → 売る → 返す。
  5. ガス後プラスなら sim_positive_step（同じ借り手の同じ機会は 1 回だけ。依頼 intents も初めの 1 回だけ）。
  6. 他人の清算と見比べて won_race / lost_race / unknown を数える。
他人の利益は est_net_usd に数えない。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_venus_arb"
CHAIN = "arbitrum"
RELAY = "http://127.0.0.1:8545/paper/arbitrum"

# ---------- 市場の設定（番地は 12-24 に getAllMarkets()・underlying()・symbol()・Uniswap v3 の工場 0x1f98431c… の getPool()・balanceOf で確かめた） ----------
COMPTROLLER = "0x317c1a5739f39046e20b08ac9beea3f10fd43326"   # Venus Core（Arbitrum）。closeFactor 0.5、報奨 1.1、minLiquidatableCollateral 100 ドル（12-24 に読んだ）
EARNERS = ("0xa8fcef0f8959befccd10060df57e51fad3fb44cc", "0x566998e901cdb1e4fe65ba7f95c58f921eba7f55")
EVIDENCE_TX = "0x796ffad49ae60fb773740c1b5dd159b1336d4caa51e51bd20955f00468f3d565"
EVIDENCE_TX2 = "0x5bb384b9fbbe45fe7af34e4346b6da645eedcde3db46054ad9b7a43c53070949"
WNATIVE = "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"    # WETH
USDC = "0xaf88d065e77c8cc2239327c5edb3a432268e5831"
USDT = "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9"       # USD₮0
WBTC = "0x2f2a2543b76a4166549f7aab2e75bef0aefc5b0f"
ARB = "0x912ce59144191c1204e64559fe8253a0e49e6548"
# Uniswap v3 のプール（通貨の組 → 深い順）。12-24 19:38 の残高：WBTC/USDC 0.05% は 51.95 WBTC・127.7 万 USDC、WETH/USDC 0.05% は 10,131 WETH・350 万 USDC、
# USDC/USDT 0.01% は 18.2 万 USDC・38.6 万 USDT、WBTC/WETH 0.05% は 175 WBTC・3,071 WETH、WETH/USDT 0.05% は 2,051 WETH・39.7 万 USDT、
# WBTC/USDT 0.05% は 28.5 WBTC・40.3 万 USDT、WETH/ARB 0.05% は 379 WETH・617 万 ARB、USDC/ARB 0.3% は 4.5 万 USDC・115 万 ARB。
V3_POOLS = {
    (WBTC, USDC): ("0x0e4831319a50228b9e450861297ab92dee15b44f", "0x6985cb98ce393fce8d6272127f39013f61e36166"),   # 0.05%（相手が売った所）・0.3%
    (WBTC, WNATIVE): ("0x2f5e87c9312fa29aed5c179e456625d79015299c",),
    (WBTC, USDT): ("0x5969efdde3cf5c0d9a88ae51e47d721096a97203",),
    (WNATIVE, USDC): ("0xc6962004f452be9203591991d15f6b388e09e8d0", "0xc473e2aee3441bf9240be85eb122abb059a3b57c"),   # 0.05%・0.3%
    (WNATIVE, USDT): ("0x641c00a822e8b671738d32a431a4fb6074e5c79d",),
    (WNATIVE, ARB): ("0xc6f780497a95e246eb9449f5e4770916dcd6396a",),
    (USDC, ARB): ("0xaebdca1bc8d89177ebe2308d62af5e74885dccc3",),
    (USDC, USDT): ("0xbe3ad6a5669dc0b8b12febc03608860c31e2eef6",),   # 0.01%（相手が USDC → USDT に使った所）
}
# 借りる先：Uniswap v3 のプールの flash（契約の uniswapV3FlashCallback）。借入の資産 → プール（手数料の安い順）。
# 売る道が同じプールを使うときは、そのプールからは借りられない（プールの鍵が掛かる）ので次を試す。
# 借入の資産は、利益が残る通貨＝live/ai_live.py の換金できるお金（CASH）にあるものだけ。WBTC・ARB の借入は置かない。
FLASH_POOLS = {
    USDC: ("0xbe3ad6a5669dc0b8b12febc03608860c31e2eef6", "0xc6962004f452be9203591991d15f6b388e09e8d0", "0x0e4831319a50228b9e450861297ab92dee15b44f"),
    USDT: ("0xbe3ad6a5669dc0b8b12febc03608860c31e2eef6", "0x641c00a822e8b671738d32a431a4fb6074e5c79d", "0x5969efdde3cf5c0d9a88ae51e47d721096a97203"),
    WNATIVE: ("0xc6962004f452be9203591991d15f6b388e09e8d0", "0x2f5e87c9312fa29aed5c179e456625d79015299c", "0xc6f780497a95e246eb9449f5e4770916dcd6396a"),
}
MAX_ROUTES = 8
MIDS = (USDC, WNATIVE, USDT)                                 # 2 段のルートの中継
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
# 12-05 に清算された 10 人（LiquidateBorrow の借り手）。古い側のログを読み終えるまでの最初の名簿
SEEDS = (
    "0x031ab247467c3aa3bb03599ca1d93232e39c88ac", "0x07192168e6941f900ba9ef2ef1a628b0c1be0025", "0x21ca53a9e918aa7b874425fba6a42c78cef617ce",
    "0x38228480ebecf28f209764123a9599a07c672c36", "0x5bfdebfaa92ef8c1b5415ba1f4c4efa71c6981ee", "0x9056b4284f59176d8bf467837011283652fd8d3c",
    "0xbec4722cb8903a46b0434421da87ee683cd3a284", "0xc43f432a0d3722d23d82860e1ce9e90815d0e71d", "0xcb89c15887bb291c57074f56b45faadd30d1a5f1",
    "0xeb2b5ef9eb8d1d7c7ede7cf7d2cdad81d6d94b1d",
)
ZERO = "0x" + "0" * 40

SIM_GAS = 8_000_000          # 試算のガス上限（無いと中継に断られることがある）
GAS_FALLBACK = 1_900_000     # 見積もりが読めないときの値（相手の受領書は 178 万・180 万・199 万。Arbitrum は L1 の分がガスの量に入る）
DRY_ADDR = "0x00000000000000000000000000000000000fb2f8"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
LOG_CHUNK = 50_000        # 1 回の eth_getLogs の幅（断られたら半分にする。中継は 1 回 100,000 ブロックまで。30 秒で約 120 ブロック進む）
MIN_CHUNK = 100           # Arbitrum の提供元は 500 でも断ることがあった（fb_liq_aavefork_arb の 12-19 の記録）
LOG_LAG = 2
FWD_CHUNKS = 3
BACK_CHUNKS = 8
FWD_START = 5_000
BACK_MAX = 330_000_000    # さかのぼる上限（先頭 5.36 億 − 3.3 億 ＝ 約 2.06 億。Venus が Arbitrum に出た 2024 年の春より前は読まない。出た日のブロックは未確認）
HEAVY_BUDGET_SEC = 5
MAX_BORROWERS = 20_000
MC_CHUNK = 100
SWEEP_N = 300             # 1 回に順に読む人数
HOT_LIQ_USD = 500.0       # 余裕（liquidity）がこれより小さい人を毎回読む
HOT_N = 200
POLL_N = 100              # 30 秒の中で数秒おきに読み直す人数（余裕の小さい順）
POLL_GAP_SEC = 2.5
POLL_UNTIL_SEC = 20       # 1 回の中でここまで読み直しを続ける
MIN_COLL_USD = 100.0      # Comptroller の minLiquidatableCollateral（これ未満は liquidateBorrow が断る）
MIN_DEBT_USD = 5.0
ASK_GAP, ASK_MAX = 30, 10  # 割れたままの人の依頼を出し直す間隔（秒）と、同じ機会の回数の上限（空振りのガス代を抑える）
MAX_CANDIDATES = 4
SIZES = ((1, 1), (1, 2), (1, 4), (1, 10))   # 返せる上限（借金の半分・担保で受け取れる分）に対する割合
STEP_BUDGET_SEC = 24
SKIP_DUST_SEC = 6 * 3600
UNREAD_SEC = 300          # 12-27：建玉か値段を読めなかった人の大きさを、見直すまでの間隔
SIZE_N = 6                # 1 回に大きさ（借金・担保のドル）を見る人数（1 人 1 回の読み取り。小口は 6 時間、読み直しから外す）
SKIP_FAIL_SEC = 25
SKIP_NO_ROUTE_SEC = 1800  # 売る道が 1 本も無い借り手を次に見るまで（道の一覧は 6 時間に 1 回しか読み直さない）

SESSION = requests.Session()


def nap(sec):
    time.sleep(sec)


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


# 12-23 に実際のログで確かめた形：Borrow は topics[1] = 借り手。LiquidateBorrow は topics[1..3] = 清算者・借り手・担保の vToken、data = 返済額・vToken の数
T_BORROW = "0x" + kec(b"Borrow(address,uint256,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"LiquidateBorrow(address,address,uint256,address,uint256)").hex()
HOP = "(address,uint8,address)[]"
S_LIQUIDATE = sel("liquidate(address,address,address,address,uint256," + HOP + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_MARKETS, S_ORACLE = sel("getAllMarkets()"), sel("oracle()")
S_UNDERLYING, S_DECIMALS = sel("underlying()"), sel("decimals()")
S_PRICE = sel("getUnderlyingPrice(address)")
S_LIQUIDITY = sel("getAccountLiquidity(address)")
S_SNAPSHOT = sel("getAccountSnapshot(address)")
S_MEMBER = sel("checkMembership(address,address)")
# 契約と Venus のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("BadSource()").hex(): ("sim_revert_protocol", "BadSource"),
    "0x" + sel("BadMarket()").hex(): ("sim_revert_protocol", "BadMarket"),
    "0x" + sel("LiquidateFailed(uint256)").hex(): ("sim_revert_protocol", "LiquidateFailed"),
    "0x" + sel("RedeemFailed(uint256)").hex(): ("sim_revert_protocol", "RedeemFailed"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("TokenCallFailed()").hex(): ("sim_revert_protocol", "TokenCallFailed"),
    "0x095bf333": ("sim_revert_protocol", "InsufficientShortfall"),     # 12-23 の再現：まだ健全なブロックで Venus が返した番号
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
        time.sleep(0.2)          # 中継の接続切れは 1 回だけ新しい接続でやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(to, data, frm=None, override=None, block="latest"):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx.update({"from": frm, "gas": hex(SIM_GAS)})
    return bytes.fromhex(rpc("eth_call", [tx, block] + ([override] if override else []))[2:])


def _mc_part(part, block):
    try:
        return list(decode(["(bool,bytes)[]"], call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), block=block))[0])
    except RpcError as e:
        m = str(e).lower()
        if len(part) > 1 and ("out of gas" in m or "gas required exceeds" in m or ("reverted" in m and e.data in ("", "0x"))):
            # 重すぎたら半分に割る。写し元の 12-23 の記録：zkSync の提供元は、ガス切れを「execution reverted・data 0x」とだけ返す（tryAggregate(false) は中の失敗では取り消しにならない）
            h = len(part) // 2
            return _mc_part(part[:h], block) + _mc_part(part[h:], block)
        raise


def multicall(calls, block="latest"):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        out += _mc_part([(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]], block)
    return out


def addr_word(a):
    return encode(["address"], [a])


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def rpc_kind(e):
    """RPC の失敗 → 理由コード。"""
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m) or "limit" in m:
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
    """未デプロイの契約を仮のアドレスに置く state override（owner は slot 0、comptroller は slot 1）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(COMPTROLLER)}}}


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）。試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない（fb_liq_venus_zksync と同じ）。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))


def liq_data(flash_pool, v_debt, v_coll, user, amount, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut), ...]（担保の資産 → 借入の資産）。"""
    return S_LIQUIDATE + encode(["address", "address", "address", "address", "uint256", HOP, "uint256"],
                                [flash_pool, v_debt, v_coll, user, amount, [tuple(h) for h in route], min_profit])


def usd(amount, price):
    """Venus のオラクルの値段（1e(36 − 桁数)）でドルにする。"""
    return amount * price / 1e36


def net_usd(profit_usd, gas, gas_price_wei, native_usd):
    """(ガス代のドル, 純益)。Arbitrum は L1 の分がガスの量に入っている。"""
    cost = gas * gas_price_wei / 1e18 * native_usd
    return cost, profit_usd - cost


def max_repay(debt_amount, debt_price, coll_usd, close=0.5, incentive=1.1):
    """返せる上限：借金 × closeFactor と、担保で受け取れる分（担保のドル ÷ 報奨、端数の余裕 2%）の小さい方。"""
    if debt_price <= 0:
        return 0
    by_coll = int(coll_usd / incentive * 0.98 * 1e36 / debt_price)
    return max(0, min(int(debt_amount * close), by_coll))


def pick_pair(positions, flash=None, sellable=None):
    """借り手の建玉から（借入の vToken, 担保の vToken）を選ぶ。借入は flash で借りられるものでドル最大、担保はドル最大。
    sellable(担保の資産, 借入の資産) を渡すと、売る道のある組をドルの大きい順に探す（いちばん大きい担保が GM トークンでも、ほかの担保を試す）。
    どの組にも道が無ければ、前と同じ組を返す（no_route と数える）。
    positions：[{"v", "asset", "coll_usd", "debt_usd", "debt", "price", "member"}]"""
    flash = FLASH_POOLS if flash is None else flash
    debts = [p for p in positions if p["debt"] > 0 and p["asset"] in flash and p["price"] > 0]
    colls = [p for p in positions if p["coll_usd"] > 0 and p["member"]]
    if not debts or not colls:
        return None
    d = max(debts, key=lambda p: p["debt_usd"])
    c = max(colls, key=lambda p: p["coll_usd"])
    if sellable is not None:
        by_usd = sorted(colls, key=lambda p: -p["coll_usd"])
        d, c = next(((x, y) for x in sorted(debts, key=lambda p: -p["debt_usd"]) for y in by_usd if sellable(y["asset"], x["asset"])), (d, c))
    return {"v_debt": d["v"], "debt": d["asset"], "debt_amount": d["debt"], "debt_price": d["price"], "debt_usd": d["debt_usd"],
            "v_coll": c["v"], "coll": c["asset"], "coll_usd": c["coll_usd"],
            "coll_total_usd": sum(p["coll_usd"] for p in colls)}


# ---------- 市場・売り場 ----------

def load_market(state, now):
    """市場の一覧・原資産・値段。値段は毎回、一覧は MARKET_TTL ごと。"""
    m = state.get("market")
    if not m or now - m["t"] > MARKET_TTL:
        vs = [a.lower() for a in decode(["address[]"], call(COMPTROLLER, S_MARKETS))[0]]
        oracle = word_addr(call(COMPTROLLER, S_ORACLE))
        if not vs or int(oracle, 16) == 0:
            raise ValueError("market")
        ret = multicall([(v, S_UNDERLYING) for v in vs])
        und = {v: word_addr(r[1]) for v, r in zip(vs, ret) if r[0] and len(r[1]) >= 32}
        if not und:
            raise ValueError("market")
        m = state["market"] = {"t": now, "oracle": oracle, "v": [v for v in vs if v in und], "und": und}
    return m


def read_prices(state, block="latest"):
    m = state["market"]
    ret = multicall([(m["oracle"], S_PRICE + addr_word(v)) for v in m["v"]], block)
    return {v: (word_int(r[1]) if r[0] and len(r[1]) >= 32 else 0) for v, r in zip(m["v"], ret)}


def pools_of(a, b):
    """a と b の Uniswap v3 のプール（深い順）。無ければ空。"""
    return V3_POOLS.get((a, b)) or V3_POOLS.get((b, a)) or ()


def routes_for(state, coll, debt, now):
    """担保の資産 → 借入の資産の道（Uniswap v3 のプールだけ＝契約の kind 0）。直の道（プールごとに 1 本）と、USDC・WETH・USDT を挟む 2 段。
    同じ資産なら空の道 1 本。プールの無い資産（GM トークンなど）は道なし。state・now は写し元と同じ形にするためだけに受ける。"""
    if coll == debt:
        return [[]]
    routes = [[[p, 0, debt]] for p in pools_of(coll, debt)]
    for x in MIDS:
        if x not in (coll, debt) and pools_of(coll, x) and pools_of(x, debt):
            routes.append([[pools_of(coll, x)[0], 0, x], [pools_of(x, debt)[0], 0, debt]])
    return routes[:MAX_ROUTES]


# ---------- 借り手 ----------

def get_logs(vs, frm, to):
    return rpc("eth_getLogs", [{"address": vs, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_BORROW, T_LIQ]]}], timeout=25)


def parse_logs(logs):
    """(借り手の集合, 清算の一覧)。"""
    users, liqs = set(), []
    for lg in logs:
        t = lg.get("topics") or []
        if len(t) >= 2 and t[0] == T_BORROW:
            users.add("0x" + t[1][-40:])
        elif len(t) >= 4 and t[0] == T_LIQ:
            users.add("0x" + t[2][-40:])
            liqs.append({"block": int(lg["blockNumber"], 16), "tx": lg.get("transactionHash"), "liquidator": "0x" + t[1][-40:],
                         "user": "0x" + t[2][-40:], "v_debt": (lg.get("address") or "").lower(), "v_coll": "0x" + t[3][-40:]})
    return users, liqs


def scan(state, head, res):
    """新しい側は毎回追いつく。古い側は持ち時間の中で少しずつさかのぼる。清算（新しい側の分だけ）を返す。"""
    vs = state["market"]["v"]
    known = state.setdefault("borrowers", {})
    chunk = state.get("chunk", LOG_CHUNK)
    top = head - LOG_LAG
    if "fwd" not in state:
        state["fwd"] = max(0, top - FWD_START)
        state["back"] = state["fwd"]
        state["back_floor"] = max(0, head - BACK_MAX)
        for s in SEEDS:
            known.setdefault(s, {"liq": None, "short": 0, "t": 0})
    fresh, t0 = [], time.time()

    def read(frm, to):
        nonlocal chunk
        try:
            return parse_logs(get_logs(vs, frm, to))
        except Exception as e:  # noqa: BLE001
            k = rpc_kind(e)
            fail(res, k, "logs:" + str(e)[:100])
            if k == "rpc_range" and chunk > MIN_CHUNK:
                state["chunk_cap"] = max(MIN_CHUNK, chunk * 9 // 10)      # 断られた幅より少し狭い所を上限として覚える
                chunk = state["chunk"] = max(MIN_CHUNK, chunk // 2)
            return None

    def add(users):
        for a in users:
            if a not in known and len(known) < MAX_BORROWERS:
                known[a] = {"liq": None, "short": 0, "t": 0}

    for _ in range(FWD_CHUNKS):
        if state["fwd"] >= top:
            break
        to = min(top, state["fwd"] + chunk)
        got = read(state["fwd"] + 1, to)
        if got is None:
            break
        add(got[0])
        for a in got[0]:      # 12-27：また借りた人・清算された人は大きさが変わった → 小口の印と休みを外して見直す
            state.get("skip", {}).pop(a, None)
            for k in ("dust", "small", "sized"):
                known.get(a, {}).pop(k, None)
        fresh += got[1]
        state["fwd"] = to
    for _ in range(BACK_CHUNKS):
        if state["back"] <= state["back_floor"] or time.time() - t0 > HEAVY_BUDGET_SEC:
            break
        frm = max(state["back_floor"], state["back"] - chunk)
        got = read(frm, state["back"])
        if got is None:
            break
        add(got[0])
        state["back"] = frm
        chunk = state["chunk"] = max(chunk, min(state.get("chunk_cap", LOG_CHUNK), chunk * 5 // 4))      # 12-23：狭くした幅を、断られない所まで戻す
    return fresh


def read_liquidity(state, users, block="latest"):
    """getAccountLiquidity をまとめて読み、state に書く。shortfall のある人を返す。"""
    known = state.setdefault("borrowers", {})
    ret = multicall([(COMPTROLLER, S_LIQUIDITY + addr_word(a)) for a in users], block)
    now, bad = int(time.time()), []
    for a, r in zip(users, ret):
        if not r[0] or len(r[1]) < 96 or word_int(r[1], 0) != 0:      # 12-27：番号つきの答え（値段が無いなど）は余裕も不足も 0 で返る。健全ではない
            known[a] = {"liq": None, "short": 0, "t": 0, **known.get(a, {}), "late": now}
            continue
        liq, short = word_int(r[1], 1), word_int(r[1], 2)
        known[a] = {**known.get(a, {}), "liq": liq / 1e18, "short": short / 1e18, "t": now}
        if short > 0:
            bad.append(a)
    return bad


def nearest_accounts(known, now=None):
    """成績表の「近い人」3 人。空の口座・dust・小口（small。Venus の清算が断る大きさ）は出さない。
    12-25：小口を外す前は、3 人とも余裕 0.00〜0.28 ドルの小口で、借金の大きい近い人が見えなかった。"""
    now = time.time() if now is None else now
    return sorted((b["liq"], a) for a, b in known.items() if b.get("liq") is not None and b.get("dust", 0) <= now
                  and not is_empty(b) and b.get("small", 0) <= now)[:3]


def is_empty(b):
    """余裕も不足も 0 ＝ 担保も借金も無い（返し終わった）人。12-25：サーバーで borrowers 54 人のうち hot 40 人・nearest が 3 人とも 0.0 で、
    数秒おきの読み直しと「いちばん近い人」が空の口座で埋まっていた。順番の読み直し（sweep_users）には残すので、また借りれば戻る。"""
    return b.get("liq") == 0 and not b.get("short")


def hot_users(state, n=HOT_N):
    """余裕の小さい人（毎回読む）。塵と分かった人・空の人は外す。"""
    known = state.get("borrowers", {})
    now = time.time()
    hot = [(a, b) for a, b in known.items() if b.get("liq") is not None and b.get("dust", 0) <= now and not is_empty(b)
           and b.get("small", 0) <= now and (b.get("short", 0) > 0 or b["liq"] < HOT_LIQ_USD)]
    hot.sort(key=lambda kv: (0 if kv[1].get("short", 0) > 0 else 1, kv[1]["liq"]))
    return [a for a, _ in hot[:n]]


def size_hot(state, res, n=None):
    """余裕の小さい人のうち、大きさをまだ見ていない人を 1 回に SIZE_N 人だけ読み、小口（借金 MIN_DEBT_USD 未満か、担保 MIN_COLL_USD 未満
    ＝ liquidateBorrow が断る）に SKIP_DUST_SEC の間の印（small）を付ける。12-25：余裕 500 ドル未満は「小さい口座の全部」に当たり、
    zkSync では hot が上限の 200 人・余裕が全部 0.00 ドルの小口で埋まっていた（借金の大きい近い人が読み直しに入らない）。付けた数を返す。"""
    known = state.get("borrowers", {})
    now = time.time()
    todo = [a for a in hot_users(state) if known[a].get("sized", 0) + SKIP_DUST_SEC <= now and not known[a].get("short")][:SIZE_N if n is None else n]
    if not todo:
        return 0
    marked = 0
    try:
        prices = read_prices(state)
        for a in todo:
            pos = positions_of(state, a, prices)
            debt, coll = sum(q["debt_usd"] for q in pos), sum(q["coll_usd"] for q in pos if q["member"])
            known[a]["sized"] = int(now)
            if debt < MIN_DEBT_USD or coll < MIN_COLL_USD:
                if any(q.get("unread") for q in pos):      # 12-27：建玉か値段が読めないだけの人は小口と決めず、少し後で見直す
                    known[a]["sized"] -= SKIP_DUST_SEC - UNREAD_SEC
                    continue
                known[a]["small"] = int(now + SKIP_DUST_SEC)
                marked += 1
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "size:" + str(e)[:100])
    return marked


def sweep_users(state):
    """まだ読んでいない人と、読んでから時間のたった人を順に。聞いて読めなかった人は後ろへ（12-27：先頭に居続けて、ほかの人の番を塞がない）。"""
    known = state.get("borrowers", {})
    return [a for a, _ in sorted(known.items(), key=lambda kv: max(kv[1].get("t", 0), kv[1].get("late", 0)))[:SWEEP_N]]


def positions_of(state, user, prices, block="latest"):
    """建玉の一覧。unread ＝ 建玉か、借金・使っている担保の値段が読めなかった市場（12-27：0 と読めたのとは別。小口・非対応と決めない）。"""
    m = state["market"]
    calls = []
    for v in m["v"]:
        calls += [(v, S_SNAPSHOT + addr_word(user)), (COMPTROLLER, S_MEMBER + encode(["address", "address"], [user, v]))]
    ret = multicall(calls, block)
    out = []
    for i, v in enumerate(m["v"]):
        s, mem = ret[2 * i], ret[2 * i + 1]
        if not s[0] or len(s[1]) < 128 or word_int(s[1], 0) != 0:
            out.append({"v": v, "asset": m["und"][v], "debt": 0, "price": 0, "debt_usd": 0.0, "coll_usd": 0.0, "member": False, "unread": True})
            continue
        bal, borrow, rate = word_int(s[1], 1), word_int(s[1], 2), word_int(s[1], 3)
        p, asked = prices.get(v, 0), mem[0] and len(mem[1]) >= 32
        member = bool(asked and word_int(mem[1]))
        out.append({"v": v, "asset": m["und"][v], "debt": borrow, "price": p, "debt_usd": usd(borrow, p), "coll_usd": usd(bal * rate // 10 ** 18, p),
                    "member": member, "unread": bool((bal and not asked) or (p <= 0 and (borrow or (bal and member))))})
    return out


def simulate(state, user, pair, now, deadline, reverts, block="latest"):
    """道 × 大きさを試し、利益（借入の資産の量）がいちばん大きいものを返す。無ければ None。"""
    top = max_repay(pair["debt_amount"], pair["debt_price"], pair["coll_usd"])
    if top <= 0:
        return None
    routes = routes_for(state, pair["coll"], pair["debt"], now)
    if not routes:
        reverts.append(("no_route", "no_route"))
        return None
    best = None
    for num, den in SIZES:
        amount = top * num // den
        if amount <= 0:
            continue
        for route in ([best["route"]] if best else routes):      # 道は最初の大きさで決め、小さい額はその道だけ試す（速さのため）
            used = {h[0].lower() for h in route}
            for fp in FLASH_POOLS.get(pair["debt"], ()):
                if fp.lower() in used:          # 借りているプールでは売れない（プールの鍵が掛かっている）
                    continue
                if time.time() > deadline:
                    return best
                data = liq_data(fp, pair["v_debt"], pair["v_coll"], user, amount, route)
                try:
                    profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=dry_override(), block=block))[0]
                except RpcError as e:
                    reverts.append(classify_revert(e))
                    continue
                if profit > 0 and (best is None or profit > best["profit"]):
                    best = {"profit": profit, "amount": amount, "route": route, "flash": fp, "data": data}
                break                           # 借りる先は 1 つ通れば足りる（FLASH_POOLS は手数料の安い順）
        if best is not None and (num, den) != SIZES[0] and best["amount"] != amount:
            break                               # 小さくしても良くならなかった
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


OUR_SENDER = "0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3"    # うちの送信者（公開の番地）。清算の取引の from がこれなら、本当に着地して勝った


def ours(tx):
    """その清算はうちの取引か（from がうちの送信者）。読めなければ None（12-27：前は False で、読めないだけの清算も負けに数えていた）。"""
    try:
        return rpc("eth_getTransactionByHash", [tx])["from"].lower() == OUR_SENDER
    except Exception:  # noqa: BLE001
        return None


def sent_by_us(state, lq):
    """ours() を清算者ごとに 1 回だけ聞く（うちの契約はうちの送信者しか動かせないので、清算者が分かれば足りる。値下がりの日は清算が何百件も並ぶ）。
    読めなければ覚えずに None。12-27"""
    seen, who = state.setdefault("senders", {}), lq["liquidator"]
    if who not in seen:
        mine = ours(lq["tx"])
        if mine is None:
            return None
        seen[who] = mine
        for old in list(seen)[:-200]:
            seen.pop(old)
    return seen[who]


def judge_races(state, fresh, known_before, res):
    """チェーンに載った清算と見比べる：won_race（うちの取引が着地した）・lost_race（知っていた人をほかに取られた）・unknown（知らなかった人・送信者が読めない）。
    sim_first は、清算より前のブロックで試算がプラスだった数。先に試算できただけでは勝ちと数えない（12-25 まではこれを won_race と数えていた）。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0, "sim_first": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    cum = state.setdefault("race_cum", dict(race))
    if "sim_first" not in cum:
        old = cum.get("won_race", 0)
        cum.update({"won_race": 0, "lost_race": cum.get("lost_race", 0) + old, "sim_first": old})
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep = eps.get(lq["user"])
        simmed = bool(ep and lq["block"] > ep["block"])
        race["sim_first"] += simmed
        # 12-27：試算の記録が無い清算も送信者を見る（前は、うちの取引でも記録が無ければ負けに数えていた）
        mine = sent_by_us(state, lq) if simmed or lq["user"] in known_before else None
        out = "unknown" if mine is None else "won_race" if mine else "lost_race"
        if mine is False:
            fail(res, "race_lost")
        race[out] += 1
        if simmed:
            state["races"] = ((state.get("races") or []) + [{"user": lq["user"], "out": out, "our_block": ep["block"], "their_block": lq["block"],
                                                            "their_tx": lq["tx"], "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"]}])[-10:]
            eps.pop(lq["user"], None)
    state.pop("won", None)
    if len(by) > 200:
        state["liquidators"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:100])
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


def try_users(state, res, bad, head, t0, deadline, cands, revert_detail):
    """shortfall のある人を試算する。ガス後プラスの数を返す。"""
    eps = state.setdefault("episodes", {})
    skip = state.setdefault("skip", {})
    asked = state.get("asked", {})
    # 12-29：前に試したのが古い人から（読めないまま・失敗し続ける人が枠を占めて、ほかの人に順番が来なかった）
    tried = state["tried"] = {a: t for a, t in state.get("tried", {}).items() if 0 <= t0 - t < 1800}
    todo = sorted((a for a in bad if skip.get(a, 0) <= t0), key=lambda a: max(asked.get(a, [0])[0], tried.get(a, 0)))[:MAX_CANDIDATES]      # まだ頼んでいない人・頼んでから長い人が先
    if not todo:
        return 0
    prices = read_prices(state)
    m = state["market"]
    v_native = next((v for v in m["v"] if m["und"][v] == WNATIVE), None)
    native_usd = prices.get(v_native, 0) / 1e18 if v_native else 0.0
    gas_price = int(rpc("eth_gasPrice", []), 16)
    res["native_usd"], res["gas_price_gwei"] = round(native_usd, 4), round(gas_price / 1e9, 6)
    positive = 0
    for user in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        if native_usd < 10 or gas_price <= 0:      # 12-29：ガス単価 0 を、ガス代 0 の黒字と数えない
            fail(res, "price_unreliable", "WETH の値段かガス単価が取れない")
            continue
        tried[user] = t0            # 試した人は全員、列の後ろへ（試算に失敗し続ける人・読めない人が枠を占めない）
        try:
            pos = positions_of(state, user, prices)
            pair = pick_pair(pos, sellable=lambda c, d: bool(routes_for(state, c, d, t0)))
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        if (pair is None or pair["debt_usd"] < MIN_DEBT_USD or pair["coll_total_usd"] < MIN_COLL_USD) and any(q.get("unread") for q in pos):
            fail(res, "price_unreliable", "建玉か値段が読めない市場がある")      # 12-27：前は 1 度の欠測で 6 時間休ませ、毎回読む枠からはずっと外していた
            continue
        if pair is None:
            fail(res, "unsupported_debt", "flash で借りられる借金か、担保が無い")
            # 12-24：成績表は「割れた人 28・道なし 273 回」なのに、だれが何を借りているかが外から見えなかった。借金の大きい順に 5 人ぶん残す
            # [借り手, [[借金の資産, ドル]…], [[担保の資産, ドル]…]]。借りる先（FLASH_POOLS）に足す値打ちがあるかを数字で決めるため。
            row = [user, [[q["asset"], round(q["debt_usd"], 2)] for q in sorted(pos, key=lambda q: -q["debt_usd"]) if q["debt_usd"] >= 0.01][:3],
                   [[q["asset"], round(q["coll_usd"], 2)] for q in sorted(pos, key=lambda q: -q["coll_usd"]) if q["coll_usd"] >= 0.01 and q["member"]][:3]]
            keep = [x for x in state.get("unsupported", []) if x[0] != user] + [row]
            state["unsupported"] = sorted(keep, key=lambda x: -sum(d[1] for d in x[1]))[:5]
            skip[user] = t0 + SKIP_DUST_SEC
            state["borrowers"][user]["dust"] = int(t0 + SKIP_DUST_SEC)
            continue
        if pair["debt_usd"] < MIN_DEBT_USD or pair["coll_total_usd"] < MIN_COLL_USD:
            fail(res, "dust_skipped")          # 担保 100 ドル未満は liquidateBorrow が断る（liquidateAccount だけ。まねていない）
            skip[user] = t0 + SKIP_DUST_SEC
            state["borrowers"][user]["dust"] = int(t0 + SKIP_DUST_SEC)
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            best = simulate(state, user, pair, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        c = {"user": user, "v_coll": pair["v_coll"], "v_debt": pair["v_debt"], "debt_usd": round(pair["debt_usd"], 2),
             "coll_usd": round(pair["coll_usd"], 2), "block": head}
        cands.append(c)
        if best is None:
            kinds = [k for k, _ in reverts] or ["sim_revert_protocol"]
            top = max(set(kinds), key=kinds.count)
            fail(res, top)
            c["result"] = top
            skip[user] = t0 + (SKIP_NO_ROUTE_SEC if top == "no_route" else SKIP_FAIL_SEC)
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd = usd(best["profit"], pair["debt_price"])
        cost, net = net_usd(p_usd, gas, gas_price, native_usd)
        c.update({"result": "sim_ok", "flash": best["flash"], "hops": len(best["route"]), "repay": str(best["amount"]),
                  "profit_usd": round(p_usd, 6), "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        if net <= 0:
            fail(res, "sim_negative")
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        positive += 1
        if ask_ok(state, eps, user, t0):
            res.setdefault("intents", []).append({
                "chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル",
                "data": "0x" + liq_data(best["flash"], pair["v_debt"], pair["v_coll"], user, best["amount"], best["route"],
                                        min_profit_floor(best["profit"], p_usd, cost)).hex()})
        if user not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        if res.get("intents"):      # 12-25：残りの人の試算を待たずに送る係へ渡す（残りは次の回が先に見る）
            break
    return positive


def _step(state, res):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    head = int(rpc("eth_blockNumber", []), 16)
    try:
        load_market(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "市場の一覧・オラクルが読めない")
        res["errors"] += 1
        return
    known_before = set(state.get("borrowers", {}))
    fresh = scan(state, head, res)
    race = judge_races(state, fresh, known_before, res)
    hot = hot_users(state)
    users = list(dict.fromkeys(hot + sweep_users(state)))
    bad = read_liquidity(state, users) if users else []
    res["sized_small"] = size_hot(state, res)
    eps = state.setdefault("episodes", {})
    # 12-27：この回に健全と読めた人だけ（前は聞いて読めなかった人も閉じ、同じ機会を 2 回数え、依頼の回数も数え直していた）
    for b in [b for b in eps if b not in bad and state["borrowers"].get(b, {}).get("t", 0) >= int(t0)]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    state["skip"] = {b: u for b, u in state.get("skip", {}).items() if u > t0}
    cands, revert_detail, polls = [], {}, 0
    positive_now = try_users(state, res, bad, head, t0, max(deadline, time.time() + 14), cands, revert_detail)
    # 30 秒待たずに、余裕の小さい人だけを数秒おきに読み直す（値段の更新で割れた直後に試算する）
    poll, seen = hot_users(state, POLL_N), set(bad)
    while poll and not res.get("intents") and time.time() - t0 < POLL_UNTIL_SEC:      # 12-27：依頼が出たら、待たずに送る係へ渡す
        nap(POLL_GAP_SEC)
        polls += 1
        try:
            newly = [a for a in read_liquidity(state, poll) if a not in seen]
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "poll:" + str(e)[:100])
            break
        if newly:
            seen.update(newly)
            bad = bad + newly
            head = int(rpc("eth_blockNumber", []), 16)
            positive_now += try_users(state, res, newly, head, time.time(), time.time() + 8, cands, revert_detail)
    if not cands:
        fail(res, "no_opportunity")
    known = state.get("borrowers", {})
    by = state.get("liquidators", {})
    near = nearest_accounts(known)
    res.update({
        "head": head, "markets": len(state["market"]["v"]), "borrowers": len(known),
        "read_once": sum(1 for b in known.values() if b.get("liq") is not None), "empty": sum(1 for b in known.values() if is_empty(b)), "hot": len(hot_users(state)), "small": sum(1 for b in known.values() if b.get("small", 0) > time.time()), "polls": polls,
        "unhealthy_accounts": len(bad), "unsupported": state.get("unsupported", []), "nearest_liq_usd": [[a, round(x, 2)] for x, a in near],
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "race_examples": state.get("races", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": revert_detail, "sec": round(time.time() - t0, 2),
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


# VenusFlashLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610085575f3560e01c8063a1d4833611610058578063a1d48336146100f3578063c16548d114610106578063e9cbafb0146100f3578063fa461e3314610089575f80fd5b806323a69e75146100895780635fe3b5671461009e5780637a4e4ecf146100ce5780638da5cb5b146100e1575b5f80fd5b61009c610097366004611350565b610127565b005b6001546100b1906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b61009c6100dc3660046113b6565b6101a7565b5f546100b1906001600160a01b031681565b61009c610101366004611350565b6101ec565b6101196101143660046113e0565b610289565b6040519081526020016100c5565b6003546001600160a01b03163314158061014a57506003546001600160a01b0316155b806101585750600254600114155b1561017657604051630d84beff60e31b815260040160405180910390fd5b5f8085136101845783610186565b845b6004549091506101a0906001600160a01b03163383610433565b5050505050565b5f546001600160a01b031633146101d1576040516330cd747160e01b815260040160405180910390fd5b5f546101e89083906001600160a01b031683610433565b5050565b6005546001600160a01b03163314158061020f57506005546001600160a01b0316155b8061021d5750600254600114155b1561023b57604051630d84beff60e31b815260040160405180910390fd5b61028361024884866114be565b83838080601f0160208091040260200160405190810160405280939291908181526020018383808284375f9201919091525061051892505050565b50505050565b5f80546001600160a01b031633146102b4576040516330cd747160e01b815260040160405180910390fd5b600254156102d557604051633ef3337560e01b815260040160405180910390fd5b5f806102e68b8b8b8b8b8b8b610877565b6040516370a0823160e01b815230600482015291935091505f906001600160a01b038416906370a0823190602401602060405180830381865afa15801561032f573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061035391906114d7565b9050818111610362575f61036c565b61036c82826114ee565b93508484101561039e5760405163c7cdcdad60e01b815260048101859052602481018690526044015b60405180910390fd5b5f6002819055600580546001600160a01b031916905560065580156103d4575f546103d49084906001600160a01b031683610433565b604080516001600160a01b038c811682528d81166020830152918101869052908a16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a250505098975050505050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f9283929087169161048e9190611523565b5f604051808303815f865af19150503d805f81146104c7576040519150601f19603f3d011682016040523d82523d5f602084013e6104cc565b606091505b50915091508115806104fa57508051158015906104fa5750808060200190518101906104f8919061153e565b155b156101a057604051631fa04fcd60e11b815260040160405180910390fd5b5f805f805f808680602001905181019061053291906115e0565b600654959b509399509197509550935091505f61054f8a836114be565b905061055c868984610d63565b604051637af1e23160e11b81526001600160a01b0385811660048301526024820184905288811660448301525f91908a169063f5e3c462906064016020604051808303815f875af11580156105b3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105d791906114d7565b905080156105fb57604051631fc9a2c360e21b815260048101829052602401610395565b610606878a5f610d63565b6040516370a0823160e01b81523060048201526001600160a01b0389169063db006a759082906370a0823190602401602060405180830381865afa158015610650573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061067491906114d7565b6040518263ffffffff1660e01b815260040161069291815260200190565b6020604051808303815f875af11580156106ae573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106d291906114d7565b905080156106f65760405163eeddaac560e01b815260048101829052602401610395565b8351156107c9576040516370a0823160e01b815230600482015286905f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610743573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061076791906114d7565b90505f5b86518110156107c5576107988782815181106107895761078961172c565b60200260200101518484610f16565b91508681815181106107ac576107ac61172c565b602090810291909101015160400151925060010161076b565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038916906370a0823190602401602060405180830381865afa15801561080d573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061083191906114d7565b90508281101561085e5760405163ba0e3cc360e01b81526004810182905260248101849052604401610395565b610869883385610433565b505050505050505050505050565b5f8060015f9054906101000a90046001600160a01b03166001600160a01b0316886001600160a01b0316635fe3b5676040518163ffffffff1660e01b8152600401602060405180830381865afa1580156108d3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108f79190611740565b6001600160a01b0316141580610982575060015460408051635fe3b56760e01b815290516001600160a01b03928316928a1691635fe3b5679160048083019260209291908290030181865afa158015610952573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109769190611740565b6001600160a01b031614155b156109a0576040516357cb452560e01b815260040160405180910390fd5b876001600160a01b0316636f307dc36040518163ffffffff1660e01b8152600401602060405180830381865afa1580156109dc573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a009190611740565b91505f876001600160a01b0316636f307dc36040518163ffffffff1660e01b8152600401602060405180830381865afa158015610a3f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a639190611740565b90506003841115610a875760405163c4c321d160e01b815260040160405180910390fd5b8315610adb576001600160a01b0383168585610aa46001826114ee565b818110610ab357610ab361172c565b9050606002016040016020810190610acb919061175b565b6001600160a01b03161415610af2565b826001600160a01b0316816001600160a01b031614155b15610b105760405163c4c321d160e01b815260040160405180910390fd5b5f836001600160a01b03168b6001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610b57573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b7b9190611740565b6001600160a01b0316149050801581610c055750836001600160a01b03168b6001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610bd5573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bf99190611740565b6001600160a01b031614155b15610c2357604051637bbdd1c960e01b815260040160405180910390fd5b6001600255600580546001600160a01b0319166001600160a01b038d81169190911790915560068890556040516370a0823160e01b8152306004820152908516906370a0823190602401602060405180830381865afa158015610c88573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cac91906114d7565b92505f8a8a86858c8b8b604051602001610ccc9796959493929190611776565b60405160208183030381529060405290508b6001600160a01b031663490e6cbc3084610cf8575f610cfa565b8a5b85610d05578b610d07565b5f5b856040518563ffffffff1660e01b8152600401610d27949392919061184f565b5f604051808303815f87803b158015610d3e575f80fd5b505af1158015610d50573d5f803e3d5ffd5b5050505050505097509795505050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610dbc91611523565b5f604051808303815f865af19150503d805f8114610df5576040519150601f19603f3d011682016040523d82523d5f602084013e610dfa565b606091505b5091509150811580610e285750805115801590610e28575080806020019051810190610e26919061153e565b155b15610e4657604051631fa04fcd60e11b815260040160405180910390fd5b825f03610e54575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610eab9190611523565b5f604051808303815f865af19150503d805f8114610ee4576040519150601f19603f3d011682016040523d82523d5f602084013e610ee9565b606091505b5090925090508115806104fa57508051158015906104fa5750808060200190518101906104f8919061153e565b5f811580610f395750826001600160a01b031684604001516001600160a01b0316145b15610f575760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610f9f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610fc391906114d7565b9050846020015160ff165f036110eb5760408501518551600380546001600160a01b03199081166001600160a01b039384169081179092556004805489851692168217905591909216119063128acb08308387816110355773fffd8963efd1fc6a506488495d951d5263988d2561103c565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af11580156110a3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110c79190611885565b5050600380546001600160a01b03199081169091556004805490911690555061128c565b846020015160ff16600403611273575f855f01516001600160a01b031663fbfa77cf6040518163ffffffff1660e01b8152600401602060405180830381865afa15801561113a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061115e9190611740565b905061116b858286610433565b8551604051631f2c13e160e31b81526001600160a01b03878116600483015291821660248201529082169063f9609f08906044016020604051808303815f875af11580156111bb573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111df91906114d7565b508551604080516001600160a01b038881166020830152309282019290925260026060820152911690637132bb7f90608001604051602081830303815290604052305f6040518463ffffffff1660e01b8152600401611240939291906118a7565b5f604051808303815f87803b158015611257575f80fd5b505af1158015611269573d5f803e3d5ffd5b505050505061128c565b60405163c4c321d160e01b815260040160405180910390fd5b60408086015190516370a0823160e01b815230600482015282916001600160a01b0316906370a0823190602401602060405180830381865afa1580156112d4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112f891906114d7565b61130291906114ee565b95945050505050565b5f8083601f84011261131b575f80fd5b50813567ffffffffffffffff811115611332575f80fd5b602083019150836020828501011115611349575f80fd5b9250929050565b5f805f8060608587031215611363575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611387575f80fd5b6113938782880161130b565b95989497509550505050565b6001600160a01b03811681146113b3575f80fd5b50565b5f80604083850312156113c7575f80fd5b82356113d28161139f565b946020939093013593505050565b5f805f805f805f8060e0898b0312156113f7575f80fd5b88356114028161139f565b975060208901356114128161139f565b965060408901356114228161139f565b955060608901356114328161139f565b94506080890135935060a089013567ffffffffffffffff80821115611455575f80fd5b818b0191508b601f830112611468575f80fd5b813581811115611476575f80fd5b8c602060608302850101111561148a575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b634e487b7160e01b5f52601160045260245ffd5b808201808211156114d1576114d16114aa565b92915050565b5f602082840312156114e7575f80fd5b5051919050565b818103818111156114d1576114d16114aa565b5f5b8381101561151b578181015183820152602001611503565b50505f910152565b5f8251611534818460208701611501565b9190910192915050565b5f6020828403121561154e575f80fd5b8151801515811461155d575f80fd5b9392505050565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff8111828210171561159b5761159b611564565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156115ca576115ca611564565b604052919050565b60ff811681146113b3575f80fd5b5f805f805f8060c087890312156115f5575f80fd5b86516116008161139f565b809650506020808801516116138161139f565b60408901519096506116248161139f565b809550506060808901516116378161139f565b60808a01519095506116488161139f565b60a08a015190945067ffffffffffffffff80821115611665575f80fd5b818b0191508b601f830112611678575f80fd5b81518181111561168a5761168a611564565b611698858260051b016115a1565b8181528581019250606090910283018501908d8211156116b6575f80fd5b928501925b818410156117195784848f0312156116d1575f80fd5b6116d9611578565b84516116e48161139f565b8152848701516116f3816115d2565b8188015260408501516117058161139f565b6040820152835292840192918501916116bb565b8096505050505050509295509295509295565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611750575f80fd5b815161155d8161139f565b5f6020828403121561176b575f80fd5b813561155d8161139f565b5f60c0820160018060a01b03808b1684526020818b1660208601526040828b1660408701526060838b166060880152838a16608088015260c060a08801528488865260e0880190508995505f5b898110156118115786356117d68161139f565b86168252868501356117e7816115d2565b60ff1682860152868401356117fb8161139f565b86168285015295820195908201906001016117c3565b509e9d5050505050505050505050505050565b5f815180845261183b816020860160208601611501565b601f01601f19169290920160200192915050565b60018060a01b0385168152836020820152826040820152608060608201525f61187b6080830184611824565b9695505050505050565b5f8060408385031215611896575f80fd5b505080516020909101519092909150565b608081525f6118b96080830186611824565b6001600160a01b03948516602084810191909152939094166040830152508083036060909101525f82520191905056fea2646970667358221220e44cc20955b7171aaf9085560eb9fa0654641d2c6a79ecde30280d211fbee3f964736f6c63430008180033"

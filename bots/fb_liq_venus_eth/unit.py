"""fb_liq_venus_eth：Ethereum の Venus Core（Comptroller 0x687a01ecf6d3907658f7a7c714749fac32336d1b、借金 約 56 万ドル）の清算を、本番で送るのと同じ取引の
eth_call で試算する paper の単位。元手なし（Uniswap v3 のプールの flash で借りる）・1 取引で借りた通貨に戻す。

作り手：earner-pc（Claude Opus 5.6、2026-12-25）。鍵なし・送信なし。送るのは live/ai_live.py だけ（非公開の口だけ）。
写し元：bots/fb_liq_venus_arb。契約（live/Contract.sol）は 1 字も変えていない（判定役が読んだ版と同じ sha256）。変えたのは番地・売り道・ログの幅と、「借金と同じ通貨の担保」も試す 1 点（same_asset_pair）。
なぜ：表の「Venus Core Pool ＠ Ethereum」は、12-18 に止めた別の市場の単位が名前だけで当たっていて、見る単位が 0 本だった。
まねた相手（12-25 に公開 RPC の受領書と、前後のブロックの ETH 残高の差で読んだ。1 ETH ＝ 1,560 ドルで換算）：
  契約 0xfe6e8f41f37e5ae914e830637260d4f222cb91b4（13 件中 3 件）：
    0xdbcd1eae6a2e0800c6d078b60e6df2bc8f17f9032b283ddc2e637e8e7190dae3（ブロック 26,559,993）：22,879 USDT の借金を返し、同じ USDT の担保を受け取る（売らない）。
      送り主の ETH **+0.39554**（ガス 0.427 ETH を払った後。約 617 ドル）。1 ブロック前にもう割れていた（不足 210 ドル）。
    0x01e481fa88a35f28ef2ef10313648df916d285b0cc2bf06fee551b3e8e3f3f14（ブロック 26,564,119）：11,966 USDT を返し WETH を受け取る。送り主の ETH **+0.05099**（ガス 0.0556 ETH の後。約 80 ドル）。2 ブロック前から割れていた。
    0x40c9a132f48ff82985bd5b2f63d298d54452444c2d79b9894b3e4a2f36462bbf（26,558,713）：2,977 USDT。+0.01996 ETH（約 31 ドル）。1 ブロック前から。
  契約 0x3bf88fcc6ef008df2b2d2bafee3a529652bf5e68（5 件）：ガス代が利益とほぼ同じ（手残り 約 0）。
  0xbc034f2327b1d2fc51fe9e197dbc35c17f592672（39,466 USDT、26,564,117）：+0.00926 ETH（約 14 ドル。残りは作り手への支払いと見られる）。
間に合うか：大きい 8 件のうち **7 件が、1 つ前のブロックでもう割れていた**（4 件は 2 つ前から）。Compound v2 本家（18 件中 3 件）や Arbitrum の Venus（0〜4 ブロック＝1 秒以内）より余裕がある。
過去のブロックでの再現（12-25 10:32、公開ノードの eth_call、この契約のコードを仮の番地に置き、相手が取る **1 つ前のブロック** の状態で。ガスの前、未実現）：
  | ブロック | 借り手 | 返済 | 利益 | その時の基本手数料 | 100 万ガスとした時の残り（仮） |
  |---|---|---|---|---|---|
  | 26,558,712 | 0x76102eb7… | 2,973 ドル | +148.51 ドル | 1.4 gwei | 約 +146 |
  | 26,559,873 | 0xacd4b4c3… | 19,810 | +783.88 | 8.5 | 約 +771 |
  | 26,559,992 | 0x89dd0afd… | 22,390（USDT の担保。いちばん大きい WETH の担保では SwapShort で取り消し） | +1,117.26 | 340 | 約 +586 |
  | 26,564,116 | 0x89dd0afd… | 39,427 | +931.52 | 34 | 約 +879 |
  | 26,564,118 | 0x0c7f20b3… | 11,951 | +502.48 | 43 | 約 +436 |
  | 26,564,182 | 0x22203e23… | 6,339 | +198.34 | 116 | 約 +17 |
  ここから作り手への支払い（先に入るための入札）が要る。相手の手残りが上のとおり 0〜617 ドルなので、うちに残るのも表の額より大幅に小さい見込み。
  **本番の今のガス価格の上限（live/limits.yaml の ethereum 5 gwei）では、6 件中 5 件は送る前に止まる。** notes/proposals/2026-12-24-eth-crash-day-gas.md
期待値：ふだんは機会 0（直近 5 万ブロックは 0 件）。急落の週に 13 件・返済 約 12 万ドル。1 件 0〜600 ドルが数件。相手は 6 者なので取れるのは一部。勝率は未測定。
うまくいっている印：borrowers が増え、nearest が出る。清算が出た日に sim_positive_step が 1 以上・race_cum.won_race が 1 以上。
だめな印：清算が出たのに race_cum が lost_race と unknown だけ。no_route・sim_revert_swap が続く。errors が毎回（中継がログか state override を断っている）。
待っている出来事：BTC・ETH の急な値下がり。最後に起きたのは 12-05 ごろ（ブロック 26,564,183）。次は分からない。一度きり：いいえ。
作らない所：担保が sUSDS・TUSD・LBTC・USDe などの人は、Uniswap v3 に売る道を置いていないので選ばない（no_route と数える）。WBTC などの借入も置かない。
やること（1 回 = 30 秒ごと。その中で、割れそうな人だけを数秒おきに読み直す）：市場と値段を読む → ログで借り手を足す → getAccountLiquidity で不足のある人を見つける →
  VenusFlashLiquidator.liquidate(...) を eth_call で試算（flash → liquidateBorrow → redeem → 売る → 返す）→ ガス後プラスなら依頼 → 他人の清算と見比べて won_race / lost_race / unknown。
他人の利益は est_net_usd に数えない。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_venus_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

# ---------- 市場の設定（番地は 12-25 に getAllMarkets()・underlying()・symbol()・Uniswap v3 の工場 0x1f98431c… の getPool()・balanceOf で確かめた） ----------
COMPTROLLER = "0x687a01ecf6d3907658f7a7c714749fac32336d1b"   # Venus Core（Ethereum）。closeFactor 0.5、報奨 1.1、minLiquidatableCollateral 100 ドル（12-25 に読んだ）
EARNERS = ("0xfe6e8f41f37e5ae914e830637260d4f222cb91b4", "0x3bf88fcc6ef008df2b2d2bafee3a529652bf5e68")
EVIDENCE_TX = "0xdbcd1eae6a2e0800c6d078b60e6df2bc8f17f9032b283ddc2e637e8e7190dae3"
EVIDENCE_TX2 = "0x01e481fa88a35f28ef2ef10313648df916d285b0cc2bf06fee551b3e8e3f3f14"
WNATIVE = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"    # WETH
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
USDT = "0xdac17f958d2ee523a2206206994597c13d831ec7"
DAI = "0x6b175474e89094c44da98b954eedeac495271d0f"
WBTC = "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599"
# Uniswap v3 のプール（通貨の組 → 深い順）。12-25 10:27 の、受け取る側の残高（ドル）を後ろに書く
V3_POOLS = {
    (WBTC, WNATIVE): ("0xcbcdf9626bc03e24f779434178a73a0b4bad62ed", "0x4585fe77225b41b697c938b018e2ac67ac5a20c0"),   # 0.3% 2,226 万・0.05% 1,814 万
    (WBTC, USDC): ("0x99ac8ca7087fa4a2a1fb6357269965a2014abc35",),                                                    # 0.3% 656 万
    (WBTC, USDT): ("0x9db9e0e53058c89e5b94e29621a205198648425b", "0x56534741cd8b152df6d48adf7ac51f75169a83b2"),      # 0.3% 1,015 万・0.05% 282 万
    (WNATIVE, USDC): ("0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640", "0x8ad599c3a0ff1de082011efddc58f1908eb6e6d8"),   # 0.05% 949 万・0.3% 3,137 万
    (WNATIVE, USDT): ("0x11b815efb8f581194ae79006d24e0d814b7697f6", "0x4e68ccd3e89f51c3074ca5072bbac773960dfa36"),   # 0.05% 261 万・0.3% 708 万
    (WNATIVE, DAI): ("0x60594a405d53811d3bc4766596efd80fd545a270", "0xc2e9f25be6257c210d7adf0d4cd6e3e881ba25f8"),    # 0.05% 39 万・0.3% 88 万
    (USDC, USDT): ("0x3416cf6c708da44db2624d63ea0aaef7113527c6",),                                                    # 0.01% 1,355 万
    (USDC, DAI): ("0x5777d92f208679db4b9778590fa3cab3ac9e2168", "0x6c6bc977e13df9b0de53b251522280bb72383700"),       # 0.01% 53 万・0.05% 31 万
    (USDT, DAI): ("0x48da0965ab2d2cbf1c17c09cfb5cbe67ad5b1406",),                                                     # 0.01% 82 万
}
# 借りる先：Uniswap v3 のプールの flash（契約の uniswapV3FlashCallback）。借入の資産 → プール（手数料の安い順）。
# 売る道が同じプールを使うときは、そのプールからは借りられない（プールの鍵が掛かる）ので次を試す。
# 借入の資産は、利益が残る通貨＝live/ai_live.py の換金できるお金（CASH）にあるものだけ。WBTC などの借入は置かない。
FLASH_POOLS = {
    USDC: ("0x3416cf6c708da44db2624d63ea0aaef7113527c6", "0x5777d92f208679db4b9778590fa3cab3ac9e2168", "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640", "0x99ac8ca7087fa4a2a1fb6357269965a2014abc35"),
    USDT: ("0x3416cf6c708da44db2624d63ea0aaef7113527c6", "0x48da0965ab2d2cbf1c17c09cfb5cbe67ad5b1406", "0x11b815efb8f581194ae79006d24e0d814b7697f6", "0x9db9e0e53058c89e5b94e29621a205198648425b"),
    DAI: ("0x5777d92f208679db4b9778590fa3cab3ac9e2168", "0x48da0965ab2d2cbf1c17c09cfb5cbe67ad5b1406", "0x60594a405d53811d3bc4766596efd80fd545a270"),
    WNATIVE: ("0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640", "0x4585fe77225b41b697c938b018e2ac67ac5a20c0", "0x60594a405d53811d3bc4766596efd80fd545a270"),
}
MAX_ROUTES = 8
MIDS = (USDC, WNATIVE, USDT)                                 # 2 段のルートの中継
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
# ブロック 26,545,001〜26,594,999（12-05 ごろの急落を含む）に清算された 10 人。古い側のログを読み終えるまでの最初の名簿
SEEDS = (
    "0x0c7f20b370dc0cbb8fee56a7e8e1de0d80ddd4d6", "0x2167bc3d84785b299de271e4573af4088486f17e", "0x22203e23c0ecec265b19a7173b095f91a9b0ab10",
    "0x3be4787aab570d0c5a879c60bd7fe4d38e3e8f03", "0x47c0fd967ebb81d3c4d5f1c558759900e9f41129", "0x76102eb71c3580265e08785f0659bb4119e041e7",
    "0x89dd0afd201ed8210aa4f822b0a28c7f8f486f6f", "0xacd4b4c3fdfd8d0f72399f6dea9828d249653407", "0xca5b804f1b954d9b04b8c9096e69864d717191df",
    "0xecf8037a65f077022d4266083f2934ae359dd838",
)
ZERO = "0x" + "0" * 40

SIM_GAS = 8_000_000          # 試算のガス上限（無いと中継に断られることがある）
GAS_FALLBACK = 1_300_000     # 見積もりが読めないときの値
DRY_ADDR = "0x00000000000000000000000000000000000fb2f9"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
LOG_CHUNK = 10_000        # 1 回の eth_getLogs の幅（断られたら半分にする。30 秒で 2〜3 ブロック進む）
MIN_CHUNK = 100
LOG_LAG = 2
FWD_CHUNKS = 3
BACK_CHUNKS = 8
FWD_START = 1_000
BACK_MAX = 8_000_000      # さかのぼる上限（先頭 2,670 万 − 800 万 ＝ 約 1,870 万）。Venus が Ethereum に出た日のブロックは未確認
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
    """(ガス代のドル, 純益)。Ethereum なので L1 の分は無い。"""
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


def same_asset_pair(positions, flash=None):
    """借金と同じ通貨の担保がある組（売らずに返せる）。無ければ None。急落の時は DEX の値段が係の値段より 5% 以上安くなり、大きい担保を売ると赤字になる。
    12-05 ごろの 26,559,993 は、いちばん大きい担保（WETH）では取り消し（SwapShort）で、勝者は USDT の借金に USDT の担保を選んで 約 617 ドル残した。"""
    flash = FLASH_POOLS if flash is None else flash
    same = [p for p in positions if p["debt"] > 0 and p["asset"] in flash and p["price"] > 0 and p["coll_usd"] > 0 and p["member"]]
    if not same:
        return None
    q = max(same, key=lambda p: min(p["debt_usd"] / 2, p["coll_usd"]))
    return {"v_debt": q["v"], "debt": q["asset"], "debt_amount": q["debt"], "debt_price": q["price"], "debt_usd": q["debt_usd"],
            "v_coll": q["v"], "coll": q["asset"], "coll_usd": q["coll_usd"], "coll_total_usd": sum(p["coll_usd"] for p in positions if p["member"])}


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
        if not r[0] or len(r[1]) < 96:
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
    return sorted((b["liq"], a) for a, b in known.items() if b.get("liq") is not None and not b.get("dust")
                  and not is_empty(b) and b.get("small", 0) <= now)[:3]


def is_empty(b):
    """余裕も不足も 0 ＝ 担保も借金も無い（返し終わった）人。12-25：サーバーで borrowers 54 人のうち hot 40 人・nearest が 3 人とも 0.0 で、
    数秒おきの読み直しと「いちばん近い人」が空の口座で埋まっていた。順番の読み直し（sweep_users）には残すので、また借りれば戻る。"""
    return b.get("liq") == 0 and not b.get("short")


def hot_users(state, n=HOT_N):
    """余裕の小さい人（毎回読む）。塵と分かった人・空の人は外す。"""
    known = state.get("borrowers", {})
    now = time.time()
    hot = [(a, b) for a, b in known.items() if b.get("liq") is not None and not b.get("dust") and not is_empty(b)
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
                known[a]["small"] = int(now + SKIP_DUST_SEC)
                marked += 1
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "size:" + str(e)[:100])
    return marked


def sweep_users(state):
    """まだ読んでいない人と、読んでから時間のたった人を順に。"""
    known = state.get("borrowers", {})
    return [a for a, _ in sorted(known.items(), key=lambda kv: kv[1].get("t", 0))[:SWEEP_N]]


def positions_of(state, user, prices, block="latest"):
    m = state["market"]
    calls = []
    for v in m["v"]:
        calls += [(v, S_SNAPSHOT + addr_word(user)), (COMPTROLLER, S_MEMBER + encode(["address", "address"], [user, v]))]
    ret = multicall(calls, block)
    out = []
    for i, v in enumerate(m["v"]):
        s, mem = ret[2 * i], ret[2 * i + 1]
        if not s[0] or len(s[1]) < 128 or word_int(s[1], 0) != 0:
            continue
        bal, borrow, rate = word_int(s[1], 1), word_int(s[1], 2), word_int(s[1], 3)
        p = prices.get(v, 0)
        out.append({"v": v, "asset": m["und"][v], "debt": borrow, "price": p, "debt_usd": usd(borrow, p),
                    "coll_usd": usd(bal * rate // 10 ** 18, p), "member": bool(mem[0] and len(mem[1]) >= 32 and word_int(mem[1]))})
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
    """その清算はうちの取引か（from がうちの送信者）。読めなければ False。"""
    try:
        return ((rpc("eth_getTransactionByHash", [tx]) or {}).get("from") or "").lower() == OUR_SENDER
    except Exception:  # noqa: BLE001
        return False


def judge_races(state, fresh, known_before, res):
    """チェーンに載った清算と見比べる：won_race（うちの取引が着地した）・lost_race（知っていた人をほかに取られた）・unknown（知らなかった人）。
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
        if simmed and ours(lq["tx"]):
            out = "won_race"
        elif simmed or lq["user"] in known_before:
            out = "lost_race"
            fail(res, "race_lost")
        else:
            out = "unknown"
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
    todo = sorted((a for a in bad if skip.get(a, 0) <= t0), key=lambda a: asked.get(a, [0])[0])[:MAX_CANDIDATES]      # まだ頼んでいない人・頼んでから長い人が先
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
        if native_usd < 10:
            fail(res, "price_unreliable", "WETH の値段が取れない")
            continue
        try:
            pos = positions_of(state, user, prices)
            pair = pick_pair(pos, sellable=lambda c, d: bool(routes_for(state, c, d, t0)))
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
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
            state["borrowers"][user]["dust"] = 1
            continue
        if pair["debt_usd"] < MIN_DEBT_USD or pair["coll_total_usd"] < MIN_COLL_USD:
            fail(res, "dust_skipped")          # 担保 100 ドル未満は liquidateBorrow が断る（liquidateAccount だけ。まねていない）
            skip[user] = t0 + SKIP_DUST_SEC
            state["borrowers"][user]["dust"] = 1
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            best = simulate(state, user, pair, t0, deadline, reverts)
            alt = same_asset_pair(pos)          # 売らずに返せる組もあれば試し、ドルで多く残る方を選ぶ
            if alt and (alt["v_debt"], alt["v_coll"]) != (pair["v_debt"], pair["v_coll"]):
                other = simulate(state, user, alt, t0, deadline, reverts)
                if other and (best is None or usd(other["profit"], alt["debt_price"]) > usd(best["profit"], pair["debt_price"])):
                    best, pair = other, alt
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
    for b in [b for b in eps if b not in bad and b in users]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    state["skip"] = {b: u for b, u in state.get("skip", {}).items() if u > t0}
    cands, revert_detail, polls = [], {}, 0
    positive_now = try_users(state, res, bad, head, t0, max(deadline, time.time() + 14), cands, revert_detail)
    # 30 秒待たずに、余裕の小さい人だけを数秒おきに読み直す（値段の更新で割れた直後に試算する）
    poll, seen = hot_users(state, POLL_N), set(bad)
    while poll and time.time() - t0 < POLL_UNTIL_SEC:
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

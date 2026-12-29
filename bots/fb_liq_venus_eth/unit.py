"""fb_liq_venus_eth：Ethereum の Venus Core（Comptroller 0x687a01ecf6d3907658f7a7c714749fac32336d1b、借金 約 56 万ドル）の清算を、本番で送るのと同じ取引の
eth_call で試算する paper の単位。元手なし（Uniswap v3 のプールの flash で借りる）・1 取引で借りた通貨に戻す。

作り手：earner-pc（Claude Opus 5.6、2026-12-25）。鍵なし・送信なし。送るのは live/ai_live.py だけ（非公開の口だけ）。
写し元：bots/fb_liq_venus_arb。12-25 11:36 に、自分の契約（VenusFlashLiquidator）をやめて、共有の実行契約（live/shared/Executor.sol）に手順を渡す形へ書き直した
  （判定役の頼み：自分の契約だと、置く費用が 約 4 ドルで採算が合わない。共有の契約は Ethereum にもうあるので 0）。手順は run_data。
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
過去のブロックでの再現（12-25 10:32 は前の自分の契約、11:28 は共有の契約の手順で、6 件とも同じ額。公開ノードの eth_call、契約のコードを仮の番地に置き、相手が取る **1 つ前のブロック** の状態で。ガスの前、未実現）：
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
  共有の実行契約の run(...) を eth_call で試算（flash → liquidateBorrow → redeem → 売る → 返す）→ ガス後プラスなら依頼 → 他人の清算と見比べて won_race / lost_race / unknown。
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
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"   # 仮の owner（eth_call の from に使うだけ。RUNTIME に埋め込んである）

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
STEP = "(address,address,address,uint256,bytes)"      # 共有の実行契約の手順：(to, cb, balToken, pos, data)
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341      # Uniswap v3 の値段の端（TickMath の ±1）
S_RUN = sel(f"run({STEP}[],address,uint256,address[])")
S_APPROVE, S_REDEEM = sel("approve(address,uint256)"), sel("redeem(uint256)")
S_LIQ, S_FLASH = sel("liquidateBorrow(address,uint256,address)"), sel("flash(address,uint256,uint256,bytes)")
S_SWAP = sel("swap(address,bool,int256,uint160,bytes)")
E_NOPROFIT, E_STEP, E_TOKEN = sel("NoProfit(uint256,uint256)"), sel("StepFailed(uint256,bytes)"), sel("TokenFailed(address)")
FIRST_SWAP = 3               # 借りた後の手順の番号：0 承認・1 清算・2 引き出し・3 から売り
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_MARKETS, S_ORACLE = sel("getAllMarkets()"), sel("oracle()")
S_UNDERLYING, S_DECIMALS = sel("underlying()"), sel("decimals()")
S_PRICE = sel("getUnderlyingPrice(address)")
S_LIQUIDITY = sel("getAccountLiquidity(address)")
S_SNAPSHOT = sel("getAccountSnapshot(address)")
S_MEMBER = sel("checkMembership(address,address)")
V_SHORTFALL = "0x095bf333"      # 12-23 の再現：まだ健全なブロックで Venus が返した番号（InsufficientShortfall）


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


def unwrap(e):
    """共有の契約の取り消し → (どの手順か [外, 中]、いちばん中の理由の bytes)。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    where = []
    while d[:4] == E_STEP:
        try:
            i, d = decode(["uint256", "bytes"], d[4:])
        except Exception:  # noqa: BLE001 - 形が違えば、そこまでで止める
            break
        where.append(i)
    return where, d


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。"""
    where, d = unwrap(e)
    name = "0x" + d[:4].hex() if d else "no_data"
    if d[:4] == E_NOPROFIT:
        return "sim_negative", "NoProfit"
    if d[:4] == E_TOKEN and len(where) == 1:                 # 手順は全部通ったが、借りた分＋手数料を返せない
        return "sim_revert_swap", "RepayShort"
    if len(where) == 2:
        if where[1] >= FIRST_SWAP:                           # 清算や引き出しが番号で失敗を返すと、売る担保が 0 でここで止まる
            return "sim_revert_swap", f"swap{where[1] - FIRST_SWAP}:{name}"
        if name == V_SHORTFALL:
            return "sim_revert_protocol", "InsufficientShortfall"
        return "sim_revert_protocol", ("approve", "liquidate", "redeem")[where[1]] + ":" + name
    if where or d or "revert" in str(e).lower():
        return "sim_revert_protocol", name
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def dry_override():
    """共有の実行契約を仮のアドレスに置く state override（owner は RUNTIME に埋め込み）。"""
    return {DRY_ADDR: {"code": RUNTIME}}


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）。試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない（fb_liq_venus_zksync と同じ）。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))


def run_data(flash_pool, v_debt, v_coll, debt, coll, user, amount, route, min_profit, me=DRY_ADDR):
    """本番で送るのと同じ calldata（共有の実行契約の run）。me＝実行契約の番地（受け取り先）。route は [(pool, 0, tokenOut), ...]。
    プールの flash で借りる →（中で）承認 → 清算 → 担保の vToken を全部引き出す → 担保を全部売る → 契約がプールへ元本＋手数料を返す。"""
    inner = [(debt, ZERO, ZERO, 0, S_APPROVE + encode(["address", "uint256"], [v_debt, amount])),
             (v_debt, ZERO, ZERO, 0, S_LIQ + encode(["address", "uint256", "address"], [user, amount, v_coll])),
             (v_coll, ZERO, v_coll, 4, S_REDEEM + encode(["uint256"], [0]))]            # 量は、その時に持っている vToken の全部
    tok = coll
    for pool, _kind, out in route:                                                      # 払うのは呼び返しの中。量は持っている分の全部（pos 68）
        up = int(tok, 16) < int(out, 16)
        inner.append((pool, pool, tok, 68, S_SWAP + encode(["address", "bool", "int256", "uint160", "bytes"],
                                                           [me, up, 0, SQRT_MIN if up else SQRT_MAX, b""])))
        tok = out
    amt = (amount, 0) if is_token0(flash_pool, debt) else (0, amount)
    out = (flash_pool, flash_pool, ZERO, 0, S_FLASH + encode(["address", "uint256", "uint256", "bytes"],
           [me, *amt, encode(["uint256", "uint256", STEP + "[]"], [*amt, inner])]))
    sweep = sorted(({coll} | {h[2] for h in route}) - {debt})
    return S_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [[out], debt, min_profit, sweep])


def is_token0(pool, token):
    """token がそのプールの token0 か（Uniswap v3 は番地の小さい方が token0）。"""
    other = next(b if a == token else a for (a, b), ps in V3_POOLS.items() if pool in ps and token in (a, b))
    return int(token, 16) < int(other, 16)


def dry_profit(data, block="latest"):
    """本番と同じ形で動かして儲けを読む。最低利益を届かない額にして呼び、NoProfit に出る額（借入の資産の増え）を儲けとする。"""
    try:
        call(DRY_ADDR, data, frm=DRY_OWNER, override=dry_override(), block=block)
    except RpcError as e:
        where, d = unwrap(e)
        if d[:4] == E_NOPROFIT and not where:
            return word_int(d[4:36])
        raise
    raise RpcError("NoProfit で止まるはずの試算が通った")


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
                args = (fp, pair["v_debt"], pair["v_coll"], pair["debt"], pair["coll"], user, amount, route)
                try:
                    profit = dry_profit(run_data(*args, 2 ** 200), block)
                except RpcError as e:
                    reverts.append(classify_revert(e))
                    continue
                if profit > 0 and (best is None or profit > best["profit"]):
                    best = {"profit": profit, "amount": amount, "route": route, "flash": fp, "args": args}
                elif profit <= 0:
                    reverts.append(("sim_negative", "NoProfit"))
                break                           # 借りる先は 1 つ通れば足りる（FLASH_POOLS は手数料の安い順）
        if best is not None and (num, den) != SIZES[0] and best["amount"] != amount:
            break                               # 小さくしても良くならなかった
    return best


def gas_of(args):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(*args, 1).hex()}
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
        reverts, passed, broken = [], [], False
        alt = same_asset_pair(pos)          # 売らずに返せる組もあれば試し、ガス代を引いて多く残る方を選ぶ（12-27：前は引く前に選び、赤字の案を採って借り手ごと見送った）
        for p in [pair] + ([alt] if alt and (alt["v_debt"], alt["v_coll"]) != (pair["v_debt"], pair["v_coll"]) else []):
            try:
                got = simulate(state, user, p, t0, deadline, reverts)
            except Exception as e:  # noqa: BLE001 - 12-27：片方の読み取りが切れても、もう片方の案は残す
                fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
                broken = True
                continue
            if got:
                gas, gas_src = gas_of(got["args"])
                p_usd = usd(got["profit"], p["debt_price"])
                passed.append((*net_usd(p_usd, gas, gas_price, native_usd), p_usd, gas, gas_src, got, p))
        if not passed and broken:
            continue
        best = None
        if passed:
            cost, net, p_usd, gas, gas_src, best, pair = max(passed, key=lambda x: x[1])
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
        c.update({"result": "sim_ok", "flash": best["flash"], "hops": len(best["route"]), "repay": str(best["amount"]),
                  "profit_usd": round(p_usd, 6), "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        if net <= 0:
            fail(res, "sim_negative")
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        positive += 1
        me = executor()          # 番地が分からない間（共有の契約がまだ無い）は、プラスを数えるだけで依頼は出さない
        if me and ask_ok(state, eps, user, t0):
            res.setdefault("intents", []).append({
                "chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル",
                "data": "0x" + run_data(*best["args"], min_profit_floor(best["profit"], p_usd, cost), me).hex()})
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


# live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/test_fb_liq_venus_eth.py が、今コンパイルした結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea2646970667358221220397233541ee774a73ac8b2e453c1083b02ba0fb3e65e45751e2af7b30b9b53b864736f6c63430008180033"

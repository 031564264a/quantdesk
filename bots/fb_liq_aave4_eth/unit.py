"""fb_liq_aave4_eth：Ethereum の Aave V4（いちばん大きい Spoke 0x94e7a5dcbe816e498b89ab752661904e2f56c485、借金 約 1.55 億ドル）の清算を、
本番で送るのと同じ取引の eth_call で試算する paper の単位。契約（AaveV4Liquidator）は bots/fb_liq_aave4_op と 1 字も違わない。

作り手：earner-pc（Claude Opus 5.6、2026-12-24）。実資金なし・送信なし・鍵なし。
まねた相手（notes/earners/2026-12-23-ethereum-aave-v4-liquidation.md の追記 12-24）：
  0xfe6e8f41f37e5ae914e830637260d4f222cb91b4 … 証拠の取引 0x3cab3a9991e9bfed52d7f0366681b30d4ec847cbc734a65482acd5d878bb698b（ブロック 26559876 の 30 番目）
    WETH 担保・USDT 借入 31,513.95 を返済。契約に +0.438184 WETH と +2.57 USDT、ガス 0.008753 ETH。
  0x22330d953ae5b6e67cb0251cb55fdaa0f6b00005 … 証拠の取引 0x5fc1b3346b15dca0813620e2844daf3a231f462fcfdee4613c8eee3cbf8e34b2（ブロック 26559872 の 28 番目）
    WBTC 担保・USDC 借入 22,291.46 を返済。契約に +0.660855 WETH と +13.27 USDC、ガス 0.005958 ETH。
確かめたこと（12-24、公開 RPC。12-05 の過去のブロックの状態での eth_call。詳しくは notes/fb/2026-12-24-1030-fb_liq_aave4_eth.md）：
  清算された 100 人のうち 75 人は、1 つ前のブロックの終わりで健全度が 1 を割っていた（前のノートの「36 件中 30 件は同じブロックで割れた」は、相手の中身の流し直しで、弱い測り方だった）。
  同じ契約を 1 つ前のブロックに当てると、24 人中 11 人で利益が出た（最大 1,690.89 ドル）。5 ブロック前では 28 人中 7 人・ガス代の後はほぼ 0。
  ＝ 取れるのは「割れた次のブロック」だけで、ほかの清算人との取り合いになる。勝率は未確認。**この額は過去の状態での計算で、稼いだ額ではない。**
やること（1 回 = 30 秒ごと）：fb_liq_aave4_op と同じ。
  1. 番号 → トークン・桁を Spoke から、値段を Spoke のオラクルから読む。
  2. Borrow・LiquidationCall のログで借り手を集める（新しい側へ進む＋古い側へさかのぼる）。
  3. 全員は少しずつ順に、健全度 1.10 未満・借金 30 ドル以上の人は毎回、getUserAccountData で読む。
  4. 健全度が 1 を割った人は、担保（売り場のあるものだけ）× 借金（USDC・USDT・WETH だけ）の組で liquidate(...) を eth_call で試算する。
  5. ガス後プラスなら sim_positive_step（同じ借り手の同じ機会は 1 回だけ。依頼 intents も初めの 1 回だけ）。
  6. 他人の清算と見比べて won_race / lost_race / unknown を数える。
  7. 担保と借金が同じ通貨の人（利息だけで割れる）は、割れる時刻の見込みを timed に出す。オーナーが許可した 1 人（TIMED_USER）だけ、割れる直前に時刻つきの依頼を出す。
見ていないもの：もう 1 つの Spoke 0x973a023a77420ba610f06b3858ad991df6d85a08（借金 約 2,340 万ドル）、USDG・frxUSD・GHO・EURC・WBTC の借金。
他人の利益は est_net_usd に数えない。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
12-25 の直し（オーナーに届いた指摘 14 点、notes/fb/2026-12-25-aave4-feedback-b.md）：1 回の中の読み取りは全部同じブロック／読めなかった人は「未確認」のまま残す／失敗の後に休む長さは理由で決める／
  ガス代を引いた純益で道と額を選ぶ／ガスを確かめられない試算はプラスに数えない／数え方は stages（見つけた・試算が通った・実行できる・取れた）に分ける。won_race は「先に試算できていた」数で、取れた数ではない。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aave4_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/" + CHAIN
SPOKE = "0x94e7a5dcbe816e498b89ab752661904e2f56c485"
EARNERS = ("0xfe6e8f41f37e5ae914e830637260d4f222cb91b4", "0x22330d953ae5b6e67cb0251cb55fdaa0f6b00005")
EVIDENCE_TX = "0x3cab3a9991e9bfed52d7f0366681b30d4ec847cbc734a65482acd5d878bb698b"
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
MORPHO = "0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb"      # 手数料なし。12-05 のブロック 26559896 に USDC 1.86 億・USDT 2,584 万・WETH 18,951 があった
AAVE = "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2"        # Aave v3 の Pool（手数料あり。Morpho に足りないときだけ）
MANAGER = "0x000000000004444c5dc75cB358380D2e3dE08A90"     # Uniswap v4 の PoolManager（契約の引数。今の道では使わない）
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
USDT = "0xdac17f958d2ee523a2206206994597c13d831ec7"
WBTC = "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599"
CBBTC = "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf"
AAVE_TOKEN = "0x7fc66500c84a76ad7e9c93437bfc5ac33e2ddae9"
LINK = "0x514910771af9ca656af840dff83e8264ecf986ca"
WSTETH = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0"
WEETH = "0xcd5fe23c85820f7b72d0926fc9b05b43e359b7ee"
ZERO = "0x" + "0" * 40
DEBTS = (USDC, USDT, WETH)       # 利益が残る通貨。換金できるお金だけ


# 売り場（Uniswap v3。12-24 に工場 0x1f98431c… の getPool で番地を、balanceOf で中身を 12-05 と今の両方で確かめた。並びは試す順）
TO_WETH = {
    WETH: [[]],
    WBTC: [[["0x4585fe77225b41b697c938b018e2ac67ac5a20c0", 0, WETH, 0]], [["0xcbcdf9626bc03e24f779434178a73a0b4bad62ed", 0, WETH, 0]]],
    CBBTC: [[["0xe8f7c89c5efa061e340f2d2f206ec78fd8f7e124", 0, WBTC, 0], ["0x4585fe77225b41b697c938b018e2ac67ac5a20c0", 0, WETH, 0]]],
    AAVE_TOKEN: [[["0x5ab53ee1d50eef2c1dd3d5402789cd27bb52c1bb", 0, WETH, 0]]],
    LINK: [[["0xa6cc3c2531fdaa6ae1a3ca84c2855806728693e8", 0, WETH, 0]]],
    WSTETH: [[["0x109830a1aaad605bbf02a9dfa7b0b92ec2fb7daa", 0, WETH, 0]]],
    WEETH: [[["0x7a415b19932c0105c82fdb6b720bb01b0cc2cae3", 0, WETH, 0]], [["0x202a6012894ae5c288ea824cbc8a9bfb26a49b93", 0, WETH, 0]]],
}
FROM_WETH = {
    WETH: [[]],
    USDC: [[["0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640", 0, USDC, 0]], [["0x8ad599c3a0ff1de082011efddc58f1908eb6e6d8", 0, USDC, 0]]],
    USDT: [[["0x11b815efb8f581194ae79006d24e0d814b7697f6", 0, USDT, 0]], [["0x4e68ccd3e89f51c3074ca5072bbac773960dfa36", 0, USDT, 0]]],
}
DIRECT = {      # WETH を通らない道
    (WBTC, USDC): [[["0x99ac8ca7087fa4a2a1fb6357269965a2014abc35", 0, USDC, 0]]],
    (WBTC, USDT): [[["0x56534741cd8b152df6d48adf7ac51f75169a83b2", 0, USDT, 0]], [["0x9db9e0e53058c89e5b94e29621a205198648425b", 0, USDT, 0]]],
    (CBBTC, USDC): [[["0xe8f7c89c5efa061e340f2d2f206ec78fd8f7e124", 0, WBTC, 0], ["0x99ac8ca7087fa4a2a1fb6357269965a2014abc35", 0, USDC, 0]]],
    (CBBTC, USDT): [[["0xe8f7c89c5efa061e340f2d2f206ec78fd8f7e124", 0, WBTC, 0], ["0x56534741cd8b152df6d48adf7ac51f75169a83b2", 0, USDT, 0]]],
    (LINK, USDC): [[["0xfad57d2039c21811c8f2b5d5b65308aa99d31559", 0, USDC, 0]]],
}
STABLE = {(USDC, USDT): [[["0x3416cf6c708da44db2624d63ea0aaef7113527c6", 0, USDT, 0]]],
          (USDT, USDC): [[["0x3416cf6c708da44db2624d63ea0aaef7113527c6", 0, USDC, 0]]]}
STABLE_TO_WETH = {
    USDC: [[["0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640", 0, WETH, 0]]],
    USDT: [[["0x11b815efb8f581194ae79006d24e0d814b7697f6", 0, WETH, 0]], [["0x4e68ccd3e89f51c3074ca5072bbac773960dfa36", 0, WETH, 0]]],
}
SELLABLE = (WETH, USDC, USDT, WBTC, CBBTC, AAVE_TOKEN, LINK, WSTETH, WEETH)

GAS_FALLBACK = 1_100_000     # 見積もれないときのガス
L1_FEE_USD = 0.0             # Ethereum 本体なので無し
NATIVE_MIN_USD = 50.0
DRY_ADDR = "0x00000000000000000000000000000000d1a4e001"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000d1a4e002"   # 仮の owner（eth_call の from に使うだけ）

ASK_GAP, ASK_MAX, ONE_ASK = 30, 10, True  # 割れたままの人の依頼を出し直す間隔（秒）と、同じ機会の回数の上限（空振りのガス代を抑える）
STEP_BUDGET_SEC = 24
SIM_GAS = 8_000_000          # 試算のガスの上限（無いと中継に断られて revert_no_data に化ける）
MARKET_TTL = 6 * 3600
HEAVY_SEC, HEAVY_BUDGET_SEC = 20, 5      # さかのぼりと全員の読み直しは 20 秒に 1 回・5 秒まで
SCAN_SEC, RACE_SEC = 5, 15
LOG_CHUNK, MIN_CHUNK, LOG_LAG = 5000, 125, 1
FWD_CHUNKS, BACK_CHUNKS, FWD_START = 3, 6, 2000
BACK_MAX = 2_000_000         # さかのぼる上限（12 秒で 1 ブロック ＝ 約 278 日）
BACK_LIMIT = 24_696_943      # さかのぼりの底。12-25 に、知っている借金が入口の合計の 100% に届いているのを確かめた
MAX_BORROWERS = 40_000
MC_CHUNK, SWEEP_CHUNKS = 60, 10
HOT_HF, HOT_N, HOT_MIN_USD = 1.10, 300, 30.0
MIN_DEBT_USD = 30.0          # これ未満の借金は塵として試算しない
MAX_CANDIDATES, MAX_PAIRS = 5, 3
NEAR_HF = 1.003             # 割れる直前とみなす健全度（値段で動く市場）
TIMED_USER = "0xd185e7fafa5d75c7fcb3ff0844fe4c307d8fd57a"      # 12-24 オーナー許可の 1 件だけ（notes/proposals/2026-12-24-aave4-eth-timed.md）
PRE_SEC, SIM_AHEAD_SEC = 100, 1200      # 割れる見込みの何秒前から依頼を出すか・試算で進める先（見込みのずれの分）
DRIFT_HF, DRIFT_N, DRIFT_MIN_SEC = 1.01, 20, 600      # 利息だけで割れる人の見込み：見る健全度の上・人数・下がり方を測る最短の秒数
DUST_LEFT_USD = 1000.0       # 一部だけ返して残る借金がこれ未満になる額は Spoke が断る（MustNotLeaveDust）
MAX_BONUS = 1.15             # 残る担保を見積もるときの、取り分の多めの見積もり（上限の値はまだ読んでいない）
PROBE_USD, STEP_UP = 300.0, 3.0      # 道を比べるときの額と、額を上げていく倍率（売り場は浅く、12-05 に通ったのは 3 千〜8 千ドルだった）
TOP_ROUTES, REFINE = 2, 3    # 額を上げる道の数と、通らなかった額との間を詰める回数
SESSION = requests.Session()


def sel(sig):
    return keccak.new(digest_bits=256, data=sig.encode()).digest()[:4]


def topic(sig):
    return "0x" + keccak.new(digest_bits=256, data=sig.encode()).hexdigest()


# 12-23 に eth_getLogs で実際のログが返ることを確かめた（引数の数・indexed とも）
T_BORROW = topic("Borrow(uint256,address,address,uint256,uint256)")
T_LIQ = topic("LiquidationCall(uint256,uint256,address,address,bool,uint256,uint256,(int256,int256,uint256),uint256,uint256,uint256)")
LOG_TOPICS = [T_BORROW, T_LIQ]
HOP = "(address,uint8,address,uint256)[]"
S_LIQUIDATE = sel("liquidate(uint8,uint256,uint256,address,uint256," + HOP + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_COUNT = sel("getReserveCount()")
S_RESERVE = sel("getReserve(uint256)")
S_ORACLE = sel("ORACLE()")
S_PRICE = sel("getReservePrice(uint256)")
S_ACCOUNT = sel("getUserAccountData(address)")
S_DEBT = sel("getUserTotalDebt(uint256,address)")
S_SUPPLY = sel("getUserSuppliedAssets(uint256,address)")
S_STATUS = sel("getUserReserveStatus(uint256,address)")
S_BALANCE = sel("balanceOf(address)")
# 契約のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("Unsold(address,uint256)").hex(): ("sim_revert_swap", "Unsold"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("BadSource()").hex(): ("sim_revert_protocol", "BadSource"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("TokenCallFailed()").hex(): ("sim_revert_protocol", "TokenCallFailed"),
    "0x" + sel("HealthFactorNotBelowThreshold()").hex(): ("sim_revert_protocol", "HealthFactorNotBelowThreshold"),
    "0x" + sel("MustNotLeaveDust()").hex(): ("sim_revert_protocol", "MustNotLeaveDust"),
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


def call(to, data, frm=None, override=None, block="latest", gas=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    if gas:
        tx["gas"] = hex(gas)
    return bytes.fromhex(rpc("eth_call", [tx, block] + ([override] if override else []))[2:])


def _mc_part(part, block):
    try:
        return list(decode(["(bool,bytes)[]"], call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), block=block))[0])
    except RpcError as e:
        m = str(e).lower()
        if len(part) > 1 and ("out of gas" in m or "gas required exceeds" in m):      # 重すぎたら半分に割る
            h = len(part) // 2
            return _mc_part(part[:h], block) + _mc_part(part[h:], block)
        raise


def multicall(calls, block="latest"):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        out += _mc_part([(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]], block)
    return out


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def uid(i, user):
    return encode(["uint256", "address"], [i, user])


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
    """未デプロイの契約を仮のアドレスに置く state override（owner・spoke・morpho・aave・manager・weth は slot 0〜5）。"""
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {"0x" + i.to_bytes(32, "big").hex(): "0x" + a[2:].lower().rjust(64, "0")
                                                      for i, a in enumerate((DRY_OWNER, SPOKE, MORPHO, AAVE, MANAGER, WETH))}}}


def liq_data(src, coll_id, debt_id, user, amount, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut, x), ...]（担保の資産 → 借入の資産）。"""
    return S_LIQUIDATE + encode(["uint8", "uint256", "uint256", "address", "uint256", HOP, "uint256"],
                                [src, coll_id, debt_id, user, amount, [tuple(h) for h in route], min_profit])


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))


def net_usd(profit_usd, gas, gas_price_wei, native_usd):
    """(ガス代のドル, 純益)。"""
    cost = gas * gas_price_wei / 1e18 * native_usd + L1_FEE_USD
    return cost, profit_usd - cost


def routes_for(coll, debt):
    """担保 → 借入のルート候補（ここに書いた売り場だけ）。直の道 → WETH を通る道の順。"""
    if coll == debt:
        return [[]]
    if (coll, debt) in STABLE:
        return STABLE[(coll, debt)]
    if coll in STABLE_TO_WETH and debt == WETH:
        return STABLE_TO_WETH[coll]
    if coll in TO_WETH and debt in FROM_WETH:
        via = [a + b for a in TO_WETH[coll] for b in FROM_WETH[debt][:1]] + [TO_WETH[coll][0] + b for b in FROM_WETH[debt][1:]]
        return DIRECT.get((coll, debt), []) + via
    return []


# ---------- 市場・借り手 ----------

def load_market(state, now):
    """番号 → トークン・桁。読めなければ ValueError("market_config_bad")。"""
    if state.get("reserves") and now - state.get("market_t", 0) < MARKET_TTL:
        return
    try:
        n = word_int(call(SPOKE, S_COUNT))
        oracle = word_addr(call(SPOKE, S_ORACLE)[:32])
        rows = multicall([(SPOKE, S_RESERVE + encode(["uint256"], [i])) for i in range(min(n, 200))])
    except Exception:  # noqa: BLE001
        raise ValueError("market_config_bad") from None
    rs = {}
    for i, (ok, r) in enumerate(rows):
        if ok and len(r) >= 224 and 0 < word_int(r, 3) <= 18:      # 7 語（トークン・Hub・番号・桁・…）
            rs[str(i)] = {"t": word_addr(r[:32]), "dec": word_int(r, 3)}
    if not rs or oracle == ZERO or not any(r["t"] in DEBTS for r in rs.values()):
        raise ValueError("market_config_bad")
    state.update({"reserves": rs, "oracle": oracle, "market_t": now})


def read_prices(state, block="latest"):
    """{番号: 1 個のドル}（オラクルは 8 桁）。使う番号だけ。"""
    ids = [i for i, r in state["reserves"].items() if r["t"] in SELLABLE]
    if block != "latest" and READ.get("px"):      # 健全度と同じ呼び出しで、同じブロックの値を読んである
        return {i: READ["px"].get(i, 0) / 1e8 for i in ids}
    res = multicall([(state["oracle"], S_PRICE + encode(["uint256"], [int(i)])) for i in ids], block)
    return {i: (word_int(r) / 1e8 if ok and len(r) >= 32 else 0.0) for i, (ok, r) in zip(ids, res)}


def lender_cash(block="latest"):
    """Morpho Blue が貸せる量 {通貨: 量}。"""
    res = multicall([(t, S_BALANCE + encode(["address"], [MORPHO])) for t in DEBTS], block)
    return {t: (word_int(r) if ok and len(r) >= 32 else 0) for t, (ok, r) in zip(DEBTS, res)}


def get_logs(frm, to):
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": SPOKE, "topics": [LOG_TOPICS]}], 15) or []


def parse_logs(logs):
    """→ (借り手 {addr: block}, 清算 [{block, tx, liquidator, user, coll, debt, amount}])。借り手はどちらも topic の 3 番目。"""
    borrowers, liqs = {}, []
    for lg in logs:
        t = lg.get("topics") or [""]
        if t[0] not in LOG_TOPICS or len(t) < 4:
            continue
        blk, b = int(lg["blockNumber"], 16), "0x" + t[3][-40:].lower()
        borrowers[b] = max(borrowers.get(b, 0), blk)
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        if t[0] == T_LIQ and len(d) >= 96:
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "liquidator": word_addr(d[:32]), "user": b,
                         "coll": int(t[1], 16), "debt": int(t[2], 16), "amount": word_int(d, 2)})
    return borrowers, liqs


def timed_intent(state, res, user, eta):
    """もうすぐ利息で割れる人（12-24 オーナー許可の 1 人だけ）の依頼。割れた後の時刻に進めた試算が通ったときだけ、割れる見込みの時刻（opens_at）を付けて出す。
    送ってよいか・いつ送るかは、送る係（live/ai_live.py の PRE_OPEN_ONCE）が次のブロックの時刻の試算で決める。成績の positive には数えない。"""
    if user != TIMED_USER:
        return
    state["prices"], state["cash"] = read_prices(state), lender_cash()
    pairs = [p for p in pairs_of(positions_of(state, user)) if state["reserves"][str(p[0])]["t"] == state["reserves"][str(p[1])]["t"]]
    if not pairs:
        return
    c, d, debt, _cu, _du = pairs[0]
    amount = debt + debt // 1000 + 1          # 多い分は Spoke が引き取らない
    src = 0 if amount <= state["cash"].get(state["reserves"][str(d)]["t"], 0) else 3
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "gas": hex(SIM_GAS), "data": "0x" + liq_data(src, c, d, user, amount, []).hex()}
    at = int(max(eta, time.time())) + SIM_AHEAD_SEC
    profit = int(rpc("eth_call", [tx, "latest", dry_override(), {"time": hex(at)}]), 16)
    res["timed_sim"] = {"user": user, "at": at, "profit_raw": str(profit)}
    if profit > 0:
        res.setdefault("intents", []).append({"chain": CHAIN, "opens_at": int(eta), "why": f"{user[:10]} 利息で割れる（開く前）{profit / 1e18:.5f} WETH",
                                              "data": "0x" + liq_data(src, c, d, user, amount, [], profit * 9 // 10).hex()})


def forecast(state, res, now):
    """担保と借金が同じ 1 種類の通貨の人は、値段に関係なく利息だけで割れる。割れる時刻を、健全度の下がり方から見積もって残す（依頼を出すのは許可の 1 人だけ。timed_intent）。
    見本：12-24 10:36 の 0xd185e7fa…（WETH 担保・WETH 借金 約 4.1 万ドル、健全度 1.0000748、1 日に 0.0000162 ずつ下がる → 12-29 03:34 JST ごろ）。"""
    rows, old = [], state.get("drift", {})
    ok, px = READ.get("ok", ()), {state["reserves"][i]["t"]: p for i, p in READ.get("px", {}).items() if i in state["reserves"]}
    near = sorted(((v[1], b, v[0], v[2] if len(v) > 2 else now, len(v) < 3 or b in ok) for b, v in state.get("acct", {}).items()
                   if v and v[0] >= HOT_MIN_USD and 1 <= v[1] < DRIFT_HF))[:DRIFT_N]
    keep, ids = {}, list(state["reserves"])
    for hf, b, debt, at, fresh in near:      # 12-27：at＝値を読んだ時刻。読めなかった回は前の観測のまま（前の値を今の観測として使うと、見込みが後ろへずれていた）
        d = old.get(b)
        p = px.get(d["tok"], 0) if d else 0
        fresh = fresh and (p > 0 or not (d and d.get("px")))
        if not (d or fresh):
            continue
        # 返した・足した（健全度が上がった、借金が 1% 以上動いた）、または 1 日たったら（割れるまで約 2 時間を切った人は除く）、測り始めと中身を読み直す
        # 12-27：借金はドルで届くので、その通貨の値動きの分（k）を除いて比べる（前は ETH が 1% 動くたびに測り直し、割れる直前の 10 分に当たると時刻が出なかった）
        k = p / d["px"] if p and d.get("px") else 1
        if fresh and (not d or hf > d["hf"] + 1e-12 or abs(debt - d["debt"] * k) > 0.01 * d["debt"] * k or (at - d["t"] > 86400 and (hf - 1) > 0.1 * (d["hf"] - hf))):
            st = multicall([(SPOKE, S_STATUS + uid(int(i), b)) for i in ids])
            if not all(ok and len(x) >= 64 for ok, x in st):
                continue
            coll = {state["reserves"][i]["t"] for i, (_, x) in zip(ids, st) if word_int(x, 0)}
            owe = {state["reserves"][i]["t"] for i, (_, x) in zip(ids, st) if word_int(x, 1)}
            tok = next(iter(coll)) if len(coll) == 1 and coll == owe else ""
            d = {"t": at, "hf": hf, "debt": debt, "tok": tok, "px": px.get(tok, 0)}
        keep[b] = d
        if d["tok"] and at - d["t"] >= DRIFT_MIN_SEC and d["hf"] > hf:
            eta = at + (hf - 1) * (at - d["t"]) / (d["hf"] - hf)
            rows.append({"user": b, "token": d["tok"], "debt_usd": round(debt, 2), "hf": round(hf, 9), "eta": int(eta),
                         "eta_jst": time.strftime("%Y-%m-%d %H:%M JST", time.gmtime(eta + 9 * 3600))})
            if b == TIMED_USER and eta - now <= PRE_SEC + HEAVY_SEC:
                # 12-27：依頼のファイルは回ごとに書き直される。毎ブロック動く間、ここは HEAVY_SEC おき（1 回おき）にしか通らず、間の回が依頼を空で消していた。割れる直前は毎回通す
                state["heavy_t"] = state["scan_t"] = 0
            if eta - now <= PRE_SEC:
                try:
                    timed_intent(state, res, b, eta)
                except Exception as e:  # noqa: BLE001
                    res["timed_error"] = str(e)[:120]
    state["drift"] = keep
    res["timed"], res["timed_watch"] = sorted(rows, key=lambda x: x["eta"])[:5], sum(1 for d in keep.values() if d["tok"])


def positions_of(state, user, block="latest"):
    """売れる担保と、返せる借金だけ → {"colls": [(番号, ドル)], "debts": [(番号, 量, ドル)]}（どちらもドルの大きい順）"""
    prices = state["prices"]
    ids = [i for i in prices if prices[i] > 0]
    calls = []
    for i in ids:
        calls += [(SPOKE, S_STATUS + uid(int(i), user)), (SPOKE, S_SUPPLY + uid(int(i), user)), (SPOKE, S_DEBT + uid(int(i), user))]
    res = multicall(calls, block)
    colls, debts = [], []
    for k, i in enumerate(ids):
        (oks, st), (okc, c), (okd, d) = res[3 * k:3 * k + 3]
        r = state["reserves"][i]
        usd = prices[i] / 10 ** r["dec"]
        if oks and len(st) >= 64 and okc and word_int(st, 0) and word_int(c):      # 担保として使っている分だけ
            colls.append((int(i), word_int(c) * usd))
        if okd and len(d) >= 32 and word_int(d) and r["t"] in DEBTS:
            debts.append((int(i), word_int(d), word_int(d) * usd))
    if not (colls and debts) and not all(ok for ok, _ in res):      # 12-27：読めなかった欄があるなら「無い」と決めない
        raise RpcError({"message": "positions unreadable"})
    return {"colls": sorted(colls, key=lambda x: -x[1]), "debts": sorted(debts, key=lambda x: -x[2])}


def pairs_of(pos):
    """試す（担保, 借金）の組。清算できる大きさ（小さい方のドル）の大きい順。"""
    out = [(c, d, dq, cu, du) for c, cu in pos["colls"] for d, dq, du in pos["debts"]]      # 担保と借金が同じ通貨のこともある（売らずに返せる）
    return sorted((p for p in out if min(p[3], p[4]) >= MIN_DEBT_USD), key=lambda p: -min(p[3], p[4]))[:MAX_PAIRS]


def amounts_for(debt_amt, debt_usd, coll_usd, bonus=MAX_BONUS):
    """試す返済額（小さい順）。一部だけ返して、残る借金か残る担保が DUST_LEFT_USD 未満になる額は Spoke が断るので外す
    （担保の側も同じ：12-05 のブロック 160413501、担保 1,920.63 ドルで 901〜1,762 USDC は MustNotLeaveDust、1,800 以上は通った）。
    最後は全部か、担保を取り切る額。多すぎる分は Spoke が引き取らない（1,800 と 3,000 で利益が同じだった）。"""
    top = int(debt_amt * min(1.001, 1.02 * coll_usd / debt_usd)) + 1
    hi = min(debt_usd - DUST_LEFT_USD * 1.02, (coll_usd - DUST_LEFT_USD * 1.02) / bonus)
    xs, x = [], PROBE_USD
    while x < hi:
        xs.append(int(debt_amt / debt_usd * x))
        x *= STEP_UP
    if hi > PROBE_USD:
        xs.append(int(debt_amt / debt_usd * hi))
    return [v for v in xs if v < top] + [top]


def simulate(state, user, pair, deadline, reverts, block="latest"):
    """本番と同じ取引を eth_call。→ 道ごとの最良 [{src, route, amount, profit, data}]（全部取り消しなら空）"""
    c, d, debt_amt, coll_usd, debt_usd = pair
    rs = state["reserves"]
    routes = routes_for(rs[str(c)]["t"], rs[str(d)]["t"])
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return []
    override, cash = dry_override(), state["cash"].get(rs[str(d)]["t"], 0)

    def attempt(route, amount):
        if amount <= 0 or time.time() > deadline:
            return None
        src = 0 if amount <= cash else 3
        data = liq_data(src, c, d, user, amount, route)
        try:
            profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override, block=block, gas=SIM_GAS))[0]
        except Exception as e:  # noqa: BLE001
            reverts.append(classify_revert(e))
            return None
        return {"src": src, "route": route, "amount": amount, "profit": profit, "data": data}

    sizes = amounts_for(debt_amt, debt_usd, coll_usd, max(MAX_BONUS, bonus_of(state, c, MAX_BONUS)))
    got = [g for g in (attempt(rt, sizes[0]) for rt in routes) if g]      # いちばん小さい額で道を比べて、良い 2 本だけ額を上げる
    if not got and len(sizes) > 1:
        got = [g for g in (attempt(rt, sizes[0] // 6) for rt in routes) if g]
        sizes = [sizes[0] // 6] + sizes
    for best in sorted(got, key=lambda g: -g["profit"])[:TOP_ROUTES]:
        rt, above = best["route"], None
        for a in sizes[1:]:                   # 小さい額から。通らないか利益が減ったら、良かった額との間を詰める
            g = attempt(rt, a)
            if not g or g["profit"] <= best["profit"]:
                above = a
                break
            best = g
        if above not in (None, sizes[-1]) and not g and reverts and reverts[-1][0] not in ("sim_revert_swap", "sim_negative"):
            g = attempt(rt, sizes[-1])        # 12-27：途中の額だけ断られることがある（残りが塵になる・1 回だけ読めない）。売り場が浅いのでなければ、取り切る額も一度試す
            if g and g["profit"] > best["profit"]:
                best, above = g, None
        for _ in range(REFINE if above else 0):
            mid = (best["amount"] + above) // 2
            g = attempt(rt, mid)
            if g and g["profit"] > best["profit"]:
                best = g
            else:
                above = mid
        got.append(best)
    top = {}
    for g in got:
        k = json.dumps(g["route"])
        if k not in top or g["profit"] > top[k]["profit"]:
            top[k] = g
    return list(top.values())


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


# ---------- この入口だけの試算 ----------

def best_of(state, user, block, deadline, reverts):
    """（担保, 借金）の組ごとに試す。→ (組の一覧, 通った試算 [{src, route, amount, profit, data, pair, usd}])"""
    pairs, out = pairs_of(positions_of(state, user, block)), []
    for p in pairs:
        dec, price = state["reserves"][str(p[1])]["dec"], state["prices"][str(p[1])]
        out += [{**g, "pair": p, "usd": g["profit"] / 10 ** dec * price} for g in simulate(state, user, p, deadline, reverts, block)]
    return pairs, out


def evaluate(state, user, debt_usd, hf, now, deadline, reverts, block, gas_price, native_usd):
    """（担保, 借金）の組 × 道 × 額から、ガス代を引いた純益がいちばん多いもの。→ (記録に残す中身, 最良)。試すものが無ければ (理由, None)。"""
    pairs, cands = best_of(state, user, block, deadline, reverts)
    if not pairs:                        # 売れる担保か、返せる借金が無い。12-27：値段が欠けた回は決めない（10 分休まず、次の回に聞き直す）
        return "not_sellable" if all(state["prices"].values()) else "price_unreliable", None
    best = pick_net(cands, gas_price, native_usd, block)
    p = best["pair"] if best else pairs[0]
    return {"coll_id": p[0], "debt_id": p[1], "debt_usd": round(p[4], 2), "coll_usd": round(p[3], 2), **({"src": best["src"]} if best else {})}, best


def ask_data(best, user, min_profit):
    return liq_data(best["src"], best["pair"][0], best["pair"][1], user, best["amount"], best["route"], min_profit)


def prepare(state, block):
    """試算の前の読み取り（値段・貸し手の残高）。→ ガスの通貨の値段（ドル）"""
    state["prices"], state["cash"] = read_prices(state, block), lender_cash(block)
    return next((p for i, p in state["prices"].items() if state["reserves"][i]["t"] == WETH), 0.0)


def extras(state):
    return {}


# ===== 共通の直し 2026-12-25 ここから（fb_liq_aave4_* の 8 本に同じ文を写してある。import はしない。ずれは tests/test_fb_liq_aave4_common_1225.py が見る） =====
# 決まり：1 回の中の読み取りは全部同じブロック（head）で聞く／読めなかった人は「前と同じ」ではなく「未確認」／試算を休む長さは失敗の理由で決める
NEAR_SEC, NEAR_GAP = 20, 2.0       # もうすぐ割れる人がいる回だけ、この秒数の間、新しいブロックごとに見直す（runner が毎ブロック動かす単位では使わない）
PX_MOVE = 0.01                     # 値段がこれ以上動いたら、全員を読み直す
PROFIT_BIG = 10.0                  # 「純益 10 ドル以上」の線
MIN_RETRY_SEC = 10                 # 一時的でない失敗の後、条件が動いても最低これだけは空ける
GAS_STEPS = (0.01, 0.1, 1.0, 10.0)      # ガス代（ドル）の分け方
COVER_OK, COVER_SEC = 0.995, 3600  # 知っている借金 ÷ 入口の借金。これより少なければ、さかのぼりの下限をさらに下げる
MAX_GAS_CHECKS = 3                 # 1 人について、ガスを見積もって比べる道の数
# 失敗の理由 → (最初に休む秒数, いちばん長く休む秒数)。続けて同じ理由なら 2 倍ずつ。下の retry_ok の条件（借金・健全度・ガス代の動き）があれば待たない
RETRY = {"rpc": (0, 60), "budget_cut": (0, 30), "gas_unverified": (0, 60), "price_unreliable": (0, 60), "sim_revert_protocol": (15, 300),
         "sim_revert_swap": (30, 600), "sim_negative": (30, 600), "sim_revert_route": (600, 3600), "not_sellable": (600, 3600), "dust_skipped": (3600, 6 * 3600)}
BACK_REST_SEC, BACK_MIN_CHUNK, CHUNK_REGROW, BUSY_BACK_SEC = 150, 500, 20, 120      # 古い側が断られたら休む秒数・狭める下限・この回数読めたら幅を 2 倍に戻す・忙しい間の間隔
S_ALL_DEBT, S_LIQ_CONFIG = sel("getReserveTotalDebt(uint256)"), sel("getLiquidationConfig()")
S_BONUS, S_PREMIUM = sel("getLiquidationBonus(uint256,address,uint256)"), sel("FLASHLOAN_PREMIUM_TOTAL()")
READ = {}                          # この回に、head のブロックで読めた人（回の始めに空にする）


def rpc(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    pinned = method in ("eth_call", "eth_estimateGas") and len(params) > 1 and str(params[1]).startswith("0x")
    for n in range(2):
        try:
            r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
        except requests.exceptions.ConnectionError:
            time.sleep(0.2)          # 中継の接続切れは 1 回だけ新しい接続でやり直す
            r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
        j = r.json()
        if "error" not in j:
            return j["result"]
        e = RpcError(j["error"])
        if n or not pinned or e.data or rpc_kind(e) != "rpc_lag":
            raise e
        time.sleep(0.4)              # 答えた先がまだこのブロックを持っていない：1 回だけ待って聞き直す


def account_of(ret):
    """getUserAccountData の戻り値（7 語：危険度・担保の率の平均・健全度 1e18・担保のドル 1e26・借金のドル 1e53・担保の数・借金の数）→ (借金のドル, 健全度)。借金なしは None。"""
    debt = word_int(ret, 4)
    return (debt / 1e53, min(word_int(ret, 2) / 1e18, 1e9)) if debt > 0 else None


def read_accounts(bs, block="latest"):
    """→ {addr: (借金のドル, 健全度) か None}。読めなかった人は入らない。"""
    rows = multicall([(SPOKE, S_ACCOUNT + encode(["address"], [b])) for b in bs], block)
    return {b: account_of(ret) for b, (ok, ret) in zip(bs, rows) if ok and len(ret) >= 224}


def last_read(v):
    """借り手の控え [借金, 健全度, 読んだ時刻] の時刻。前の版の控え（時刻なし）は 0。"""
    return v[2] if v and len(v) > 2 else 0


def watch_list(state):
    """毎回読む人：割れそうな人（健全度の低い順）と、割れている小口（試算する大きさ以上）、結果を見届けていない人。"""
    seen = state.get("acct", {})
    hot = sorted((b for b, v in seen.items() if v and v[1] < HOT_HF and (v[0] >= HOT_MIN_USD or (v[1] < 1 and v[0] >= MIN_DEBT_USD))), key=lambda b: seen[b][1])
    state["hot_over"] = max(0, len(hot) - HOT_N)          # 毎回の枠に入らない人数。その人たちは順番の読み直しで読む（捨てない）
    now, moved = time.time(), state.get("px_move_t", 0)   # 1.03 以上の人が割れるには値段が 3% 動く必要がある：ふだんは 15 秒おき、値段が 1% 動いたらすぐ
    hot = [b for b in hot[:HOT_N] if seen[b][1] < 1.03 or now - last_read(seen[b]) >= 15 or last_read(seen[b]) < moved]
    return list(dict.fromkeys([b for b in list(state.get("episodes", {})) + list(state.get("watch", {})) if b in state.get("borrowers", {})] + hot))


def due_sec(v):
    """読み直すまでの秒数。割れるまで遠い人ほど長い（新しく借りた人・値段が動いた時はすぐ）。"""
    if v[0] < MIN_DEBT_USD:
        return 1800
    return 0 if v[1] < HOT_HF else 60 if v[1] < 1.25 else 180 if v[1] < 2 else 600


def due_accounts(state, now, n, hot=()):
    """順番に読み直す人（多くて n 人）：まだ読んでいない人 → 期限の来た人（健全度の低い順） → 借金の無い人を少しずつ。"""
    known, seen = state.get("borrowers", {}), state.get("acct", {})
    if n <= 0:
        return []
    out = [b for b in known if b not in seen][:n]
    moved = state.get("px_move_t", 0)
    late = [b for b, v in seen.items() if v and b not in hot and (now - last_read(v) >= due_sec(v) or last_read(v) < moved)]
    out += sorted(late, key=lambda b: seen[b][1])[:n - len(out)]
    idle = [b for b, v in seen.items() if not v]
    k = min(len(idle), n - len(out), max(1, n // 10))      # 借金の無い人は、次に借りた時に Borrow のログで分かる
    if k > 0:
        at = state.get("sweep_at", 0) % len(idle)
        state["sweep_at"] = at + k
        out += idle[at:at + k]
    return out


def note_prices(state, rows, now):
    """入口のオラクルの値段（生の値）を覚え、基準から PX_MOVE 以上動いたら全員の読み直しを始める。オラクルが答えない資産は 0（試算に使わない）。"""
    px = {i: word_int(r) if ok and len(r) >= 32 else 0 for i, (ok, r) in zip(state["reserves"], rows)}
    READ["px"], ref = px, state.get("px_ref") or {}
    moved = set(ref) != set(px) or any(p and ref[i] and abs(p / ref[i] - 1) >= PX_MOVE for i, p in px.items())
    if moved and ref:
        state["px_move_t"], state["heavy_t"] = int(now), 0
    # 12-27：欠けた資産の基準は前のまま残し、基準の無い資産は読めた値で埋める（前は 0 が基準に入り、戻った後の値動きに気づけなかった）
    state["px_ref"] = {i: (p if moved or not ref.get(i) else ref[i]) or ref.get(i, 0) for i, p in px.items()}


def unhealthy(state, res, block="latest"):
    """健全度 < 1 の借り手 [(addr, 借金のドル, 健全度)]（借金が大きい順）。**この回に block で読めた人だけ**を返す。
    読めなかった人の前の値は、割れたとも戻ったとも扱わない（READ["ok"] に入らない）。値段も同じ呼び出しで読む。"""
    known, seen, now = state.setdefault("borrowers", {}), state.setdefault("acct", {}), time.time()
    for b in [b for b in seen if b not in known]:
        seen.pop(b)
    ok_set = READ.setdefault("ok", set())
    hot = watch_list(state)
    due = due_accounts(state, now, SWEEP_CHUNKS * MC_CHUNK if state.get("heavy", True) else 0, set(hot))
    order = [b for b in dict.fromkeys(hot + due) if b not in ok_set]
    n_hot, i, tries, bad_reads = sum(1 for b in hot if b not in ok_set), 0, 0, 0
    ask_px = [] if READ.get("px") else [(state["oracle"], S_PRICE + encode(["uint256"], [int(k)])) for k in state["reserves"]]
    room = -(len(order) + len(ask_px)) % MC_CHUNK      # 最後のまとめ読みの空きには、読んだのがいちばん古い人を入れる（呼び出しの数は増えない）
    if room:
        inside = ok_set | set(order)
        order += sorted((b for b, v in seen.items() if v and b not in inside), key=lambda b: last_read(seen[b]))[:room]
    while i < len(order) or ask_px:
        if i >= n_hot and i and time.time() - now > HEAVY_BUDGET_SEC:      # 割れそうな人は必ず、残りは時間のある分だけ
            break
        part = order[i:i + max(1, MC_CHUNK - len(ask_px))]
        try:
            rows = multicall(ask_px + [(SPOKE, S_ACCOUNT + encode(["address"], [b])) for b in part], block)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "accounts:" + str(e)[:120])
            tries += 1
            if tries > 1 or i >= n_hot:
                break
            continue                     # 割れそうな人の分は 1 回だけ聞き直す
        if ask_px:
            note_prices(state, rows[:len(ask_px)], now)
            rows, ask_px = rows[len(ask_px):], []
            if state.get("px_move_t") == int(now):            # 値段が動いた：割れそうな人は次の回を待たずに読む
                inside = set(order) | ok_set
                extra = [b for b in watch_list(state) if b not in inside]
                order[i + len(part):i + len(part)] = extra
                n_hot += len(extra)
        for b, (ok, ret) in zip(part, rows):
            if ok and len(ret) >= 224:
                v = account_of(ret)
                seen[b] = [*v, int(now)] if v else None
                ok_set.add(b)
            else:
                bad_reads += 1
        i += len(part)
    live = {b: v for b, v in seen.items() if v}
    near = sorted((v[1], b) for b, v in live.items() if v[0] >= HOT_MIN_USD and v[1] >= 1)[:3]
    res.update({"hot": len(hot), "hot_over": state.get("hot_over", 0), "hot_unread": sum(1 for b in hot if b not in ok_set), "read_failed": bad_reads,
                "accounts_known": len(seen), "with_debt": len(live), "debt_total_usd": round(sum(v[0] for v in live.values())), "heavy": state.get("heavy", True),
                "nearest": [{"user": b, "hf": round(h, 5), "debt_usd": round(live[b][0], 2)} for h, b in near],
                "oldest_read_sec": int(now - min((last_read(v) for v in live.values()), default=now))})
    return sorted(((b, seen[b][0], seen[b][1]) for b in ok_set if seen.get(b) and 0 < seen[b][1] < 1), key=lambda x: -x[1])


# ---------- ログ（新しい側と、古い側のさかのぼり） ----------

def heavy_due(state):
    """重い読み取り（さかのぼり・全員の読み直し）をしてよい回か。1 回の step に 1 度だけ呼ぶ。"""
    now = time.time()
    state["heavy"] = now - state.get("heavy_t", 0) >= HEAVY_SEC
    if state["heavy"]:
        state["heavy_t"] = now
    return state["heavy"]


def scan(state, head, res, busy=False):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす）。→ 新しい側の清算の一覧。
    busy（割れた人・割れる直前の人がいる）の間は、古い側は BUSY_BACK_SEC に 1 回だけ＝過去のログ読みで見張りを止めない。"""
    known = state.setdefault("borrowers", {})
    for b in globals().get("SEED_USERS", ()):
        known.setdefault(b.lower(), 0)
    tip = max(0, head - LOG_LAG)
    if "fwd" not in state:
        state["fwd"] = max(0, tip - FWD_START)
        state["back"] = state["fwd"]
        state["back_floor"] = min(state["fwd"], max(0, tip - BACK_MAX))
    if BACK_LIMIT < state["fwd"]:
        state["back_floor"] = max(state["back_floor"], BACK_LIMIT)
    if "SEED_HEX" in globals():
        apply_seed(state, known)
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    fresh = []

    def shrink(e, where):
        k = rpc_kind(e)
        fail(res, k, where + ":" + str(e)[:120])
        state["back_ok"] = 0
        if k == "rpc_range":
            state["chunk"] = max(MIN_CHUNK, chunk // 2)
        elif where == "logs_back":
            state["back_rest"] = time.time() + BACK_REST_SEC
            state["chunk"] = max(BACK_MIN_CHUNK, chunk // 2)     # 古いログは 100 ブロックずつに割られる。幅が広いほど途中の 1 回の断りで全部やり直しになる

    for _ in range(FWD_CHUNKS):
        frm = state["fwd"]
        to = min(frm + chunk - 1, tip)
        if frm > to:
            break
        try:
            b, liqs = parse_logs(get_logs(frm, to))
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_fwd")
            break
        known.update({k: max(v, known.get(k, 0)) for k, v in b.items()})
        touch(state, b)
        fresh += liqs
        state["fwd"] = to + 1
    back_t = time.time()
    heavy = heavy_due(state)          # 休んでいる間も、全員の健全度の読み直しは続ける
    go = heavy and back_t >= state.get("back_rest", 0) and (not busy or back_t - state.get("back_t", 0) >= BUSY_BACK_SEC)
    for _ in range(BACK_CHUNKS if go else 0):
        if time.time() - back_t > HEAVY_BUDGET_SEC:
            break
        to = state["back"] - 1
        frm = max(state["back_floor"], to - chunk + 1)
        if to < frm:
            break
        state["back_t"] = back_t
        try:
            b, _liqs = parse_logs(get_logs(frm, to))
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_back")
            break
        for k, v in b.items():
            known.setdefault(k, v)
        state["back"] = frm
        state["back_ok"] = state.get("back_ok", 0) + 1
        if chunk < LOG_CHUNK and state["back_ok"] >= CHUNK_REGROW:
            chunk = state["chunk"] = min(LOG_CHUNK, chunk * 2)
            state["back_ok"] = 0
    trim_borrowers(state)
    return fresh


# ---------- 失敗の後、いつ試し直すか ----------

def hold(state, user, kind, now, debt, hf, gas_price):
    """試算が通らなかった人を休ませる。理由・そのときの借金・健全度・ガス代を覚え、どれかが動けば待たずに試す（retry_ok）。"""
    old, k = state["skip"].get(user), "rpc" if kind.startswith("rpc_") else kind
    n = min(old["n"] + 1, 12) if isinstance(old, dict) and old.get("k") == k else 1
    first, top = RETRY.get(k, (30, 300))
    wait = min(top, first * 2 ** (n - 1)) if first else (0 if n <= 3 else min(top, 5 * 2 ** (n - 4)))      # 一時的な失敗は 3 回まで続けて試す
    state["skip"][user] = {"k": k, "n": n, "t": now, "until": now + wait, "debt": debt, "hf": hf, "gp": gas_price}


def retry_ok(rec, now, debt, hf, gas_price):
    """もう試してよいか。塵は借金が 1.5 倍になった時、ほかは借金 1%・健全度 0.0005 の動き、赤字だった人はガス代が 2 割下がった時も。"""
    if not isinstance(rec, dict) or now >= rec["until"]:
        return True
    if now - rec["t"] < MIN_RETRY_SEC:   # 値段が動き続ける間、毎ブロック全部の道を試し直さない
        return False
    if rec["k"] == "dust_skipped":
        return debt >= 1.5 * rec["debt"]
    return abs(debt - rec["debt"]) > 0.01 * rec["debt"] or abs(hf - rec["hf"]) >= 0.0005 or (rec["k"] == "sim_negative" and 0 < gas_price <= 0.8 * rec["gp"])


def pick_todo(state, bad, now, gas_price):
    """この回に試す人。休んでいる人を除き、いちばん長く試していない人から（同じなら借金の大きい順）＝人数の上限で後ろの人がずっと試されないことを無くす。"""
    skip = state.setdefault("skip", {})
    for b in [b for b, r in skip.items() if not isinstance(r, dict) or b not in state.get("borrowers", {}) or (b in READ["ok"] and b not in {x[0] for x in bad})]:
        skip.pop(b)                      # 前の版の控え・割れていないと確かめた人。読めなかった人の控えは残す
    tried = {b: t for b, t in state.get("tried", {}).items() if b in state.get("watch", {})}
    asked = state.get("asked", {}) if now - (state.get("ask_last") or ["", 0])[1] >= 70 else {}      # 送る係が次の 1 本を受け取れる回は、依頼が届いた数の少ない人から
    got = lambda b: asked[b][1] if isinstance(asked.get(b), (list, tuple)) else 0  # noqa: E731
    ready = sorted((x for x in bad if x[1] >= MIN_DEBT_USD and retry_ok(skip.get(x[0]), now, x[1], x[2], gas_price)), key=lambda x: (got(x[0]), tried.get(x[0], 0), -x[1]))
    state["tried"] = tried
    return ready[:MAX_CANDIDATES], len(ready)


# ---------- 割れてから終わるまでの記録（見つけた・試算が通った・実行できると確かめた・自分が取った を分けて数える） ----------

def count(state, key, n=1):
    cum = state.setdefault("stages", {})
    cum[key] = round(cum.get(key, 0) + n, 6)


def open_watch(state, bad, head, now):
    """割れているのを初めて見た人を記録する（同じ人は、割れていないと確かめるまで 1 回）。"""
    watch = state.setdefault("watch", {})
    for b, debt, _hf in bad:
        if debt < MIN_DEBT_USD:          # 塵は試算しないので、見つけた数にも入れない
            continue
        if b not in watch:
            watch[b] = {"b": head, "t": int(now), "s": []}
            count(state, "detected")
        watch[b].pop("gone", None)


def note_stage(state, user, stage, net=None, gas_usd=None):
    """1 人の 1 回の機会につき、段ごとに 1 回だけ数える。stage：negative・sim_positive・gas_unverified・executable。"""
    w = state.get("watch", {}).get(user)
    if w is None or stage in w["s"]:
        return False
    w["s"].append(stage)
    count(state, stage)
    if gas_usd is not None and stage in ("negative", "executable"):
        name = next((f"<{g:g}" for g in GAS_STEPS if gas_usd < g), f">={GAS_STEPS[-1]:g}")
        row = state.setdefault("by_gas_usd", {}).setdefault(name, {"negative": 0, "positive": 0, "net_ge10": 0})
        row["positive" if stage == "executable" else "negative"] += 1
        if stage == "executable" and net >= PROFIT_BIG:
            row["net_ge10"] += 1
            count(state, "net_ge10")
    return True


def close_watch(state, bad, head):
    """終わった機会を閉じる。閉じるのは「割れていない・借金が無い」と**読めた**人だけで、そのブロックまでのログを読んでから（他人の清算との見比べが先）。
    読めなかった人（未確認）は開いたまま＝次に読めた時に、同じ機会をもう一度プラスと数えない。→ 未確認の人数"""
    watch, eps, bad_set, unread = state.setdefault("watch", {}), state.setdefault("episodes", {}), {x[0] for x in bad}, 0
    for b in list(dict.fromkeys(list(watch) + list(eps))):
        if b in bad_set:
            continue
        if b not in state.get("borrowers", {}):
            watch.pop(b, None), eps.pop(b, None)
        elif b not in READ["ok"]:
            unread += 1
        elif state.get("fwd", 0) > watch.setdefault(b, {"b": head, "t": 0, "s": []}).setdefault("gone", head):
            watch.pop(b), eps.pop(b, None)
            count(state, "closed")
    return unread


def judge_races(state, fresh, known_before, res):
    """他人の清算と見比べる。CLAUDE.md 3 の won_race（先に出せていたか）は「実行できると確かめた試算が、相手のブロックより前にあった」数で、**取れた数ではない**。
    取れた数は landed（清算した人が自分の契約）。段ごとの数は stages：first_seen（割れたのを先に見ていた）・first_sim（先に試算が通っていた）・first_executable・landed。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps, watch, by = state.setdefault("episodes", {}), state.setdefault("watch", {}), state.setdefault("liquidators", {})
    ctx = globals().get("RUNNER_CTX") or {}
    own = {str(a).lower() for k in ("contracts", "executors") for c, a in (ctx.get(k) or {}).items() if c == CHAIN}
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep, w = eps.get(lq["user"]), watch.get(lq["user"])
        count(state, "liquidations")
        if lq["liquidator"].lower() in own:
            count(state, "landed")
            eps.pop(lq["user"], None)
            continue
        if w and lq["block"] > w["b"]:
            count(state, "first_seen")
            if "sim_positive" in w["s"] and lq["block"] > w.get("sim_b", w["b"]):      # sim_b：最初に黒字と出たブロック。12-27：前は見つけたブロックだけを比べ、清算の後に通った試算も「先」に数えた
                count(state, "first_sim")
        if ep and lq["block"] > ep["block"]:
            race["won_race"] += 1
            count(state, "first_executable")
            state.setdefault("won", []).append({"user": lq["user"], "our_block": ep["block"], "their_block": lq["block"],
                                               "their_tx": lq["tx"], "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"]})
            state["won"] = state["won"][-10:]
            eps.pop(lq["user"], None)
        elif lq["user"] in known_before:
            race["lost_race"] += 1
            fail(res, "race_lost")
        else:
            race["unknown"] += 1
        if w:                            # 清算の後もまだ割れていれば、次からは別の機会として数える
            w.update({"b": max(w["b"], lq["block"]), "s": w["s"] if w.get("sim_b", 0) > lq["block"] else []})
    if len(by) > 200:
        state["liquidators"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:100])
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race


# ---------- ガスと純益 ----------

def gas_of(data, block="latest"):
    """→ (ガス, 出所)。出所：estimate（見積もれた）・call_cap（見積もりは断られたが、このガスの上限の eth_call は通った＝多くてもこれだけ）・
    unverified（どちらも確かめられない＝実行できるか未確認。プラスに数えない・依頼も出さない）。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, block, dry_override()]), 16), "estimate"
    except Exception:  # noqa: BLE001
        pass
    for g in (GAS_FALLBACK, 2 * GAS_FALLBACK):
        try:
            call(DRY_ADDR, data, frm=DRY_OWNER, override=dry_override(), block=block, gas=g)
            return g, "call_cap"
        except RpcError as e:
            if rpc_kind(e) == "rpc_lag" or "capacity" in str(e):
                break
        except Exception:  # noqa: BLE001
            break
    return GAS_FALLBACK, "unverified"


def pick_net(cands, gas_price, native_usd, block="latest"):
    """通った試算（"usd"＝ガスの前の利益、"data"）から、**ガス代を引いた純益**がいちばん多いもの。
    ガスの前の利益が、いまの一番の純益より小さい道は、ガス代が 0 でも勝てないので見積もらない。"""
    best = None
    for g in sorted(cands, key=lambda g: -g["usd"])[:MAX_GAS_CHECKS]:
        if best and best["gas_src"] != "unverified" and g["usd"] <= best["net"]:
            break
        gas, src = gas_of(g["data"], block)
        cost, net = net_usd(g["usd"], gas, gas_price, native_usd)
        if best is None or (src != "unverified", net) > (best["gas_src"] != "unverified", best["net"]):
            best = {**g, "gas": gas, "gas_src": src, "cost": cost, "net": net}
    return best


# ---------- オンチェーンの値の確かめ・借り手の網羅率 ----------

def load_terms(state, res, now):
    """清算の目標の健全度・取り分・フラッシュローンの手数料を入口と貸し手から読む（市場の設定と同じ 6 時間ごと）。読めなければ前の値か、ファイルに書いた値を使う。"""
    if now - (state.get("terms") or {}).get("t", 0) >= MARKET_TTL:
        try:
            ids, lender = list(state["reserves"]), globals().get("LENDER") or globals().get("AAVE") or ZERO
            rows = multicall([(SPOKE, S_LIQ_CONFIG), (lender, S_PREMIUM)] + [
                (SPOKE, S_BONUS + encode(["uint256", "address", "uint256"], [int(i), ZERO, 9 * 10 ** 17])) for i in ids])
            if rows[0][0] and len(rows[0][1]) >= 96:
                state["terms"] = {"t": int(now), "target_hf": word_int(rows[0][1]) / 1e18, "max_bonus_hf": word_int(rows[0][1], 1) / 1e18,
                                  "flash_fee_bps": word_int(rows[1][1]) if rows[1][0] and len(rows[1][1]) >= 32 else None,
                                  "bonus": {i: word_int(r) / 1e4 for i, (ok, r) in zip(ids, rows[2:]) if ok and len(r) >= 32}}
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "terms:" + str(e)[:120])
    t = res["terms"] = dict(state.get("terms") or {})
    if t:                                # ファイルに書いた値とのずれ（試算は読んだ値を使う）
        top = globals().get("MAX_BONUS") or globals().get("BONUS") or 0
        t["differs"] = [k for k, bad in (("target_hf", "TARGET_HF" in globals() and abs(t["target_hf"] - TARGET_HF) > 1e-9),
                                         ("bonus", max(t["bonus"].values(), default=0) > top + 1e-9), ("flash_fee", t["flash_fee_bps"] not in (None, 5))) if bad]


def bonus_of(state, reserve_id, default):
    """この担保の取り分（健全度 0.9 のときの上限）。読めていなければファイルに書いた値。"""
    return (state.get("terms") or {}).get("bonus", {}).get(str(reserve_id)) or default


def check_coverage(state, res, now, block="latest"):
    """知っている借り手の借金の合計 ÷ 入口の借金の合計。さかのぼりが下限まで終わっても足りなければ、下限を BACK_LIMIT（入口ができる前のブロック）へ向けて下げる。"""
    c = state.get("coverage") or {}
    short = c.get("known", 1) < COVER_OK and state.get("back", 0) <= state.get("back_floor", 0) and state.get("back_floor", 0) > BACK_LIMIT
    if (short or now - c.get("t", 0) >= COVER_SEC) and READ.get("px"):
        ids = list(state["reserves"])
        try:
            rows = multicall([(SPOKE, S_ALL_DEBT + encode(["uint256"], [int(i)])) for i in ids], block)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "coverage:" + str(e)[:120])
            rows = []
        if rows and all(ok and len(r) >= 32 for ok, r in rows):
            if any(word_int(r) and not READ["px"][i] for i, (_, r) in zip(ids, rows)):      # 12-27：借金のある資産の値段が欠けた回は決めない（分母が小さくなり、足りているように見えた）。5 分後に聞き直す
                state["coverage"] = {**c, "t": int(now) - COVER_SEC + 300}
                return
            total = sum(word_int(r) / 10 ** state["reserves"][i]["dec"] * READ["px"][i] / 1e8 for i, (_, r) in zip(ids, rows))
            known = sum(v[0] for v in state.get("acct", {}).values() if v)
            c = state["coverage"] = {"t": int(now), "debt_onchain_usd": round(total), "known": round(known / total, 4) if total > 0 else 1.0}
            unread = any(b not in state["acct"] for b in state.get("borrowers", {}))
            if c["known"] < COVER_OK and not unread and state.get("back", 0) <= state.get("back_floor", 0) > BACK_LIMIT:
                state["back_floor"] = max(BACK_LIMIT, state["back_floor"] - BACK_MAX)


def trim_borrowers(state):
    """人数の上限を超えたら、借金の無いと分かっている人だけを古い順に外す（また借りればログで戻る）。借金のある人・まだ読んでいない人は外さない。"""
    known, seen = state["borrowers"], state.get("acct", {})
    over = len(known) - MAX_BORROWERS
    if over > 0:
        for b in sorted((b for b in known if b in seen and not seen[b]), key=lambda b: known[b])[:over]:
            known.pop(b)


def touch(state, users):
    """新しいログに出た人：控えの健全度は古い。すぐ読み直す。"""
    seen = state.get("acct", {})
    for b in users:
        if seen.get(b):
            seen[b] = [*seen[b][:2], 0]
        else:
            seen.pop(b, None)


def near_users(state):
    """割れる直前の人（健全度 1 以上 NEAR_HF 未満、試算する大きさ以上）。"""
    return [b for b, v in state.get("acct", {}).items() if v and v[0] >= MIN_DEBT_USD and 1 <= v[1] < NEAR_HF][:MC_CHUNK]


def follow_near(state, res, t0):
    """割れる直前の人がいる回だけ、NEAR_SEC の間、新しいブロックごとにその人だけを読む（1 ブロック 2 呼び出し）。割れたら同じ回の中ですぐ試算する。
    runner が毎ブロック動かす単位（本番に置いたもの。RUNNER_CTX がある）は、次の回がすぐ来るので使わない。"""
    again = res.pop("again", 0)
    if globals().get("RUNNER_CTX") or res.get("intents"):
        return
    if again:                            # 順番の読み直しで、割れている人が新しく見つかった：次の回（30 秒後）まで待たない
        _step(state, res)
        res.pop("again", 0)
        return
    last = res.get("head", 0)
    while time.time() - t0 < NEAR_SEC and near_users(state):
        time.sleep(NEAR_GAP)
        try:
            head = int(rpc("eth_blockNumber", []), 16)
            if head <= last:
                continue
            last, users = head, near_users(state)
            rows = read_accounts(users, hex(head))
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "near:" + str(e)[:120])
            return
        res["near_polls"] = res.get("near_polls", 0) + 1
        for b, v in rows.items():
            state["acct"][b] = [*v, int(time.time())] if v else None
        if any(v and 0 < v[1] < 1 for v in rows.values()):
            res["near_hits"] = res.get("near_hits", 0) + 1
            _step(state, res)
            res.pop("again", 0)
            return


# ---------- 1 回 ----------

def ask_ok(state, eps, user, now):
    """この借り手の依頼を（もう一度）出すか。割れたままで試算がプラスの間だけ、ASK_GAP 秒ごとに ASK_MAX 回まで（送る係が捨てた依頼を出し直すため）。
    送る直前の試算・閉じ込めの確認・間隔・金額の上限は送る係が今までどおり守る。"""
    asked = state.setdefault("asked", {})
    for u in [u for u in asked if u not in eps or not isinstance(asked[u], (list, tuple))]:      # 終わった機会（と、初めて見る機会）は数え直す
        asked.pop(u)
    t, n = asked.get(user, (0, 0))
    who, at = state.get("ask_last") or ("", 0)
    late = who == user or now - at >= 70             # 送る係は 60 秒に 1 本（10 秒は、この回の長さと受け渡しの分）。別の人の依頼の直後に出した分は捨てられるので、回数に数えない
    if len(eps) > 1 and (now - at < 70 if who == user else 55 <= now - at < 70):
        return False                                 # ほかにも待っている人がいる：同じ人の出し直しと、送る係の枠が空く境目では出さない（いつも同じ人が枠に当たるのを防ぐ）
    if n >= ASK_MAX or (now - t < ASK_GAP and (who == user or not late)):
        return False
    if late:
        state["ask_last"] = [user, int(now)]
    asked[user] = [int(now), n + (1 if late else 0)]
    return True


def _step(state, res):
    t0 = time.time()
    READ.clear()
    head = int(rpc("eth_blockNumber", []), 16)
    block = hex(head)                    # この回の健全度・値段・残高・試算・ガスの見積もりは全部このブロックで読む
    try:
        load_market(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "Spoke の番号・オラクルが読めない")
        res["errors"] += 1
        return
    first, known_before = "fwd" not in state, set(state.get("borrowers", {}))
    fresh = scan(state, head, res) if first else []
    race = judge_races(state, fresh, known_before, res)
    if not first:
        state["heavy"] = False          # 全員の読み直しは、下のログ読みの後だけ（割れた人の試算を先に）
    bad = unhealthy(state, res, block)
    open_watch(state, bad, head, t0)
    eps = state.setdefault("episodes", {})
    native_usd, gas_price = 0.0, int(rpc("eth_gasPrice", []), 16) if bad else 0
    todo, ready = pick_todo(state, bad, t0, gas_price)
    if todo:
        native_usd = prepare(state, block)
    cands, revert_detail, positive_now = [], {}, 0
    deadline = max(t0 + STEP_BUDGET_SEC, time.time() + 14)      # 試算の持ち時間は、読み終わってから 14 秒は取る
    for user, debt_usd, hf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        rest = lambda kind: hold(state, user, kind, t0, debt_usd, hf, gas_price)  # noqa: B023,E731
        state["tried"][user] = round(t0, 3)
        if native_usd < NATIVE_MIN_USD:
            fail(res, "price_unreliable", "ガスの通貨の値段が取れない")
            continue
        reverts = []
        try:
            info, best = evaluate(state, user, debt_usd, hf, t0, deadline, reverts, block, gas_price, native_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            rest(rpc_kind(e))
            continue
        if isinstance(info, str):       # 塵・売れる担保か返せる借金が無い
            fail(res, info)
            rest(info)
            continue
        res["opportunities"] += 1
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        c = {"user": user, "hf": round(hf, 5), **info, "block": head}
        cands.append(c)
        if best is None:
            kinds = [k for k, _ in reverts] or ["sim_revert_protocol"]
            c["result"] = max(set(kinds), key=kinds.count)
            fail(res, c["result"])
            rest(next((k for k in kinds if k.startswith("rpc_") or k == "budget_cut"), c["result"]))      # 最後まで試せていないなら、すぐ試し直す
            continue
        net, cost = best["net"], best["cost"]
        c.update({"result": "sim_ok", "hops": len(best["route"]), "amount": str(best["amount"]), "profit_usd": round(best["usd"], 6),
                  "gas": best["gas"], "gas_src": best["gas_src"], "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        if net <= 0:
            fail(res, "sim_negative")
            note_stage(state, user, "negative", net, cost)
            rest("sim_negative")
            continue
        if note_stage(state, user, "sim_positive"):
            state["watch"][user]["sim_b"] = head
        if best["gas_src"] == "unverified":      # 実行できるか未確認：プラスに数えない・依頼も出さない・すぐ試し直す
            c["result"] = "gas_unverified"
            fail(res, "gas_unverified")
            note_stage(state, user, "gas_unverified")
            rest("gas_unverified")
            continue
        note_stage(state, user, "executable", net, cost)
        state["skip"].pop(user, None)
        positive_now += 1
        new = user not in eps           # 同じ借り手の同じ機会は 1 回だけ数える
        if ask_ok(state, eps, user, t0):
            # 本番の依頼。送り先は送る係（live の固定のプログラム）がデプロイした契約に決まる。minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル",
                                                  "data": "0x" + ask_data(best, user, min_profit_floor(best["profit"], best["usd"], cost)).hex()})
        if new:
            eps[user] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        if ONE_ASK and res.get("intents"):
            break                       # 残りの人の試算を待たずに送る係へ渡す（残りは次の回が先に見る）
    dust = sum(1 for x in bad if x[1] < MIN_DEBT_USD)
    if dust:
        fail(res, "dust_skipped")
    if not todo:
        fail(res, "no_opportunity")
    if not first and t0 - state.get("scan_t", 0) >= (RACE_SEC if todo else SCAN_SEC):
        state["scan_t"], known_before = t0, set(state.get("borrowers", {}))
        fresh = scan(state, head, res, busy=bool(todo or near_users(state)))
        race = judge_races(state, fresh, known_before, res)
        if state.get("heavy"):
            seen_bad = {x[0] for x in bad}
            bad = unhealthy(state, res, block)          # 順番の読み直し（この回に読んだ人は聞き直さない）
            open_watch(state, bad, head, t0)
            res["again"] = sum(1 for x in bad if x[0] not in seen_bad and x[1] >= MIN_DEBT_USD)
            if "forecast" in globals():
                try:
                    forecast(state, res, time.time())
                except Exception as e:  # noqa: BLE001  見込みは記録だけ。失敗しても清算の見張りは止めない
                    res["timed_error"] = str(e)[:120]
            if not todo:
                load_terms(state, res, t0)
                check_coverage(state, res, t0, block)
    unread = close_watch(state, bad, head)
    span = max(1, state.get("fwd", 0) - BACK_LIMIT)
    by = state.get("liquidators", {})
    res.update({
        "head": head, "reserves": len(state["reserves"]), "borrowers": len(state.get("borrowers", {})),
        "unhealthy_accounts": len(bad), "dust_accounts": dust, "skipped_accounts": len(bad) - ready, "waiting_candidates": ready - len(todo), "unverified_open": unread,
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"), "chunk": state.get("chunk", LOG_CHUNK)},
        "logs_done": round(1 - min(1, max(0, state.get("back", 0) - BACK_LIMIT) / span), 4), "coverage": state.get("coverage"),
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"), "won_examples": state.get("won", [])[-3:],
        "stages": state.get("stages", {}), "by_gas_usd": state.get("by_gas_usd", {}),
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5], "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        # いまもプラスか確かめられない人がいる回は None ＝ runner が「続いた・消えた」のどちらにも数えない
        "sim_positive_now": positive_now if all(b in READ["ok"] for b in eps) else None, "open_episodes": len(eps), "candidates": cands[:5], "revert_detail": revert_detail,
        "native_usd": round(native_usd, 4), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2), **extras(state),
    })


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    t0 = time.time()
    try:
        _step(state, res)
        follow_near(state, res, t0)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        k = rpc_kind(e)
        res["fail_kind"][k] = res["fail_kind"].get(k, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res
# ===== 共通の直し 2026-12-25 ここまで =====


# AaveV4Liquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x6080604052600436106100a8575f3560e01c80637a4e4ecf116100625780637a4e4ecf146101aa578063819faf7b146101c95780638da5cb5b146101e857806391dd734614610206578063d8fbc83314610232578063fa461e3314610251575f80fd5b80631b11d0ff146100b35780632996af88146100e757806331f57072146101145780633fc8cef31461013557806347bfbcc61461016c578063481c6a751461018b575f80fd5b366100af57005b5f80fd5b3480156100be575f80fd5b506100d26100cd366004611bb8565b610270565b60405190151581526020015b60405180910390f35b3480156100f2575f80fd5b50610106610101366004611c3d565b61036e565b6040519081526020016100de565b34801561011f575f80fd5b5061013361012e366004611cf5565b610653565b005b348015610140575f80fd5b50600554610154906001600160a01b031681565b6040516001600160a01b0390911681526020016100de565b348015610177575f80fd5b50600154610154906001600160a01b031681565b348015610196575f80fd5b50600454610154906001600160a01b031681565b3480156101b5575f80fd5b506101336101c4366004611d3d565b6106f0565b3480156101d4575f80fd5b50600354610154906001600160a01b031681565b3480156101f3575f80fd5b505f54610154906001600160a01b031681565b348015610211575f80fd5b50610225610220366004611d67565b6107b6565b6040516100de9190611df3565b34801561023d575f80fd5b50600254610154906001600160a01b031681565b34801561025c575f80fd5b5061013361026b366004611e0c565b610cd6565b6003545f906001600160a01b03163314158061029557506001600160a01b0384163014155b806102a35750600654600114155b156102c157604051630d84beff60e31b815260040160405180910390fd5b5f61030b876102d08882611e6f565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610d5692505050565b9050876001600160a01b0316816001600160a01b03161461033f57604051630d84beff60e31b815260040160405180910390fd5b6003546103609089906001600160a01b031661035b898b611e6f565b61101e565b506001979650505050505050565b5f80546001600160a01b03163314610399576040516330cd747160e01b815260040160405180910390fd5b600654156103ba57604051633ef3337560e01b815260040160405180910390fd5b60048311156103dc5760405163c4c321d160e01b815260040160405180910390fd5b5f6103e6896111f1565b90505f6103f2896111f1565b90508415610448576001600160a01b0381168686610411600182611e82565b81811061042057610420611e95565b90506080020160400160208101906104389190611ea9565b6001600160a01b0316141561045f565b806001600160a01b0316826001600160a01b031614155b1561047d5760405163c4c321d160e01b815260040160405180910390fd5b60016006556040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104c6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104ea9190611ec4565b905061051f8c838a8e8e8e8d8d60405160200161050b959493929190611edb565b604051602081830303815290604052611263565b6040516370a0823160e01b81523060048201525f906001600160a01b038416906370a0823190602401602060405180830381865afa158015610563573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105879190611ec4565b9050818111610596575f6105a0565b6105a08282611e82565b9450858510156105d25760405163c7cdcdad60e01b815260048101869052602481018790526044015b60405180910390fd5b5f60065580156105f3575f546105f39084906001600160a01b031683611381565b604080516001600160a01b0386811682528581166020830152918101879052908b16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a25050505098975050505050505050565b6002546001600160a01b0316331415806106705750600654600114155b1561068e57604051630d84beff60e31b815260040160405180910390fd5b5f6106cf848585858080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610d5692505050565b6002549091506106ea9082906001600160a01b03168661101e565b50505050565b5f546001600160a01b0316331461071a576040516330cd747160e01b815260040160405180910390fd5b6001600160a01b03821661079b5760055f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0826040518263ffffffff1660e01b81526004015f604051808303818588803b158015610775575f80fd5b505af1158015610787573d5f803e3d5ffd5b50506005546001600160a01b031694505050505b5f546107b29083906001600160a01b031683611381565b5050565b6004546060906001600160a01b0316331415806107e457506004546007546001600160a01b03908116911614155b806107f25750600654600114155b1561081057604051630d84beff60e31b815260040160405180910390fd5b5f808061081f85870187611feb565b9250925092505f836060015160011660011490505f81801561084e57506005546001600160a01b038581169116145b610858578361085a565b5f5b90505f82801561087c575060055460408701516001600160a01b039081169116145b61088a57856040015161088c565b5f5b90505f816001600160a01b0316836001600160a01b03161090505f336001600160a01b031663f3cd914c6040518060a00160405280856108cc57866108ce565b875b6001600160a01b03168152602001856108e757876108e9565b865b6001600160a01b0316815260200160208c60600151901c62ffffff16815260200160088c60600151901c60020b81526020015f6001600160a01b0316815250604051806060016040528086151581526020018a61094590612072565b8152602001866109695773fffd8963efd1fc6a506488495d951d5263988d25610970565b6401000276a45b6001600160a01b03168152506040518363ffffffff1660e01b815260040161099992919061208c565b6020604051808303815f875af11580156109b5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109d99190611ec4565b90505f80836109ed5782608084901d6109f4565b608083901d835b915091505f82600f0b121580610a0d57505f81600f0b13155b15610a2b5760405163c4c321d160e01b815260040160405180910390fd5b5f610a3583612110565b6001600160801b031690506001600160a01b038716610b1057600554604051632e1a7d4d60e01b8152600481018390526001600160a01b0390911690632e1a7d4d906024015f604051808303815f87803b158015610a91575f80fd5b505af1158015610aa3573d5f803e3d5ffd5b50505050336001600160a01b03166311da60b4826040518263ffffffff1660e01b815260040160206040518083038185885af1158015610ae5573d5f803e3d5ffd5b50505050506040513d601f19601f82011682018060405250810190610b0a9190611ec4565b50610bd2565b604051632961046560e21b81526001600160a01b0388166004820152339063a5841194906024015f604051808303815f87803b158015610b4e575f80fd5b505af1158015610b60573d5f803e3d5ffd5b50505050610b6f873383611381565b336001600160a01b03166311da60b46040518163ffffffff1660e01b81526004016020604051808303815f875af1158015610bac573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bd09190611ec4565b505b604051630b0d9c0960e01b81526001600160a01b03871660048201523060248201526001600160801b03831660448201819052903390630b0d9c09906064015f604051808303815f87803b158015610c28575f80fd5b505af1158015610c3a573d5f803e3d5ffd5b5050506001600160a01b0388169050610cb25760055f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0826040518263ffffffff1660e01b81526004015f604051808303818588803b158015610c9a575f80fd5b505af1158015610cac573d5f803e3d5ffd5b50505050505b60405180602001604052805f8152509c505050505050505050505050505b92915050565b6007546001600160a01b031633141580610cf957506008546001600160a01b0316155b80610d075750600654600114155b15610d2557604051630d84beff60e31b815260040160405180910390fd5b5f808513610d335783610d35565b845b600854909150610d4f906001600160a01b03163383611381565b5050505050565b5f805f80606085806020019051810190610d70919061213d565b929650909450925090505f610d84856111f1565b9050610d8f846111f1565b6040516370a0823160e01b81523060048201529096505f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610dd6573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dfa9190611ec4565b600154909150610e159088906001600160a01b03168c61101e565b6001546040516330be9d1b60e21b815260048101889052602481018790526001600160a01b038681166044830152606482018d90525f60848301529091169063c2fa746c9060a4015f604051808303815f87803b158015610e74575f80fd5b505af1158015610e86573d5f803e3d5ffd5b5050600154610ea292508991506001600160a01b03165f61101e565b825115610f7b576040516370a0823160e01b815230600482015281906001600160a01b038416906370a0823190602401602060405180830381865afa158015610eed573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f119190611ec4565b610f1b9190611e82565b90505f5b8351811015610f7957610f4c848281518110610f3d57610f3d611e95565b60200260200101518484611446565b9150838181518110610f6057610f60611e95565b6020908102919091010151604001519250600101610f1f565b505b6040516370a0823160e01b81523060048201525f906001600160a01b038916906370a0823190602401602060405180830381865afa158015610fbf573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610fe39190611ec4565b9050898110156110105760405163ba0e3cc360e01b815260048101829052602481018b90526044016105c9565b505050505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b179052925183929187169161107791612258565b5f604051808303815f865af19150503d805f81146110b0576040519150601f19603f3d011682016040523d82523d5f602084013e6110b5565b606091505b50915091508115806110e357508051158015906110e35750808060200190518101906110e19190612273565b155b1561110157604051631fa04fcd60e11b815260040160405180910390fd5b825f0361110f575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b1790529151918716916111669190612258565b5f604051808303815f865af19150503d805f811461119f576040519150601f19603f3d011682016040523d82523d5f602084013e6111a4565b606091505b5090925090508115806111d357508051158015906111d35750808060200190518101906111d19190612273565b155b15610d4f57604051631fa04fcd60e11b815260040160405180910390fd5b6001546040516377778db360e01b8152600481018390525f916001600160a01b0316906377778db39060240160e060405180830381865afa158015611238573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061125c9190612292565b5192915050565b8360ff165f036112fc576002546001600160a01b031661129657604051637bbdd1c960e01b815260040160405180910390fd5b60025460405163701195a160e11b81526001600160a01b039091169063e0232b42906112ca90869086908690600401612326565b5f604051808303815f87803b1580156112e1575f80fd5b505af11580156112f3573d5f803e3d5ffd5b505050506106ea565b8360ff16600303611368576003546001600160a01b031661133057604051637bbdd1c960e01b815260040160405180910390fd5b6003546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c906112ca9030908790879087905f9060040161234c565b604051637bbdd1c960e01b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916113dc9190612258565b5f604051808303815f865af19150503d805f8114611415576040519150601f19603f3d011682016040523d82523d5f602084013e61141a565b606091505b50915091508115806111d357508051158015906111d35750808060200190518101906111d19190612273565b5f8115806114695750826001600160a01b031684604001516001600160a01b0316145b156114875760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa1580156114cb573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906114ef9190611ec4565b60408087015190516370a0823160e01b81523060048201529192505f916001600160a01b03909116906370a0823190602401602060405180830381865afa15801561153c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906115609190611ec4565b90505f86604001516001600160a01b0316866001600160a01b0316109050866020015160ff165f0361169c578651600780546001600160a01b039283166001600160a01b0319918216811790925560088054938a16939091169290921790915563128acb08308388816115e75773fffd8963efd1fc6a506488495d951d5263988d256115ee565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015611655573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906116799190612394565b5050600780546001600160a01b0319908116909155600880549091169055611a27565b866020015160ff1660010361179b57600454600780546001600160a01b0319166001600160a01b03928316908117909155604080518a5184166020808301919091528b015160ff1681830152908a015183166060808301919091528a0151608082015291881660a083015260c08201879052906348c894919060e0016040516020818303038152906040526040518263ffffffff1660e01b81526004016117439190611df3565b5f604051808303815f875af115801561175e573d5f803e3d5ffd5b505050506040513d5f823e601f3d908101601f1916820160405261178591908101906123b6565b50600780546001600160a01b0319169055611a27565b866020015160ff166002036118ea576117b886885f01518761101e565b86516060880151604051630f7c084960e21b815260ff600883901c8116600f90810b6004840152921690910b6024820152604481018790525f60648201526001600160a01b0390911690633df02124906084016020604051808303815f875af1158015611827573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061184b9190611ec4565b5061185a86885f01515f61101e565b60055460408801516001600160a01b03908116911614801561187b57505f47115b156118e55760055f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b1580156118cd575f80fd5b505af11580156118df573d5f803e3d5ffd5b50505050505b611a27565b866020015160ff16600303611a0e5786516040516378a051ad60e11b8152600481018790526001600160a01b0388811660248301529091169063f140a35a90604401602060405180830381865afa158015611947573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061196b9190611ec4565b935061197b86885f015187611381565b86516001600160a01b031663022c0d9f826119965785611998565b5f5b836119a3575f6119a5565b865b6040516001600160e01b031960e085901b16815260048101929092526024820152306044820152608060648201525f608482015260a4015f604051808303815f87803b1580156119f3575f80fd5b505af1158015611a05573d5f803e3d5ffd5b50505050611a27565b60405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f9086906001600160a01b038916906370a0823190602401602060405180830381865afa158015611a6d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611a919190611ec4565b611a9b9190611e6f565b905083811115611ada5786611ab08583611e82565b604051633c85dd3960e11b81526001600160a01b03909216600483015260248201526044016105c9565b60408089015190516370a0823160e01b815230600482015284916001600160a01b0316906370a0823190602401602060405180830381865afa158015611b22573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611b469190611ec4565b611b509190611e82565b98975050505050505050565b6001600160a01b0381168114611b70575f80fd5b50565b5f8083601f840112611b83575f80fd5b50813567ffffffffffffffff811115611b9a575f80fd5b602083019150836020828501011115611bb1575f80fd5b9250929050565b5f805f805f8060a08789031215611bcd575f80fd5b8635611bd881611b5c565b955060208701359450604087013593506060870135611bf681611b5c565b9250608087013567ffffffffffffffff811115611c11575f80fd5b611c1d89828a01611b73565b979a9699509497509295939492505050565b60ff81168114611b70575f80fd5b5f805f805f805f8060e0898b031215611c54575f80fd5b8835611c5f81611c2f565b975060208901359650604089013595506060890135611c7d81611b5c565b94506080890135935060a089013567ffffffffffffffff80821115611ca0575f80fd5b818b0191508b601f830112611cb3575f80fd5b813581811115611cc1575f80fd5b8c60208260071b8501011115611cd5575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b5f805f60408486031215611d07575f80fd5b83359250602084013567ffffffffffffffff811115611d24575f80fd5b611d3086828701611b73565b9497909650939450505050565b5f8060408385031215611d4e575f80fd5b8235611d5981611b5c565b946020939093013593505050565b5f8060208385031215611d78575f80fd5b823567ffffffffffffffff811115611d8e575f80fd5b611d9a85828601611b73565b90969095509350505050565b5f5b83811015611dc0578181015183820152602001611da8565b50505f910152565b5f8151808452611ddf816020860160208601611da6565b601f01601f19169290920160200192915050565b602081525f611e056020830184611dc8565b9392505050565b5f805f8060608587031215611e1f575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611e43575f80fd5b611e4f87828801611b73565b95989497509550505050565b634e487b7160e01b5f52601160045260245ffd5b80820180821115610cd057610cd0611e5b565b81810381811115610cd057610cd0611e5b565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611eb9575f80fd5b8135611e0581611b5c565b5f60208284031215611ed4575f80fd5b5051919050565b5f60808083018884526020886020860152604060018060a01b03808a1660408801526060608060608901528489865260a0890190508a95505f5b8a811015611f6b578635611f2881611b5c565b8416825286860135611f3981611c2f565b60ff168287015286850135611f4d81611b5c565b84168286015286830135838301529587019590870190600101611f15565b509d9c50505050505050505050505050565b634e487b7160e01b5f52604160045260245ffd5b6040516080810167ffffffffffffffff81118282101715611fb457611fb4611f7d565b60405290565b604051601f8201601f1916810167ffffffffffffffff81118282101715611fe357611fe3611f7d565b604052919050565b5f805f83850360c0811215611ffe575f80fd5b608081121561200b575f80fd5b50612014611f91565b843561201f81611b5c565b8152602085013561202f81611c2f565b6020820152604085013561204281611b5c565b6040820152606085810135908201529250608084013561206181611b5c565b9295929450505060a0919091013590565b5f600160ff1b820161208657612086611e5b565b505f0390565b5f61012060018060a01b0380865116845280602087015116602085015262ffffff6040870151166040850152606086015160020b60608501528060808701511660808501528451151560a0850152602085015160c08501528060408601511660e085015250806101008401526121078184015f815260200190565b95945050505050565b5f81600f0b6f7fffffffffffffffffffffffffffffff19810361213557612135611e5b565b5f0392915050565b5f805f806080808688031215612151575f80fd5b85519450602080870151945060408088015161216c81611b5c565b8095505060608089015167ffffffffffffffff8082111561218b575f80fd5b818b0191508b601f83011261219e575f80fd5b8151818111156121b0576121b0611f7d565b6121be868260051b01611fba565b818152868101925060079190911b83018601908d8211156121dd575f80fd5b928601925b818410156122465787848f0312156121f8575f80fd5b612200611f91565b845161220b81611b5c565b81528488015161221a81611c2f565b818901528487015161222b81611b5c565b818801528486015186820152835292870192918601916121e2565b9a9d999c50979a505050505050505050565b5f8251612269818460208701611da6565b9190910192915050565b5f60208284031215612283575f80fd5b81518015158114611e05575f80fd5b5f60e082840312156122a2575f80fd5b60405160e0810181811067ffffffffffffffff821117156122c5576122c5611f7d565b60405282516122d381611b5c565b815260208301516122e381611b5c565b8060208301525060408301516040820152606083015160608201526080830151608082015260a083015160a082015260c083015160c08201528091505092915050565b60018060a01b0384168152826020820152606060408201525f6121076060830184611dc8565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f9061237e90830185611dc8565b905061ffff831660808301529695505050505050565b5f80604083850312156123a5575f80fd5b505080516020909101519092909150565b5f602082840312156123c6575f80fd5b815167ffffffffffffffff808211156123dd575f80fd5b818401915084601f8301126123f0575f80fd5b81518181111561240257612402611f7d565b612415601f8201601f1916602001611fba565b915080825285602082850101111561242b575f80fd5b61243c816020840160208601611da6565b5094935050505056fea26469706673582212200928cc8e5f05257067902431b2ad19395e25816dc358cd37c72da3d30bc7e5cb64736f6c63430008180033"

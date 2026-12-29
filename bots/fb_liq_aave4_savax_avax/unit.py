"""fb_liq_aave4_savax_avax：Avalanche の Aave V4 の、sAVAX 担保・WAVAX 借入だけの入口（Spoke 0x3b517594277c67307cf2d7cbe6fe1d4399b68c41、借金 約 730 万ドル）の
清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。契約（AaveV4Liquidator）は bots/fb_liq_aave4_avax と 1 字も違わない（引数の Spoke だけ違う）。

作り手：builder（Claude Opus 5.6、2026-12-24）。実資金なし・送信なし・鍵なし。
なぜ：担保も借金も AVAX に連動するので、値下がりの日ではなく、借りる利息が sAVAX の利回りを上回った分だけで割れる（notes/fb/2026-12-24-1120-aave4-unseen-spokes.md）。
まねた相手：0x255f5640c45edd611db6145a7638ad15e845be6b
  証拠の取引 0xcaabfc815552a39f6297e65541b250691b71643b03d47396f386f192defb8ce2（Ethereum のブロック 26573564。**同じ形の別の入口**、wstETH 担保・WETH 借入の
  Spoke 0xe1900480ac69f0b296841cd01cc37546d92f35cd）で 1.870825 WETH を返済し +0.009693 WETH、ガス 0.0000646 ETH。
正直な限界：**この入口そのものの清算はまだ見つけていない。** 相手がこのチェーンに居るかも未確認。数字は notes/fb/2026-12-24-1130-fb_liq_aave4_savax_avax.md。
  取り分は 1%（getLiquidationBonus が 10100）。返せるのは健全度が 1.035 に戻るまで（満額で借金の約 46%）。
  売り場はほぼ 1 つ（プール 0x65b9016c。12-24 11:15 に 1,000・10,000・50,000 個で sAVAX の率より 0.09%・0.49%・0.54% 安い）。ここが 1% より安くなると黒字にならない。

やること（1 回 = 30 秒ごと）：fb_liq_aave4_avax と同じ。借り手をログで集める → 全員は順に、割れそうな人は毎回、健全度を読む → 割れた人は
  AaveV4Liquidator.liquidate(...) を eth_call で試算（Aave v3 のフラッシュローン → 清算 → 売る → 返す）→ ガス後プラスなら依頼（intents）を出す
  → 他人の清算と見比べて won_race / lost_race / unknown を数える。
  健全度 1.02 未満の人は、1 日以上の下がり方から割れる時刻の見込みを timed に出す（記録だけ。割れる前の人への依頼は出さない）。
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
NAME = "fb_liq_aave4_savax_avax"
CHAIN = "avalanche"
RELAY = "http://127.0.0.1:8545/paper/avalanche"

# ---------- 市場ごとの設定（このクラウドの作業場からはチェーンを読めないので、起動のたびにオンチェーンで確かめる） ----------
SPOKE = "0x3b517594277c67307cf2d7cbe6fe1d4399b68c41"      # Aave V4 の、sAVAX 担保・WAVAX 借入だけの Spoke
LENDER = "0x794a61358D6845594F94dc1DB02A252b5b4814aD"     # Aave v3 の Pool（フラッシュローンを借りるだけ。手数料 0.05%）
EARNERS = ("0x255f5640c45edd611db6145a7638ad15e845be6b",)
EVIDENCE_TX = "0xcaabfc815552a39f6297e65541b250691b71643b03d47396f386f192defb8ce2"   # Ethereum の同じ形の入口
SAVAX = "0x2b2c81e08f1af8835a78bb2a90ae924ace0ea4be"
EVIDENCE_ASSETS = (SAVAX, "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7")   # 担保・借入（12-24 に getReserve で番号 0・1）
SEED_USERS = ()
UNIT_USD = 10 ** 8            # オラクルの目盛り（decimals() = 8、ドル建て）
DEBT_SCALE = 1e53             # getUserAccountData の借金の目盛り（担保は 1e26）
TARGET_HF = 1.035             # getLiquidationConfig の 1 つ目（12-24 に読んだ）
BONUS, CF = 1.01, 0.95        # 取り分（getLiquidationBonus）と担保の率（getUserAccountData の 2 つ目）
WNATIVE = "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7"    # WAVAX（markets.json の native）
USDC = "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e"       # 稼ぎ手ノート（2026-12-17-avalanche-0x2c08916e.md）の表記で USDC
# sAVAX → WAVAX の売り場（12-24 に工場から全部引いた。ほかの集中流動性のプールは空。Trader Joe の LB は契約が扱えない）
EVIDENCE_POOLS = ("0x65b9016c376604fe0af38c1e336ffcec0f8ecbbd",)       # 集中流動性（種類 0、WAVAX 約 20.5 万個）
EVIDENCE_V2_POOLS = ("0x4b946c91c2b1a7d7c40fb3c130cdfbaf8389094d", "0x4e9a38f05c38106c1cf5c145df24959ec50ff70d")   # Trader Joe v1（1.3 万個）・Pangolin
ALL_EVIDENCE_POOLS = EVIDENCE_POOLS + EVIDENCE_V2_POOLS
ZERO = "0x" + "0" * 40
MIDS = ()                                                # 直のプールだけ（USDC・WETH.e との組はどれも空に近い）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ()                                         # 起動時に相手のプールの factory() から引く（state["venues"]）
V3_FEES = (100, 500, 2500, 3000, 10000)                   # これに相手のプールの fee() を足す
CL_FACTORY = "0xae6e5c62328ade73ceefd42228528b70c8157d0d"  # 12-23：相手のプール 0xf01449c0・0x65b9016c の factory()。getPool(a,b,int24) で引く（uint24 では答えない）
CL_TICKS = (1, 5, 10, 50, 100, 200)
V2_FACTORIES = ()
MAX_FACTORIES = 4
NATIVE_MIN_USD = 0.2         # ネイティブ（AVAX）の価格がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.0             # Avalanche（C チェーン）は L1 に載せる分が無い
HEAVY_SEC = 20            # 古いログのさかのぼりと全員の読み直しは 20 秒に 1 回。ほかの回は割れそうな人だけを見て速く回す（12-23：サーバーで 1 回 16〜26 秒かかっていた）
LOG_CHUNK = 5000             # 1 回の eth_getLogs の幅（断られたら半分にする）。Spoke のイベントは少ない（100 万ブロックで Borrow 200〜300 件）
FIRST_BLOCK = 90_300_000    # さかのぼりの下限。12-24 13:05 に過去の状態で確かめた：ブロック 90,300,000 でこの Spoke の担保・借金はどちらの資産も 0（89,000,000 は契約なし、91,000,000 で借金 68,954 WAVAX）。これより前のログに今の借り手は居ない
BACK_LIMIT, BACK_MAX = FIRST_BLOCK, 100_000_000

DRY_ADDR = "0x00000000000000000000000000000000000fb4ae"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 6 * 3600
ROUTES_TTL, NO_ROUTE_TTL = 6 * 3600, 600      # 道が見つからなかった組は 10 分で探し直す
VENUES_TTL = 24 * 3600
MIN_CHUNK = 125
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 3            # 60 秒で約 75 ブロック進む（1 ブロック 0.8 秒）。1 回に最大 6,000 ブロックまで追いつく
BACK_CHUNKS = 20          # 古い側：1 回に最大 20 区間（HEAVY_BUDGET_SEC で切る）。12-23 13:35：4 区間だとサーバーで 10 回に 7.6 万ブロックしか進まず、そろうまで約 15 時間かかる見込みだった
FWD_START = 2000
MAX_BORROWERS = 12000     # 毎回読むのは割れそうな人（hot）だけ。全員は少しずつ順に読む
MC_CHUNK = 100
SWEEP_CHUNKS = 6           # 1 回に順に読む人数 ÷ MC_CHUNK（12,000 人なら約 10 分で 1 周）
HOT_HF = 1.10              # これより低い人を毎回読む
HOT_N = 400
HOT_MIN_USD = 50.0         # これより小さい借金の人は毎回の枠に入れない
MAX_CANDIDATES, MAX_PAIRS = 4, 3        # 1 回に試算する借り手の数と、1 人について試す（担保, 借入）の組の数
MAX_ROUTES = 18
SIZES = ((1, 1), (1, 2), (1, 5), (1, 20))   # 返済額：借入の全部（上限を超えた分はプールが切り詰める）・半分・2 割・5 分
PARTIAL_USD = (1000.0, 3000.0, 10000.0)      # 割合のほかに試す額（ドル）。大口の 5 分はまだ売り場より大きいことがある
TOP_ROUTES = 3
NO_PROFIT = 2 ** 255       # 届かない最低利益（まとめて試すとき）
PROBE_BATCH, PROBE_GAS = 8, 30_000_000       # 1 回の eth_call に入れる試算の数と、そのガスの上限
DUST_LEFT_USD = 1000.0    # 一部だけ返して残る借入がこれ未満になる額は、Spoke が断る（MustNotLeaveDust）
SIM_GAS = 8_000_000        # 試算の eth_call のガスの上限（無いと中継に断られて revert_no_data に化ける）
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない（相手の例は返済 2〜9.4 ドルで +0.02〜0.40 ドル）
HEAVY_BUDGET_SEC = 5      # さかのぼりに使う時間の上限（1 回）。越えたら残りは次の重い回に回す
# 12-24 11:23 に見つけていた借り手 20 人（健全度の低い順。ログの答えが途中までだったので抜けがある：借金 約 189 万ドル分）。さかのぼりが終わる前から見る
# 12-24 17:00 paper-judge：後ろの 25 人は、サーバーの答え earner-20261224-1105-aave4-spokes-avalanche（ブロック 102,000,000〜103,936,000 は全部、
# 96,300,000〜101,999,999 は読めた所だけ）の Borrow から足した。同じ答えの読めた範囲に、この入口の清算（LiquidationCall）は 0 件
SEED_FROM, SEED_TO = 0, 0
SEED_HEX = """
ba482cae263659b3226c919b9229a27c76217d7d 86dd7aa83d1d1ef0a957137c6d4f5b8ada90f065 041a09a6220c9c08a0cc9bfcc31deaf9799412b2 31a7d693824a2ded1180893aa799b91420312909
a845cbe370b99addab67afe442f2cf5784d4dc29 39f05631ff7e9af41f25551ba9605cafe738d24a fb07dceb236eb33f5db42ece1bcf7e8d13d62b48 d097762c4ac55378ff6a488cf53c4714c6aa2285
a1703155346bed14316c0c87d29c36c072dc453c 2c1b8264e4957856fed6400f53ca293988881621 74dc3f4e095ab2aef7e085c6580597be48b2d4e7 74c6d1f0447cffb3f761b439a5d894ea23e1e38a
79185bc6df5a9d76cfeccade71dddad4f9ff8be1 68bc84f55e6158eff73118fa611c79e695c848ce 2d052031d46fb3322e6eee0a44626476cc7c9619 076961d228d16baf790411d90a4f1f04702e3972
407845bd04aaf491d1a9bf1d65a1628077c8a83d 8d55eff552fe561bf88c15bfbdadfe059b865798 9135c60c2bb1aa7270c1eddeb716568162997e88 db00ae79cd2c1c43a23958177f64469d23ccc79c
0204d0f45c3f8588f621770937349565178723f7 12a6371c885f2ad21c7e153be90712e336261784 1462878465bfda0283a8a990e1c4bc762cc9ab90 166ce42df5f4baa94abc5b62c60dab1b3c73d2a3
1ed0d484c0eaaf0c0030c54a4335171914d9dec2 2e6ff37e730c004dd12b592156d9d26065a72cc4 2ea98445b360454531b03b91419e49a2fb392130 3c398a463605024babff8d7bad75c0a6cdf97550
4f9533c746feec11625eafa3bc3efd650254772e 54a027eae1f5d931dad4f8570e2b35e61f188eed 64ad0b57da8c2f95d874423dbbed88ab9db3cd44 7d3697bcf3e2a4dc5742b3dc262d2b88f96efff8
7de2934aeab025eedb3908111a60b2b019c4f1ec 7fe8242979439699f01c085fbc7e262db4e991c3 85dcd9877ab0cffa85b7d268d093dfa578a161b6 8720f86c4a334db01d57e6fcb8da93024fee1ea2
926366d269ba3660a554c6706fae0125720bbaa5 98cefb4ab68f76bf3e4a60abaaa246960782d7c9 accd246dc6a4313b0b53a75ce6a840f5c66c474e ae93519e0da34603aced81fa972a2f5844cfa58e
c78a7ccb4767d897c07822bf437a86005e97f13e d1c5c8725446022951dadbd40ac847ec78cf5b13 e4295a5132d7f2b3cbdb921a844ec9a151ecb62d eeb9afb4ed985addd7615d59e4aa1f3377c6a56a
f976549755f6aa5e0e46092607cbca5842f262f9
"""
STEP_BUDGET_SEC = 24
ASK_GAP, ASK_MAX, ONE_ASK = 60, 1000, True      # 同じ人がまだ割れていれば、この秒数ごとに依頼だけ出し直す（前の依頼が送られなかったときのため）
NEAR_HF = 1.0005             # 割れる直前とみなす健全度（担保と借金が連動するので狭い）
GAS_FALLBACK = 1_200_000

DRIFT_HF, DRIFT_N, DRIFT_MIN_SEC, DRIFT_RESET_SEC = 1.02, 20, 86_400, 8 * 86_400      # 割れる時刻の見込み：見る健全度の上・人数・下がり方を測る最短の秒数・測り直すまでの秒数
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_LIQ = "0x" + kec(b"LiquidationCall(uint256,uint256,address,address,bool,uint256,uint256,(int256,int256,uint256),uint256,uint256,uint256)").hex()
T_BORROW = "0x" + kec(b"Borrow(uint256,address,address,uint256,uint256)").hex()      # topics = 資産の番号・呼んだ人・借り手
LOG_TOPICS = [T_BORROW, T_LIQ]
HOP = "(address,uint8,address)[]"
S_LIQUIDATE = sel("liquidate(address,address,uint256,address,uint256," + HOP + ",uint256)")
S_NEP = sel("NotEnoughProfit(uint256,uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_COUNT, S_RESERVE, S_ORACLE = sel("getReserveCount()"), sel("getReserve(uint256)"), sel("ORACLE()")
S_ACCOUNT, S_PRICE = sel("getUserAccountData(address)"), sel("getReservePrice(uint256)")
S_STATUS, S_SUPPLIED, S_DEBT = (sel(f + "(uint256,address)") for f in ("getUserReserveStatus", "getUserSuppliedAssets", "getUserTotalDebt"))
S_BALANCE = sel("balanceOf(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_CLPOOL = sel("getPool(address,address,int24)")
S_PAIR = sel("getPair(address,address)")
S_FACTORY, S_TOKEN0, S_TOKEN1, S_FEE = sel("factory()"), sel("token0()"), sel("token1()"), sel("fee()")
# 契約のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("MustNotLeaveDust()").hex(): ("sim_revert_protocol", "MustNotLeaveDust"),
    "0x" + sel("HealthFactorNotBelowThreshold()").hex(): ("sim_revert_protocol", "HealthFactorNotBelowThreshold"),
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


def call(to, data, frm=None, override=None, block="latest", gas=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if gas:
        tx["gas"] = hex(gas)
    if frm:
        tx["from"] = frm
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

def dry_override(owner=None):
    """未デプロイの契約を仮のアドレスに置く state override（owner・spoke・lender は slot 0〜2）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {word(hex(i)): word(a) for i, a in enumerate((owner or DRY_OWNER, SPOKE, LENDER))}}}


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）。12-18 P69（オーナー指示「P69 を直す」）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。
    試算の利益は超えない。前は半分だけで、通っても半分がガス代より少なければガス後マイナスになりえた。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))


def liq_data(pair, user, amount, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut), ...]（担保の資産 → 借入の資産）。"""
    return S_LIQUIDATE + encode(["address", "address", "uint256", "address", "uint256", HOP, "uint256"],
                                [pair["coll"], pair["debt"], pair["coll_id"] << 128 | pair["debt_id"], user, amount,
                                 [tuple(h) for h in route], min_profit])


def value_usd(amount, decimals, price, unit, base_usd):
    """オラクル価格（unit で割ると基準通貨）でドルにする。"""
    return amount / 10 ** decimals * price / unit * base_usd


def net_usd(profit_usd, gas, gas_price_wei, native_usd):
    """(ガス代のドル, 純益)。"""
    cost = gas * gas_price_wei / 1e18 * native_usd + L1_FEE_USD
    return cost, profit_usd - cost


def native_price(prices):
    n = prices.get(WNATIVE.lower(), 0) / UNIT_USD
    return n if NATIVE_MIN_USD < n < 100000 else 0.0


# ---------- プール探し ----------

def load_venues(state, now):
    """相手が換金に使ったプールから、工場（取引所）・通貨の組・手数料を読む。
    → {"factories"（集中流動性）, "factories_v2"（v2 型）, "fees", "pools": {"a|b": [[pool, 種類]]}}
    読めなかったプールは飛ばす（何も読めなければルートは見つからず sim_revert_route になる）。"""
    v = state.get("venues")
    if v and now - v.get("t", 0) < VENUES_TTL:
        return v
    known = [(p, 0) for p in EVIDENCE_POOLS] + [(p, 3) for p in EVIDENCE_V2_POOLS]
    calls = []
    for p, _ in known:
        calls += [(p, S_FACTORY), (p, S_TOKEN0), (p, S_TOKEN1), (p, S_FEE)]
    res = multicall(calls)
    facs, facs2, fees, pools = [], [], list(V3_FEES), {}
    for i, (p, kind) in enumerate(known):
        (okf, rf), (ok0, r0), (ok1, r1), (oke, re_) = res[4 * i:4 * i + 4]
        if not (ok0 and ok1 and len(r0) >= 32 and len(r1) >= 32):
            continue
        t0, t1 = word_addr(r0[:32]), word_addr(r1[:32])
        if t0 == ZERO or t1 == ZERO or t0 == t1:
            continue
        pools.setdefault(pair_key(t0, t1), []).append([p, kind])
        fac = word_addr(rf[:32]) if okf and len(rf) >= 32 else ZERO
        bucket = facs if kind == 0 else facs2
        if fac != ZERO and fac not in bucket:
            bucket.append(fac)
        if kind == 0 and oke and len(re_) >= 32 and 0 < word_int(re_) < 1_000_000 and word_int(re_) not in fees:
            fees.append(word_int(re_))
    v = {"t": now, "factories": facs[:MAX_FACTORIES], "factories_v2": facs2[:MAX_FACTORIES], "fees": fees[:8], "pools": pools}
    if pools:                 # 何も読めなかったときは覚えない（次の回に読み直す）
        state["venues"] = v
    return v


def pair_key(a, b):
    return "|".join(sorted((a.lower(), b.lower())))


def pool_queries(a, b, venues=None):
    out = []
    ab = encode(["address", "address"], [a, b])
    for fac in tuple(V3_FACTORIES) + tuple((venues or {}).get("factories", ())):
        for f in (venues or {}).get("fees", V3_FEES):
            out.append((fac, S_V3POOL + ab + encode(["uint24"], [f]), 0))
    for t in CL_TICKS:
        out.append((CL_FACTORY, S_CLPOOL + ab + encode(["int24"], [t]), 0))
    for fac in tuple(V2_FACTORIES) + tuple((venues or {}).get("factories_v2", ())):
        out.append((fac, S_PAIR + ab, 3))
    return out


def direct_pools(a, b, venues=None):
    """a と b の直のプール [(pool, kind)]。b の残高が多い順（深いプールから試す）。相手が使ったプールは必ず候補に入れる。"""
    seen, out = set(), []
    for p, kind in (venues or {}).get("pools", {}).get(pair_key(a, b), []):
        seen.add(p)
        out.append((p, kind))
    qs = pool_queries(a, b, venues)
    res = multicall([(f, d) for f, d, _ in qs]) if qs else []
    for (_, _, kind), (ok, ret) in zip(qs, res):
        if not ok or len(ret) < 32:
            continue
        p = word_addr(ret[:32])
        if p == ZERO or p in seen:
            continue
        seen.add(p)
        out.append((p, kind))
    if len(out) > 1:
        bal = multicall([(b, S_BALANCE + addr_word(p)) for p, _ in out])
        depth = [word_int(r) if ok and len(r) >= 32 else 0 for ok, r in bal]
        out = [pk for _, pk in sorted(zip(depth, out), key=lambda x: -x[0])]
    return out


def find_routes(coll, debt, venues=None):
    """担保の資産 → 借入の資産のルート候補。直のプール、中継の通貨 1 つ、相手と同じ 3 段（→ WAVAX → USDC → 借入）。
    まとめて試せる（probe）ので、組ごとに深い方から 2 つのプールを組み合わせて並べる。"""
    coll, debt = coll.lower(), debt.lower()
    if coll == debt:
        return [[]]
    seen = {}

    def pools(a, b):
        if (a, b) not in seen:
            seen[(a, b)] = [] if a == b else direct_pools(a, b, venues)
        return seen[(a, b)]

    routes = [[[p, k, debt]] for p, k in pools(coll, debt)[:3]]
    for mid in (m.lower() for m in MIDS):
        if mid not in (coll, debt):
            routes += [[[*x, mid], [*y, debt]] for x in pools(coll, mid)[:2] for y in pools(mid, debt)[:2]]
    if coll != WNATIVE and debt not in (WNATIVE, USDC):
        routes += [[[*x, WNATIVE], [*y, USDC], [*z, debt]] for x in pools(coll, WNATIVE)[:2] for y in pools(WNATIVE, USDC)[:2] for z in pools(USDC, debt)[:2]]
    return routes[:MAX_ROUTES]


def routes_for(state, coll, debt, now):
    key = coll.lower() + "|" + debt.lower()
    c = state.setdefault("routes", {}).get(key)
    if c and now - c["t"] < (ROUTES_TTL if c["r"] else NO_ROUTE_TTL):
        return c["r"]
    same = coll.lower() == debt.lower()      # 同じ資産なら換金なし（プールを読まない）
    r = find_routes(coll, debt, None if same else load_venues(state, now))
    state["routes"][key] = {"t": now, "r": r}
    return r


# ---------- 市場・借り手 ----------

def load_market(state, now):
    """Spoke から資産の番号・トークン・桁とオラクルを読む。読めなければ ValueError("market_config_bad")。"""
    if state.get("reserves") and now - state.get("market_t", 0) < MARKET_TTL:
        return
    head = multicall([(SPOKE, S_COUNT), (SPOKE, S_ORACLE)])
    if not all(ok and len(r) >= 32 for ok, r in head):
        raise ValueError("market_config_bad")
    n, oracle = word_int(head[0][1]), word_addr(head[1][1][:32])
    if not 0 < n <= 100 or oracle == ZERO:
        raise ValueError("market_config_bad")
    reserves = {}
    for i, (ok, r) in enumerate(multicall([(SPOKE, S_RESERVE + encode(["uint256"], [i])) for i in range(n)])):
        if ok and len(r) >= 128 and word_addr(r[:32]) != ZERO:       # (トークン, Hub, Hub の中の番号, 桁, …)
            reserves[str(i)] = {"asset": word_addr(r[:32]), "dec": word_int(r, 3)}
    if not reserves:
        raise ValueError("market_config_bad")
    state.update({"reserves": reserves, "oracle": oracle, "market_t": now})


def read_prices(state, block="latest"):
    """→ {トークン: ドルの値段（8 桁）}。Spoke のオラクルは資産の番号で聞く。"""
    ids = list(state["reserves"])
    if block != "latest" and READ.get("px"):      # 健全度と同じ呼び出しで、同じブロックの値を読んである
        return {state["reserves"][i]["asset"]: READ["px"].get(i, 0) for i in ids}
    res = multicall([(state["oracle"], S_PRICE + encode(["uint256"], [int(i)])) for i in ids], block)
    return {state["reserves"][i]["asset"]: (word_int(r) if ok and len(r) >= 32 else 0) for i, (ok, r) in zip(ids, res)}


def get_logs(frm, to):
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": SPOKE,
                                "topics": [LOG_TOPICS]}], 15) or []


def parse_logs(logs):
    """→ (借り手 {addr: block}, 清算 [{block, tx, liquidator, user, coll, debt（資産の番号）, amount}])"""
    borrowers, liqs = {}, []
    for lg in logs:
        t = lg.get("topics") or [""]
        if t[0] not in LOG_TOPICS or len(t) < 4:
            continue
        d, blk, b = bytes.fromhex((lg.get("data") or "0x")[2:]), int(lg["blockNumber"], 16), "0x" + t[3][-40:].lower()
        borrowers[b] = max(borrowers.get(b, 0), blk)
        if t[0] == T_LIQ and len(d) >= 96:
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "liquidator": word_addr(d[:32]), "user": b,
                         "coll": int(t[1], 16), "debt": int(t[2], 16), "amount": word_int(d, 2)})
    return borrowers, liqs


SCAN_SEC, RACE_SEC = 5, 15


def seed_id():
    """名簿の中身の印。12-30：文字数で見分けると、同じ長さのまま中身だけ直した時に、動いている状態へ入らない。"""
    return kec(f"{SEED_FROM}|{SEED_TO}|{SEED_HEX}".encode()).hex()[:16]


def apply_seed(state, known):
    """一覧を 1 回だけ入れ、読み終わっている範囲（seed の to まで）はさかのぼらない。"""
    n = seed_id()
    if state.get("seed_n") == n:
        return
    for u in SEED_HEX.split():
        known.setdefault("0x" + u, 0)
    if 0 < SEED_FROM <= state["back_floor"] <= SEED_TO:
        state["back_floor"] = SEED_TO
    state["seed_n"] = n


def forecast(state, res, now):
    """割れる時刻の見込みを、健全度の下がり方から見積もって残す（依頼は出さない）。この入口は担保も借金も AVAX に連動するので、全員が対象。
    下がり方＝借りる利息 − sAVAX の率の上がり。率は数時間おきにまとめて上がるので、1 日以上測ってから出す。"""
    rows, old, keep = [], state.get("drift", {}), {}
    ok, px = READ.get("ok", ()), next((p for i, p in READ.get("px", {}).items() if state.get("reserves", {}).get(i, {}).get("asset") == WNATIVE), 0)
    near = sorted(((v[1], b, v[0], v[2] if len(v) > 2 else now, len(v) < 3 or (px > 0 and b in ok)) for b, v in state.get("acct", {}).items()
                   if v and v[0] >= HOT_MIN_USD and 1 <= v[1] < DRIFT_HF))[:DRIFT_N]
    for hf, b, debt, at, fresh in near:      # 12-27：at＝値を読んだ時刻。読めなかった回は前の観測のまま（前の値を今の観測として使うと、見込みが後ろへずれていた）
        d = old.get(b)
        if not (d or fresh):
            continue
        # 返した・足した（借金が 1% 以上動いた、健全度が率の上がりより大きく動いた）、または 8 日たったら測り直す
        # 12-27：借金はドルで届くので、AVAX の値動きの分を除いて比べる（値段が 1% 動くたびに測り直し、1 日分がたまらなかった）
        k = px / d["px"] if d and px and d.get("px") else 1
        if fresh and (not d or abs(hf - d["last"]) > 0.0005 or abs(debt - d["debt"] * k) > 0.01 * d["debt"] * k or at - d["t"] > DRIFT_RESET_SEC):
            d = {"t": at, "hf": hf, "debt": debt, "px": px}
        keep[b] = {**d, "last": hf}
        if at - d["t"] >= DRIFT_MIN_SEC and d["hf"] > hf:
            eta = at + (hf - 1) * (at - d["t"]) / (d["hf"] - hf)
            rows.append({"user": b, "debt_usd": round(debt, 2), "hf": round(hf, 9), "per_day": round((d["hf"] - hf) * 86400 / (at - d["t"]), 9), "eta": int(eta),
                         "eta_jst": time.strftime("%Y-%m-%d %H:%M JST", time.gmtime(eta + 9 * 3600))})
    state["drift"] = keep
    res["timed"], res["timed_watch"] = sorted(rows, key=lambda x: x["eta"])[:5], len(keep)


def positions_of(state, user, block="latest"):
    rs, calls = state["reserves"], []
    for i in rs:
        calls += [(SPOKE, f + encode(["uint256", "address"], [int(i), user])) for f in (S_STATUS, S_SUPPLIED, S_DEBT)]
    res, out = multicall(calls, block), []
    if not all(ok and len(r) >= 32 for ok, r in res):
        raise RpcError({"message": "positions unreadable"})
    for k, (i, r) in enumerate(rs.items()):
        (_, st), (_, sup), (_, debt) = res[3 * k:3 * k + 3]
        coll = word_int(sup) if word_int(st) else 0          # 担保として使われていない預け入れは清算できない
        if coll or word_int(debt):
            out.append({"id": int(i), "asset": r["asset"], "dec": r["dec"], "coll": coll, "debt": word_int(debt)})
    return out


def amounts_of(pair):
    """試す額（大きい順）。小さい借金は一部だけ返すと断られるので全額だけ。"""
    full, usd = pair["amount"], pair["debt_usd"]
    if usd < 2 * DUST_LEFT_USD:
        return [full]
    xs = {full * n // d for n, d in SIZES} | {int(full * x / usd) for x in PARTIAL_USD if x < usd}
    return sorted((x for x in xs if x > 0), reverse=True)


def probe(user, pair, jobs, reverts, block="latest", deadline=None):
    """(道, 額) をまとめて試す。届かない最低利益（NO_PROFIT）を渡すので、どれも取り消され（互いに影響しない）、
    取り消しの中身 NotEnoughProfit(実際の利益, …) から利益が分かる。owner の欄だけ、読み取りの中で Multicall3 に置き換える。
    → [{route, amount, profit}]（通らないものは入らない）"""
    out, override = [], dry_override(MULTICALL3)

    def part(js):
        if deadline and time.time() > deadline:       # 12-23 14:20：ガス切れのたびに半分に割るので、持ち時間を過ぎたら止める
            reverts.append(("budget_cut", "budget_cut"))
            return
        calls = [(DRY_ADDR, liq_data(pair, user, x, rt, NO_PROFIT)) for rt, x in js]
        try:
            res = decode(["(bool,bytes)[]"], call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls]),
                                                  override=override, block=block, gas=PROBE_GAS))[0]
        except RpcError as e:
            if len(js) > 1 and ("gas" in str(e).lower() or "timeout" in str(e).lower()):       # 重すぎる → 半分に割る（枠が無いと断られたときは割らない）
                part(js[:len(js) // 2])
                part(js[len(js) // 2:])
                return
            reverts.append(classify_revert(e))
            return
        for (rt, x), (_, r) in zip(js, res):
            if bytes(r[:4]) == S_NEP and len(r) >= 68:
                out.append({"route": rt, "amount": x, "profit": word_int(r[4:])})
            else:
                reverts.append(classify_revert(RpcError({"message": "execution reverted", "data": "0x" + bytes(r).hex()})))

    for i in range(0, len(jobs), PROBE_BATCH):
        part(jobs[i:i + PROBE_BATCH])
    return out


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


# ---------- この入口だけの試算 ----------

def pairs_of(positions, prices):
    """借り手の建玉から（担保, 借入）の組。清算できる大きさ（小さい方のドル）の大きい順に MAX_PAIRS 組。
    positions：[{"id", "asset", "dec", "coll", "debt"}]"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), UNIT_USD, 1.0)  # noqa: E731
    out = [{"coll": c["asset"], "debt": d["asset"], "coll_id": c["id"], "debt_id": d["id"], "amount": d["debt"], "debt_dec": d["dec"],
            "debt_usd": round(val(d, "debt"), 6), "coll_usd": round(val(c, "coll"), 6)}
           for c in positions if c["coll"] > 0 and prices.get(c["asset"], 0) > 0 for d in positions if d["debt"] > 0 and prices.get(d["asset"], 0) > 0]
    return sorted(out, key=lambda p: (-min(p["debt_usd"], p["coll_usd"]), -p["debt_usd"] - p["coll_usd"]))[:MAX_PAIRS]


def cap_amount(pair, total_debt_usd, hf, target_hf=TARGET_HF, bonus=BONUS):
    """借りる額を、健全度が目標（getLiquidationConfig）に戻るのに要る額の少し上に切り詰める（全額を借りると、使わない分にも手数料がかかる）。
    残りが 1,000 ドル未満になるなら全額にする。全額は、送るまでの利息の分だけ少し多くする（Spoke は要る分しか引き取らない）。"""
    room = target_hf - bonus * CF
    need = min(total_debt_usd * (target_hf - hf) / room * 1.02 if room > 0 else pair["debt_usd"], pair["coll_usd"])     # 担保の額より多くは返せない
    full = pair["amount"] + pair["amount"] // 1000 + 1
    if need >= pair["debt_usd"] - DUST_LEFT_USD * 1.05:
        return {**pair, "amount": full}
    k = need / pair["debt_usd"]
    return {**pair, "amount": int(pair["amount"] * k), "debt_usd": round(need, 6)}


def simulate(state, user, pair, now, deadline, reverts, block="latest"):
    """全部の道を 2 通りの額で比べ、良い TOP_ROUTES 本は残りの額も試し、いちばん良い道はその額の前後をもう一度刻む。
    → 道ごとの最良 [{route, amount, profit, data}]（利益の多い順。通るものが無ければ空）"""
    routes = routes_for(state, pair["coll"], pair["debt"], now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return []
    amounts, best = amounts_of(pair), {}

    def run(jobs):
        for g in probe(user, pair, jobs, reverts, block, deadline):
            k = json.dumps(g["route"])
            if k not in best or g["profit"] > best[k]["profit"]:
                best[k] = g

    ranked = lambda: sorted(best.values(), key=lambda g: -g["profit"])  # noqa: E731
    first = [amounts[0]] + ([amounts[len(amounts) // 2]] if len(amounts) > 1 else [])
    run([(rt, x) for x in first for rt in routes])
    rest = [x for x in amounts if x not in first]
    if rest and time.time() < deadline:            # どの道も通らなければ、売り場が浅い → 残りの小さい額で全部の道をもう一度
        run([(rt, x) for x in rest for rt in ([g["route"] for g in ranked()[:TOP_ROUTES]] or routes)])
    if best and len(amounts) > 1 and time.time() < deadline:      # いちばん良かった額と、その前後の額の間を 4 点ずつ
        g = ranked()[0]
        i = amounts.index(g["amount"])
        gaps = [(g["amount"], x) for x in amounts[max(0, i - 1):i + 2] if x != g["amount"]]
        run([(g["route"], a + (b - a) * n // 5) for a, b in gaps for n in range(1, 5)])
    return [{**g, "data": liq_data(pair, user, g["amount"], g["route"])} for g in ranked()]


def evaluate(state, user, debt_usd, hf, now, deadline, reverts, block, gas_price, native_usd):
    """（担保, 借入）の組 × 道 × 額から、ガス代を引いた純益がいちばん多いもの。→ (記録に残す中身, 最良)。試すものが無ければ (理由, None)。"""
    prices, t = state["prices"], state.get("terms") or {}
    pos = positions_of(state, user, block)
    blank = any(prices.get(p["asset"], 0) <= 0 for p in pos)      # 12-27：持っている資産の値段が欠けた回は「売れない」「塵」と決めず、次の回に聞き直す
    pairs, cands = pairs_of(pos, prices), []
    if not pairs:
        return "price_unreliable" if blank else "not_sellable", None
    for n, pair in enumerate(pairs):
        if min(pair["debt_usd"], pair["coll_usd"]) < MIN_DEBT_USD:
            if n == 0:
                return "price_unreliable" if blank else "dust_skipped", None
            break
        if n and time.time() > deadline:
            break
        pair = pairs[n] = cap_amount(pair, debt_usd, hf, t.get("target_hf") or TARGET_HF, bonus_of(state, pair["coll_id"], BONUS))
        cands += [{**g, "pair": pair, "usd": value_usd(g["profit"], pair["debt_dec"], prices[pair["debt"]], UNIT_USD, 1.0)}
                  for g in simulate(state, user, pair, now, deadline, reverts, block)]
    best = pick_net(cands, gas_price, native_usd, block)
    if best:                             # まとめ読みで比べた後、本番と同じ取引 1 本で確かめる
        try:
            best["profit"] = decode(["uint256"], call(DRY_ADDR, best["data"], frm=DRY_OWNER, override=dry_override(), block=block, gas=SIM_GAS))[0]
            best["usd"] = value_usd(best["profit"], best["pair"]["debt_dec"], prices[best["pair"]["debt"]], UNIT_USD, 1.0)
            best["net"] = best["usd"] - best["cost"]
        except RpcError as e:
            reverts[:] = [classify_revert(e)]
            best = None
    p = best["pair"] if best else pairs[0]
    return {k: p[k] for k in ("coll", "debt", "debt_usd", "coll_usd")}, best


def ask_data(best, user, min_profit):
    return liq_data(best["pair"], user, best["amount"], best["route"], min_profit)


def prepare(state, block):
    """試算の前の読み取り。→ ガスの通貨の値段（ドル）"""
    state["prices"] = read_prices(state, block)
    return native_price(state["prices"])


def extras(state):
    found, v = {h[0].lower() for c in state.get("routes", {}).values() for r in c["r"] for h in r}, state.get("venues") or {}
    return {"evidence_assets_listed": [a for a in EVIDENCE_ASSETS if a in {r["asset"] for r in state["reserves"].values()}],
            "evidence_pools_found": [p for p in ALL_EVIDENCE_POOLS if p in found], "venue_factories": v.get("factories", []) + v.get("factories_v2", [])}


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
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610085575f3560e01c80637a4e4ecf116100585780637a4e4ecf146101125780638da5cb5b14610125578063bcead63e14610137578063fa461e33146100d2575f80fd5b806311e56cc1146100895780631b11d0ff146100af5780632c8958f6146100d257806347bfbcc6146100e7575b5f80fd5b61009c610097366004610f30565b61014a565b6040519081526020015b60405180910390f35b6100c26100bd366004611036565b61047e565b60405190151581526020016100a6565b6100e56100e03660046110ad565b610547565b005b6001546100fa906001600160a01b031681565b6040516001600160a01b0390911681526020016100a6565b6100e56101203660046110fc565b6105a6565b5f546100fa906001600160a01b031681565b6002546100fa906001600160a01b031681565b5f80546001600160a01b03163314610175576040516330cd747160e01b815260040160405180910390fd5b6003541561019657604051633ef3337560e01b815260040160405180910390fd5b60038311156101b85760405163c4c321d160e01b815260040160405180910390fd5b821561020c576001600160a01b03881684846101d560018261113a565b8181106101e4576101e4611153565b90506060020160400160208101906101fc9190611167565b6001600160a01b03161415610223565b876001600160a01b0316896001600160a01b031614155b156102415760405163c4c321d160e01b815260040160405180910390fd5b60016003556040516370a0823160e01b81523060048201525f906001600160a01b038a16906370a0823190602401602060405180830381865afa15801561028a573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102ae9190611189565b905060025f9054906101000a90046001600160a01b03166001600160a01b03166342b0b77c308b898e8d8d8c8c6040516020016102ef9594939291906111ae565b6040516020818303038152906040525f6040518663ffffffff1660e01b815260040161031f95949392919061126a565b5f604051808303815f87803b158015610336575f80fd5b505af1158015610348573d5f803e3d5ffd5b50506040516370a0823160e01b81523060048201525f92506001600160a01b038c1691506370a0823190602401602060405180830381865afa158015610390573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103b49190611189565b90508181116103c3575f6103cd565b6103cd828261113a565b9250838310156103ff5760405163c7cdcdad60e01b815260048101849052602481018590526044015b60405180910390fd5b5f6003558015610420575f54610420908b906001600160a01b0316836105eb565b604080516001600160a01b038d811682528c81166020830152918101859052908916907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a2505098975050505050505050565b6002545f906001600160a01b0316331415806104a357506001600160a01b0384163014155b806104b15750600354600114155b156104cf57604051630d84beff60e31b815260040160405180910390fd5b61051987876104de88826112c9565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f920191909152506106d792505050565b60025461053a9088906001600160a01b0316610535888a6112c9565b610925565b5060019695505050505050565b6004546001600160a01b03163314158061056a57506004546001600160a01b0316155b806105785750600354600114155b1561059657604051630d84beff60e31b815260040160405180910390fd5b6105a08484610ad8565b50505050565b5f546001600160a01b031633146105d0576040516330cd747160e01b815260040160405180910390fd5b5f546105e79083906001600160a01b0316836105eb565b5050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f9283929087169161064691906112dc565b5f604051808303815f865af19150503d805f811461067f576040519150601f19603f3d011682016040523d82523d5f602084013e610684565b606091505b50915091508115806106b257508051158015906106b25750808060200190518101906106b091906112f7565b155b156106d057604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b5f805f80848060200190518101906106ef9190611384565b600154939750919550935091506107119089906001600160a01b031689610925565b6001546040516330be9d1b60e21b8152608085901c60048201526fffffffffffffffffffffffffffffffff851660248201526001600160a01b038481166044830152606482018a90525f60848301529091169063c2fa746c9060a4015f604051808303815f87803b158015610784575f80fd5b505af1158015610796573d5f803e3d5ffd5b50506001546107b292508a91506001600160a01b03165f610925565b805115610885576040516370a0823160e01b815230600482015284905f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156107ff573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108239190611189565b90505f5b83518110156108815761085484828151811061084557610845611153565b60200260200101518484610b07565b915083818151811061086857610868611153565b6020908102919091010151604001519250600101610827565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038a16906370a0823190602401602060405180830381865afa1580156108c9573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108ed9190611189565b90508681101561091a5760405163ba0e3cc360e01b815260048101829052602481018890526044016103f6565b505050505050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b179052925183929187169161097e916112dc565b5f604051808303815f865af19150503d805f81146109b7576040519150601f19603f3d011682016040523d82523d5f602084013e6109bc565b606091505b50915091508115806109ea57508051158015906109ea5750808060200190518101906109e891906112f7565b155b15610a0857604051631fa04fcd60e11b815260040160405180910390fd5b825f03610a16575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610a6d91906112dc565b5f604051808303815f865af19150503d805f8114610aa6576040519150601f19603f3d011682016040523d82523d5f602084013e610aab565b606091505b5090925090508115806106b257508051158015906106b25750808060200190518101906106b091906112f7565b5f808313610ae65781610ae8565b825b600554909150610b02906001600160a01b031633836105eb565b505050565b5f811580610b2a5750826001600160a01b031684604001516001600160a01b0316145b15610b485760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610b90573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bb49190611189565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610cf0578551600480546001600160a01b039283166001600160a01b0319918216811790925560058054938916939091169290921790915563128acb0830838781610c3b5773fffd8963efd1fc6a506488495d951d5263988d25610c42565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610ca9573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ccd919061149f565b5050600480546001600160a01b0319908116909155600580549091169055610e99565b856020015160ff16600303610e80575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610d40573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d6491906114dc565b50915091505f8084610d8957826001600160701b0316846001600160701b0316610d9e565b836001600160701b0316836001600160701b03165b90925090505f610db0896103e5611528565b905080610dbf846103e8611528565b610dc991906112c9565b610dd38383611528565b610ddd919061153f565b9750610ded8a8c5f01518b6105eb565b5f8087610dfb57895f610dfe565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610e5e575f80fd5b505af1158015610e70573d5f803e3d5ffd5b5050505050505050505050610e99565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610ee1573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f059190611189565b610f0f919061113a565b9695505050505050565b6001600160a01b0381168114610f2d575f80fd5b50565b5f805f805f805f8060e0898b031215610f47575f80fd5b8835610f5281610f19565b97506020890135610f6281610f19565b9650604089013595506060890135610f7981610f19565b94506080890135935060a089013567ffffffffffffffff80821115610f9c575f80fd5b818b0191508b601f830112610faf575f80fd5b813581811115610fbd575f80fd5b8c6020606083028501011115610fd1575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b5f8083601f840112611001575f80fd5b50813567ffffffffffffffff811115611018575f80fd5b60208301915083602082850101111561102f575f80fd5b9250929050565b5f805f805f8060a0878903121561104b575f80fd5b863561105681610f19565b95506020870135945060408701359350606087013561107481610f19565b9250608087013567ffffffffffffffff81111561108f575f80fd5b61109b89828a01610ff1565b979a9699509497509295939492505050565b5f805f80606085870312156110c0575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156110e4575f80fd5b6110f087828801610ff1565b95989497509550505050565b5f806040838503121561110d575f80fd5b823561111881610f19565b946020939093013593505050565b634e487b7160e01b5f52601160045260245ffd5b8181038181111561114d5761114d611126565b92915050565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611177575f80fd5b813561118281610f19565b9392505050565b5f60208284031215611199575f80fd5b5051919050565b60ff81168114610f2d575f80fd5b5f6080820160018060a01b0380891684526020886020860152604082891660408701526060608060608801528488865260a0880190508995505f5b898110156112375786356111fc81610f19565b861682528685013561120d816111a0565b60ff16828601528684013561122181610f19565b86168285015295820195908201906001016111e9565b509c9b505050505050505050505050565b5f5b8381101561126257818101518382015260200161124a565b50505f910152565b5f60018060a01b03808816835280871660208401525084604083015260a0606083015283518060a08401526112a68160c0850160208801611248565b61ffff93909316608083015250601f91909101601f19160160c001949350505050565b8082018082111561114d5761114d611126565b5f82516112ed818460208701611248565b9190910192915050565b5f60208284031215611307575f80fd5b81518015158114611182575f80fd5b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff8111828210171561134d5761134d611316565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561137c5761137c611316565b604052919050565b5f805f8060808587031215611397575f80fd5b84516113a281610f19565b8094505060208086015193506040808701516113bd81610f19565b8094505060608088015167ffffffffffffffff808211156113dc575f80fd5b818a0191508a601f8301126113ef575f80fd5b81518181111561140157611401611316565b61140f868260051b01611353565b8181528681019250606090910283018601908c82111561142d575f80fd5b928601925b8184101561148e5784848e031215611448575f80fd5b61145061132a565b845161145b81610f19565b81528488015161146a816111a0565b818901528487015161147b81610f19565b8188015283529284019291860191611432565b999c989b5096995050505050505050565b5f80604083850312156114b0575f80fd5b505080516020909101519092909150565b80516001600160701b03811681146114d7575f80fd5b919050565b5f805f606084860312156114ee575f80fd5b6114f7846114c1565b9250611505602085016114c1565b9150604084015163ffffffff8116811461151d575f80fd5b809150509250925092565b808202811582820484141761114d5761114d611126565b5f8261155957634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220c47f952d7e4b22065a485649ccdea6c48f05ceeaa3f7f1f67e6be17997bf307264736f6c63430008180033"

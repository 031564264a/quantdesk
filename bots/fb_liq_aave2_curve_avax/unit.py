"""fb_liq_aave2_curve_avax：Avalanche の Aave v2 の清算で受け取った預かり証（avWETH・avWBTC）を、Curve の aTriCrypto でそのまま売る形の試算（paper）。

作り手：稼ぎ手（Claude Opus 5.6、2026-12-23）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
まねた相手（12-05、受領書を tools/rpc_quick.py で読んだ。残りはガスの前）：
  契約 0xfa0072d7776c7d960df2f33d8eb1628aca6a2525：0x0d23180fa88b7425d692f8d32c7c0d11fd813171e930708aa286bfc4c8f24c0a（102231451、WETH.e → DAI.e、返済 3,744、+1,965.58 DAI.e、ガス 2.59 AVAX）
  契約 0x6ebfb34731d9714afe453ff447bc9441b25e88c8：0x9e545993f79ff3ad25ca2e0e47b9eb5fbdedcd3d1032f5b9adc7493e058af409（102230993、WETH.e → DAI.e、返済 3,243、+2,589.69 DAI.e、ガス 75.45 AVAX）
なぜ取れるか：この日の清算 183 件のうち 84 件が預かり証で受け取っていた（WETH.e・WBTC.e の担保はほぼ全部）。Curve の値段の追いつきが遅く、担保が市場より高く売れる。
  Uniswap などで売る fb_liq_aave2v3_avax は、同じ清算で 1 件 8〜135 ドルだった。
  この Pool の資産は凍結中（預け入れ不可）だが、この道は引き出しだけなので通る（前のノートの「Curve の道は frozen」は exchange_underlying の話）。
やること（見張り・試算の骨組みは fb_liq_aave2v3_avax の写し）：借り手を集めて健全度を見る → 割れた人のうち担保が WETH.e・WBTC.e、借入が DAI.e・USDC.e・USDT.e の組を選ぶ
  → 本番と同じ契約（live/Contract.sol）を仮の番地に置いて eth_call → ガスを引いてプラスなら依頼を出す。
割り込みはしない。未確定の取引は見ない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aave2_curve_avax"
CHAIN = "avalanche"
RELAY = "http://127.0.0.1:8545/paper/avalanche"

# ---------- 市場ごとの設定（このクラウドの作業場からはチェーンを読めないので、起動のたびにオンチェーンで確かめる） ----------
POOL = "0x4F01AeD16D97E3aB5ab2B501154DC9bb0F1A5A2C"       # Aave v2（Avalanche）の LendingPool
EARNERS = ("0xfa0072d7776c7d960df2f33d8eb1628aca6a2525", "0x6ebfb34731d9714afe453ff447bc9441b25e88c8")
EVIDENCE_TXS = ("0x0d23180fa88b7425d692f8d32c7c0d11fd813171e930708aa286bfc4c8f24c0a",
                "0x9e545993f79ff3ad25ca2e0e47b9eb5fbdedcd3d1032f5b9adc7493e058af409")
# ---------- Curve（番地は受領書から。coins・残高は 12-23 に eth_call で確かめた） ----------
TRI = "0xb755b949c126c04e0348dd881a5cf55d424742b2"        # aTriCrypto：coins(0) = av3CRV、coins(1) = avWBTC、coins(2) = avWETH
A3 = "0x7f90122bf0700f9e7e1f688fe926940e8839f353"         # Curve の aave プール：0〜2 = DAI.e・USDC.e・USDT.e
AV3CRV = "0x1337bedc9d22ecbe766df105c9623922a27963ec"
COLLS = {"0x50b7545627a5162f82a992c33b87adc75187b218": 11, "0x49d5c2bdffac6ce2bfdb6640f4f80f226bc10bab": 12}     # 担保（WBTC.e・WETH.e）→ ルートの種類
OUTS = {"0xd586e7f844cea2f87f50152665bcbc2c279d8d70": 20, "0xa7d7079b0fead91f3e65f86e8915cb59c1a4c664": 21, "0xc7198437980c041c805a1edcba50c1ce5db95118": 22}
AAVE = "0x794a61358D6845594F94dc1DB02A252b5b4814aD"       # Aave v3 のプール。DAI.e を flashLoanSimple で貸す（USDC.e・USDT.e は貸さない）
AAVE_LENDS = ("0xd586e7f844cea2f87f50152665bcbc2c279d8d70",)
AAVE_FEE = 500                                            # 0.05%（受領書の 1.8718 ÷ 3,743.65）
EVIDENCE_ASSETS = ("0x49d5c2bdffac6ce2bfdb6640f4f80f226bc10bab", "0xa7d7079b0fead91f3e65f86e8915cb59c1a4c664")   # 相手の例の担保（WETH.e）・借入（USDC.e）
SEED_USERS = ()
UNI_FACTORY = "0x740b1c1de25031c31ff4fc9a62f554a55cdc1bad"   # Uniswap v3（Avalanche）。貸し手探し（flash のコールバックは uniswapV3FlashCallback）
LEND_FEES = (100, 500, 3000)
LEND_MIN = {"0xa7d7079b0fead91f3e65f86e8915cb59c1a4c664": 10 ** 8, "0xc7198437980c041c805a1edcba50c1ce5db95118": 10 ** 8,
            "0xd586e7f844cea2f87f50152665bcbc2c279d8d70": 100 * 10 ** 18}   # 100 ドル分も無いプールは貸し手に数えない
LEND_PEERS = ("0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e", "0x9702230a8ea53601f5cd2dc00fdbc13d4df4a8c7", "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7")
WNATIVE = "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7"    # WAVAX（markets.json の native）
USDC = "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e"       # 稼ぎ手ノート（2026-12-17-avalanche-0x2c08916e.md）の表記で USDC
USDC_E = "0xa7d7079b0fead91f3e65f86e8915cb59c1a4c664"     # Aave v2（Avalanche）の例の担保。USDC と 1 対 1 に近い比で換金されている（名前は未確認）
DAI_E = "0xd586e7f844cea2f87f50152665bcbc2c279d8d70"      # Aave v2（Avalanche）の例の借入。18 桁・ドルに近い通貨（名前は未確認）
# 相手たちが Avalanche の清算の換金に使ったプール（wiki status/markets.json の aave_avalanche・comp2_avalanche_0xbeb5d4・aave2_avalanche の証拠）。
# 取引所（工場）のアドレスは書かず、ここから factory()・token0()・token1()・fee() をオンチェーンで読む。
EVIDENCE_POOLS = ("0xff0855a9027f5f5c2bbacc4aac477afbeeefbea9", "0x2e587b9e7aa638d7eb7db5fe7447513bc4d0d28b",
                  "0xeb7e0191f4054868d97f33ca7a4176b226ccbd2f", "0xf01449c0ba930b6e2caca3def3ccbd7a3e589534",
                  "0x01c7c6066ec10b1cd4821e13b9fb063680ffa083",
                  "0x6e3b566454bcf07ccbcf6bc0b6a77f172142868e")     # 集中流動性（種類 0）
EVIDENCE_V2_POOLS = ("0x2a8a315e82f85d1f0658c5d66a452bbdd9356783", "0x63abe32d0ee76c05a11838722a63e012008416e6", "0xed8cbd9f0ce3c6986b22002f03c6475ceb7a6256")   # v2 型のペア（種類 3）
ALL_EVIDENCE_POOLS = EVIDENCE_POOLS + EVIDENCE_V2_POOLS
ZERO = "0x" + "0" * 40
STABLES = (USDC, USDC_E)                                  # 基準通貨の見分け用
MIDS = (WNATIVE, USDC, USDC_E)                            # 2 段のルートの中継に使う通貨
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ()                                         # 起動時に相手のプールの factory() から引く（state["venues"]）
V3_FEES = (100, 500, 2500, 3000, 10000)                   # これに相手のプールの fee() を足す
CL_FACTORY = "0xae6e5c62328ade73ceefd42228528b70c8157d0d"  # 12-23：相手のプール 0xf01449c0・0x65b9016c の factory()。getPool(a,b,int24) で引く（uint24 では答えない）
CL_TICKS = (1, 5, 10, 50, 100, 200)
V2_FACTORIES = ()
MAX_FACTORIES = 4
NATIVE_USD_FALLBACK = 0.0    # オラクルにネイティブの価格が無いときの値（0 = 価格なしとして数えない）
NATIVE_MIN_USD = 0.2         # ネイティブ（AVAX）の価格がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.0             # Avalanche（C チェーン）は L1 に載せる分が無い
HEAVY_SEC = 20            # 古いログのさかのぼりと全員の読み直しは 20 秒に 1 回。ほかの回は割れそうな人だけを見て速く回す（12-23：サーバーで 1 回 16〜26 秒かかっていた）
LOG_CHUNK = 2000             # 1 回の eth_getLogs の幅（断られたら半分にする）
BACK_MAX = 99_000_000        # さかのぼる上限（Aave v2 の始まりまで。昔に借りたままの人が多い。fb_liq_aave2_avax と同じ）

DRY_ADDR = "0x00000000000000000000000000000000000fb2ad"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 125
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 3            # 60 秒で約 75 ブロック進む（1 ブロック 0.8 秒）。1 回に最大 6,000 ブロックまで追いつく
BACK_CHUNKS = 10          # 古い側：重い回（20 秒に 1 回）に最大 20,000 ブロック。HEAVY_BUDGET_SEC で切る
FWD_START = 2000
MAX_BORROWERS = 12000    # 毎回読むのは割れそうな人（hot）だけ。全員は少しずつ順に読む
PRUNE_OVER = 5000        # 一覧がこれを超えたら、借入の無い人を外す（また借りれば新しい側のログで戻る）
UNREAD_MAX = 1200        # まだ口座を読んでいない人がこれより多い間は、さかのぼりを待つ
MC_CHUNK = 100
SWEEP_CHUNKS = 6           # 1 回に順に読む人数 ÷ MC_CHUNK（12,000 人なら約 10 分で 1 周）
HOT_HF = 1.10              # これより低い人を毎回読む
HOT_N = 400
HOT_MIN_USD = 50.0         # これより小さい借金の人は毎回の枠に入れない
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 7
SIZES = ((1, 1), (1, 2), (1, 5), (1, 20))   # 返済額：借入の全部（上限を超えた分はプールが切り詰める）・半分・2 割・5 分
PROBE = (1, 5)            # 道を比べるときの大きさ
PROBE2 = (1, 20)
TOP_ROUTES = 2
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない（相手の例は返済 2〜9.4 ドルで +0.02〜0.40 ドル）
HEAVY_BUDGET_SEC = 5      # さかのぼりに使う時間の上限（1 回）。越えたら残りは次の重い回に回す
# 前もって集めた借り手（SEED_FROM〜SEED_TO の借入のログを全部読み、今も 20 ドル以上借りている人だけ。頭の 0x は省く）。空なら使わない
SEED_FROM, SEED_TO = 0, 0
SEED_HEX = ""
STEP_BUDGET_SEC = 24
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 300        # 値下がりの間は状況がすぐ変わるので短い
FRESH_DEBT_USD, FRESH_RETRY_SEC = 300.0, 8     # 大きめの借金は、失敗しても 8 秒後にまた試す（値下がりの最中は Curve の値段が数秒で変わる）
INTENT_REPEAT_SEC = 60     # 同じ機会の依頼を出し直すまでの時間
GAS_FALLBACK = 1_500_000

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_LIQ = "0x" + kec(b"LiquidationCall(address,address,address,uint256,uint256,address,bool)").hex()
T_BORROW_V3 = "0x" + kec(b"Borrow(address,address,address,uint256,uint8,uint256,uint16)").hex()
T_BORROW_V2 = "0x" + kec(b"Borrow(address,address,address,uint256,uint256,uint256,uint16)").hex()
T_REPAY_V2 = "0x" + kec(b"Repay(address,address,address,uint256)").hex()          # topics[2] = 借り手
T_REPAY_V3 = "0x" + kec(b"Repay(address,address,address,uint256,bool)").hex()     # topics[2] = 借り手
USER_TOPICS = (T_BORROW_V3, T_BORROW_V2, T_REPAY_V2, T_REPAY_V3)                   # どれも topics[2] が借り手
LOG_TOPICS = list(USER_TOPICS) + [T_LIQ]
HOP = "(address,uint8,address)[]"
S_LIQUIDATE = sel("liquidate(address,address,address,address,uint256," + HOP + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_RESERVES = sel("getReservesList()")
S_PROVIDER_V3 = sel("ADDRESSES_PROVIDER()")
S_PROVIDER_V2 = sel("getAddressesProvider()")
S_ORACLE = sel("getPriceOracle()")
S_UNIT = sel("BASE_CURRENCY_UNIT()")
S_RDATA = sel("getReserveData(address)")
S_USERCONF = sel("getUserConfiguration(address)")
S_ACCOUNT = sel("getUserAccountData(address)")
S_PRICE = sel("getAssetPrice(address)")
S_DECIMALS = sel("decimals()")
S_BALANCE = sel("balanceOf(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_CLPOOL = sel("getPool(address,address,int24)")
S_PAIR = sel("getPair(address,address)")
S_FACTORY, S_TOKEN0, S_TOKEN1, S_FEE = sel("factory()"), sel("token0()"), sel("token1()"), sel("fee()")
# 契約のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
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


def call(to, data, frm=None, override=None, block="latest"):
    tx = {"to": to, "data": "0x" + data.hex()}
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

def dry_override():
    """未デプロイの契約を仮のアドレスに置く state override（owner・pool・aave は slot 0〜2）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(POOL), slot(2): word(AAVE)}}}


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）。12-18 P69（オーナー指示「P69 を直す」）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。
    試算の利益は超えない。前は半分だけで、通っても半分がガス代より少なければガス後マイナスになりえた。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))

def liq_data(lender, coll, debt, user, amount, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut), ...]（担保の資産 → 借入の資産）。"""
    return S_LIQUIDATE + encode(["address", "address", "address", "address", "uint256", HOP, "uint256"],
                                [lender, coll, debt, user, amount, [tuple(h) for h in route], min_profit])


def value_usd(amount, decimals, price, unit, base_usd):
    """オラクル価格（unit で割ると基準通貨）でドルにする。"""
    return amount / 10 ** decimals * price / unit * base_usd


def net_usd(profit_usd, gas, gas_price_wei, native_usd):
    """(ガス代のドル, 純益)。"""
    cost = gas * gas_price_wei / 1e18 * native_usd + L1_FEE_USD
    return cost, profit_usd - cost


def pick_pair(positions, prices, unit, base_usd, exclude=None, exclude_debt=()):
    """借り手の建玉から（担保の資産, 借入の資産, 借入の量）を選ぶ。担保は WETH.e・WBTC.e、借入は Curve から出せるステーブルだけ。どちらもドルで最大のもの。
    positions：[{"asset", "dec", "coll", "debt"}]"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), unit, base_usd)  # noqa: E731
    debts = [p for p in positions if p["asset"].lower() in OUTS and p["debt"] > 0 and prices.get(p["asset"], 0) > 0 and p["asset"] not in exclude_debt]
    colls = [p for p in positions if p["asset"].lower() in COLLS and p["coll"] > 0 and prices.get(p["asset"], 0) > 0 and p["asset"] != exclude]
    if not debts or not colls:
        return None
    d = max(debts, key=lambda p: val(p, "debt"))
    c = max(colls, key=lambda p: val(p, "coll"))
    return {"coll": c["asset"], "debt": d["asset"], "amount": d["debt"], "debt_dec": d["dec"],
            "debt_usd": round(val(d, "debt"), 6), "coll_usd": round(val(c, "coll"), 6)}


def base_and_native(prices, unit):
    """(基準通貨のドル, ネイティブのドル)。基準がドルかネイティブかは、ステーブルの価格で見分ける。分からなければ 0。"""
    base = 0.0
    for s in STABLES:
        p = prices.get(s.lower(), 0) / unit
        if p > 0:
            base = 1.0 if 0.9 < p < 1.1 else 1.0 / p
            break
    if base == 0.0 and unit == 10 ** 8:
        base = 1.0           # Aave v3 型の既定（ドル建て・8 桁）
    native = prices.get(WNATIVE.lower(), 0) / unit * base
    if native <= 0:
        native = NATIVE_USD_FALLBACK
    if not (NATIVE_MIN_USD < native < 100000):
        native = 0.0
    if not (0 < base < 100000):
        base = 0.0
    return base, native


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


def find_lenders(debt):
    """debt を貸せる Uniswap v3 のプールと Aave v3 [[pool, 手数料（1e6 分のいくつ）, 残高]]。手数料が安い順。"""
    qs = [(f, S_V3POOL + encode(["address", "address", "uint24"], [debt, t, f])) for t in LEND_PEERS if t != debt.lower() for f in LEND_FEES]
    found = {word_addr(r[:32]): f for (f, _), (ok, r) in zip(qs, multicall([(UNI_FACTORY, d) for _, d in qs]))
             if ok and len(r) >= 32 and word_addr(r[:32]) != ZERO}
    bal = multicall([(debt, S_BALANCE + addr_word(p)) for p in found]) if found else []
    out = [[p, f, word_int(r)] for (p, f), (ok, r) in zip(found.items(), bal) if ok and len(r) >= 32 and word_int(r) > 0]
    if debt.lower() in AAVE_LENDS:
        ok, r = multicall([(AAVE, S_RDATA + addr_word(debt))])[0]
        toks = reserve_tokens(r) if ok else None
        if toks:
            ok, r = multicall([(debt, S_BALANCE + addr_word(toks[0]))])[0]
            out.append([AAVE, AAVE_FEE, word_int(r) if ok and len(r) >= 32 else 0])
    return sorted((x for x in out if x[2] >= LEND_MIN.get(debt.lower(), 0)), key=lambda x: (x[1], -x[2]))


def lenders_for(state, debt, now):
    c = state.setdefault("lenders", {}).get(debt.lower())
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    r = find_lenders(debt)
    state["lenders"][debt.lower()] = {"t": now, "r": r}
    return r


def pick_lender(lenders, amount, route):
    """貸せる残高があり、ルートに使わないプール（flash の間はロックされる）のうち、いちばん安いもの。"""
    used = {h[0].lower() for h in route}
    return next((p for p, _f, n in lenders if n >= amount and p.lower() not in used), None)


def find_routes(coll, debt, venues=None):
    """預かり証 → av3CRV → 借入の資産。ほかのステーブルで引き出してからプールで替える道も足す（Curve の中の偏りと、Aave v2 の残高不足に備える）。
    種類 30〜32 は、Aave v2 が持っている分だけ借入の資産で引き出し、残りを別のステーブルで引き出す（12-05 は Aave v2 の DAI.e が 0.3 しか無かった）。"""
    coll, debt = coll.lower(), debt.lower()
    if coll not in COLLS or debt not in OUTS:
        return []
    head = [TRI, COLLS[coll], AV3CRV]
    routes = [[head, [A3, OUTS[debt], debt]]]
    for s, k in OUTS.items():
        if s != debt:
            for p, kind in direct_pools(s, debt, venues)[:1]:
                routes += [[head, [A3, k + 10, s], [p, kind, debt]], [head, [A3, k, s], [p, kind, debt]]]
    return routes[:MAX_ROUTES]


def routes_for(state, coll, debt, now):
    key = coll.lower() + "|" + debt.lower()
    c = state.setdefault("routes", {}).get(key)
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    same = coll.lower() == debt.lower()      # 同じ資産なら換金なし（プールを読まない）
    r = find_routes(coll, debt, None if same else load_venues(state, now))
    state["routes"][key] = {"t": now, "r": r}
    return r


# ---------- 市場・借り手 ----------

def reserve_tokens(ret):
    """getReserveData の戻り値 → (aToken, stableDebt, variableDebt)。v3 は 8 番目の語が id（小さい数）、v2 は aToken。"""
    if len(ret) < 32 * 11:
        return None
    i = 8 if word_int(ret, 7) < 2 ** 16 else 7
    return word_addr(ret[32 * i:32 * i + 32]), word_addr(ret[32 * (i + 1):32 * (i + 2)]), word_addr(ret[32 * (i + 2):32 * (i + 3)])


def reserve_use(ret):
    """getReserveData の戻り値 → {"id": 資産の番号, "off": 担保として清算できない資産か}。
    12-23 13:00 paper-judge：v2 は清算の線（設定の 16〜31 ビット）が 0 の資産を担保に選ぶと Error 43 で必ず取り消される（Polygon の USDT）。
    v3 は eMode だけの担保があるので、線では決めず、借り手の設定だけで見る。"""
    if word_int(ret, 7) < 2 ** 16:
        return {"id": word_int(ret, 7), "off": False}
    return {"id": word_int(ret, 11) if len(ret) >= 32 * 12 else None, "off": (word_int(ret, 0) >> 16) & 0xFFFF == 0}


def load_market(state, now):
    """プールから資産・オラクル・aToken／借入トークンを読む。読めなければ ValueError("market_config_bad")。"""
    rs = state.get("reserves")      # 12-23 15:00 paper-judge：前の版が覚えた一覧（担保に使えるかの印 off が無い）は読み直す（P171）
    if rs and now - state.get("market_t", 0) < MARKET_TTL and all("off" in r for r in rs.values()):
        return
    try:
        assets = [a.lower() for a in decode(["address[]"], call(POOL, S_RESERVES))[0]]
    except Exception:  # noqa: BLE001
        raise ValueError("market_config_bad") from None
    head = multicall([(POOL, S_PROVIDER_V3), (POOL, S_PROVIDER_V2)])
    prov = next((word_addr(r[:32]) for ok, r in head if ok and len(r) >= 32 and word_addr(r[:32]) != ZERO), None)
    if not assets or not prov:
        raise ValueError("market_config_bad")
    try:
        oracle = word_addr(call(prov, S_ORACLE)[:32])
    except Exception:  # noqa: BLE001
        raise ValueError("market_config_bad") from None
    res = multicall([(oracle, S_UNIT)] + [(POOL, S_RDATA + addr_word(a)) for a in assets] + [(a, S_DECIMALS) for a in assets])
    unit_ok = res[0][0] and len(res[0][1]) >= 32 and word_int(res[0][1]) > 0
    unit = word_int(res[0][1]) if unit_ok else 10 ** 18
    n = len(assets)
    reserves = {}
    for i, a in enumerate(assets):
        okr, rr = res[1 + i]
        okd, rd = res[1 + n + i]
        toks = reserve_tokens(rr) if okr else None
        if not toks or not okd or len(rd) < 32 or toks[0] == ZERO:
            continue
        reserves[a] = {"a": toks[0], "s": toks[1], "v": toks[2], "dec": word_int(rd), **reserve_use(rr)}
    if not reserves or oracle == ZERO or unit <= 0:
        raise ValueError("market_config_bad")
    state.update({"reserves": reserves, "oracle": oracle, "unit": unit, "unit_src": "oracle" if unit_ok else "default", "market_t": now})


def fix_unit(state, prices):
    """オラクルに BASE_CURRENCY_UNIT() が無く（目盛りを 18 桁と仮に置いた）、ステーブルの価格が 8 桁の 1 ドル前後なら、
    目盛りを 8 桁（ドル建て）に直す。ネイティブ建て（18 桁）なら、ステーブルの価格は 1e8 よりずっと大きいので当たらない。"""
    if state.get("unit_src") != "default":
        return
    for s in STABLES:
        if 5 * 10 ** 7 < prices.get(s.lower(), 0) < 2 * 10 ** 8:
            state["unit"], state["unit_src"] = 10 ** 8, "guess_usd8"
            return


def read_prices(state, block="latest"):
    assets = list(state["reserves"])
    extra = [x.lower() for x in (WNATIVE,) + STABLES if x.lower() not in state["reserves"]]
    res = multicall([(state["oracle"], S_PRICE + addr_word(a)) for a in assets + extra], block)
    return {a: (word_int(r) if ok and len(r) >= 32 else 0) for a, (ok, r) in zip(assets + extra, res)}


def get_logs(frm, to):
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": POOL,
                                "topics": [LOG_TOPICS]}], 30) or []


def parse_logs(logs):
    """→ (借り手 {addr: block}, 清算 [{block, tx, liquidator, user, coll, debt, amount}])"""
    borrowers, liqs = {}, []
    for lg in logs:
        t = lg.get("topics") or [""]
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        blk = int(lg["blockNumber"], 16)
        if t[0] in USER_TOPICS and len(t) >= 3:
            b = "0x" + t[2][-40:].lower()
            borrowers[b] = max(borrowers.get(b, 0), blk)
        elif t[0] == T_LIQ and len(t) >= 4 and len(d) >= 96:
            b = "0x" + t[3][-40:].lower()
            borrowers[b] = max(borrowers.get(b, 0), blk)
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "liquidator": word_addr(d[64:96]), "user": b,
                         "coll": "0x" + t[1][-40:].lower(), "debt": "0x" + t[2][-40:].lower(), "amount": word_int(d)})
    return borrowers, liqs


def heavy_due(state):
    """重い読み取り（さかのぼり・全員の読み直し）をしてよい回か。1 回の step に 1 度だけ呼ぶ。"""
    now = time.time()
    state["heavy"] = now - state.get("heavy_t", 0) >= HEAVY_SEC
    if state["heavy"]:
        state["heavy_t"] = now
    return state["heavy"]


def apply_seed(state, known):
    """一覧を 1 回だけ入れ、読み終わっている範囲（seed の to まで）はさかのぼらない。"""
    n = len(SEED_HEX)
    if state.get("seed_n") == n:
        return
    for u in SEED_HEX.split():
        known.setdefault("0x" + u, 0)
    if 0 < SEED_FROM <= state["back_floor"] <= SEED_TO:
        state["back_floor"] = SEED_TO
    state["seed_n"] = n


def scan(state, head, res):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす）。→ 新しい側の清算の一覧"""
    known = state.setdefault("borrowers", {})
    for u in SEED_USERS:
        known.setdefault(u.lower(), 0)
    tip = max(0, head - LOG_LAG)
    if "fwd" not in state:
        state["fwd"] = max(0, tip - FWD_START)
        state["back"] = state["fwd"]
        state["back_floor"] = max(0, tip - BACK_MAX)
    apply_seed(state, known)
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    fresh = []

    def shrink(e, where):
        k = rpc_kind(e)
        fail(res, k, where + ":" + str(e)[:120])
        if k == "rpc_range":
            state["chunk"] = max(MIN_CHUNK, chunk // 2)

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
        fresh += liqs
        state["fwd"] = to + 1
    back_t = time.time()
    for _ in range(BACK_CHUNKS if heavy_due(state) else 0):
        if time.time() - back_t > HEAVY_BUDGET_SEC or len(known) - len(state.get("acct", {})) > UNREAD_MAX:
            break
        to = state["back"] - 1
        frm = max(state["back_floor"], to - chunk + 1)
        if to < frm:
            break
        try:
            b, _liqs = parse_logs(get_logs(frm, to))
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_back")
            break
        for k, v in b.items():
            known.setdefault(k, v)
        state["back"] = frm
    if len(known) > MAX_BORROWERS:
        state["borrowers"] = dict(sorted(known.items(), key=lambda kv: -kv[1])[:MAX_BORROWERS])
    return fresh


def read_accounts(state, bs):
    """getUserAccountData → {addr: (借金（ドル・8 桁の目盛りで割った値）, hf)}。借金が無い人は None。"""
    out = {}
    for b, (ok, ret) in zip(bs, multicall([(POOL, S_ACCOUNT + addr_word(b)) for b in bs])):
        if ok and len(ret) >= 192:
            debt, hf = word_int(ret, 1), word_int(ret, 5)
            out[b] = (debt / state["unit"], hf / 1e18) if debt > 0 else None
    return out


def unhealthy(state, res):
    """healthFactor < 1 の借り手 [(addr, 借入の合計（基準通貨）, hf)]（借入が大きい順）。
    全員は順に少しずつ読み、割れそうな人（hot）だけを毎回読む（借り手が多いので、全員を毎回は読めない）。"""
    known, seen = state.setdefault("borrowers", {}), state.setdefault("acct", {})
    for b in [b for b in seen if b not in known]:
        seen.pop(b)
    n = SWEEP_CHUNKS * MC_CHUNK if state.get("heavy", True) else 0
    todo = [b for b in known if b not in seen][:n]              # まだ読んでいない人が先
    if len(todo) < n and seen:
        ks, at = list(seen), state.get("sweep_at", 0) % len(seen)
        more = ks[at:at + n - len(todo)]
        state["sweep_at"] = at + len(more)
        todo += more
    hot = sorted((b for b, v in seen.items() if v and v[0] >= HOT_MIN_USD and v[1] < HOT_HF), key=lambda b: seen[b][1])[:HOT_N]
    try:
        seen.update(read_accounts(state, list(dict.fromkeys(hot + todo))))
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "accounts:" + str(e)[:120])
        seen.update(read_accounts(state, hot[:MC_CHUNK]))       # 重いときも、いちばん割れそうな人だけは読む
    if len(known) > PRUNE_OVER:
        for b in [b for b, v in seen.items() if v is None]:
            known.pop(b, None)
            seen.pop(b)
    live = {b: v for b, v in seen.items() if v}
    near = sorted((v[1], b) for b, v in live.items() if v[0] >= HOT_MIN_USD and v[1] >= 1)[:3]
    res.update({"hot": len(hot), "accounts_known": len(seen), "with_debt": len(live), "debt_total_usd": round(sum(v[0] for v in live.values())),
                "heavy": state.get("heavy", True), "nearest": [{"user": b, "hf": round(h, 5), "debt_usd": round(live[b][0], 2)} for h, b in near]})
    fresh = set(hot) | set(todo)
    return sorted(((b, v[0], int(v[1] * 1e18)) for b, v in live.items() if b in fresh and 0 < v[1] < 1), key=lambda x: -x[1])


def positions_of(state, user, block="latest"):
    rs = state["reserves"]
    calls, idx = [], []
    for a, r in rs.items():
        for k in ("a", "v", "s"):
            if r[k] != ZERO:
                calls.append((r[k], S_BALANCE + addr_word(user)))
                idx.append((a, k))
    calls.append((POOL, S_USERCONF + addr_word(user)))
    res = multicall(calls, block)
    okc, conf = res[-1] if len(res) == len(calls) else (False, b"")
    conf = word_int(conf) if okc and len(conf) >= 32 else None      # 読めなければ今までどおり（残高だけで決める）
    pos = {}
    for (a, k), (ok, ret) in zip(idx, res):
        v = word_int(ret) if ok and len(ret) >= 32 else 0
        p = pos.setdefault(a, {"asset": a, "dec": rs[a]["dec"], "coll": 0, "debt": 0})
        if k == "a" and (rs[a].get("off") or (conf is not None and rs[a].get("id") is not None and not conf >> (2 * rs[a]["id"] + 1) & 1)):
            v = 0           # 担保として使われていない預け入れは清算できない（Error 43）
        p["coll" if k == "a" else "debt"] += v
    return [p for p in pos.values() if p["coll"] or p["debt"]]


def simulate(state, user, pair, now, deadline, reverts, block="latest"):
    """本番と同じ取引を eth_call。→ 最良の {src, route, amount, profit, data}（全部リバートなら None）"""
    routes = routes_for(state, pair["coll"], pair["debt"], now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    lenders = lenders_for(state, pair["debt"], now)
    if not lenders:
        reverts.append(("sim_revert_route", "no_lender"))
        return None
    cap = max(x[2] for x in lenders) * 19 // 20      # 貸し手の残高より大きい借金は、借りられる分だけ返す
    override = dry_override()

    def attempt(route, num, den):
        amount = min(pair["amount"], cap) * num // den
        if amount <= 0 or time.time() > deadline:
            return None
        lender = pick_lender(lenders, amount, route)
        if lender is None:
            reverts.append(("sim_revert_route", "no_lender"))
            return None
        data = liq_data(lender, pair["coll"], pair["debt"], user, amount, route)
        try:
            profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override, block=block))[0]
        except Exception as e:  # noqa: BLE001
            reverts.append(classify_revert(e))
            return None
        return {"lender": lender, "route": route, "amount": amount, "profit": profit, "data": data}

    # 先に同じ大きさで道を比べ、良い 2 本だけ大きさを変える（道 7 本 × 大きさ 4 通りを全部試すと時間が足りない）
    got = [g for g in (attempt(rt, *PROBE) for rt in routes) if g]
    if not got:                # 値下がりの底ではプールが浅い → 小さい額でもう一度だけ比べる
        got = [g for g in (attempt(rt, *PROBE2) for rt in routes) if g]
    for rt in [g["route"] for g in sorted(got, key=lambda g: -g["profit"])[:TOP_ROUTES]] or routes[:1]:
        got += [g for g in (attempt(rt, *sz) for sz in SIZES if sz not in (PROBE, PROBE2)) if g]
    return max(got, key=lambda g: g["profit"]) if got else None


def lendable(state, positions, now):
    """借金の資産のうち、貸せるプールが無いもの（DAI.e など）。先に外して、同じ借り手のほかの借金を狙う。"""
    return tuple(p["asset"] for p in positions if p["debt"] > 0 and not lenders_for(state, p["asset"], now))


def best_of(state, user, positions, prices, base_usd, now, deadline, reverts):
    """貸し手のある、いちばん大きい借金 × いちばん大きい担保で試し、だめなら 2 番目の担保でも試す。→ (pair, best)"""
    skip = lendable(state, positions, now)
    first = pick_pair(positions, prices, state["unit"], base_usd)
    pair = pick_pair(positions, prices, state["unit"], base_usd, exclude_debt=skip)
    if pair is None or pair["debt_usd"] < MIN_DEBT_USD:
        reverts.append(("sim_revert_route", "no_lender"))
        return first, None
    best = simulate(state, user, pair, now, deadline, reverts)
    if best is None:
        alt = pick_pair(positions, prices, state["unit"], base_usd, exclude=pair["coll"], exclude_debt=skip)
        if alt and alt["coll_usd"] >= 0.1 * pair["coll_usd"]:
            b2 = simulate(state, user, alt, now, deadline, reverts)
            if b2:
                return alt, b2
        other = pick_pair(positions, prices, state["unit"], base_usd, exclude_debt=(*skip, pair["debt"]))
        if other and other["debt_usd"] >= max(MIN_DEBT_USD, 0.05 * pair["debt_usd"]):      # 2 番目の借金（いちばん大きい DAI.e は貸し手も売り場も浅い）
            b3 = simulate(state, user, other, now, deadline, reverts)
            if b3:
                return other, b3
    return pair, best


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
        ep = eps.get(lq["user"])
        if ep and lq["block"] > ep["block"]:
            race["won_race"] += 1
            state.setdefault("won", []).append({"user": lq["user"], "our_block": ep["block"], "their_block": lq["block"],
                                               "their_tx": lq["tx"], "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"]})
            state["won"] = state["won"][-10:]
            eps.pop(lq["user"], None)
        elif lq["user"] in known_before:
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
        load_market(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "プールの資産・オラクルが読めない")
        res["errors"] += 1
        return
    known_before = set(state.get("borrowers", {}))
    fresh = scan(state, head, res)
    race = judge_races(state, fresh, known_before, res)
    bad = unhealthy(state, res)
    eps = state.setdefault("episodes", {})
    bad_set = {b for b, _, _ in bad}
    for b in [b for b in eps if b not in bad_set]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    prices, base_usd, native_usd, gas_price = {}, 0.0, 0.0, 0
    if bad:
        prices = read_prices(state)
        fix_unit(state, prices)
        base_usd, native_usd = base_and_native(prices, state["unit"])
        gas_price = int(rpc("eth_gasPrice", []), 16)
    cands, revert_detail, positive_now = [], {}, 0
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in bad_set}
    state["skip"] = skip
    todo = [x for x in bad if x[0] not in skip][:MAX_CANDIDATES]
    # 12-19 23:00：試算の持ち時間は読み終わってから数える（読みが STEP_BUDGET_SEC を超えた回に、試算の前で時間切れになっていた。
    # fb_liq_aave2_poly_3f4a は 307 回で機会 0 だった。notes/fb/2026-12-19-2300-fix-sim-starved-by-reading.md）
    deadline = max(deadline, time.time() + 14)
    for user, _debt_base, hf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        if base_usd <= 0 or native_usd <= 0:
            fail(res, "price_unreliable", "基準通貨かネイティブの価格が取れない")
            continue
        try:
            positions = positions_of(state, user)
            pair = pick_pair(positions, prices, state["unit"], base_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        if pair is None or pair["amount"] <= 0:
            fail(res, "no_route")        # 担保か借入が Curve で扱えない人（fb_liq_aave2v3_avax が見る）
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        if pair["debt_usd"] < MIN_DEBT_USD:
            fail(res, "dust_skipped")
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            pair, best = best_of(state, user, positions, prices, base_usd, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        c = {"user": user, "hf": round(hf / 1e18, 5), "coll": pair["coll"], "debt": pair["debt"],
             "debt_usd": pair["debt_usd"], "coll_usd": pair["coll_usd"], "block": head}
        if best is None:
            kinds = [k for k, _ in reverts] or ["sim_revert_protocol"]
            top = max(set(kinds), key=kinds.count)
            fail(res, top)
            c["result"] = top
            cands.append(c)
            skip[user] = t0 + (FRESH_RETRY_SEC if pair["debt_usd"] >= FRESH_DEBT_USD else SKIP_FAIL_SEC)
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd = value_usd(best["profit"], pair["debt_dec"], prices.get(pair["debt"], 0), state["unit"], base_usd)
        cost, net = net_usd(p_usd, gas, gas_price, native_usd)
        c.update({"result": "sim_ok", "lender": best["lender"], "hops": len(best["route"]), "profit_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[user] = t0 + (FRESH_RETRY_SEC if pair["debt_usd"] >= FRESH_DEBT_USD else SKIP_FAIL_SEC)
            continue
        positive_now += 1
        # 本番の依頼。送り先は送る係（live の固定のプログラム）がデプロイした契約に決まる。
        # minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方（それ未満なら契約が取り消す。12-18 P69）
        if t0 - state.setdefault("asked", {}).get(user, 0) >= INTENT_REPEAT_SEC:      # 同じ機会の依頼は 60 秒に 1 回まで
            state["asked"] = {**{b: t for b, t in state["asked"].items() if t0 - t < 3600}, user: int(t0)}
            res.setdefault("intents", []).append({
                "chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル",
                "data": "0x" + liq_data(best["lender"], pair["coll"], pair["debt"], user, best["amount"], best["route"],
                                        min_profit_floor(best["profit"], p_usd, cost)).hex()})
        if user not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    found = {h[0].lower() for c in state.get("routes", {}).values() for r in c["r"] for h in r}
    res.update({
        "head": head, "reserves": len(state["reserves"]), "base_unit": str(state["unit"]), "unit_src": state.get("unit_src"),
        "borrowers": len(state.get("borrowers", {})), "unhealthy_accounts": len(bad), "skipped_accounts": len(bad) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "evidence_assets_listed": [a for a in EVIDENCE_ASSETS if a in state["reserves"]],
        "evidence_pools_found": [p for p in ALL_EVIDENCE_POOLS if p in found],
        "venue_factories": (state.get("venues") or {}).get("factories", []) + (state.get("venues") or {}).get("factories_v2", []),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": revert_detail,
        "native_usd": round(native_usd, 4), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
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


# AaveV2CurveLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610085575f3560e01c80638da5cb5b116100585780638da5cb5b14610104578063c16548d114610116578063e9cbafb014610137578063fa461e331461014a575f80fd5b806316f0115b146100895780631b11d0ff146100b95780637a4e4ecf146100dc578063819faf7b146100f1575b5f80fd5b60015461009c906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100cc6100c73660046117d3565b61015d565b60405190151581526020016100b0565b6100ef6100ea36600461184a565b610277565b005b60025461009c906001600160a01b031681565b5f5461009c906001600160a01b031681565b610129610124366004611874565b6102bc565b6040519081526020016100b0565b6100ef61014536600461193e565b610737565b6100ef61015836600461193e565b6107d4565b6002545f906001600160a01b03163314158061018a57506002546006546001600160a01b03908116911614155b8061019e57506001600160a01b0384163014155b806101ac5750600354600114155b156101ca57604051630d84beff60e31b815260040160405180910390fd5b5f610214876101d988826119a1565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f9201919091525061085492505050565b9050876001600160a01b0316816001600160a01b03161461024857604051630d84beff60e31b815260040160405180910390fd5b6002546102699089906001600160a01b0316610264898b6119a1565b610bb3565b506001979650505050505050565b5f546001600160a01b031633146102a1576040516330cd747160e01b815260040160405180910390fd5b5f546102b89083906001600160a01b031683610d86565b5050565b5f80546001600160a01b031633146102e7576040516330cd747160e01b815260040160405180910390fd5b6003541561030857604051633ef3337560e01b815260040160405180910390fd5b600383111561032a5760405163c4c321d160e01b815260040160405180910390fd5b821561037e576001600160a01b03871684846103476001826119ba565b818110610356576103566119cd565b905060600201604001602081019061036e91906119e1565b6001600160a01b03161415610395565b866001600160a01b0316886001600160a01b031614155b156103b35760405163c4c321d160e01b815260040160405180910390fd5b60016003556040516370a0823160e01b81523060048201525f906001600160a01b038916906370a0823190602401602060405180830381865afa1580156103fc573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104209190611a03565b90505f898989888860405160200161043c959493929190611a28565b60408051808303601f19018152919052600680546001600160a01b0319166001600160a01b038e8116918217909255600254929350911690036104e3576002546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c906104b19030908d908c9087905f90600401611b11565b5f604051808303815f87803b1580156104c8575f80fd5b505af11580156104da573d5f803e3d5ffd5b505050506105f4565b5f896001600160a01b03168c6001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa15801561052a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061054e9190611b59565b6001600160a01b03161490508b6001600160a01b031663490e6cbc3083610575575f610577565b8a5b84610582578b610584565b5f5b8c87604051602001610597929190611b74565b6040516020818303038152906040526040518563ffffffff1660e01b81526004016105c59493929190611b8c565b5f604051808303815f87803b1580156105dc575f80fd5b505af11580156105ee573d5f803e3d5ffd5b50505050505b600680546001600160a01b03191690556040516370a0823160e01b81523060048201525f906001600160a01b038b16906370a0823190602401602060405180830381865afa158015610648573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061066c9190611a03565b905082811161067b575f610685565b61068583826119ba565b9350848410156106b75760405163c7cdcdad60e01b815260048101859052602481018690526044015b60405180910390fd5b5f60035580156106d8575f546106d8908b906001600160a01b031683610d86565b604080516001600160a01b038d811682528c81166020830152918101869052908a16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a250505098975050505050505050565b6006546001600160a01b03163314158061075a57506006546001600160a01b0316155b806107685750600354600114155b1561078657604051630d84beff60e31b815260040160405180910390fd5b5f8061079483850185611c30565b90925090505f856107a588856119a1565b6107af91906119a1565b90505f6107bd848385610854565b90506107ca813384610d86565b5050505050505050565b6004546001600160a01b0316331415806107f757506004546001600160a01b0316155b806108055750600354600114155b1561082357604051630d84beff60e31b815260040160405180910390fd5b5f8085136108315783610833565b845b60055490915061084d906001600160a01b03163383610d86565b5050505050565b5f805f60608480602001905181019061086d9190611cc9565b60015492975092955093509091506108909085906001600160a01b031689610bb3565b5f8082511180156108eb5750815f815181106108ae576108ae6119cd565b60200260200101516020015160ff16600b14806108eb5750815f815181106108d8576108d86119cd565b60200260200101516020015160ff16600c145b90505f816108f957846109ae565b825f8151811061090b5761090b6119cd565b60200260200101515f01516001600160a01b031663c6610657600a855f81518110610938576109386119cd565b60200260200101516020015161094e9190611def565b6040516001600160e01b031960e084901b16815260ff9091166004820152602401602060405180830381865afa15801561098a573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109ae9190611b59565b60015460405162a718a960e01b81526001600160a01b03888116600483015289811660248301528781166044830152606482018d9052851515608483015292935091169062a718a99060a4015f604051808303815f87803b158015610a11575f80fd5b505af1158015610a23573d5f803e3d5ffd5b5050600154610a3f92508891506001600160a01b03165f610bb3565b825115610b11576040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610a8a573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610aae9190611a03565b90505f5b8451811015610b0e57610ae1858281518110610ad057610ad06119cd565b602002602001015184848b8e610e4b565b9150848181518110610af557610af56119cd565b6020908102919091010151604001519250600101610ab2565b50505b6040516370a0823160e01b81523060048201525f906001600160a01b038816906370a0823190602401602060405180830381865afa158015610b55573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b799190611a03565b905088811015610ba65760405163ba0e3cc360e01b815260048101829052602481018a90526044016106ae565b5050505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610c0c91611e08565b5f604051808303815f865af19150503d805f8114610c45576040519150601f19603f3d011682016040523d82523d5f602084013e610c4a565b606091505b5091509150811580610c785750805115801590610c78575080806020019051810190610c769190611e23565b155b15610c9657604051631fa04fcd60e11b815260040160405180910390fd5b825f03610ca4575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610cfb9190611e08565b5f604051808303815f865af19150503d805f8114610d34576040519150601f19603f3d011682016040523d82523d5f602084013e610d39565b606091505b509092509050811580610d685750805115801590610d68575080806020019051810190610d669190611e23565b155b1561084d57604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610de19190611e08565b5f604051808303815f865af19150503d805f8114610e1a576040519150601f19603f3d011682016040523d82523d5f602084013e610e1f565b606091505b5091509150811580610d685750805115801590610d68575080806020019051810190610d669190611e23565b5f831580610e6e5750846001600160a01b031686604001516001600160a01b0316145b80610e88575060065486516001600160a01b039081169116145b15610ea65760405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610eee573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f129190611a03565b90505f87604001516001600160a01b0316876001600160a01b0316109050876020015160ff165f0361104e578751600480546001600160a01b039283166001600160a01b0319918216811790925560058054938b16939091169290921790915563128acb0830838981610f995773fffd8963efd1fc6a506488495d951d5263988d25610fa0565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015611007573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061102b9190611e42565b5050600480546001600160a01b0319908116909155600580549091169055611402565b876020015160ff166003036111f4575f80895f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa15801561109e573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110c29190611e7f565b50915091505f80846110e757826001600160701b0316846001600160701b03166110fc565b836001600160701b0316836001600160701b03165b90925090505f61110e8b6103e5611ecb565b90508061111d846103e8611ecb565b61112791906119a1565b6111318383611ecb565b61113b9190611ef6565b975061114b8c8e5f01518d610d86565b5f808761115957895f61115c565b5f8a5b915091508e5f01516001600160a01b031663022c0d9f8383306040518463ffffffff1660e01b81526004016111bb9392919092835260208301919091526001600160a01b031660408201526080606082018190525f9082015260a00190565b5f604051808303815f87803b1580156111d2575f80fd5b505af11580156111e4573d5f803e3d5ffd5b5050505050505050505050611402565b876020015160ff16600b14806112115750876020015160ff16600c145b156112bc5761122487895f015188610bb3565b875f01516001600160a01b0316635b41b908600a8a602001516112479190611def565b6040516001600160e01b031960e084901b16815260ff90911660048201525f60248201819052604482018a905260648201526084015f604051808303815f87803b158015611293575f80fd5b505af11580156112a5573d5f803e3d5ffd5b505050506112b787895f01515f610bb3565b611402565b6014886020015160ff16101580156112dc57506016886020015160ff1611155b806113025750601e886020015160ff161015801561130257506020886020015160ff1611155b156113e95761131587895f015188610bb3565b601e886020015160ff161061133f57875161133290878787611484565b61133c90876119ba565b95505b875f01516001600160a01b031663517a55a387600a8b602001516113639190611f09565b6040516001600160e01b031960e085901b168152600481019290925260ff16600f0b60248201525f6044820152600160648201526084016020604051808303815f875af11580156113b6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906113da9190611a03565b506112b787895f01515f610bb3565b60405163c4c321d160e01b815260040160405180910390fd5b60408089015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa15801561144a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061146e9190611a03565b61147891906119ba565b98975050505050505050565b6040516370a0823160e01b81523060048201525f9081906001600160a01b038516906370a0823190602401602060405180830381865afa1580156114ca573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906114ee9190611a03565b90505f5b600381101561173757604051630b9947eb60e41b8152600481018290526001600160a01b03808716919089169063b9947eb090602401602060405180830381865afa158015611543573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906115679190611b59565b6001600160a01b03160361172f575f856001600160a01b03166370a08231896001600160a01b031663c6610657856040518263ffffffff1660e01b81526004016115b391815260200190565b602060405180830381865afa1580156115ce573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906115f29190611b59565b6040516001600160e01b031960e084901b1681526001600160a01b039091166004820152602401602060405180830381865afa158015611634573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906116589190611a03565b90505f838611611668575f611672565b61167284876119ba565b90508181111561167f5750805b805f03611692575f945050505050611751565b61169a611759565b818185600381106116ad576116ad6119cd565b6020020152604051635b8369f560e01b81526001600160a01b038b1690635b8369f5906116e39084908d90600190600401611f2a565b6020604051808303815f875af11580156116ff573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906117239190611a03565b95505050505050611751565b6001016114f2565b5060405163c4c321d160e01b815260040160405180910390fd5b949350505050565b60405180606001604052806003906020820280368337509192915050565b6001600160a01b038116811461178b575f80fd5b50565b5f8083601f84011261179e575f80fd5b50813567ffffffffffffffff8111156117b5575f80fd5b6020830191508360208285010111156117cc575f80fd5b9250929050565b5f805f805f8060a087890312156117e8575f80fd5b86356117f381611777565b95506020870135945060408701359350606087013561181181611777565b9250608087013567ffffffffffffffff81111561182c575f80fd5b61183889828a0161178e565b979a9699509497509295939492505050565b5f806040838503121561185b575f80fd5b823561186681611777565b946020939093013593505050565b5f805f805f805f8060e0898b03121561188b575f80fd5b883561189681611777565b975060208901356118a681611777565b965060408901356118b681611777565b955060608901356118c681611777565b94506080890135935060a089013567ffffffffffffffff808211156118e9575f80fd5b818b0191508b601f8301126118fc575f80fd5b81358181111561190a575f80fd5b8c602060608302850101111561191e575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b5f805f8060608587031215611951575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611975575f80fd5b6119818782880161178e565b95989497509550505050565b634e487b7160e01b5f52601160045260245ffd5b808201808211156119b4576119b461198d565b92915050565b818103818111156119b4576119b461198d565b634e487b7160e01b5f52603260045260245ffd5b5f602082840312156119f1575f80fd5b81356119fc81611777565b9392505050565b5f60208284031215611a13575f80fd5b5051919050565b60ff8116811461178b575f80fd5b5f6080820160018060a01b03808916845260208189166020860152604082891660408701526060608060608801528488865260a0880190508995505f5b89811015611ab3578635611a7881611777565b8616825286850135611a8981611a1a565b60ff168286015286840135611a9d81611777565b8616828501529582019590820190600101611a65565b509c9b505050505050505050505050565b5f5b83811015611ade578181015183820152602001611ac6565b50505f910152565b5f8151808452611afd816020860160208601611ac4565b601f01601f19169290920160200192915050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611b4390830185611ae6565b905061ffff831660808301529695505050505050565b5f60208284031215611b69575f80fd5b81516119fc81611777565b828152604060208201525f6117516040830184611ae6565b60018060a01b0385168152836020820152826040820152608060608201525f611bb86080830184611ae6565b9695505050505050565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff81118282101715611bf957611bf9611bc2565b60405290565b604051601f8201601f1916810167ffffffffffffffff81118282101715611c2857611c28611bc2565b604052919050565b5f8060408385031215611c41575f80fd5b8235915060208084013567ffffffffffffffff80821115611c60575f80fd5b818601915086601f830112611c73575f80fd5b813581811115611c8557611c85611bc2565b611c97601f8201601f19168501611bff565b91508082528784828501011115611cac575f80fd5b80848401858401375f848284010152508093505050509250929050565b5f805f8060808587031215611cdc575f80fd5b8451611ce781611777565b80945050602080860151611cfa81611777565b80945050604080870151611d0d81611777565b8094505060608088015167ffffffffffffffff80821115611d2c575f80fd5b818a0191508a601f830112611d3f575f80fd5b815181811115611d5157611d51611bc2565b611d5f868260051b01611bff565b8181528681019250606090910283018601908c821115611d7d575f80fd5b928601925b81841015611dde5784848e031215611d98575f80fd5b611da0611bd6565b8451611dab81611777565b815284880151611dba81611a1a565b8189015284870151611dcb81611777565b8188015283529284019291860191611d82565b999c989b5096995050505050505050565b60ff82811682821603908111156119b4576119b461198d565b5f8251611e19818460208701611ac4565b9190910192915050565b5f60208284031215611e33575f80fd5b815180151581146119fc575f80fd5b5f8060408385031215611e53575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611e7a575f80fd5b919050565b5f805f60608486031215611e91575f80fd5b611e9a84611e64565b9250611ea860208501611e64565b9150604084015163ffffffff81168114611ec0575f80fd5b809150509250925092565b80820281158282048414176119b4576119b461198d565b634e487b7160e01b5f52601260045260245ffd5b5f82611f0457611f04611ee2565b500490565b5f60ff831680611f1b57611f1b611ee2565b8060ff84160691505092915050565b60a0810181855f5b6003811015611f51578151835260209283019290910190600101611f32565b505050836060830152821515608083015294935050505056fea26469706673582212206e969a5d431e6a150f2c7666b2ce3a3f992131641e577e3075d69f3c763653f364736f6c63430008180033"

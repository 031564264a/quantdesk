"""fb_liq_aave2_loop_poly：Polygon の Aave v2 で「ステーブルが担保」の人（担保も借金も USDC.e の積み増しなど）の清算を、Curve の値段の差も一緒に取る形の試算（paper）。

作り手：稼ぎ手（Claude Opus 5.6、2026-12-23）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
まねた相手（受領書を tools/rpc_quick.py で読んだ）：
  清算：契約 0x71034972ac55010b778457cb75c36b7d313420ed、0x60eef781c037b54e85531ff041ee65a8eed1b33ece07206bc02da69dbc879325（99378801、返済 389.67・+19.48 USDC.e、ガス 31.86 POL）
    契約 0xf18401443033029c04b9f30979f9f422d973a5c2、0x35f6a7d6c07900b9cc80bb668ce37a7e561b21ba6a31b0d7d61f77607385ccc4（99490646、返済 229.85・+11.49 USDC.e、ガス 0.48 POL）
  売り道（am3CRV → aTriCrypto → amWETH → WETH）：契約 0x60f4f21788f4723832262e33ca26c234262a6d83、0x3aa750d3280cb4770271aa8d45ab8cf7c5ee170da48428e2cfdfdfdd16670349
なぜ取れるか：Aave v2 は凍結中で新しく預けられないので、Curve の aTriCrypto の amWETH は市場より約 6〜10% 安いまま直らない（入口の am3CRV が手に入らない）。
  清算でもらう amUSDC はその入口になる。相手は USDC.e に引き出すだけで、この分を取っていない。99378801 の再現：相手 +19.48、この単位 +61.31。
いつ割れるか：担保と借金が同じ通貨の人は、値段でなく利息だけで割れる。時刻を進めた getUserAccountData で割れる時刻を計算できる（直近 6 件のうち 4 件がこの形で、割れた最初のブロックで取られていた）。
やること：借り手を集めて健全度を見る（fb_liq_aave2_curve_poly の写し）→ 割れそうな人の割れる時刻（interest_due）を出す → 割れる 2 分前からは、次のブロックの時刻に進めて
  本番と同じ契約（live/Contract.sol）を仮の番地に置いて試す → ガスを引いてプラスなら依頼を出す。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aave2_loop_poly"
CHAIN = "polygon"
RELAY = "http://127.0.0.1:8545/paper/polygon"

# ---------- 市場ごとの設定（このクラウドの作業場からはチェーンを読めないので、起動のたびにオンチェーンで確かめる） ----------
POOL = "0x8dFf5E27EA6b7AC08EbFdf9eB090F32ee9a30fcf"       # Aave v2 の LendingPool（markets.json の addr）
EARNERS = ("0x71034972ac55010b778457cb75c36b7d313420ed", "0xf18401443033029c04b9f30979f9f422d973a5c2")
EVIDENCE_TX = "0x60eef781c037b54e85531ff041ee65a8eed1b33ece07206bc02da69dbc879325"
EVIDENCE_POOLS = ("0x45dda9cb7c25131df268515131f647d726f50608", "0xeef1a9507b3d505f0062f2be9453981255b503c8")     # WETH・WBTC を USDC.e に売る v3 のプール（受領書から）
SEED_USERS = ("0x829a13a64b7cfe88c0d91c29f0f269860e1f8631", "0xf04be54b660d3717d0e2a55acc81fe22b95895b3", "0x6b7877479d4f179f71afa2a06724e5b28204c404",
              "0xbbaca8064a22c9c8d0493ec5b356195c727816fa", "0x4c43ec5fc57927640ceb36e35c5904082a5d421c", "0xfb6a5b56bb615269a855e0fc5cb3c7c514d1b8d0")   # 相手が清算した借り手（まだ借りている）
MORPHO = "0x1bF0c2541F820E775182832f06c0B7Fc27A25f67"     # Morpho Blue（Polygon）。flashLoan は手数料なし（src 0）。相手 2 が使った貸し手
VAULT = "0xBA12222222228d8Ba445958a75a0704d566BF2C8"      # Balancer v2 の Vault（src 1）。相手 3 が使った貸し手
LENDER = "0x794a61358D6845594F94dc1DB02A252b5b4814aD"     # Aave v3 のプール（src 2、手数料 0.05%）。Morpho・Balancer には大口を貸せる残高が無いことがある（12-05 の Morpho の USDC.e は 456）
SRCS = (2, 0, 1)                                          # 大口を貸せる Aave v3 で道と額を決めてから、手数料の無い 2 つで同じ取引を試す
# ---------- Curve（番地は受領書から。coins・関数は 12-23 にコードと eth_call で確かめた） ----------
TRI = "0x92215849c439E1f8612b6646060B4E3E5ef822cC"        # aTriCrypto：coins(0) = am3CRV、coins(1) = amWBTC、coins(2) = amWETH
A3 = "0x445FE580eF8d70FF569aB36e80c647af338db351"         # Curve の aave プール：underlying_coins(0〜2) = DAI・USDC.e・USDT
AM3CRV = "0xE7a24EF0C5e95Ffb0f6684b813A78F2a3AD7D171"
AMWBTC, AMWETH = "0x5c2ed810328349100a66b82b78a1791b101c9d61", "0x28424507fefb6f7f8e9d3860f56504e4e5f5f390"      # aTriCrypto の coins(1)・coins(2)
WBTC_, WETH_ = "0x1bfd67037b42cf73acf2047067bd4f2c47d9bfd6", "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619"
LEGS = ((WETH_, 52, AMWETH), (WBTC_, 51, AMWBTC))         # am3CRV を何に替えるか
COLLS = {"0x8f3cf7ad23cd3cadbd9735aff958023239c6a063": 40, "0x2791bca1f2de4661ed88a30c99a7a9449aa84174": 41, "0xc2132d05d31c914a87c6611c10748aeb04b58e8f": 42}     # 担保 → 1 段目の種類
OUTS = {**{k: 0 for k in COLLS}, WETH_: 0, WBTC_: 0}      # 借入：ステーブルか WETH・WBTC
WNATIVE = "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270"    # WPOL
WETH = "0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619"
STABLES = ("0xc2132D05D31c914a87C6611C10748AEb04B58e8F", "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174",
           "0x8f3Cf7ad23Cd3CaDbD9735AFf958023239c6A063", "0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359")   # USDT・USDC.e・DAI・USDC
MIDS = (WNATIVE, STABLES[1], STABLES[0], WETH)
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ("0x1F98431c8aD98523631AE4a59f267346ea31F984",)        # Uniswap v3（種類 0）
V3_FEES = (100, 500, 3000, 10000)
V2_FACTORIES = ("0x5757371414417b8C6CAad45bAeF941aBc7d3Ab32", "0xc35DADB65012eC5796536bD9864eD8773aBc74C4")   # QuickSwap v2・Sushi v2（種類 3、0.3%）
NATIVE_USD_FALLBACK = 0.0    # オラクルにネイティブの価格が無いときの値（0 = 価格なしとして数えない）
NATIVE_MIN_USD = 0.01        # ネイティブ（POL）の価格がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.0             # Polygon は L1 に載せる分が無い
LOG_CHUNK = 2500             # 1 回の eth_getLogs の幅（断られたら半分にする。写し元は 10000 から 2 回断られて 2500 で読めていた）
# さかのぼる上限。12-23：10,000,000 → 60,000,000。市場の借金 約 158 万ドルに対し、前の範囲のログに出た人しか知らず、昔に借りたままの人が見えなかった
BACK_MAX = 60_000_000
PRUNE_OVER = 6000            # 一覧がこれを超えたら、借入の無い人を外す
SEEDS = {u.lower() for u in SEED_USERS}
UNREAD_MAX = 600             # まだ口座を読んでいない人がこれより多い間は、さかのぼりを待つ（上限で古い人を落とさない）

DUE_EVERY_SEC, DUE_AHEAD_SEC, DUE_MAX = 600, 3 * 86400, 40     # 割れる時刻の計算：10 分ごと、3 日先まで、近い順に 40 人
PRE_SEC = 120              # 割れる見込みの何秒前から、次のブロックの時刻で試すか
BLOCK_STEP = 2             # 次のブロックの時刻（1 秒と 2 秒が交互なので、遅い方）
NO_PROFIT = 2 ** 255        # 届かない最低利益。取り消しの中身 NotEnoughProfit(実際の利益, …) から利益を読む
DRY_ADDR = "0x00000000000000000000000000000000000fb2c7"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
MIN_CHUNK = 100
LOG_LAG = 30              # ログは最新から 30 ブロック（約 1 分）手前まで（写し元は 2 で「invalid block range params」が 928 回）
FWD_CHUNKS = 8            # 新しい側：最初の回で FWD_START（20,000 ブロック）を読み切る
BACK_CHUNKS = 6           # 古い側：1 回に 6 回まで試す（全部通れば 15,000 ブロック。1,000 万ブロックを約 5.5 時間で）
BACK_CHUNK = 2500         # 古い側の幅（写し元が読めていた幅）
SCAN_BUDGET_SEC = 10      # ログ読みがこの秒数を超えたら、古い側は次の回へ（最初の 12 回は借り手 4 人で 1 回 22 秒＝ほぼログ読み）
BACK_MIN_CHUNK = 500
BACK_HALVE_AFTER = 12     # 続けてこの回数（2 回ぶん）幅で断られたら半分に
FWD_START = 20000
MAX_BORROWERS = 12000
MC_CHUNK = 30             # まとめ読み 1 回の件数（写し元は 150 で out of gas。v2 の getUserAccountData は資産の数だけ回る）
MC_GAS = 10_000_000       # まとめ読みのガス上限
INTENT_REPEAT_SEC = 600   # 同じ機会の依頼を出し直すまでの時間
# 12-19 23:55：依頼は「速い回」でだけ出す（notes/fb/2026-12-19-2345-intent-too-old-fast-path.md）。送る係は成績表の last_ok（＝回の始まり）から 90 秒を
# 超えた依頼を黙って捨て、成績表は 60 秒に 1 回しか書かれない。1 回 58〜75 秒のこの単位の依頼は、見える前に 90 秒を超える。
# 遅い回で見つけたプラスは pending に置き、次の回の頭で同じ取引を試算し直して依頼を出し、その回はそこで終える。
FRESH_SEC = 10            # 回の始めからこの秒数までなら、その回のうちに依頼を出してよい
FRESH_END_SEC = 20        # 依頼を出した回は、始めからこの秒数で試算を打ち切る（20 ＋ 書き出し待ち 60 ＋ 送る係の見回り 5 ＜ 90）
PENDING_MAX_SEC = 240     # 置いた候補を確かめ直すまでの上限
PENDING_MAX = 3           # 送る係が 1 回に読む依頼は 3 本まで
SIM_GAS = 6_000_000       # 試算 1 回のガス上限（相手の実際のガスは 172 万・228 万）
NEAR_HF = 102 * 10 ** 16   # 健全度がこれ以下の借り手は毎回読む
REST_PER_RUN = 90         # それ以外は 1 回にこの人数ずつ順番に読む。12-19 23:00：240 → 90（1 回 35〜57 秒・間隔 30 秒で、読みだけで持ち時間を使い切っていた。2,245 人で約 25 回で一巡）
VERY_NEAR_HF = 1002 * 10 ** 15   # これ以下は毎回、これより上で NEAR_HF 以下は順番読みと同じ回だけ（12-23：498 人を毎回読んで 13.57 秒かかっていた）
REST_EVERY_SEC = 20       # 12-23：順番読みは 20 秒に 1 回（前は毎回で、口座の読みに 1 回 10.05 秒かかっていた）。ほかの回は割れそうな人だけ
HF_CAP = 10 ** 20         # 借入なしの健全度（2^256−1）は state に入れない
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 6
PROBE_CHUNK, PROBE_GAS = 5, 40_000_000      # まとめ読み 1 回の数と、そのガス上限
FRESH_DEBT_USD, FRESH_FOR_SEC, FRESH_RETRY_SEC = 500.0, 1800, 6      # 割れて 30 分以内の大きめの人は、失敗しても 6 秒後にまた試す（値下がりの最中は数秒で変わる）
SIZES = ((1, 1), (1, 2), (1, 4), (1, 10), (1, 30))   # 返済額：借入の全部（超えた分はプールが切り詰める）から 30 分の 1 まで
MIN_DEBT_USD = 5.0        # これ未満の借入は塵として試算しない
STEP_BUDGET_SEC = 22
# 12-19 23:00：試算の持ち時間は「読み終わってから」数える。前は回の始めから 22 秒で、読み（ログ＋借り手 431 人）に 35〜57 秒かかるので、
# 試算の前に必ず時間切れ（budget_cut）になっていた：307 回で機会 0・dust_skipped 3・no_opportunity 114（残りの約 190 回は試算に届かず）
CAND_BUDGET_SEC = 14
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 1800
GAS_FALLBACK = 2_300_000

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
S_LIQUIDATE = sel("liquidate(uint8,address,address,address,uint256," + HOP + ",uint256)")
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
S_NEP = sel("NotEnoughProfit(uint256,uint256)")
S_DECIMALS = sel("decimals()")
S_BALANCE = sel("balanceOf(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_PAIR = sel("getPair(address,address)")
# 契約のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("BadSource()").hex(): ("sim_revert_protocol", "BadSource"),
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
        time.sleep(0.2)          # 中継の接続切れは 1 回だけ新しい接続でやり直す（fb_liq_moonwell_base と同じ）
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(to, data, frm=None, override=None, gas=None, at=None):
    """at：ブロックの時刻をこの秒に進めて読む。"""
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    if gas:
        tx["gas"] = hex(gas)
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + ([override or {}, {"time": hex(int(at))}] if at else [override] if override else []))[2:])


def multicall(calls, at=None):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        out += _multicall_part([(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]], at)
    return out


def _multicall_part(part, at=None):
    """ガス上限つきのまとめ読み。out of gas なら半分に割ってやり直す（1 件でも足りなければ失敗として返す）。"""
    try:
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), gas=MC_GAS, at=at)
    except RpcError as e:
        if "out of gas" not in str(e).lower() and "gas" not in str(e.data).lower():
            raise
        if len(part) == 1:
            return [(False, b"")]
        mid = len(part) // 2
        return _multicall_part(part[:mid], at) + _multicall_part(part[mid:], at)
    return list(decode(["(bool,bytes)[]"], ret)[0])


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
    if "invalid block range" in m or "beyond current head" in m:
        return "rpc_lag"          # 提供元の先頭がこちらの見た先頭より手前（幅を狭めても直らない。次の回に読む）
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
        if d[:10] == "0x08c379a0":       # 12-23 paper-judge：Error(string) の中身を残す（番号だけでは、なぜ取り消されたか後から分からない）
            try:
                return "sim_revert_protocol", "Error:" + decode(["string"], bytes.fromhex(d[10:]))[0][:60]
            except Exception:  # noqa: BLE001
                pass
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def dry_override():
    """未デプロイの契約を仮のアドレスに置く state override（owner・pool・morpho・vault・lender は slot 0〜4）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(POOL),
                                                      slot(2): word(MORPHO), slot(3): word(VAULT), slot(4): word(LENDER)}}}



def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）。12-18 P69（オーナー指示「P69 を直す」）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。
    試算の利益は超えない。前は半分だけで、通っても半分がガス代より少なければガス後マイナスになりえた。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))

def liq_data(src, coll, debt, user, amount, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut), ...]（担保の資産 → 借入の資産）。"""
    return S_LIQUIDATE + encode(["uint8", "address", "address", "address", "uint256", HOP, "uint256"],
                                [src, coll, debt, user, amount, [tuple(h) for h in route], min_profit])


def value_usd(amount, decimals, price, unit, base_usd):
    """オラクル価格（unit で割ると基準通貨）でドルにする。"""
    return amount / 10 ** decimals * price / unit * base_usd


def net_usd(profit_usd, gas, gas_price_wei, native_usd):
    """(ガス代のドル, 純益)。"""
    cost = gas * gas_price_wei / 1e18 * native_usd + L1_FEE_USD
    return cost, profit_usd - cost


def pick_pair(positions, prices, unit, base_usd):
    """借り手の建玉から（担保の資産, 借入の資産, 借入の量）を選ぶ。担保はステーブル、借入はステーブルか WETH・WBTC だけ。どちらもドルで最大のもの。
    positions：[{"asset", "dec", "coll", "debt"}]"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), unit, base_usd)  # noqa: E731
    debts = [p for p in positions if p["asset"].lower() in OUTS and p["debt"] > 0 and prices.get(p["asset"], 0) > 0]
    colls = [p for p in positions if p["asset"].lower() in COLLS and p["coll"] > 0 and prices.get(p["asset"], 0) > 0]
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

def pool_queries(a, b):
    out = []
    ab = encode(["address", "address"], [a, b])
    for fac in V3_FACTORIES:
        for f in V3_FEES:
            out.append((fac, S_V3POOL + ab + encode(["uint24"], [f]), 0))
    for fac in V2_FACTORIES:
        out.append((fac, S_PAIR + ab, 3))
    return out


def direct_pools(a, b):
    """a と b の直のプール [(pool, kind)]。a の残高が多い順（深いプールから試す）。"""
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
    if len(out) > 1:
        bal = multicall([(b, S_BALANCE + addr_word(p)) for p, _ in out])
        depth = [word_int(r) if ok and len(r) >= 32 else 0 for ok, r in bal]
        out = [pk for _, pk in sorted(zip(depth, out), key=lambda x: -x[0])]
    return out


def find_routes(coll, debt):
    """預かり証 → am3CRV → amWETH・amWBTC → Aave v2 から引き出す →（要れば）プールで借入の資産に替える。同じ資産なら「そのまま返す」（空の道）も比べる。"""
    coll, debt = coll.lower(), debt.lower()
    routes = [[]] if coll == debt else []
    for tok, kind, am in LEGS:
        base = [[A3, COLLS[coll], AM3CRV], [TRI, kind, am], [POOL, 60, tok]]
        routes += [base] if tok == debt else [base + [[p, k, debt]] for p, k in direct_pools(tok, debt)[:2]]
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
    unit = word_int(res[0][1]) if res[0][0] and len(res[0][1]) >= 32 else 10 ** 18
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
    state.update({"reserves": reserves, "oracle": oracle, "unit": unit, "market_t": now})


def read_prices(state):
    assets = list(state["reserves"])
    extra = [x.lower() for x in (WNATIVE,) + STABLES if x.lower() not in state["reserves"]]
    res = multicall([(state["oracle"], S_PRICE + addr_word(a)) for a in assets + extra])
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


# 12-20 オーナー指示「全ての bot が同じブロックに届くように」：本番の単位は新しいブロックごとに動く（runner の fast）。
# さかのぼり（古い借り手を増やす）は急がないので BACK_EVERY_SEC に 1 回だけにし、毎ブロックの回を短くする（前は毎回 4 秒前後）
BACK_EVERY_SEC = 30


def back_due(state):
    now = time.time()
    if now - state.get("back_t", 0) < BACK_EVERY_SEC:
        return False
    state["back_t"] = now
    return True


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
        state["back_max"] = BACK_MAX
    if state.get("back_max") != BACK_MAX:      # 上限を広げたら、動いている単位の記憶の下限も下げて続きから読む
        state["back_floor"] = min(state["back_floor"], max(0, tip - BACK_MAX))
        state["back_max"] = BACK_MAX
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    fresh = []
    t_scan = time.time()

    def shrink(e, where):
        k = rpc_kind(e)
        if k == "rpc_lag":
            res["log_lag_hits"] = res.get("log_lag_hits", 0) + 1
            return
        fail(res, k, where + ":" + str(e)[:120])
        if k == "rpc_range" or "invalid_params" in str(e).lower():     # 提供元は幅が大きいと invalid_params とも返す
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
    # 古い側は新しい側と別の幅で読む（12-19 18:20：最初の 12 回で新しい側の幅が 500 まで縮み、同じ幅のさかのぼりが 1 回 1,500 ブロックになった）。
    # 中継は提供元を回すので、幅で断られたら失敗に数えず同じ回の中でもう一度試す。続けて BACK_HALVE_AFTER 回だめなら半分に。
    bchunk = max(BACK_MIN_CHUNK, min(BACK_CHUNK, state.get("back_chunk", BACK_CHUNK)))
    for _ in range(BACK_CHUNKS if back_due(state) else 0):
        if time.time() - t_scan > SCAN_BUDGET_SEC:
            res["back_cut"] = 1      # さかのぼりで回を長引かせない（清算できる借り手の読みと試算が先）
            break
        if len(known) - len(state.get("hf", {})) > UNREAD_MAX:
            res["back_wait"] = 1
            break
        to = state["back"] - 1
        frm = max(state["back_floor"], to - bchunk + 1)
        if to < frm:
            break
        try:
            b, _liqs = parse_logs(get_logs(frm, to))
        except Exception as e:  # noqa: BLE001
            if rpc_kind(e) == "rpc_range" or "invalid_params" in str(e).lower():
                res["back_refused"] = res.get("back_refused", 0) + 1
                state["back_fails"] = state.get("back_fails", 0) + 1
                if state["back_fails"] >= BACK_HALVE_AFTER:
                    bchunk = max(BACK_MIN_CHUNK, bchunk // 2)
                    state["back_chunk"], state["back_fails"] = bchunk, 0
                continue
            shrink(e, "logs_back")
            break
        state["back_fails"] = 0
        for k, v in b.items():
            known.setdefault(k, v)
        if b:               # 古い範囲で「空」しか返らなくなったら気づけるように、最後に借り手が見えたブロックを残す
            state["back_seen"] = frm
        state["back"] = frm
    if len(known) > MAX_BORROWERS:
        state["borrowers"] = dict(sorted(known.items(), key=lambda kv: -kv[1])[:MAX_BORROWERS])
    return fresh


def unhealthy(state):
    """getUserAccountData で healthFactor < 1 の借り手 [(addr, 借入の合計（基準通貨）, hf)]（借入が大きい順）。"""
    bs = list(state.get("borrowers", {}))
    hfm = state.setdefault("hf", {})            # 借り手 → [借入の合計, 健全度]（最後に読んだ値）
    now = time.time()
    skip = state.get("skip", {})
    # 12-19 23:05：毎回読むのは「健全度 1.1 以下で、借入が塵でない」借り手だけ。前は塵（MIN_DEBT_USD 未満）も毎回読み、
    # near 190 人＋残り 90 人のまとめ読みに 39.79 秒かかっていた（成績表 sec_parts.accounts）。塵は残りの順番読みに回す
    bu = state.get("base_usd") or 0.0
    min_debt = int(state.get("unit", 0) * MIN_DEBT_USD * 0.5 / bu) if bu > 0 else 1
    near = [b for b in bs if b in hfm and hfm[b][0] >= max(1, min_debt) and hfm[b][1] <= NEAR_HF and skip.get(b, 0) <= now]
    near_set = set(near)
    rest = [b for b in bs if b not in near_set and skip.get(b, 0) <= now]
    cur = state.get("rest_cur", 0)
    if cur >= len(rest):
        cur = 0
    due = now - state.get("rest_t", 0) >= REST_EVERY_SEC or len(hfm) < len(bs) // 2      # 始めたばかりで読めていない間は毎回
    fresh = [b for b in rest if b not in hfm][:REST_PER_RUN] if due else []      # まだ読んでいない人が先
    room = REST_PER_RUN - len(fresh)
    part = rest[cur:cur + room] if due else []
    n_near = len(near)
    if not due:
        near = [b for b in near if hfm[b][1] <= VERY_NEAR_HF]
    if due:
        state["rest_t"] = now
    state["rest_cur"] = cur + len(part)
    read = list(dict.fromkeys(near + fresh + part))
    res = multicall([(POOL, S_ACCOUNT + addr_word(b)) for b in read])
    for b, (ok, ret) in zip(read, res):
        if ok and len(ret) >= 192:
            hfm[b] = [word_int(ret, 1), min(word_int(ret, 5), HF_CAP)]
    if len(bs) > PRUNE_OVER:      # 人が増えたら、返し終わった人を外す（また借りれば新しい側のログで戻る）
        for b in [b for b, v in hfm.items() if v[0] == 0 and b not in SEEDS]:
            hfm.pop(b)
            state["borrowers"].pop(b, None)
        bs = [b for b in bs if b in state["borrowers"]]
    if len(hfm) > len(bs):
        keep = set(bs)
        for b in [b for b in hfm if b not in keep]:
            hfm.pop(b)
    state["read_stats"] = {"near": n_near, "read_near": len(near), "rest": len(part), "known": len(hfm), "rest_cur": state["rest_cur"],
                           "near_dust": sum(1 for b in bs if b in hfm and 0 < hfm[b][0] < min_debt and hfm[b][1] <= NEAR_HF)}
    unit = state.get("unit") or 1
    state["read_stats"]["debt_total_base"] = round(sum(hfm[b][0] for b in bs if b in hfm) / unit, 4)      # 基準通貨（v2 の Polygon は ETH）
    state["read_stats"]["debt_total_usd"] = round(state["read_stats"]["debt_total_base"] * bu, 2)
    out = [(b, hfm[b][0], hfm[b][1]) for b in bs if b in hfm and hfm[b][0] > 0 and 0 < hfm[b][1] < 10 ** 18]
    return sorted(out, key=lambda x: -x[1])


def forecast(state, now):
    """割れそうな人の「割れる時刻」。いまと 3 日先の健全度を読み、間を直線で結ぶ（利息は少しずつなので、ほぼ直線）。値段が動けばずれる。"""
    if now - state.get("due_t", 0) < DUE_EVERY_SEC:
        return
    state["due_t"] = now
    bu, unit = state.get("base_usd") or 0.0, state.get("unit") or 1
    hfm = state.get("hf", {})
    who = sorted((v[1], b) for b, v in hfm.items() if 10 ** 18 <= v[1] <= NEAR_HF and v[0] > 0 and (bu <= 0 or v[0] / unit * bu >= MIN_DEBT_USD))[:DUE_MAX * 5]
    calls = [(POOL, S_ACCOUNT + addr_word(b)) for _, b in who]
    t = int(now)
    first, last = multicall(calls, at=t), multicall(calls, at=t + DUE_AHEAD_SEC)
    rows = []
    for (_, b), (ok0, r0), (ok1, r1) in zip(who, first, last):
        if not (ok0 and ok1 and len(r0) >= 192 and len(r1) >= 192):
            continue
        h0, h1 = word_int(r0, 5), word_int(r1, 5)
        if h0 >= 10 ** 18 > h1:
            rows.append({"user": b, "due_at": t + int(DUE_AHEAD_SEC * (h0 - 10 ** 18) / (h0 - h1)), "hf": round(h0 / 1e18, 7), "debt_usd": round(word_int(r0, 1) / unit * bu, 2)})
    state["due"] = sorted(rows, key=lambda x: x["due_at"])[:DUE_MAX]


def positions_of(state, user):
    rs = state["reserves"]
    calls, idx = [], []
    for a, r in rs.items():
        for k in ("a", "v", "s"):
            if r[k] != ZERO:
                calls.append((r[k], S_BALANCE + addr_word(user)))
                idx.append((a, k))
    calls.append((POOL, S_USERCONF + addr_word(user)))
    res = multicall(calls)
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


def probe(user, pair, trials, reverts, when=None):
    """[(貸し手, 道, 額)] をまとめて試す → {番号: 利益}。契約の owner の欄だけ、読み取りの中で Multicall3 に見せる（チェーンの上は何も変わらない）。"""
    ov = dry_override()
    ov[DRY_ADDR]["stateDiff"]["0x" + "0" * 64] = "0x" + MULTICALL3[2:].lower().rjust(64, "0")
    calls = [(DRY_ADDR, liq_data(src, pair["coll"], pair["debt"], user, amount, route, NO_PROFIT)) for src, route, amount in trials]
    got = {}

    def ask(lo, hi):
        try:
            ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls[lo:hi]]), override=ov, gas=PROBE_GAS, at=when)
        except RpcError as e:
            if "gas" not in str(e).lower():
                raise
            if hi - lo == 1:
                return [(lo, b"")]        # 1 つでも重すぎる試算
            mid = (lo + hi) // 2
            return ask(lo, mid) + ask(mid, hi)
        return [(lo + i, bytes(d)) for i, (_, d) in enumerate(decode(["(bool,bytes)[]"], ret)[0])]
    for at in range(0, len(calls), PROBE_CHUNK):
        for i, d in ask(at, min(at + PROBE_CHUNK, len(calls))):
            if d[:4] == S_NEP and len(d) >= 36 and word_int(d[4:]) > 0:
                got[i] = word_int(d[4:])
            else:
                reverts.append(classify_revert(RpcError({"message": "execution reverted", "data": "0x" + d.hex()})))
    return got


def simulate(state, user, pair, now, deadline, reverts, at=None):
    """本番と同じ取引を eth_call。→ 最良の {src, route, amount, profit, data}（全部取り消しなら None）"""
    routes = routes_for(state, pair["coll"], pair["debt"], now)
    amounts = [a for a in dict.fromkeys(pair["amount"] * n // d for n, d in SIZES) if a > 0]
    trials = [(SRCS[0], r, a) for r in routes for a in amounts]
    got = probe(user, pair, trials, reverts, at)
    # 手数料の無い貸し手：良かった 2 つと、いちばん小さい額（Aave v3 で通らないとき用）だけ試す
    good = [trials[i] for i in sorted(got, key=lambda i: -got[i])[:2]] or [(SRCS[0], routes[0], a) for a in amounts[-2:]]
    more = [(src, r, a) for src in SRCS[1:] for _, r, a in good]
    ranked = [(got[i], trials[i]) for i in got]
    if time.time() < deadline:
        g2 = probe(user, pair, more, reverts, at)
        ranked += [(g2[i], more[i]) for i in g2]
    ranked.sort(key=lambda x: -x[0])
    for _, (src, route, amount) in ranked[:3]:
        data = liq_data(src, pair["coll"], pair["debt"], user, amount, route)
        try:                                  # 本番と同じ呼び方で確かめる
            profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=dry_override(), gas=SIM_GAS, at=at))[0]
        except Exception as e:  # noqa: BLE001
            reverts.append(classify_revert(e))
            continue
        return {"src": src, "route": route, "amount": amount, "profit": profit, "data": data}
    return None


def fail_wait(state, user, debt_usd, now):
    """試算が通らなかった人を次に見るまでの秒数。割れたばかりの大きめの人だけ短い（1 時間出てこなければ、割れた時刻は数え直す）。"""
    if debt_usd < FRESH_DEBT_USD:
        return SKIP_FAIL_SEC
    m = state.setdefault("since", {})
    for k in [k for k, v in m.items() if now - v[1] > 2 * SKIP_FAIL_SEC]:
        m.pop(k)
    v = m.setdefault(user, [now, now])
    v[1] = now
    return FRESH_RETRY_SEC if now - v[0] < FRESH_FOR_SEC else SKIP_FAIL_SEC


def fast_intents(state, res, t0):
    """前の回（遅い回）が置いた候補を、回の頭で同じ取引の eth_call で確かめ直して依頼を出す。→ 1 本でも出したら True（その回はそこで終える）。
    ガスの数は置いたときの見積もり、ガスの値段・オラクルの価格は今の値。"""
    pend = [p for p in state.pop("pending", []) if t0 - p.get("t", 0) <= PENDING_MAX_SEC]
    if not pend:
        return False
    res["fast_path"] = len(pend)
    prices = read_prices(state)
    base_usd, native_usd = base_and_native(prices, state["unit"])
    gas_price = int(rpc("eth_gasPrice", []), 16)
    held, cands, override = {}, [], dry_override()
    eps = state.setdefault("episodes", {})
    for p in pend[:PENDING_MAX]:
        why = None
        route = [tuple(h) for h in p["route"]]
        c = {"user": p["user"], "coll": p["coll"], "debt": p["debt"], "result": "fast_recheck", "found_block": p.get("block")}
        cands.append(c)
        if base_usd <= 0 or native_usd <= 0:
            why = "price"
        else:
            try:
                profit = decode(["uint256"], call(DRY_ADDR, liq_data(p["src"], p["coll"], p["debt"], p["user"], p["amount"], route),
                                                  frm=DRY_OWNER, override=override, gas=SIM_GAS))[0]
            except Exception as e:  # noqa: BLE001
                why = "recheck:" + classify_revert(e)[1]
            else:
                p_usd = value_usd(profit, p["debt_dec"], prices.get(p["debt"], 0), state["unit"], base_usd)
                cost, net = net_usd(p_usd, p["gas"], gas_price, native_usd)
                c.update({"profit_usd": round(p_usd, 6), "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
                if net <= 0:
                    why = "negative"
                elif time.time() - t0 > FRESH_SEC:
                    why = "slow_run"          # 確かめ直しが遅れた（中継が重い）。古い依頼は出さない
                else:
                    res.setdefault("intents", []).append({
                        "chain": CHAIN, "why": f"{p['user'][:10]} 純益 {net:.4f} ドル",
                        "data": "0x" + liq_data(p["src"], p["coll"], p["debt"], p["user"], p["amount"], route,
                                                min_profit_floor(profit, p_usd, cost)).hex()})
                    c["intent"] = 1
                    if p["user"] in eps:
                        eps[p["user"]]["sent"] = int(t0)
        if why:
            c["intent_held"] = why
            held[why] = held.get(why, 0) + 1
    if held:
        res["intent_held"] = held
    if not res.get("intents"):
        res["fast_candidates"] = cands[:PENDING_MAX]
        return False
    res.update({"candidates": cands[:PENDING_MAX], "native_usd": round(native_usd, 4), "gas_price_gwei": round(gas_price / 1e9, 4),
                "sec": round(time.time() - t0, 2)})
    return True


def gas_of(data, at=None):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}
    if at:                    # まだ割れていないので、見積もりは必ず取り消しになる
        return GAS_FALLBACK, "fallback"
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
    if fast_intents(state, res, t0):
        return              # 依頼を出した回は読みに行かない（回を数秒で終えて、依頼が新しいうちに送る係に見せる）
    known_before = set(state.get("borrowers", {}))
    fresh = scan(state, head, res)
    race = judge_races(state, fresh, known_before, res)
    t_read = time.time()
    bad = unhealthy(state)
    res["sec_parts"] = {"scan": round(t_read - t0, 2), "accounts": round(time.time() - t_read, 2)}
    eps = state.setdefault("episodes", {})
    if state.get("base_usd"):
        try:
            forecast(state, t0)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "forecast:" + str(e)[:120])
    bad_set = {b for b, _, _ in bad}
    # 割れる見込みの 2 分前からは、次のブロックの時刻に進めて試す（いまの時刻では必ず「健全」で断られる）
    hfm = state.get("hf", {})
    soon = {d["user"]: d for d in state.get("due", []) if d["user"] not in bad_set and -PRE_SEC <= t0 - d["due_at"] <= PRE_SEC and hfm.get(d["user"], [0])[0] > 0}
    bad = [(b, hfm[b][0], hfm[b][1]) for b in soon] + bad
    bad_set |= set(soon)
    next_ts = int(rpc("eth_getBlockByNumber", [hex(head), False])["timestamp"], 16) + BLOCK_STEP if soon else None
    for b in [b for b in eps if b not in bad_set]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    prices, base_usd, native_usd, gas_price = {}, 0.0, 0.0, 0
    if bad or not state.get("base_usd"):
        prices = read_prices(state)
        base_usd, native_usd = base_and_native(prices, state["unit"])
        if base_usd > 0:
            state["base_usd"] = base_usd       # 次の回の「塵でない借り手」の線引きに使う
        gas_price = int(rpc("eth_gasPrice", []), 16)
    cands, revert_detail, positive_now = [], {}, 0
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in bad_set}
    state["skip"] = skip
    todo = [x for x in bad if x[0] not in skip][:MAX_CANDIDATES]
    deadline = max(deadline, time.time() + CAND_BUDGET_SEC)      # 読みが長引いた回も、試算には必ず時間を残す
    for user, _debt_base, hf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        if base_usd <= 0 or native_usd <= 0:
            fail(res, "price_unreliable", "基準通貨かネイティブの価格が取れない")
            continue
        try:
            pair = pick_pair(positions_of(state, user), prices, state["unit"], base_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        if pair is None or pair["amount"] <= 0:
            fail(res, "no_route")             # 担保が WBTC・WETH でない、または借入が USDC.e・USDT・DAI でない
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        # 12-23 paper-judge：受け取れるのは担保まで。担保が 0.02 ドル以下の不良債権（借入 0.5〜1 ドル）を機会に数え、必ず赤字の試算をしていた
        if min(pair["debt_usd"], pair["coll_usd"]) < MIN_DEBT_USD:
            fail(res, "dust_skipped")
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            best = simulate(state, user, pair, t0, deadline, reverts, next_ts if user in soon else None)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        c = {"user": user, "hf": round(hf / 1e18, 5), "coll": pair["coll"], "debt": pair["debt"],
             "debt_usd": pair["debt_usd"], "coll_usd": pair["coll_usd"], "block": head, **({"pre_open": 1} if user in soon else {})}
        if best is None and user in soon:          # まだ割れない。次の回にまた試す
            res["opportunities"] -= 1
            c["result"] = "not_yet"
            cands.append(c)
            continue
        if best is None:
            kinds = [k for k, _ in reverts] or ["sim_revert_protocol"]
            top = max(set(kinds), key=kinds.count)
            fail(res, top)
            c["result"] = top
            cands.append(c)
            skip[user] = t0 + fail_wait(state, user, pair["debt_usd"], t0)
            continue
        gas, gas_src = gas_of(best["data"], user in soon)
        p_usd = value_usd(best["profit"], pair["debt_dec"], prices.get(pair["debt"], 0), state["unit"], base_usd)
        cost, net = net_usd(p_usd, gas, gas_price, native_usd)
        c.update({"result": "sim_ok", "src": best["src"], "hops": len(best["route"]), "profit_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[user] = t0 + fail_wait(state, user, pair["debt_usd"], t0)
            continue
        positive_now += 1
        # 本番の依頼。送り先は送る係（live の固定のプログラム）がデプロイした契約に決まる。
        # minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方（それ未満なら契約が取り消す。12-18 P69）
        # 同じ借り手・同じ機会の依頼は、状況が変わるまで出し直さない（重複はリバートのガス代になる）。
        # 出すのは：新しい機会のとき／前に出してから INTENT_REPEAT_SEC たってもまだプラスのとき
        ep = eps.get(user)
        due = ep is None or t0 - ep.get("sent", 0) >= INTENT_REPEAT_SEC
        if due and time.time() - t0 > FRESH_SEC:
            # 遅い回の依頼は送る係に届く前に古くなる → 次の回の頭で確かめ直して出す（fast_intents）
            pend = state.setdefault("pending", [])
            if len(pend) < PENDING_MAX:
                pend.append({"t": int(time.time()), "user": user, "coll": pair["coll"], "debt": pair["debt"], "debt_dec": pair["debt_dec"],
                             "amount": best["amount"], "src": best["src"], "route": [list(h) for h in best["route"]],
                             "gas": gas, "block": head})
            hk = res.setdefault("intent_held", {})
            hk["next_run"] = hk.get("next_run", 0) + 1
            c["intent_held"] = "next_run"
            if ep is not None:
                ep["sent"] = int(t0)
        elif due:
            deadline = min(deadline, t0 + FRESH_END_SEC)     # 依頼を出した回は早く終える
            res.setdefault("intents", []).append({
                "chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル",
                "data": "0x" + liq_data(best["src"], pair["coll"], pair["debt"], user, best["amount"], best["route"],
                                        min_profit_floor(best["profit"], p_usd, cost)).hex()})
            if ep is not None:
                ep["sent"] = int(t0)
        if user not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "t": int(t0), "sent": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    # 12-23 05:00：失敗した試算は次の回（2 秒後）に消え、理由を後から読めなかった → 直近 8 件を残す
    state["misses"] = (state.get("misses") or [])[-8:] + [{**c, "reverts": dict(revert_detail)} for c in cands if c.get("result") not in ("sim_ok", "not_yet") or c.get("net_usd", 0) <= 0]
    state["misses"] = state["misses"][-8:]
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    found = {h[0].lower() for c in state.get("routes", {}).values() for r in c["r"] for h in r}
    res.update({
        "head": head, "reserves": len(state["reserves"]), "base_unit": str(state["unit"]),
        "borrowers": len(state.get("borrowers", {})), "unhealthy_accounts": len(bad), "skipped_accounts": len(bad) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"), "back_seen": state.get("back_seen"),
                 "chunk": state.get("chunk", LOG_CHUNK), "back_chunk": state.get("back_chunk", BACK_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS), "interest_due": state.get("due", [])[:12], "due_n": len(state.get("due", [])),
        "read": state.get("read_stats"),
        "evidence_pools_found": [p for p in EVIDENCE_POOLS if p in found],
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": revert_detail, "misses": state["misses"],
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


# AaveLoopLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100a6575f3560e01c8063bcead63e1161006e578063bcead63e14610137578063c5f40d4d1461014a578063d8fbc8331461016b578063f04f27071461017e578063fa461e3314610191578063fbfa77cf146101a4575f80fd5b806316f0115b146100aa5780631b11d0ff146100da57806331f57072146100fd5780637a4e4ecf146101125780638da5cb5b14610125575b5f80fd5b6001546100bd906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100ed6100e836600461173d565b6101b7565b60405190151581526020016100d1565b61011061010b3660046117b4565b6102b5565b005b6101106101203660046117fc565b610352565b5f546100bd906001600160a01b031681565b6004546100bd906001600160a01b031681565b61015d610158366004611834565b610397565b6040519081526020016100d1565b6002546100bd906001600160a01b031681565b61011061018c366004611a67565b6108aa565b61011061019f366004611b69565b6109c5565b6003546100bd906001600160a01b031681565b6004545f906001600160a01b0316331415806101dc57506001600160a01b0384163014155b806101ea5750600554600114155b1561020857604051630d84beff60e31b815260040160405180910390fd5b5f610252876102178882611bcc565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a4592505050565b9050876001600160a01b0316816001600160a01b03161461028657604051630d84beff60e31b815260040160405180910390fd5b6004546102a79089906001600160a01b03166102a2898b611bcc565b610da6565b506001979650505050505050565b6002546001600160a01b0316331415806102d25750600554600114155b156102f057604051630d84beff60e31b815260040160405180910390fd5b5f610331848585858080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a4592505050565b60025490915061034c9082906001600160a01b031686610da6565b50505050565b5f546001600160a01b0316331461037c576040516330cd747160e01b815260040160405180910390fd5b5f546103939083906001600160a01b031683610f79565b5050565b5f80546001600160a01b031633146103c2576040516330cd747160e01b815260040160405180910390fd5b600554156103e357604051633ef3337560e01b815260040160405180910390fd5b60048311156104055760405163c4c321d160e01b815260040160405180910390fd5b8215610459576001600160a01b0387168484610422600182611be5565b81811061043157610431611bf8565b90506060020160400160208101906104499190611c0c565b6001600160a01b03161415610470565b866001600160a01b0316886001600160a01b031614155b1561048e5760405163c4c321d160e01b815260040160405180910390fd5b60016005556040516370a0823160e01b81523060048201525f906001600160a01b038916906370a0823190602401602060405180830381865afa1580156104d7573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104fb9190611c2e565b90505f8989898888604051602001610517959493929190611c45565b60405160208183030381529060405290508a60ff165f036105c1576002546001600160a01b031661055b57604051637bbdd1c960e01b815260040160405180910390fd5b60025460405163701195a160e11b81526001600160a01b039091169063e0232b429061058f908c908b908690600401611d2e565b5f604051808303815f87803b1580156105a6575f80fd5b505af11580156105b8573d5f803e3d5ffd5b50505050610777565b8a60ff166001036106f3576003546001600160a01b03166105f557604051637bbdd1c960e01b815260040160405180910390fd5b6040805160018082528183019092525f916020808301908036833750506040805160018082528183019092529293505f929150602080830190803683370190505090508a825f8151811061064b5761064b611bf8565b60200260200101906001600160a01b031690816001600160a01b03168152505088815f8151811061067e5761067e611bf8565b6020908102919091010152600354604051632e1c224f60e11b81526001600160a01b0390911690635c38449e906106bf903090869086908990600401611d5d565b5f604051808303815f87803b1580156106d6575f80fd5b505af11580156106e8573d5f803e3d5ffd5b505050505050610777565b8a60ff1660020361075e576004546001600160a01b031661072757604051637bbdd1c960e01b815260040160405180910390fd5b600480546040516310ac2ddf60e21b81526001600160a01b03909116916342b0b77c9161058f9130918e918d9188915f9101611e02565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038b16906370a0823190602401602060405180830381865afa1580156107bb573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107df9190611c2e565b90508281116107ee575f6107f8565b6107f88382611be5565b93508484101561082a5760405163c7cdcdad60e01b815260048101859052602481018690526044015b60405180910390fd5b5f600555801561084b575f5461084b908b906001600160a01b031683610f79565b604080516001600160a01b038d811682528c81166020830152918101869052908a16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a250505098975050505050505050565b6003546001600160a01b0316331415806108c75750600554600114155b806108d457508351600114155b156108f257604051630d84beff60e31b815260040160405180910390fd5b5f825f8151811061090557610905611bf8565b6020026020010151845f8151811061091f5761091f611bf8565b60200260200101516109319190611bcc565b90505f610958855f8151811061094957610949611bf8565b60200260200101518385610a45565b9050855f8151811061096c5761096c611bf8565b60200260200101516001600160a01b0316816001600160a01b0316146109a557604051630d84beff60e31b815260040160405180910390fd5b6003546109bd9082906001600160a01b031684610f79565b505050505050565b6006546001600160a01b0316331415806109e857506006546001600160a01b0316155b806109f65750600554600114155b15610a1457604051630d84beff60e31b815260040160405180910390fd5b5f808513610a225783610a24565b845b600754909150610a3e906001600160a01b03163383610f79565b5050505050565b5f805f606084806020019051810190610a5e9190611e4a565b6001549297509295509350909150610a819085906001600160a01b031689610da6565b5f808251118015610ab357506028825f81518110610aa157610aa1611bf8565b60200260200101516020015160ff1610155b8015610ae05750602a825f81518110610ace57610ace611bf8565b60200260200101516020015160ff1611155b90505f81610aee5784610ba3565b825f81518110610b0057610b00611bf8565b60200260200101515f01516001600160a01b031663c66106576028855f81518110610b2d57610b2d611bf8565b602002602001015160200151610b439190611f59565b6040516001600160e01b031960e084901b16815260ff9091166004820152602401602060405180830381865afa158015610b7f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ba39190611f72565b60015460405162a718a960e01b81526001600160a01b03888116600483015289811660248301528781166044830152606482018d9052851515608483015292935091169062a718a99060a4015f604051808303815f87803b158015610c06575f80fd5b505af1158015610c18573d5f803e3d5ffd5b5050600154610c3492508891506001600160a01b03165f610da6565b825115610d04576040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610c7f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ca39190611c2e565b90505f5b8451811015610d0157610cd4858281518110610cc557610cc5611bf8565b6020026020010151848461103e565b9150848181518110610ce857610ce8611bf8565b6020908102919091010151604001519250600101610ca7565b50505b6040516370a0823160e01b81523060048201525f906001600160a01b038816906370a0823190602401602060405180830381865afa158015610d48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d6c9190611c2e565b905088811015610d995760405163ba0e3cc360e01b815260048101829052602481018a9052604401610821565b5050505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610dff91611f8d565b5f604051808303815f865af19150503d805f8114610e38576040519150601f19603f3d011682016040523d82523d5f602084013e610e3d565b606091505b5091509150811580610e6b5750805115801590610e6b575080806020019051810190610e699190611fa8565b155b15610e8957604051631fa04fcd60e11b815260040160405180910390fd5b825f03610e97575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610eee9190611f8d565b5f604051808303815f865af19150503d805f8114610f27576040519150601f19603f3d011682016040523d82523d5f602084013e610f2c565b606091505b509092509050811580610f5b5750805115801590610f5b575080806020019051810190610f599190611fa8565b155b15610a3e57604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610fd49190611f8d565b5f604051808303815f865af19150503d805f811461100d576040519150601f19603f3d011682016040523d82523d5f602084013e611012565b606091505b5091509150811580610f5b5750805115801590610f5b575080806020019051810190610f599190611fa8565b5f8115806110615750826001600160a01b031684604001516001600160a01b0316145b1561107f5760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156110c7573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110eb9190611c2e565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03611227578551600680546001600160a01b039283166001600160a01b0319918216811790925560078054938916939091169290921790915563128acb08308387816111725773fffd8963efd1fc6a506488495d951d5263988d25611179565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af11580156111e0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112049190611fc7565b5050600680546001600160a01b0319908116909155600780549091169055611643565b856020015160ff166003036113b7575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015611277573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061129b9190612004565b50915091505f80846112c057826001600160701b0316846001600160701b03166112d5565b836001600160701b0316836001600160701b03165b90925090505f6112e7896103e5612050565b9050806112f6846103e8612050565b6113009190611bcc565b61130a8383612050565b6113149190612067565b97506113248a8c5f01518b610f79565b5f808761133257895f611335565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015611395575f80fd5b505af11580156113a7573d5f803e3d5ffd5b5050505050505050505050611643565b6028866020015160ff16101580156113d75750602a866020015160ff1611155b156114a5576113e46116c3565b8481602889602001516113f79190611f59565b60ff166003811061140a5761140a611bf8565b6020020152865161141d90879087610da6565b86516040516315b74c9d60e11b81526001600160a01b0390911690632b6e993a906114509084905f908190600401612086565b6020604051808303815f875af115801561146c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906114909190611c2e565b5061149f86885f01515f610da6565b50611643565b856020015160ff16603314806114c25750856020015160ff166034145b1561156d576114d585875f015186610da6565b855f01516001600160a01b0316635b41b9085f603289602001516114f99190611f59565b6040516001600160e01b031960e085901b168152600481019290925260ff166024820152604481018790525f60648201526084015f604051808303815f87803b158015611544575f80fd5b505af1158015611556573d5f803e3d5ffd5b5050505061156885875f01515f610da6565b611643565b856020015160ff16603c0361162a5760015486516001600160a01b039081169116146115ac5760405163c4c321d160e01b815260040160405180910390fd5b6001546040878101519051631a4ca37b60e21b81526001600160a01b0391821660048201525f1960248201523060448201529116906369328dec906064016020604051808303815f875af1158015611606573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061149f9190611c2e565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa15801561168b573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906116af9190611c2e565b6116b99190611be5565b9695505050505050565b60405180606001604052806003906020820280368337509192915050565b6001600160a01b03811681146116f5575f80fd5b50565b5f8083601f840112611708575f80fd5b50813567ffffffffffffffff81111561171f575f80fd5b602083019150836020828501011115611736575f80fd5b9250929050565b5f805f805f8060a08789031215611752575f80fd5b863561175d816116e1565b95506020870135945060408701359350606087013561177b816116e1565b9250608087013567ffffffffffffffff811115611796575f80fd5b6117a289828a016116f8565b979a9699509497509295939492505050565b5f805f604084860312156117c6575f80fd5b83359250602084013567ffffffffffffffff8111156117e3575f80fd5b6117ef868287016116f8565b9497909650939450505050565b5f806040838503121561180d575f80fd5b8235611818816116e1565b946020939093013593505050565b60ff811681146116f5575f80fd5b5f805f805f805f8060e0898b03121561184b575f80fd5b883561185681611826565b97506020890135611866816116e1565b96506040890135611876816116e1565b95506060890135611886816116e1565b94506080890135935060a089013567ffffffffffffffff808211156118a9575f80fd5b818b0191508b601f8301126118bc575f80fd5b8135818111156118ca575f80fd5b8c60206060830285010111156118de575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff81118282101715611935576119356118fe565b60405290565b604051601f8201601f1916810167ffffffffffffffff81118282101715611964576119646118fe565b604052919050565b5f67ffffffffffffffff821115611985576119856118fe565b5060051b60200190565b5f82601f83011261199e575f80fd5b813560206119b36119ae8361196c565b61193b565b8083825260208201915060208460051b8701019350868411156119d4575f80fd5b602086015b848110156119f057803583529183019183016119d9565b509695505050505050565b5f82601f830112611a0a575f80fd5b813567ffffffffffffffff811115611a2457611a246118fe565b611a37601f8201601f191660200161193b565b818152846020838601011115611a4b575f80fd5b816020850160208301375f918101602001919091529392505050565b5f805f8060808587031215611a7a575f80fd5b843567ffffffffffffffff80821115611a91575f80fd5b818701915087601f830112611aa4575f80fd5b81356020611ab46119ae8361196c565b82815260059290921b8401810191818101908b841115611ad2575f80fd5b948201945b83861015611af9578535611aea816116e1565b82529482019490820190611ad7565b98505088013592505080821115611b0e575f80fd5b611b1a8883890161198f565b94506040870135915080821115611b2f575f80fd5b611b3b8883890161198f565b93506060870135915080821115611b50575f80fd5b50611b5d878288016119fb565b91505092959194509250565b5f805f8060608587031215611b7c575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611ba0575f80fd5b611bac878288016116f8565b95989497509550505050565b634e487b7160e01b5f52601160045260245ffd5b80820180821115611bdf57611bdf611bb8565b92915050565b81810381811115611bdf57611bdf611bb8565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611c1c575f80fd5b8135611c27816116e1565b9392505050565b5f60208284031215611c3e575f80fd5b5051919050565b5f6080820160018060a01b03808916845260208189166020860152604082891660408701526060608060608801528488865260a0880190508995505f5b89811015611cd0578635611c95816116e1565b8616825286850135611ca681611826565b60ff168286015286840135611cba816116e1565b8616828501529582019590820190600101611c82565b509c9b505050505050505050505050565b5f5b83811015611cfb578181015183820152602001611ce3565b50505f910152565b5f8151808452611d1a816020860160208601611ce1565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f611d546060830184611d03565b95945050505050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b81811015611daa578551851683529483019491830191600101611d8c565b505085810360408701528751808252908201935091508087015f5b83811015611de157815185529382019390820190600101611dc5565b505050508281036060840152611df78185611d03565b979650505050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611e3490830185611d03565b905061ffff831660808301529695505050505050565b5f805f8060808587031215611e5d575f80fd5b8451611e68816116e1565b80945050602080860151611e7b816116e1565b80945050604080870151611e8e816116e1565b8094505060608088015167ffffffffffffffff811115611eac575f80fd5b8801601f81018a13611ebc575f80fd5b8051611eca6119ae8261196c565b81815260609091028201850190858101908c831115611ee7575f80fd5b928601925b82841015611f485784848e031215611f02575f80fd5b611f0a611912565b8451611f15816116e1565b815284880151611f2481611826565b8189015284870151611f35816116e1565b8188015282529284019290860190611eec565b999c989b5096995050505050505050565b60ff8281168282160390811115611bdf57611bdf611bb8565b5f60208284031215611f82575f80fd5b8151611c27816116e1565b5f8251611f9e818460208701611ce1565b9190910192915050565b5f60208284031215611fb8575f80fd5b81518015158114611c27575f80fd5b5f8060408385031215611fd8575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611fff575f80fd5b919050565b5f805f60608486031215612016575f80fd5b61201f84611fe9565b925061202d60208501611fe9565b9150604084015163ffffffff81168114612045575f80fd5b809150509250925092565b8082028115828204841417611bdf57611bdf611bb8565b5f8261208157634e487b7160e01b5f52601260045260245ffd5b500490565b60a0810181855f5b60038110156120ad57815183526020928301929091019060010161208e565b505050836060830152821515608083015294935050505056fea26469706673582212204e35f5dafad6782fc5c2024c1f64a45e292161cba935c1796ed44a4749acc4ec64736f6c63430008180033"

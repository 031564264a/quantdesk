"""fb_liq_euler_hyperevm_f9bb：HyperEVM の Euler v2（借入 vault 0xf9bb65e1…be18 = eUSDC-4 ほか、清算が実際に起きている vault）の清算を、
本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：Fable（2026-12-18、定期の bot 作り）。実資金なし・送信なし・鍵なし。
まねた相手（受領書はサーバーが中継の research レーンで読んだ。wiki status/rpc_answers/fb-20261218-1550-euler-hyperevm.json）：
  清算人の契約 0x57685c9d77cb356fdb3c1c26e89301d8545ac393（送り主 0xe40f7de154c04c774b207289b5fed1c3a77984b6、関数 0x88118e0f）。
  証拠の取引 0x4d482ef52967a16648d62b920d711fa9b152a51a561e40934b54403ad9c594a4（ブロック 54159430、成功、ガス 1,015,053・0.083943 HYPE）：
  プール 0x6c9a33e3b592c0d65b3ba59355d5be0d38259285 から USDC（0xb88339cb7199b77e23db6e890353e22632ba630f）1,884.195100 を先に受け取り →
  Euler の借入 vault 0xf9bb65e113418292d1a3555515fbd64637a0be18 に 1,877.134149 を返して清算 → 担保 vault 0x23bf20b4d6e280eaca58826a541c9ee5401bd357 の
  持分 27.416789 を引き出し（資産 0x5748ae796ae46a4f1348a1693de4b50560485562）→ プール 0xd727866efc12da4b80ab3c3f9aef90eb80026364 で WHYPE 28.270747 に替え →
  0x6c9a33e3 に WHYPE を払って閉じる。**清算人の契約に USDC 7.060951 が残る**（ガス 0.083943 HYPE を引く前）。
  台帳（status/event_ledger.json）ではこの vault の清算は 13 日で 31 件、清算者は 1 者（markets.json の euler_hyperevm_0xf9bb65）。
  相手のガスの単価は 82.7 gwei（0.083943 HYPE ÷ 1,015,053）で、ふだんの 0.1 gwei よりずっと高い＝優先料の競り。こちらのガス代もこの単価を下限に数える。
  相手は「プールから先に受け取って後で払う」形。こちらは同じ清算を、Morpho（HyperEVM、fb_liq_hyperlend_hyperevm の相手が同じ USDC を借りた貸し手）の
  フラッシュローンで借りて行う（契約は fb_liq_euler_arb_0a1e と同じ EulerFlashLiquidator）。
  Euler の手順は公式の清算 bot と同じ：EVC の ControllerStatus で借り手を集め、vault.accountLiquidity で健全さを見て、
  vault.checkLiquidation(清算者, 借り手, 担保 vault) → (maxRepay, maxYield)、vault.liquidate(借り手, 担保 vault, repay, minYield)。
やること（1 回 = 60 秒ごと）：
  1. ログを読む：EVC の ControllerStatus（借り手と、その借入 vault）と、vault の Liquidate（他人の清算）。
     清算が 1 回でも起きた vault（＝稼いでいる相手がいる市場。最初は上の vault だけ）の借り手だけを見る。
  2. accountLiquidity(借り手, true) で「担保の値打ち < 借金の値打ち」の借り手を見つけ、担保 vault ごとに checkLiquidation。
  3. 相手が使ったプール 2 つの factory()・token0()・token1()・fee() を読み、工場の getPool が同じプールを返すときだけ、その工場をルート探しに使う。
  4. EulerFlashLiquidator（契約のソースは単位の live フォルダの Contract.sol。未デプロイ）の実行後バイトコードを state override で
     仮のアドレスに置き、flashLiquidate(...) を eth_call する ＝ 借りる（Morpho）→ 清算 → 引き受けた借金を返す → 担保 vault の持分を引き出す →
     プール直で借りた通貨に替える → 返す → 利益が無ければ取り消す、の全部を 1 回で試算（ガス上限 SIM_GAS 付き）。
  5. 利益は借りた通貨（USDC・WHYPE）そのものの増分で数える。オラクルの評価額では数えない
     （vault の値打ちの数字は「清算できるか」の判定にだけ使う）。ドルにするのはガス代と比べるためだけ。
  6. ガス後プラスなら sim_positive_step に数え（同じ借り手の同じ機会は 1 回だけ）、本番の依頼（intents）を出す。
  7. 他人の清算（Liquidate）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して試算するだけ。
12-24 追加：上の 1 は「清算が起きた vault」だけを見るので、いま借金が残っている vault を見落としていた。この EVC の工場の一覧（60 個）で 1 を超える
  借金があるのは 4 つだけ（eUSDC-3 0xc200aab6…・eUSD₮0-2 0x28fca261…・eWHYPE-2・ekHYPE-3、計 約 17.2 万ドル）で、どれも見ていなかった。
  利用率が 100% になって借入の年率が 240%（1 日 約 0.66%）なので、値動きが無くても利息で健全度が下がり続ける。
  工場の一覧から借金のある vault を見つけ、その Borrow のログをさかのぼって借り手を集め、割れるまでの日数（nearest）を出す。
  この 4 つの vault の清算は、直近 約 9 日（53916031〜54686030）で 0 件＝取り手はまだ確かめられていない（notes/fb/2026-12-24-0245-euler-hyperevm-unseen-vaults.md）。
読むのは確定したログといまの状態だけ。自己完結（他の bot を import しない）。試算の作りは fb_liq_euler_arb_0a1e の写し。
"""
import json
import math
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_euler_hyperevm_f9bb"
CHAIN = "hyperevm"
RELAY = "http://127.0.0.1:8545/paper/hyperevm"

# ---------- 市場の設定（アドレスは起動のたびにオンチェーンで確かめる：vault の EVC()・asset()、プールの factory()） ----------
EVC = "0xceaa7cdcd7ddbee8601127a9abb17a974d613db4"        # Euler の EVC（HyperEVM）。liq_paper_euler の表と同じアドレス。vault の EVC() と比べる
VAULT = "0xf9bb65e113418292d1a3555515fbd64637a0be18"      # 相手が清算した借入 vault（eUSDC-4。asset() = USDC は RPC の答えで確認）
EARNER = "0x57685c9d77cb356fdb3c1c26e89301d8545ac393"
EARNER_SENDER = "0xe40f7de154c04c774b207289b5fed1c3a77984b6"
EVIDENCE_TX = "0x4d482ef52967a16648d62b920d711fa9b152a51a561e40934b54403ad9c594a4"
EVIDENCE_COLL_VAULT = "0x23bf20b4d6e280eaca58826a541c9ee5401bd357"   # 相手の例の担保 vault（資産 0x5748ae79…5562、名前は未確認）
SEED_USERS = ()                                           # 相手が清算した借り手は受領書の要約に無い（ログで集める）
MORPHO = "0x68e37de8d93d3496ae143f2e900490f6280c57cd"     # Morpho Blue（HyperEVM）。flashLoan は手数料なし。fb_liq_hyperlend_hyperevm と同じ貸し手
CURVE_POOLS = ()                                          # Curve 型のプールは確かめていないので置かない
# 相手が換金に使ったプール（担保 → WHYPE、WHYPE → USDC）。工場・手数料をここから読む（load_venues）
EVIDENCE_POOLS = ("0xd727866efc12da4b80ab3c3f9aef90eb80026364", "0x6c9a33e3b592c0d65b3ba59355d5be0d38259285")
WETH = "0x5555555555555555555555555555555555555555"       # WHYPE（ネイティブを包んだ通貨。変数の名前は写し元のまま）
STABLES = ("0xb88339cb7199b77e23db6e890353e22632ba630f",)  # USDC（vault eUSDC-4 の asset()。1 ドルとして数える）
USDT0 = "0xb8ce59fc3717ada4c02eadf9682a9e934f625ebb"      # eUSD₮0-2 の asset()。1 ドルとして数えるが、送る係の「換金できるお金」に無いので依頼は出さない
MIDS = (WETH, STABLES[0])
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ()                                         # 起動時に相手のプールの factory() から引く（VENUE）
V3_FEES = (100, 500, 3000, 10000)                         # これに相手のプールの fee() を足す
V2_FACTORIES = ()
MAX_FACTORIES = 4
VENUE = {"factories": [], "fees": []}                     # load_venues が確かめた工場と手数料（この処理の中だけで覚える）
PRICE_KEY = "coingecko:hyperliquid"
PRICE_URL = "https://coins.llama.fi/prices/current/" + PRICE_KEY
PRICE_TTL = 300
L1_FEE_USD = 0.0             # HyperEVM は L1 に載せる分が無い
GAS_FLOOR_WEI = 83 * 10 ** 9  # 相手の証拠の取引が払った単価 82.7 gwei（優先料の競り）。12-23 からは低い方の GAS_MIN_WEI で数える
# 12-23 監査 c：83 gwei で数えると 1 回 約 6〜7 ドルになり、それより小さい利益は全部「赤字」と判定する。本番に出てからの他人の清算 5 件のうち 4 件は 0.29〜2.27 gwei
# （約 0.02〜0.2 ドル）で入っていた。送る係が払うのは「基本料金 × 2 ＋ 目安のチップ」（いま 約 0.25 gwei）なので、それより高い 3 gwei を下限にする
GAS_MIN_WEI = 3 * 10 ** 9
SIM_GAS = 3_000_000          # 試算 1 回のガス上限（付けないと中継に「重すぎる」と断られる。相手の清算は 102 万）
LOG_CHUNK = 1000             # 1 回の eth_getLogs の幅（断られたら半分にする）
BACK_MAX = 1_300_000         # さかのぼる上限（1 秒 1 ブロックとして約 15 日。台帳の 13 日 31 件を覆う）

DRY_ADDR = "0x00000000000000000000000000000000000fbe01"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

INFO_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
MIN_CHUNK = 125
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで
FWD_CHUNKS = 3            # 中継の hyperevm は公開ノード 1 本。読む回数を抑える
BACK_CHUNKS = 2
FWD_START = 2000
MAX_ACCOUNTS = 3000
MC_CHUNK = 150
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_COLLS = 6             # 借り手 1 人につき見る担保 vault の数
MAX_ROUTES = 6
SIZES = ((1, 1), (1, 2))  # 引き受ける借金：maxRepay の全部・半分
MIN_DEBT_USD = 0.5        # これ未満は塵として試算しない
STEP_BUDGET_SEC = 40
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 1800
# 12-24：割引は利息と値動きで分ごとに増えるので、大きい借り手は 30 分も休まずに毎回試す（借金の値打ちは vault の窓口の値で、ほぼドル）
RETRY_DEBT_USD = 100
RETRY_RATIO = 0.9            # 健全度がこれより低い人は焦げ付き（割引の上限 15% でも取れない）とみて、今までどおり 30 分休む
# ---------- 借金のある vault を工場の一覧から見つける（12-24） ----------
FACTORY = "0xcf5552580fd364cdbbfcb5ae345f75674c59273a"    # この EVC の vault の工場（eUSDC-4 の beacon。getProxyListLength() = 60）
VAULTS_TTL = 1800            # 一覧・借金・利率を読み直す間隔
MIN_VAULT_DEBT_USD = 100
MAX_FACTORY_VAULTS = 1000
DEEP_FLOOR = 22_000_000      # さかのぼる底（eUSDC-3・eUSD₮0-2 は 20,507,261 で未作成、22,785,845 で作成済み・借金ほぼ 0）
DEEP_CHUNK, DEEP_MIN, DEEP_CHUNKS = 5000, 500, 6
DEEP_REST_SEC = 600          # 断られたら休む（古いログの断りをエラーに数えない）
SEED_BORROWERS = {}          # 依頼 earner-20261224-0300-hl-euler-borrow1・2 の答えで見つかった借り手（借り手 → vault）
GAS_FALLBACK = 1_500_000

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_CONTROLLER = "0x" + kec(b"ControllerStatus(address,address,bool)").hex()
T_LIQUIDATE = "0x" + kec(b"Liquidate(address,address,address,uint256,uint256)").hex()
T_BORROW = "0x" + kec(b"Borrow(address,uint256)").hex()
HOP = "(address,uint8,address)[]"
S_LIQUIDATE = sel("flashLiquidate(address,address,address,uint256," + HOP + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_EVC = sel("EVC()")
S_ASSET = sel("asset()")
S_DECIMALS = sel("decimals()")
S_BALANCE = sel("balanceOf(address)")
S_LIQUIDITY = sel("accountLiquidity(address,bool)")
S_CHECK = sel("checkLiquidation(address,address,address)")
S_COLLS = sel("getCollaterals(address)")
S_LISTLEN, S_LIST = sel("getProxyListLength()"), sel("getProxyListSlice(uint256,uint256)")
S_BORROWS, S_RATE = sel("totalBorrows()"), sel("interestRate()")
S_COINS = sel("coins(uint256)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_PAIR = sel("getPair(address,address)")
S_FACTORY, S_TOKEN0, S_TOKEN1, S_FEE = sel("factory()"), sel("token0()"), sel("token1()"), sel("fee()")
E_STRING = "0x08c379a0"       # Error(string)：プロトコルの require の文
# 契約のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("NoYield()").hex(): ("sim_revert_protocol", "NoYield"),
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
        # 中継の接続切れ（Connection reset）は 1 回だけ新しい接続でやり直す（fb_liq_moonwell_base 12-18 05:00 と同じ）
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


def revert_name(d):
    """リバートのデータ（0x…）→ 細かい名前。プロトコルの require の文はそのまま（先頭 60 字）。"""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]][1]
    if d[:10] == E_STRING:
        try:
            return "req:" + decode(["string"], bytes.fromhex(d[10:]))[0][:60]
        except Exception:  # noqa: BLE001
            return "req:?"
    return d[:10] if len(d) >= 10 else "revert_no_data"


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_protocol", revert_name(d)
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def dry_override():
    """未デプロイの契約を仮のアドレスに置く state override（owner・morpho・evc は slot 0〜2）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(MORPHO), slot(2): word(EVC)}}}


def liq_data(debt_vault, coll_vault, violator, repay, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut), ...]（担保の資産 → 借入の資産）。"""
    return S_LIQUIDATE + encode(["address", "address", "address", "uint256", HOP, "uint256"],
                                [debt_vault, coll_vault, violator, repay, [tuple(h) for h in route], min_profit])


def token_usd(token, eth_usd):
    """借りる通貨 1 個のドル（ガス代と比べるためだけ）。USDC は 1、WHYPE は HYPE の価格。それ以外は数えない（0）。"""
    t = token.lower()
    if t in STABLES or t == USDT0:
        return 1.0
    if t == WETH:
        return float(eth_usd)
    return 0.0


def net_usd(profit, decimals, px, gas, gas_price_wei, eth_usd):
    """(利益のドル, ガス代のドル, 純益)。利益は借りた通貨の量（契約の戻り値）。"""
    p = profit / 10 ** decimals * px
    cost = gas * gas_price_wei / 1e18 * eth_usd + L1_FEE_USD
    return p, cost, p - cost


def min_profit_for(profit, cost_usd, px, decimals):
    """本番の minProfit（借りた通貨の量）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    gas_units = int(cost_usd * 1.5 / px * 10 ** decimals) if px > 0 else 0
    return max(1, min(profit, max(profit // 2, gas_units)))


def eth_price(state, now):
    """HYPE（ネイティブ）のドル価格（ガス代と見比べる用。5 分おきに読み直す）。読めなければ前の値、無ければ 0。"""
    c = state.get("eth_px") or {}
    if c.get("v") and now - c.get("t", 0) < PRICE_TTL:
        return c["v"]
    try:
        v = float(SESSION.get(PRICE_URL, timeout=10).json()["coins"][PRICE_KEY]["price"])
        if 0.5 < v < 100000:
            state["eth_px"] = {"v": v, "t": now}
            return v
    except Exception:  # noqa: BLE001
        pass
    return float(c.get("v") or 0.0)


# ---------- プール探し ----------

def pool_queries(a, b):
    out = []
    ab = encode(["address", "address"], [a, b])
    for fac in tuple(V3_FACTORIES) + tuple(VENUE["factories"]):
        for f in tuple(V3_FEES) + tuple(VENUE["fees"]):
            out.append((fac, S_V3POOL + ab + encode(["uint24"], [f]), 0))
    for fac in V2_FACTORIES:
        out.append((fac, S_PAIR + ab, 3))
    return out


def load_venues(state, now):
    """相手が換金に使ったプールから工場（取引所）と手数料を読む。工場の getPool(token0, token1, fee) が同じプールを返すときだけ信じる
    （＝ Uniswap v3 と同じ形の取引所。違う形のプールは使わない）。6 時間おきに読み直す。→ 読めたプールの一覧"""
    v = state.get("venues")
    if v and now - v.get("t", 0) < INFO_TTL:
        VENUE["factories"], VENUE["fees"] = list(v["factories"]), list(v["fees"])
        return v["pools"]
    calls = []
    for p in EVIDENCE_POOLS:
        calls += [(p, S_FACTORY), (p, S_TOKEN0), (p, S_TOKEN1), (p, S_FEE)]
    res = multicall(calls) if calls else []
    rows = []
    for i, p in enumerate(EVIDENCE_POOLS):
        quad = res[4 * i:4 * i + 4]
        if not all(ok and len(r) >= 32 for ok, r in quad):
            continue
        fac, t0, t1, fee = word_addr(quad[0][1][:32]), word_addr(quad[1][1][:32]), word_addr(quad[2][1][:32]), word_int(quad[3][1])
        if ZERO in (fac, t0, t1) or t0 == t1 or not 0 < fee < 1_000_000:
            continue
        rows.append((p.lower(), fac, t0, t1, fee))
    facs, fees, pools = [], [], []
    if rows:
        chk = multicall([(fac, S_V3POOL + encode(["address", "address", "uint24"], [t0, t1, fee])) for _, fac, t0, t1, fee in rows])
        for (p, fac, _t0, _t1, fee), (ok, ret) in zip(rows, chk):
            if not (ok and len(ret) >= 32 and word_addr(ret[:32]) == p):
                continue
            pools.append(p)
            if fac not in facs:
                facs.append(fac)
            if fee not in V3_FEES and fee not in fees:
                fees.append(fee)
    facs, fees = facs[:MAX_FACTORIES], fees[:4]
    VENUE["factories"], VENUE["fees"] = facs, fees
    if pools:                 # 何も読めなかったときは覚えない（次の回に読み直す）
        state["venues"] = {"t": now, "factories": facs, "fees": fees, "pools": pools}
    return pools


def curve_coins(state, now):
    """相手が使った Curve のプールの通貨（6 時間おきに読み直す）。→ {pool: [coin, ...]}"""
    c = state.get("curve")
    if c and now - c["t"] < INFO_TTL:
        return c["coins"]
    coins = {}
    if CURVE_POOLS:
        res = multicall([(p, S_COINS + encode(["uint256"], [i])) for p in CURVE_POOLS for i in range(4)])
        for n, p in enumerate(CURVE_POOLS):
            got = [word_addr(r[:32]) for ok, r in res[4 * n:4 * n + 4] if ok and len(r) >= 32]
            coins[p.lower()] = [g for g in got if g != ZERO]
    state["curve"] = {"t": now, "coins": coins}
    return coins


def direct_pools(a, b, curve=None):
    """a と b の直のプール [(pool, kind)]。相手が使った Curve のプールが先、あとは b の残高が多い順（深いプールから試す）。"""
    qs = pool_queries(a, b)
    res = multicall([(f, d) for f, d, _ in qs]) if qs else []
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
    first = [(p, 5) for p, cs in (curve or {}).items() if a.lower() in cs and b.lower() in cs]
    return first + out


def find_routes(coll, debt, curve=None):
    """担保の資産 → 借入の資産のルート候補。直のプール、そのあと中継の通貨 経由の 2 段。同じ資産なら空のルート 1 つ。"""
    if coll.lower() == debt.lower():
        return [[]]
    routes = [[[p, k, debt]] for p, k in direct_pools(coll, debt, curve)][:4]
    for mid in (m.lower() for m in MIDS):
        if mid in (coll.lower(), debt.lower()):
            continue
        first = direct_pools(coll, mid, curve)
        second = direct_pools(mid, debt, curve) if first else []
        if first and second:
            routes.append([[first[0][0], first[0][1], mid], [second[0][0], second[0][1], debt]])
    return routes[:MAX_ROUTES]


def routes_for(state, coll, debt, now):
    key = coll.lower() + "|" + debt.lower()
    c = state.setdefault("routes", {}).get(key)
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    load_venues(state, now)
    r = find_routes(coll, debt, curve_coins(state, now))
    if not r:
        return r              # ルートが無いときは覚えない（工場が読めた次の回に探し直す）
    state["routes"][key] = {"t": now, "r": r}
    return r


# ---------- vault・借り手 ----------

def vault_info(state, vaults, now):
    """vault → {ok（この EVC の vault か）, asset, dec}。6 時間おきに読み直す。読めない vault は ok=False。"""
    info = state.setdefault("vaults", {})
    todo = [v for v in dict.fromkeys(x.lower() for x in vaults) if v not in info or now - info[v]["t"] > INFO_TTL]
    if not todo:
        return info
    res = multicall([c for v in todo for c in ((v, S_EVC), (v, S_ASSET))])
    got, assets = {}, []      # 12-27：桁まで読めてから info に入れる（前は桁の読み取りで通信が切れると、桁 0 のまま 6 時間使い、利益を 100 万倍に数え得た）
    for i, v in enumerate(todo):
        (ok1, r1), (ok2, r2) = res[2 * i], res[2 * i + 1]
        good = ok1 and ok2 and len(r1) >= 32 and len(r2) >= 32 and word_addr(r1[:32]) == EVC.lower() and word_addr(r2[:32]) != ZERO
        got[v] = {"ok": bool(good), "asset": word_addr(r2[:32]) if good else ZERO, "dec": 0, "t": now}
        if good:
            assets.append(v)
    if assets:
        dec = multicall([(got[v]["asset"], S_DECIMALS) for v in assets])
        for v, (ok, r) in zip(assets, dec):
            if ok and len(r) >= 32 and word_int(r) <= 36:
                got[v]["dec"] = word_int(r)
            else:
                got[v]["ok"] = False
    info.update(got)
    return info


def get_logs(frm, to):
    """EVC の ControllerStatus と、vault の Liquidate を 1 回で読む（アドレスは絞らず、読んだあとで選ぶ）。"""
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_CONTROLLER, T_LIQUIDATE]]}], 30) or []


def parse_logs(logs):
    """→ (口座の動き [(account, controller, enabled, block)], 清算 [{block, tx, vault, liquidator, user, coll, repay, yield}])"""
    moves, liqs = [], []
    for lg in logs:
        t = lg.get("topics") or [""]
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        blk = int(lg["blockNumber"], 16)
        emitter = (lg.get("address") or "").lower()
        if t[0] == T_CONTROLLER and len(t) >= 3 and len(d) >= 32 and emitter == EVC.lower():
            moves.append(("0x" + t[1][-40:].lower(), "0x" + t[2][-40:].lower(), word_int(d) != 0, blk))
        elif t[0] == T_LIQUIDATE and len(t) >= 3 and len(d) >= 96:
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "vault": emitter, "liquidator": "0x" + t[1][-40:].lower(),
                         "user": "0x" + t[2][-40:].lower(), "coll": word_addr(d[:32]), "repay": word_int(d, 1), "yield": word_int(d, 2)})
    return moves, liqs


def absorb(state, moves, liqs, now, newer):
    """ログを状態に入れる。Liquidate は「この EVC の vault」が出したものだけ残す。→ 残した清算の一覧"""
    accounts = state.setdefault("accounts", {})
    for acct, ctrl, on, blk in moves:
        cur = accounts.get(acct)
        if cur and cur[1] > blk and not newer:
            continue                    # さかのぼりで見つけた古い動きで、新しい状態を上書きしない
        if on:
            accounts[acct] = [ctrl, blk]
        elif cur and cur[0] == ctrl:
            accounts.pop(acct)
    kept = []
    if liqs:
        info = vault_info(state, [lq["vault"] for lq in liqs], now)
        active = state.setdefault("active", {})
        for lq in liqs:
            if not info.get(lq["vault"], {}).get("ok"):
                continue
            active[lq["vault"]] = active.get(lq["vault"], 0) + 1
            accounts.setdefault(lq["user"], [lq["vault"], lq["block"]])
            kept.append(lq)
    return kept


def scan(state, head, res, now):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手と、清算の起きた vault を増やす）。→ 新しい側の清算の一覧"""
    accounts = state.setdefault("accounts", {})
    state.setdefault("active", {}).setdefault(VAULT.lower(), 0)
    for u in SEED_USERS:
        accounts.setdefault(u.lower(), [VAULT.lower(), 0])
    tip = max(0, head - LOG_LAG)
    if "fwd" not in state:
        state["fwd"] = max(0, tip - FWD_START)
        state["back"] = state["fwd"]
        state["back_floor"] = max(0, tip - BACK_MAX)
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
            moves, liqs = parse_logs(get_logs(frm, to))
            fresh += absorb(state, moves, liqs, now, True)
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_fwd")
            break
        state["fwd"] = to + 1
    for _ in range(BACK_CHUNKS):
        to = state["back"] - 1
        frm = max(state["back_floor"], to - chunk + 1)
        if to < frm:
            break
        try:
            moves, liqs = parse_logs(get_logs(frm, to))
            absorb(state, sorted(moves, key=lambda m: -m[3]), liqs, now, False)
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_back")
            break
        state["back"] = frm
    if len(accounts) > MAX_ACCOUNTS:
        state["accounts"] = dict(sorted(accounts.items(), key=lambda kv: -kv[1][1])[:MAX_ACCOUNTS])
    return fresh


def debt_vaults(state, res, now):
    """工場の一覧から、いま借金のある vault を見つけて見張りに足す（30 分おき）。→ {vault: {debt_usd, rate（1 秒あたり）}}"""
    c = state.get("debt_vaults") or {"t": 0, "v": {}}
    if now - c["t"] >= VAULTS_TTL:
        try:
            (ok, r), = multicall([(FACTORY, S_LISTLEN)])
            n = min(word_int(r), MAX_FACTORY_VAULTS) if ok and len(r) >= 32 else 0
            vs = []
            for i in range(0, n, 200):
                (ok, r), = multicall([(FACTORY, S_LIST + encode(["uint256", "uint256"], [i, min(n, i + 200)]))])
                vs += [v.lower() for v in decode(["address[]"], r)[0]] if ok else []
            quad = multicall([(v, s) for v in vs for s in (S_BORROWS, S_RATE, S_ASSET, S_DECIMALS)]) if vs else []
            px = eth_price(state, now)
            found = {}
            for i, v in enumerate(vs):
                q = quad[4 * i:4 * i + 4]
                if not all(ok and len(r) >= 32 for ok, r in q):
                    continue
                usd = word_int(q[0][1]) / 10 ** word_int(q[3][1]) * token_usd(word_addr(q[2][1][:32]), px)
                if usd >= MIN_VAULT_DEBT_USD:
                    found[v] = {"debt_usd": round(usd, 2), "rate": word_int(q[1][1]) / 1e27}
            if vs:
                c = {"t": now, "v": found}
            else:
                c = {"t": now - VAULTS_TTL + 300, "v": c["v"]}      # 読めなかった：前の一覧のまま 5 分後にもう一度
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "debt_vaults:" + str(e)[:120])
            c = {"t": now - VAULTS_TTL + 300, "v": c["v"]}
        state["debt_vaults"] = c
    active = state.setdefault("active", {})
    for v in c["v"]:
        active.setdefault(v, 0)
    return c["v"]


def deep_scan(state, head, vaults, res, now):
    """借金のある vault の Borrow を、いまから作られた頃まで少しずつさかのぼり、借り手を集める。新しい vault が増えたら、その分だけ最初から読む。"""
    accounts = state.setdefault("accounts", {})
    for a, v in SEED_BORROWERS.items():         # 後から足した種も、動いている単位に毎回届く
        accounts.setdefault(a.lower(), [v.lower(), 0])
    d = state.setdefault("deep", {"seen": [], "jobs": [], "chunk": DEEP_CHUNK, "rest": 0, "refused": 0, "borrows": 0})
    new = sorted(v for v in vaults if v not in d["seen"])
    if new:
        d["seen"] += new
        d["jobs"].append({"v": new, "to": max(0, head - LOG_LAG)})
    if now < d["rest"]:
        return
    for _ in range(DEEP_CHUNKS):
        if not d["jobs"]:
            return
        job = d["jobs"][0]
        frm = max(DEEP_FLOOR, job["to"] - d["chunk"] + 1)
        try:
            logs = rpc("eth_getLogs", [{"address": job["v"], "fromBlock": hex(frm), "toBlock": hex(job["to"]), "topics": [T_BORROW]}], 30) or []
        except Exception as e:  # noqa: BLE001
            d["refused"] += 1
            k = rpc_kind(e)
            res["fail_kind"]["deep_refused"] = res["fail_kind"].get("deep_refused", 0) + 1
            res.setdefault("error_detail", []).append("deep:" + str(e)[:120])
            if k == "rpc_range" and d["chunk"] > DEEP_MIN:
                d["chunk"] = max(DEEP_MIN, d["chunk"] // 2)
            else:
                d["rest"] = now + DEEP_REST_SEC
            return
        for lg in logs:
            t = lg.get("topics") or []
            if len(t) >= 2 and (lg.get("address") or "").lower() in job["v"]:
                d["borrows"] += 1
                a, blk = "0x" + t[1][-40:].lower(), int(lg["blockNumber"], 16)
                if a not in accounts or accounts[a][1] < blk:
                    accounts[a] = [lg["address"].lower(), blk]
        job["to"] = frm - 1
        if job["to"] < DEEP_FLOOR:
            d["jobs"].pop(0)


def nearest(state, vaults):
    """割れていない借り手を、利息だけで割れるまでの日数が近い順に（担保に付く利息は数えない＝早めに出る側）。"""
    out = []
    for a, v, liab, ratio in state.get("near", []):
        rate = (vaults.get(v) or {}).get("rate") or 0
        out.append({"user": a, "vault": v[:10], "ratio": round(ratio, 4), "debt_usd": round(liab / 1e18, 2),
                    "days": round(math.log(ratio) / rate / 86400, 2) if rate > 0 else None})
    return sorted(out, key=lambda x: x["days"] if x["days"] is not None else 1e9)


def unhealthy(state, vaults=None):
    """清算の起きた vault の借り手のうち、担保の値打ち < 借金の値打ち のもの [(account, vault, 借金の値打ち, 担保 ÷ 借金)]（借金が大きい順）。"""
    active = state.get("active", {})
    rows = [(a, v[0]) for a, v in state.get("accounts", {}).items() if v[0] in active]
    out, near = [], []
    res = multicall([(v, S_LIQUIDITY + encode(["address", "bool"], [a, True])) for a, v in rows]) if rows else []
    for (a, v), (ok, ret) in zip(rows, res):
        if ok and len(ret) >= 64:
            coll, liab = word_int(ret, 0), word_int(ret, 1)
            if liab > 0 and coll < liab:
                out.append((a, v, liab, coll / liab))
            elif liab > 10 ** 18:
                near.append((a, v, liab, coll / liab))
    def days(x):      # 12-27：割れるまでの日数が近い 12 人を残す（前は健全度だけで絞り、利率の高い 13 人目が落ちていた）。利率が分からない人は後ろ
        rate = ((vaults or {}).get(x[1]) or {}).get("rate") or 0
        return (math.log(x[3]) / rate if rate > 0 else 1e18, x[3])
    state["near"] = sorted(near, key=days)[:12]
    state["debt_seen_usd"] = round(sum(x[2] for x in near + out) / 1e18, 2)
    return sorted(out, key=lambda x: -x[2]), len(rows)


def pick_collateral(state, account, vault, now):
    """借り手の担保 vault のうち、いちばん多く清算できるもの。→ {coll_vault, repay, yield, debt, coll, dec} か None（理由つき）。"""
    colls = [c.lower() for c in decode(["address[]"], call(EVC, S_COLLS + addr_word(account)))[0]][:MAX_COLLS]
    if not colls:
        return None, "no_collateral"
    res = multicall([(vault, S_CHECK + encode(["address", "address", "address"], [DRY_ADDR, account, c])) for c in colls])
    best, why = None, "not_liquidatable"
    for c, (ok, ret) in zip(colls, res):
        if not ok:
            why = revert_name("0x" + ret.hex())
            continue
        if len(ret) >= 64 and word_int(ret, 0) > 0 and word_int(ret, 1) > 0 and (best is None or word_int(ret, 0) > best[1]):
            best = (c, word_int(ret, 0), word_int(ret, 1))
    if best is None:
        return None, why
    info = vault_info(state, [vault, best[0]], now)
    dv, cv = info.get(vault, {}), info.get(best[0], {})
    if not dv.get("ok") or not cv.get("ok"):
        return None, "vault_unreadable"
    return {"coll_vault": best[0], "repay": best[1], "yield": best[2], "debt": dv["asset"], "coll": cv["asset"], "dec": dv["dec"]}, ""


def simulate(state, account, vault, pick, now, deadline, reverts):
    """本番と同じ取引を eth_call。→ 最良の {route, repay, profit, data}（全部リバートなら None）"""
    routes = routes_for(state, pick["coll"], pick["debt"], now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    best = None
    override = dry_override()
    for route in routes:
        for num, den in SIZES:
            if time.time() > deadline:
                return best
            repay = pick["repay"] * num // den
            if repay <= 0:
                continue
            data = liq_data(vault, pick["coll_vault"], account, repay, route)
            try:
                profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override, gas=SIM_GAS))[0]
            except Exception as e:  # noqa: BLE001
                reverts.append(classify_revert(e))
                continue
            if best is None or profit > best["profit"]:
                best = {"route": route, "repay": repay, "profit": profit, "data": data}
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
    """他人の清算と見比べる：先にガス後プラスの試算ができていた → won_race、借り手は知っていたが試算できていなかった → lost_race、
    借り手を知らなかった → unknown。"""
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


def shape_verdict(state, now):
    """まねた相手の vault が、この EVC の vault として読めるか（読めなければ前提が外れている）。"""
    v = vault_info(state, [VAULT], now).get(VAULT.lower(), {})
    if not v.get("ok"):
        return "vault が読めない（EVC() か asset() が合わない）"
    return "ok：借入の資産 " + v["asset"]


def _step(state, res):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    head = int(rpc("eth_blockNumber", []), 16)
    # HyperEVM は固定しない：公式ノードは番号を指定しても今の状態で答えるので、中継が 3 ブロック（約 3 秒）より前の読みを回さない
    verdict = shape_verdict(state, t0)
    res["shape_verdict"] = verdict
    if not verdict.startswith("ok"):
        fail(res, "market_config_bad", verdict)
        res["errors"] += 1
        return
    known_before = {a for a, v in state.get("accounts", {}).items() if v[0] in state.get("active", {})}
    fresh = scan(state, head, res, t0)
    race = judge_races(state, fresh, known_before, res)
    vaults = debt_vaults(state, res, t0)
    deep_scan(state, head, vaults, res, t0)
    bad, watched = unhealthy(state, vaults)
    eps = state.setdefault("episodes", {})
    bad_set = {b[0] for b in bad}
    for b in [b for b in eps if b not in bad_set]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    eth_usd, gas_price = 0.0, 0
    if bad:
        eth_usd = eth_price(state, t0)
        gas_price = max(int(rpc("eth_gasPrice", []), 16), min(GAS_FLOOR_WEI, GAS_MIN_WEI))
    cands, revert_detail, positive_now = [], {}, 0
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in bad_set}
    state["skip"] = skip
    # 12-27：試して依頼に届かなかった人は後ろへ回す（late：最後に試した時刻。割れている人の分だけ）。前は、依頼を出せない USDT0 や毎回断られる大口が
    # 4 つの枠を埋めると、5 人目をいつまでも試せなかった。通信の失敗は「試した」に数えない。同じ時刻なら借金の大きい順のまま
    late = {b: t for b, t in state.get("late", {}).items() if b in bad_set}
    state["late"] = late
    todo = sorted((x for x in bad if x[0] not in skip), key=lambda x: late.get(x[0], 0))[:MAX_CANDIDATES]
    for account, vault, liab, ratio in todo:
        rest = 0 if liab >= RETRY_DEBT_USD * 10 ** 18 and ratio >= RETRY_RATIO else SKIP_FAIL_SEC
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        try:
            pick, why = pick_collateral(state, account, vault, t0)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "collateral:" + str(e)[:120])
            continue
        c = {"user": account, "vault": vault, "ratio": round(ratio, 5), "block": head}
        if pick is None:
            fail(res, "sim_revert_protocol")
            revert_detail[why] = revert_detail.get(why, 0) + 1
            c["result"] = why
            cands.append(c)
            skip[account] = t0 + rest      # 12-24：借金 100 ドル以上は次の回にまた聞く（割れた直後の 1 回の断りで 30 分休むと、開いた窓を逃す）
            late[account] = t0
            continue
        px = token_usd(pick["debt"], eth_usd)
        if px <= 0 or eth_usd <= 0:
            fail(res, "price_unreliable", "借りる通貨が USDC・WHYPE でない、または HYPE の価格が取れない：" + pick["debt"])
            if eth_usd > 0:             # 12-27：HYPE の価格が読めないだけの回は休ませない（次の回に見直す）
                skip[account] = t0 + SKIP_FAIL_SEC
            continue
        debt_usd = pick["repay"] / 10 ** pick["dec"] * px
        c.update({"coll_vault": pick["coll_vault"], "debt": pick["debt"], "coll": pick["coll"], "debt_usd": round(debt_usd, 6)})
        if debt_usd < MIN_DEBT_USD:
            fail(res, "dust_skipped")
            skip[account] = t0 + SKIP_DUST_SEC
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            best = simulate(state, account, vault, pick, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        if best is None:
            kinds = [k for k, _ in reverts] or ["sim_revert_protocol"]
            top = max(set(kinds), key=kinds.count)
            fail(res, top)
            c["result"] = top
            cands.append(c)
            if any(not k.startswith("rpc_") for k, _ in reverts):      # 12-27：1 本も答えが出ていない（通信の失敗・時間切れ）なら休ませない
                skip[account], late[account] = t0 + rest, t0
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd, cost, net = net_usd(best["profit"], pick["dec"], px, gas, gas_price, eth_usd)
        c.update({"result": "sim_ok", "hops": len(best["route"]), "kinds": [h[1] for h in best["route"]], "repay": str(best["repay"]),
                  "profit": str(best["profit"]), "profit_usd": round(p_usd, 6), "gas": gas, "gas_src": gas_src,
                  "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[account], late[account] = t0 + rest, t0
            continue
        if pick["debt"].lower() == USDT0:      # 黒字でも、利益が換金できるお金の一覧に無い通貨で残る（USDT0）→ 数えない・依頼しない
            fail(res, "not_cash", pick["debt"])
            late[account] = t0
            continue
        late.pop(account, None)
        positive_now += 1
        # 本番の依頼。送り先は送る係（固定のプログラム）がデプロイした契約に決まる。minProfit に届かなければ契約が取り消す
        res.setdefault("intents", []).append({
            "chain": CHAIN, "why": f"{account[:10]} 純益 {net:.4f} ドル",
            "data": "0x" + liq_data(vault, pick["coll_vault"], account, best["repay"], best["route"],
                                    min_profit_for(best["profit"], cost, px, pick["dec"])).hex()})
        if account not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[account] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    ctrl = {}
    for v in state.get("accounts", {}).values():
        ctrl[v[0]] = ctrl.get(v[0], 0) + 1
    found = {h[0].lower() for c in state.get("routes", {}).values() for r in c["r"] for h in r}
    res.update({
        "head": head, "accounts": len(state.get("accounts", {})), "watched_accounts": watched,
        "active_vaults": sorted(state.get("active", {}).items(), key=lambda kv: -kv[1])[:8],
        "top_controllers": sorted(ctrl.items(), key=lambda kv: -kv[1])[:5],
        "unhealthy_accounts": len(bad), "skipped_accounts": len(bad) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "debt_vaults": {v[:10]: [x["debt_usd"], round(x["rate"] * 86400 * 100, 3)] for v, x in vaults.items()},      # 借金（ドル）と 1 日の利息（%）
        "debt_seen_usd": state.get("debt_seen_usd"), "nearest": nearest(state, vaults)[:8],
        "deep": {"to": [jb["to"] for jb in state["deep"]["jobs"]], "chunk": state["deep"]["chunk"], "refused": state["deep"]["refused"],
                 "borrows": state["deep"]["borrows"]},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5], "earner_seen": by.get(EARNER, 0),
        "evidence_pools_found": [p for p in EVIDENCE_POOLS if p in found],
        "venue_factories": list(VENUE["factories"]), "venue_fees": list(VENUE["fees"]),
        "venue_pools_ok": (state.get("venues") or {}).get("pools", []),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": revert_detail,
        "eth_usd": round(eth_usd, 2), "native_usd": round(eth_usd, 4),      # どちらも HYPE の価格（鍵の名前 eth_usd は写し元のまま）
        "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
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


# EulerFlashLiquidator の実行後バイトコード（単位の live フォルダの Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061007a575f3560e01c80638da5cb5b116100585780638da5cb5b146100d6578063d8fbc833146100e8578063ecee2bea146100fb578063fa461e331461011c575f80fd5b80630fb411e81461007e57806331f57072146100ae5780637a4e4ecf146100c3575b5f80fd5b600254610091906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100c16100bc36600461144c565b61012f565b005b6100c16100d13660046114ab565b610427565b5f54610091906001600160a01b031681565b600154610091906001600160a01b031681565b61010e6101093660046114d5565b61046c565b6040519081526020016100a5565b6100c161012a36600461158d565b610866565b6001546001600160a01b03163314158061014c5750600354600114155b1561016a57604051630d84beff60e31b815260040160405180910390fd5b5f808080808061017c8789018961165f565b955095509550955095509550610195868686868d6108e6565b6040516370a0823160e01b81523060048201525f906001600160a01b038716906370a0823190602401602060405180830381865afa1580156101d9573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906101fd91906117a2565b9050805f0361021f5760405163bbd783bd60e01b815260040160405180910390fd5b604051635d043b2960e11b815260048101829052306024820181905260448201526001600160a01b0387169063ba087652906064016020604051808303815f875af1158015610270573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061029491906117a2565b50815115610368576040516370a0823160e01b815230600482015283905f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156102e2573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061030691906117a2565b90505f5b845181101561036457610337858281518110610328576103286117b9565b60200260200101518484610bb2565b915084818151811061034b5761034b6117b9565b602090810291909101015160400151925060010161030a565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa1580156103ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103d091906117a2565b90508a8110156104025760405163ba0e3cc360e01b815260048101829052602481018c90526044015b60405180910390fd5b60015461041a9086906001600160a01b03168d61107e565b5050505050505050505050565b5f546001600160a01b03163314610451576040516330cd747160e01b815260040160405180910390fd5b5f546104689083906001600160a01b031683611251565b5050565b5f80546001600160a01b03163314610497576040516330cd747160e01b815260040160405180910390fd5b600354156104b857604051633ef3337560e01b815260040160405180910390fd5b5f886001600160a01b03166338d52e0f6040518163ffffffff1660e01b8152600401602060405180830381865afa1580156104f5573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061051991906117cd565b90505f886001600160a01b03166338d52e0f6040518163ffffffff1660e01b8152600401602060405180830381865afa158015610558573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061057c91906117cd565b905060038511156105a05760405163c4c321d160e01b815260040160405180910390fd5b84156105f4576001600160a01b03821686866105bd600182611803565b8181106105cc576105cc6117b9565b90506060020160400160208101906105e4919061181c565b6001600160a01b0316141561060b565b816001600160a01b0316816001600160a01b031614155b156106295760405163c4c321d160e01b815260040160405180910390fd5b60016003556040516370a0823160e01b81523060048201525f906001600160a01b038416906370a0823190602401602060405180830381865afa158015610672573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061069691906117a2565b905060015f9054906101000a90046001600160a01b03166001600160a01b031663e0232b42848a8e8e8e89898f8f6040516020016106da9796959493929190611837565b6040516020818303038152906040526040518463ffffffff1660e01b815260040161070793929190611930565b5f604051808303815f87803b15801561071e575f80fd5b505af1158015610730573d5f803e3d5ffd5b50506040516370a0823160e01b81523060048201525f92506001600160a01b03861691506370a0823190602401602060405180830381865afa158015610778573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061079c91906117a2565b90508181116107ab575f6107b5565b6107b58282611803565b94508415806107c357508585105b156107eb5760405163c7cdcdad60e01b815260048101869052602481018790526044016103f9565b5f6003819055546108079085906001600160a01b031683611251565b604080516001600160a01b038e811682528d81166020830152918101879052908b16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a250505050979650505050505050565b6004546001600160a01b03163314158061088957506004546001600160a01b0316155b806108975750600354600114155b156108b557604051630d84beff60e31b815260040160405180910390fd5b5f8085136108c357836108c5565b845b6005549091506108df906001600160a01b03163383611251565b5050505050565b6002546040516330da145b60e21b81523060048201526001600160a01b0387811660248301529091169063c368516c906044015f604051808303815f87803b158015610930575f80fd5b505af1158015610942573d5f803e3d5ffd5b5050505061095182868361107e565b604080516003808252608082019092525f91816020015b604080516080810182525f80825260208083018290529282015260608082015282525f1990920191018161096857905050604080516080810182526001600160a01b03808a1682523060208301525f828401819052925188821660248201529089166044820152606481018690526084810192909252919250606082019060a40160408051601f198184030181529190526020810180516001600160e01b031663304d095d60e21b1790529052815182905f90610a2757610a276117b9565b60200260200101819052506040518060800160405280876001600160a01b03168152602001306001600160a01b031681526020015f81526020015f1930604051602401610a879291909182526001600160a01b0316602082015260400190565b60408051601f198184030181529190526020810180516001600160e01b031663acb7081560e01b1790529052815182906001908110610ac857610ac86117b9565b602090810291909101810191909152604080516080810182526001600160a01b038916815230818401525f818301528151600481526024810190925291810180516001600160e01b031663869e50c760e01b1790526060820152815182906002908110610b3757610b376117b9565b602090810291909101015260025460405163305ab9e960e21b81526001600160a01b039091169063c16ae7a490610b7290849060040161195f565b5f604051808303815f87803b158015610b89575f80fd5b505af1158015610b9b573d5f803e3d5ffd5b50505050610baa83875f61107e565b505050505050565b5f811580610bd55750826001600160a01b031684604001516001600160a01b0316145b15610bf35760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610c3b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c5f91906117a2565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610d9b578551600480546001600160a01b039283166001600160a01b0319918216811790925560058054938916939091169290921790915563128acb0830838781610ce65773fffd8963efd1fc6a506488495d951d5263988d25610ced565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610d54573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d7891906119f6565b5050600480546001600160a01b0319908116909155600580549091169055610ffe565b856020015160ff16600303610f2b575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610deb573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e0f9190611a2e565b50915091505f8084610e3457826001600160701b0316846001600160701b0316610e49565b836001600160701b0316836001600160701b03165b90925090505f610e5b896103e5611a7a565b905080610e6a846103e8611a7a565b610e749190611a91565b610e7e8383611a7a565b610e889190611aa4565b9750610e988a8c5f01518b611251565b5f8087610ea657895f610ea9565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610f09575f80fd5b505af1158015610f1b573d5f803e3d5ffd5b5050505050505050505050610ffe565b856020015160ff16600503610fe5575f80610f4e885f0151888a60400151611316565b91509150610f6087895f01518861107e565b8751604051630f7c084960e21b8152600f84810b600483015283900b6024820152604481018890525f60648201526001600160a01b0390911690633df02124906084015f604051808303815f87803b158015610fba575f80fd5b505af1158015610fcc573d5f803e3d5ffd5b50505050610fde87895f01515f61107e565b5050610ffe565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015611046573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061106a91906117a2565b6110749190611803565b9695505050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b17905292518392918716916110d791611ac3565b5f604051808303815f865af19150503d805f8114611110576040519150601f19603f3d011682016040523d82523d5f602084013e611115565b606091505b509150915081158061114357508051158015906111435750808060200190518101906111419190611ade565b155b1561116157604051631fa04fcd60e11b815260040160405180910390fd5b825f0361116f575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b1790529151918716916111c69190611ac3565b5f604051808303815f865af19150503d805f81146111ff576040519150601f19603f3d011682016040523d82523d5f602084013e611204565b606091505b50909250905081158061123357508051158015906112335750808060200190518101906112319190611ade565b155b156108df57604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916112ac9190611ac3565b5f604051808303815f865af19150503d805f81146112e5576040519150601f19603f3d011682016040523d82523d5f602084013e6112ea565b606091505b509150915081158061123357508051158015906112335750808060200190518101906112319190611ade565b5f19805f5b60048110156113cd5760405163c661065760e01b8152600481018290526001600160a01b0387169063c661065790602401602060405180830381865afa925050508015611385575060408051601f3d908101601f19168201909252611382918101906117cd565b60015b156113cd57856001600160a01b0316816001600160a01b0316036113a7578193505b846001600160a01b0316816001600160a01b0316036113c4578192505b5060010161131b565b505f82600f0b12806113e157505f81600f0b125b156113ff5760405163c4c321d160e01b815260040160405180910390fd5b935093915050565b5f8083601f840112611417575f80fd5b50813567ffffffffffffffff81111561142e575f80fd5b602083019150836020828501011115611445575f80fd5b9250929050565b5f805f6040848603121561145e575f80fd5b83359250602084013567ffffffffffffffff81111561147b575f80fd5b61148786828701611407565b9497909650939450505050565b6001600160a01b03811681146114a8575f80fd5b50565b5f80604083850312156114bc575f80fd5b82356114c781611494565b946020939093013593505050565b5f805f805f805f60c0888a0312156114eb575f80fd5b87356114f681611494565b9650602088013561150681611494565b9550604088013561151681611494565b945060608801359350608088013567ffffffffffffffff80821115611539575f80fd5b818a0191508a601f83011261154c575f80fd5b81358181111561155a575f80fd5b8b602060608302850101111561156e575f80fd5b60208301955080945050505060a0880135905092959891949750929550565b5f805f80606085870312156115a0575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156115c4575f80fd5b6115d087828801611407565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff81118282101715611613576116136115dc565b60405290565b604051601f8201601f1916810167ffffffffffffffff81118282101715611642576116426115dc565b604052919050565b803560ff8116811461165a575f80fd5b919050565b5f805f805f8060c08789031215611674575f80fd5b863561167f81611494565b955060208781013561169081611494565b955060408801356116a081611494565b94506060888101356116b181611494565b945060808901356116c181611494565b935060a089013567ffffffffffffffff808211156116dd575f80fd5b818b0191508b601f8301126116f0575f80fd5b813581811115611702576117026115dc565b611710858260051b01611619565b8181528581019250606090910283018501908d82111561172e575f80fd5b928501925b8184101561178f5784848f031215611749575f80fd5b6117516115f0565b843561175c81611494565b815261176985880161164a565b87820152604085013561177b81611494565b604082015283529284019291850191611733565b8096505050505050509295509295509295565b5f602082840312156117b2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f602082840312156117dd575f80fd5b81516117e881611494565b9392505050565b634e487b7160e01b5f52601160045260245ffd5b81810381811115611816576118166117ef565b92915050565b5f6020828403121561182c575f80fd5b81356117e881611494565b5f60c0820160018060a01b03808b1684526020818b1660208601526040828b1660408701526060838b166060880152838a16608088015260c060a08801528488865260e0880190508995505f5b898110156118d057863561189781611494565b8616825260ff6118a888870161164a565b1685830152838701356118ba81611494565b8616828501529582019590820190600101611884565b509e9d5050505050505050505050505050565b5f5b838110156118fd5781810151838201526020016118e5565b50505f910152565b5f815180845261191c8160208601602086016118e3565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f6119566060830184611905565b95945050505050565b5f60208083018184528085518083526040925060408601915060408160051b8701018488015f5b838110156119e857888303603f19018552815180516001600160a01b03908116855288820151168885015286810151878501526060908101516080918501829052906119d481860183611905565b968901969450505090860190600101611986565b509098975050505050505050565b5f8060408385031215611a07575f80fd5b505080516020909101519092909150565b80516001600160701b038116811461165a575f80fd5b5f805f60608486031215611a40575f80fd5b611a4984611a18565b9250611a5760208501611a18565b9150604084015163ffffffff81168114611a6f575f80fd5b809150509250925092565b8082028115828204841417611816576118166117ef565b80820180821115611816576118166117ef565b5f82611abe57634e487b7160e01b5f52601260045260245ffd5b500490565b5f8251611ad48184602087016118e3565b9190910192915050565b5f60208284031215611aee575f80fd5b815180151581146117e8575f80fdfea2646970667358221220b3b7a6edd16a2a2880bd53c08d6aebec05032daa1113aded2b16805fffc4684c64736f6c63430008180033"

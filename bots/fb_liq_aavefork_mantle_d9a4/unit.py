"""fb_liq_aavefork_mantle_d9a4：Mantle の Aave 型の小さな貸し出し（プール 0xd9a41322…690c）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：Fable（2026-12-18 04:30 JST、定期の bot 作り）。実資金なし・送信なし・鍵なし。
まねた相手（wiki status/markets.json の aave_auto_mantle_0xd9a413。12-18 04:15 JST の版の 24 時間で清算 1 件・清算者 1 人・
遅い割合 1.0・遅くても取れた分 +0.01 ドル。数字はサーバーの u_liq_missed が受領書から出したもので、私はこの作業場からチェーンを読めていない）：
  清算者の契約 0xe50a01fc2d5cfd2ceb9cce11993fdec4848aa0a0（関数 0xf183befe、送信者 0xfe836081738af7cc0b7c7e5edc5127a3f62602e1）。
  隣の Aave v3 型のプール（0x458f2934…1422）のフラッシュローン → このプールの liquidationCall（担保 0xe6829d9a…e8fa、
  借入 0xdeaddead…1111 を 0.000227184896774764、借り手 0x91ae002a…b91a）→ 集中流動性のプール 0x0d9e39d3…f533 の 1 段で
  担保 0.000215047157631994 → 借入の資産 0.000237087142061322 → 返す。手元に残った分 0.000009788539245722。
  純益 +0.0056 ドル、機会が見えてから 300 秒より後（速さ勝負ではない）。
  証拠の取引 0x5c52afabf72a64e05cd7d19658279dbb4daa19c83f84435f2b62db7872d74ffe（ブロック 104690429）。
  稼ぎ手のノート：notes/earners/2026-12-17-multichain-0xfe836081.md（同じ送信者・同じ関数 0xf183befe の Arbitrum の例）、
  notes/earners/metis-0xe50a01fc.md（同じ契約のアドレスの Metis の例）。
重複なし：このプール（0xd9a41322…）を見る単位は bots にも本番（リポジトリ直下の live の bots）にも無い。
  fb_liq_aave_mantle は貸し手に使う隣のプール（0x458F2934…1422）、fb_liq_lendle_mantle・cx_mantle_pool_dust は別のプール（0xCFa5aE7c…7cF3）。
やること（1 回 = 60 秒ごと。相手は 300 秒より後に取っているので、60 秒おきでも先に見える見込みがある）：
  1. プールの getReservesList()・オラクル・各資産の aToken／借入トークンを読む（v2 型・v3 型のどちらの並びでも読む。読めなければ market_config_bad で止まる）。
     オラクルに BASE_CURRENCY_UNIT() が無いときは、ステーブルの価格の桁から目盛り（8 桁のドル建てか 18 桁のネイティブ建てか）を見分ける。
  2. 相手が換金に使った集中流動性のプール（先頭）と、Mantle のほかの清算者たちの証拠のプールの factory()・token0()・token1()・fee() を読み、
     同じ取引所（工場）と同じプールをルート探しに使う（取引所のアドレスを私は確かめられないので、証拠のプールからオンチェーンで引く）。
  3. Borrow・Repay・LiquidationCall のログで借り手を集める（新しい側へ進む＋古い側へ少しずつさかのぼる。相手が清算した借り手は最初から入れておく）。
  4. getUserAccountData で healthFactor < 1 の借り手を見つけ、借入が最大の資産・担保が最大の資産を選ぶ。
     **担保がほとんど残っていない借り手（焦げつき）は試算しない。** 返済額は担保で払える分までに抑える
     （fb_liq_lendle_mantle は借入の大きい順に焦げつきばかりを試算して sim_revert_protocol が 283 回続いた。その反省）。
  5. AaveForkLiquidator（この単位の live の Contract.sol、未デプロイ。fb_liq_aave2_avax と 1 文字も違わない写し＝「別の Aave v3 の Pool から借りる口（src 3）」つき）の
     実行後バイトコードを state override で仮のアドレスに置き、liquidate(...) を eth_call する。
     ＝ 借りる（相手と同じ：隣の Aave v3 型のプールの flashLoanSimple。Morpho・Balancer は置かない）→ liquidationCall → プール直で換金 → 返す。
     戻り値（借入の資産で数えた利益）をプールのオラクル価格でドルにし、ガス代（eth_estimateGas × gasPrice。MNT 建て）を引く。
     ガスが見積もれなかった回はプラスに数えない（Mantle はガスの数え方がほかのチェーンと違い、決め打ちの数字を使えない）。
  6. ガス後プラスなら sim_positive_step に数え（同じ借り手の同じ機会は 1 回だけ）、本番の依頼（intents）を出す。失敗は理由コード（fail_kind）で返す。
  7. 他人の清算（LiquidationCall）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。
片側だけの見積もりは est_net_usd に入れない（入れるのは 5 の試算がガス後プラスだったものだけ）。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して試算するだけ。
自己完結（他の bot を import しない）。コードは fb_liq_lendle_mantle の写しに、「焦げつきを試算しない・返済額を担保の分までに抑える」を足したもの。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_aavefork_mantle_d9a4"
CHAIN = "mantle"
RELAY = "http://127.0.0.1:8545/paper/mantle"

# ---------- 市場ごとの設定（このクラウドの作業場からはチェーンを読めないので、起動のたびにオンチェーンで確かめる） ----------
POOL = "0xd9a41322336133f2b026a65f2426647bd0bf690c"       # Aave 型の貸し出しプール（markets.json の aave_auto_mantle_0xd9a413 の addr。プロトコルの名前・v2 か v3 かは未確認）
EARNER = "0xe50a01fc2d5cfd2ceb9cce11993fdec4848aa0a0"     # まねた相手（LiquidationCall の清算者＝証拠の取引の呼び出し先。関数 0xf183befe）
EARNER_CONTRACT = EARNER
EARNER_SENDER = "0xfe836081738af7cc0b7c7e5edc5127a3f62602e1"   # 送信者（Ethereum・Arbitrum・Metis でも小口の清算を拾っている。notes/earners/2026-12-17-multichain-0xfe836081.md）
EARNERS = (EARNER,)
EVIDENCE_TX = "0x5c52afabf72a64e05cd7d19658279dbb4daa19c83f84435f2b62db7872d74ffe"
AAVE = "0x458F293454fE0d67EC0655f3672301301DD51422"       # 隣の Aave v3 型のプール（markets.json の aave_mantle の addr）。相手の証拠の取引の貸し手。flashLoanSimple（src 3）
WNATIVE = "0x78c1b0c915c4faa5fffa6cabf0219da63d7f4cb8"    # WMNT（markets.json の aave_mantle の native）。ガス代は MNT で払う
USDC = "0x09bc4e0d864854c6afb6eb9a9cdf58ac190d0df9"       # Mantle のほかの清算の例の担保（6 桁。USDC という名前は私の推定で、オンチェーンでは確かめていない）
USDT = "0x201eba5cc46d216ce6dc03f6a759e8e766e956ae"       # Mantle の清算者が換金に使う 6 桁の通貨（USDT という名前は推定）
COLL_EVIDENCE = "0xe6829d9a7ee3040e1276fa75293bde931859e8fa"  # 相手の例の担保（18 桁。1 枚が借入の資産 約 1.1 枚で売れている。名前は未確認）
DEBT_EVIDENCE = "0xdeaddeaddeaddeaddeaddeaddeaddeaddead1111"  # 相手の例の借入（18 桁。WETH という名前は推定）
EVIDENCE_ASSETS = (COLL_EVIDENCE, DEBT_EVIDENCE)          # 相手の例の担保・借入。プールの資産の一覧に入っているかを出す
SEED_USERS = ("0x91ae002a960e63ccb0e5bde83a8c13e51e1cb91a",)   # 相手が清算した借り手
SRCS = (3,)                                               # 相手と同じ：隣の Aave v3 型のプールの flashLoanSimple だけ（手数料はそのプールが決める。Aave v3 の既定は 0.05%）
# 先頭が、相手がこの市場の清算の換金に使った集中流動性のプール（wiki status/markets.json の証拠）。
# 残りは Mantle の別の市場（aave_auto_mantle_0xcfa5ae）の清算者たちの証拠のプール（fb_liq_lendle_mantle がサーバーで 11 個読めている）。ルート探しの足しにする。
# 取引所（工場）のアドレスは書かず、ここから factory()・token0()・token1()・fee() を読む。
EVIDENCE_POOLS = ("0x0d9e39d357337edde4a9bc12178da40256e2f533",
                  "0x2b5cb88e1480f4ccb69e85436084a0cd36686179", "0x651c9d1f9da787688225f49d63ad1623ba89a8d5",
                  "0x1858d52cf57c07a018171d7a1e68dc081f17144f", "0xbcf99c834e65e8a58090e20edc058279317865bd",
                  "0xf9b5f2babdd388737be702dd732fb6b6bfe9dc20", "0xa125af1a4704044501fe12ca9567ef1550e430e8",
                  "0x262255f4770aebe2d0c8b97a46287dcecc2a0aff", "0x0d290c8e7f3ffa5267de4b1f9f6f6d8d578624ac",
                  "0x9608fecddbeea59cff57f61353f6654962500566", "0x36f66548cda219c6fc037037cee063b9f28b13ef",
                  "0x8fb12e957edbefd0105857fef675d621c8629a71")     # 集中流動性（種類 0）
EVIDENCE_V2_POOLS = ()                                    # v2 型のペアは Mantle の証拠に無い
ALL_EVIDENCE_POOLS = EVIDENCE_POOLS + EVIDENCE_V2_POOLS
ZERO = "0x" + "0" * 40
MORPHO = ZERO                                             # Mantle に Morpho Blue があるかは確かめられない（置かない。src 0 は使わない）
VAULT = ZERO                                              # Balancer の Vault も確かめられない（置かない。src 1 は使わない）
STABLES = (USDC, USDT)                                    # 基準通貨の見分け用
MIDS = (DEBT_EVIDENCE, WNATIVE, USDC, USDT)               # 2 段のルートの中継に使う通貨
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ()                                         # 起動時に証拠のプールの factory() から引く（state["venues"]）
V3_FEES = (100, 500, 2500, 3000, 10000)                   # これに証拠のプールの fee() を足す
V2_FACTORIES = ()
MAX_FACTORIES = 4
NATIVE_USD_FALLBACK = 0.0    # オラクルにネイティブの価格が無いときの値（0 = 価格なしとして数えない）
NATIVE_MIN_USD = 0.01        # ネイティブ（MNT）の価格がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.0             # Mantle の eth_estimateGas は L1 に載せる分を含んだ数を返す前提（未確認。だから見積もれない回は数えない）
LOG_CHUNK = 2000             # 1 回の eth_getLogs の幅（断られたら半分にする）
# さかのぼる上限。12-23：2,600,000 → 15,000,000（1 ブロック 2 秒で約 347 日）。前は約 30 日で止まり、昔に借りたままの人が見えなかった
# （Aave v3 Mantle：プールの借金 約 768 万ドルに対し、見えていた借り手は 70 人）
BACK_MAX = 15_000_000

DRY_ADDR = "0x00000000000000000000000000000000000fb3a4"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 125
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 3            # 60 秒で約 30 ブロック進む（1 ブロック 2 秒）。1 回に最大 6,000 ブロックまで追いつく
BACK_CHUNKS = 10          # 古い側：重い回（20 秒に 1 回）に最大 20,000 ブロック。HEAVY_BUDGET_SEC で切る
FWD_START = 2000
MAX_BORROWERS = 12000     # 12-23：毎回読むのは割れそうな人だけにしたので広げた（fb_liq_aavefork_bsc_cb06 と同じ形）
HEAVY_SEC = 20            # さかのぼりと、順ぐりの読み直しは 20 秒に 1 回
HEAVY_BUDGET_SEC = 5      # さかのぼりに使う時間の上限（1 回）
SWEEP_CHUNKS = 4          # 重い回に順に読む人数 ÷ MC_CHUNK
HOT_HF = 1.10             # これより低い人を毎回読む
HOT_N = 450
CHUNK_UP_OK = 40          # 続けて 40 回読めたら、縮んだ幅を倍に戻す
MC_CHUNK = 150
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_SCREEN = 24           # 1 回に建玉を読む借り手の数（塵・焦げつきを飛ばして、試算できる借り手まで進む）
MAX_ROUTES = 6
SIZES = ((1, 1), (1, 2), (1, 10))   # 返済額：選んだ額の全部（上限を超えた分はプールが切り詰める）・半分・1 割
MIN_DEBT_USD = 0.2        # 借入と担保の小さい方がこれ未満なら塵として試算しない（相手の例は返済 約 0.3 ドルで +0.0056 ドル）
STEP_BUDGET_SEC = 40
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 1800
GAS_FALLBACK = 0          # ガスが見積もれないときは数えない（Mantle のガスの数はほかのチェーンと桁が違い、決め打ちできない）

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
S_DECIMALS = sel("decimals()")
S_BALANCE = sel("balanceOf(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_PAIR = sel("getPair(address,address)")
S_FACTORY, S_TOKEN0, S_TOKEN1, S_FEE = sel("factory()"), sel("token0()"), sel("token1()"), sel("fee()")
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


# ---------- 12-25：1 回の読み取りと試算を同じブロックに固定し、待ちを残り時間までにする（notes/fb/2026-12-25-mantle-agni-feedback.md の直しの写し） ----------
PIN = {"block": None, "until": None, "read": set(), "lost": 0}      # 1 回の間だけ：読むブロック・待ってよい時刻・健全度を読めた借り手
NO_STATE = ("no available upstreams", "header not found", "missing trie", "state not available", "state is not available", "unknown block", "block not found",
            "historical state", "latest consensus block", "beyond current head", "greater than latest", "after last accepted", "unfinalized",
            "block does not exist", "could not find block", "block is out of range", "future block")      # 固定したブロックをまだ（もう）持っていないノードの返事
PIN_GRACE_SEC = 24           # STEP_BUDGET_SEC を過ぎても待つのはここまで（試算の 14 秒と、重い回の読み取りの分）


def rpc(method, params, timeout=20):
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


def wait_left(timeout):
    """この送信に待ってよい秒数（その回の残り時間まで）。12-27：読み直し・つなぎ直しのたびに測り直す（前は初めの残り秒数を使い回し、持ち時間を過ぎても待てた）。"""
    if PIN["until"] is None:
        return timeout
    left = PIN["until"] - time.time()
    if left <= 0.2:
        raise requests.exceptions.ReadTimeout("timed out: この回の持ち時間が終わった")
    return min(timeout, left)


def _rpc_send(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=wait_left(timeout))
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 12-20：中継の接続切れは 1 回だけ新しい接続でやり直す（fb_liq_aave2_poly_3f4a と同じ）
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=wait_left(timeout))
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(to, data, frm=None, override=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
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
    if "only the latest" in m and "blocks are served" in m:
        # 12-19 judge：中継の BSC の提供元の一つは最新 250 ブロックの logs しか出さない（さかのぼりで断られ、rpc_denied 1237/2511 runs）。
        # 単位の誤りではなく提供元の窓なので errors に数えない（rpc_ で始めない）。中継は提供元を回すので次の回にまた読む。
        return "provider_window"
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "beyond current head" in m:        # 範囲が広いのではなく、提供元が遅れているだけ（hyperlend と同じ直し）
        return "rpc_lag"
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
    """未デプロイの契約を仮のアドレスに置く state override（owner・pool・morpho・vault は slot 0〜3、aave は slot 7）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(POOL),
                                                      slot(2): word(MORPHO), slot(3): word(VAULT),
                                                      slot(7): word(AAVE)}}}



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
    """借り手の建玉から（担保の資産, 借入の資産, 返済する量）を選ぶ。借入はドルで最大、担保はドルで最大。
    担保が借入より小さい（焦げつき）ときは、返済する量を担保のドル分までに抑える。
    positions：[{"asset", "dec", "coll", "debt"}]"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), unit, base_usd)  # noqa: E731
    debts = [p for p in positions if p["debt"] > 0 and prices.get(p["asset"], 0) > 0]
    colls = [p for p in positions if p["coll"] > 0 and prices.get(p["asset"], 0) > 0]
    if not debts or not colls:
        return None
    d = max(debts, key=lambda p: val(p, "debt"))
    c = max(colls, key=lambda p: val(p, "coll"))
    debt_usd, coll_usd = val(d, "debt"), val(c, "coll")
    amount = d["debt"]
    if 0 < coll_usd < debt_usd:          # 担保で払える分まで（借りすぎるとフラッシュローンの手数料だけが増える）
        amount = max(1, int(d["debt"] * coll_usd / debt_usd))
    return {"coll": c["asset"], "debt": d["asset"], "amount": amount, "debt_dec": d["dec"],
            "debt_usd": round(debt_usd, 6), "coll_usd": round(coll_usd, 6)}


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
    """担保の資産 → 借入の資産のルート候補。直のプール、そのあと中継の通貨 経由の 2 段。"""
    if coll.lower() == debt.lower():
        return [[]]
    routes = [[[p, k, debt]] for p, k in direct_pools(coll, debt, venues)][:4]
    for mid in (m.lower() for m in MIDS):
        if mid in (coll.lower(), debt.lower()):
            continue
        first = direct_pools(coll, mid, venues)
        second = direct_pools(mid, debt, venues) if first else []
        if first and second:
            routes.append([[first[0][0], first[0][1], mid], [second[0][0], second[0][1], debt]])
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


def heavy_due(state):
    """重い読み取り（さかのぼり・順ぐりの読み直し）をしてよい回か。1 回の step に 1 度だけ呼ぶ。"""
    now = time.time()
    state["heavy"] = now - state.get("heavy_t", 0) >= HEAVY_SEC
    if state["heavy"]:
        state["heavy_t"] = now
    return state["heavy"]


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

    def shrink(e, where):
        k = rpc_kind(e)
        fail(res, k, where + ":" + str(e)[:120])
        if k == "rpc_range":
            state["chunk"] = max(MIN_CHUNK, chunk // 2)
            state["chunk_ok"] = 0

    def grow(n):
        if n < chunk:           # 新しい側の数ブロックだけの読みは、広い幅が通る証拠にならない
            return
        state["chunk_ok"] = state.get("chunk_ok", 0) + 1
        if state["chunk_ok"] >= CHUNK_UP_OK:      # 次の回から効く
            state["chunk"], state["chunk_ok"] = min(LOG_CHUNK, chunk * 2), 0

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
        grow(to - frm + 1)
    back_t = time.time()
    for _ in range(BACK_CHUNKS if heavy_due(state) else 0):
        if time.time() - back_t > HEAVY_BUDGET_SEC:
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
        grow(to - frm + 1)
    if len(known) > MAX_BORROWERS:
        state["borrowers"] = dict(sorted(known.items(), key=lambda kv: -kv[1])[:MAX_BORROWERS])
    return fresh


def read_accounts(bs):
    """getUserAccountData → {addr: (借入の合計（基準通貨）, hf（1e18 倍）) か、借入が無ければ None}。読めなかった人は入れない。"""
    out = {}
    for b, (ok, ret) in zip(bs, multicall([(POOL, S_ACCOUNT + addr_word(b)) for b in bs])):
        if ok and len(ret) >= 192:
            debt, hf = word_int(ret, 1), word_int(ret, 5)
            out[b] = (debt, hf) if debt > 0 else None
    return out


def _read(got):
    """この回に健全度を読めた借り手を覚える（読めなかった人の古い値を、今の値として使わないため）。"""
    PIN["read"].update(got)
    return got


def unhealthy(state, res):
    """healthFactor < 1 の借り手 [(addr, 借入の合計（基準通貨）, hf)]（借入が大きい順）。
    まだ読んでいない人と割れそうな人（HOT_HF 未満）は毎回、ほかの人は重い回に順ぐりで読む。"""
    known, seen = state.get("borrowers", {}), state.setdefault("acct", {})
    for b in [b for b in seen if b not in known]:
        seen.pop(b)
    n = SWEEP_CHUNKS * MC_CHUNK
    todo = [b for b in known if b not in seen][:n]
    if state.get("heavy", True) and len(todo) < n and seen:
        ks, at = list(seen), state.get("sweep_at", 0) % len(seen)
        more = ks[at:at + n - len(todo)]
        state["sweep_at"] = at + len(more)
        todo += more
    hot = sorted((b for b, v in seen.items() if v and v[1] < HOT_HF * 1e18), key=lambda b: (v_debt_small(state, seen[b]), seen[b][1]))[:HOT_N]
    bs = list(dict.fromkeys(hot + todo))
    seen.update(_read(read_accounts(bs)))
    live = [v for v in seen.values() if v]
    unit = state.get("unit") or 1
    res.update({"hot": len(hot), "accounts_known": len(seen), "with_debt": len(live), "debt_total_usd": round(sum(v[0] for v in live) / unit),
                "heavy": state.get("heavy", True)})
    return sorted(((b, seen[b][0], seen[b][1]) for b in bs if b in PIN["read"] and seen.get(b) and 0 < seen[b][1] < 10 ** 18), key=lambda x: -x[1])


def v_debt_small(state, v):
    """塵の借入（MIN_DEBT_USD 未満）は後ろに並べる。枠を塵で埋めないため。"""
    return v[0] < MIN_DEBT_USD * (state.get("unit") or 1)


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


def simulate(state, user, pair, now, deadline, reverts):
    """本番と同じ取引を eth_call。→ 最良の {src, route, amount, profit, data}（全部リバートなら None）"""
    routes = routes_for(state, pair["coll"], pair["debt"], now)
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
                amount = pair["amount"] * num // den
                if amount <= 0:
                    continue
                data = liq_data(src, pair["coll"], pair["debt"], user, amount, route)
                try:
                    profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override))[0]
                except Exception as e:  # noqa: BLE001
                    reverts.append(classify_revert(e))
                    continue
                if best is None or profit > best["profit"]:
                    best = {"src": src, "route": route, "amount": amount, "profit": profit, "data": data}
        if best is not None:
            break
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
    """その清算はうちの取引か（from がうちの送信者）。読めなければ None。"""
    try:
        who = (rpc("eth_getTransactionByHash", [tx]) or {}).get("from")
    except Exception:  # noqa: BLE001
        return None
    return who.lower() == OUR_SENDER if who else None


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
        mine = ours(lq["tx"]) if simmed else False      # 12-27：None ＝ 送信者を読めなかった → 負けと決めず unknown
        if mine:
            out = "won_race"
        elif mine is not None and (simmed or lq["user"] in known_before):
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


def _step(state, res):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    head = int(rpc("eth_blockNumber", []), 16)
    PIN["block"] = hex(head)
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
    gone = PIN["read"] | (set(eps) - set(state.get("borrowers", {})))      # 読めて健全だった人だけ「終わった機会」とする（読めなかっただけの人を消すと、同じ利益を 2 回数える）
    for b in [b for b in eps if b not in bad_set and b in gone]:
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
    # 12-27：建玉・値段・試算を「読めなかった」人は、長く休ませずに次の回の後ろへ回す（前は、建玉が読めない人が毎回先頭に戻って枠を埋め、値段が一度取れないと 6 時間、試算の通信が落ちると 30 分休んだ）
    retry = state["retry"] = {b: t for b, t in state.get("retry", {}).items() if b in bad_set}
    todo = sorted((x for x in bad if x[0] not in skip), key=lambda x: retry.get(x[0], 0))[:MAX_SCREEN]
    bad_debt = 0
    for user, _debt_base, hf in todo:
        if res["opportunities"] >= MAX_CANDIDATES:
            break
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        if base_usd <= 0 or native_usd <= 0 or gas_price <= 0:      # 12-27：ガス単価 0 は「読めていない」。ただとは数えない
            fail(res, "price_unreliable", "基準通貨・ネイティブの価格かガス単価が取れない")
            continue
        try:
            positions = positions_of(state, user)
            pair = pick_pair(positions, prices, state["unit"], base_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            retry[user] = int(t0)
            continue
        if pair is None or pair["amount"] <= 0:
            fail(res, "price_unreliable")
            retry[user] = int(t0)
            continue
        if min(pair["debt_usd"], pair["coll_usd"]) < MIN_DEBT_USD:
            if any(prices.get(p["asset"], 0) <= 0 for p in positions):      # 値段の無い資産がある → 小さく見えるだけかもしれない
                fail(res, "price_unreliable")
                retry[user] = int(t0)
                continue
            # 塵、または担保がほとんど残っていない焦げつき（清算しても受け取る担保が無い）→ 試算しない
            fail(res, "dust_skipped")
            bad_debt += 1 if pair["debt_usd"] >= MIN_DEBT_USD else 0
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        retry.pop(user, None)
        res["opportunities"] += 1
        reverts = []
        try:
            best = simulate(state, user, pair, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            retry[user] = int(t0)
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
            if any(name != "rpc" for _, name in reverts):
                skip[user] = t0 + SKIP_FAIL_SEC
            else:                # 通信の失敗・時間切れだけ：「通らない」とは決めない
                retry[user] = int(t0)
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd = value_usd(best["profit"], pair["debt_dec"], prices.get(pair["debt"], 0), state["unit"], base_usd)
        if gas_src != "estimate" or gas <= 0:
            # ガス代が分からない試算はプラスに数えない（依頼も出さない）
            c.update({"result": "gas_unknown", "src": best["src"], "hops": len(best["route"]), "profit_usd": round(p_usd, 6)})
            cands.append(c)
            fail(res, "price_unreliable", "ガスが見積もれない")
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        cost, net = net_usd(p_usd, gas, gas_price, native_usd)
        c.update({"result": "sim_ok", "src": best["src"], "hops": len(best["route"]), "profit_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        # 本番の依頼。送り先は送る係（live の固定のプログラム）がデプロイした契約に決まる。
        # minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方（それ未満なら契約が取り消す。12-18 P69）
        res.setdefault("intents", []).append({
            "chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル",
            "data": "0x" + liq_data(best["src"], pair["coll"], pair["debt"], user, best["amount"], best["route"],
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
        "race_examples": state.get("races", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "evidence_assets_listed": [a for a in EVIDENCE_ASSETS if a in state["reserves"]],
        "evidence_pools_found": [p for p in ALL_EVIDENCE_POOLS if p in found],
        "venue_factories": (state.get("venues") or {}).get("factories", []) + (state.get("venues") or {}).get("factories_v2", []),
        "sim_positive_now": positive_now, "open_episodes": len(eps), "bad_debt_skipped": bad_debt,
        "candidates": cands[:5], "revert_detail": revert_detail,
        "native_usd": round(native_usd, 4), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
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


# AaveForkLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100a6575f3560e01c80638da5cb5b1161006e5780638da5cb5b14610138578063c5f40d4d1461014a578063d8fbc8331461016b578063f04f27071461017e578063fa461e3314610191578063fbfa77cf146101a4575f80fd5b806316f0115b146100aa5780631b11d0ff146100da57806331f57072146100fd5780637a4e4ecf14610112578063819faf7b14610125575b5f80fd5b6001546100bd906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100ed6100e83660046113d9565b6101b7565b60405190151581526020016100d1565b61011061010b366004611450565b6102bf565b005b610110610120366004611498565b61035c565b6007546100bd906001600160a01b031681565b5f546100bd906001600160a01b031681565b61015d6101583660046114d0565b6103a1565b6040519081526020016100d1565b6002546100bd906001600160a01b031681565b61011061018c366004611703565b6108fc565b61011061019f366004611805565b610a17565b6003546100bd906001600160a01b031681565b6001545f906001600160a01b031633148015906101df57506007546001600160a01b03163314155b806101f357506001600160a01b0384163014155b806102015750600454600114155b1561021f57604051630d84beff60e31b815260040160405180910390fd5b5f6102698761022e8882611868565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a9792505050565b9050876001600160a01b0316816001600160a01b03161461029d57604051630d84beff60e31b815260040160405180910390fd5b6102b188336102ac898b611868565b610cd3565b506001979650505050505050565b6002546001600160a01b0316331415806102dc5750600454600114155b156102fa57604051630d84beff60e31b815260040160405180910390fd5b5f61033b848585858080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a9792505050565b6002549091506103569082906001600160a01b031686610cd3565b50505050565b5f546001600160a01b03163314610386576040516330cd747160e01b815260040160405180910390fd5b5f5461039d9083906001600160a01b031683610ea6565b5050565b5f80546001600160a01b031633146103cc576040516330cd747160e01b815260040160405180910390fd5b600454156103ed57604051633ef3337560e01b815260040160405180910390fd5b600383111561040f5760405163c4c321d160e01b815260040160405180910390fd5b8215610463576001600160a01b038716848461042c600182611881565b81811061043b5761043b611894565b905060600201604001602081019061045391906118a8565b6001600160a01b0316141561047a565b866001600160a01b0316886001600160a01b031614155b156104985760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038916906370a0823190602401602060405180830381865afa1580156104e5573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061050991906118ca565b90505f89898988886040516020016105259594939291906118e1565b60405160208183030381529060405290508a60ff165f036105cf576002546001600160a01b031661056957604051637bbdd1c960e01b815260040160405180910390fd5b60025460405163701195a160e11b81526001600160a01b039091169063e0232b429061059d908c908b9086906004016119ca565b5f604051808303815f87803b1580156105b4575f80fd5b505af11580156105c6573d5f803e3d5ffd5b505050506107c9565b8a60ff16600103610701576003546001600160a01b031661060357604051637bbdd1c960e01b815260040160405180910390fd5b6040805160018082528183019092525f916020808301908036833750506040805160018082528183019092529293505f929150602080830190803683370190505090508a825f8151811061065957610659611894565b60200260200101906001600160a01b031690816001600160a01b03168152505088815f8151811061068c5761068c611894565b6020908102919091010152600354604051632e1c224f60e11b81526001600160a01b0390911690635c38449e906106cd9030908690869089906004016119f9565b5f604051808303815f87803b1580156106e4575f80fd5b505af11580156106f6573d5f803e3d5ffd5b5050505050506107c9565b8a60ff16600203610744576001546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c9061059d9030908d908c9087905f90600401611a9e565b8a60ff166003036107b0576007546001600160a01b031661077857604051637bbdd1c960e01b815260040160405180910390fd5b6007546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c9061059d9030908d908c9087905f90600401611a9e565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038b16906370a0823190602401602060405180830381865afa15801561080d573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061083191906118ca565b9050828111610840575f61084a565b61084a8382611881565b93508484101561087c5760405163c7cdcdad60e01b815260048101859052602481018690526044015b60405180910390fd5b5f600455801561089d575f5461089d908b906001600160a01b031683610ea6565b604080516001600160a01b038d811682528c81166020830152918101869052908a16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a250505098975050505050505050565b6003546001600160a01b0316331415806109195750600454600114155b8061092657508351600114155b1561094457604051630d84beff60e31b815260040160405180910390fd5b5f825f8151811061095757610957611894565b6020026020010151845f8151811061097157610971611894565b60200260200101516109839190611868565b90505f6109aa855f8151811061099b5761099b611894565b60200260200101518385610a97565b9050855f815181106109be576109be611894565b60200260200101516001600160a01b0316816001600160a01b0316146109f757604051630d84beff60e31b815260040160405180910390fd5b600354610a0f9082906001600160a01b031684610ea6565b505050505050565b6005546001600160a01b031633141580610a3a57506005546001600160a01b0316155b80610a485750600454600114155b15610a6657604051630d84beff60e31b815260040160405180910390fd5b5f808513610a745783610a76565b845b600654909150610a90906001600160a01b03163383610ea6565b5050505050565b5f805f606084806020019051810190610ab09190611ae6565b6001549297509295509350909150610ad39085906001600160a01b031689610cd3565b60015460405162a718a960e01b81526001600160a01b03858116600483015286811660248301528481166044830152606482018a90525f60848301529091169062a718a99060a4015f604051808303815f87803b158015610b32575f80fd5b505af1158015610b44573d5f803e3d5ffd5b5050600154610b6092508691506001600160a01b03165f610cd3565b805115610c33576040516370a0823160e01b815230600482015283905f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610bad573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bd191906118ca565b90505f5b8351811015610c2f57610c02848281518110610bf357610bf3611894565b60200260200101518484610f6b565b9150838181518110610c1657610c16611894565b6020908102919091010151604001519250600101610bd5565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610c77573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c9b91906118ca565b905086811015610cc85760405163ba0e3cc360e01b81526004810182905260248101889052604401610873565b505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610d2c91611bf5565b5f604051808303815f865af19150503d805f8114610d65576040519150601f19603f3d011682016040523d82523d5f602084013e610d6a565b606091505b5091509150811580610d985750805115801590610d98575080806020019051810190610d969190611c10565b155b15610db657604051631fa04fcd60e11b815260040160405180910390fd5b825f03610dc4575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610e1b9190611bf5565b5f604051808303815f865af19150503d805f8114610e54576040519150601f19603f3d011682016040523d82523d5f602084013e610e59565b606091505b509092509050811580610e885750805115801590610e88575080806020019051810190610e869190611c10565b155b15610a9057604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610f019190611bf5565b5f604051808303815f865af19150503d805f8114610f3a576040519150601f19603f3d011682016040523d82523d5f602084013e610f3f565b606091505b5091509150811580610e885750805115801590610e88575080806020019051810190610e869190611c10565b5f811580610f8e5750826001600160a01b031684604001516001600160a01b0316145b15610fac5760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610ff4573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061101891906118ca565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03611154578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb083083878161109f5773fffd8963efd1fc6a506488495d951d5263988d256110a6565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af115801561110d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111319190611c2f565b5050600580546001600160a01b03199081169091556006805490911690556112fd565b856020015160ff166003036112e4575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa1580156111a4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111c89190611c6c565b50915091505f80846111ed57826001600160701b0316846001600160701b0316611202565b836001600160701b0316836001600160701b03165b90925090505f611214896103e5611cb8565b905080611223846103e8611cb8565b61122d9190611868565b6112378383611cb8565b6112419190611ccf565b97506112518a8c5f01518b610ea6565b5f808761125f57895f611262565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b1580156112c2575f80fd5b505af11580156112d4573d5f803e3d5ffd5b50505050505050505050506112fd565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015611345573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061136991906118ca565b6113739190611881565b9695505050505050565b6001600160a01b0381168114611391575f80fd5b50565b5f8083601f8401126113a4575f80fd5b50813567ffffffffffffffff8111156113bb575f80fd5b6020830191508360208285010111156113d2575f80fd5b9250929050565b5f805f805f8060a087890312156113ee575f80fd5b86356113f98161137d565b9550602087013594506040870135935060608701356114178161137d565b9250608087013567ffffffffffffffff811115611432575f80fd5b61143e89828a01611394565b979a9699509497509295939492505050565b5f805f60408486031215611462575f80fd5b83359250602084013567ffffffffffffffff81111561147f575f80fd5b61148b86828701611394565b9497909650939450505050565b5f80604083850312156114a9575f80fd5b82356114b48161137d565b946020939093013593505050565b60ff81168114611391575f80fd5b5f805f805f805f8060e0898b0312156114e7575f80fd5b88356114f2816114c2565b975060208901356115028161137d565b965060408901356115128161137d565b955060608901356115228161137d565b94506080890135935060a089013567ffffffffffffffff80821115611545575f80fd5b818b0191508b601f830112611558575f80fd5b813581811115611566575f80fd5b8c602060608302850101111561157a575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff811182821017156115d1576115d161159a565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156116005761160061159a565b604052919050565b5f67ffffffffffffffff8211156116215761162161159a565b5060051b60200190565b5f82601f83011261163a575f80fd5b8135602061164f61164a83611608565b6115d7565b8083825260208201915060208460051b870101935086841115611670575f80fd5b602086015b8481101561168c5780358352918301918301611675565b509695505050505050565b5f82601f8301126116a6575f80fd5b813567ffffffffffffffff8111156116c0576116c061159a565b6116d3601f8201601f19166020016115d7565b8181528460208386010111156116e7575f80fd5b816020850160208301375f918101602001919091529392505050565b5f805f8060808587031215611716575f80fd5b843567ffffffffffffffff8082111561172d575f80fd5b818701915087601f830112611740575f80fd5b8135602061175061164a83611608565b82815260059290921b8401810191818101908b84111561176e575f80fd5b948201945b838610156117955785356117868161137d565b82529482019490820190611773565b985050880135925050808211156117aa575f80fd5b6117b68883890161162b565b945060408701359150808211156117cb575f80fd5b6117d78883890161162b565b935060608701359150808211156117ec575f80fd5b506117f987828801611697565b91505092959194509250565b5f805f8060608587031215611818575f80fd5b8435935060208501359250604085013567ffffffffffffffff81111561183c575f80fd5b61184887828801611394565b95989497509550505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561187b5761187b611854565b92915050565b8181038181111561187b5761187b611854565b634e487b7160e01b5f52603260045260245ffd5b5f602082840312156118b8575f80fd5b81356118c38161137d565b9392505050565b5f602082840312156118da575f80fd5b5051919050565b5f6080820160018060a01b03808916845260208189166020860152604082891660408701526060608060608801528488865260a0880190508995505f5b8981101561196c5786356119318161137d565b8616825286850135611942816114c2565b60ff1682860152868401356119568161137d565b861682850152958201959082019060010161191e565b509c9b505050505050505050505050565b5f5b8381101561199757818101518382015260200161197f565b50505f910152565b5f81518084526119b681602086016020860161197d565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f6119f0606083018461199f565b95945050505050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b81811015611a46578551851683529483019491830191600101611a28565b505085810360408701528751808252908201935091508087015f5b83811015611a7d57815185529382019390820190600101611a61565b505050508281036060840152611a93818561199f565b979650505050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611ad09083018561199f565b905061ffff831660808301529695505050505050565b5f805f8060808587031215611af9575f80fd5b8451611b048161137d565b80945050602080860151611b178161137d565b80945050604080870151611b2a8161137d565b8094505060608088015167ffffffffffffffff811115611b48575f80fd5b8801601f81018a13611b58575f80fd5b8051611b6661164a82611608565b81815260609091028201850190858101908c831115611b83575f80fd5b928601925b82841015611be45784848e031215611b9e575f80fd5b611ba66115ae565b8451611bb18161137d565b815284880151611bc0816114c2565b8189015284870151611bd18161137d565b8188015282529284019290860190611b88565b999c989b5096995050505050505050565b5f8251611c0681846020870161197d565b9190910192915050565b5f60208284031215611c20575f80fd5b815180151581146118c3575f80fd5b5f8060408385031215611c40575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611c67575f80fd5b919050565b5f805f60608486031215611c7e575f80fd5b611c8784611c51565b9250611c9560208501611c51565b9150604084015163ffffffff81168114611cad575f80fd5b809150509250925092565b808202811582820484141761187b5761187b611854565b5f82611ce957634e487b7160e01b5f52601260045260245ffd5b50049056fea26469706673582212207748bbfa9476aa8eb71d4fe5e2d5dbd7639bb6724c83d1fcab890794ec5f49ef64736f6c63430008180033"

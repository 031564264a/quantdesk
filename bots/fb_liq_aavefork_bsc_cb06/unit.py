"""fb_liq_aavefork_bsc_cb06：BNB チェーンの Aave v3 型フォーク（プール 0xcb0620b1…3c8c）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：Fable（2026-12-17 19:30 JST、定期の bot 作り）。実資金なし・送信なし・鍵なし。
まねた相手（wiki status/markets.json の aave_auto_bsc_0xcb0620。12-17 の 24 時間で清算 3 件・清算者 3 人・プラスの合計 13.35 ドル。
数字はサーバーの u_liq_missed が受領書から出したもので、私はこの作業場からチェーンを読めていない）：
  1. 契約 0xb5371bbee27bc185c1666c332a0e1c8bdba44620（送信者 0x63f24d2f60b57da7bf0b73e9612ff4539b958e38、関数 0x52fedb16）。
     Morpho（bsc、0x8f73b65b4caaf64fba2af91cc5d4a2a1318e5d8c）のフラッシュローン → liquidationCall（担保 0x8ac76a51…580d・借入も同じ 0x8ac76a51…580d、
     返済 約 178.36）→ 残りの一部を集中流動性のプール 0xf2688fb5…12c4 で WBNB に替える。純益 +12.81 ドル。
     証拠の取引 0x0fdd82cf6764a565e33f208e99e1049acabcf013946f0103cf24af05538e460f（ブロック 139813975）。
     notes/earners/2026-12-17-bsc-aave-0xb5371bbe-0x1e07dce9-0x0189347e.md（同じ契約が隣の Aave v3 でも Morpho フラッシュで +26.85 ドル）。
  2. 契約 0xec647e189d3ec3390d858cd1f9bb59fb9cc28583（関数 0xc46b30bc、フラッシュ無し、プール 0xf66a930e…9b0d → 0x0f3ada81…98f0 の 2 段）。+0.53 ドル・同じブロック。
     証拠の取引 0xd7a86eeb06d90c1034ac48f96ecdf06ad331f2e1e944c0b17f32a7bc3c558ce0。notes/earners/2026-12-17-bsc-aave-0xec647e18.md。
  3. 契約 0x1d6f76b36199936f2e45ea18d62fcca5df7c18ed（関数 0xccc8d3d1、フラッシュ無し、プール 0xbf72b648…b1d6）。+0.0006 ドル・300 秒より後。
     証拠の取引 0x33cf31288153771cef5dbbde2376599c51e78169611ae7ad97c8923137d195ff。
重複なし：このプール（0xcb0620…）を試算する単位は無い（本番 liq_flash_l2 と liq_paper_aave の bsc は隣の Aave v3 本家 0x6807dc92…、
  u_liq_missed は取られた清算を数えるだけ。fb_liq_aavefork_* は Arbitrum・Polygon・HyperEVM の別のプール）。
やること（1 回 = 60 秒ごと）：
  1. プールの getReservesList()・オラクル・各資産の aToken／借入トークンを読む（読めなければ fail_kind の market_config_bad で止まる）。
  2. 相手が換金に使ったプールの factory()・token0()・token1()・fee() を読み、同じ取引所（工場）と同じプールをルート探しに使う
     （bsc の取引所のアドレスを私は確かめられないので、相手の証拠のプールからオンチェーンで引く）。
  3. Borrow・Repay・LiquidationCall のログで借り手を集める（新しい側へ進む＋古い側へ少しずつさかのぼる。相手が清算した借り手は最初から入れておく）。
  4. getUserAccountData で healthFactor < 1 の借り手を見つけ、借入が最大の資産・担保が最大の資産を選ぶ。
  5. AaveForkLiquidator（この単位の live の Contract.sol、未デプロイ）の実行後バイトコードを state override で仮のアドレスに置き、liquidate(...) を eth_call する。
     ＝ 借りる（Morpho → プール自身の順。Balancer は置かない）→ liquidationCall → プール直で換金 → 返す。
     契約は fb_liq_aavefork_arb のものに pancakeV3SwapCallback を 1 つ足しただけ（bsc の集中流動性プールは支払いの呼び戻しがこの名前のものがある）。
     戻り値（借入の資産で数えた利益）をプールのオラクル価格でドルにし、ガス代（見積もり × gasPrice）を引く。
  6. ガス後プラスなら sim_positive_step に数え（同じ借り手の同じ機会は 1 回だけ）、本番の依頼（intents）を出す。失敗は理由コード（fail_kind）で返す。
  7. 他人の清算（LiquidationCall）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。
片側だけの見積もりは est_net_usd に入れない（入れるのは 5 の試算がガス後プラスだったものだけ）。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して試算するだけ。
自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_aavefork_bsc_cb06"
CHAIN = "bsc"
RELAY = "http://127.0.0.1:8545/paper/bsc"

# ---------- 市場ごとの設定（このクラウドの作業場からはチェーンを読めないので、起動のたびにオンチェーンで確かめる） ----------
POOL = "0xcb0620b181140e57d1c0d8b724cde623ca963c8c"       # Aave v3 型フォークの貸し出しプール（markets.json の addr）
EARNER = "0xb5371bbee27bc185c1666c332a0e1c8bdba44620"     # 相手 1（清算人＝契約。Morpho のフラッシュ）
EARNER_SENDER = "0x63f24d2f60b57da7bf0b73e9612ff4539b958e38"
EARNER2 = "0xec647e189d3ec3390d858cd1f9bb59fb9cc28583"    # 相手 2（自己資金・2 段）
EARNER3 = "0x1d6f76b36199936f2e45ea18d62fcca5df7c18ed"    # 相手 3（自己資金・塵）
EARNERS = (EARNER, EARNER2, EARNER3)
EVIDENCE_TX = "0x0fdd82cf6764a565e33f208e99e1049acabcf013946f0103cf24af05538e460f"
EVIDENCE_COLL = "0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d"        # 相手 1・2 の例の担保（相手 1 は借入も同じ。稼ぎ手ノートでは USDC）
EVIDENCE_DEBT = "0xc5f0f7b66764f6ec8c8dff7ba683102295e16409"        # 相手 2・3 の例の借入（名前は未確認。換金の比からドルに近い通貨）
WNATIVE = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"    # WBNB（相手 3 の例の担保。稼ぎ手ノートの表記）
USDT = "0x55d398326f99059ff775485246999027b3197955"       # 稼ぎ手ノートの表記（相手 3 の換金の通貨）
EVIDENCE_ASSETS = (EVIDENCE_COLL, EVIDENCE_DEBT, WNATIVE)
# 相手が換金に使った集中流動性のプール（工場・通貨・手数料をここから読む。ルート探しで見つかるかも出す）。
# 前の 4 つはこの市場の 3 人、後ろの 3 つは同じ相手 1 が隣の Aave v3（bsc）の清算で使ったプール（稼ぎ手ノート）。
EVIDENCE_POOLS = ("0xf2688fb5b81049dfb7703ada5e770543770612c4", "0xf66a930ed3b004ba16ee11b3a9b142eaf2259b0d",
                  "0x0f3ada81a32d8a7233fe9b1d04f0a8231adb98f0", "0xbf72b6485e4b31601afe7b0a1210be2004d2b1d6",
                  "0x172fcd41e0913e95784454622d1c3724f546f849", "0x92b7807bf19b7dddf89b706143896d05228f3121",
                  "0x46cf1cf8c69595804ba91dfdd8d6b960c9b0a7c4")
SEED_USERS = ("0x0b094f12311c65019acdc03d88f7a478785787f9", "0x16ffb5b2694aed1137ab70d99733ff9d4ba2be84",
              "0x5b88b22d6ff0f4e3c6e1ce681b30886a7133e6a8")           # 相手が清算した借り手
MORPHO = "0x8f73b65b4caaf64fba2af91cc5d4a2a1318e5d8c"     # Morpho Blue（bsc）。相手 1 の証拠の取引の貸し手から写した。flashLoan は手数料なし（src 0）
ZERO = "0x" + "0" * 40
VAULT = ZERO                                              # Balancer v2 の Vault は置かない（bsc にあるか確かめられない。src 1 は使わない）
SRCS = (0, 2)                                             # 試す順（0 = Morpho、2 = プール自身の flashLoanSimple）
STABLES = (USDT,)                                         # 基準通貨の見分け用（オラクルの BASE_CURRENCY_UNIT が 8 桁ならドルと見るので、無くても動く）
MIDS = (WNATIVE, USDT, EVIDENCE_COLL)                     # 2 段のルートの中継に使う通貨
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ()                                         # 起動時に相手のプールの factory() から引く（state["venues"]）
V3_FEES = (100, 500, 2500, 3000, 10000)                   # これに相手のプールの fee() を足す
V2_FACTORIES = ()
MAX_FACTORIES = 4
NATIVE_USD_FALLBACK = 0.0    # オラクルにネイティブの価格が無いときの値（0 = 価格なしとして数えない）
NATIVE_MIN_USD = 0.2
L1_FEE_USD = 0.0             # bsc は L1 に載せる分が無い
LOG_CHUNK = 2000             # 1 回の eth_getLogs の幅（断られたら半分にする）
# さかのぼる上限。12-22 paper-judge：3,500,000 → 16,000,000。BNB チェーンは今 1 ブロック約 0.45 秒（実測 26,006 ブロック／3 時間 15 分）で、
# 前の値は約 18 日分しか無かった。12-20〜12-22 に他人が清算した 2 人（最後は 118 ドル）はどちらも「知らない借り手」だった
# 12-23：16,000,000 → 70,000,000。プールの借金 約 55.3 万ドルのうち、見えていたのは 約 8.2 万ドル（1,771 人）だけだった
BACK_MAX = 70_000_000        # 約 1 年

DRY_ADDR = "0x00000000000000000000000000000000000fb2ab"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 125
CHUNK_UP_OK = 40          # 12-22 meta（P136）：続けて 40 回読めたら幅を倍に戻す（前は一度縮むと 125 のまま戻らず、さかのぼりが 1 回 500 ブロックだった）
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 3            # 60 秒で約 80〜130 ブロック進む。1 回に最大 6,000 ブロックまで追いつく
BACK_CHUNKS = 4           # 古い側：1 回に 8,000 ブロックずつ（30 日分を約 7 時間で読み終える）
FWD_START = 2000
MAX_BORROWERS = 12000     # 12-23：3,000 → 12,000。毎回読むのは割れそうな人だけにした（前は 1,483 人の全員を毎回読んで 1 回 13.6 秒）
HEAVY_SEC = 20            # さかのぼりと、順ぐりの読み直しは 20 秒に 1 回
HEAVY_BUDGET_SEC = 5      # さかのぼりに使う時間の上限（1 回）
BACK_REST_SEC = 3 * 3600  # 古いログを「鍵が要る」と断られたら、さかのぼりを 3 時間休む（前は 20 秒ごとに聞き直して、約 3 時間で errors +208）
SWEEP_CHUNKS = 4          # 重い回に順に読む人数 ÷ MC_CHUNK
HOT_HF = 1.10             # これより低い人を毎回読む
HOT_N = 450
MC_CHUNK = 150
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 6
SIZES = ((1, 1), (1, 2), (1, 10))   # 返済額：借入の全部（上限を超えた分はプールが切り詰める）・半分・1 割
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない（相手 3 の例は返済 22 セントで +0.0006 ドル。まねる額ではない）
STEP_BUDGET_SEC = 40
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 1800
GAS_FALLBACK = 1_200_000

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
    if "archive requests require" in m or "personal token" in m or "only serves recent blocks" in m:
        # 12-30：「public endpoint only serves recent blocks (last 10000)」も同じ（古いログを持たない提供元）。前は見分けられず、
        # 休まずに毎回聞き直して errors に数えていた（30 分で 251 回のうち 111 回。本番 31 本の読みの失敗の全部）。
        # 12-24 earner-fable（meta P の依頼）：古いログを、鍵の無い提供元が「Archive requests require a personal token」と断る。
        # 単位の誤りではなく提供元の持ち物の話なので errors に数えない（rpc_ で始めない）。さかのぼりは BACK_REST_SEC 休む。
        return "provider_archive"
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
    """未デプロイの契約を仮のアドレスに置く state override（owner・pool・morpho・vault は slot 0〜3）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(POOL),
                                                      slot(2): word(MORPHO), slot(3): word(VAULT)}}}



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
    """借り手の建玉から（担保の資産, 借入の資産, 借入の量）を選ぶ。借入はドルで最大、担保はドルで最大。
    positions：[{"asset", "dec", "coll", "debt"}]"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), unit, base_usd)  # noqa: E731
    debts = [p for p in positions if p["debt"] > 0 and prices.get(p["asset"], 0) > 0]
    colls = [p for p in positions if p["coll"] > 0 and prices.get(p["asset"], 0) > 0]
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
    """相手が換金に使ったプールから、工場（取引所）・通貨の組・手数料を読む。→ {"factories", "fees", "pools": {"a|b": [pool]}}
    読めなかったプールは飛ばす（何も読めなければルートは見つからず sim_revert_route になる）。"""
    v = state.get("venues")
    if v and now - v.get("t", 0) < VENUES_TTL:
        return v
    calls = []
    for p in EVIDENCE_POOLS:
        calls += [(p, S_FACTORY), (p, S_TOKEN0), (p, S_TOKEN1), (p, S_FEE)]
    res = multicall(calls)
    facs, fees, pools = [], list(V3_FEES), {}
    for i, p in enumerate(EVIDENCE_POOLS):
        (okf, rf), (ok0, r0), (ok1, r1), (oke, re_) = res[4 * i:4 * i + 4]
        if not (ok0 and ok1 and len(r0) >= 32 and len(r1) >= 32):
            continue
        t0, t1 = word_addr(r0[:32]), word_addr(r1[:32])
        if t0 == ZERO or t1 == ZERO or t0 == t1:
            continue
        pools.setdefault(pair_key(t0, t1), []).append(p)
        if okf and len(rf) >= 32 and word_addr(rf[:32]) != ZERO and word_addr(rf[:32]) not in facs:
            facs.append(word_addr(rf[:32]))
        if oke and len(re_) >= 32 and 0 < word_int(re_) < 1_000_000 and word_int(re_) not in fees:
            fees.append(word_int(re_))
    v = {"t": now, "factories": facs[:MAX_FACTORIES], "fees": fees[:8], "pools": pools}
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
    for fac in V2_FACTORIES:
        out.append((fac, S_PAIR + ab, 3))
    return out


def direct_pools(a, b, venues=None):
    """a と b の直のプール [(pool, kind)]。b の残高が多い順（深いプールから試す）。相手が使ったプールは必ず候補に入れる。"""
    seen, out = set(), []
    for p in (venues or {}).get("pools", {}).get(pair_key(a, b), []):
        seen.add(p)
        out.append((p, 0))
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
    r = find_routes(coll, debt, load_venues(state, now))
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
    heavy = heavy_due(state)
    resting = back_t < state.get("back_rest_until", 0)      # 古いログを断られた後は休む（新しい側と清算の見張りは続ける）
    for _ in range(BACK_CHUNKS if heavy and not resting else 0):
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
            if rpc_kind(e) == "provider_archive":
                state["back_rest_until"] = time.time() + BACK_REST_SEC
                state["back_rest_n"] = state.get("back_rest_n", 0) + 1
            break
        state.pop("back_rest_until", None)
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


ECON = {}      # この回の値段（step が入れる）：試算の利益とガス代を同じドルで比べるため


def by_net(oks, pair):
    """通った試算の中から、ガス代の後の額がいちばん大きいものを選ぶ。1 位との差がガス代の見込みより小さい相手だけ、ガスを見積もって比べる。"""
    oks = sorted(oks, key=lambda x: -x["profit"])
    if len(oks) < 2 or not (ECON.get("prices") or {}).get(pair["debt"]):      # 借入の値段が無ければ、ガス代と比べられない
        return oks[0] if oks else None

    def usd(x):
        return value_usd(x["profit"], pair["debt_dec"], ECON["prices"].get(pair["debt"], 0), ECON["unit"], ECON["base"])
    room = GAS_FALLBACK * ECON["gas"] / 1e18 * ECON["native"]
    near = [x for x in oks if usd(oks[0]) - usd(x) < room][:3]
    if len(near) < 2:
        return oks[0]
    return max(near, key=lambda x: net_usd(usd(x), gas_of(x["data"])[0], ECON["gas"], ECON["native"])[1])


def simulate(state, user, pair, now, deadline, reverts):
    """本番と同じ取引を eth_call。→ ガス代の後でいちばん良い {src, route, amount, profit, data}（全部リバートなら None）。
    最初に通った貸し手で打ち切らず、良い 2 本の道をほかの貸し手でも試す（手数料と借りられる額が貸し手で違う）。"""
    routes = routes_for(state, pair["coll"], pair["debt"], now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    oks, override = [], dry_override()
    for src in SRCS:
        top = sorted(oks, key=lambda x: -x["profit"])
        plan = [(r, pair["amount"] * num // den) for r in routes for num, den in SIZES]
        if top:
            other = next((x for x in top if x["route"] != top[0]["route"]), None)
            plan = [(x["route"], x["amount"]) for x in (top[0], other) if x]
        for route, amount in plan:
            if time.time() > deadline:
                return by_net(oks, pair)
            if amount <= 0:
                continue
            data = liq_data(src, pair["coll"], pair["debt"], user, amount, route)
            try:
                profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override))[0]
            except Exception as e:  # noqa: BLE001
                reverts.append(classify_revert(e))
                continue
            oks.append({"src": src, "route": route, "amount": amount, "profit": profit, "data": data})
    return by_net(oks, pair)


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
RACE_TRIES = 5               # 12-27：送信者を読めなかった清算を、聞き直す回数


def ours(tx):
    """その清算はうちの取引か（from がうちの送信者）。読めなければ None。"""
    try:
        who = (rpc("eth_getTransactionByHash", [tx]) or {}).get("from")
    except Exception:  # noqa: BLE001
        return None
    return who.lower() == OUR_SENDER if who else None


def judge_races(state, fresh, known_before, res):
    """チェーンに載った清算と見比べる：won_race（うちの取引が着地した）・lost_race（知っていた人をほかに取られた）・unknown（知らなかった人）。
    sim_first は、清算より前のブロックで試算がプラスだった数。先に試算できただけでは勝ちと数えない（12-25 まではこれを won_race と数えていた）。
    12-27：先に試算できていた清算の送信者をまだ読めなければ、負けと決めずに race_wait に残し、次の回に聞き直す（RACE_TRIES 回読めなければ unknown）。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0, "sim_first": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    cum = state.setdefault("race_cum", dict(race))
    if "sim_first" not in cum:
        old = cum.get("won_race", 0)
        cum.update({"won_race": 0, "lost_race": cum.get("lost_race", 0) + old, "sim_first": old})
    wait, later = state.get("race_wait") or [], []
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep = eps.get(lq["user"])
        if ep and lq["block"] > ep["block"]:
            race["sim_first"] += 1
            wait.append({"user": lq["user"], "our_block": ep["block"], "their_block": lq["block"], "their_tx": lq["tx"],
                         "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"]})
            eps.pop(lq["user"], None)
        elif lq["user"] in known_before:
            race["lost_race"] += 1
            fail(res, "race_lost")
        else:
            race["unknown"] += 1
    for w in wait:
        mine, n = ours(w["their_tx"]), w.pop("n", 0) + 1
        if mine is None and n < RACE_TRIES and len(later) < 10:
            later.append({**w, "n": n})
            continue
        out = "unknown" if mine is None else "won_race" if mine else "lost_race"
        race[out] += 1
        if out == "lost_race":
            fail(res, "race_lost")
        state["races"] = ((state.get("races") or []) + [{**w, "out": out}])[-10:]
    state["race_wait"] = later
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
        base_usd, native_usd = base_and_native(prices, state["unit"])
        gas_price = int(rpc("eth_gasPrice", []), 16)
        ECON.update(prices=prices, unit=state["unit"], base=base_usd, native=native_usd, gas=gas_price)
    cands, revert_detail, positive_now = [], {}, 0
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in bad_set}
    state["skip"] = skip
    # 12-27：建玉・値段・試算を「読めなかった」人は、長く休ませずに次の回の後ろへ回す（前は、建玉が読めない人が毎回先頭に戻って枠を埋め、値段が一度取れないと 6 時間、試算の通信が落ちると 30 分休んだ）
    retry = state["retry"] = {b: t for b, t in state.get("retry", {}).items() if b in bad_set}
    todo = sorted((x for x in bad if x[0] not in skip), key=lambda x: retry.get(x[0], 0))[:MAX_CANDIDATES]
    # 12-19 23:00：試算の持ち時間は読み終わってから数える（読みが STEP_BUDGET_SEC を超えた回に、試算の前で時間切れになっていた。
    # fb_liq_aave2_poly_3f4a は 307 回で機会 0 だった。notes/fb/2026-12-19-2300-fix-sim-starved-by-reading.md）
    deadline = max(deadline, time.time() + 14)
    for user, _debt_base, hf in todo:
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
            fail(res, "dust_skipped")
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
        "head": head, "reserves": len(state["reserves"]), "base_unit": str(state["unit"]),
        "borrowers": len(state.get("borrowers", {})), "unhealthy_accounts": len(bad), "skipped_accounts": len(bad) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "back_rest_until": int(state.get("back_rest_until", 0)), "back_rest_n": state.get("back_rest_n", 0),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "race_examples": state.get("races", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "evidence_assets_listed": [a for a in EVIDENCE_ASSETS if a in state["reserves"]],
        "evidence_pools_found": [p for p in EVIDENCE_POOLS if p in found],
        "venue_factories": (state.get("venues") or {}).get("factories", []),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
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
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100a6575f3560e01c80638da5cb5b1161006e5780638da5cb5b14610138578063c5f40d4d1461014a578063d8fbc8331461016b578063f04f27071461017e578063fa461e33146100fd578063fbfa77cf14610191575f80fd5b806316f0115b146100aa5780631b11d0ff146100da57806323a69e75146100fd57806331f57072146101125780637a4e4ecf14610125575b5f80fd5b6001546100bd906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100ed6100e8366004611350565b6101a4565b60405190151581526020016100d1565b61011061010b3660046113c7565b6102a2565b005b610110610120366004611416565b610322565b61011061013336600461145e565b6103bf565b5f546100bd906001600160a01b031681565b61015d610158366004611496565b610404565b6040519081526020016100d1565b6002546100bd906001600160a01b031681565b61011061018c3660046116c9565b6108f3565b6003546100bd906001600160a01b031681565b6001545f906001600160a01b0316331415806101c957506001600160a01b0384163014155b806101d75750600454600114155b156101f557604051630d84beff60e31b815260040160405180910390fd5b5f61023f8761020488826117df565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a0e92505050565b9050876001600160a01b0316816001600160a01b03161461027357604051630d84beff60e31b815260040160405180910390fd5b6001546102949089906001600160a01b031661028f898b6117df565b610c4a565b506001979650505050505050565b6005546001600160a01b0316331415806102c557506005546001600160a01b0316155b806102d35750600454600114155b156102f157604051630d84beff60e31b815260040160405180910390fd5b5f8085136102ff5783610301565b845b60065490915061031b906001600160a01b03163383610e1d565b5050505050565b6002546001600160a01b03163314158061033f5750600454600114155b1561035d57604051630d84beff60e31b815260040160405180910390fd5b5f61039e848585858080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a0e92505050565b6002549091506103b99082906001600160a01b031686610c4a565b50505050565b5f546001600160a01b031633146103e9576040516330cd747160e01b815260040160405180910390fd5b5f546104009083906001600160a01b031683610e1d565b5050565b5f80546001600160a01b0316331461042f576040516330cd747160e01b815260040160405180910390fd5b6004541561045057604051633ef3337560e01b815260040160405180910390fd5b60038311156104725760405163c4c321d160e01b815260040160405180910390fd5b82156104c6576001600160a01b038716848461048f6001826117f8565b81811061049e5761049e61180b565b90506060020160400160208101906104b6919061181f565b6001600160a01b031614156104dd565b866001600160a01b0316886001600160a01b031614155b156104fb5760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038916906370a0823190602401602060405180830381865afa158015610548573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061056c9190611841565b90505f8989898888604051602001610588959493929190611858565b60405160208183030381529060405290508a60ff165f03610632576002546001600160a01b03166105cc57604051637bbdd1c960e01b815260040160405180910390fd5b60025460405163701195a160e11b81526001600160a01b039091169063e0232b4290610600908c908b908690600401611941565b5f604051808303815f87803b158015610617575f80fd5b505af1158015610629573d5f803e3d5ffd5b505050506107c0565b8a60ff16600103610764576003546001600160a01b031661066657604051637bbdd1c960e01b815260040160405180910390fd5b6040805160018082528183019092525f916020808301908036833750506040805160018082528183019092529293505f929150602080830190803683370190505090508a825f815181106106bc576106bc61180b565b60200260200101906001600160a01b031690816001600160a01b03168152505088815f815181106106ef576106ef61180b565b6020908102919091010152600354604051632e1c224f60e11b81526001600160a01b0390911690635c38449e90610730903090869086908990600401611970565b5f604051808303815f87803b158015610747575f80fd5b505af1158015610759573d5f803e3d5ffd5b5050505050506107c0565b8a60ff166002036107a7576001546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c906106009030908d908c9087905f90600401611a15565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038b16906370a0823190602401602060405180830381865afa158015610804573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108289190611841565b9050828111610837575f610841565b61084183826117f8565b9350848410156108735760405163c7cdcdad60e01b815260048101859052602481018690526044015b60405180910390fd5b5f6004558015610894575f54610894908b906001600160a01b031683610e1d565b604080516001600160a01b038d811682528c81166020830152918101869052908a16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a250505098975050505050505050565b6003546001600160a01b0316331415806109105750600454600114155b8061091d57508351600114155b1561093b57604051630d84beff60e31b815260040160405180910390fd5b5f825f8151811061094e5761094e61180b565b6020026020010151845f815181106109685761096861180b565b602002602001015161097a91906117df565b90505f6109a1855f815181106109925761099261180b565b60200260200101518385610a0e565b9050855f815181106109b5576109b561180b565b60200260200101516001600160a01b0316816001600160a01b0316146109ee57604051630d84beff60e31b815260040160405180910390fd5b600354610a069082906001600160a01b031684610e1d565b505050505050565b5f805f606084806020019051810190610a279190611a5d565b6001549297509295509350909150610a4a9085906001600160a01b031689610c4a565b60015460405162a718a960e01b81526001600160a01b03858116600483015286811660248301528481166044830152606482018a90525f60848301529091169062a718a99060a4015f604051808303815f87803b158015610aa9575f80fd5b505af1158015610abb573d5f803e3d5ffd5b5050600154610ad792508691506001600160a01b03165f610c4a565b805115610baa576040516370a0823160e01b815230600482015283905f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610b24573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b489190611841565b90505f5b8351811015610ba657610b79848281518110610b6a57610b6a61180b565b60200260200101518484610ee2565b9150838181518110610b8d57610b8d61180b565b6020908102919091010151604001519250600101610b4c565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610bee573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c129190611841565b905086811015610c3f5760405163ba0e3cc360e01b8152600481018290526024810188905260440161086a565b505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610ca391611b6c565b5f604051808303815f865af19150503d805f8114610cdc576040519150601f19603f3d011682016040523d82523d5f602084013e610ce1565b606091505b5091509150811580610d0f5750805115801590610d0f575080806020019051810190610d0d9190611b87565b155b15610d2d57604051631fa04fcd60e11b815260040160405180910390fd5b825f03610d3b575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610d929190611b6c565b5f604051808303815f865af19150503d805f8114610dcb576040519150601f19603f3d011682016040523d82523d5f602084013e610dd0565b606091505b509092509050811580610dff5750805115801590610dff575080806020019051810190610dfd9190611b87565b155b1561031b57604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610e789190611b6c565b5f604051808303815f865af19150503d805f8114610eb1576040519150601f19603f3d011682016040523d82523d5f602084013e610eb6565b606091505b5091509150811580610dff5750805115801590610dff575080806020019051810190610dfd9190611b87565b5f811580610f055750826001600160a01b031684604001516001600160a01b0316145b15610f235760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610f6b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f8f9190611841565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f036110cb578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb08308387816110165773fffd8963efd1fc6a506488495d951d5263988d2561101d565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015611084573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110a89190611ba6565b5050600580546001600160a01b0319908116909155600680549091169055611274565b856020015160ff1660030361125b575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa15801561111b573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061113f9190611be3565b50915091505f808461116457826001600160701b0316846001600160701b0316611179565b836001600160701b0316836001600160701b03165b90925090505f61118b896103e5611c2f565b90508061119a846103e8611c2f565b6111a491906117df565b6111ae8383611c2f565b6111b89190611c46565b97506111c88a8c5f01518b610e1d565b5f80876111d657895f6111d9565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015611239575f80fd5b505af115801561124b573d5f803e3d5ffd5b5050505050505050505050611274565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa1580156112bc573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112e09190611841565b6112ea91906117f8565b9695505050505050565b6001600160a01b0381168114611308575f80fd5b50565b5f8083601f84011261131b575f80fd5b50813567ffffffffffffffff811115611332575f80fd5b602083019150836020828501011115611349575f80fd5b9250929050565b5f805f805f8060a08789031215611365575f80fd5b8635611370816112f4565b95506020870135945060408701359350606087013561138e816112f4565b9250608087013567ffffffffffffffff8111156113a9575f80fd5b6113b589828a0161130b565b979a9699509497509295939492505050565b5f805f80606085870312156113da575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156113fe575f80fd5b61140a8782880161130b565b95989497509550505050565b5f805f60408486031215611428575f80fd5b83359250602084013567ffffffffffffffff811115611445575f80fd5b6114518682870161130b565b9497909650939450505050565b5f806040838503121561146f575f80fd5b823561147a816112f4565b946020939093013593505050565b60ff81168114611308575f80fd5b5f805f805f805f8060e0898b0312156114ad575f80fd5b88356114b881611488565b975060208901356114c8816112f4565b965060408901356114d8816112f4565b955060608901356114e8816112f4565b94506080890135935060a089013567ffffffffffffffff8082111561150b575f80fd5b818b0191508b601f83011261151e575f80fd5b81358181111561152c575f80fd5b8c6020606083028501011115611540575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff8111828210171561159757611597611560565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156115c6576115c6611560565b604052919050565b5f67ffffffffffffffff8211156115e7576115e7611560565b5060051b60200190565b5f82601f830112611600575f80fd5b81356020611615611610836115ce565b61159d565b8083825260208201915060208460051b870101935086841115611636575f80fd5b602086015b84811015611652578035835291830191830161163b565b509695505050505050565b5f82601f83011261166c575f80fd5b813567ffffffffffffffff81111561168657611686611560565b611699601f8201601f191660200161159d565b8181528460208386010111156116ad575f80fd5b816020850160208301375f918101602001919091529392505050565b5f805f80608085870312156116dc575f80fd5b843567ffffffffffffffff808211156116f3575f80fd5b818701915087601f830112611706575f80fd5b81356020611716611610836115ce565b82815260059290921b8401810191818101908b841115611734575f80fd5b948201945b8386101561175b57853561174c816112f4565b82529482019490820190611739565b98505088013592505080821115611770575f80fd5b61177c888389016115f1565b94506040870135915080821115611791575f80fd5b61179d888389016115f1565b935060608701359150808211156117b2575f80fd5b506117bf8782880161165d565b91505092959194509250565b634e487b7160e01b5f52601160045260245ffd5b808201808211156117f2576117f26117cb565b92915050565b818103818111156117f2576117f26117cb565b634e487b7160e01b5f52603260045260245ffd5b5f6020828403121561182f575f80fd5b813561183a816112f4565b9392505050565b5f60208284031215611851575f80fd5b5051919050565b5f6080820160018060a01b03808916845260208189166020860152604082891660408701526060608060608801528488865260a0880190508995505f5b898110156118e35786356118a8816112f4565b86168252868501356118b981611488565b60ff1682860152868401356118cd816112f4565b8616828501529582019590820190600101611895565b509c9b505050505050505050505050565b5f5b8381101561190e5781810151838201526020016118f6565b50505f910152565b5f815180845261192d8160208601602086016118f4565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f6119676060830184611916565b95945050505050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b818110156119bd57855185168352948301949183019160010161199f565b505085810360408701528751808252908201935091508087015f5b838110156119f4578151855293820193908201906001016119d8565b505050508281036060840152611a0a8185611916565b979650505050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611a4790830185611916565b905061ffff831660808301529695505050505050565b5f805f8060808587031215611a70575f80fd5b8451611a7b816112f4565b80945050602080860151611a8e816112f4565b80945050604080870151611aa1816112f4565b8094505060608088015167ffffffffffffffff811115611abf575f80fd5b8801601f81018a13611acf575f80fd5b8051611add611610826115ce565b81815260609091028201850190858101908c831115611afa575f80fd5b928601925b82841015611b5b5784848e031215611b15575f80fd5b611b1d611574565b8451611b28816112f4565b815284880151611b3781611488565b8189015284870151611b48816112f4565b8188015282529284019290860190611aff565b999c989b5096995050505050505050565b5f8251611b7d8184602087016118f4565b9190910192915050565b5f60208284031215611b97575f80fd5b8151801515811461183a575f80fd5b5f8060408385031215611bb7575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611bde575f80fd5b919050565b5f805f60608486031215611bf5575f80fd5b611bfe84611bc8565b9250611c0c60208501611bc8565b9150604084015163ffffffff81168114611c24575f80fd5b809150509250925092565b80820281158282048414176117f2576117f26117cb565b5f82611c6057634e487b7160e01b5f52601260045260245ffd5b50049056fea26469706673582212201c841627a7f4240ef56272b64a223da30d29a7b7c803abb201af9ac90b07f6d464736f6c63430008180033"

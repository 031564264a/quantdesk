"""fb_liq_aave2_poly_3f4a：Polygon の Aave v2（LendingPool 0x8dFf5E27…0fcf）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：builder-pc（2026-12-19。12-17 の fb_liq_aave2_polygon を写して直したもの）。実資金なし・送信なし・鍵なし。
この単位でまねる相手（wiki status/markets.json 12-19 17:46 JST 版の aave2_polygon。サーバーの u_liq_missed が受領書から出した値）：
  0. 清算人 0x3f4a1a5a1a5ca6bc35aeef99112056182c36945b（契約も同じ・関数 0x0605eb0b、送り主 0x256a80940296ccfcc1599e819735cbdaf06e231d）。
     Balancer の Vault のフラッシュ → liquidationCall（担保 WETH・借入 WETH を 1.041865、借り手 0x2f182ee2…541a、換金なし）。
     純益 +79.29 ドル・同じブロック。証拠の取引 0xd3aa1ccd8cc6a8dd83002a39738fdd88d917519d9c0c1e30421c8d40c7aeeb61（ブロック 99289978）。
     notes/earners/polygon-0x3f4a1a5a.md。何ブロック前から取れたかは未確認（RPC の依頼 fb-20261219-1810-aave2-poly-3f4a-race）。
写し元との違い（写し元は 1,899 回で機会 0・errors 930：成績表 12-19 の last_error が out of gas、logs_fwd が invalid block range）：
  - eth_call にガス上限を付け、まとめ読みは 30 件ずつ（out of gas なら半分に割ってやり直す）。
  - 借り手全員（3,686 人）を毎回読まない。健全度 1.1 以下は毎回、残りは 1 回 240 人ずつ順番に読む。塵で飛ばしている人は読み直さない。
  - ログは先頭から 30 ブロック手前まで。「範囲が先頭を超える」は失敗に数えず次の回に読む。
以下は写し元の説明（同じ市場のほかの相手）：
まねた相手（wiki status/markets.json の aave2_polygon。12-17 の 24 時間で清算 4 件・清算者 3 人・プラスの合計 17.95 ドル・最大 15.96 ドル。
数字はサーバーの u_liq_missed が受領書から出したもので、私はこの作業場からチェーンを読めていない）：
  1. 清算人 0x5d294e2558f1c610a563a0ec03c2160e5c0de413（呼び出し先の契約 0xf18401443033029c04b9f30979f9f422d973a5c2、関数 0x00000000）。
     liquidationCall（担保 USDC.e・借入 USDT）→ Uniswap v3 のプール 0xdac8a8e6…255d で換金。純益 15.9578 ドル・同じブロック。
     証拠の取引 0xe16912ce5f7c5364ebbf62db0b873d9675eff511c1fe471f3949a3e43b8333e9（ブロック 99173189）。
     もう 1 件：担保 DAI・借入 USDT、純益 1.9713 ドル。証拠 0xaf6b295bc5ce6cc74a7b460b7c8d3886b05be29595f7e8ef69228d58a27ebd5a。
     notes/earners/polygon-0x5d294e25.md。
  2. 清算人 0x71018de060ae368ec4f20e3ebfa208f582f972cd（関数 0x8e1d430b）。Morpho（0x1bf0c254…5f67）のフラッシュローン → liquidationCall
     （担保 WPOL・借入 WPOL、換金なし）。純益 0.0166 ドル。証拠 0x98656a6a92fa289aa402a1cac866d0a1c8cd3c9b2c6dfcf1dc17b04adc82c0da。
     notes/earners/polygon-0x71018de0.md。
  3. 清算人 0x626c36682792ecbbbe25eabd13f8a825bf098292（関数 0x00841cd5）。Balancer の Vault のフラッシュローン → liquidationCall。
     −0.0203 ドル（＝小さすぎると赤字、という見本）。証拠 0x03ab73e5ec13ca30edfc3823fc1863eeac7d800f4b187ffe246c957d6bbfda6e。
     notes/earners/polygon-0x626c3668.md。
重複なし：本番の liq_flash_l2 が見ているのは Aave v3（0x794a61…）で、v2 のこのプールを試算する単位は無い（u_liq_missed は数えるだけ）。
やること（1 回 = 30 秒ごと。相手は同じブロックで取るので、遅い分は lost_race として数字に出す）：
  1. プールの getReservesList()・オラクル（v2 は ETH 建て・18 桁）・各資産の aToken／借入トークンを読む（読めなければ market_config_bad）。
  2. Borrow・Repay・LiquidationCall のログで借り手を集める（新しい側へ進む＋古い側へ少しずつさかのぼる。相手が清算した借り手は最初から入れておく）。
     v2 は新しい借入が少ないので、Repay（返済した人＝借りている人）も読む。
  3. getUserAccountData で healthFactor < 1 の借り手を見つけ、借入が最大の資産・担保が最大の資産を選ぶ。
  4. AaveForkLiquidator（live/Contract.sol、未デプロイ。fb_liq_aavefork_arb と同じ中身）の実行後バイトコードを state override で仮のアドレスに置き、
     liquidate(...) を eth_call する。＝ 借りる（Morpho → Balancer の順。v2 のプールに flashLoanSimple は無い）→ liquidationCall →
     プール直で換金（Uniswap v3・QuickSwap v2・Sushi v2）→ 返す、の全部を 1 回で試算。
     戻り値（借入の資産で数えた利益）をオラクル価格でドルにし、ガス代（見積もり × gasPrice）を引く。
  5. ガス後プラスなら sim_positive_step に数え（同じ借り手の同じ機会は 1 回だけ）、本番の依頼（intents）を出す。失敗は理由コード（fail_kind）で返す。
  6. 他人の清算（LiquidationCall）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。
片側だけの見積もりは est_net_usd に入れない（入れるのは 4 の試算がガス後プラスだったものだけ）。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して試算するだけ。
自己完結（他の bot を import しない）。
"""
import json
import time

from concurrent.futures import ThreadPoolExecutor

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aave2_poly_3f4a"
CHAIN = "polygon"
RELAY = "http://127.0.0.1:8545/paper/polygon"

# ---------- 市場ごとの設定（このクラウドの作業場からはチェーンを読めないので、起動のたびにオンチェーンで確かめる） ----------
POOL = "0x8dFf5E27EA6b7AC08EbFdf9eB090F32ee9a30fcf"       # Aave v2 の LendingPool（markets.json の addr）
EARNER = "0x5d294e2558f1c610a563a0ec03c2160e5c0de413"
EARNER2 = "0x71018de060ae368ec4f20e3ebfa208f582f972cd"
EARNER3 = "0x626c36682792ecbbbe25eabd13f8a825bf098292"
EARNER0 = "0x3f4a1a5a1a5ca6bc35aeef99112056182c36945b"    # この単位でまねる相手（Balancer のフラッシュ・WETH/WETH・+79.29 ドル）
EVIDENCE_TX0 = "0xd3aa1ccd8cc6a8dd83002a39738fdd88d917519d9c0c1e30421c8d40c7aeeb61"
EARNERS = (EARNER0, EARNER, EARNER2, EARNER3)
EVIDENCE_TX = "0xe16912ce5f7c5364ebbf62db0b873d9675eff511c1fe471f3949a3e43b8333e9"
EVIDENCE_POOLS = ("0xdac8a8e6dbf8c690ec6815e0ff03491b2770255d",)     # 相手が換金に使った v3 のプール（ルート探しで見つかるかを出す）
SEED_USERS = ("0x4da0689fa798ada8cbb32d8abe5450d145808785", "0x95b1c1bb77e185ddedecfa1bef0c73c5d176ad25",
              "0xf1ea179be0e00834179367b533fe35423a4a0358", "0x2f182ee28bf649d0a23a30ffceb99b0501ad541a")           # 相手が清算した借り手
MORPHO = "0x1bF0c2541F820E775182832f06c0B7Fc27A25f67"     # Morpho Blue（Polygon）。flashLoan は手数料なし（src 0）。相手 2 が使った貸し手
VAULT = "0xBA12222222228d8Ba445958a75a0704d566BF2C8"      # Balancer v2 の Vault（src 1）。相手 3 が使った貸し手
SRCS = (0, 1)                                             # 試す順（v2 のプールに flashLoanSimple は無いので src 2 は使わない）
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

DRY_ADDR = "0x00000000000000000000000000000000000fb2a6"    # 仮の置き場所（契約は未デプロイ）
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
SIM_GAS = 3_000_000       # 試算 1 回のガス上限（フラッシュ＋清算＋換金 2 段で 150 万前後）
NEAR_HF = 11 * 10 ** 17   # 健全度がこれ以下の借り手は毎回読む
REST_PER_RUN = 90         # それ以外は 1 回にこの人数ずつ順番に読む。12-19 23:00：240 → 90（1 回 35〜57 秒・間隔 30 秒で、読みだけで持ち時間を使い切っていた。2,245 人で約 25 回で一巡）
VERY_NEAR_HF = 103 * 10 ** 16   # これ以下は毎回、これより上で NEAR_HF 以下は順番読みと同じ回だけ（12-23：498 人を毎回読んで 13.57 秒かかっていた）
OFTEN_DEBT_USD = 2.0
MC_PAR = 4                # まとめ読みを同時に出す本数。12-23 13:00：694 人を 30 人ずつ順番に読んで 8.48 秒かかっていた
REST_EVERY_SEC = 20       # 12-23：順番読みは 20 秒に 1 回（前は毎回で、口座の読みに 1 回 10.05 秒かかっていた）。ほかの回は割れそうな人だけ
WATCH_HF, WATCH_DEBT_USD, WATCH_MAX = 105 * 10 ** 16, 5.0, 120
HF_CAP = 10 ** 20         # 借入なしの健全度（2^256−1）は state に入れない
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 6
SIZES = ((1, 1), (1, 2), (1, 10))   # 返済額：借入の全部（上限＝半分を超えた分はプールが切り詰める）・半分・1 割
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない（相手 3 は小口で赤字だった）
STEP_BUDGET_SEC = 22
# 12-19 23:00：試算の持ち時間は「読み終わってから」数える。前は回の始めから 22 秒で、読み（ログ＋借り手 431 人）に 35〜57 秒かかるので、
# 試算の前に必ず時間切れ（budget_cut）になっていた：307 回で機会 0・dust_skipped 3・no_opportunity 114（残りの約 190 回は試算に届かず）
CAND_BUDGET_SEC = 14
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 1800
GAS_FALLBACK = 1_200_000

SESSION = requests.Session()
MC_POOL = ThreadPoolExecutor(max_workers=MC_PAR)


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


def call(to, data, frm=None, override=None, gas=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    if gas:
        tx["gas"] = hex(gas)
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + ([override] if override else []))[2:])


def multicall(calls):
    parts = [[(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]] for i in range(0, len(calls), MC_CHUNK)]
    if len(parts) < 2:
        return _multicall_part(parts[0]) if parts else []
    return [x for r in MC_POOL.map(_multicall_part, parts) for x in r]      # 並びは順番に読んだ時と同じ。1 つでも失敗すれば今までどおり例外


def _multicall_part(part):
    """ガス上限つきのまとめ読み。out of gas なら半分に割ってやり直す（1 件でも足りなければ失敗として返す）。"""
    try:
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), gas=MC_GAS)
    except RpcError as e:
        if "out of gas" not in str(e).lower() and "gas" not in str(e.data).lower():
            raise
        if len(part) == 1:
            return [(False, b"")]
        mid = len(part) // 2
        return _multicall_part(part[:mid]) + _multicall_part(part[mid:])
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
    """担保の資産 → 借入の資産のルート候補。直のプール、そのあと中継の通貨 経由の 2 段。"""
    if coll.lower() == debt.lower():
        return [[]]
    routes = [[[p, k, debt]] for p, k in direct_pools(coll, debt)][:4]
    for mid in (m.lower() for m in MIDS):
        if mid in (coll.lower(), debt.lower()):
            continue
        first = direct_pools(coll, mid)
        second = direct_pools(mid, debt) if first else []
        if first and second:
            routes.append([[first[0][0], first[0][1], mid], [second[0][0], second[0][1], debt]])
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
    if not due:      # 12-23 13:00：借入 2 ドル未満の人（1 回の利益が 0.1 ドルほどまで）は 20 秒に 1 回の回で読む
        often = int(state.get("unit", 0) * OFTEN_DEBT_USD / bu) if bu > 0 else 0
        near = [b for b in near if hfm[b][1] <= VERY_NEAR_HF and hfm[b][0] >= often]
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
    # 12-23：値段の更新の後ろに並ぶ見張り（live/bots/liq_flash_l2/follow_v2.py、計測だけ）に渡す借り手。借入の大きい順
    least = int(unit * WATCH_DEBT_USD / bu) if bu > 0 else 0
    w = [b for b in bs if least and b in hfm and hfm[b][0] >= least and 10 ** 18 <= hfm[b][1] <= WATCH_HF]
    state["watch"] = sorted(w, key=lambda b: -hfm[b][0])[:WATCH_MAX]
    out = [(b, hfm[b][0], hfm[b][1]) for b in bs if b in hfm and hfm[b][0] > 0 and 0 < hfm[b][1] < 10 ** 18]
    return sorted(out, key=lambda x: -x[1])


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
                    profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override, gas=SIM_GAS))[0]
                except Exception as e:  # noqa: BLE001
                    reverts.append(classify_revert(e))
                    continue
                if best is None or profit > best["profit"]:
                    best = {"src": src, "route": route, "amount": amount, "profit": profit, "data": data}
        if best is not None:
            break
    return best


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
    if fast_intents(state, res, t0):
        return              # 依頼を出した回は読みに行かない（回を数秒で終えて、依頼が新しいうちに送る係に見せる）
    known_before = set(state.get("borrowers", {}))
    fresh = scan(state, head, res)
    race = judge_races(state, fresh, known_before, res)
    t_read = time.time()
    bad = unhealthy(state)
    res["sec_parts"] = {"scan": round(t_read - t0, 2), "accounts": round(time.time() - t_read, 2)}
    eps = state.setdefault("episodes", {})
    bad_set = {b for b, _, _ in bad}
    for b in [b for b in eps if b not in bad_set]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    prices, base_usd, native_usd, gas_price = {}, 0.0, 0.0, 0
    if bad:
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
            fail(res, "price_unreliable")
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
            best = simulate(state, user, pair, t0, deadline, reverts)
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
            skip[user] = t0 + SKIP_FAIL_SEC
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
    state["misses"] = (state.get("misses") or [])[-8:] + [{**c, "reverts": dict(revert_detail)} for c in cands if c.get("result") != "sim_ok" or c.get("net_usd", 0) <= 0]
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
        "earner_seen": sum(by.get(e, 0) for e in EARNERS), "earner0_seen": by.get(EARNER0, 0),
        "read": state.get("read_stats"), "watch": state.get("watch") or [],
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


# AaveForkLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061009b575f3560e01c8063c5f40d4d11610063578063c5f40d4d1461012c578063d8fbc8331461014d578063f04f270714610160578063fa461e3314610173578063fbfa77cf14610186575f80fd5b806316f0115b1461009f5780631b11d0ff146100cf57806331f57072146100f25780637a4e4ecf146101075780638da5cb5b1461011a575b5f80fd5b6001546100b2906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100e26100dd366004611345565b610199565b60405190151581526020016100c6565b6101056101003660046113bc565b610297565b005b610105610115366004611404565b610334565b5f546100b2906001600160a01b031681565b61013f61013a36600461143c565b610379565b6040519081526020016100c6565b6002546100b2906001600160a01b031681565b61010561016e36600461166f565b610868565b610105610181366004611771565b610983565b6003546100b2906001600160a01b031681565b6001545f906001600160a01b0316331415806101be57506001600160a01b0384163014155b806101cc5750600454600114155b156101ea57604051630d84beff60e31b815260040160405180910390fd5b5f610234876101f988826117d4565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a0392505050565b9050876001600160a01b0316816001600160a01b03161461026857604051630d84beff60e31b815260040160405180910390fd5b6001546102899089906001600160a01b0316610284898b6117d4565b610c3f565b506001979650505050505050565b6002546001600160a01b0316331415806102b45750600454600114155b156102d257604051630d84beff60e31b815260040160405180910390fd5b5f610313848585858080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a0392505050565b60025490915061032e9082906001600160a01b031686610c3f565b50505050565b5f546001600160a01b0316331461035e576040516330cd747160e01b815260040160405180910390fd5b5f546103759083906001600160a01b031683610e12565b5050565b5f80546001600160a01b031633146103a4576040516330cd747160e01b815260040160405180910390fd5b600454156103c557604051633ef3337560e01b815260040160405180910390fd5b60038311156103e75760405163c4c321d160e01b815260040160405180910390fd5b821561043b576001600160a01b03871684846104046001826117ed565b81811061041357610413611800565b905060600201604001602081019061042b9190611814565b6001600160a01b03161415610452565b866001600160a01b0316886001600160a01b031614155b156104705760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038916906370a0823190602401602060405180830381865afa1580156104bd573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104e19190611836565b90505f89898988886040516020016104fd95949392919061184d565b60405160208183030381529060405290508a60ff165f036105a7576002546001600160a01b031661054157604051637bbdd1c960e01b815260040160405180910390fd5b60025460405163701195a160e11b81526001600160a01b039091169063e0232b4290610575908c908b908690600401611936565b5f604051808303815f87803b15801561058c575f80fd5b505af115801561059e573d5f803e3d5ffd5b50505050610735565b8a60ff166001036106d9576003546001600160a01b03166105db57604051637bbdd1c960e01b815260040160405180910390fd5b6040805160018082528183019092525f916020808301908036833750506040805160018082528183019092529293505f929150602080830190803683370190505090508a825f8151811061063157610631611800565b60200260200101906001600160a01b031690816001600160a01b03168152505088815f8151811061066457610664611800565b6020908102919091010152600354604051632e1c224f60e11b81526001600160a01b0390911690635c38449e906106a5903090869086908990600401611965565b5f604051808303815f87803b1580156106bc575f80fd5b505af11580156106ce573d5f803e3d5ffd5b505050505050610735565b8a60ff1660020361071c576001546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c906105759030908d908c9087905f90600401611a0a565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038b16906370a0823190602401602060405180830381865afa158015610779573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061079d9190611836565b90508281116107ac575f6107b6565b6107b683826117ed565b9350848410156107e85760405163c7cdcdad60e01b815260048101859052602481018690526044015b60405180910390fd5b5f6004558015610809575f54610809908b906001600160a01b031683610e12565b604080516001600160a01b038d811682528c81166020830152918101869052908a16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a250505098975050505050505050565b6003546001600160a01b0316331415806108855750600454600114155b8061089257508351600114155b156108b057604051630d84beff60e31b815260040160405180910390fd5b5f825f815181106108c3576108c3611800565b6020026020010151845f815181106108dd576108dd611800565b60200260200101516108ef91906117d4565b90505f610916855f8151811061090757610907611800565b60200260200101518385610a03565b9050855f8151811061092a5761092a611800565b60200260200101516001600160a01b0316816001600160a01b03161461096357604051630d84beff60e31b815260040160405180910390fd5b60035461097b9082906001600160a01b031684610e12565b505050505050565b6005546001600160a01b0316331415806109a657506005546001600160a01b0316155b806109b45750600454600114155b156109d257604051630d84beff60e31b815260040160405180910390fd5b5f8085136109e057836109e2565b845b6006549091506109fc906001600160a01b03163383610e12565b5050505050565b5f805f606084806020019051810190610a1c9190611a52565b6001549297509295509350909150610a3f9085906001600160a01b031689610c3f565b60015460405162a718a960e01b81526001600160a01b03858116600483015286811660248301528481166044830152606482018a90525f60848301529091169062a718a99060a4015f604051808303815f87803b158015610a9e575f80fd5b505af1158015610ab0573d5f803e3d5ffd5b5050600154610acc92508691506001600160a01b03165f610c3f565b805115610b9f576040516370a0823160e01b815230600482015283905f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610b19573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b3d9190611836565b90505f5b8351811015610b9b57610b6e848281518110610b5f57610b5f611800565b60200260200101518484610ed7565b9150838181518110610b8257610b82611800565b6020908102919091010151604001519250600101610b41565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610be3573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c079190611836565b905086811015610c345760405163ba0e3cc360e01b815260048101829052602481018890526044016107df565b505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610c9891611b61565b5f604051808303815f865af19150503d805f8114610cd1576040519150601f19603f3d011682016040523d82523d5f602084013e610cd6565b606091505b5091509150811580610d045750805115801590610d04575080806020019051810190610d029190611b7c565b155b15610d2257604051631fa04fcd60e11b815260040160405180910390fd5b825f03610d30575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610d879190611b61565b5f604051808303815f865af19150503d805f8114610dc0576040519150601f19603f3d011682016040523d82523d5f602084013e610dc5565b606091505b509092509050811580610df45750805115801590610df4575080806020019051810190610df29190611b7c565b155b156109fc57604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610e6d9190611b61565b5f604051808303815f865af19150503d805f8114610ea6576040519150601f19603f3d011682016040523d82523d5f602084013e610eab565b606091505b5091509150811580610df45750805115801590610df4575080806020019051810190610df29190611b7c565b5f811580610efa5750826001600160a01b031684604001516001600160a01b0316145b15610f185760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610f60573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f849190611836565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f036110c0578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb083083878161100b5773fffd8963efd1fc6a506488495d951d5263988d25611012565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015611079573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061109d9190611b9b565b5050600580546001600160a01b0319908116909155600680549091169055611269565b856020015160ff16600303611250575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015611110573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111349190611bd8565b50915091505f808461115957826001600160701b0316846001600160701b031661116e565b836001600160701b0316836001600160701b03165b90925090505f611180896103e5611c24565b90508061118f846103e8611c24565b61119991906117d4565b6111a38383611c24565b6111ad9190611c3b565b97506111bd8a8c5f01518b610e12565b5f80876111cb57895f6111ce565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b15801561122e575f80fd5b505af1158015611240573d5f803e3d5ffd5b5050505050505050505050611269565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa1580156112b1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112d59190611836565b6112df91906117ed565b9695505050505050565b6001600160a01b03811681146112fd575f80fd5b50565b5f8083601f840112611310575f80fd5b50813567ffffffffffffffff811115611327575f80fd5b60208301915083602082850101111561133e575f80fd5b9250929050565b5f805f805f8060a0878903121561135a575f80fd5b8635611365816112e9565b955060208701359450604087013593506060870135611383816112e9565b9250608087013567ffffffffffffffff81111561139e575f80fd5b6113aa89828a01611300565b979a9699509497509295939492505050565b5f805f604084860312156113ce575f80fd5b83359250602084013567ffffffffffffffff8111156113eb575f80fd5b6113f786828701611300565b9497909650939450505050565b5f8060408385031215611415575f80fd5b8235611420816112e9565b946020939093013593505050565b60ff811681146112fd575f80fd5b5f805f805f805f8060e0898b031215611453575f80fd5b883561145e8161142e565b9750602089013561146e816112e9565b9650604089013561147e816112e9565b9550606089013561148e816112e9565b94506080890135935060a089013567ffffffffffffffff808211156114b1575f80fd5b818b0191508b601f8301126114c4575f80fd5b8135818111156114d2575f80fd5b8c60206060830285010111156114e6575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff8111828210171561153d5761153d611506565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561156c5761156c611506565b604052919050565b5f67ffffffffffffffff82111561158d5761158d611506565b5060051b60200190565b5f82601f8301126115a6575f80fd5b813560206115bb6115b683611574565b611543565b8083825260208201915060208460051b8701019350868411156115dc575f80fd5b602086015b848110156115f857803583529183019183016115e1565b509695505050505050565b5f82601f830112611612575f80fd5b813567ffffffffffffffff81111561162c5761162c611506565b61163f601f8201601f1916602001611543565b818152846020838601011115611653575f80fd5b816020850160208301375f918101602001919091529392505050565b5f805f8060808587031215611682575f80fd5b843567ffffffffffffffff80821115611699575f80fd5b818701915087601f8301126116ac575f80fd5b813560206116bc6115b683611574565b82815260059290921b8401810191818101908b8411156116da575f80fd5b948201945b838610156117015785356116f2816112e9565b825294820194908201906116df565b98505088013592505080821115611716575f80fd5b61172288838901611597565b94506040870135915080821115611737575f80fd5b61174388838901611597565b93506060870135915080821115611758575f80fd5b5061176587828801611603565b91505092959194509250565b5f805f8060608587031215611784575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156117a8575f80fd5b6117b487828801611300565b95989497509550505050565b634e487b7160e01b5f52601160045260245ffd5b808201808211156117e7576117e76117c0565b92915050565b818103818111156117e7576117e76117c0565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611824575f80fd5b813561182f816112e9565b9392505050565b5f60208284031215611846575f80fd5b5051919050565b5f6080820160018060a01b03808916845260208189166020860152604082891660408701526060608060608801528488865260a0880190508995505f5b898110156118d857863561189d816112e9565b86168252868501356118ae8161142e565b60ff1682860152868401356118c2816112e9565b861682850152958201959082019060010161188a565b509c9b505050505050505050505050565b5f5b838110156119035781810151838201526020016118eb565b50505f910152565b5f81518084526119228160208601602086016118e9565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f61195c606083018461190b565b95945050505050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b818110156119b2578551851683529483019491830191600101611994565b505085810360408701528751808252908201935091508087015f5b838110156119e9578151855293820193908201906001016119cd565b5050505082810360608401526119ff818561190b565b979650505050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611a3c9083018561190b565b905061ffff831660808301529695505050505050565b5f805f8060808587031215611a65575f80fd5b8451611a70816112e9565b80945050602080860151611a83816112e9565b80945050604080870151611a96816112e9565b8094505060608088015167ffffffffffffffff811115611ab4575f80fd5b8801601f81018a13611ac4575f80fd5b8051611ad26115b682611574565b81815260609091028201850190858101908c831115611aef575f80fd5b928601925b82841015611b505784848e031215611b0a575f80fd5b611b1261151a565b8451611b1d816112e9565b815284880151611b2c8161142e565b8189015284870151611b3d816112e9565b8188015282529284019290860190611af4565b999c989b5096995050505050505050565b5f8251611b728184602087016118e9565b9190910192915050565b5f60208284031215611b8c575f80fd5b8151801515811461182f575f80fd5b5f8060408385031215611bac575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611bd3575f80fd5b919050565b5f805f60608486031215611bea575f80fd5b611bf384611bbd565b9250611c0160208501611bbd565b9150604084015163ffffffff81168114611c19575f80fd5b809150509250925092565b80820281158282048414176117e7576117e76117c0565b5f82611c5557634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220a4c0522d5521dc1f6d77aa43300e96be7cba43b8977a40a54eedd30637d0b77264736f6c63430008180033"

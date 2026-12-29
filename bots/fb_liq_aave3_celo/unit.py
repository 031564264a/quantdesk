"""fb_liq_aave3_celo：Celo の Aave v3（Pool 0x3E59A31363E2ad014dcbc521c4a0d5757d9f3402）の清算を、本番で送るのと同じ取引の
eth_call で試算する paper の単位（bots/fb_liq_aave3_linea の写し。契約 live/Contract.sol は 1 字も変えていない＝同じ sha。tests が確かめる）。

作り手：builder-fable-pc（Claude Fable 5.2、2026-12-24）。実資金なし・送信なし・鍵なし。
earner.md 0e（まねた型を同じ仕組みのある全部のチェーンに当てる）の 1 行：notes/coverage/type_by_chain.md「Aave V3｜Celo｜456,690 ドル｜無し」。
まねた相手（この Pool の LiquidationCall のログを tools/rpc_quick.py で読んで見つけた。ブロック 84,158,914〜86,138,913 の約 23 日に 10 件、全部がブロック 84399304〜84580148 ＝ 12-04〜12-06 の値下がり）：
  契約 0x6c341e1e5eb87ba8616ed2ef6f5f8c88bd75c3e6（10 件のうち少なくとも 4 件。送り主 0x06b62e02cad2c1099835fe48db609a675df84433）
  ほかの清算者：0x8457770cb8c7276b4f76b4d412159614a260424b・0x99baeb506ad7d544b00ea4e168dc1100417414bb・0xe50a01fc2d5cfd2ceb9cce11993fdec4848aa0a0・0x1103e5b875a921d925862be28760a6644f7dea34
証拠の取引（受領書を tools/rpc_quick.py で読んだ。12-24 18:55）：
  0x398d2a468ebd10d89bf7befd634b3e79cb5b55634c9daead616ede7be1356445（ブロック 84523788、status 1、ガス 529,966）
    借り手 0x8b3d54ee…、返済 5,882.833125 USD₮ → 担保 WETH 4.6123 → Uniswap v3 の WETH/USD₮ 0.01% のプール 0xf55791af で 6,176.125694 USD₮ に売る → 契約に +292.704285 USD₮。
    ガス 814.3 CELO（1 ガス 約 154 万 gwei の入札。ブロックの 2 番目）＝ 取り合いの入札がある。
  0x158b6fb50e3575d875ac16d69616b5a98cc28307f8575e02a8ce86072d37edfa（ブロック 84575406、担保 WETH・借入 USDC 1,228.82。受領書は未確認）
1 つ前のブロックでの再現（自分の契約を state override で置いて eth_call。ブロック 84523787）：同じ借り手・同じ返済・同じプールで **+290.351152 USD₮**（相手との差 2.35 はプール自身のフラッシュの手数料 0.05%）。
  4 分の 1 の返済なら +106.59、WETH → CELO → USD₮ の 2 段は +73.08。ガスの前・未実現・取り合いは入っていない。notes/fb/2026-12-24-1900-fb_liq_aave3_celo.md。
元の型の勝者（Linea）：0x7eaa6066b53bfc82ac878d414379759d42853888・0x4a289f0d20c9ffa3313643045de5bf9badeaf885（bots/fb_liq_aave3_linea の先頭）。
**est_net_usd は誰にも先を越されなければの額で、勝率は入っていない。** 相手はガスの入札で順番を取っている（利益の 1 割強を払った）。この単位の試算のガスは入札なしの値段なので、勝てるかは race_cum で測る。

期待値：ふだんの日は 0（直近 約 18 日は 0 件）。値下がりの日に 1 件 数ドル〜290 ドル × 数件（12-04〜12-06 に 10 件、返済は 4.6〜5,883 ドル）。借入の合計は約 45.7 万ドル。
うまくいっている印：reserves が 6、accounts_known が増える、evidence_pools_found に 0xf55791af が出る。割れた人が出たとき sim_positive_step が 1 以上で、依頼（intents）が出る（割れたままなら 30 秒おきに 10 回まで。依頼の数は機会の数ではない）。
だめな印：fail_kind に market_config_bad・rpc_range・rpc_denied が毎回。割れた人が居るのに sim_revert_route（売り場が見つからない）か sim_revert_swap だけが続く。清算が出たのに opportunities が 0。
待っている出来事：WETH・CELO の値下がりで健全度 1 を割る借り手。最後に起きたのはブロック 84580148（1 ブロック 1 秒で数えて 2026-12-06 の夕方 JST ごろ。取引 0xed0977b91f763189f5f6f5fd321aaf17f2f13a7a6b845cc916c71e6f410c90d4）。
  次は値下がり次第（時刻は決まっていない）。一度きり：いいえ。

Linea の単位と違う所：
  - 借り先：6 つの予約は全部、プール自身のフラッシュが許されている（設定の 63 ビット目が 1。12-24 に読んだ）。USDm は凍結中（新しい借入なし）。
  - 売り場：Uniswap v3（工場 0xAfE208a3、種類 0）と Ubeswap の v2 型（工場 0x62d5b84b、種類 3）。SyncSwap（種類 4）と int24 の工場は Celo に置いていない（契約の種類 4 は使わない）。
  - ネイティブの CELO は ERC20 の口（0x471ece37）をそのまま持つ。値段が約 0.05 ドルなので、読み違いの下限を 0.005 ドルにした。
  - 借入が USDm（cUSD）・EURm（cEUR）の清算は、利益がその通貨で残る。送る係の換金できるお金（CELO・WETH・USDC・USDT）に無いので、本番では送る係が止める（閉じ込めの守り）。paper では数える。
やること（1 回 = 30 秒ごと）：
  1. getReservesList()・オラクル・aToken／借入トークンを読む。
  2. Borrow・Repay・LiquidationCall のログで借り手を集める（新しい側へ進む＋古い側へさかのぼる）。
  3. 全員は 600 人ずつ順に、HF 1.10 未満・借金 50 ドル以上の人は毎回、getUserAccountData で読む。
  4. AaveForkLiquidator.liquidate(...) を eth_call で試算する：Pool 自身の flashLoanSimple → liquidationCall → 売る → 返す。
  5. ガス後プラスなら sim_positive_step（同じ借り手の同じ機会は 1 回だけ。依頼 intents は割れたままで試算がプラスの間、30 秒おきに 10 回まで）。
  6. 他人の清算と見比べて won_race / lost_race / unknown を数える。
他人の利益は est_net_usd に数えない。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
未確認：サーバーの中継（paper/celo）での動作と 1 回の時間、借り手の一覧（種なし。古い側へのさかのぼりが終わるまで、動きの無い借り手は見えない）、入札つきのガスでの採算、
  Ubeswap の手数料が 0.3% か（違えばその道の試算が取り消しになるだけ）、Pool の始まりのブロック。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aave3_celo"
CHAIN = "celo"
RELAY = "http://127.0.0.1:8545/paper/celo"

# ---------- 市場ごとの設定（2026-12-24 に tools/rpc_quick.py で Celo の公開ノードを読んで確かめた。起動のたびにオンチェーンでも確かめる） ----------
POOL = "0x3E59A31363E2ad014dcbc521c4a0d5757d9f3402"       # Aave v3（Celo）の Pool。getReservesList() = USDC・USD₮・EURm・USDm・CELO・WETH の 6 つ、FLASHLOAN_PREMIUM_TOTAL = 5
EARNERS = ("0x6c341e1e5eb87ba8616ed2ef6f5f8c88bd75c3e6", "0x8457770cb8c7276b4f76b4d412159614a260424b", "0x99baeb506ad7d544b00ea4e168dc1100417414bb", "0xe50a01fc2d5cfd2ceb9cce11993fdec4848aa0a0", "0x1103e5b875a921d925862be28760a6644f7dea34")   # この Pool の LiquidationCall の liquidator（12-04〜12-06 の 10 件）
EVIDENCE_TX = "0x398d2a468ebd10d89bf7befd634b3e79cb5b55634c9daead616ede7be1356445"
WNATIVE = "0x471ece3750da237f93b8e339c536989b8978a438"    # CELO（ネイティブと同じ通貨の ERC20 の口。symbol() = CELO・18 桁）
USDC = "0xceba9300f2b948710d2653dd7b07f33a8b32118c"       # USDC（symbol()・decimals() = 6 で確認）
USDT = "0x48065fbbe25f71c9282ddf5e1cd6d6a887483d5e"       # USD₮（symbol()・decimals() = 6 で確認）
WETH = "0xd221812de1bd094f35587ee8e174b07b6167d9af"       # WETH（symbol() で確認）
EVIDENCE_ASSETS = (WETH, USDT)                           # 相手の例の担保・借入
SEED_USERS = ()
USDM = "0x765de816845861e75a25fca122bb6898b8b1282a"       # USDm（前の名前は cUSD。symbol() = USDm・18 桁）
ZERO = "0x" + "0" * 40
AAVE = "0x0000000000000000000000000000000000000000"       # 別の Aave の Pool は使わない（清算するプール自身から借りる。src 2）
SRCS = (2,)                                               # 2 = 清算するプール自身の flashLoanSimple（手数料 0.05%。FLASHLOAN_PREMIUM_TOTAL = 5）
EVIDENCE_POOLS = ("0xf55791afbb35ad42984f18d6fe3e1ff73d81900c", "0x6cde5f5a192fbf3fd84df983aa6dc30dbd9f8fac",
                  "0x0d76866f78fcbca2730e60c5997d59d6ba585613", "0x1f18cd7d1c7ba0dbe3d9abe0d3ec84ce1ad10066")      # Uniswap v3（種類 0）：相手が売った WETH/USD₮ 0.01%（factory()・fee() = 100 で確認。USD₮ 約 3.9 万・WETH 約 70）、CELO/USD₮ 0.01%・CELO/WETH 0.3%・EURm/USDm 0.05%（工場の getPool が同じ番地を返した）
EVIDENCE_V2_POOLS = ()                                    # SyncSwap（種類 4）は Celo に置いていない
ALL_EVIDENCE_POOLS = EVIDENCE_POOLS + EVIDENCE_V2_POOLS
MORPHO = ZERO                                             # 使わない（src 0）
VAULT = ZERO                                              # 使わない（src 1）
STABLES = (USDC, USDT)                                    # 基準通貨の見分け用
MIDS = (WNATIVE, USDC, USDT, USDM)                        # 2 段のルートの中継に使う通貨
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ("0xafe208a311b21f13ef87e33a90049fc17a7acdec",)   # Uniswap v3（Celo）。getPool(CELO, USDC, 100/500/3000/10000)・(WETH, USDC, 3000)・(USD₮, USDC, 100) などが返る
V3_FEES = (100, 500, 2500, 3000, 10000)                   # これに相手のプールの fee() を足す
CL_FACTORY = ZERO                                         # 使わない
SYNC_FACTORY = ZERO                                       # 使わない
CL_TICKS = ()
V2_FACTORIES = ("0x62d5b84be28a183abb507e125b384122d2c25fae",)   # Ubeswap（v2 型、種類 3）。getPair(CELO, USDC) = 0xac7df226…、(CELO, USDm) = 0x1e593f1f…
MAX_FACTORIES = 4
NATIVE_USD_FALLBACK = 0.0    # オラクルにネイティブの価格が無いときの値（0 = 価格なしとして数えない）
NATIVE_MIN_USD = 0.005       # CELO の価格（12-22 は約 0.045 ドル）がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.001           # 相手の受領書の l1Fee は 0 だった。念のため 0.001 ドルを引く
LOG_CHUNK = 20000            # 1 回の eth_getLogs の幅（断られたら半分にする。公開ノードの上限は 100,000）
BACK_MAX = 60_000_000        # さかのぼる上限（1 ブロック 1 秒で約 1 年 11 か月。Pool の始まりより前まで。1 回 4 区間 = 8 万ブロックで約 6 時間の見込み）

SIM_GAS = 5_000_000          # 試算のガス上限（証拠の清算は 52 万〜87 万）
DRY_ADDR = "0x00000000000000000000000000000000000fb2ae"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 125
CHUNK_UP_OK = 40          # 古い側がこの回数続けて読めたら、縮んだ幅を 2 倍に戻す（12-25：fb_liq_aave3_main_eth で断り 3 回のあと 2,000 → 250 に縮んだまま、さかのぼりが 8 分の 1 の速さだった。P139 の写し）
SLOW_UP_OK = 4            # 時間切れで縮んだ時は、この回数で 2 倍に戻す（12-25：混雑の時間切れでも 40 回待つと、Ethereum で 2,000 → 500 に縮んだまま戻れなかった）
BACK_TIMEOUT = 10         # さかのぼりの 1 回の待ち（30 秒の時間切れの間、割れた人を見られない。時間切れでも幅を縮める）
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 3            # 1 回に最大 6,000 ブロックまで追いつく
BACK_CHUNKS = 4           # 古い側：1 回に 8,000 ブロックずつ
FWD_START = 20000
MAX_BORROWERS = 12000     # 毎回読むのは割れそうな人（hot）だけ。全員は少しずつ順に読む
MC_CHUNK = 100
SWEEP_CHUNKS = 6           # 1 回に順に読む人数 ÷ MC_CHUNK（12,000 人なら約 10 分で 1 周）
HOT_HF = 1.10              # これより低い人を毎回読む
HOT_N = 400
HOT_MIN_USD = 50.0         # これより小さい借金の人は毎回の枠に入れない
ASK_GAP, ASK_MAX = 30, 10  # 割れたままの人の依頼を出し直す間隔（秒）と、同じ機会の回数の上限（空振りのガス代を抑える）
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 8
# 返済額（借入に対する割合）。相手のプール（USDC 約 13 万ドル）は浅く、12-05 の最適は借金の 1〜5% が多い（小さい借金は全部）
SIZES = ((1, 1), (1, 2), (1, 5), (1, 10), (1, 20), (1, 40), (1, 80), (1, 160))
REFINE = ((3, 2), (3, 4))  # いちばん良い大きさの前後
PROBE = (1, 20)            # 道を比べるときの大きさ
PROBE2 = (1, 160)
TOP_ROUTES = 2
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない（相手の例は返済 2〜9.4 ドルで +0.02〜0.40 ドル）
HEAVY_BUDGET_SEC = 5      # さかのぼりに使う時間の上限（1 回）。越えたら残りは次の重い回に回す
# 前もって集めた借り手：無し（ログでさかのぼって集める。BACK_MAX までを 1 回 4 区間ずつ）
SEED_FROM, SEED_TO = 0, 0
SEED_HEX = """
"""
STEP_BUDGET_SEC = 24
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 25         # 売り場の値段が戻った瞬間に利益が出るので、次の回にはもう一度試す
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
S_CLPOOL = sel("getPool(address,address,int24)")
S_PAIR = sel("getPair(address,address)")
S_SYNCPOOL, S_RESERVES2 = sel("getPool(address,address)"), sel("getReserves()")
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
        time.sleep(0.2)          # 12-20：中継の接続切れは 1 回だけ新しい接続でやり直す（fb_liq_aave2_poly_3f4a と同じ）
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


def pick_pair(positions, prices, unit, base_usd, exclude=None):
    """借り手の建玉から（担保の資産, 借入の資産, 借入の量）を選ぶ。借入はドルで最大、担保はドルで最大。
    positions：[{"asset", "dec", "coll", "debt"}]"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), unit, base_usd)  # noqa: E731
    debts = [p for p in positions if p["debt"] > 0 and prices.get(p["asset"], 0) > 0]
    colls = [p for p in positions if p["coll"] > 0 and prices.get(p["asset"], 0) > 0 and p["asset"] != exclude]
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
    known = [(p, 0) for p in EVIDENCE_POOLS] + [(p, 4) for p in EVIDENCE_V2_POOLS]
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
    for t in (CL_TICKS if CL_FACTORY != ZERO else ()):
        out.append((CL_FACTORY, S_CLPOOL + ab + encode(["int24"], [t]), 0))
    if SYNC_FACTORY != ZERO:
        out.append((SYNC_FACTORY, S_SYNCPOOL + ab, 4))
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
        # SyncSwap の通貨は共通の Vault にあるので、プールの残高でなく getReserves() で深さを見る
        bal = multicall([(p, S_RESERVES2) if k == 4 else (b, S_BALANCE + addr_word(p)) for p, k in out])
        at = [int(k == 4 and b.lower() > a.lower()) for _, k in out]
        depth = [word_int(r, i) if ok and len(r) >= 32 * (i + 1) else 0 for (ok, r), i in zip(bal, at)]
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
    if coll.lower() != WNATIVE and debt.lower() not in (WNATIVE, USDC):      # 相手と同じ 3 段（wstETH など → WETH → USDC → USDT）
        a1, a2, a3 = direct_pools(coll, WNATIVE, venues), direct_pools(WNATIVE, USDC, venues), direct_pools(USDC, debt, venues)
        if a1 and a2 and a3:
            routes.insert(0, [[*a1[0], WNATIVE], [*a2[0], USDC], [*a3[0], debt]])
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


def get_logs(frm, to, timeout=30):
    """topics では絞らず手元で選ぶ（中継の paper レーンは topics の入れ子で空を返したことがある）。"""
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": POOL}], timeout) or []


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


def seed_id():
    """名簿の中身の印。12-30：文字数で見分けると、同じ長さのまま中身だけ直した時に、動いている状態へ入らない。"""
    return kec(f"{SEED_FROM}|{SEED_TO}|{SEED_HEX}".encode()).hex()[:16]


def apply_seed(state, known):
    """一覧を 1 回だけ入れ、読み終わっている範囲（SEED_TO まで）はさかのぼらない。"""
    n = seed_id()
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
    for _ in range(BACK_CHUNKS):
        if time.time() - back_t > HEAVY_BUDGET_SEC:
            break
        to = state["back"] - 1
        width = max(MIN_CHUNK, min(LOG_CHUNK, state.get("back_chunk", LOG_CHUNK)))
        frm = max(state["back_floor"], to - width + 1)
        if to < frm:
            break
        try:
            b, _liqs = parse_logs(get_logs(frm, to, BACK_TIMEOUT))
        except Exception as e:  # noqa: BLE001
            k = rpc_kind(e)
            fail(res, k, "logs_back:" + str(e)[:120])
            if k == "rpc_range" or "timed out" in str(e).lower():
                state["back_chunk"], state["back_ok"], state["back_up"] = max(MIN_CHUNK, width // 2), 0, CHUNK_UP_OK if k == "rpc_range" else SLOW_UP_OK
            break
        for k, v in b.items():
            known.setdefault(k, v)
        state["back"] = frm
        state["back_ok"] = state.get("back_ok", 0) + 1
        if state["back_ok"] >= state.get("back_up", SLOW_UP_OK) and width < LOG_CHUNK:
            state["back_chunk"], state["back_ok"] = min(LOG_CHUNK, width * 2), 0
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


def _read(got):
    """この回に健全度を読めた借り手を覚える（読めなかった人の古い値を、今の値として使わないため）。"""
    PIN["read"].update(got)
    return got


def unhealthy(state, res):
    """healthFactor < 1 の借り手 [(addr, 借入の合計（基準通貨）, hf)]（借入が大きい順）。
    全員は順に少しずつ読み、割れそうな人（hot）だけを毎回読む（借り手が多いので、全員を毎回は読めない）。"""
    known, seen = state.setdefault("borrowers", {}), state.setdefault("acct", {})
    for b in [b for b in seen if b not in known]:
        seen.pop(b)
    n = SWEEP_CHUNKS * MC_CHUNK
    todo = [b for b in known if b not in seen][:n]              # まだ読んでいない人が先
    if len(todo) < n and seen:
        ks, at = list(seen), state.get("sweep_at", 0) % len(seen)
        more = ks[at:at + n - len(todo)]
        state["sweep_at"] = at + len(more)
        todo += more
    hot = sorted((b for b, v in seen.items() if v and v[0] >= HOT_MIN_USD and v[1] < HOT_HF), key=lambda b: seen[b][1])[:HOT_N]
    try:
        seen.update(_read(read_accounts(state, list(dict.fromkeys(hot + todo)))))
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "accounts:" + str(e)[:120])
        seen.update(_read(read_accounts(state, hot[:MC_CHUNK])))       # 重いときも、いちばん割れそうな人だけは読む
    live = {b: v for b, v in seen.items() if v}
    near = sorted((v[1], b) for b, v in live.items() if v[0] >= HOT_MIN_USD and v[1] >= 1)[:3]
    res.update({"hot": len(hot), "accounts_known": len(seen), "with_debt": len(live), "debt_total_usd": round(sum(v[0] for v in live.values())),
                "nearest": [{"user": b, "hf": round(h, 5), "debt_usd": round(live[b][0], 2)} for h, b in near]})
    fresh = PIN["read"]             # この回に読めた人だけ（読めなかった人の古い健全度は使わない）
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
    override = dry_override()

    def attempt(route, num, den):
        amount = pair["amount"] * num // den
        if amount <= 0 or time.time() > deadline:
            return None
        data = liq_data(SRCS[0], pair["coll"], pair["debt"], user, amount, route)
        try:
            profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override, block=block))[0]
        except Exception as e:  # noqa: BLE001
            reverts.append(classify_revert(e))
            return None
        return {"src": SRCS[0], "route": route, "amount": amount, "profit": profit, "data": data}

    # 先に同じ大きさで道を比べ、良い 2 本だけ大きさを変える（全部の組を試すと時間が足りない）
    got = [g for g in (attempt(rt, *PROBE) for rt in routes) if g]
    if not got:                # 値下がりの底ではプールが浅い → 小さい額でもう一度だけ比べる
        got = [g for g in (attempt(rt, *PROBE2) for rt in routes) if g]
    if not got and any("b629b0e4" in str(d) for _, d in reverts):      # 小さい借金は一部だけ返せない（残りが塵になる＝MustNotLeaveDust）→ 全部返す額で道を比べる
        got = [g for g in (attempt(rt, 1, 1) for rt in routes) if g]
    for rt in [g["route"] for g in sorted(got, key=lambda g: -g["profit"])[:TOP_ROUTES]] or routes[:1]:
        got += [g for g in (attempt(rt, *sz) for sz in SIZES if sz not in (PROBE, PROBE2)) if g]
    if not got:
        return None
    top = max(got, key=lambda g: g["profit"])
    for num, den in REFINE:
        g = attempt(top["route"], num * top["amount"], den * pair["amount"]) if num * top["amount"] <= den * pair["amount"] else None
        got += [g] if g else []
    return max(got, key=lambda g: g["profit"])


def best_of(state, user, positions, prices, base_usd, now, deadline, reverts):
    """担保がいちばん大きい資産と 2 番目の担保の両方で試し、利益の大きい方を選ぶ（12-05 の 0x67ca4970… は 2 番目の WETH の方が売り場が深かった）。→ (pair, best)"""
    pair = pick_pair(positions, prices, state["unit"], base_usd)
    best = simulate(state, user, pair, now, deadline, reverts)
    alt = pick_pair(positions, prices, state["unit"], base_usd, exclude=pair["coll"])
    if alt and alt["coll_usd"] >= 0.1 * pair["coll_usd"]:
        b2 = simulate(state, user, alt, now, deadline, reverts)
        if b2 and (best is None or b2["profit"] > best["profit"]):      # 借入の通貨は同じなので、そのまま比べられる
            pair, best, alt, b2 = alt, b2, pair, best
        if best and b2:
            best["next"] = (alt, b2)      # 12-27：粗利が少ない方も残す（ガスを引くと逆転することがある。_step が見積もって選ぶ）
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


OUR_SENDER = "0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3"    # うちの送信者（公開の番地）。清算の取引の from がこれなら、本当に着地して勝った


def ours(tx):
    """その清算はうちの取引か（from がうちの送信者）。読めなければ None（12-27：前は False で、ほかの人に負けたと数えていた）。"""
    try:
        return rpc("eth_getTransactionByHash", [tx])["from"].lower() == OUR_SENDER
    except Exception:  # noqa: BLE001
        return None


def judge_races(state, fresh, known_before, res):
    """チェーンに載った清算と見比べる：won_race（うちの取引が着地した）・lost_race（知っていた人をほかに取られた）・unknown（知らなかった人・送信者を読めなかった清算）。
    sim_first は、清算より前のブロックで試算がプラスだった数。先に試算できただけでは勝ちと数えない（12-25 まではこれを won_race と数えていた）。
    12-27：試算の記録が無くても、知っていた人なら送信者を調べる（自分の着地も、ログが届く前に「直った」と読めて記録が閉じている）。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0, "sim_first": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    others = state.setdefault("others", [])      # うちの取引ではないと確かめた清算の契約（同じ相手は 1 回だけ調べる）
    cum = state.setdefault("race_cum", dict(race))
    if "sim_first" not in cum:
        old = cum.get("won_race", 0)
        cum.update({"won_race": 0, "lost_race": cum.get("lost_race", 0) + old, "sim_first": old})
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep = eps.get(lq["user"])
        simmed = bool(ep and lq["block"] > ep["block"])
        race["sim_first"] += simmed
        out = "unknown"
        if simmed or lq["user"] in known_before:
            mine = lq["liquidator"] not in others and ours(lq["tx"])
            if mine is False and lq["liquidator"] not in others:
                others.append(lq["liquidator"])
            out = {True: "won_race", False: "lost_race"}.get(mine, "unknown")
        if out == "lost_race":
            fail(res, "race_lost")
        race[out] += 1
        if simmed:
            state["races"] = ((state.get("races") or []) + [{"user": lq["user"], "out": out, "our_block": ep["block"], "their_block": lq["block"],
                                                            "their_tx": lq["tx"], "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"]}])[-10:]
            eps.pop(lq["user"], None)
    del others[:-200]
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
    asked = state.get("asked", {})
    tried = state["tried"] = {b: t for b, t in state.get("tried", {}).items() if b in bad_set}      # 12-27：最後に試算した時刻（割れていない人は忘れる）
    # まだ頼んでも試してもいない人・それから長い人が先（同じなら借入の大きい順のまま）。12-27：前は頼んだ時刻だけで並べ、試算が通らない上位 4 人が毎回枠を埋めた。
    # 借入 × 健全度（担保のおよその額）が HOT_MIN_USD に足りない小口と不良債権は後ろ
    todo = sorted((x for x in bad if x[0] not in skip), key=lambda x: (x[1] * x[2] / 1e18 < HOT_MIN_USD, max(asked.get(x[0], [0])[0], tried.get(x[0], 0))))[:MAX_CANDIDATES]
    # 12-19 23:00：試算の持ち時間は読み終わってから数える（読みが STEP_BUDGET_SEC を超えた回に、試算の前で時間切れになっていた。
    # fb_liq_aave2_poly_3f4a は 307 回で機会 0 だった。notes/fb/2026-12-19-2300-fix-sim-starved-by-reading.md）
    deadline = max(deadline, time.time() + 14)
    for user, _debt_base, hf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        if base_usd <= 0 or native_usd <= 0 or gas_price <= 0:      # 12-27：ガス単価 0 は読み違い（費用 0 と数えない）
            fail(res, "price_unreliable", "基準通貨・ネイティブの価格かガス単価が取れない")
            continue
        try:
            positions = positions_of(state, user)
            pair = pick_pair(positions, prices, state["unit"], base_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        if pair is None or pair["amount"] <= 0:
            fail(res, "price_unreliable")
            skip[user], tried[user] = t0 + SKIP_FAIL_SEC, int(t0)      # 12-27：割れているのに組が無い＝値段か残高の欠測。順番だけ後ろへ（前は 6 時間休んでいた）
            continue
        if min(pair["debt_usd"], pair["coll_usd"]) < MIN_DEBT_USD:
            if any(prices.get(p["asset"], 0) <= 0 for p in positions):      # 12-27：値段の読めない建玉があるうちは、塵と決めない
                fail(res, "price_unreliable")
                skip[user], tried[user] = t0 + SKIP_FAIL_SEC, int(t0)
                continue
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
        if best or any(not k.startswith("rpc_") for k, _ in reverts):      # 12-27：通信の失敗・時間切れだけなら「試した」に数えない
            tried[user] = int(t0)
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        c = {"user": user, "hf": round(hf / 1e18, 5), "coll": pair["coll"], "debt": pair["debt"],
             "debt_usd": pair["debt_usd"], "coll_usd": pair["coll_usd"], "block": head}
        if best is None and not reverts:      # 12-27：1 つも試せないまま時間切れ → 取り消しと数えず、休ませない（次の回が先に見る）
            res["budget_cut"] = 1
            c["result"] = "budget_cut"
            cands.append(c)
            continue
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
        pair2, b2 = best.get("next") or (None, None)      # 12-27：もう一方の担保。粗利が 1 番目の純益より多いときだけ見積もって、残る方を選ぶ（前は粗利だけで選んでいた）
        p2 = value_usd(b2["profit"], pair2["debt_dec"], prices.get(pair2["debt"], 0), state["unit"], base_usd) if b2 else 0.0
        if b2 and p2 > net:
            gas2, src2 = gas_of(b2["data"])
            cost2, net2 = net_usd(p2, gas2, gas_price, native_usd)
            if net2 > net:
                pair, best, gas, gas_src, p_usd, cost, net = pair2, b2, gas2, src2, p2, cost2, net2
                c.update({"coll": pair["coll"], "coll_usd": pair["coll_usd"]})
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
        if ask_ok(state, eps, user, t0):
            res.setdefault("intents", []).append({
                "chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル",
                "data": "0x" + liq_data(best["src"], pair["coll"], pair["debt"], user, best["amount"], best["route"],
                                        min_profit_floor(best["profit"], p_usd, cost)).hex()})
        if user not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        if res.get("intents"):      # 12-25：残りの人の試算を待たずに送る係へ渡す（残りは次の回が先に見る）
            break
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    found = {h[0].lower() for c in state.get("routes", {}).values() for r in c["r"] for h in r}
    res.update({
        "head": head, "reserves": len(state["reserves"]), "base_unit": str(state["unit"]), "unit_src": state.get("unit_src"),
        "borrowers": len(state.get("borrowers", {})), "unhealthy_accounts": len(bad), "skipped_accounts": len(bad) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK), "back_chunk": state.get("back_chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "race_examples": state.get("races", [])[-3:],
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
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100a6575f3560e01c80638da5cb5b1161006e5780638da5cb5b14610138578063c5f40d4d1461014a578063d8fbc8331461016b578063f04f27071461017e578063fa461e3314610191578063fbfa77cf146101a4575f80fd5b806316f0115b146100aa5780631b11d0ff146100da57806331f57072146100fd5780637a4e4ecf14610112578063819faf7b14610125575b5f80fd5b6001546100bd906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100ed6100e8366004611561565b6101b7565b60405190151581526020016100d1565b61011061010b3660046115d8565b6102bf565b005b610110610120366004611620565b61035c565b6007546100bd906001600160a01b031681565b5f546100bd906001600160a01b031681565b61015d610158366004611658565b6103a1565b6040519081526020016100d1565b6002546100bd906001600160a01b031681565b61011061018c36600461188b565b6108fc565b61011061019f36600461198d565b610a17565b6003546100bd906001600160a01b031681565b6001545f906001600160a01b031633148015906101df57506007546001600160a01b03163314155b806101f357506001600160a01b0384163014155b806102015750600454600114155b1561021f57604051630d84beff60e31b815260040160405180910390fd5b5f6102698761022e88826119f0565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a9792505050565b9050876001600160a01b0316816001600160a01b03161461029d57604051630d84beff60e31b815260040160405180910390fd5b6102b188336102ac898b6119f0565b610cd3565b506001979650505050505050565b6002546001600160a01b0316331415806102dc5750600454600114155b156102fa57604051630d84beff60e31b815260040160405180910390fd5b5f61033b848585858080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a9792505050565b6002549091506103569082906001600160a01b031686610cd3565b50505050565b5f546001600160a01b03163314610386576040516330cd747160e01b815260040160405180910390fd5b5f5461039d9083906001600160a01b031683610ea6565b5050565b5f80546001600160a01b031633146103cc576040516330cd747160e01b815260040160405180910390fd5b600454156103ed57604051633ef3337560e01b815260040160405180910390fd5b600383111561040f5760405163c4c321d160e01b815260040160405180910390fd5b8215610463576001600160a01b038716848461042c600182611a09565b81811061043b5761043b611a1c565b90506060020160400160208101906104539190611a30565b6001600160a01b0316141561047a565b866001600160a01b0316886001600160a01b031614155b156104985760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038916906370a0823190602401602060405180830381865afa1580156104e5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105099190611a52565b90505f8989898888604051602001610525959493929190611a69565b60405160208183030381529060405290508a60ff165f036105cf576002546001600160a01b031661056957604051637bbdd1c960e01b815260040160405180910390fd5b60025460405163701195a160e11b81526001600160a01b039091169063e0232b429061059d908c908b908690600401611b52565b5f604051808303815f87803b1580156105b4575f80fd5b505af11580156105c6573d5f803e3d5ffd5b505050506107c9565b8a60ff16600103610701576003546001600160a01b031661060357604051637bbdd1c960e01b815260040160405180910390fd5b6040805160018082528183019092525f916020808301908036833750506040805160018082528183019092529293505f929150602080830190803683370190505090508a825f8151811061065957610659611a1c565b60200260200101906001600160a01b031690816001600160a01b03168152505088815f8151811061068c5761068c611a1c565b6020908102919091010152600354604051632e1c224f60e11b81526001600160a01b0390911690635c38449e906106cd903090869086908990600401611b81565b5f604051808303815f87803b1580156106e4575f80fd5b505af11580156106f6573d5f803e3d5ffd5b5050505050506107c9565b8a60ff16600203610744576001546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c9061059d9030908d908c9087905f90600401611c26565b8a60ff166003036107b0576007546001600160a01b031661077857604051637bbdd1c960e01b815260040160405180910390fd5b6007546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c9061059d9030908d908c9087905f90600401611c26565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038b16906370a0823190602401602060405180830381865afa15801561080d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108319190611a52565b9050828111610840575f61084a565b61084a8382611a09565b93508484101561087c5760405163c7cdcdad60e01b815260048101859052602481018690526044015b60405180910390fd5b5f600455801561089d575f5461089d908b906001600160a01b031683610ea6565b604080516001600160a01b038d811682528c81166020830152918101869052908a16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a250505098975050505050505050565b6003546001600160a01b0316331415806109195750600454600114155b8061092657508351600114155b1561094457604051630d84beff60e31b815260040160405180910390fd5b5f825f8151811061095757610957611a1c565b6020026020010151845f8151811061097157610971611a1c565b602002602001015161098391906119f0565b90505f6109aa855f8151811061099b5761099b611a1c565b60200260200101518385610a97565b9050855f815181106109be576109be611a1c565b60200260200101516001600160a01b0316816001600160a01b0316146109f757604051630d84beff60e31b815260040160405180910390fd5b600354610a0f9082906001600160a01b031684610ea6565b505050505050565b6005546001600160a01b031633141580610a3a57506005546001600160a01b0316155b80610a485750600454600114155b15610a6657604051630d84beff60e31b815260040160405180910390fd5b5f808513610a745783610a76565b845b600654909150610a90906001600160a01b03163383610ea6565b5050505050565b5f805f606084806020019051810190610ab09190611c6e565b6001549297509295509350909150610ad39085906001600160a01b031689610cd3565b60015460405162a718a960e01b81526001600160a01b03858116600483015286811660248301528481166044830152606482018a90525f60848301529091169062a718a99060a4015f604051808303815f87803b158015610b32575f80fd5b505af1158015610b44573d5f803e3d5ffd5b5050600154610b6092508691506001600160a01b03165f610cd3565b805115610c33576040516370a0823160e01b815230600482015283905f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610bad573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bd19190611a52565b90505f5b8351811015610c2f57610c02848281518110610bf357610bf3611a1c565b60200260200101518484610f6b565b9150838181518110610c1657610c16611a1c565b6020908102919091010151604001519250600101610bd5565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610c77573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c9b9190611a52565b905086811015610cc85760405163ba0e3cc360e01b81526004810182905260248101889052604401610873565b505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610d2c91611d7d565b5f604051808303815f865af19150503d805f8114610d65576040519150601f19603f3d011682016040523d82523d5f602084013e610d6a565b606091505b5091509150811580610d985750805115801590610d98575080806020019051810190610d969190611d98565b155b15610db657604051631fa04fcd60e11b815260040160405180910390fd5b825f03610dc4575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610e1b9190611d7d565b5f604051808303815f865af19150503d805f8114610e54576040519150601f19603f3d011682016040523d82523d5f602084013e610e59565b606091505b509092509050811580610e885750805115801590610e88575080806020019051810190610e869190611d98565b155b15610a9057604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610f019190611d7d565b5f604051808303815f865af19150503d805f8114610f3a576040519150601f19603f3d011682016040523d82523d5f602084013e610f3f565b606091505b5091509150811580610e885750805115801590610e88575080806020019051810190610e869190611d98565b5f811580610f8e5750826001600160a01b031684604001516001600160a01b0316145b15610fac5760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610ff4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110189190611a52565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03611154578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb083083878161109f5773fffd8963efd1fc6a506488495d951d5263988d256110a6565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af115801561110d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111319190611db7565b5050600580546001600160a01b0319908116909155600680549091169055611485565b856020015160ff166003036112e4575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa1580156111a4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111c89190611df4565b50915091505f80846111ed57826001600160701b0316846001600160701b0316611202565b836001600160701b0316836001600160701b03165b90925090505f611214896103e5611e40565b905080611223846103e8611e40565b61122d91906119f0565b6112378383611e40565b6112419190611e57565b97506112518a8c5f01518b610ea6565b5f808761125f57895f611262565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b1580156112c2575f80fd5b505af11580156112d4573d5f803e3d5ffd5b5050505050505050505050611485565b856020015160ff1660040361146c575f865f01516001600160a01b031663fbfa77cf6040518163ffffffff1660e01b8152600401602060405180830381865afa158015611333573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906113579190611e76565b9050611364868287610ea6565b8651604051631f2c13e160e31b81526001600160a01b03888116600483015291821660248201529082169063f9609f08906044016020604051808303815f875af11580156113b4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906113d89190611a52565b508651604080516001600160a01b038981166020830152309282019290925260026060820152911690637132bb7f90608001604051602081830303815290604052305f6040518463ffffffff1660e01b815260040161143993929190611e91565b5f604051808303815f87803b158015611450575f80fd5b505af1158015611462573d5f803e3d5ffd5b5050505050611485565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa1580156114cd573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906114f19190611a52565b6114fb9190611a09565b9695505050505050565b6001600160a01b0381168114611519575f80fd5b50565b5f8083601f84011261152c575f80fd5b50813567ffffffffffffffff811115611543575f80fd5b60208301915083602082850101111561155a575f80fd5b9250929050565b5f805f805f8060a08789031215611576575f80fd5b863561158181611505565b95506020870135945060408701359350606087013561159f81611505565b9250608087013567ffffffffffffffff8111156115ba575f80fd5b6115c689828a0161151c565b979a9699509497509295939492505050565b5f805f604084860312156115ea575f80fd5b83359250602084013567ffffffffffffffff811115611607575f80fd5b6116138682870161151c565b9497909650939450505050565b5f8060408385031215611631575f80fd5b823561163c81611505565b946020939093013593505050565b60ff81168114611519575f80fd5b5f805f805f805f8060e0898b03121561166f575f80fd5b883561167a8161164a565b9750602089013561168a81611505565b9650604089013561169a81611505565b955060608901356116aa81611505565b94506080890135935060a089013567ffffffffffffffff808211156116cd575f80fd5b818b0191508b601f8301126116e0575f80fd5b8135818111156116ee575f80fd5b8c6020606083028501011115611702575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff8111828210171561175957611759611722565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561178857611788611722565b604052919050565b5f67ffffffffffffffff8211156117a9576117a9611722565b5060051b60200190565b5f82601f8301126117c2575f80fd5b813560206117d76117d283611790565b61175f565b8083825260208201915060208460051b8701019350868411156117f8575f80fd5b602086015b8481101561181457803583529183019183016117fd565b509695505050505050565b5f82601f83011261182e575f80fd5b813567ffffffffffffffff81111561184857611848611722565b61185b601f8201601f191660200161175f565b81815284602083860101111561186f575f80fd5b816020850160208301375f918101602001919091529392505050565b5f805f806080858703121561189e575f80fd5b843567ffffffffffffffff808211156118b5575f80fd5b818701915087601f8301126118c8575f80fd5b813560206118d86117d283611790565b82815260059290921b8401810191818101908b8411156118f6575f80fd5b948201945b8386101561191d57853561190e81611505565b825294820194908201906118fb565b98505088013592505080821115611932575f80fd5b61193e888389016117b3565b94506040870135915080821115611953575f80fd5b61195f888389016117b3565b93506060870135915080821115611974575f80fd5b506119818782880161181f565b91505092959194509250565b5f805f80606085870312156119a0575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156119c4575f80fd5b6119d08782880161151c565b95989497509550505050565b634e487b7160e01b5f52601160045260245ffd5b80820180821115611a0357611a036119dc565b92915050565b81810381811115611a0357611a036119dc565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611a40575f80fd5b8135611a4b81611505565b9392505050565b5f60208284031215611a62575f80fd5b5051919050565b5f6080820160018060a01b03808916845260208189166020860152604082891660408701526060608060608801528488865260a0880190508995505f5b89811015611af4578635611ab981611505565b8616825286850135611aca8161164a565b60ff168286015286840135611ade81611505565b8616828501529582019590820190600101611aa6565b509c9b505050505050505050505050565b5f5b83811015611b1f578181015183820152602001611b07565b50505f910152565b5f8151808452611b3e816020860160208601611b05565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f611b786060830184611b27565b95945050505050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b81811015611bce578551851683529483019491830191600101611bb0565b505085810360408701528751808252908201935091508087015f5b83811015611c0557815185529382019390820190600101611be9565b505050508281036060840152611c1b8185611b27565b979650505050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611c5890830185611b27565b905061ffff831660808301529695505050505050565b5f805f8060808587031215611c81575f80fd5b8451611c8c81611505565b80945050602080860151611c9f81611505565b80945050604080870151611cb281611505565b8094505060608088015167ffffffffffffffff811115611cd0575f80fd5b8801601f81018a13611ce0575f80fd5b8051611cee6117d282611790565b81815260609091028201850190858101908c831115611d0b575f80fd5b928601925b82841015611d6c5784848e031215611d26575f80fd5b611d2e611736565b8451611d3981611505565b815284880151611d488161164a565b8189015284870151611d5981611505565b8188015282529284019290860190611d10565b999c989b5096995050505050505050565b5f8251611d8e818460208701611b05565b9190910192915050565b5f60208284031215611da8575f80fd5b81518015158114611a4b575f80fd5b5f8060408385031215611dc8575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611def575f80fd5b919050565b5f805f60608486031215611e06575f80fd5b611e0f84611dd9565b9250611e1d60208501611dd9565b9150604084015163ffffffff81168114611e35575f80fd5b809150509250925092565b8082028115828204841417611a0357611a036119dc565b5f82611e7157634e487b7160e01b5f52601260045260245ffd5b500490565b5f60208284031215611e86575f80fd5b8151611a4b81611505565b608081525f611ea36080830186611b27565b6001600160a01b03948516602084810191909152939094166040830152508083036060909101525f82520191905056fea2646970667358221220e0334ce756e8343ca5dab1728e6bf471ae6772140b2fdd33576710dd7dc7750564736f6c63430008180033"

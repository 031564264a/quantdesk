"""fb_liq_lendle_mantle：Mantle の Aave v2 型の貸し出し（プール 0xCFa5aE7c…7cF3）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：Fable（2026-12-18 02:30 JST、定期の bot 作り）。実資金なし・送信なし・鍵なし。
まねた相手（wiki status/markets.json の aave_auto_mantle_0xcfa5ae。12-18 02:15 JST の版の 24 時間で清算 355 件・清算者 8 人・プラスの合計 3.00 ドル・
遅い割合 0.61・遅くても取れた分 0。数字はサーバーの u_liq_missed が受領書から出したもので、私はこの作業場からチェーンを読めていない）：
  清算者 0x5d521b4fdaf119fecfdf5b89cdff04c471b5fd88 が契約 0xed9576a1eac869511184de15fcd2732ac80841f1（関数 0x55f86501、
  送信者 0x87376d4adc5f20fda07fdada8418a16f65c33873）から出した清算。
  隣の Aave v3 型のプール（0x458f2934…1422）のフラッシュローン → このプールの liquidationCall（担保 0x09bc4e0d…0df9、借入 0xc96de260…c364 を 4030、
  借り手 0xa289bfec…deb2）→ 集中流動性のプール 2 段で換金（0x2b5cb88e…6179 で担保 1.965846 枚 → 0xcda86a27…0bb0、0x651c9d1f…a8d5 で → 借入の資産 4279）→ 返す。
  純益 +0.1138 ドル、同じブロック。
  証拠の取引 0x26074215b37a8070d85cf53aa54a190cc77be096d7d22adfac5b971ddffd9b9b（ブロック 104686670）。
  稼ぎ手のノート：notes/earners/mantle-0x5d521b4f.md。
数えるだけの相手（この市場のほかの清算者）：
  0x429b6057c76da68c7d6e6143dad7fb1dfa992ec9（関数 0xa0efadc4、フラッシュの記録なし・同じブロック、+2.7303 ドル。証拠 0x01a218f0…189d。元手が要る形）、
  0x9208b0dba0d1658c1aaa0ca88df8e7183ed5473d（関数 0x3948af85、集中流動性のプールの flash で借りる。cx_mantle_pool_dust がまねている相手。+0.0593 ドル、証拠 0x09363936…0bba）、
  0xce425230a5d0a80e22570f0217840a5b1f78761a（関数 0xa356237d、+0.01〜0.02 ドル）、0x0cc2694008f3a9034138d195a0588fe6b028e835（u_earner_verify の plausible_evented）。
重複なし：このプールを AaveForkLiquidator の取引で試算する fb_ の単位も本番（リポジトリ直下の live の bots）も無い。
  fb_liq_aave_mantle は隣の別のプール（0x458F2934…1422）。cx_mantle_pool_dust は同じプールだが相手が別（0x9208b0db…、集中流動性のプールの flash で借りる別の契約）で、
  87 回動いて機会 0（reason: no_verified_flash_and_route）。この単位は別の相手・別の貸し手（Aave v3 型のプール）・別の契約。
やること（1 回 = 60 秒ごと。相手は同じブロックで取るので、遅い分は lost_race として数字に出す）：
  1. プールの getReservesList()・オラクル・各資産の aToken／借入トークンを読む（v2 型・v3 型のどちらの並びでも読む。読めなければ market_config_bad で止まる）。
     オラクルに BASE_CURRENCY_UNIT() が無いときは、ステーブルの価格の桁から目盛り（8 桁のドル建てか 18 桁のネイティブ建てか）を見分ける。
  2. Mantle で相手たちが換金に使った集中流動性のプール（先頭の 2 つがまねた相手のもの）の factory()・token0()・token1()・fee() を読み、
     同じ取引所（工場）と同じプールをルート探しに使う（取引所のアドレスを私は確かめられないので、証拠のプールからオンチェーンで引く）。
  3. Borrow・Repay・LiquidationCall のログで借り手を集める（新しい側へ進む＋古い側へ少しずつさかのぼる。相手が清算した借り手は最初から入れておく）。
  4. getUserAccountData で healthFactor < 1 の借り手を見つけ、借入が最大の資産・担保が最大の資産を選ぶ。
  5. AaveForkLiquidator（この単位の live の Contract.sol、未デプロイ。fb_liq_aave2_avax と 1 文字も違わない写し＝「別の Aave v3 の Pool から借りる口（src 3）」つき）の
     実行後バイトコードを state override で仮のアドレスに置き、liquidate(...) を eth_call する。
     ＝ 借りる（相手と同じ：隣の Aave v3 型のプールの flashLoanSimple。Morpho・Balancer は置かない）→ liquidationCall → プール直で換金 → 返す。
     戻り値（借入の資産で数えた利益）をプールのオラクル価格でドルにし、ガス代（eth_estimateGas × gasPrice。MNT 建て）を引く。
     ガスが見積もれなかった回はプラスに数えない（Mantle はガスの数え方がほかのチェーンと違い、決め打ちの数字を使えない）。
  6. ガス後プラスなら sim_positive_step に数え（同じ借り手の同じ機会は 1 回だけ）、本番の依頼（intents）を出す。失敗は理由コード（fail_kind）で返す。
  7. 他人の清算（LiquidationCall）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。
片側だけの見積もりは est_net_usd に入れない（入れるのは 5 の試算がガス後プラスだったものだけ）。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して試算するだけ。
自己完結（他の bot を import しない）。コードは fb_liq_aave_mantle の写しに、fb_liq_aave2_avax の src 3（別の Aave v3 の Pool から借りる）を合わせたもの。

12-23 22:00 JST（earner-fable、公開 RPC で初めてチェーンを読んで確かめた。notes/fb/2026-12-23-2200-fb_liq_lendle_mantle-fix.md）：
  - 12-18 の 718 回中 718 回の取り消しの理由：売り場 13 本の工場は Agni（agniSwapCallback）・FusionX（fusionXV3SwapCallback）・0xeeca0a86（butterSwapCallback）で、
    契約が uniswapV3SwapCallback しか持っていなかった。3 つを足した（fb_liq_aave_mantle_agni の 3 つと同じ文）。
    相手 0x45f738ff の清算 0xdbbbd39f…5951 を 1 つ前のブロックで再現：前＝取り消し、後＝+59（相手の残りも 59 相当）。ガス 2,350,667（相手 2,135,096）。
  - 隣のプールが貸せるのは Lendle の 11 通貨のうち 6 つ。貸せない通貨の借入は選ばない（no_flash）。
  - 利益は借入の通貨で残る。換金できるお金（CASH）以外の借入は、プラスに数えず依頼も出さない（not_sellable）。
  - 止めたまま（DISABLED）。31 時間の清算 401 件のうち、借りられて換金できる借入（WMNT・USDC・WETH）は 112 件・返済の合計 約 18 ドルで、
    上乗せは全員で 1 日 1 ドルに届かない。動かすかは判定役が決める。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_lendle_mantle"
CHAIN = "mantle"
RELAY = "http://127.0.0.1:8545/paper/mantle"

# ---------- 市場ごとの設定（このクラウドの作業場からはチェーンを読めないので、起動のたびにオンチェーンで確かめる） ----------
POOL = "0xCFa5aE7c2CE8Fadc6426C1ff872cA45378Fb7cF3"       # Aave v2 型の貸し出しプール（markets.json の aave_auto_mantle_0xcfa5ae の addr。プロトコルの名前は未確認）
EARNER = "0x5d521b4fdaf119fecfdf5b89cdff04c471b5fd88"     # まねた相手（LiquidationCall の清算者）
EARNER_CONTRACT = "0xed9576a1eac869511184de15fcd2732ac80841f1"   # 相手の証拠の取引の呼び出し先（関数 0x55f86501）
EARNER_SENDER = "0x87376d4adc5f20fda07fdada8418a16f65c33873"
EARNER_OWNFUNDS = "0x429b6057c76da68c7d6e6143dad7fb1dfa992ec9"   # 数えるだけ（フラッシュの記録なし・同じブロック、+2.73 ドル）
EARNER_CX = "0x9208b0dba0d1658c1aaa0ca88df8e7183ed5473d"         # 数えるだけ（cx_mantle_pool_dust がまねている相手）
EARNER_SMALL = "0xce425230a5d0a80e22570f0217840a5b1f78761a"      # 数えるだけ（+0.01〜0.02 ドル）
EARNER_EVENTED = "0x0cc2694008f3a9034138d195a0588fe6b028e835"    # 数えるだけ（u_earner_verify の plausible_evented）
EARNERS = (EARNER, EARNER_OWNFUNDS, EARNER_CX, EARNER_SMALL, EARNER_EVENTED)
EVIDENCE_TX = "0x26074215b37a8070d85cf53aa54a190cc77be096d7d22adfac5b971ddffd9b9b"
AAVE = "0x458F293454fE0d67EC0655f3672301301DD51422"       # 隣の Aave v3 型のプール（markets.json の aave_mantle の addr）。相手の証拠の取引の貸し手。flashLoanSimple（src 3）
WNATIVE = "0x78c1b0c915c4faa5fffa6cabf0219da63d7f4cb8"    # WMNT（markets.json の aave_mantle の native）。ガス代は MNT で払う
USDC = "0x09bc4e0d864854c6afb6eb9a9cdf58ac190d0df9"       # 相手の例の担保（6 桁。USDC という名前は私の推定で、オンチェーンでは確かめていない）
USDT = "0x201eba5cc46d216ce6dc03f6a759e8e766e956ae"       # この市場の清算者が換金に使う 6 桁の通貨（USDT という名前は推定）
DEBT_EVIDENCE = "0xc96de26018a54d51c097160568752c4e3bd6c364"  # 相手の例の借入（返済 4030 が約 4 ドル＝8 桁の BTC 建ての通貨と見ている。名前は未確認）
MID_EARNER = "0xcda86a272531e8640cd7f1a92c01839911b90bb0"     # 相手が換金の中継に使った 18 桁の通貨（担保 → これ → 借入の資産）
MID_EVIDENCE = "0x779ded0c9e1022225f8e0630b35a9b54be713736"   # ほかの清算者が中継に使った 6 桁の通貨
WETH = "0xdeaddeaddeaddeaddeaddeaddeaddeaddead1111"       # ほかの清算者の換金の受け取り（WETH という名前は推定）
DEBT2 = "0x00000000efe302beaa2b3e6e1b18d08d69a9012a"      # ほかの清算者の例の借入・担保（6 桁と見ている。名前は未確認）
EVIDENCE_ASSETS = (USDC, DEBT_EVIDENCE, WNATIVE, DEBT2)   # 相手たちの例の担保・借入。プールの資産の一覧に入っているかを出す
SEED_USERS = ("0xa289bfec76baea3432179259b1249584c39adeb2", "0xf7d48932f456e98d2ff824e38830e8f59de13f4a",
              "0x17a91203a9e9c3519c2f76210497ef7f4be2352f")          # 相手たちが清算した借り手
SRCS = (3,)                                               # 相手と同じ：隣の Aave v3 型のプールの flashLoanSimple だけ（手数料はそのプールが決める。Aave v3 の既定は 0.05%）
# 相手たちがこの市場の清算の換金に使った集中流動性のプール（wiki status/markets.json の証拠）。先頭の 2 つがまねた相手の証拠の取引のもの。
# 取引所（工場）のアドレスは書かず、ここから factory()・token0()・token1()・fee() を読む。
EVIDENCE_POOLS = ("0x2b5cb88e1480f4ccb69e85436084a0cd36686179", "0x651c9d1f9da787688225f49d63ad1623ba89a8d5",
                  "0x1858d52cf57c07a018171d7a1e68dc081f17144f", "0xbcf99c834e65e8a58090e20edc058279317865bd",
                  "0xf9b5f2babdd388737be702dd732fb6b6bfe9dc20", "0xa125af1a4704044501fe12ca9567ef1550e430e8",
                  "0x262255f4770aebe2d0c8b97a46287dcecc2a0aff", "0xf449ad0367829534f68161efef8d1c3b9e26f782",
                  "0x0d290c8e7f3ffa5267de4b1f9f6f6d8d578624ac", "0x9608fecddbeea59cff57f61353f6654962500566",
                  "0x36f66548cda219c6fc037037cee063b9f28b13ef", "0x8fb12e957edbefd0105857fef675d621c8629a71",
                  "0xb11d56e78076df5b4fea0f3f9f1febdb043fabf3")     # 集中流動性（種類 0）
EVIDENCE_V2_POOLS = ()                                    # v2 型のペアは Mantle の証拠に無い
ALL_EVIDENCE_POOLS = EVIDENCE_POOLS + EVIDENCE_V2_POOLS
ZERO = "0x" + "0" * 40
MORPHO = ZERO                                             # Mantle に Morpho Blue があるかは確かめられない（置かない。src 0 は使わない）
VAULT = ZERO                                              # Balancer の Vault も確かめられない（置かない。src 1 は使わない）
STABLES = (USDC, USDT)                                    # 基準通貨の見分け用（中継の通貨は名前を確かめていないので入れない）
MIDS = (MID_EARNER, WNATIVE, USDC, USDT, MID_EVIDENCE, WETH)   # 2 段のルートの中継に使う通貨（最初は相手が使ったもの）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ()                                         # 起動時に相手のプールの factory() から引く（state["venues"]）
V3_FEES = (100, 500, 2500, 3000, 10000)                   # これに相手のプールの fee() を足す
V2_FACTORIES = ()
MAX_FACTORIES = 4
NATIVE_USD_FALLBACK = 0.0    # オラクルにネイティブの価格が無いときの値（0 = 価格なしとして数えない）
NATIVE_MIN_USD = 0.01        # ネイティブ（MNT）の価格がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.0             # Mantle の eth_estimateGas は L1 に載せる分を含んだ数を返す前提（未確認。だから見積もれない回は数えない）
LOG_CHUNK = 2000             # 1 回の eth_getLogs の幅（断られたら半分にする）
BACK_MAX = 2_600_000         # さかのぼる上限（1 ブロック 2 秒として約 60 日。v2 型は古い借り手が多い）

DRY_ADDR = "0x00000000000000000000000000000000000fb3a2"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 125
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 3            # 60 秒で約 30 ブロック進む（1 ブロック 2 秒）。1 回に最大 6,000 ブロックまで追いつく
BACK_CHUNKS = 4           # 古い側：1 回に 8,000 ブロックずつ
FWD_START = 2000
MAX_BORROWERS = 3000      # getUserAccountData を毎回全員に読む（Multicall 150 人ずつ）
MC_CHUNK = 150
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 6
SIZES = ((1, 1), (1, 2), (1, 10))   # 返済額：借入の全部（上限を超えた分はプールが切り詰める）・半分・1 割
CASH = (WNATIVE, WETH, USDC, USDT)   # 12-23：本番の送る係が「換金できるお金」と数える通貨（live/ai_live.py の CASH の mantle と同じ 4 つ）。利益は借入の通貨で残るので、借入がこれ以外なら依頼を出さない
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない（相手の例は返済 約 4 ドルで +0.11 ドル。この市場の清算の多くはもっと小さい塵）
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


def pick_pair(positions, prices, unit, base_usd, flash=None):
    """借り手の建玉から（担保の資産, 借入の資産, 借入の量）を選ぶ。借入はドルで最大、担保はドルで最大。
    positions：[{"asset", "dec", "coll", "debt"}]
    flash（隣のプールが貸せる通貨の一覧）があれば、その中の借入だけから選ぶ。1 つも無ければ {"no_flash": True}
    （12-23：隣のプールに無い通貨を借りようとして、必ず取り消しになっていた。Lendle の 11 通貨のうち隣にあるのは 6 つ）。"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), unit, base_usd)  # noqa: E731
    debts = [p for p in positions if p["debt"] > 0 and prices.get(p["asset"], 0) > 0]
    colls = [p for p in positions if p["coll"] > 0 and prices.get(p["asset"], 0) > 0]
    if not debts or not colls:
        return None
    if flash:
        debts = [p for p in debts if p["asset"] in flash]
        if not debts:
            return {"no_flash": True}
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


def load_market(state, now):
    """プールから資産・オラクル・aToken／借入トークンを読む。読めなければ ValueError("market_config_bad")。"""
    if state.get("reserves") and now - state.get("market_t", 0) < MARKET_TTL:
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
        reserves[a] = {"a": toks[0], "s": toks[1], "v": toks[2], "dec": word_int(rd)}
    if not reserves or oracle == ZERO or unit <= 0:
        raise ValueError("market_config_bad")
    try:    # 隣のプール（フラッシュローンの貸し手）が持つ通貨。読めなければ絞らない（今までどおり試して、取り消しで分かる）
        flash = [a.lower() for a in decode(["address[]"], call(AAVE, S_RESERVES))[0]]
    except Exception:  # noqa: BLE001
        flash = []
    state.update({"reserves": reserves, "oracle": oracle, "unit": unit, "unit_src": "oracle" if unit_ok else "default", "market_t": now,
                  "flash": flash})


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
    for _ in range(BACK_CHUNKS):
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


def unhealthy(state):
    """getUserAccountData で healthFactor < 1 の借り手 [(addr, 借入の合計（基準通貨）, hf)]（借入が大きい順）。"""
    bs = list(state.get("borrowers", {}))
    out = []
    res = multicall([(POOL, S_ACCOUNT + addr_word(b)) for b in bs])
    for b, (ok, ret) in zip(bs, res):
        if ok and len(ret) >= 192:
            debt, hf = word_int(ret, 1), word_int(ret, 5)
            if debt > 0 and 0 < hf < 10 ** 18:
                out.append((b, debt, hf))
    return sorted(out, key=lambda x: -x[1])


def positions_of(state, user):
    rs = state["reserves"]
    calls, idx = [], []
    for a, r in rs.items():
        for k in ("a", "v", "s"):
            if r[k] != ZERO:
                calls.append((r[k], S_BALANCE + addr_word(user)))
                idx.append((a, k))
    res = multicall(calls)
    pos = {}
    for (a, k), (ok, ret) in zip(idx, res):
        v = word_int(ret) if ok and len(ret) >= 32 else 0
        p = pos.setdefault(a, {"asset": a, "dec": rs[a]["dec"], "coll": 0, "debt": 0})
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
    bad = unhealthy(state)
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
    # 12-23：割れている 2,699 人のほとんどが塵で、1 回 4 人ずつ建玉を読んで塵と分かるまで 11 時間かかっていた。
    # 口座の借入の合計（getUserAccountData の値）が塵なら、建玉を読まずに外す（外した数は dust_accounts に出す）
    big = lambda x: base_usd <= 0 or x[1] / state["unit"] * base_usd >= MIN_DEBT_USD  # noqa: E731
    dust_n = sum(1 for x in bad if not big(x))
    todo = [x for x in bad if x[0] not in skip and big(x)][:MAX_CANDIDATES]
    for user, _debt_base, hf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        if base_usd <= 0 or native_usd <= 0:
            fail(res, "price_unreliable", "基準通貨かネイティブの価格が取れない")
            continue
        try:
            pair = pick_pair(positions_of(state, user), prices, state["unit"], base_usd, state.get("flash"))
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        if pair is not None and pair.get("no_flash"):
            fail(res, "sim_revert_route")
            revert_detail["no_flash"] = revert_detail.get("no_flash", 0) + 1
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        if pair is None or pair["amount"] <= 0:
            fail(res, "price_unreliable")
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        if pair["debt_usd"] < MIN_DEBT_USD:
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
        if pair["debt"] not in CASH:
            # 利益が換金できるお金で残らない（例：FBTC）。送る係は閉じ込めの確認で止めるので、プラスにも数えず依頼も出さない
            c["result"] = "sim_ok_not_cash"
            fail(res, "not_sellable")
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
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "evidence_assets_listed": [a for a in EVIDENCE_ASSETS if a in state["reserves"]],
        "evidence_pools_found": [p for p in ALL_EVIDENCE_POOLS if p in found],
        "venue_factories": (state.get("venues") or {}).get("factories", []) + (state.get("venues") or {}).get("factories_v2", []),
        "sim_positive_now": positive_now, "open_episodes": len(eps), "dust_accounts": dust_n, "flash_assets": len(state.get("flash") or []),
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


# AaveForkLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100e5575f3560e01c8063ae067e0f11610088578063e5f6c0f811610063578063e5f6c0f814610151578063f04f2707146101d0578063fa461e3314610151578063fbfa77cf146101e3575f80fd5b8063ae067e0f14610151578063c5f40d4d1461019c578063d8fbc833146101bd575f80fd5b80635bee97a3116100c35780635bee97a3146101515780637a4e4ecf14610164578063819faf7b146101775780638da5cb5b1461018a575f80fd5b806316f0115b146100e95780631b11d0ff1461011957806331f570721461013c575b5f80fd5b6001546100fc906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b61012c610127366004611418565b6101f6565b6040519015158152602001610110565b61014f61014a36600461148f565b6102fe565b005b61014f61015f3660046114d7565b61039b565b61014f610172366004611526565b61041b565b6007546100fc906001600160a01b031681565b5f546100fc906001600160a01b031681565b6101af6101aa36600461155e565b610460565b604051908152602001610110565b6002546100fc906001600160a01b031681565b61014f6101de366004611791565b6109bb565b6003546100fc906001600160a01b031681565b6001545f906001600160a01b0316331480159061021e57506007546001600160a01b03163314155b8061023257506001600160a01b0384163014155b806102405750600454600114155b1561025e57604051630d84beff60e31b815260040160405180910390fd5b5f6102a88761026d88826118a7565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610ad692505050565b9050876001600160a01b0316816001600160a01b0316146102dc57604051630d84beff60e31b815260040160405180910390fd5b6102f088336102eb898b6118a7565b610d12565b506001979650505050505050565b6002546001600160a01b03163314158061031b5750600454600114155b1561033957604051630d84beff60e31b815260040160405180910390fd5b5f61037a848585858080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610ad692505050565b6002549091506103959082906001600160a01b031686610d12565b50505050565b6005546001600160a01b0316331415806103be57506005546001600160a01b0316155b806103cc5750600454600114155b156103ea57604051630d84beff60e31b815260040160405180910390fd5b5f8085136103f857836103fa565b845b600654909150610414906001600160a01b03163383610ee5565b5050505050565b5f546001600160a01b03163314610445576040516330cd747160e01b815260040160405180910390fd5b5f5461045c9083906001600160a01b031683610ee5565b5050565b5f80546001600160a01b0316331461048b576040516330cd747160e01b815260040160405180910390fd5b600454156104ac57604051633ef3337560e01b815260040160405180910390fd5b60038311156104ce5760405163c4c321d160e01b815260040160405180910390fd5b8215610522576001600160a01b03871684846104eb6001826118c0565b8181106104fa576104fa6118d3565b905060600201604001602081019061051291906118e7565b6001600160a01b03161415610539565b866001600160a01b0316886001600160a01b031614155b156105575760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038916906370a0823190602401602060405180830381865afa1580156105a4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105c89190611909565b90505f89898988886040516020016105e4959493929190611920565b60405160208183030381529060405290508a60ff165f0361068e576002546001600160a01b031661062857604051637bbdd1c960e01b815260040160405180910390fd5b60025460405163701195a160e11b81526001600160a01b039091169063e0232b429061065c908c908b908690600401611a09565b5f604051808303815f87803b158015610673575f80fd5b505af1158015610685573d5f803e3d5ffd5b50505050610888565b8a60ff166001036107c0576003546001600160a01b03166106c257604051637bbdd1c960e01b815260040160405180910390fd5b6040805160018082528183019092525f916020808301908036833750506040805160018082528183019092529293505f929150602080830190803683370190505090508a825f81518110610718576107186118d3565b60200260200101906001600160a01b031690816001600160a01b03168152505088815f8151811061074b5761074b6118d3565b6020908102919091010152600354604051632e1c224f60e11b81526001600160a01b0390911690635c38449e9061078c903090869086908990600401611a38565b5f604051808303815f87803b1580156107a3575f80fd5b505af11580156107b5573d5f803e3d5ffd5b505050505050610888565b8a60ff16600203610803576001546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c9061065c9030908d908c9087905f90600401611add565b8a60ff1660030361086f576007546001600160a01b031661083757604051637bbdd1c960e01b815260040160405180910390fd5b6007546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c9061065c9030908d908c9087905f90600401611add565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038b16906370a0823190602401602060405180830381865afa1580156108cc573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108f09190611909565b90508281116108ff575f610909565b61090983826118c0565b93508484101561093b5760405163c7cdcdad60e01b815260048101859052602481018690526044015b60405180910390fd5b5f600455801561095c575f5461095c908b906001600160a01b031683610ee5565b604080516001600160a01b038d811682528c81166020830152918101869052908a16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a250505098975050505050505050565b6003546001600160a01b0316331415806109d85750600454600114155b806109e557508351600114155b15610a0357604051630d84beff60e31b815260040160405180910390fd5b5f825f81518110610a1657610a166118d3565b6020026020010151845f81518110610a3057610a306118d3565b6020026020010151610a4291906118a7565b90505f610a69855f81518110610a5a57610a5a6118d3565b60200260200101518385610ad6565b9050855f81518110610a7d57610a7d6118d3565b60200260200101516001600160a01b0316816001600160a01b031614610ab657604051630d84beff60e31b815260040160405180910390fd5b600354610ace9082906001600160a01b031684610ee5565b505050505050565b5f805f606084806020019051810190610aef9190611b25565b6001549297509295509350909150610b129085906001600160a01b031689610d12565b60015460405162a718a960e01b81526001600160a01b03858116600483015286811660248301528481166044830152606482018a90525f60848301529091169062a718a99060a4015f604051808303815f87803b158015610b71575f80fd5b505af1158015610b83573d5f803e3d5ffd5b5050600154610b9f92508691506001600160a01b03165f610d12565b805115610c72576040516370a0823160e01b815230600482015283905f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610bec573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c109190611909565b90505f5b8351811015610c6e57610c41848281518110610c3257610c326118d3565b60200260200101518484610faa565b9150838181518110610c5557610c556118d3565b6020908102919091010151604001519250600101610c14565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610cb6573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cda9190611909565b905086811015610d075760405163ba0e3cc360e01b81526004810182905260248101889052604401610932565b505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610d6b91611c34565b5f604051808303815f865af19150503d805f8114610da4576040519150601f19603f3d011682016040523d82523d5f602084013e610da9565b606091505b5091509150811580610dd75750805115801590610dd7575080806020019051810190610dd59190611c4f565b155b15610df557604051631fa04fcd60e11b815260040160405180910390fd5b825f03610e03575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610e5a9190611c34565b5f604051808303815f865af19150503d805f8114610e93576040519150601f19603f3d011682016040523d82523d5f602084013e610e98565b606091505b509092509050811580610ec75750805115801590610ec7575080806020019051810190610ec59190611c4f565b155b1561041457604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610f409190611c34565b5f604051808303815f865af19150503d805f8114610f79576040519150601f19603f3d011682016040523d82523d5f602084013e610f7e565b606091505b5091509150811580610ec75750805115801590610ec7575080806020019051810190610ec59190611c4f565b5f811580610fcd5750826001600160a01b031684604001516001600160a01b0316145b15610feb5760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015611033573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110579190611909565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03611193578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb08308387816110de5773fffd8963efd1fc6a506488495d951d5263988d256110e5565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af115801561114c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111709190611c6e565b5050600580546001600160a01b031990811690915560068054909116905561133c565b856020015160ff16600303611323575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa1580156111e3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112079190611cab565b50915091505f808461122c57826001600160701b0316846001600160701b0316611241565b836001600160701b0316836001600160701b03165b90925090505f611253896103e5611cf7565b905080611262846103e8611cf7565b61126c91906118a7565b6112768383611cf7565b6112809190611d0e565b97506112908a8c5f01518b610ee5565b5f808761129e57895f6112a1565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015611301575f80fd5b505af1158015611313573d5f803e3d5ffd5b505050505050505050505061133c565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015611384573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906113a89190611909565b6113b291906118c0565b9695505050505050565b6001600160a01b03811681146113d0575f80fd5b50565b5f8083601f8401126113e3575f80fd5b50813567ffffffffffffffff8111156113fa575f80fd5b602083019150836020828501011115611411575f80fd5b9250929050565b5f805f805f8060a0878903121561142d575f80fd5b8635611438816113bc565b955060208701359450604087013593506060870135611456816113bc565b9250608087013567ffffffffffffffff811115611471575f80fd5b61147d89828a016113d3565b979a9699509497509295939492505050565b5f805f604084860312156114a1575f80fd5b83359250602084013567ffffffffffffffff8111156114be575f80fd5b6114ca868287016113d3565b9497909650939450505050565b5f805f80606085870312156114ea575f80fd5b8435935060208501359250604085013567ffffffffffffffff81111561150e575f80fd5b61151a878288016113d3565b95989497509550505050565b5f8060408385031215611537575f80fd5b8235611542816113bc565b946020939093013593505050565b60ff811681146113d0575f80fd5b5f805f805f805f8060e0898b031215611575575f80fd5b883561158081611550565b97506020890135611590816113bc565b965060408901356115a0816113bc565b955060608901356115b0816113bc565b94506080890135935060a089013567ffffffffffffffff808211156115d3575f80fd5b818b0191508b601f8301126115e6575f80fd5b8135818111156115f4575f80fd5b8c6020606083028501011115611608575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff8111828210171561165f5761165f611628565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561168e5761168e611628565b604052919050565b5f67ffffffffffffffff8211156116af576116af611628565b5060051b60200190565b5f82601f8301126116c8575f80fd5b813560206116dd6116d883611696565b611665565b8083825260208201915060208460051b8701019350868411156116fe575f80fd5b602086015b8481101561171a5780358352918301918301611703565b509695505050505050565b5f82601f830112611734575f80fd5b813567ffffffffffffffff81111561174e5761174e611628565b611761601f8201601f1916602001611665565b818152846020838601011115611775575f80fd5b816020850160208301375f918101602001919091529392505050565b5f805f80608085870312156117a4575f80fd5b843567ffffffffffffffff808211156117bb575f80fd5b818701915087601f8301126117ce575f80fd5b813560206117de6116d883611696565b82815260059290921b8401810191818101908b8411156117fc575f80fd5b948201945b83861015611823578535611814816113bc565b82529482019490820190611801565b98505088013592505080821115611838575f80fd5b611844888389016116b9565b94506040870135915080821115611859575f80fd5b611865888389016116b9565b9350606087013591508082111561187a575f80fd5b5061188787828801611725565b91505092959194509250565b634e487b7160e01b5f52601160045260245ffd5b808201808211156118ba576118ba611893565b92915050565b818103818111156118ba576118ba611893565b634e487b7160e01b5f52603260045260245ffd5b5f602082840312156118f7575f80fd5b8135611902816113bc565b9392505050565b5f60208284031215611919575f80fd5b5051919050565b5f6080820160018060a01b03808916845260208189166020860152604082891660408701526060608060608801528488865260a0880190508995505f5b898110156119ab578635611970816113bc565b861682528685013561198181611550565b60ff168286015286840135611995816113bc565b861682850152958201959082019060010161195d565b509c9b505050505050505050505050565b5f5b838110156119d65781810151838201526020016119be565b50505f910152565b5f81518084526119f58160208601602086016119bc565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f611a2f60608301846119de565b95945050505050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b81811015611a85578551851683529483019491830191600101611a67565b505085810360408701528751808252908201935091508087015f5b83811015611abc57815185529382019390820190600101611aa0565b505050508281036060840152611ad281856119de565b979650505050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611b0f908301856119de565b905061ffff831660808301529695505050505050565b5f805f8060808587031215611b38575f80fd5b8451611b43816113bc565b80945050602080860151611b56816113bc565b80945050604080870151611b69816113bc565b8094505060608088015167ffffffffffffffff811115611b87575f80fd5b8801601f81018a13611b97575f80fd5b8051611ba56116d882611696565b81815260609091028201850190858101908c831115611bc2575f80fd5b928601925b82841015611c235784848e031215611bdd575f80fd5b611be561163c565b8451611bf0816113bc565b815284880151611bff81611550565b8189015284870151611c10816113bc565b8188015282529284019290860190611bc7565b999c989b5096995050505050505050565b5f8251611c458184602087016119bc565b9190910192915050565b5f60208284031215611c5f575f80fd5b81518015158114611902575f80fd5b5f8060408385031215611c7f575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611ca6575f80fd5b919050565b5f805f60608486031215611cbd575f80fd5b611cc684611c90565b9250611cd460208501611c90565b9150604084015163ffffffff81168114611cec575f80fd5b809150509250925092565b80820281158282048414176118ba576118ba611893565b5f82611d2857634e487b7160e01b5f52601260045260245ffd5b50049056fea26469706673582212205bf029ad7970537ca4c3ea87281ad172bb72fbea870d7fc8eb3e0c29cf0b06ea64736f6c63430008180033"

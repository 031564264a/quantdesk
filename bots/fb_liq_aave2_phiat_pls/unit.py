"""fb_liq_aave2_phiat_pls：PulseChain の Phiat（Aave v2 型、LendingPool 0xc14b5de7fbdff428f64aa9e7e240ea342ee9a3a3）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：稼ぎ手 earner-pc（Claude Opus 5.6、2026-12-25）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
earner.md の優先順 0e：型 × チェーンの表の「Phiat Protocol｜Pulse｜約 73 万ドル｜無し」を埋めた。

期待値：小さい。静かな日は 0。割れてから 1 ブロック以上残った分（この単位が今の形で取れる分）は、直近 60 日で全員の合計 約 26 ドル（12-23 の調査、notes/earners/2026-12-23-pulsechain-aave2-c14b5de7.md）。
  180 日では 1 ブロック以上残った取引が 116 件・ガスの後 約 3,996 ドルで、60〜90 日前に集中していた。大きい値下がりの日だけ 1 件 数ドル〜数百ドル。
  その調査は「単独では作らない」と結論した。それでも作ったのは、表の行を全部埋める決まり（0e）と、自分の契約も元手も要らないこと、下の「予想」を測るため。
  いまの大きさ（12-25 00:45、eth_call）：担保のある借り手 139 人・借金 約 5.1 万ドル・担保 約 55 万ドル。健全度 1.3 未満の借金は 約 7,100 ドル、1.5 未満は 約 1.9 万ドル（表の 73 万ドルの大半は、担保が 0 の回収できない借金）。
予想（forecast）：値段は時間でならされているので、ブロックの時刻だけ進めて読むと、割れる前に分かる（12-23 の調査で 9 件中 9 件が 1 ブロック前、5 件が約 2 分前）。
  開いた最初のブロックで取られた分（180 日で 130 件・上乗せの評価 8,146 ドル）は、これで前もって出せるかもしれない。この単位は「何ブロック前に分かったか」を数えるだけで、開く前の依頼は出さない。
うまくいっている印：forecast_cum の seen_before が増える。reserves が 12、with_coll が 120 前後、nearest が出る。値下がりの日に sim_positive_step が 1 以上。
だめな印：fail_kind に market_config_bad・rpc_denied が毎回。割れた人が居るのに sim_revert_* だけ。race_cum が lost_race だけ。
待っている出来事：PLS・HEX・PLSX の値下がり（借金はほぼ DAI・USDC・USDT）。最後に見た清算：ブロック 28,249,950（12-08 ごろ。12-13 より後の約 10 万ブロックは 0 件）。次は値下がりの日。一度きり：いいえ。

まねた相手（LiquidationCall のログ 27,050,000〜28,389,900 と受領書を公開ノードで読んだ。12-25 00:37）：
  契約 0x4e824a3972cbbd0f4efbb00d1d9dbffaef125dae（送り主 0x547a396e22f06735aad0e54820ae10137e5ae792。75 件）
    0xec12c88659bc77be38aab664a20e3d0461982820833e6c02388e222895e90100（27702384。DAI 9,921.67 を返し WPLS 11.84 億を受け取り、PulseX v1 の WPLS/DAI で返して残り 7,149 万 PLS。ガス 93 万 PLS）
    0x801580514860f7a180aee8823a3a6c25f756c4d7542247486110c5d28a777c99（27685286。DAI 3,668.32、残り 2,787 万 PLS、ガス 18 万 PLS）
  契約 0x9cca0835b3179eb28af59ad58c42ffd0b11629cc（送り主 0xc5b37d4bd0f177b46b10a23deeaf236da723e019。28 件）
    0xb823631ef0a9ab28a58f2e759780d0956471ef310dd10537d428dceb60550962（27795251。DAI 4,420.18、残り 6,603 万 PLS、ガス 316 万 PLS）
    0x04594eb8c549a9555ed4e585b353fcfe2cb4ca5f510b21836e27e94b4847a0b7（27796896。PLSX の担保・USDT の借金、残り 2,930 万 PLS）
  0x547a396e は同じ契約でほかの形の取引もする（earners/2026-12-25-pls-forkcopy-firm-silo-sweep）。まねるのは Phiat の清算だけ。
速さ（12-25 に自分で読んだ分）：150 ドルを超える 150 件から等間隔に 9 件を読んだ：取られる 1 ブロック前に割れていたのが 7 件（うち 3 ブロック前にも割れていた 4 件は、どれも PXDC の担保が崩れた時）、同じブロックで割れたのが 2 件。1 ブロックは約 10 秒。
  取った取引はブロックの先頭（番号 0）が 6 件＝先頭の取り合いはある。paper では先に見つけたかを race_cum で数える。
手順（共有の実行契約）：PulseX の池から借金の通貨を先に受け取る（flash swap、手数料 0.29%）→ liquidationCall → 担保を PulseX で WPLS に売る → 返す額ちょうどの借金の通貨を WPLS で買って池に返す → 残りの WPLS が利益（CASH にあるのは WPLS）。
  Phiat の flashLoan は使えない（12-25 00:50、実装 0x05f0d687… のコードに関数が無い）。借りる池は売り買いに使わない池にする：同じ通貨で返すので返す額が決まっていて、送るまでに池の値段が動いても足りなくならない。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aave2_phiat_pls"
CHAIN = "pls"
RELAY = "http://127.0.0.1:8545/paper/pls"

# ---------- 市場の設定（12-25 00:42 に tools/rpc_quick.py で読んで確かめた。資産・オラクルは起動のたびにも読む） ----------
POOL = "0xc14b5de7fbdff428f64aa9e7e240ea342ee9a3a3"       # getReservesList() が 12 資産、getAddressesProvider() ＝ 0x746fe703…、getLendingPool() がこの番地
CLOSE_BPS = 5000                                          # Aave v2 は 1 回に借金の半分まで
WPLS = "0xa1077a294dde1b09bb078844df40758a5d0f9a27"       # オラクルの基準（値段 1e18）。利益もこれで受け取る
DAI = "0xefd766ccb38eaf1dfd701853bfce31359239f305"        # 橋の DAI。PLS のドルの値段はこの逆数で読む
USDC = "0x15d38573d2feeb82e7ad5187ab8c1d52810b1f07"
HEX, PLSX = "0x2b591e99afe9f32eaa6214f7b7629768c40eeb39", "0x95b303987a60c71504d99aa1b13b4da07b0790ab"
MIDS = (DAI, USDC)                                        # 直の池が浅いときの中継
ROUTERS = ("0x98bf93ebf5c380c0e6ae8e192a7e2ae08edacc02",  # PulseX v1（factory() ＝ 0x1715a3e4…）
           "0x165c3410fc91ef562c50559f7d2289febed552d9")  # PulseX v2（factory() ＝ 0x29ea7545…）
FACTORIES = ("0x1715a3e4a142d8b698131108995174f37aeba10d", "0x29ea7545def87022badc76323f373ea1e707c523")   # ROUTERS と同じ順
EARNERS = ("0x4e824a3972cbbd0f4efbb00d1d9dbffaef125dae", "0x60719573beaa21421a92d86657866121c8b21892", "0x9cca0835b3179eb28af59ad58c42ffd0b11629cc",
           "0x3914a74bdaf8f09f95b45bc287d209e458f3466f", "0x4b3f953277b607d069e4aa92c417101440b66015")
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
ZERO = "0x" + "0" * 40
DRY_ADDR = "0x00000000000000000000000000000000000fb2c6"    # 仮の置き場所（共有の実行契約をここに置いて試す）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"   # 仮の owner（RUNTIME の owner と同じ）
E18 = 10 ** 18
SIM_GAS = 10_000_000
GAS_FALLBACK = 1_400_000                                   # 相手の清算は 54 万〜87 万。共有の契約の分を足した目安
MC_CHUNK = 100
MARKET_TTL = 6 * 3600
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 5_000, 500, 2, 6
FWD_START, FWD_MAX_LAG = 5_000, 90_000                     # 公開ノードの多くは 10 万ブロックより古いログを断る
MAX_BORROWERS = 5_000
SWEEP_N = 200                                              # 担保か借金が無かった人を 1 回に読み直す数
MIN_DEBT_USD = 2.0                                         # これ未満は塵（ガス代 約 0.3〜5 ドルに届かない）
ASK_GAP, ASK_MAX = 30, 10  # 割れたままの人の依頼を出し直す間隔（秒）と、同じ機会の回数の上限（空振りのガス代を抑える）
MAX_CANDIDATES = 4
SIZES = ((1, 1), (1, 2), (1, 5), (1, 20))                  # 1 回に返せる額（借金の半分）に対する割合
BONUS_MAX = 11500                                          # 上乗せの最大（PLSX・INC）
SKIP_FAIL_SEC = 25
STEP_BUDGET_SEC = 24
NEAR_HF, POLL_SEC, POLL_FOR = 1.02, 3, 20                  # 近い人が居る間は、1 回の中でも新しいブロックを待って読み直す

AHEAD, SLOT_SEC, FORECAST_HF = (1, 3, 12), 10, 1.05        # 何ブロック先の時刻まで進めて読むか。健全度がこれ未満の人だけ
SEED_TO = 28_389_900       # Borrow のログをここまで読んで作った一覧（17,906,816〜。担保があり借金が 0.5 ドルを超える人だけ）
SEED_HEX = """
01be9668fc11a9bcb0df74344dabd32864da9027 023b9bf246d151cf99cc5ec2cf8c8f23947ae9c1 0309146e7b8baefa23f193632ef74602768af954
0471f9ec59c0cfe605f3bf517e0ac6de6d6e7929 095fe504c6df7ce223465d8400ac4f4d41aa6a1b 0b1f3383f019551d3939e8e0335f38f58ac2e570
0bfb556ea745aa6d28d2f9e3db802c39a7068fec 12b65f98d2f84f6e833efc0d75ec591d2e544b62 19388bd91f23e77d70692409af0142bbe6de7f8e
1bf9679149976a02c4bd8da92277868558ed101d 1efb7f1b4d38acf1eb748aa4c60c706c92a907e5 1fe53aa26eea3a074933870a07ec0c21652f9468
20683450dd7c970dae34703af64e96e2ef244440 20ad371af57ba1932068e734e3cf2144f2710192 2474c5325a9f088fe71c173b45990b09b82da317
2ba4c61b674ab6f242db5a89aa897a5e57ea6a3a 2c2b7a919c1e14776895591b5fef7e966cf2b4b6 2d385e887a23ba4512c7b1e6e7c01bc41eb9de3c
3247e9a9b64baeaa342d22e43b0e7e34c678e265 394b8bfd77678f424a73d5ddb7abb41c34f1a821 3bd98d1b741e3ef45a59080f24c93be604cba5b6
3cb4ffe1b0de47ff31213beadc42ebc14ce7af12 3d6ce320de9eea75b93ab05fbad5abeaf0242171 3e49bc343ce15b4ec8f1c2babcf0ad01cba6fc1b
3f9a79cf2b55e215cd546c8815acf1928ef11b15 3fb8cfce6c83f47444421c155cee71066d9332e7 3fc6c6f1b58986bb2895a18048a915b0717c8485
407ad0f23f5ded868c5d10569bd73b06261f5556 412d858829f32f8814762b101d7045167620ad7b 43fb70a5474442514e740978c486f583dafe78ff
46ae36a45b46bdd2712b09771d14e60d6eb04477 48015609695b4d94e9401d8ae8fbdbcbd25effa5 48911f1564331b05264dcfca6fbea9c54702eacb
4aacc290d39da7d321d896b940cb5382f8a3cab9 4ee83ceeb3347ddab2d94ed00bc75c99982e794c 4f6fab07c904fdaf72e7f5253e3804233047cbed
4fd52f2ac49c7a0317aaa63bbedbf136f6b0cd0c 50f2e4ecf8f260be956ff518b333e5e0c0287502 53696a21d45d22d84f1299622fe1070251706db6
553ec9f7a16e68d2fea27b28fc4db655d6677e40 583b51865b143d258d4929f67aa7b484ab9db643 5890e01db84a970f31a1375445b1fb2fefec2597
592c0eeef472be9ca421b5abc7b2d9fee11de96c 5ade4454339c1a576b99df981c2dd87bd9214a8b 600d8915d04e624d3eb01617445b318489e75c41
602891f78d87a870b303a4d54027c31c4b02f26e 66b6ce446853e4eab8fe9d625a25713ff6f4e47c 6759fae05e2abd2dc41455b982a3761f3220effe
67c717434d5ec1b0266f9fb384eba3e88f49102d 6ec9ae086655c5c0a35fa1c1f0acc642de50c180 73fcbecd01912e7f2ab0a708e58b2c059a0f9d90
783dbaaf1fa8e5ac404e576cc038a0012749f043 7852fb77fd449b66d344f1d093340377a7d0ebf2 7a116d6454da54981e3e24334a9f55df27275c41
7c96b9a82d75654c146041d849d592559bf5e256 7ee9075b45f1a5063a7d0ce7e3c96d3d874d1aa7 807816eef7925fde5dff9d5cad82948ea5175a10
809aceab653099092966abf6cfb10fc3aa4374e3 80f15f9678e32339b8781754e703357d7622357d 814d2309209711730a2c30d0bbef135a6f74b864
82c669694a4f4e652dd99710cbe7ae8df1964852 83fda4302d613ce85713c797573a82d47889a1d5 870125ee3600b95758121dd975c62979617241c4
8e40bd80d89b690268a80d7d4ba4d74446836f24 9029f8ad65382a42e506c95c9160f6f438933cad 90af5c53a466ca247d8e0f7d2a4971aa2decb4ea
910119bdedd4308c31e2c8025416d9cbd6f1ad0d 929d992c41c59ae866f633f09e437404c8a30cb7 9bf55a2e39e611afd191ae933ebfd822190a80f1
9cdb9392755e0cbd4bd60f2893446317d58cf168 9dc7283dff33703508c1d510e75c3f10c562b545 9df1c93b9cee7c3779a08fe4e26d021c0256df12
9e7816d70bb2ee4d276f81af8eeb54c79d004eca 9e85a58751538d45e3131ef79a7b4b6c8a2f4cc0 9e982044d2538d5a51135e4a0e9a963065f0e907
a07936123bb2472042a488d5a98a8ed356a003ae a79ea88eed583d0566007407964fd8203d76ce47 aac42d1be16768ee632fff1acf83c6a23405bb0b
af874152eea8acde7a362281016b61972d813d4d b1621386b584da92d8386368b47f2a6d51246cb7 b50bd95baa25187c1025a6551358e409fcc1c556
b51745ef6f44180b93c392fee0542b0f52afc6da b5ef4d598fc62dfe154efbcafcb25d9c9db90e8c b63859a8a515704a0c28bf59c98341da8b04fc1b
b691b4b6d0ed845a306b5fef8be9a80dfca4fdfa b7f4547af2c705ae90e26a4386c5c45a92a0a99f b80cdc02f00a73e9739bf1419c0d4696604b794c
b82fc8e3e5c84d1df20256815cde657486863901 ba56fac80ec66640abf672bdee312784e43075dd baa90e8ba6374e300fa03b4e2c8aeb3fa5e0c316
bc139b53cfdd3fe47d3c6f644faab7a6deb0cdc2 bcf4f02845476d22e816f04627cd653285274017 bdb2c6b031667171a957fe82465c21986152845d
be367539804ed381dcee8d83fa305b2f237b7162 beb90b87629892a9fe9d47df81b2f87ab7a9ba8f c1285f5150b9cfe2c8b7cab36a08937797df3ee7
c323cfc88c1f73c3505f1fe28dee82061281ec2c c6da8506f1390adc9f3cdc7d9a47ead1f43fdb16 ca05cefbc2cc941d396cea47872d0599fc2a4b41
cb8cda46cf4f60df8ed992958b151131fa331f91 cb9ae7b2dc7988e3f32cb22f6c3bd3f145702e02 cbfc5782b0d7716526d71c69f040e67ad17b0b68
cf7f0de70bf31c80fd15f31d71efe0f2c703e336 d3f1070b46e2aad65733e5a6d1cfd029c67b0791 d4386a878b76715537b2f030f11a4ac933906daf
d4d505e87f6d6a11634154e4e7117bb81b96d3f9 d6c042b2efd754b9a14298d02e9701e5db42065b dd15c20786006de6b2f74cec62f98b51ef3a5f8f
ddb3902a229fd72f755294b9283636bbd6cef655 e1c09fb98f58d2057ead446de9963c6f806892f5 e3c0e5ce82af1b98d56a5fb5477bf88717c008e5
e58b42ebe513513499bb92449c9b4a61901e8e71 e5d09b9d93aca32de51128632c9c43c6aae41ac2 e87fbdcbc9ec52166088be8931d5e583c8132d56
e8869dfe6492c4f6f078ba74c651b4808bfb784b e8c5b54185df875b2a772754b7ff3da28db67433 ea67436b5bfb9e3bdfaf7ce7e9ca4b63eb3b0883
eab2a34ee03fb2a3f7f78e37a0d686e57aed4716 ed39b8e59fb75736544bb22b78e694330aa76a56 eff545410ff9dc9db4bc3f22a4a8d431ca5257d6
f2a5ae2c1150e744462f72e139aafc0ac9435456 f4318030b226fcbca988851faf6db39734e771ce fed7ba81d407f01d36b7f1299105270e8b80c2cd
"""

SESSION = requests.Session()


def sel(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return k.digest()[:4]


def topic(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


T_LIQ = topic("LiquidationCall(address,address,address,uint256,uint256,address,bool)")
T_BORROW = topic("Borrow(address,address,address,uint256,uint256,uint256,uint16)")       # topics[2] = 借り手
STEP = "(address,address,address,uint256,bytes)[]"      # 共有の実行契約の手順：(呼ぶ先, 呼び返す相手, 残高に置き換える通貨, 位置, 中身)
S_RUN = sel("run(" + STEP + ",address,uint256,address[])")
S_PSWAP, S_PAIR, S_TRANSFER = sel("swap(uint256,uint256,address,bytes)"), sel("getPair(address,address)"), sel("transfer(address,uint256)")
S_LIQCALL = sel("liquidationCall(address,address,address,uint256,bool)")
S_APPROVE, S_BALANCE, S_DECIMALS = sel("approve(address,uint256)"), sel("balanceOf(address)"), sel("decimals()")
S_SELL = sel("swapExactTokensForTokensSupportingFeeOnTransferTokens(uint256,uint256,address[],address,uint256)")
S_BUY = sel("swapTokensForExactTokens(uint256,uint256,address[],address,uint256)")
S_OUT, S_IN = sel("getAmountsOut(uint256,address[])"), sel("getAmountsIn(uint256,address[])")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_RESERVES, S_PROVIDER, S_ORACLE = sel("getReservesList()"), sel("getAddressesProvider()"), sel("getPriceOracle()")
S_RDATA, S_USERCONF, S_ACCOUNT = sel("getReserveData(address)"), sel("getUserConfiguration(address)"), sel("getUserAccountData(address)")
S_PRICE, S_NOW = sel("getAssetPrice(address)"), sel("getCurrentBlockTimestamp()")
E_STEP, E_NOPROFIT = sel("StepFailed(uint256,bytes)"), sel("NoProfit(uint256,uint256)")
DEADLINE = 2 ** 40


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


def unwrap(data):
    """StepFailed(番号, 中身) を内側までほどく → (番号の並び, いちばん内側のバイト列)"""
    path = []
    while data[:4] == E_STEP and len(path) < 6:
        try:
            i, data = decode(["uint256", "bytes"], data[4:])
        except Exception:  # noqa: BLE001
            break
        path.append(i)
    return path, data


def classify_revert(e):
    """試算の取り消し → (理由コード, 細かい名前)。手順：外 0 ＝ 池から借りる（中 0 承認・1 清算・2 から売り買いと返済）、外 1 から ＝ 利益を売る。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d:
        path, inner = unwrap(bytes.fromhex(d[2:]))
        name = "0x" + inner[:4].hex() if len(inner) >= 4 else "revert_no_data"
        if inner[:4] == bytes.fromhex("08c379a0"):
            try:
                name = decode(["string"], inner[4:])[0][:60]
            except Exception:  # noqa: BLE001
                pass
        if len(path) == 1 and path[0] == 0:
            return "sim_revert_swap", "repay_short:" + name
        return ("sim_revert_protocol" if len(path) < 2 or path[1] < 2 else "sim_revert_swap"), name
    if "revert" in str(e).lower():
        return "sim_revert_protocol", "revert_no_data"
    return rpc_kind(e), "rpc"


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


# ---------- 取引を作る ----------

def premium(amount):
    """池に同じ通貨で返すときの上乗せ（PulseX の手数料 0.29%）。端数の切り上げで 2 目盛り足す。"""
    return amount * 10_000 // 9_971 + 2 - amount


def sell_steps(me, router, path):
    """手元の path[0] を全部売る（量は契約が残高に書き換える）。"""
    return [(path[0], ZERO, path[0], 36, S_APPROVE + encode(["address", "uint256"], [router, 0])),
            (router, ZERO, path[0], 4, S_SELL + encode(["uint256", "uint256", "address[]", "address", "uint256"], [0, 0, list(path), me, DEADLINE]))]


def buy_steps(me, router, path, out):
    """手元の path[0] で path[-1] をちょうど out だけ買う（払う上限は残高の全部）。承認は使わなかった分を 0 に戻す。"""
    return [(path[0], ZERO, path[0], 36, S_APPROVE + encode(["address", "uint256"], [router, 0])),
            (router, ZERO, path[0], 36, S_BUY + encode(["uint256", "uint256", "address[]", "address", "uint256"], [out, 0, list(path), me, DEADLINE])),
            (path[0], ZERO, ZERO, 0, S_APPROVE + encode(["address", "uint256"], [router, 0]))]


def run_data(me, lender, coll, debt, user, amount, sell, buy, min_profit=1):
    """本番で送るのと同じ calldata（共有の実行契約の run）。lender は (池, 借金の通貨が token0 か)。sell・buy は (ルーター, 道) か None。利益は WPLS。
    途中の通貨は全部 sweep に書く：残れば送る係の閉じ込めの確認に見える（契約の中に黙って残さない）。"""
    inner = [(debt, ZERO, ZERO, 0, S_APPROVE + encode(["address", "uint256"], [POOL, amount])),
             (POOL, ZERO, ZERO, 0, S_LIQCALL + encode(["address", "address", "address", "uint256", "bool"], [coll, debt, user, amount, False]))]
    after = []
    if coll == debt:
        after = sell_steps(me, *sell) if sell else []           # 返した残りだけを売る
    else:
        inner += sell_steps(me, *sell) if sell else []
        inner += buy_steps(me, buy[0], buy[1], amount + premium(amount)) if buy else []
    inner.append((debt, ZERO, ZERO, 0, S_TRANSFER + encode(["address", "uint256"], [lender[0], amount + premium(amount)])))
    steps = [(lender[0], lender[0], ZERO, 0, S_PSWAP + encode(["uint256", "uint256", "address", "bytes"],
              [amount if lender[1] else 0, 0 if lender[1] else amount, me, encode([STEP], [inner])]))] + after
    mids = [t for r in (sell, buy) if r for t in r[1]]
    sweep = [t for t in dict.fromkeys([coll, debt] + mids) if t != WPLS]
    return S_RUN + encode([STEP, "address", "uint256", "address[]"], [steps, WPLS, max(1, min_profit), sweep])


def paths(a, b):
    return [[a, b]] + [[a, m, b] for m in MIDS if m not in (a, b)]


def best_path(a, b, amount, exact_out=False, block="latest"):
    """a → b のいちばん良い (ルーター, 道) と量。exact_out なら b をちょうど amount 買うのに要る a。見つからなければ (None, 0)。"""
    ks = [(r, p) for r in ROUTERS for p in paths(a, b)]
    got = []
    for k, (ok, ret) in zip(ks, multicall([(r, (S_IN if exact_out else S_OUT) + encode(["uint256", "address[]"], [amount, p])) for r, p in ks], block)):
        if ok and len(ret) >= 64:
            v = decode(["uint256[]"], ret)[0]
            got.append((v[0] if exact_out else v[-1], k))
    got = [g for g in got if g[0] > 0]
    if not got:
        return None, 0
    v, k = min(got, key=lambda g: g[0]) if exact_out else max(got, key=lambda g: g[0])
    return k, v


def edges(route):
    """道が使う池の印 {(ルーターの番号, 通貨の組)}"""
    return {(ROUTERS.index(route[0]), frozenset(x)) for x in zip(route[1], route[1][1:])} if route else set()


def pick_lender(state, debt, amount, used, block="latest"):
    """借金の通貨を貸す池：売り買いに使わない池のうち、いちばん深いもの。→ (池, 借金の通貨が token0 か) か None"""
    ps, at = state.setdefault("lenders", {}), state.setdefault("lenders_at", {})
    pools = ps.get(debt) or []
    if not pools and time.time() - at.get(debt, 0) >= 600:      # 12-27：「池が無い」は 10 分だけ覚える（前はずっと）
        ks = [(i, t) for i in range(len(FACTORIES)) for t in dict.fromkeys((WPLS, DAI, USDC, HEX, PLSX)) if t != debt]
        got = multicall([(FACTORIES[i], S_PAIR + encode(["address", "address"], [debt, t])) for i, t in ks])
        pools = [[i, t, word_addr(r[:32])] for (i, t), (ok, r) in zip(ks, got) if ok and len(r) >= 32 and word_addr(r[:32]) != ZERO]
        if all(ok and len(r) >= 32 for ok, r in got):            # 1 つでも読めなかった答えは、この 1 回だけ使って覚えない
            ps[debt], at[debt] = pools, int(time.time())
    free = [p for p in pools if (p[0], frozenset((debt, p[1]))) not in used]
    cash = [(word_int(r) if ok and len(r) >= 32 else 0, p) for p, (ok, r) in zip(free, multicall([(debt, S_BALANCE + addr_word(p[2])) for p in free], block))]
    cash = [c for c in cash if c[0] > amount * 102 // 100]
    if not cash:
        return None
    p = max(cash, key=lambda c: c[0])[1]
    return p[2], int(debt, 16) < int(p[1], 16)


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（WPLS の量）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない（12-18 P69）。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))


# ---------- 市場と借り手 ----------

def load_market(state, now):
    rs = state.get("reserves")
    if rs and now - state.get("market_t", 0) < MARKET_TTL:
        return
    try:
        assets = [a.lower() for a in decode(["address[]"], call(POOL, S_RESERVES))[0]]
        oracle = word_addr(call(word_addr(call(POOL, S_PROVIDER)[:32]), S_ORACLE)[:32])
    except RpcError as e:
        if rs:                   # 読み直しだけの失敗なら、前に読んだ一覧で続ける
            return
        if "revert" in str(e).lower():
            raise ValueError("market_config_bad") from None
        raise
    res = multicall([(POOL, S_RDATA + addr_word(a)) for a in assets] + [(a, S_DECIMALS) for a in assets])
    n, out = len(assets), {}
    for i, a in enumerate(assets):
        (ok, r), (okd, rd) = res[i], res[n + i]
        if not ok or len(r) < 32 * 12 or not okd or len(rd) < 32:
            continue
        cf = word_int(r)
        out[a] = {"a": word_addr(r[224:256]), "s": word_addr(r[256:288]), "v": word_addr(r[288:320]), "id": word_int(r, 11), "dec": word_int(rd),
                  "lt": (cf >> 16) & 0xFFFF, "lb": (cf >> 32) & 0xFFFF, "active": cf >> 56 & 1}
    if WPLS not in out or oracle == ZERO:
        raise ValueError("market_config_bad")
    state.update({"reserves": out, "oracle": oracle, "market_t": now})


def read_prices(state, block="latest"):
    a = list(state["reserves"])
    return {x: (word_int(r) if ok and len(r) >= 32 else 0) for x, (ok, r) in zip(a, multicall([(state["oracle"], S_PRICE + addr_word(x)) for x in a], block))}


def pls_usd(prices):
    """PLS のドルの値段：オラクルの DAI（PLS 建て、18 桁）の逆数。おかしければ 0。"""
    p = prices.get(DAI, 0)
    u = E18 / p if p > 0 else 0.0
    return u if 1e-8 < u < 1 else 0.0


def parse_logs(logs):
    """→ (借り手の集合, 清算 [{block, tx, liquidator, user}])"""
    users, liqs = set(), []
    for lg in logs:
        t = lg.get("topics") or [""]
        if t[0] == T_BORROW and len(t) >= 3:
            users.add("0x" + t[2][-40:].lower())
        elif t[0] == T_LIQ and len(t) >= 4:
            d = bytes.fromhex(lg["data"][2:])
            u = "0x" + t[3][-40:].lower()
            users.add(u)
            liqs.append({"block": int(lg["blockNumber"], 16), "tx": lg.get("transactionHash"), "liquidator": word_addr(d[64:96]), "user": u})
    return users, liqs


def scan(state, head, res):
    """新しいログを読む。→ (新しい清算の一覧)。一覧の種は最初の 1 回と、種が変わった時に足す。"""
    known = state.setdefault("known", {})
    if state.get("seed_n") != len(SEED_HEX):
        for u in SEED_HEX.split():
            known.setdefault("0x" + u, 1)
        state["seed_n"] = len(SEED_HEX)
    tip = max(0, head - LOG_LAG)
    state.setdefault("fwd", SEED_TO)
    if tip - state["fwd"] > FWD_MAX_LAG:
        state["fwd"] = tip - FWD_START
        state["scan_jumped"] = state.get("scan_jumped", 0) + 1
    fresh = []
    for _ in range(FWD_CHUNKS):
        chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
        frm = state["fwd"]
        to = min(frm + chunk - 1, tip)
        if frm > to:
            break
        try:
            users, liqs = parse_logs(rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": POOL}], 30) or [])
        except Exception as e:  # noqa: BLE001
            k = rpc_kind(e)
            fail(res, k, "logs:" + str(e)[:120])
            if k == "rpc_range":
                state["chunk"] = max(MIN_CHUNK, chunk // 2)
            break
        for u in users:
            known[u] = 1         # 1 ＝ 毎回読む
        fresh += liqs
        state["fwd"] = to + 1
    return fresh


def read_accounts(users, block="latest"):
    """→ {借り手: (担保, 借金, 健全度)}（PLS 建て、18 桁）"""
    out = {}
    for u, (ok, r) in zip(users, multicall([(POOL, S_ACCOUNT + addr_word(u)) for u in users], block)):
        if ok and len(r) >= 192:
            out[u] = (word_int(r, 0), word_int(r, 1), word_int(r, 5) / 1e18)
    return out


def watch(state, usd, res):
    """担保と借金のある人は全員を毎回、無い人は少しずつ読む。→ 割れている人 [(借り手, 借金のドル, 健全度)]（大きい順）"""
    known = state["known"]
    live = [u for u, v in known.items() if v]
    idle = [u for u, v in known.items() if not v]
    at = state.get("sweep_at", 0) % len(idle) if idle else 0
    idle = idle[at:at + SWEEP_N]
    state["sweep_at"] = at + len(idle)
    acct = read_accounts(live + idle)
    for u, (c, d, _h) in acct.items():
        known[u] = int(c * usd / E18 > 0.5 and d * usd / E18 > 0.5)
    if len(known) > MAX_BORROWERS:
        for u in [u for u, v in known.items() if not v][:len(known) - MAX_BORROWERS]:
            known.pop(u)
    ok = {u: v for u, v in acct.items() if known.get(u)}
    near = sorted((h, u) for u, (_c, d, h) in ok.items() if h >= 1 and d * usd / E18 >= MIN_DEBT_USD)
    res.update({"known": len(known), "with_coll": len(ok), "debt_usd": round(sum(v[1] for v in ok.values()) * usd / E18),
                "nearest": [{"user": u, "hf": round(h, 4), "debt_usd": round(ok[u][1] * usd / E18, 2)} for h, u in near[:3]],
                "min_hf": round(near[0][0], 4) if near else None})
    state["near"] = [[u, h] for h, u in near if h < FORECAST_HF][:MC_CHUNK - 1]
    bad = [(u, d * usd / E18, h) for u, (_c, d, h) in ok.items() if h < 1]
    res["unhealthy_accounts"] = len(bad)
    return sorted((b for b in bad if b[1] >= MIN_DEBT_USD), key=lambda b: -b[1])


def positions_of(state, user, block="latest"):
    """→ (担保 {通貨: 量}, 借金 {通貨: 量})。担保は、使う印があり、清算の線が 0 でなく、動いている資産だけ。"""
    rs = state["reserves"]
    ks = [(a, k) for a in rs for k in ("a", "v", "s")]
    got = multicall([(rs[a][k], S_BALANCE + addr_word(user)) for a, k in ks] + [(POOL, S_USERCONF + addr_word(user))], block)
    conf = word_int(got[-1][1]) if got[-1][0] and len(got[-1][1]) >= 32 else 0
    colls, debts = {}, {}
    for (a, k), (ok, r) in zip(ks, got):
        v = word_int(r) if ok and len(r) >= 32 else 0
        if not v or not rs[a]["active"]:
            continue
        if k != "a":
            debts[a] = debts.get(a, 0) + v
        elif rs[a]["lt"] and conf >> (2 * rs[a]["id"] + 1) & 1:
            colls[a] = v
    return colls, debts


# ---------- 試算 ----------

def pairs_of(state, prices, colls, debts):
    """担保と借金の大きい方から 2 つずつの組。返す額は、借金の半分と、担保で足りる額の小さい方。"""
    rs = state["reserves"]
    val = lambda a, v: v * prices.get(a, 0) // 10 ** rs[a]["dec"]  # noqa: E731
    cs = sorted(colls, key=lambda a: -val(a, colls[a]))[:2]
    ds = sorted(debts, key=lambda a: -val(a, debts[a]))[:2]
    out = []
    for c in cs:
        for d in ds:
            if not prices.get(c) or not prices.get(d):
                continue
            half = debts[d] * CLOSE_BPS // 10_000
            cap = val(c, colls[c]) * 10_000 // rs[c]["lb"] * 10 ** rs[d]["dec"] // prices[d] * 999 // 1000 if rs[c]["lb"] else 0
            amt = min(half, cap)
            if amt > 0:
                out.append({"coll": c, "debt": d, "amount": amt, "usd_pls": val(d, amt)})
    return sorted(out, key=lambda p: -p["usd_pls"])


def simulate(state, prices, user, pair, deadline, reverts, block="latest"):
    """本番と同じ取引を、大きさを変えて eth_call する。→ 最良の {amount, sell, buy, profit}（WPLS の量）か None"""
    rs, c, d = state["reserves"], pair["coll"], pair["debt"]
    best = None
    for num, den in SIZES:
        amt = pair["amount"] * num // den
        if amt <= 0 or time.time() > deadline:
            break
        got = amt * prices[d] * 10 ** rs[c]["dec"] * rs[c]["lb"] // (10 ** rs[d]["dec"] * prices[c] * 10_000)      # 受け取る担保の見込み
        sell = buy = None
        if c == d:
            left = got - amt - premium(amt)
            if left <= 0:
                continue
            sell = best_path(c, WPLS, left, block=block)[0] if c != WPLS else None
        else:
            sell = best_path(c, WPLS, got, block=block)[0] if c != WPLS else None
            buy = best_path(WPLS, d, amt + premium(amt), True, block)[0] if d != WPLS else None
        if (c != WPLS and not sell) or (c != d and d != WPLS and not buy):
            reverts.append(("sim_revert_route", "no_pool"))
            continue
        lender = pick_lender(state, d, amt, edges(sell) | edges(buy), block)
        if not lender:
            reverts.append(("sim_revert_route", "no_lender"))
            continue
        # 最低利益をわざと大きくして呼び、NoProfit に出る額を利益として読む（取り消しなので状態は変わらない）
        try:
            call(DRY_ADDR, run_data(DRY_ADDR, lender, c, d, user, amt, sell, buy, 2 ** 200), frm=DRY_OWNER, override={DRY_ADDR: {"code": RUNTIME}}, block=block)
            continue
        except Exception as e:  # noqa: BLE001
            data = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
            if data[:4] != E_NOPROFIT:
                reverts.append(classify_revert(e))
                continue
            profit = word_int(data[4:])
        if best is None or profit > best["profit"]:
            best = {**pair, "amount": amt, "sell": sell, "buy": buy, "lender": lender, "profit": profit}
    return best


def gas_of(b, user):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(DRY_ADDR, b["lender"], b["coll"], b["debt"], user, b["amount"], b["sell"], b["buy"]).hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", {DRY_ADDR: {"code": RUNTIME}}]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail", []) + [detail[:160]])[-6:]


def judge_races(state, fresh, before, res):
    """他人の清算と見比べる：先にガス後プラスの試算ができていた → won_race、知っていたのにできていなかった → lost_race。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    eps, by = state.setdefault("episodes", {}), state.setdefault("liquidators", {})
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep = eps.pop(lq["user"], None)
        k = "won_race" if ep and ep["block"] < lq["block"] else "lost_race" if ep or lq["user"] in before else "unknown"
        cum[k] += 1
        if k == "lost_race":
            fail(res, "race_lost")
        f = state.get("forecast", {}).get(lq["user"])
        fs = state.setdefault("forecast_cum", {"seen_before": 0, "not_seen": 0, "blocks_ahead": []})
        if f and f["first"] < lq["block"] <= f["last"] + AHEAD[-1]:
            fs["seen_before"] += 1
            fs["blocks_ahead"] = (fs["blocks_ahead"] + [lq["block"] - f["first"]])[-30:]
        elif f and f["first"] < lq["block"]:
            fs["late"] = fs.get("late", 0) + 1      # 12-27：見込んだ先（最大 12 ブロック）を過ぎてからの清算。前は 30 ブロック後でも「先に見えていた」に数えた
        else:
            fs["not_seen"] += 1
        state["race_last"] = (state.get("race_last", []) + [{**lq, "result": k, "our_block": (ep or {}).get("block"), "our_net_usd": (ep or {}).get("net_usd")}])[-10:]
    if len(by) > 100:
        state["liquidators"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:50])


def forecast(state, res, head, usd):
    """近い人の健全度を、ブロックの時刻だけ AHEAD ブロック分進めて読む。割れると出た人を、最初に分かったブロックと一緒に覚える（依頼は出さない）。"""
    near = [u for u, h in state.get("near", [])]
    fc = state.setdefault("forecast", {})
    for u in [u for u, v in fc.items() if head - v["last"] > 40]:
        fc.pop(u)
    if not near:
        return
    ts = int(rpc("eth_getBlockByNumber", ["latest", False])["timestamp"], 16)
    data = "0x" + (S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(POOL, S_ACCOUNT + addr_word(u)) for u in near] + [(MULTICALL3, S_NOW)]])).hex()
    for n in AHEAD:
        got = decode(["(bool,bytes)[]"], bytes.fromhex(rpc("eth_call", [{"to": MULTICALL3, "data": data}, "latest", {}, {"time": hex(ts + n * SLOT_SEC)}])[2:]))[0]
        if not got[-1][0] or word_int(got[-1][1]) != ts + n * SLOT_SEC:
            res["time_override_ignored"] = 1          # 時刻の上書きを無視するノードの答えは使わない
            return
        for u, (ok, r) in zip(near, got):
            if ok and len(r) >= 192 and word_int(r, 5) < E18 and word_int(r, 1) * usd / E18 >= MIN_DEBT_USD:
                if u in fc and head > fc[u]["last"] + AHEAD[-1]:
                    fc.pop(u)     # 間が空いた見込みは、別の見込みとして数え直す（12-27）
                f = fc.setdefault(u, {"first": head, "ahead": n, "debt_usd": round(word_int(r, 1) * usd / E18, 2)})
                f["last"] = head
    res["forecast"] = [{"user": u, **f} for u, f in list(fc.items())[:5]]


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


def look(state, res, head, prices, usd, gas_price, t0):
    """1 つのブロックを見る：割れた人を探し、試算し、プラスなら依頼を出す。"""
    bad = watch(state, usd, res)
    eps, skip = state.setdefault("episodes", {}), state.setdefault("skip", {})
    now, names = time.time(), {b[0] for b in bad}
    for u, f in state.get("forecast", {}).items():
        if u in names and head <= f["last"] + AHEAD[-1]:
            f["last"] = head     # 見込みどおり割れた人は、割れている間は見込みの続き（judge_races の late と分ける）
    for u in [u for u in eps if u not in names and head - eps[u]["block"] > 40]:
        eps.pop(u)               # 取られた時の見比べに使うので、割れていない状態になっても約 7 分は残す
    for u in [u for u, t in skip.items() if t <= now]:
        skip.pop(u)
    for user, debt_usd, hf in [b for b in bad if b[0] not in skip][:MAX_CANDIDATES]:
        if time.time() > t0 + STEP_BUDGET_SEC:
            res["budget_cut"] = 1
            break
        res["opportunities"] += 1
        reverts, best = [], None
        try:
            for pair in pairs_of(state, prices, *positions_of(state, user)):
                b = simulate(state, prices, user, pair, t0 + STEP_BUDGET_SEC, reverts)
                if b and (best is None or b["profit"] > best["profit"]):
                    best = b
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        for _k, name in reverts:
            res["revert_detail"][name] = res["revert_detail"].get(name, 0) + 1
        c = {"user": user, "hf": round(hf, 5), "debt_usd": round(debt_usd, 2), "block": head}
        if best is None:
            c["result"] = reverts[0][0] if reverts else "price_unreliable"
            fail(res, c["result"])
            skip[user] = now + SKIP_FAIL_SEC
            res["candidates"].append(c)
            continue
        gas, src = gas_of(best, user)
        cost = gas * gas_price
        net = (best["profit"] - cost) * usd / E18
        c.update({"result": "sim_ok" if net > 0 else "sim_negative", "coll": best["coll"], "debt": best["debt"], "amount": str(best["amount"]),
                  "profit_usd": round(best["profit"] * usd / E18, 4), "gas": gas, "gas_src": src, "gas_usd": round(cost * usd / E18, 4), "net_usd": round(net, 4)})
        res["candidates"].append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[user] = now + SKIP_FAIL_SEC
            continue
        me, old = executor(), eps.get(user)
        if me is None:           # 共有の契約がまだ無い間は、プラスを数えるだけで依頼は出さない
            res["no_executor"] = 1
        elif ask_ok(state, eps, user, now):
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル", "data": "0x" + run_data(
                me, best["lender"], best["coll"], best["debt"], user, best["amount"], best["sell"], best["buy"], min_profit_floor(best["profit"], best["profit"] * usd / E18, cost * usd / E18)).hex()})
        if old:
            old["sent"] = int(bool(old.get("sent")) or me is not None)
        else:                    # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "net_usd": round(net, 4), "sent": int(me is not None)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    if not bad:
        fail(res, "no_opportunity")


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    try:
        load_market(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "プールの資産・オラクルが読めない")
        res["errors"] += 1
        return
    before = set(state.get("known", {}))
    judge_races(state, scan(state, head, res), before, res)
    polls = 0
    while True:
        prices = read_prices(state)
        usd = pls_usd(prices)
        if usd <= 0:
            fail(res, "price_unreliable", "DAI のオラクルの値段がおかしい")
            break
        gas_price = int(rpc("eth_gasPrice", []), 16)
        if gas_price <= 0:                  # 12-29：ガス単価 0 を、ガス代 0 の黒字と数えない
            fail(res, "price_unreliable", "ガス単価が 0")
            break
        look(state, res, head, prices, usd, gas_price, t0)
        if not res.get("intents"):          # 依頼が出た回は、測るより先に返す
            try:
                forecast(state, res, head, usd)
            except Exception as e:  # noqa: BLE001
                fail(res, rpc_kind(e), "forecast:" + str(e)[:120])
        polls += 1
        # 近い人が居る間だけ、新しいブロックを待って読み直す。依頼が出たら、すぐ返して送る係に渡す
        if res.get("intents") or (res.get("min_hf") or 9) > NEAR_HF:
            break
        new = head
        while new <= head and time.time() - t0 < POLL_FOR:
            time.sleep(POLL_SEC)
            new = int(rpc("eth_blockNumber", []), 16)
        if new <= head:
            break
        head = new
    by = state.get("liquidators", {})
    res.update({"head": head, "polls": polls, "reserves": len(state["reserves"]), "pls_usd": usd, "race_cum": state.get("race_cum"), "race_last": state.get("race_last", [])[-3:],
                "scan": {"fwd": state.get("fwd"), "chunk": state.get("chunk", LOG_CHUNK), "jumped": state.get("scan_jumped", 0)}, "forecast_cum": state.get("forecast_cum"), "open_episodes": len(state.get("episodes", {})),
                "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5], "earner_seen": sum(by.get(e, 0) for e in EARNERS),
                "candidates": res["candidates"][-5:], "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, "revert_detail": {}, "candidates": []}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e) if isinstance(e, (RpcError, requests.RequestException)) else "internal", (type(e).__name__ + ": " + str(e))[:160])
        res["errors"] += 0 if isinstance(e, (RpcError, requests.RequestException)) else 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。テストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"

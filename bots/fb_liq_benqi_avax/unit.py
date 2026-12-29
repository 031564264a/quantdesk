"""fb_liq_benqi_avax：Avalanche の Benqi（Compound v2 型、Comptroller 0x486af395…）の清算を、本番で送るのと同じ取引の eth_call で
試算する paper の単位（bots/fb_liq_tectonic_cro の写し。借りる所・売り道・見張る人の選び方を変えた）。

作り手：earner（Claude Opus 5.6、2026-12-23）。実資金なし・送信なし・鍵なし。
まねた相手（12-05 の値下がりの約 10 時間に、qiUSDCn と qiUSDtn だけで 212 件・返済 751,444 ドル。返済の多い順）：
  0x2d9a3ba2c1b6a7f29c1d533a14f714110d114b07（約 27.0 万）・0x777e0fc6d730cc42b853dc66e9fa1d8700000000（15.2 万）・
  0x2c08916e42e48644091a3a37b68df3de2e2a74c6（13.7 万）・0x23f17a30becd3f8a21bec70708f1d3b614876881（10.8 万）
証拠の取引（受領書を tools/rpc_quick.py で読んだ。どれも 1 取引で「返済 → 担保を引き出す → 売る」まで終わる）：
  0x7cdc5f71b33b46f2f956dd527820994f02977556c9722963eae341ca6a786636（ブロック 102230162）USDt 25,242 を返済、sAVAX → WAVAX → USDC → USDt、
    残り 724.56 USDt、ガス代 16.73 AVAX
  0x977e43b4aeec4718b98999afbce1f91a66a6a31d9086fee43eb8012dd72476e0（102230174）USDC 32,142 を返済、残り 565.32 USDC、ガス代 4.58 AVAX
  0x865cd4bd8dbdbe04d156e268a20b6f097413d8cee815cd6056ae7b4e7574c3a3（102230156）USDC 15,808 を返済、BTC.b → WAVAX → USDC、
    残り 667.81 USDC、ガス代 0.60 AVAX

確かめたこと（公開 RPC、過去のブロックの状態での eth_call）：
  返済の大きい 100 件のうち 54 件（返済 217,074 ドル。100 件の合計 748,523 ドルの約 29%）は、相手の 1 つ前のブロックの終わりで、もう清算できた。
  そのうち 10 件をこの単位の探し方と契約（state override）で 1 つ前のブロックに当てると、9 件で利益が出た（42〜908 ドル、合計 約 2,888 ドル、
  ガス代の前）。残り 1 件（102231443）は、どの売り道でも返す額に届かなかった。**誰にも先を越されなければの額で、勝率は入っていない。**
  ふだんは静か：2026-12-20 に読んだ約 3 日では清算 0 件（notes/protocols/avalanche-benqi.md）。値下がりの日のための見張り。

やること（1 回 = 30 秒ごと）：
  1. Comptroller の getAllMarkets() で市場を読む。qiAVAX は underlying() を聞かない（fallback が動いてガスを使い切る）。
  2. Borrow・LiquidateBorrow・Redeem（どれも indexed なし・data から読む）のログで借り手を集める。
  3. 借金の額を少しずつ読み、「余裕 ÷ 借金」の小さい 120 人だけを毎回見る（余裕の額で並べると、小さい借金の人が枠を埋める）。
     同じ eth_call の中で先に全市場の利息を足してから読む。
  4. BenqiLiquidator.liquidate(...) を eth_call で試算する：Aave v3 で借りる → 清算 → redeem → 売る → 返す。担保は大きい方から 2 つ、
     大きさは上限の 2% まで小さくして試す。
  5. ガス後プラスなら sim_positive_step（同じ借り手の同じ機会は 1 回だけ。依頼 intents は開いている間 RESEND_SEC ごと）。
  6. 他人の清算と見比べて won_race / lost_race / unknown を数え、1 つ前のブロックで自分ならいくらだったかを replay_cum に残す。
他人の利益・replay の額は est_net_usd に数えない。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_benqi_avax"
CHAIN = "avalanche"
RELAY = "http://127.0.0.1:8545/paper/avalanche"

EARNERS = ("0x2d9a3ba2c1b6a7f29c1d533a14f714110d114b07", "0x777e0fc6d730cc42b853dc66e9fa1d8700000000",
           "0x2c08916e42e48644091a3a37b68df3de2e2a74c6", "0x23f17a30becd3f8a21bec70708f1d3b614876881")
EVIDENCE_TXS = ("0x7cdc5f71b33b46f2f956dd527820994f02977556c9722963eae341ca6a786636",
                "0x977e43b4aeec4718b98999afbce1f91a66a6a31d9086fee43eb8012dd72476e0",
                "0x865cd4bd8dbdbe04d156e268a20b6f097413d8cee815cd6056ae7b4e7574c3a3")
COMPTROLLER = "0x486af39519b4dc9a7fccd318217352830e8ad9b4"
QIAVAX = "0x5c0401e81bc07ca70fad469b451682c0d747ef1c"             # underlying() が無い（AVAX そのもの）
EVIDENCE_MARKET = "0xb715808a78f6041e46d61cb123c9b4a27056ae9c"    # qiUSDCn（12-05 にいちばん多く返済された市場）

WAVAX = "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7"
USDC = "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e"
USDT = "0x9702230a8ea53601f5cd2dc00fdbc13d4df4a8c7"
AAVE_POOL = "0x794a61358d6845594f94dc1db02a252b5b4814ad"          # Aave v3（Avalanche）。flashLoanSimple で借りる
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORY = "0x740b1c1de25031c31ff4fc9a62f554a55cdc1bad"         # Uniswap v3（Avalanche）
V3_FEES = (100, 500, 3000, 10000)
CL_FACTORY = "0xae6e5c62328ade73ceefd42228528b70c8157d0d"         # 証拠の取引が換金に使ったプール（0x65b9016c・0xf01449c0）の factory()。getPool(a,b,int24)
CL_TICKS = (1, 5, 10, 50, 100, 200)
LB_FACTORIES = ("0xb43120c4745967fa9b93e79c149e66b0f2d6fe0c", "0x8e42f2f4101563bf679975178e880fd87d3efd4e")   # LFJ の Liquidity Book v2.2・v2.1
V2_FACTORIES = (("0x9ad6c38be94206ca50bb0d90783181662f0cfa10", 30), ("0xefa94de7a4656d787667c749f7e1223d71e9fd88", 30))   # Trader Joe v1・Pangolin

DRY_ADDR = "0x00000000000000000000000000000000000fb1a5"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（鍵は無い。eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

MARKETS_TTL = 6 * 3600
ROUTES_TTL = 3600
SWEEP_SEC = 600           # 借り手の全員を見る間隔。それ以外の回は余裕の小さい人だけ
HOT_N = 120               # 毎回見る人数（余裕 ÷ 借金の小さい順）
DEBT_CHUNK = 60           # 借金の額を読む 1 回の人数（市場 15 個ぶんずつ）
DEBT_CHUNKS = 4           # 1 回に進める数（全員を 1 周したら最初から）
MIN_DEBT_USD = 20.0       # これより小さい借金は毎回の見張りに入れない
HOT_CHUNK = 120  # accrueInterest つきの読み取り 1 回の人数。12-23 に 120 人を 1 回で読めた（0.18 秒）。前は 20 人ずつ 6 回。重いと断られたら半分に割る
ACTIVE_SEC = 1800         # 引き出し・借入をしたばかりの借り手を毎回見る時間
HEAVY_SEC = 30  # 古いログのさかのぼり・借金の読み直し・換金の道の下調べは 30 秒に 1 回、見張りの後で
LOG_CHUNK = 2000
BACK_CHUNK_MIN = 200      # さかのぼりの幅の下限。断られたら半分、読めたら 1.25 倍（上限 LOG_CHUNK）。12-23 05:00：幅 2,000 のままで重い回の約 4 割が 4 秒の時間切れだった
ADDR_PER_CALL = 10        # 公開ノードの上限（アドレスは 1 回 10 個まで）
FWD_CHUNKS = 5
BACK_CHUNKS = 2  # 1 回にさかのぼる数
BACK_MAX = 8_000_000      # さかのぼる上限（約 90 日。1 ブロック 約 1 秒）
FWD_START = 3000
MAX_BORROWERS = 8000
MC_CHUNK = 100
DEBT_MC_CHUNK = 200       # 借金の額だけは軽いので、1 回に多く聞く（450 では 173KB になり、断る提供元があった。12-23 01:48。100 → 200 で回数は半分）
MAX_CANDIDATES = 5
MAX_ROUTES = 9
TOP_ROUTES = 2            # 大きさを変えて試すルートの数
PROBE = (1, 10)           # ルートを比べるときの大きさ（大口は一度に売り切れないので小さめ）
SIZES = ((1, 5), (3, 10), (1, 2), (1, 1), (1, 20), (1, 50))
SIM_GAS = 5_000_000
GAS_FALLBACK = 1_200_000  # eth_estimateGas が使えないとき
MIN_REPAY_USD = 1.0
# 12-24：借入のログは約 90 日ぶんしか読まないので、それより前に借りたままの人（市場の借金 約 2,636 万ドルのうち 約 318 万ドル）を知らなかった。
# Comptroller は借りる・返す・報酬を受け取るたびに DistributedBorrowerReward（借り手が indexed）を出すので、1 つの契約だけで全市場の借り手が分かる
OLD_FLOOR, OLD_CHUNK, OLD_CHUNK_MIN = 3_000_000, 10_000, 1_000
# 12-24 17:00：重い回ごとに 2 か所・人数の上限なしで入れたら refresh が 29 秒になった（その間は割れた人を見られない）。1 分に 1 か所・60 人までにし、
# 同じ回の借金の読み直しが OLD_SLOW_SEC を超えたら休む。60 人を超えた所は、次の回に残りを読む
OLD_EVERY_SEC, OLD_PEOPLE, OLD_SLOW_SEC = 60, 60, 2
OLD_SEEN = 3000           # 借金が無いと分かった人を覚えておく数（同じ人を何度も読まない）
OLD_AGAIN = 10            # 12-27：読めない人が居る所を見直す回数。越えたら（値段がずっと無い市場など）その人を借り手に足して先へ進む
BACK_TIMEOUT = 4  # さかのぼりの 1 回の待ち。長く待つと、その間は割れた人を見られない
HEAVY_BUDGET_SEC = 3  # さかのぼりに使う時間の上限（1 回）。越えたら残りは次の重い回に回す
# 前もって集めた借り手（12-23 01:19 に公開ノードで借入のログを読み、20 ドル以上借りていた人だけ。頭の 0x は省く）。
# ログは一部の範囲しか読めていないので SEED_FROM・SEED_TO は 0 のまま＝さかのぼりは続ける。全部読めた範囲が分かれば入れる
# 12-24：後ろの 210 人は、95,809,796 より前の報酬の配布のログ（OLD_* の説明）を 156 か所・計 156 万ブロックだけ読んで見つけた、20 ドル以上借りている人（前から見ていた人も混ざる）
SEED_FROM, SEED_TO = 0, 0
SEED_HEX = """
d29b7333659e5d4efc5750fc56e7fb39b15599dc af63ae8b29b4a48e28b9892f019187d88f69923c a5b94d5c7b0c267b86ffc7b7af16b7cbf879721f f47a93ba9d9cdc028a45840dd70eb189b0170e17
9697aa2064a2b134c5a8d2a9f7ef5c5a2caa2e88 d8c81d904db874c5f1af72099c237012ae6800ec 48224a03ee4a16f07ce249abeef2b71a887346a6 b4323937573cce7cbb7b9cd980378777480106bc
e4f7be457f03d7519b268cf8a9097979f0e81b0d 184418e09ec272f0e1704574ad0f43fa3652e475 1780cc8a9a96abb90a3a54d6179e65dd5bc1e25b 764f084fe7633949c3b0c26a5df94014793a81d5
40d048aa56e39f80aafc15b7be9e55b779469fbb 647212cef697cb4bdb7f94c438dc4fb6ad7c015f cdddeda48d3eac71068a4380485758188a540374 2e6ff37e730c004dd12b592156d9d26065a72cc4
86133c621ae2561e3c5b7c9ddbd6ecc12086b271 041a09a6220c9c08a0cc9bfcc31deaf9799412b2 09894f64d4ed9d6da80c4a25a73e8ed45d3ea5ce f3343500834b6c2e5dd9f644e6d860c2d82c6590
05ea34e37b28962b9f17fce9cff68637ebb80e58 8fb4169e0afeda691de9525d942fbbe5b5c69f58 043210a0e1f00a2ca3efda1d02bb5cb3b7104469 7876d5a75517413503145e4d99bda577568d8a0f
47c9c3a7e53b620e5c05dec5bea9c439fffe9257 0e62e2bf89296f7b323eaefd3ded031cd1bec7ca 1347c33aede7824115c822d245bde892467d86db 3e8c91472fc50a8528e448ff501af9bf8c00cceb
82fd396ef19ce7bc7937a71eca1e653b3b70a8dd a5cec73f8beb234af416e11c69b54be52f2004e3 4e731f3d47f669c784cb04465ae03d08eed29dc8 8f8dd27aea53e0b3db5174ac168f1725b061fa6c
13d3aa17503db881d2f704410938f8cd41a49e4f 8c5ab4c7366c623e26d57daa795c8160030a34f2 f5d930595ba2f34e069f7161a34a92900f2febbc 834777d3df49450f94a179f6bcad9d1811bf34ac
b74805310550023a0a88cd7f56425cfb3d068917 c3ddeb9983dd6a2db58d64e435cbc0695ca29a40 26bb18fff34fd7572b6d185497edf37912ff23f4 f7dae7d8564eefa9ab256a39948d11ceddb46bde
c738abd29af874e20f3d033dec8bd79d67e488b2 e4572fab25b3f00bb1fef9582805aabe18121c2a 0a7fcb938b2c9ab0449b567bb689ad054fe269f3 38a8927e3389fb431859bbb3096e3115ab204f7e
5244757d1fd3cd2ac63e588024c3119fedfa89cf 73613e9a18293be3908dbc0a9d8a759a43654566 7f8d7b8e20d0a3c9e6f0eec4a54df1c443d10f32 bf981e251d1cc4365ecaf8bd5e2f63379f52af84
8d528dd27e473a6bac1a83e70eb35a3e81236240 7b17d3090cbd790fae06c722a12a5f97930c520d 400c625d0ac5822b76da8a6c71bab7a289708b8f 21c795b221821c335a63c96d171dedd294c6efd8
7997ca78e4a0e4c7c24e1418ac2fb28eae3ebb2f 175fb20b9b5bcf80a0167d403405e6f3a074cfa0 039e4a6d9633fa330918b1e6dc8183085c9e9b1e 1a7b405ad779d05e0ff66c2d8bba1de91bd36c58
39c3bab5f0de44070b50689e62b47fccf4bcc5ce 70a833af49cab63a35060db30eb9441f097ac51f a311390f1ef3600da44275588ff50a2c47152abf 57e9ffac12705e7a9b3a3c7be29da20c109b382f
72c42ae484e70cc2e2e7bfc08bc9107e3e06059d f30b49bd1c2d6af152fed4ea937928de2eeba6a4 9f8868b01e9f09ad00ee34c1554630cfa99695ce 23fdd13de80bea3752ffb09e883d7fa237ec82e6
44b90502401d39859f2539de423340ba66c8b14b 43a6c290826b48057a26255d87e4ab352759cbeb 2e74d04c533822cbc92e868781aa613512e2bfd8 f6b043f1f84362478461b860f1e695aeac7ff610
c3d742ed074d4c4aee999f4b648c8873cee18bf9 a074e8b787eb69daa365786805bd401f5b21edc0 338f5c56748d39290d05dcef0b5330be1070bd86 2953381d9312f37bd89e6f3d9824f09e5a52dd3e
5ba4773b36e0e7e8b551a29a6fdd152ff2a9b916 12881512179b563da943d58505734f45e55cacbd cb51adad2177910e77c37678c48380286682bbea 96811371d9d34c20798712388eb63cc36525afc9
2cf3a01207cb808693c246d711ee0f7e009e0a62 97a1b122a5e9aef9665742b0b0aa99dfaf9887e4 78d040f78ba949082aab2c231b8c82ee1b94568e f3346aa922c2f1865451c58d85936bd8f2e09bf6
428fe9dbacb9ac854c0931bc6917b2025a96509a a67e311b9c5915998c86866652092c5de332d7a8 2602a0d15771cf6ae5170d3fea434ddd2ad19a63 ff1ee8ed304254a81627d1e80df71b2c23fc84c2
076961d228d16baf790411d90a4f1f04702e3972 e234275d6bf2d3ab29902a53b5bc7c1cd819d33c 2d1a532b2b6ff76b10c514e7fcab310220533219 3f443a498e369ca059b3ebf0fea6fa6357818881
808f97829506b7c611dec7046a37b7cb46626d75 e9841d2ba9be30ed536ff57865f9c3997ff5631d ccefa13f448d11061f7dfecc9de6e56cbb811779 210add1e28d9cd6c7ee5d8c397332df732023332
3dcff756276454cf150e5f7bc9679085742f61bf ea6ca0663641049b9e09a8129310dfeb18c9ae30 e5c824400112e9ebcffd7df42a973de93ccea1f3 33dd106c238107a59003b2dcbf0065fa4c062d54
ceb2279f77b4eea5b5069374a3be303aabb8aff3 03f937760438324e943c8a05e5bbc8f805ab4e4f 5e622c96effd33ea7a77e2ffc16d86f69e7f370e 0fc0ebe63b74c3c90731a3cdae03c9a51b084f36
c51a89fbebc7bca7255892c8dadf740d3c82bb1e bd759eb155214c5e218d74c29a6f0a77f788a6c4 b028522b0914e29da2dd4e58521103de8cc5de41 a1f50ed6656f884df996b7a9a371dd7ef2892ff3
98abc8417a93ba8f96661ace2169749bb6545e41 59f79b2d76d25b4c50511b835aaa4c410c126106 723fa5c0fb7691eb681e1c4c2d865dfc5be89ff8 b223d469008de579a8d91ff55ffcee8ff7f14016
3c0da05460784fe684c2ef5bfa3ad9f97ef35cf9 b1472dee0fd33adef9f8c9fc745f29521317cccb 46f81feb0b437264021efe3ebc21bc7eb3c0168d cf462c1b0a635173c8ba568cd011bd38d5d0ad4a
42d48b1abd560a21b33ea6a2051900a915428bcf 64298c7c5adc1af8a5bf0e794d58616d81f1cca7 7136d23a332fd2c3b9a31a628f686182d3d70fc8 13744e52648d4ac37cebc0bce4f4daf5c86ddf54
a8b9c302e4bb87b7f00f6db40ef4f94449cf0b16 3be6d373995bdd94851cb23584653e43e7733ee3 d2c23356f41da853cb95e70ae80fcbf18e56425f 5ceca24c07a9192046b72a9904e800c1f59a35ab
d94052f5d4f8881442ba6d34b4e6559919e79620 d9aa7cd373e4b7d09003d0cbb54d53b1225d3749 c4f2aaf5595f1bd04c3f2eebd0c3b9323eec8283 5d0736f5b0f251e566ddda7e0d4e49a6b9f1cf34
3e79a520741237b274ef87d59eedaa4923249d2a a2351b384384e0d632781adf423d7a14458d8375 0344c4f9985c85877d284bea8ea3df13498af96c 85d3eee93e95b4791c2d22ee1a5cb346b1756a11
b9629fe4a3fbbc019547985b166522ed6fca1836 d670a99b9ad6b9fe256294f51cfe5f38e51d54aa 86a69e4fa797262e9cb539155adf1ae6681a9766 03c4a8bd51144befa3c57b4e15256ea9e1ed77b8
a00e77dc6e659ac663afb7d05672c4ab1f943e9a b3f2c0f02868de7775823e648f01a20ca6c2906b 8a1733f85f97f5f0aa30b70fbb580d49a264f272 cd18b74f8fcc726deb48729e91b93736491597c4
fd3db403830b97853a8586621bf54969fa21e805 d43f73b2c81e1fa55aaf7d7665481cbd0faab789 5898f1cbd83e5366680aa1c083d79909a2a34747 b3cfbd9518237aa33d9c5e1672f166e5999de3ab
ad12be3873750deb4e0e66863b09497a31c14bc7 e33f6a19f859669b1ebc087e0275f4137812e5e3 71b9e20a2ddb80eb3b2f7a800cb7b039948283df bef355504e7076ee0f56b527216907a6832b20e5
94be1a258f1c2bb1f546ffe0d6f3d4b0aaf867c3 3301b57b1413fa982c1e6d5de6c0cc7c0d29d2bf 1d8bbc9664f5d164e4845a3ea7e578401cd4d3d8 f7ab581a60d4024dd91f3b450874ba225403b395
a83558b2d52a77f4d376b4966a7d620c3f8e58a7 421951e9a3fa737aa5ebb4526c8fc73de5093b18 cfb83e1fab3e03ce527f47592174b5f502bc2b27 88e96840383fe709d26b3d05b50419b34f197f37
65ed65b6f089f9f66ed12a664e36ed57893c3014 edc05702ccd99f28834491f4e11b2ee81d6d889c a75d01c932cde7f7ccd61318422d1cb6a93c9fd7 ca408a157a606af7866de64c2ba95a9cdf385ddc
320546116a1374b682bc7d15281db401111d65a9 2d52f7bae61912f7217351443ea8a226996a3def 68525bf4ca78c1149a38a3e38699dedd9eaecc1e 551157265ff290837effad3dc45abb9ba7e0e5c5
0729a4dfa516c0df68bd32f3e379a75bf7e37f8b 46774553bb668c8ac854aa4db5706f5c06fa7486 dc99b5e1290d9666d7c713fe1a8e62ea28fc484c a960d5f0aaeceb88baab52dec35620bc723f3a12
ef59929fe1d12dfd784cd88851bb08890e749d13 1ed6c5815c78a9eee5eec692ebd358b1faf44dcd be1da039692b810720db72cfb6b1520916d5b085 801095e081e6193fc15d99c52c53069bf26d1b69
82ea91e15c71353ed8e44c54c2c268822eac5dc1 0ec9efc8c5305978cb957c74b228d4949f5e9dd0 00c4312f1cc921e776cd2d93ba9e4cd6800f266b 67ab56c4f17c30a17543aa2c8c528f0ef0a88f40
4ee3544464c491615d232b2d856d8171bfbd88c8 6c01ec9622e50799d62ca076f2e2aa34dc840d5b 5c9d09716404556646b0b4567cb4621c18581f94 c2b48e8c8aa2fcf98d56a100fcc6c9be351938f5
6e3d59d948b4e36bbbeb52f9bc56e7dcd3eb838d c071a1945cff872d30e7f3bdfcd17eca8f46ea19 1eaa6da5d5cfe920c9411cad0855a680e93c3bb6 9f045674f24a4e6785f002b3e24f72c918be047c
6edf69cf339b194ace09ccd54229994e7138e823 f687e0d13fe13d02906ad91816cc62707f8e5d3a be6601207fef463b0434a6b03dc479061af54429 22561c5931143536309c17e832587b625c390b9a
95c127ba6f48e9e4b320076e7dbbe4da2b09ae7d aab8ef20310a48df2a76840ba4f8b40bb15144de 18de53a57b750febf511b6d027cbe1a4e17e91c3 03504653383c2ab4c494bc232203df9fa3b63ac9
3f2c643e253a8e1bdb08ec153d673b01a0bfa131 d36b9568d0877a7c429b82289e4d678c13a8a1d1 853df01b3bcf200500db470d509040d12face0b3 a24142c7b55109195810ac1964fd765001163f0e
6a14b98d7aaac7a12035eb28e857c7f6c37d2f62 18c8b1ae2e5aefd2b0b4d8815857e7fe0f376422 f96c67f630427eca5e4828420f5f46956b1ab0a6 47b3b8fe1b05c7947fa20778fdbcaa934f34f520
512589c3329cd446aeeab372b7ce9dd4fe2d1456 69774d2e94b642a7cdca304d5bd23f4409012cc7 976922dfafea12209c15f80c70ee925e80a5a356 13e8c1cac5384218740deb7854af95afa0638968
5fa306a904a171f7a64a7d9747c08e90cd25bde1 071f3df8eb390c892b3af49ebdb2b36f6ab381dc 45765a5e36f10169be694c6e77c0dc719a1f05fd c7278631ee0455134acd5f8cf7d265b884cd0fcd
303c3d4393293e10db2b153a9c7ef8fc5aaf226f 76e1b26b003fe2bcceec5abf7731f57294e26361 ac61fc4b3dc8afc25e46999bc677c84631290e00 eaed99036f369a2311fc7792592a33ce32a15166
e98d7b1bc56f9ee5596124ad05a9fccf45d85354 54689fd2d989c0c0498c87794b93309bc3872c80 4a3ec04b6fa5937df10480551c7c44acb233bfad 1d652776136f265b75732bdb7d0e55d88de4025a
e4e64ac04295953593954e5d4eebcb509839ecb3 bb4fcef90d4259f476ccb3bb7bc4842355b46c76 3ddb5ba965eec7d09774b35cfa6f7e7854f88250 77110f838378534e40c5bcd23b8191790150d34c
da3e393936cd9a70371ce96f240e565a915e6491 e1c865cad061ffe4db1c6aae59a935382de6b6b9 05e46aa846eec6c245a9b1a5764cd14838e014a9 12ba8f816dbb909c7823fc39f6ad6851507ebb73
b639afa64ec1c5b2d4e0065e112210fe0b8eae5d b3aeba7fc075debcd37bd6743f1dbc4ffd6babfa da13b247c29b8b3a085e1fda8e270aa900dc383f 3b0fd40dd4a6360bdb52f40f8e4c044cd6afdbcf
35b146b31837924fbf2ab34d44304f4ce3035a82 565b106080c590a86991c6b350e41e816df52a5c 4e0126db985e818ca27816f0d6485c0f86c83470 042da9af048cbecb0d81b374cca7e8746062c2eb
4f266f295bad85436ecea51e0ae2afe82b11553b 66103f67536292090d49bd205b55610b35b5e1fe fe4c8c9113b693c52ba2c060f0a5de9ca62b465d 24b4e7e0eda8bbaff114591091026692e2d3e6fa
05b4ab3a83a1797d73e4c8e47753019e5a048d25 cfba288afb3258a8f4316abc3bbe8453cbed0329 ae9f060ff1632f44df523c400bf2aa24251efcf7 b57e0df540bd1f5cbb630d2d801152afe1ec9020
63c94e08dfe94259f6942a6e1d4011e449937ce3 c5b8421dd6c1e873ce22be3b5178bbadc979786c 8f4ef72e5a07ce7b4bb842efec90b21ace66dcd7 2b4754282219d6a89b5c93809735b2ab50c04e22
4d1653d36697732a10ae67abe4e026a36098c8f7 9ce484a41ad5589a4cebe3ba06ad52ef2244e725 dd009a6b83a227ec60535ad1e84bc2ecdd9bbe10 ac2a6d5141453ef278daa46d40e81fa8a8931ba8
b4423b90d67cd0bb08ef75b6398c428c227f55d2 0e8cd73b3f373da068e088f00bc6a0f229c69d0d c0afbed9a4e969f9c108d9a6dafa0e44840a3820 5991f8e3c041c9babe4f03a6e6612a64a48fff70
19bb9d8e2c056d693386fe457aff8e86f0d77c4a 4e645a5f3ac3419d09432fc41ef536fb0aa4a4d5 19f5149f5be79207eb06a2f710866fd9c703371b a40d2b5272d7494657f6b64bac6c980d609b1261
ad444bbf255bcbadbc867ef7a84e71aafd81d78a 8d2fd7e70576d9e132131eb7ede08a89e8981c61 33104ef73821a228e8ed452a4f6b1ac49e74eef9 2d33b0124808906618e869c295d9c680e017b428
ba5bc3dd8bc4964b7b04afa5d2736da5025ccb98 942507a1bc167138ab79751c7b0408363d40f85e 3df883542ca0037346acff9417ff6a7d68204096 60b4f1fc3cc7d18d38d4be1c14e31d49fff8ade5
6b465ff5cd58f95e96e6d4ee518f3d89daa5a993 b40621b8563f578e7931d171147dc6a806ec7ba7 ec03fa0d1ff5104cd1225e68077cd795410fc8bd a1121c6e9a099ef100ac629f5c33d5cb6a9ee596
506d35e9d12cc36744aa50a2648db036654c4ecf 6f39142086f23293025fe3550a93e022b7358304 e9b31f8daab3d2855cba7327a4a94b2fcbd594c1 62978aea5400aa38830fe8d1dbdd3dc8d3179bf4
08d0a7c724c4fb01f6a36f2612d61ad9979ac5d3 50a287e5c53a3e2cd7b0e97a514cc83b885888e7 6dacf4e62b73777cb6152d7af00a24cd1ab4dc80 0b63c6515ee35b5e4e07a2be3ff1c514c8b5d4a3
44941a432ceac89d83c09df22396524f264fd07e 9cb9ce4bfc0cd37354853a41c23c594d4f6698f2 03ddd5a675e2cfa35b9ae2b207a7dbd95fe24646 d9e23cab4dbfc40613247ea97518a3bc55e2bd1d
695eee934d5cac8e1f754752d06031200be93038 d4efd36001d69bf13c9bb72fe134b688139f68d4 94ed56d7c4b64a20a3f58723ecddde3c6587ee96 3d944f03602e9225f486d2b58bee6c71e47b472b
4d4f096a083a1217eef1ce329aca1657228c37eb b32bb72893b7be155351d5e9215738f33af26ea0 dceb9ed70872b5b66eda1f2b973182635c61d485 0921ae8da2b2274d25e621abaad1b76ebd6614fb
cd7063a9b287b0e13a73748f89170d5e35101a52 e3a9cc490d1729775c6da224b64ee4fc2f008639 4f8ec2e2115d98b39c595378400cfe3aac9ddbe9 7bdce6645a66f6b82d08a3369ea9480a0f6cb156
f5ee69bbc22c74bf1b07c263b43b0291de5c42b2 b563274ab4930122b69cba872737240fcc5bbb20 7c8abe250af49813fa0a1840b204ff176a8a5902 6d10a71395b97816d109681177a708e7cb5abdba
5dbf3e2711c3647c0c569102e53ad44426628278 77bf7375c5a582ef42da7f923576be20c1282c59 c65e77469d1875e47242a09521293cd28ef4c958 ca231362a7154c5c891a3fbaaf5936a4b4fe95e5
77fda9f53135dba21a72fc9a846d0d6e3ba9ea3d 1810550368713416236727acad902f24d7455964 917323ac85d18831c2135b35a79f342034d04631 a461f5b4622ffff3821ac3aca15b23a6ab73b154
07625b96b5f1212c47c355f7ba2b738536add0dd 60a71287353f3ac632f3e75fd1be532850aa5f4d fb00807e7a4ca5cde162ff6324f758948aa1360e 48c350265c641141b2e6f68e87127a5caaf65600
6dadc24204d05a1c2c10714eb98c9fd92786e17a b6b75b68091545a0669f975ddb06f463471c0415 ea69707006620636dfe002c6963c8d4f67f9e89b a782e74d1d36a988552ba0ec7702e460f6d060b4
a131f96b9241c645c62e89e93e9d0c58d7a9f4c4 7a25278ace3d3ea9331323d071508fa67db9d339 c7c59f13e278ad6c0139babe837e3ee73718f138 da606ca78b590654e39624c4e4289aeea381b4fd
d85327505ab915ab0c1aa5bc6768bf4002732258 0d8f77ab89a091f33051083c6b7f257f580d27de 34ad95020b43c2c39d8fedca5cc09373240ed189 f85452215e000476859788a639a596c42f928203
1462fc87f208e2bb02bb52714238062da7e5c8a1 f579a917cca7e618440df2d9d758e4ec1e48d13d 434e868cb82fe17898f3c20a133690eb1ecf7861 6c7bdd8be7d666fbd3a0474f1079c78e1346347f
43c0ff3b62f290b7d343cd83a2c7a0febc63db75 866d3c07e3765fb3874fe276b312ceee90546413 3f408e2d359b857f41b3c9cee408f4016387cd7e 89a2a295174d899c6d68dfc03535993ee15ff72e
b9b9827df9172e0fb25db00798f702007c99cf67 bd48830ac99dfc826829e087b566230bfa1169e1 d4e12ad44e1bc25f3fc82d61496da2eb0f5d21e3 8094160f4d49c12b1039c98a043a3b50ba5cb982
d956dd349bb158b390e6bc4abd73faebd8194708 a63843a662696f5822bdac4ffb5e22678dc8b1ad bd20e96c68d3505007cf27108458ff0203ee3f74 a405ab2f58ed359c0db3b5ff93221d7d8a20f194
4876828668bee3e457e0c6fce1f288420f639a31 5c8851168369fe12bfdb98d42be7c04b9069fc41 ee76c9aa19556561eaa278df7367b317e0aa6924 54120da5d1ea03723d8774d204fdff064e2186b0
96881a6d9a4d891e52c0e82b83cf76f989d4a895 905ffedd698aa5cb15e0e5a21f6d2d7ddc6635de 60902e9f7bc78922b0f433794c33ac84e51cbd03 fdcd5b1a7cb7319daab20df2720a205bfdf3d8dc
e30eb0c2e137387727379824306b3c3f7a723767 cb79a939620b9d901f7fb5d50719a3dd9df40a86
"""
STEP_BUDGET_SEC = 100
SKIP_DUST_SEC = 6 * 3600
SKIP_SOON_SEC = 300       # 12-27：値段が読めない・市場の現金が足りない、だけの人の休み（前は小口と同じ 6 時間で、戻っても見なかった）
# 返す通貨を用意できない借入の市場。qiBUSD（通貨は BUSD 0x9c9e5fd8…）：Aave v3 は貸さず（ReserveInactive）、見つかった 5 つのプールの BUSD は合計 約 387 だけ
# （12-23 09:03 の RPC、status/rpc_answers/judge-20261223-0900-benqi-busd-pools.json）。36 回の機会が全部この市場の取り消しだった
NO_BORROW = {"0x872670ccae8c19557cc9443eff587d7086b8043a"}
RESEND_SEC = 10           # 開いている同じ機会の依頼を出し直す間隔（送る係は同じ単位を 60 秒に 1 回まで、直前の確認が通ったときだけ送る）
SKIP_FAIL_SEC = 900
DEBT_ROUND_SEC = 600      # 借金の額を 1 周読み直したら、次はこの時間がたってから（前は 20 秒ごとに全員）
SCAN_SEC = 5              # 新しいログを読む間隔。見張りは毎回
SCAN_LATE_SEC = 60        # 試すべき人が居る間も、これだけ空いたらログを読む
RACE_SEC = 60             # 他人の清算を詳しく調べる間隔（1 件で最大 約 30 回読むので、値下がりの日に見張りを止めない）
WARM_N = 20               # 換金の道を先に調べておく人数（割れそうな順）
RACE_DETAIL = 2           # 1 回に詳しく見る他人の清算の数
RACE_BACK = (1, 2, 5, 20)  # 相手の何ブロック前から取れたかを見る深さ

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_DBR = "0x" + kec(b"DistributedBorrowerReward(uint8,address,address,uint256,uint256)").hex()      # topics[3] = 借り手
T_BORROW = "0x" + kec(b"Borrow(address,uint256,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"LiquidateBorrow(address,address,uint256,address,uint256)").hex()
T_REDEEM = "0x" + kec(b"Redeem(address,uint256,uint256)").hex()
HOP = "(address,uint8,uint16,address)[]"
LIQ_TYPES = ["address", "address", "address", "uint256", HOP, "uint256"]
S_LIQUIDATE = sel("liquidate(address,address,address,uint256," + HOP + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_COMPTROLLER = sel("comptroller()")
S_ALL = sel("getAllMarkets()")
S_CF = sel("closeFactorMantissa()")
S_INC = sel("liquidationIncentiveMantissa()")
S_ORACLE = sel("oracle()")
S_ACCRUE = sel("accrueInterest()")
S_LIQUIDITY = sel("getAccountLiquidity(address)")
S_ASSETS = sel("getAssetsIn(address)")
S_SNAP = sel("getAccountSnapshot(address)")
S_CASH = sel("getCash()")
S_UNDERLYING = sel("underlying()")
S_PRICE = sel("getUnderlyingPrice(address)")
S_BALANCE = sel("balanceOf(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_PAIR = sel("getPair(address,address)")
S_CLPOOL = sel("getPool(address,address,int24)")
S_LBPAIRS = sel("getAllLBPairs(address,address)")
S_DEBT = sel("borrowBalanceStored(address)")
# 契約のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("LiquidateFailed(uint256)").hex(): ("sim_revert_protocol", "LiquidateFailed"),
    "0x" + sel("RedeemFailed(uint256)").hex(): ("sim_revert_protocol", "RedeemFailed"),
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
        time.sleep(0.2)          # 中継の接続切れは 1 回だけ新しい接続でやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(to, data, frm=None, override=None, gas=None, block="latest"):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    if gas:
        tx["gas"] = hex(gas)
    return bytes.fromhex(rpc("eth_call", [tx, block] + ([override] if override else []))[2:])


def try_aggregate(part, block="latest"):
    ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), block=block)
    return list(decode(["(bool,bytes)[]"], ret)[0])


def too_heavy(e):
    m = str(e).lower()
    return "out of gas" in m or "gas required exceeds" in m


def _mc_part(part, block="latest"):
    try:
        return try_aggregate(part, block)
    except RpcError as e:
        if len(part) > 1 and too_heavy(e):       # 重すぎたら半分に割って読み直す
            h = len(part) // 2
            return _mc_part(part[:h], block) + _mc_part(part[h:], block)
        raise


def multicall(calls, block="latest", chunk=MC_CHUNK):
    out = []
    for i in range(0, len(calls), chunk):
        out += _mc_part([(c[0], bytes(c[1])) for c in calls[i:i + chunk]], block)
    return out


def addr_word(a):
    return encode(["address"], [a])


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def rpc_kind(e):
    """RPC の失敗 → 理由コード。"""
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m):
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    """試算の取り消し → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        kind, name = REVERT_KIND[d[:10]]
        if name in ("RedeemFailed", "LiquidateFailed") and len(d) >= 74:
            name += ":" + str(int(d[10:74], 16))       # Compound 型の失敗コード（LiquidateFailed:3 ＝ 健全 など）を残す
        return kind, name
    if too_heavy(e):
        return "sim_too_heavy", "out_of_gas"
    if "revert" in str(e).lower() or d:
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def dry_override():
    """未デプロイの契約を仮のアドレスに置く state override（owner・aavePool・wnative・qiNative は slot 0〜3）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(AAVE_POOL), slot(2): word(WAVAX),
                                                      slot(3): word(QIAVAX)}}}


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）。試算の利益の半分と、ガス代の 1.5 倍の大きい方（試算の利益は超えない）。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))


def liq_data(t_debt, t_coll, borrower, repay, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, kind, feeBps, tokenOut), ...]（担保の資産 → 借入の資産）。"""
    return S_LIQUIDATE + encode(LIQ_TYPES, [t_debt, t_coll, borrower, repay, [tuple(h) for h in route], min_profit])


def usd(amount, price):
    """Compound 型のオラクル価格（1e36 / 10^小数桁 の目盛り）でドルにする。"""
    return amount * price / 1e36


def net_usd(profit, debt_price, gas, gas_price_wei, avax_usd):
    """(利益のドル, ガス代のドル, 純益)。Avalanche に L1 の手数料は無い。"""
    p = usd(profit, debt_price)
    cost = gas * gas_price_wei / 1e18 * avax_usd
    return p, cost, p - cost


def pick_pair(positions, close_factor, incentive, exclude=None):
    """借り手の建玉から（借入の市場, 担保の市場, 返済の上限）を選ぶ。どちらもドルで最大の市場。
    返済は closeFactor まで、かつ取れる担保（ボーナス込み）が「担保」と「その市場の現金」の小さい方の 98% を超えない額。"""
    debts = [p for p in positions if p["borrow"] > 0 and p["price"] > 0 and p["m"].lower() not in NO_BORROW]
    colls = [p for p in positions if p["bal"] > 0 and p["price"] > 0 and p["m"] != exclude]
    if not debts or not colls:
        return None

    def takeable(p):
        return min(usd(p["bal"] * p["rate"] // 10 ** 18, p["price"]), usd(p["cash"], p["price"]))
    d = max(debts, key=lambda p: usd(p["borrow"], p["price"]))
    c = max(colls, key=takeable)
    coll_usd = takeable(c)
    repay = d["borrow"] * close_factor // 10 ** 18
    cap_usd = coll_usd * 0.98 * 1e18 / max(incentive, 10 ** 18)
    if usd(repay, d["price"]) > cap_usd:
        repay = int(cap_usd * 1e36 / d["price"])
    repay = repay * 999 // 1000
    return {"t_debt": d["m"], "t_coll": c["m"], "repay": repay, "repay_usd": round(usd(repay, d["price"]), 6),
            "coll_usd": round(coll_usd, 6), "debt_price": d["price"]}


def is_dust(positions, close_factor, incentive):
    """12-27：小口しか取れない人（担保が無い人も）か。値段が読めない市場がある人・市場の現金だけが足りない人は違う（戻ればすぐ取れるので、長く休ませない）。"""
    full = pick_pair([{**p, "cash": 1 << 255} for p in positions], close_factor, incentive)
    return all(p["price"] > 0 for p in positions) and (full is None or full["repay_usd"] < MIN_REPAY_USD)


# ---------- プール探し ----------

def direct_pools(a, b):
    """a と b の直のプール [(pool, kind, feeBps)]。b の残高が多い順。"""
    ab = encode(["address", "address"], [a, b])
    qs = [(V3_FACTORY, S_V3POOL + ab + encode(["uint24"], [f]), 0, 0) for f in V3_FEES]
    qs += [(CL_FACTORY, S_CLPOOL + ab + encode(["int24"], [t]), 0, 0) for t in CL_TICKS]
    qs += [(fac, S_PAIR + ab, 3, fee) for fac, fee in V2_FACTORIES]
    qs += [(fac, S_LBPAIRS + ab, 4, 0) for fac in LB_FACTORIES]
    found = []
    for (_, _, kind, fee), (ok, ret) in zip(qs, multicall([(q[0], q[1]) for q in qs])):
        if ok and kind == 4:
            if len(ret) >= 64:                   # LB は幅（binStep）ごとにプールがある。ルートに使わない印（ignored）は外す
                found += [(x[1].lower(), 4, 0) for x in decode(["(uint16,address,bool,bool)[]"], ret)[0] if not x[3]]
        elif ok and len(ret) >= 32 and word_addr(ret[:32]) != ZERO:
            found.append((word_addr(ret[:32]), kind, fee))
    if not found:
        return []
    bals = multicall([(b, S_BALANCE + addr_word(p[0])) for p in found])
    amt = lambda r: int.from_bytes(r[1][:32], "big") if r[0] and len(r[1]) >= 32 else 0  # noqa: E731
    ranked = sorted(zip(found, (amt(r) for r in bals)), key=lambda x: -x[1])
    return [p for p, n in ranked if n > 0]


def find_routes(coll, debt):
    """担保の資産 → 借入の資産のルート候補。直・WAVAX 経由・USDC 経由・USDt 経由。"""
    if coll == debt:
        return [[]]
    direct = [[[p, k, f, debt]] for p, k, f in direct_pools(coll, debt)]
    via = []
    for mid in (WAVAX, USDC, USDT):
        if mid in (coll, debt):
            continue
        first = direct_pools(coll, mid)
        second = direct_pools(mid, debt) if first else []
        via.append([[[p1, k1, f1, mid], [p2, k2, f2, debt]] for p1, k1, f1 in first[:2] for p2, k2, f2 in second[:2]])
    routes = direct[:2]
    if coll != WAVAX and debt not in (WAVAX, USDC):        # 相手と同じ 3 段（sAVAX → WAVAX → USDC → USDt）
        a1, a2, a3 = direct_pools(coll, WAVAX), direct_pools(WAVAX, USDC), direct_pools(USDC, debt)
        routes += [[[*x, WAVAX], [*y, USDC], [*z, debt]] for x in a1[:1] for y in a2[:2] for z in a3[:1]]
    for i in range(4):                       # 経由ごとに 1 つずつ順に取る（1 つの経由で枠を埋めない）
        routes += [v[i] for v in via if i < len(v)]
    return routes[:MAX_ROUTES]


def cached(state, name, key, now, make):
    c = state.setdefault(name, {}).get(key)
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    r = make()
    state[name][key] = {"t": now, "r": r}
    return r


# ---------- 市場・借り手 ----------

def load_markets(state, now):
    if state.get("markets") and now - state.get("markets_t", 0) < MARKETS_TTL:
        return
    core = COMPTROLLER
    try:
        ms = [m.lower() for m in decode(["address[]"], call(core, S_ALL))[0]]
    except RpcError as e:
        if not (e.data or "revert" in str(e).lower()):
            raise
        raise ValueError("market_config_bad") from None
    except Exception as e:  # noqa: BLE001
        if isinstance(e, requests.RequestException):
            raise
        raise ValueError("market_config_bad") from None
    n = len(ms)
    res = multicall([(m, S_COMPTROLLER) for m in ms] + [(m, S_UNDERLYING if m != QIAVAX else S_COMPTROLLER) for m in ms] + [(core, S_CF), (core, S_INC), (core, S_ORACLE)])
    markets, skipped = {}, 0
    for i, m in enumerate(ms):
        (okc, rc), (oku, ru) = res[i], res[n + i]
        if not (okc and len(rc) >= 32 and word_addr(rc[:32]) == core):
            skipped += 1
        elif m == QIAVAX:            # underlying() は聞かない（fallback がガスを使い切る）
            markets[m] = WAVAX
        elif oku and len(ru) >= 32:
            markets[m] = word_addr(ru[:32])
        else:
            skipped += 1
    tail = res[2 * n:]
    if EVIDENCE_MARKET not in markets or QIAVAX not in markets or not all(ok and len(r) >= 32 for ok, r in tail):
        raise ValueError("market_config_bad")
    state.update({"markets": markets, "core": core, "markets_skipped": skipped, "cf": int.from_bytes(tail[0][1][:32], "big"),
                  "inc": int.from_bytes(tail[1][1][:32], "big"), "oracle": word_addr(tail[2][1][:32]), "markets_t": now})


def get_logs(markets, frm, to, timeout=30):
    ms, out = sorted(markets), []
    for i in range(0, len(ms), ADDR_PER_CALL):
        out += rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": ms[i:i + ADDR_PER_CALL],
                                    "topics": [[T_BORROW, T_LIQ, T_REDEEM]]}], timeout) or []
    out.sort(key=lambda lg: (int(lg["blockNumber"], 16), int(lg.get("logIndex", "0x0"), 16)))
    return out


def parse_logs(logs):
    """→ (借り手 {addr: block}, 引き出した人 {addr: block}, 清算の一覧)"""
    borrowers, redeemers, liqs = {}, {}, []
    for lg in logs:
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        blk = int(lg["blockNumber"], 16)
        t0 = (lg.get("topics") or [""])[0]
        if t0 == T_BORROW and len(d) >= 128:
            borrowers[word_addr(d[:32])] = blk
        elif t0 == T_REDEEM and len(d) >= 96:
            redeemers[word_addr(d[:32])] = blk
        elif t0 == T_LIQ and len(d) >= 160:
            b = word_addr(d[32:64])
            borrowers[b] = blk
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "liquidator": word_addr(d[:32]), "borrower": b,
                         "t_debt": (lg.get("address") or "").lower(), "t_coll": word_addr(d[96:128]),
                         "repay": int.from_bytes(d[64:96], "big")})
    return borrowers, redeemers, liqs


def note_history(state, liqs):
    """見た清算の全部（さかのぼった分も）を、借り手・清算者・約 2 日（20 万ブロック）ごとに数える。続いているかを見るため。"""
    h = state.setdefault("hist", {"n": 0, "borrowers": {}, "liquidators": {}, "by_200k": {}, "last_block": 0})
    for lq in liqs:
        h["n"] += 1
        h["last_block"] = max(h["last_block"], lq["block"])
        for k, v in (("borrowers", lq["borrower"]), ("liquidators", lq["liquidator"]), ("by_200k", str(lq["block"] // 200_000))):
            h[k][v] = h[k].get(v, 0) + 1
            if len(h[k]) > 300:
                h[k] = dict(sorted(h[k].items(), key=lambda kv: -kv[1])[:200])


def heavy_due(state):
    """重い読み取り（さかのぼり・全員の読み直し）をしてよい回か。1 回の step に 1 度だけ呼ぶ。"""
    now = time.time()
    state["heavy"] = now - state.get("heavy_t", 0) >= HEAVY_SEC
    if state["heavy"]:
        state["heavy_t"] = now
    return state["heavy"]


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


def scan(state, head, now, res):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす）。→ 新しい側の清算の一覧"""
    markets = list(state["markets"])
    known = state.setdefault("borrowers", {})
    active = state.setdefault("active", {})
    if "fwd" not in state:
        state["fwd"] = state["back"] = max(0, head - FWD_START)
        state["back_floor"] = max(0, head - BACK_MAX)
    apply_seed(state, known)
    fresh = []
    for _ in range(FWD_CHUNKS):
        frm = state["fwd"]
        to = min(frm + LOG_CHUNK - 1, head)
        if frm > to:
            break
        try:
            b, rd, liqs = parse_logs(get_logs(markets, frm, to))
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs_fwd:" + str(e)[:120])
            break
        known.update(b)
        for a in list(b) + [a for a in rd if a in known]:
            active[a] = now
        fresh += liqs
        note_history(state, liqs)
        state["fwd"] = to + 1
    back_t = time.time()
    for _ in range(BACK_CHUNKS if heavy_due(state) else 0):
        if time.time() - back_t > HEAVY_BUDGET_SEC:
            break
        to = state["back"] - 1
        width = state.get("back_chunk", LOG_CHUNK)
        frm = max(state["back_floor"], to - width + 1)
        if to < frm:
            break
        try:
            b, _rd, liqs = parse_logs(get_logs(markets, frm, to, BACK_TIMEOUT))
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs_back:" + str(e)[:120])
            state["back_chunk"] = max(BACK_CHUNK_MIN, width // 2)
            break
        state["back_chunk"] = min(LOG_CHUNK, width * 5 // 4)
        for k, v in b.items():
            if k not in known:
                known[k] = v
                active[k] = now          # 新しく見つけた借り手は、次の全員の回を待たずに見る
        note_history(state, liqs)
        state["back"] = frm
    state["active"] = {a: t for a, t in active.items() if now - t < ACTIVE_SEC}
    if len(known) > MAX_BORROWERS:
        state["borrowers"] = dict(sorted(known.items(), key=lambda kv: -kv[1])[:MAX_BORROWERS])
    return fresh


def scan_old(state):
    """90 日より前の側：報酬の配布のログから人を拾い、借金が MIN_DEBT_USD 以上の人だけを借り手に足す。読めない範囲は飛ばさず、次の回にやり直す。"""
    if state.get("back", 0) > state.get("back_floor", 0) or time.time() - state.get("old_t", 0) < OLD_EVERY_SEC:
        return                   # 近い側（借入のログ）が先
    state["old_t"] = time.time()
    o = state.setdefault("old", {"at": state["back_floor"], "chunk": OLD_CHUNK, "found": 0, "found_usd": 0.0, "seen": [], "err": None})
    to = o["at"] - 1
    frm = max(OLD_FLOOR, to - o["chunk"] + 1)
    if to < frm:
        return
    try:
        logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": state["core"], "topics": [[T_DBR]]}], BACK_TIMEOUT) or []
        who = dict.fromkeys("0x" + lg["topics"][3][-40:].lower() for lg in logs if len(lg.get("topics") or []) > 3)
        seen = set(o["seen"])
        todo = [a for a in who if a not in state["borrowers"] and a not in seen]
        ask = todo[:OLD_PEOPLE]
        debts = read_debts(state, ask) if ask else {}
    except Exception as e:  # noqa: BLE001
        o["err"], o["chunk"] = str(e)[:120], max(OLD_CHUNK_MIN, o["chunk"] // 2)
        return
    for a, v in debts.items():
        if v >= MIN_DEBT_USD:
            state["borrowers"][a] = frm
            state.setdefault("debt", {})[a] = v
            o["found"] += 1
            o["found_usd"] = round(o["found_usd"] + v, 2)
        else:
            o["seen"].append(a)
    o["seen"] = o["seen"][-OLD_SEEN:]
    if len(debts) < len(ask):
        o["err"], o["again"] = f"debts {len(debts)}/{len(ask)}", o.get("again", 0) + 1      # 読めなかった人が居る：同じ所をもう一度
        if o["again"] >= OLD_AGAIN:
            state["borrowers"].update({a: frm for a in ask if a not in debts})
            o["again"] = 0
    elif len(todo) == len(ask):
        o["at"], o["err"], o["chunk"], o["again"] = frm, None, min(OLD_CHUNK, o["chunk"] * 5 // 4), 0


def _liq_words(ok, ret):
    """getAccountLiquidity の答え → (余裕, 不足)。読めなければ None。"""
    if not ok or len(ret) < 96:
        return None
    err, liq, sf = decode(["uint256", "uint256", "uint256"], ret[:96])
    return (liq, sf) if err == 0 else None


def stored_liquidity(state, bs):
    """全員の余裕（最後に利息を足した時の値。軽い）。→ {addr: (余裕, 不足)}"""
    res = multicall([(state["core"], S_LIQUIDITY + addr_word(b)) for b in bs])
    return {b: v for b, v in zip(bs, (_liq_words(ok, r) for ok, r in res)) if v is not None}


def accrued_liquidity(state, bs, block="latest"):
    """同じ eth_call の中で先に全市場の利息を足してから読む。→ {addr: (余裕, 不足)}"""
    pre = [(m, S_ACCRUE) for m in state["markets"]]
    out = {}
    for i in range(0, len(bs), HOT_CHUNK):
        todo = [bs[i:i + HOT_CHUNK]]
        while todo:
            part = todo.pop()
            try:
                res = try_aggregate(pre + [(state["core"], S_LIQUIDITY + addr_word(b)) for b in part], block)[len(pre):]
            except RpcError as e:
                if not (too_heavy(e) and len(part) > 1):
                    raise
                res = [(False, b"")] * len(part)
            if len(part) > 1 and not all(ok for ok, _ in res):     # 途中でガスが尽きると後ろの人だけ失敗で返る → 半分に割る
                todo += [part[:len(part) // 2], part[len(part) // 2:]]
                continue
            for b, (ok, r) in zip(part, res):
                v = _liq_words(ok, r)
                if v is not None:
                    out[b] = v
    return out


def read_debts(state, bs):
    """借金の合計（ドル、最後に利息を足した時の値）。→ {addr: usd}。読めない市場があった人と、借りている市場の値段が無い人は入れない（12-27：前は 0 ドルと数え、古い借り手や見張る人から外していた）。"""
    ms = list(state["markets"])
    px = {m: int.from_bytes(r[:32], "big") if ok and len(r) >= 32 else 0
          for m, (ok, r) in zip(ms, multicall([(state["oracle"], S_PRICE + addr_word(m)) for m in ms]))}
    out = {}
    for i in range(0, len(bs), DEBT_CHUNK):
        part = bs[i:i + DEBT_CHUNK]
        res = multicall([(m, S_DEBT + addr_word(b)) for b in part for m in ms], chunk=DEBT_MC_CHUNK)
        for j, b in enumerate(part):
            rows = res[j * len(ms):(j + 1) * len(ms)]
            if all(ok and len(r) >= 32 and (px[m] or not any(r[:32])) for m, (ok, r) in zip(ms, rows)):
                out[b] = round(sum(usd(int.from_bytes(r[:32], "big"), px[m]) for m, (_ok, r) in zip(ms, rows)), 4)
    return out


def refresh_debts(state):
    """借金の額を少しずつ読み直す。まだ読んでいない人が先、そのあとは 1 周ずつ。"""
    debt = state.setdefault("debt", {})
    known = state["borrowers"]
    for b in [b for b in debt if b not in known]:
        debt.pop(b)
    n, now = DEBT_CHUNK * DEBT_CHUNKS, time.time()
    late = state["debt_late"] = {b: t for b, t in state.get("debt_late", {}).items() if t > now and b in known}      # 12-27：読めなかった人は後で（先頭に居続けて、ほかの人の番を塞がない）
    todo = [b for b in known if b not in debt and b not in late][:n]
    if len(todo) < n and now - state.get("debt_round_t", 0) >= DEBT_ROUND_SEC:
        ks = list(debt)
        at = state.get("debt_at", 0)
        more = ks[at:at + n - len(todo)]
        state["debt_at"] = at + len(more)
        todo += more
        if state["debt_at"] >= len(ks):      # 1 周した
            state["debt_at"], state["debt_round_t"] = 0, now
    if not todo:
        return
    debt.update(read_debts(state, todo))
    late.update({b: int(now) + DEBT_ROUND_SEC for b in todo if b not in debt})


def rank_hot(liq, debt):
    """毎回見る借り手：余裕 ÷ 借金の小さい順。余裕の額だけで並べると、小さい借金の人が枠を埋めて大口を落とす。"""
    big = [b for b in liq if debt.get(b, 0) >= MIN_DEBT_USD]
    return sorted(big, key=lambda b: (liq[b][0] - liq[b][1]) / 1e18 / debt[b])[:HOT_N]


def refresh(state, now, res):
    """見張る人の一覧を作り直す（借金の額・全員の余裕）。毎回の見張り（shortfalls）の後にだけ呼ぶ。"""
    known = state["borrowers"]
    try:
        if state.get("heavy", True):
            t = time.time()
            refresh_debts(state)
            if time.time() - t < OLD_SLOW_SEC:
                scan_old(state)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "debts:" + str(e)[:120])
    debt = state.setdefault("debt", {})
    if now - state.get("sweep_t", 0) >= SWEEP_SEC or len(debt) - state.get("ranked", 0) >= DEBT_CHUNK:
        liq = stored_liquidity(state, [b for b in known if debt.get(b, 0) >= MIN_DEBT_USD])
        state["hot"] = rank_hot(liq, debt)
        state["sweep_t"], state["ranked"] = now, len(debt)
        res["swept"] = len(liq)


def warm_routes(state, now):
    """割れそうな人の換金の道を 1 人ずつ先に調べておく。割れてから調べると 14 回ほど余計に読む。"""
    hot = state.get("hot", [])[:WARM_N]
    if not hot:
        return
    i = state.get("warm_i", 0) % len(hot)
    state["warm_i"] = i + 1
    pair = pick_pair(positions_of(state, hot[i]), state["cf"], state["inc"])
    if pair:
        coll_u, debt_u = state["markets"][pair["t_coll"]], state["markets"][pair["t_debt"]]
        cached(state, "routes", coll_u + "|" + debt_u, now, lambda: find_routes(coll_u, debt_u))


def shortfalls(state, now, res):
    """shortfall > 0 の借り手 [(addr, 不足)]（借金の大きい順）。見るのは割れそうな人と、動いたばかりの人だけ。"""
    debt = state.setdefault("debt", {})
    recent = [b for b in list(state["active"])[-HOT_N:] if debt.get(b, MIN_DEBT_USD) >= MIN_DEBT_USD]
    hot = list(dict.fromkeys(state.get("hot", []) + recent + list(state.get("episodes", {}))))      # 12-27：機会が開いている人は枠の外でも読む
    liq = accrued_liquidity(state, hot)
    PIN["read"] = set(liq)
    near = sorted(((a - s) / 1e18 / debt[b], b) for b, (a, s) in liq.items() if debt.get(b, 0) >= MIN_DEBT_USD and s == 0)[:3]
    res.update({"hot": len(hot), "debts_known": len(debt), "debt_total_usd": round(sum(debt.values()), 2),
                "watching": sum(1 for v in debt.values() if v >= MIN_DEBT_USD),
                "nearest": [{"borrower": b, "margin_pct_of_debt": round(100 * r, 3), "debt_usd": debt[b]} for r, b in near]})
    return sorted(((b, s) for b, (_a, s) in liq.items() if s > 0), key=lambda x: -debt.get(x[0], 0))


def positions_of(state, borrower, block="latest"):
    ret = call(state["core"], S_ASSETS + addr_word(borrower), block=block)
    ms = [m.lower() for m in decode(["address[]"], ret)[0] if m.lower() in state["markets"]]
    k = len(ms)
    res = multicall([(m, S_SNAP + addr_word(borrower)) for m in ms] + [(state["oracle"], S_PRICE + addr_word(m)) for m in ms]
                    + [(m, S_CASH) for m in ms], block)
    out = []
    for i, m in enumerate(ms):
        (oks, rs), (okp, rp), (okc, rc) = res[i], res[k + i], res[2 * k + i]
        if not (oks and len(rs) >= 128 and okp and len(rp) >= 32 and okc and len(rc) >= 32):
            out.append({"m": m, "bal": 0, "borrow": 0, "rate": 0, "price": 0, "cash": 0})      # 12-27：読めない市場がある印（値段 0 の行は pick_pair が使わない）
            continue
        err, bal, borrow, rate = decode(["uint256"] * 4, rs[:128])
        if err == 0:
            out.append({"m": m, "bal": bal, "borrow": borrow, "rate": rate, "price": int.from_bytes(rp[:32], "big"),
                        "cash": int.from_bytes(rc[:32], "big")})
    return out


def avax_price(state):
    """AVAX のドル価格（qiAVAX のオラクル価格）。おかしければ 0。"""
    p = int.from_bytes(call(state["oracle"], S_PRICE + addr_word(QIAVAX))[:32], "big") / 1e18
    return p if 0.01 < p < 5000 else 0.0


def simulate(state, borrower, pair, now, deadline, reverts, block="latest"):
    """本番と同じ取引を eth_call。先に同じ大きさでルートを比べ、良いルートだけ大きさを変える。→ 最良（全部取り消しなら None）"""
    coll_u, debt_u = state["markets"][pair["t_coll"]], state["markets"][pair["t_debt"]]
    routes = cached(state, "routes", coll_u + "|" + debt_u, now, lambda: find_routes(coll_u, debt_u))
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    override = dry_override()
    # 同じ組で前に良かった道が分かっていれば、その上位 3 つだけ比べる（値下がりの日は同じ組が続く）
    # 12-27：過去のブロックでの再現（race_detail）は別に覚える。前は今の順位を書き換えていた
    ranks, key = state.setdefault("ranked_routes" if block == "latest" else "replay_routes", {}), coll_u + "|" + debt_u
    r0 = ranks.get(key)
    if r0 and now - r0["t"] < ROUTES_TTL and all(x in routes for x in r0["r"]):
        routes = r0["r"][:3]

    def attempt(route, num, den):
        repay = pair["repay"] * num // den
        if repay <= 0:
            return None
        data = liq_data(pair["t_debt"], pair["t_coll"], borrower, repay, route)
        try:
            profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override, gas=SIM_GAS, block=block))[0]
        except Exception as e:  # noqa: BLE001
            reverts.append(classify_revert(e))
            return None
        return {"route": route, "repay": repay, "profit": profit, "data": data}

    got = []
    for route in routes:
        if time.time() > deadline:
            break
        g = attempt(route, *PROBE)
        if g:
            got.append(g)
        elif reverts and reverts[-1][1] == "LiquidateFailed:3":
            return None                       # もう健全（ルートの問題ではない）
    if not got:                               # 試しの大きさでは全部だめ：道 1 つで大きさを全部試す
        ranks.pop(key, None)                  # 覚えた道が使えなくなったのかもしれない。次は全部の道から
        for num, den in SIZES:
            if time.time() > deadline:
                break
            g = attempt(routes[0], num, den)
            if g:
                got.append(g)
        return max(got, key=lambda g: g["profit"]) if got else None
    order = sorted(got, key=lambda g: -g["profit"])
    ranks[key] = {"t": now, "r": [g["route"] for g in order][:3]}
    best = order[0]
    # 上位の道ごとに、試しの大きさから大きい側へ、だめなら小さい側へ。続けて 2 回伸びなければ止める（途中の 1 つだけ取り消しになることがある）
    for g0 in order[:TOP_ROUTES]:
        top = g0
        for side in (((1, 5), (3, 10), (1, 2), (1, 1)), ((1, 20), (1, 50))):
            miss = 0
            for num, den in side:
                if miss >= 2 or time.time() > deadline:
                    break
                g = attempt(g0["route"], num, den)
                if g and g["profit"] > top["profit"]:
                    top, miss = g, 0
                else:
                    miss += 1
            if top is not g0:
                break
        if top["profit"] > best["profit"]:
            best = top
    return best


def best_of(state, borrower, positions, now, deadline, reverts, block="latest"):
    """担保がいちばん大きい市場と、2 番目の市場の両方で試す（いちばん大きい担保が売りにくいことがある）。→ (pair, best)"""
    pair = pick_pair(positions, state["cf"], state["inc"])
    if pair is None or pair["repay"] <= 0 or pair["repay_usd"] < MIN_REPAY_USD:
        return pair, None
    best = simulate(state, borrower, pair, now, deadline, reverts, block)
    alt = pick_pair(positions, state["cf"], state["inc"], exclude=pair["t_coll"])
    if alt and alt["repay_usd"] >= max(MIN_REPAY_USD, 0.1 * pair["repay_usd"]) and not any(n == "LiquidateFailed:3" for _, n in reverts):
        b2 = simulate(state, borrower, alt, now, deadline, reverts, block)
        if b2 and (best is None or b2["profit"] > best["profit"]):
            return alt, b2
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
        res["error_detail"] = (res.get("error_detail", []) + [detail[:160]])[-6:]


def race_detail(state, lq):
    """他人の清算の、ガス価格・ブロック内の順番と、何ブロック前の状態から取れたか（古い状態が読めなければ None）。"""
    d = {"tx": lq["tx"], "block": lq["block"], "liquidator": lq["liquidator"], "borrower": lq["borrower"], "repay": lq["repay"]}
    try:
        r = rpc("eth_getTransactionReceipt", [lq["tx"]])
        d.update({"index": int(r["transactionIndex"], 16), "gas_gwei": round(int(r["effectiveGasPrice"], 16) / 1e9, 1),
                  "gas_avax": round(int(r["effectiveGasPrice"], 16) * int(r["gasUsed"], 16) / 1e18, 4)})
    except Exception:  # noqa: BLE001
        d["gas_gwei"] = None
    opened = {}
    for n in RACE_BACK:
        try:
            v = accrued_liquidity(state, [lq["borrower"]], hex(lq["block"] - n)).get(lq["borrower"])
            opened[str(n)] = None if v is None else v[1] > 0
        except Exception:  # noqa: BLE001
            opened[str(n)] = None
        if not opened[str(n)]:
            break
    d["open_before"] = opened       # {"1": true, "2": false} ＝ 1 つ前のブロックの終わりで初めて取れた
    if opened.get("1"):
        try:                         # 1 つ前のブロックの状態で、うちの契約ならいくら残ったか（自分の利益には数えない）
            blk, rv = hex(lq["block"] - 1), []
            pair, best = best_of(state, lq["borrower"], positions_of(state, lq["borrower"], blk), time.time(), time.time() + 25, rv, blk)
            d["replay_usd"] = round(usd(best["profit"], pair["debt_price"]), 4) if best else None
            if best:
                cum = state.setdefault("replay_cum", {"n": 0, "usd": 0.0})
                cum["n"], cum["usd"] = cum["n"] + 1, round(cum["usd"] + max(0.0, d["replay_usd"]), 4)
            else:
                d["replay_why"] = sorted({n for _, n in rv})[:4]
        except Exception as e:  # noqa: BLE001
            d["replay_why"] = str(e)[:100]
    return d


def judge_races(state, fresh, known_before, res):
    """他人の清算と見比べる：先にガス後プラスの試算ができていた → won_race、借り手は知っていたができていなかった → lost_race。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps = state.setdefault("episodes", {})
    for i, lq in enumerate(fresh):
        ep = eps.get(lq["borrower"])
        if ep and lq["block"] > ep["block"]:
            out = "won_race"
            eps.pop(lq["borrower"], None)
        elif lq["borrower"] in known_before:
            out = "lost_race"
            fail(res, "race_lost")
        else:
            out = "unknown"
        race[out] += 1
        if i >= len(fresh) - RACE_DETAIL and time.time() - state.get("race_t", 0) >= RACE_SEC:
            state["race_t"] = time.time() if i == len(fresh) - 1 else state.get("race_t", 0)
            d = race_detail(state, lq)
            d["race"] = out
            if ep:
                d.update({"our_block": ep["block"], "our_net_usd": ep["net_usd"]})
            state["race_log"] = (state.get("race_log", []) + [d])[-20:]
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for k, v in race.items():
        cum[k] += v
    return race


def _step(state, res):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    head = int(rpc("eth_blockNumber", []), 16)
    PIN["block"] = hex(head)
    try:
        load_markets(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "Benqi の Comptroller・市場が読めない・一致しない")
        res["errors"] += 1
        return
    known_before = set(state.get("borrowers", {}))
    # 12-23：割れた人の確認をいちばん先に。前は古いログ・借金の読み直しの後で、1 回 38 秒かかっていた
    parts = {}

    def timed(name, f, *a):
        t = time.time()
        try:
            return f(*a)
        finally:
            parts[name] = round(time.time() - t, 2)
    first = not state.get("hot")
    short = [] if first else timed("accounts", shortfalls, state, t0, res)
    eps = state.setdefault("episodes", {})
    skip_now = state.get("skip", {})
    act = [b for b, _ in short if skip_now.get(b, 0) <= t0 and b not in eps]     # いま試すべき人。居れば、ほかの読み取りは次の回
    fresh, race = [], {"won_race": 0, "lost_race": 0, "unknown": 0}
    state.setdefault("race_cum", dict(race))
    scanned = first or t0 - state.get("scan_t", 0) >= (SCAN_LATE_SEC if act else SCAN_SEC)      # 12-29：試すべき人が居続けても、SCAN_LATE_SEC に 1 回はログを読む（読まないと勝ち負けも新しい借り手も止まる）
    if scanned:
        state["scan_t"] = t0
        fresh = timed("logs", scan, state, head, t0, res)
        race = timed("race", judge_races, state, fresh, known_before, res)
        if first or state.get("heavy"):
            timed("refresh", refresh, state, t0, res)
        if first:
            short = timed("accounts", shortfalls, state, t0, res)
        elif state.get("heavy"):
            try:
                timed("warm", warm_routes, state, t0)
            except Exception as e:  # noqa: BLE001
                fail(res, rpc_kind(e), "warm:" + str(e)[:120])
    res["sec_parts"] = {**parts, "heavy": bool(scanned and state.get("heavy"))}      # どこで時間がかかっているか
    short_set = {b for b, _ in short}
    gone = PIN["read"] - short_set      # 12-27：健全と読めた人だけ。読めなかった・見なかった人の機会は閉じない（同じ機会を 2 回数えていた）
    if scanned:             # ログを読まない回で消すと、他人が取ったときに won_race を数え損なう
        for b in [b for b in eps if b in gone]:
            eps.pop(b)      # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    avax_usd = avax_price(state) if short else 0.0
    gas_price = int(rpc("eth_gasPrice", []), 16) if short else 0
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b not in gone}
    state["skip"] = skip
    # 12-29：通信の失敗だけで決まらない人は、休ませずに列の後ろへ回す（毎回失敗する人が枠を占めて、ほかの人に順番が来なかった）
    tried = state["tried"] = {b: t for b, t in state.get("tried", {}).items() if 0 <= t0 - t < 1800}
    todo = sorted(((b, sf) for b, sf in short if b not in skip), key=lambda x: tried.get(x[0], 0))[:MAX_CANDIDATES]
    cands, revert_detail, positive_now = [], {}, 0
    for borrower, sf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        try:
            positions = positions_of(state, borrower)
            pair = pick_pair(positions, state["cf"], state["inc"])
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        if pair is None or pair["repay"] <= 0 or pair["repay_usd"] < MIN_REPAY_USD:
            stuck = pair is None and any(p["borrow"] > 0 and p["m"].lower() in NO_BORROW for p in positions)
            fail(res, "no_route" if stuck else "price_unreliable" if pair is None else "dust_skipped")
            skip[borrower] = t0 + (SKIP_DUST_SEC if stuck or is_dust(positions, state["cf"], state["inc"]) else SKIP_SOON_SEC)
            continue
        if avax_usd <= 0 or gas_price <= 0:
            fail(res, "price_unreliable", "AVAX の価格・ガス価格が取れない")
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            pair, best = best_of(state, borrower, positions, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            tried[borrower] = t0
            continue
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        c = {"borrower": borrower, "shortfall_usd": round(sf / 1e18, 6), "t_debt": pair["t_debt"], "t_coll": pair["t_coll"],
             "repay_max_usd": pair["repay_usd"], "block": head}
        cands.append(c)
        if best is None:
            kinds = [k for k, _ in reverts] or ["sim_revert_protocol"]
            c["result"] = max(set(kinds), key=kinds.count)
            fail(res, c["result"])
            # 12-23 paper-judge：機会 20 回が全部取り消しで、次の回に消えて理由が分からなかった。直近 8 件を残す
            state["misses"] = ((state.get("misses") or []) + [{**c, "reverts": sorted({n for _, n in reverts})[:6]}])[-8:]
            if reverts and not c["result"].startswith("rpc_"):      # 12-27：通信の失敗・時間切れだけの人は休ませない（まだ試せていない）
                skip[borrower] = t0 + SKIP_FAIL_SEC
            else:
                tried[borrower] = t0
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd, cost, net = net_usd(best["profit"], pair["debt_price"], gas, gas_price, avax_usd)
        c.update({"result": "sim_ok", "hops": len(best["route"]), "repay_usd": round(usd(best["repay"], pair["debt_price"]), 4),
                  "profit_usd": round(p_usd, 6), "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6),
                  "breakeven_gwei": round(p_usd / avax_usd / gas * 1e9, 1)})     # 相手のガス価格（race_log）と比べる
        if net <= 0:
            fail(res, "sim_negative")
            skip[borrower] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        if borrower not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[borrower] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        # 12-23 監査 c：依頼は RESEND_SEC ごとに出し直す。前は最初の 1 回だけで、送る係がその 1 回を見送ると（直前の確認の失敗・送信の間隔 60 秒）、
        # 開いている間ずっと送られなかった
        ep = eps[borrower]
        if t0 - ep.get("sent_t", 0) >= RESEND_SEC:
            ep["sent_t"] = int(t0)
            res.setdefault("intents", []).append({
                "chain": CHAIN, "why": f"{borrower[:10]} 純益 {net:.4f} ドル",
                "data": "0x" + liq_data(pair["t_debt"], pair["t_coll"], borrower, best["repay"], best["route"],
                                        min_profit_floor(best["profit"], p_usd, cost)).hex()})
    if not todo:
        fail(res, "no_opportunity")
    h = state.get("hist", {})
    top = lambda k: sorted(h.get(k, {}).items(), key=lambda kv: -kv[1])[:5]  # noqa: E731
    res.update({
        "head": head, "core": state["core"], "markets": len(state["markets"]), "markets_skipped": state["markets_skipped"],
        "borrowers": len(state["borrowers"]), "shortfall_accounts": len(short), "skipped_accounts": len(short) - len(todo),
        "scan": {"fwd": state["fwd"], "back": state["back"], "back_floor": state["back_floor"], "back_chunk": state.get("back_chunk", LOG_CHUNK),
                 "old": {k: v for k, v in state.get("old", {}).items() if k != "seen"}},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state["race_cum"], "race_log": state.get("race_log", [])[-3:],
        "replay_cum": state.get("replay_cum"),
        "hist": {"n": h.get("n", 0), "last_block": h.get("last_block", 0), "n_borrowers": len(h.get("borrowers", {})),
                 "top_borrowers": top("borrowers"), "top_liquidators": top("liquidators"), "by_200k": h.get("by_200k", {})},
        "earner_seen": sum(h.get("liquidators", {}).get(a, 0) for a in EARNERS),
        "sim_positive_now": positive_now, "open_episodes": len(eps), "candidates": cands[:5], "revert_detail": revert_detail, "misses": state.get("misses", []),
        "avax_usd": round(avax_usd, 6), "gas_price_gwei": round(gas_price / 1e9, 1), "sec": round(time.time() - t0, 2),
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


# BenqiLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/test_fb_liq_benqi_avax.py が、作り直した結果と一致することを確かめる）。
RUNTIME = "0x60806040526004361061007c575f3560e01c80638da5cb5b1161004c5780638da5cb5b14610132578063a03e4bc314610150578063d9c54e661461016f578063fa461e331461019c575f80fd5b80631b11d0ff146100875780632cebdeb2146100bb578063738e4795146100f25780637a4e4ecf14610111575f80fd5b3661008357005b5f80fd5b348015610092575f80fd5b506100a66100a1366004611277565b6101bb565b60405190151581526020015b60405180910390f35b3480156100c6575f80fd5b506002546100da906001600160a01b031681565b6040516001600160a01b0390911681526020016100b2565b3480156100fd575f80fd5b506003546100da906001600160a01b031681565b34801561011c575f80fd5b5061013061012b3660046112ee565b6102eb565b005b34801561013d575f80fd5b505f546100da906001600160a01b031681565b34801561015b575f80fd5b506001546100da906001600160a01b031681565b34801561017a575f80fd5b5061018e610189366004611318565b610330565b6040519081526020016100b2565b3480156101a7575f80fd5b506101306101b63660046113d0565b610659565b6001545f906001600160a01b0316331415806101e057506001600160a01b0384163014155b806101ee5750600454600114155b1561020c57604051630d84beff60e31b815260040160405180910390fd5b5f6102188785856106d2565b6040516370a0823160e01b81523060048201529091505f906001600160a01b038316906370a0823190602401602060405180830381865afa15801561025f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610283919061141f565b905061028f878961144a565b8110156102c857806102a1888a61144a565b60405163ba0e3cc360e01b8152600481019290925260248201526044015b60405180910390fd5b6102dc82336102d78a8c61144a565b610af8565b50600198975050505050505050565b5f546001600160a01b03163314610315576040516330cd747160e01b815260040160405180910390fd5b5f5461032c9083906001600160a01b031683610bed565b5050565b5f80546001600160a01b0316331461035b576040516330cd747160e01b815260040160405180910390fd5b6004541561037c57604051633ef3337560e01b815260040160405180910390fd5b600383111561039e5760405163c4c321d160e01b815260040160405180910390fd5b5f6103a889610c1c565b50905083158015906103ff57506001600160a01b03811685856103cc600182611463565b8181106103db576103db611476565b90506080020160600160208101906103f3919061148a565b6001600160a01b031614155b1561041d5760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038316906370a0823190602401602060405180830381865afa15801561046a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061048e919061141f565b905060015f9054906101000a90046001600160a01b03166001600160a01b03166342b0b77c30848a8e8e8e8d8d6040516020016104cf9594939291906114d2565b6040516020818303038152906040525f6040518663ffffffff1660e01b81526004016104ff9594939291906115a3565b5f604051808303815f87803b158015610516575f80fd5b505af1158015610528573d5f803e3d5ffd5b50506040516370a0823160e01b81523060048201525f92506001600160a01b03851691506370a0823190602401602060405180830381865afa158015610570573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610594919061141f565b90508181116105a3575f6105ad565b6105ad8282611463565b9350848410156105da5760405163c7cdcdad60e01b815260048101859052602481018690526044016102bf565b5f60045580156105fb575f546105fb9084906001600160a01b031683610bed565b604080516001600160a01b038d811682528c81166020830152918101869052908a16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a2505050979650505050505050565b6005546001600160a01b03163314158061067c57506005546001600160a01b0316155b8061068a5750600454600114155b156106a857604051630d84beff60e31b815260040160405180910390fd5b6006546106cc906001600160a01b0316335f87136106c65785610bed565b86610bed565b50505050565b5f808080806106e386880188611670565b93509350935093505f6106f585610c1c565b90965090505f61070485610c1c565b50905082515f1480156107295750866001600160a01b0316816001600160a01b031614155b156107475760405163c4c321d160e01b815260040160405180910390fd5b5f821561080d57600254604051632e1a7d4d60e01b8152600481018d90526001600160a01b0390911690632e1a7d4d906024015f604051808303815f87803b158015610791575f80fd5b505af11580156107a3573d5f803e3d5ffd5b5050604051635572051560e11b81526001600160a01b03888116600483015289811660248301528a16925063aae40a2a91508d906044015f604051808303818588803b1580156107f1575f80fd5b505af1158015610803573d5f803e3d5ffd5b50505050506108bf565b61081888888d610af8565b604051637af1e23160e11b81526001600160a01b038681166004830152602482018d9052878116604483015288169063f5e3c462906064016020604051808303815f875af115801561086c573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610890919061141f565b905080156108b457604051631fc9a2c360e21b8152600481018290526024016102bf565b6108bf88885f610af8565b6040516370a0823160e01b81523060048201526001600160a01b0387169063db006a759082906370a0823190602401602060405180830381865afa158015610909573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061092d919061141f565b6040518263ffffffff1660e01b815260040161094b91815260200190565b6020604051808303815f875af1158015610967573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061098b919061141f565b905080156109af5760405163eeddaac560e01b8152600481018290526024016102bf565b4715610a1a5760025f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b158015610a02575f80fd5b505af1158015610a14573d5f803e3d5ffd5b50505050505b835115610aea576040516370a0823160e01b81523060048201525f906001600160a01b038416906370a0823190602401602060405180830381865afa158015610a65573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a89919061141f565b90505f5b8551811015610ae757610aba868281518110610aab57610aab611476565b60200260200101518584610cb4565b9150858181518110610ace57610ace611476565b6020908102919091010151606001519350600101610a8d565b50505b505050505050509392505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063095ea7b3906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050604051610b5c91906117a0565b5f604051808303815f865af19150503d805f8114610b95576040519150601f19603f3d011682016040523d82523d5f602084013e610b9a565b606091505b5091509150811580610bc85750805115801590610bc8575080806020019051810190610bc691906117bb565b155b15610be657604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063a9059cbb90606401610b23565b6003545f9081906001600160a01b0390811690841603610c4b5750506002546001600160a01b03169160019150565b826001600160a01b0316636f307dc36040518163ffffffff1660e01b8152600401602060405180830381865afa158015610c87573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cab91906117da565b935f9350915050565b5f811580610cd75750826001600160a01b031684606001516001600160a01b0316145b15610cf55760405163c4c321d160e01b815260040160405180910390fd5b60608401516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610d3d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d61919061141f565b90505f85606001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610e9d578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb0830838781610de85773fffd8963efd1fc6a506488495d951d5263988d25610def565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610e56573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e7a91906117f5565b5050600580546001600160a01b031990811690915560068054909116905561119b565b856020015160ff1660030361106a57612710866040015161ffff1610610ed65760405163c4c321d160e01b815260040160405180910390fd5b5f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610f17573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f3b919061182d565b50915091505f8084610f6057826001600160701b0316846001600160701b0316610f75565b836001600160701b0316836001600160701b03165b915091505f8a60400151612710610f8c9190611879565b610f9a9061ffff168a61189b565b905080610fa98461271061189b565b610fb3919061144a565b610fbd838361189b565b610fc791906118b2565b9750610fd78a8c5f01518b610bed565b5f8087610fe557895f610fe8565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015611048575f80fd5b505af115801561105a573d5f803e3d5ffd5b505050505050505050505061119b565b856020015160ff166004036111825761108785875f015186610bed565b855f01516001600160a01b03166353c059a087606001516001600160a01b0316885f01516001600160a01b031663da10610c6040518163ffffffff1660e01b8152600401602060405180830381865afa1580156110e6573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061110a91906117da565b6040516001600160e01b031960e085901b1681526001600160a01b03919091169190911460048201523060248201526044016020604051808303815f875af1158015611158573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061117c919061141f565b5061119b565b60405163c4c321d160e01b815260040160405180910390fd5b60608601516040516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa1580156111e3573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611207919061141f565b6112119190611463565b9695505050505050565b6001600160a01b038116811461122f575f80fd5b50565b5f8083601f840112611242575f80fd5b50813567ffffffffffffffff811115611259575f80fd5b602083019150836020828501011115611270575f80fd5b9250929050565b5f805f805f8060a0878903121561128c575f80fd5b86356112978161121b565b9550602087013594506040870135935060608701356112b58161121b565b9250608087013567ffffffffffffffff8111156112d0575f80fd5b6112dc89828a01611232565b979a9699509497509295939492505050565b5f80604083850312156112ff575f80fd5b823561130a8161121b565b946020939093013593505050565b5f805f805f805f60c0888a03121561132e575f80fd5b87356113398161121b565b965060208801356113498161121b565b955060408801356113598161121b565b945060608801359350608088013567ffffffffffffffff8082111561137c575f80fd5b818a0191508a601f83011261138f575f80fd5b81358181111561139d575f80fd5b8b60208260071b85010111156113b1575f80fd5b60208301955080945050505060a0880135905092959891949750929550565b5f805f80606085870312156113e3575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611407575f80fd5b61141387828801611232565b95989497509550505050565b5f6020828403121561142f575f80fd5b5051919050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561145d5761145d611436565b92915050565b8181038181111561145d5761145d611436565b634e487b7160e01b5f52603260045260245ffd5b5f6020828403121561149a575f80fd5b81356114a58161121b565b9392505050565b803560ff811681146114bc575f80fd5b919050565b803561ffff811681146114bc575f80fd5b5f608080830160018060a01b03808a1685526020818a1660208701526040828a1660408801526060608060608901528489865260a0890190508a95505f5b8a81101561156f5786356115238161121b565b8616825260ff6115348887016114ac565b168583015261ffff6115478589016114c1565b1684830152828701356115598161121b565b8616828401529587019590870190600101611510565b509d9c50505050505050505050505050565b5f5b8381101561159b578181015183820152602001611583565b50505f910152565b5f60018060a01b03808816835280871660208401525084604083015260a0606083015283518060a08401526115df8160c0850160208801611581565b61ffff93909316608083015250601f91909101601f19160160c001949350505050565b634e487b7160e01b5f52604160045260245ffd5b6040516080810167ffffffffffffffff8111828210171561163957611639611602565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561166857611668611602565b604052919050565b5f805f806080808688031215611684575f80fd5b853561168f8161121b565b94506020868101356116a08161121b565b94506040878101356116b18161121b565b945060608881013567ffffffffffffffff808211156116ce575f80fd5b818b0191508b601f8301126116e1575f80fd5b8135818111156116f3576116f3611602565b611701868260051b0161163f565b818152868101925060079190911b83018601908d821115611720575f80fd5b928601925b8184101561178e5787848f03121561173b575f80fd5b611743611616565b843561174e8161121b565b815261175b8589016114ac565b8882015261176a8786016114c1565b878201528585013561177b8161121b565b8187015283529287019291860191611725565b9a9d999c50979a505050505050505050565b5f82516117b1818460208701611581565b9190910192915050565b5f602082840312156117cb575f80fd5b815180151581146114a5575f80fd5b5f602082840312156117ea575f80fd5b81516114a58161121b565b5f8060408385031215611806575f80fd5b505080516020909101519092909150565b80516001600160701b03811681146114bc575f80fd5b5f805f6060848603121561183f575f80fd5b61184884611817565b925061185660208501611817565b9150604084015163ffffffff8116811461186e575f80fd5b809150509250925092565b61ffff82811682821603908082111561189457611894611436565b5092915050565b808202811582820484141761145d5761145d611436565b5f826118cc57634e487b7160e01b5f52601260045260245ffd5b50049056fea26469706673582212203203323ddc9002ce67fc140e9baa88e7996ea653728f007fc3bedd2e9c13f33164736f6c63430008180033"

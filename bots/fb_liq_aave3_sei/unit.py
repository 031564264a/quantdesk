"""fb_liq_aave3_sei：Sei（chainId 1329）の Aave v3 型の貸し借り（Pool 0x4a4d9abd36f923cba0af62a39c01dec2944fb638）の清算を、
本番で送るのと同じ取引の eth_call で試算する paper の単位（bots/fb_liq_aave3_xlayer の写し。契約は呼び返しの名前 3 つを足しただけ）。

作り手：earner-pc（Claude Opus 5.6、2026-12-23）。実資金なし・送信なし・鍵なし。
まねた相手（wiki status/markets.json の aave_auto_sei_0x4a4d9a。24 時間に 14 件・黒字の合計 0.39 ドル・全部が割れてから 60 秒以上あと）：
  契約 0x2a33f05ff41cdaf69ad0f5ee5cbe656406531bac（14 件中 13 件。送り主は毎回変わる。利益は 0x9c6203037c78aebf928f76aa5b6e8819fb87a352 へ WSEI で）
証拠の取引（受領書を tools/rpc_quick.py で読んだ。12-23 20:35）：
  0x858740746f64af586f2dc1f6c5300f44c1dddabcc4352675b856c84895995aaa（ブロック 250292957）
    USDC 2.960919 を返済 → SolvBTC を受け取り Algebra 型のプール 0x8f7160e4 で WBTC に → 0x3d20e928 で USDC を返す。残り 4.2848 WSEI（約 0.13 ドル）、ガス 0.0727 SEI（約 0.002 ドル）
  0x322a541831a77cc0821cba1931e8c35bbbb3e1a623989267824610c18d889c45（ブロック 250282424）
    USDC 0.669836 を返済、残り 1.3001 WSEI（約 0.04 ドル）、ガス 0.0938 SEI（約 0.003 ドル）
**額は小さい**：ふだんの日は全員で 1 日 約 0.39 ドル。値下がりの日（12-05）の大口は値段の更新と同じブロックで取られ、残るのは小口（10 時間で 約 10 ドル。
ledger/batch-20261223-0722-crashwin2）。それでも作る理由：残っている時間が分単位、取り手がほぼ 1 者、ガスが 1 件 約 0.002 ドル。
**est_net_usd は誰にも先を越されなければの額で、勝率は入っていない。** 勝てるかは race_cum で測る。

X Layer の単位と違う所：
  - 借り先：USDC・USD₮0・WBTC は、プール自身のフラッシュローンが止められている（設定の 63 ビット目が 0）。Morpho（Sei、手数料なし）から借り、
    足りなければプール自身（許されている通貨だけ、0.05%）から借りる。どちらも足りなければ、Morpho にある分だけ返す。12-23 の Morpho の残りは USDC 約 1,682 ドル・WSEI 約 3.7 万ドル。
  - 売り場：DragonSwap（工場 0x179d9a55）・工場 0x0596a046・Algebra 型の 4 プール。
  - 利益：借入が USDC・USD₮0・WSEI ならそのまま、ほかは同じ取引で USDC に替える（exit）。
やること（1 回 = 30 秒ごと）：
  1. getReservesList()・オラクル・aToken／借入トークンを読む。
  2. Borrow・Repay・LiquidationCall のログで借り手を集める（新しい側へ進む＋古い側へさかのぼる）。
  3. 全員は 600 人ずつ順に、HF 1.10 未満の人は毎回、getUserAccountData で読む。
  4. AaveForkLiquidator.liquidate(...) を eth_call で試算する：借りる → liquidationCall → 売る → 返す。
  5. ガス後プラスなら sim_positive_step（同じ借り手の同じ機会は 1 回だけ。依頼 intents は割れたままで試算がプラスの間、30 秒おきに 10 回まで）。
  6. 他人の清算と見比べて won_race / lost_race / unknown を数える。
他人の利益は est_net_usd に数えない。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
未確認：サーバーの中継（paper/sei）での動作と 1 回の時間、借り手の一覧（古いログを返す公開ノードは 1 つだけで、確かめた深さは 600 万ブロック前まで。それより前からの借り手は、種に入れた人のほかは、動きがあるまで見えない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aave3_sei"
CHAIN = "sei"
RELAY = "http://127.0.0.1:8545/paper/sei"

# ---------- 市場ごとの設定（このクラウドの作業場からはチェーンを読めないので、起動のたびにオンチェーンで確かめる） ----------
POOL = "0x4a4d9abd36f923cba0af62a39c01dec2944fb638"       # Aave v3 型の Pool。getReservesList() が 19 資産を返す（12-23 確認）
EARNERS = ("0x2a33f05ff41cdaf69ad0f5ee5cbe656406531bac",)  # LiquidationCall の liquidator に出る契約
EVIDENCE_TX = "0x858740746f64af586f2dc1f6c5300f44c1dddabcc4352675b856c84895995aaa"
WNATIVE = "0xe30fedd158a2e3b13e9badaeabafc5516e95e8c7"    # WSEI（symbol() で確認。18 桁）
USDC = "0xe15fc38f6d8c56af07bbcbe3baf5708a2bf42392"       # USDC（symbol() で確認。6 桁）
USDT = "0x9151434b16b9763660705744891fa906f660ecc5"       # USD₮0（symbol() で確認。6 桁）
WBTC = "0x0555e30da8f98308edb960aa94c0db47230d2b9c"       # WBTC（8 桁）
WETH = "0x160345fc359604fc6e70e3c5facbde5f7a9342d8"       # WETH（18 桁）
SOLVBTC = "0x541fd749419ca806a8bc7da8ac23d346f2df8b77"    # SolvBTC（18 桁）。相手の例の担保。売り場は 0x8f7160e4（中に約 15 ドル分）だけ＝小口しか売れない
EVIDENCE_ASSETS = (SOLVBTC, USDC)                         # 相手の例の担保・借入
# 12-05 と 12-23 に実際に清算された借り手（受領書から。ログのさかのぼりでは古い借り手が見えないので、はじめから入れておく）
SEED_USERS = (
    "0x116631f6db521da42425607b54b365ac49009588",
    "0xb0b57b259ea4b64c1d06465b74fdf27800943629",
    "0xb56e2ee84b0bf696deac36eaf3b00296a2067eba",
    "0xc8b19839ae371bd541f20b15c3a3cb82bfb6a6c6",
)
AAVE = "0x0000000000000000000000000000000000000000"       # 別の Aave の Pool は使わない
SRCS = (0, 2)                                             # 0 = Morpho（手数料なし）、2 = 清算するプール自身の flashLoanSimple（0.05%。許されている通貨だけ）
EVIDENCE_POOLS = ("0xcca2352200a63eb0aaba2d40ba69b1d32174f285",      # USDC/WSEI、0.3%（12-23：USDC 約 145 万・WSEI 約 271 万ドル分）
                  "0x3d20e9286c1bccf210aa4b3d31c3b70b69a9cb04",      # WBTC/USDC、0.05%
                  "0x9f1b5de11928ce3efd8c837b793052eec3d55161",      # USDC.n/WSEI（工場 0x0596a046）
                  "0x8f7160e4a9ddea72dcc24851953c6e6284cf8e60",      # WBTC/SolvBTC（Algebra 型）
                  "0xe4c9be179c92cf5c7a07c5717d816e8cbe0b8e7e",      # USDC.n/SolvBTC（Algebra 型）
                  "0x8ce9f74927d62a89050aa52de4f56b23f201a7df",      # WBTC/WSEI（Algebra 型）
                  "0x36d1dbdc5dd48a57bd355ccace4179887b59c618")      # WBTC/USDC（Algebra 型）
EVIDENCE_V2_POOLS = ()                                    # SyncSwap（種類 4）は使わない
ALL_EVIDENCE_POOLS = EVIDENCE_POOLS + EVIDENCE_V2_POOLS
ZERO = "0x" + "0" * 40
MORPHO = "0xc9cDAc20FCeAAF616f7EB0bb6Cd2c69dcfa9094c"    # Sei の Morpho（flashLoan と onMorphoFlashLoan がコードにある。12-23 確認）
VAULT = ZERO                                              # 使わない（src 1）
CASH_OUT = USDC                                           # 利益を受け取る通貨（6 桁）。借入が下の NO_EXIT 以外なら、同じ取引の中で利益をこれに替える
CASH_DEC = 6
NO_EXIT = (USDC, USDT, WNATIVE)                           # 借入がこれなら替えない（そのまま換金できるお金）
MAX_EXITS = 3                                             # 試す「利益の道」の数（1 本目で大きさを決め、残りは最後に比べる）
STABLES = (USDC, USDT)                                    # 基準通貨の見分け用
MIDS = (USDC, WNATIVE, WBTC, USDT, WETH)                  # 2 段のルートの中継に使う通貨
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ("0x179d9a5592bc77050796f7be28058c51ca575df4", "0x0596a0469d5452f876523487251bdde73d4b2597")   # 相手のプールの factory()（getPool(a,b,uint24)）
V3_FEES = (100, 500, 3000, 10000)
CL_FACTORY = ZERO            # tickSpacing で引く工場（Etherex 型）は X Layer では使わない
SYNC_FACTORY = ZERO          # SyncSwap は Sei では使わない
CL_TICKS = ()
V2_FACTORIES = ()
MAX_FACTORIES = 4
NATIVE_USD_FALLBACK = 0.0    # オラクルにネイティブの価格が無いときの値（0 = 価格なしとして数えない）
NATIVE_MIN_USD = 0.001       # SEI は 12-23 に 0.030 ドル。これ以下なら読み違いとして数えない
L1_FEE_USD = 0.0             # 受領書 3 件の費用は gasUsed × 実際のガス価格だけ（0.073〜0.094 SEI）
LOG_CHUNK = 2000             # 公開ノードで 1,900 ブロックの読みが通った（断られたら半分にする）
BACK_MAX = 8_000_000         # さかのぼる上限（1 ブロック 約 0.4 秒で 約 37 日。公開ノード 1 つが 600 万ブロック前のログを返した）

SIM_GAS = 6_000_000          # 試算のガス上限（証拠の清算は 142 万〜185 万）
DRY_ADDR = "0x00000000000000000000000000000000000fb2ae"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 100
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 6            # 1 回に最大 12,000 ブロックまで追いつく（30 秒で約 75 ブロック進む）
BACK_CHUNKS = 30          # 古い側：HEAVY_BUDGET_SEC の中で
FWD_START = 3000
MAX_BORROWERS = 12000     # 毎回読むのは割れそうな人（hot）だけ。全員は少しずつ順に読む
MC_CHUNK = 100
SWEEP_CHUNKS = 6           # 1 回に順に読む人数 ÷ MC_CHUNK（12,000 人なら約 10 分で 1 周）
HOT_HF = 1.10              # これより低い人を毎回読む
HOT_N = 400
HOT_MIN_USD = 0.3          # 相手の例は返済 0.67〜2.96 ドルと小さいので、小口も毎回読む
ASK_GAP, ASK_MAX = 30, 10  # 割れたままの人の依頼を出し直す間隔（秒）と、同じ機会の回数の上限（空振りのガス代を抑える）
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 8
MAX_PAIRS = 3             # 1 人につき試す（借入, 担保）の組の数
# 返済額（借入に対する割合）。小口は全部、大口は売り場と Morpho の残りに合わせて小さく
SIZES = ((1, 1), (1, 2), (1, 5), (1, 10), (1, 20), (1, 40), (1, 80), (1, 160))
REFINE = ((3, 2), (3, 4))  # いちばん良い大きさの前後
PROBE = (1, 20)            # 道を比べるときの大きさ
PROBE2 = (1, 160)
TOP_ROUTES = 2
MIN_DEBT_USD = 0.3        # これ未満の借入は塵として試算しない（相手の例は返済 0.67 ドルで +0.04 ドル）
HEAVY_BUDGET_SEC = 5      # さかのぼりに使う時間の上限（1 回）。越えたら残りは次の重い回に回す
# 前もって集めた借り手 257 人（12-30 01:12 に借金があった人の全員）。ブロック 244,002,000〜251,529,738 の Pool の Borrow・Repay・LiquidationCall を
# evm-rpc.sei-apis.com で全部読んだ（読めない区間 0）。それより前は、この口も出さない（ほかの 3 つはもっと新しい所しか出さず、drpc は一時エラーで未確認）ので、さかのぼっても読めない。
# なので SEED_FROM は、さかのぼりの下限（BACK_MAX）より下に置いて、同じ所を読み直さないようにする。
# 足りないもの：市場の借入 約 119.7 万ドルのうち WSEI の 約 114 万ドルは、もっと前に借りた人のもので、番地が分からない（覆えているのは 約 2.4 万ドル）
SEED_FROM, SEED_TO = 240_000_000, 251529738
SEED_HEX = (
    "000c1bd0e5f3bc7e723fe6d159e40ecb3e97f006 00857190ee345b2de4de0cd38f76b275beded1ed 016251f81aeb9ab965955086b221ab3a72995ad5 "
    "01a66607e2f13f89c1af094e7bac50082f094686 029246ad7dd55ccefcead287d9eab3d5009a5814 02b1c8eaef7526cd7f072a69324db9948808095f "
    "02e622a294cf436eb53dd0fa09f2ba0f1f773115 03cbcf0c6648c44aefa7aec87807913c929dddad 05578609bc8fb66c0c4e14e008f74053351eb734 "
    "0630cb10adba3327fbcc536ff071be10b9b1fbf9 0769ff5eafdb50efd73d10dee9b10de3614ac4c4 08ac83c5d1dae636334c8fe22ce69fb49a1f8413 "
    "0bf46090e859f8282327d70faa16ee0a0665ab85 0c9f4648a873a00a8b2acee0b48dcd7eba99409e 0e2cf440b287d7ce059d315bf936ff11c645bb24 "
    "0ec561171abfb8c07a596c9d6962b1bdccb5d4b6 0edfd4c73e8007f0674c3307e1fad0bd55eb2cc9 0f8d4257e7c5b46ddf27c5a83418fcd1a97d0db3 "
    "116631f6db521da42425607b54b365ac49009588 11a2b5969b3f7f4f322e841c2bd473f4eea38724 12a6a2615ca7f12ffeef16d09bb4518b05556c00 "
    "153530320236cc98130f6a137a4f277efbd592aa 153ba6b10c151e1ed10b46afcd94227558dbd3b2 17424ccccae665fa85c3d424540e9fa87a5af3a5 "
    "175b86397f28d0371121324c6b2868fd2ff3d1cb 17f3119f6afa66c5c677d0b5d3e85c4a08836fe7 194e061dfdf153c8ae93c74c327e570800912577 "
    "198685b395822caad50df9af0bd421bc583d3542 1aeef356195e18bde719e01a264fa484376d2989 1b63169f406d940528a39daa1837108ee5580eb7 "
    "1b721c961df7d037552a3779f0f61c8a84058e53 1caadf5b47a3f66ea520ecb38d8eca2825b05661 1d13aaec5802e414ea27ab14a27f6209dffb333d "
    "1d6c50763340056d50263bf6018686bf45d0997f 1e2735fcfa4f90e340571f123bebfd784ae4978a 1f7774c5355c1a51deee49841861c6e446b32211 "
    "1fc71f36ec5df72da35cb66b9ba5f5563414a26f 2259a690287a450b29e1647ab875cc3e8d321dce 23d4464be8af376d514bf8432a9c82caab8f8df0 "
    "23f5d21f49ba624e5d04408de6f385d525b63123 24a0e6eb8b4b7c63ef789cf3cb1c50ab51cb9e36 26301fcf10e3fb6a24b74a89bc8a84c5af9cc53a "
    "26ca4fd5e5f3dfd6d6e6ea873657648cfbabf296 273c99e50cc60013ff370c25b5d32f920c739cb0 2866599fd4302df181122cc7dfa48722dfcaf2c9 "
    "28bdb01fb9e2e65cd04fee0d33f2d9e3e9401093 2923824468413e0fc09ba3412b4e558e580b84ea 2a5ece5dafb3110897311278349a220777203ae5 "
    "2bcb632086f0ece666579c2dc3cb77e6db8e170c 2c0f7245d43bfc905db901d98a164ca2c567d7fc 2e1b6ad083e3edee4e9873c62de0a427f37c169d "
    "2e2bee983cfc39f8590c513dd49cd4462b7c19b6 2f874b0d7014c614094617d7c4b146de53d4a4f1 31990c42868e43415373fda775862108681e1774 "
    "319aa8dd78b9f248f24b075adce33b1c1632ae38 32c56ffb117d9967623a0f548d96318252c5e56b 3328f1efe8f3aba9e906e947da6aa0789bf0c1b1 "
    "37b087c415820fe8749c73df68fd007f81767740 37f6c7149f2481a88a2241057d2756f7ce5e44c8 3d3adca383314bd6e429a492b54f6c8153d0c2bd "
    "3e55fdb40d9c492889f131562e46ce47759f910f 3fbb8b37da77fbe244ddb64acd466fc6f0147770 402834230d50f4d6498a88be8eadb8f149568909 "
    "404d548f61f63c9743865f7f345ac7348b1ed0da 40b94bf8ea747a4d495b9245bdcd358c90004e65 40d77c725bf31e63eb0f389d37e3368f068ca6d9 "
    "422adba73bfa5ff693222d5614cae4ec1fdc3fd6 4232beddb1b7b35dbddb41b4c189ddf59247a55e 43d5cfeeab0728c798555cfbd2b98328b87d7cec "
    "44f3dd09b4bc384736337566eb7cdc23d69d04b7 45f0d5dc68bff27448cd2e78f00fe5cfc0e54c16 4669cb4583d58d736d32e37a423db8e031ed55e8 "
    "48dcab94c7d5742b0ec228975019af8f075dd949 49373876b9d33d89e1ffc76f945d4048cafd92a1 496ff7152a651010f47454b8df880973404e732c "
    "4acf6b3e08f8002fb0b06ffb91b13383d536202c 4dc4957e5e6867d398e7dab39ed431e4b3d4e0aa 4f3110cf9e9ce7df20cfce1551c06eb5ac49e1c4 "
    "50c420ff1e2c879a4ff89ba8408e0646a2240d5c 52570284f4ac065d7786bdd21d1b650f0fe1a532 52c9ccea0469d20f440d4a47be796b799810f3c3 "
    "5490458085a313f6d53241dc6a27294766b667bf 557f5460485b0daaecbab836dd8d616a38b240b6 575d53b94726230abed55d5ce44238f38fa220aa "
    "5840832de82a97dad8c4d5a4570c8eaaa5643365 5af2bcae12ff59ee83b5e2a91f173547b11ccbf4 5b7767e66074785d91e00cc7fbea67c8832dfa01 "
    "5c1f390681f2267d6c4a11e0a54d84bb075736bd 5e721271ae7f7a1895db451de9c0765b04f1b298 5e870ff161ecd0f1cd853372321783e1c20ace36 "
    "6167c242b8a6ae88248be89a388b6f18cd39d5b0 6335cf8030d335156d028f2d86b0f2cca91fd3f9 6416b4d97ec7fe7e92d7acc10b3b0ae9cc0fa344 "
    "65994fc27dad2c13afc476b88b9133b458cbd6d3 6678235f0b40631364dbba76d6b1d7b788dd20f7 6899788dea402f90cbf264fa00ab27694598dbb3 "
    "699d80f2d14a285228f7aff0c6bef7dbb705683a 6a94c1da36792e618d022f1e433e7cdffd6afa08 6cb7dd38c8e16b361128e7711222d63dc63d684f "
    "6cc07f195642ed980a89862833e9bf59998552cd 6cf9fb81d89ba1f8e1df952e7eb6722f4c154960 6dfd36b4eda49405bac95bd3bc5b3a901b702910 "
    "6e690fb36ec575040e800a94236a092677d385e1 7235cc762a5c8d5bf6a106dc288eda1c73452e88 72f8ba772d05b90d9a0d78d82fb398b1c6ceb81e "
    "762ccaff0462174af7d463c0259fa890273a7077 76fab5d7d6d400dfd3ca0b1e93f3466fbd31b88b 774f3ccadabd9bb9c0b841b64e9281ce86347c62 "
    "7754162dcd2060369097ba40333eec84a97b161b 7838a614c0c66d886be461d1f62ed1605da48c73 7887ba9b7acb2935d439f90eacfae8e365cbe7f4 "
    "79922b35b8e819c4e5e08814ba640097edf675e2 7ad846ad333469284b981c5d780580c1337677d2 7aecdb1bcc745dcd7d98ac36deacbee3016d0935 "
    "7c62278887e3e92fc800b98f6638fb7b254582db 7fb043e7ee281137e1b2df1569545578dd959fad 7fc2303ded85e006bcf4de4a4b2950b99f2aa846 "
    "8025e9a436037a03672436643c499e2d918f2771 809ea2bbf5c0d7fe7f78c3ce3fb119798484611e 81804d0e1f13783ce4e43b0b07ff07162642298e "
    "82313bb6b2f38569a1dc75c1e0d4794a6bbdff81 835a4608ddb76b14e6a261b2a1ce5f5bf353d7e3 838faaeb0557efab6489e31c4044f655762f7947 "
    "86e932794b7fd9f39c172c0831094c7e30e7b392 884d763dc778c62682b0c79e982ef1adb1bd6d59 894a133b6e91fe68e06e4fdffcf5d267e4499eec "
    "8a0eefb7d5f0fc4faa7d3082b10b19ee715c502e 8b4b8204f018c037052339f5d7d949c4c5ce9043 8dc1fee454d46cd440149fb84569889d112f78c2 "
    "8e2441eaaa0a008c4099454c936647a85f427d57 8f30e233e532f1a0c30cbfc38d0f5f1760c9cf66 8fcc03a00b1e684fabadb1f4468193e682d91a68 "
    "9252f52862028930809284ecf417232e2d2e2b5d 92d54824d32221ff3ac12b8cea62d3de3ac332b9 93121d8e64e123abc9203d6111c95a349c4c6e3c "
    "931bfe8f457df633848a482ab33e5abbec652bd9 933d16eec58781a1dbc649468ce4ec34f84eb244 93a20fbec4afb88fd2db1f97bfff8c501c0a37a5 "
    "93ce008b2b0c37147eb14935a4f6e18fc69aeee7 9471532cb46e9c7ed57ffe4046e7a53201c9bd62 94c7c73a9f9095b4e873a0d23cc0f7ac30ced104 "
    "95c4359482aaba174ed5a3ddf1515a44fc6b12ab 95d64308c45e864d977c0429cc454dfab0326d32 95de37e181b38a3addd936dc3c41667032d08e4a "
    "965b53ff87cc64bfb88c4d8f5c0ee6bcf42a3d2b 97888832522d6872273b43fbfadbadeedd1d09e6 97bc6a425f46cf3df7331f0098516450b75f5c1e "
    "9809c4cb5743f76247ccb6f51cd7c174615068ec 988bb1776a26634ed6f6ed6bbd3a4cffad6dd542 999a49655c94c825a34f755648e88cce45191224 "
    "9a9de9a0fe0ff22b990ca66d391220bda9a74c9e 9bd7a342706231f092aa3fb70a35e015e67e8180 9bdfbcb1a0b1b4946d5b1f9e65fb99e056961e3c "
    "9c21a2ecd0f9fcbf79d5623691ae2c34c92c6b10 9e17cfa33fe1717597c6aa81ffa8624ea9a89bd3 9f058a39bccf5162a2cbfc0688a9a958e0156b16 "
    "9f5b19e9affd0e626108113f278055226f228b47 9ff327b8ba999ea9f663b18aaab79e901c988f3d 9ffef233faa85986401f57b84c5ce3157274fb1c "
    "a0cf9f9f8229754ab7434b4c456e7874d7938a96 a4481de1a3f6983425dafb4558543bd9ac08616a a459e9313901e4d860fdafa50d96d094078ff8d0 "
    "a88786e760310bea592d464a80b1e0ba1e8a6c7d a9d555fcf01398677932d334c3cf3499eaf8fd9c aa027268ebc7aca902d2e1f9da62e782bd09c5f8 "
    "aa1c37c8af69489ef7be6f235099e4b650d87e1a ac526093097fe46338963050e9e4c8b7d8856d3c acfa2ce996fad30606d31271b96e02fd6acdbe20 "
    "af88cc26a2dc300d47a335f0d45ed5f924d89e8c afd6a8b2a13b49d19d4a4808e3fc59afcc1873df b0b57b259ea4b64c1d06465b74fdf27800943629 "
    "b47bc907da6521cf5dfe40291cfbdb63a462aaa2 b4c0bb1e0f5bae6ae44c8f17cd0e58f7aac81f01 b578c7e05e173fbabe0ec76713f0025247d826b3 "
    "b6424d3a052f247dbf205ae1f963a662d9d15125 b6c8f938802b29801fd8ac604d920a238af097af b72365c1cb4d0efced6c1654594b12706bb096dd "
    "b7c911858300175486df499be214d7d08c17155e b98078330a6ad97402a0cbf1af18e140a231e6a0 b9bcd27d391db21149f6212d1f03780d10a91cda "
    "bad58e133138549936d2576ebc33251be841d3e9 bb7b0e7022324ba25641f72c15a29891d24534af bd0cb89fdf3dc84abdeac5c611e9de1f0f1a5f0d "
    "bdf1ee8c12bdd9cd7decdeeac0b23f6a7088f738 be3e3bfc05c314a1b15434d99a63f4ddd224ac46 be8f940919003f6eeeeb10f0b1df03ad7da7ffde "
    "bf6f751c0d37fb01d13529c07dd336b1312e99cb bf83f6e1a4da8120484afe47b8edf1d5c45a2c3b c1041b37c1c19e918916b6a0a74b7b78cfc6284d "
    "c229053baa94ee35628077b1183f2af207b9a702 c231ba2d0eefdf7201acb2e832dd99023c8b777a c263fb3e801c83ebe2fc6943b6bd974b0c0af0d9 "
    "c3a8cd4d019db61838f7dc2bb32e156bf1fe1244 c448a7d88ee36b1a0c591097296b3a54c99d38e0 c47ac5c770306a6f32b5e16a2efe63c49d0219a7 "
    "c6610489cf97fb1bc3749ff294af7478fafaec32 c718a19b7cd185c7c498b57549f6eeab7b01f4b1 c77bd0ea8ee21530671451fd33b061d2ab8dcc55 "
    "c8a17dca0f631ba3862b5a5707be02cf4762d2a7 c8b19839ae371bd541f20b15c3a3cb82bfb6a6c6 c98acca479f0e9886d4bbff0bd703c59e2b81383 "
    "c9d195704d092a155e1447f1ba840d1437679fd4 c9e545613301b361e6098ee95f1200bf439fe22d ca9556d1c3d116e8234d18db33f3fba680cd06cf "
    "cae11f36afb6ef51d68917f865362623ff1231c8 cbfff955142e4537906f4ebd9e4ce036556f1669 ccc6ec0c608b10a5fe3abf54c4359383d498fe59 "
    "ce89ebb3f5cfa347df3bba13017a1860f2ad5eb6 d0151d429cce7ce6ddb43e4f6932fe46f9e0a86b d01e12a0f2581433eb42d02092e675b9a1134777 "
    "d04d759601279e05d9484aacb32d5631cff5272b d082aaa11f0a8da467e3aaf859d315ecd70a193a d1f8892a2bd39093e84b443802aef8478955e623 "
    "d2870e0eeee16ece8fb7430f308a04d97b27e3d8 d413960db9f84fcaca5519c590925c690f14038c d44053bee2eb1aeb888ea6219e48e3193851e3e6 "
    "d5417f34cd03bd7f63f849a38514e411f8cd3c50 d6b531a55cc24d3ba32b88f4946f45d642fe3a11 d7f97ab3418e0eabed608a869a0b924567b36b08 "
    "d90da30dd4596a9be14c444b553232f417d61c53 d9598060f73c0b0d5f468f14901fb7f0708b0842 da1c526f328d5e1872868c1825210e14dd6ef929 "
    "dcaf4da870ad07cfe8ad716495d2cf19d27963c2 e2e83e3ffc665051389dc117cab1e7702716c341 e34b8fa8f1137f6a7edc202d71ec8ff6263d73c1 "
    "e45d40e0ea15cdb2cccb3fb946f1d8affc7f726e e4d318e9f8247bfac325b6ac540e451abf23122e e4fb7e45f7d3ee5c36fee81e443dca88e5df2384 "
    "e63eb4131fe0d39f8b21c058fb5f029b8b8f5ab9 e65c0e2b42b756f3b40a4e6874e54aeebf14d179 e70b995332e8c34cc8d41f1233335974c0b9409d "
    "e94cfe1e417a72bb1d3876a697a2fa4c60294c5f ea1d1832d7140353bbca7941a0e3a28f053d2fa1 eb28ff29fee180fea60ed888e3f93a7f7d537d2b "
    "eb7386b5d4330aebf3300b1d93616e5dc557edc0 ece102c75f450bb5f6fab108fa4f769159f7a3f4 ed269c4f00dcd6f40ac0159696203264e5eef815 "
    "f01137277408bfd9de5baa68a08c780591cba2ea f070bcfe2479d57863b9c3a0a30c040067143200 f23272822238afbedb052f6278ae19f97f8d7328 "
    "f364516bcfbb53c2523b62f460935052764f2def f419f69fbbcd11a3e8b25154865ed7a52d3875f7 f55440fc5be191581cc3a316860167ba35c0fe06 "
    "f5b4ed231185ebe097f726a1ca8fc7ce2cf9be62 f670e9fbf7e2dc693588940c43e9b0d30fdcf4a5 f768ca7d2e0b43eb4229517de03255620f127cc3 "
    "f7e01c4400d1710675267cdd03970afe5c57b54e f7efec30adf9552cd508ae26f805bb2fc7303f50 f8e9464e4b1d7f5714ddc9da3f826ad2942b0704 "
    "fd6732f7a19f85ddd8bf9c882331675520a43c1e fda610172bc449110c3000c3df50ac2bc85225db fe23ec3ae70502bd19a419813722d4b28dd73ebf "
    "fed922f38a21860725b9781a2b21a2ea4657c759 ff0e381a2390385ec3cf71396e6e72349017736b ff49df692bb60e7d81db7a05a8e8bb56dbafd5a7 "
    "ff8da7ff34de74c7b87c2cb1e6438066976c3aed ffbe04ddd2aa6fe0a6693bcda8d382685eeee8ec "
)
BACK_WAIT_SEC = 1800       # 12-23 21:00：中継の提供元は古いログを約 10 万ブロックしか持たないことがあり、毎回 1 つエラーを出して止まっていた。休んで、別の提供元に当たるのを待つ
STEP_BUDGET_SEC = 24
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 25         # 売り場の値段が戻った瞬間に利益が出るので、次の回にはもう一度試す
# 12-24 13:05：売る道が 1 本も無い組（no_pool）は、道の覚え（ROUTES_TTL）が切れるまで答えが変わらない。25 秒で出し直すと、毎回同じ上位 4 人
# （うち 3 人は借入が frxUSD で、Sei に売り場が無い）だけを試算し、5 人目より後の割れた人に順番が回らなかった（12:37 の成績表：割れた 6 人・
# 試算は同じ 4 人・opportunities 5,901・positive 0。notes/fb/2026-12-24-1300-sei-frxusd-monad-strusd.md）。取引所の一覧が読めている時だけ長く休む。
SKIP_NOPOOL_SEC = 1800
GAS_FALLBACK = 1_900_000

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
S_LIQUIDATE = sel("liquidate(uint8,address,address,address,uint256," + HOP + "," + HOP + ",uint256)")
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
    """本番の minProfit（受け取る通貨の量。利益の道があれば USDC、無ければ借りた通貨）。12-18 P69（オーナー指示「P69 を直す」）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。
    試算の利益は超えない。前は半分だけで、通っても半分がガス代より少なければガス後マイナスになりえた。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))

def liq_data(src, coll, debt, user, amount, route, min_profit=0, exit=()):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut), ...]（担保の資産 → 借入の資産）。
    exit は利益の道（借入の資産 → USDC。最大 2 段。空なら替えない）。min_profit は受け取る通貨の量。"""
    return S_LIQUIDATE + encode(["uint8", "address", "address", "address", "uint256", HOP, HOP, "uint256"],
                                [src, coll, debt, user, amount, [tuple(h) for h in route], [tuple(h) for h in exit], min_profit])


def exits_for(state, debt, now):
    """利益の道の候補（借入の資産 → USDC、2 段まで）。借入が NO_EXIT（USDC・USD₮0・WSEI）なら [[]]（替えない）。見つからなければ []。"""
    if debt.lower() in NO_EXIT:
        return [[]]
    return [r for r in routes_for(state, debt, CASH_OUT, now) if 1 <= len(r) <= 2][:MAX_EXITS]


def paid_usd(profit, best, pair, prices, unit, base_usd):
    """試算の利益をドルにする。USDC で受け取るときはオラクルの USDC の値段、替えないときは借入の通貨の値段。
    値段が読めなければ 0（12-27：前は USDC を 1 ドルと決めて、欠測のときも黒字と数えた）。"""
    if best["paid"] == pair["debt"]:
        return value_usd(profit, pair["debt_dec"], prices.get(pair["debt"], 0), unit, base_usd)
    return value_usd(profit, CASH_DEC, prices.get(CASH_OUT, 0), unit, base_usd)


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
    for t in CL_TICKS if CL_FACTORY != ZERO else ():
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
    if coll.lower() != WNATIVE and debt.lower() not in (WNATIVE, USDC):      # 3 段（担保 → WSEI → USDC → 借入）。WSEI のプールが無ければ使われない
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


def pool_lends(ret):
    """getReserveData の戻り値（v3）→ プール自身の flashLoanSimple で借りてよい通貨か（設定の 63 ビット目）。"""
    return bool(word_int(ret, 0) >> 63 & 1)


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
        reserves[a] = {"a": toks[0], "s": toks[1], "v": toks[2], "dec": word_int(rd), "fl": pool_lends(rr), **reserve_use(rr)}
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
    """topics では絞らず手元で選ぶ（中継の paper レーンは topics の入れ子で空を返したことがある）。"""
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": POOL}], 30) or []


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
    for _ in range(BACK_CHUNKS if back_t >= state.get("back_wait", 0) else 0):
        if time.time() - back_t > HEAVY_BUDGET_SEC:
            break
        to = state["back"] - 1
        frm = max(state["back_floor"], to - chunk + 1)
        if to < frm:
            break
        try:
            b, _liqs = parse_logs(get_logs(frm, to))
        except Exception as e:  # noqa: BLE001
            # 提供元がそこより古いログを持っていない：不具合ではないので、しばらく休む。
            # 12-23 23:20：Sei の別の提供元は同じことを「state at height N is unavailable: failed to load state」と言う（成績表で errors 21／244 回、全部これ）
            if any(w in str(e).lower() for w in ("earliest available", "state at height", "failed to load state")):
                state["back_wait"] = time.time() + BACK_WAIT_SEC
            else:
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


def lender(state, debt, amount, cash):
    """借り先と借りる量。Morpho に足りる分があれば Morpho（手数料なし）、無ければプール自身（許されている通貨だけ）、どちらも無理なら Morpho にある分だけ。"""
    if amount <= cash:
        return SRCS[0], amount
    if state["reserves"].get(debt, {}).get("fl"):
        return SRCS[1], amount
    return SRCS[0], cash


def morpho_cash(debt, block="latest"):
    try:
        return word_int(call(debt, S_BALANCE + addr_word(MORPHO), block=block))
    except Exception:  # noqa: BLE001
        return 0


def simulate(state, user, pair, now, deadline, reverts, block="latest"):
    """本番と同じ取引を eth_call。→ 最良の {src, route, amount, profit, data}（全部リバートなら None）"""
    routes = routes_for(state, pair["coll"], pair["debt"], now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    override = dry_override()
    cash = morpho_cash(pair["debt"], block)
    exits = exits_for(state, pair["debt"], now)      # 利益の道。無ければ替えずに試算する（その機会の依頼は出さない）
    paid = CASH_OUT if exits and exits[0] else pair["debt"]
    odd = []                   # 担保が売れない（SwapShort）以外の理由で取り消された試し

    def attempt(route, num, den, ex=None):
        src, amount = lender(state, pair["debt"], pair["amount"] * num // den, cash)
        if amount <= 0:
            reverts.append(("sim_revert_route", "no_flash"))
            return None
        if time.time() > deadline:
            return None
        ex = (exits[0] if exits else []) if ex is None else ex
        data = liq_data(src, pair["coll"], pair["debt"], user, amount, route, 0, ex)
        try:
            profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override, block=block))[0]
        except Exception as e:  # noqa: BLE001
            reverts.append(classify_revert(e))
            if reverts[-1][1] not in ("SwapShort", "rpc"):
                odd.append((route, num, den))
            return None
        return {"src": src, "route": route, "amount": amount, "profit": profit, "data": data, "exit": ex, "paid": paid,
                "sendable": bool(exits)}

    # 先に同じ大きさで道を比べ、良い 2 本だけ大きさを変える（全部の組を試すと時間が足りない）
    got = [g for g in (attempt(rt, *PROBE) for rt in routes) if g]
    if not got:                # 値下がりの底ではプールが浅い → 小さい額でもう一度だけ比べる
        got = [g for g in (attempt(rt, *PROBE2) for rt in routes) if g]
    if not got and any("b629b0e4" in str(d) for _, d in reverts):      # 小さい借金は一部だけ返せない（残りが塵になる＝MustNotLeaveDust）→ 全部返す額で道を比べる
        got = [g for g in (attempt(rt, 1, 1) for rt in routes) if g]
    if not got and len(exits) > 1:      # 12-27：1 本目の利益の道だけが駄目なことがある（前はここで候補なしだった）→ 利益を替えなければ通る道・大きさを探し、それで次の利益の道を試す
        ok = next((o for o in odd[-len(routes):][:2] if attempt(*o, [])), None)
        good = [g for g in (attempt(*ok, ex) for ex in exits[1:]) if g] if ok else []
        if good:
            exits = [g["exit"] for g in good]
            got = good[:1] + [g for g in (attempt(rt, *ok[1:]) for rt in routes if rt is not ok[0]) if g]
    for rt in [g["route"] for g in sorted(got, key=lambda g: -g["profit"])[:TOP_ROUTES]] or routes[:1]:
        got += [g for g in (attempt(rt, *sz) for sz in SIZES if sz not in (PROBE, PROBE2)) if g]
    if not got:
        return None
    top = max(got, key=lambda g: g["profit"])
    for num, den in REFINE:
        g = attempt(top["route"], num * top["amount"], den * pair["amount"]) if num * top["amount"] <= den * pair["amount"] else None
        got += [g] if g else []
    top = max(got, key=lambda g: g["profit"])
    for ex in exits[1:]:       # ほかの利益の道も、決まった道・大きさで比べる（どれも USDC の量なのでそのまま比べられる）
        g = attempt(top["route"], top["amount"], pair["amount"], ex)
        got += [g] if g else []
    return max(got, key=lambda g: g["profit"])


def pair_list(state, positions, prices, base_usd):
    """借り手の（借入, 担保）の組を、取れる大きさ（小さい方のドル）の順に全部並べる。Sei には売り場の無い古い通貨（frxUSD・fastUSD・wstETH など）が多く、
    いちばん大きい組だけでは試せない（0x322a5418… の借り手は wstETH／frxUSD が最大だが、取られたのは SolvBTC／USDC）。"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), state["unit"], base_usd)  # noqa: E731
    out = []
    for d in positions:
        for c in positions:
            du, cu = val(d, "debt"), val(c, "coll")
            if min(du, cu) >= MIN_DEBT_USD:
                out.append({"coll": c["asset"], "debt": d["asset"], "amount": d["debt"], "debt_dec": d["dec"],
                            "debt_usd": round(du, 6), "coll_usd": round(cu, 6)})
    return sorted(out, key=lambda p: -min(p["debt_usd"], p["coll_usd"]))


def best_of(state, user, positions, prices, base_usd, now, deadline, reverts):
    """売り場のある組を大きい順に MAX_PAIRS まで試し、受け取る額（ドル）がいちばん大きいものを選ぶ。→ (pair, best)
    12-27：利益を換金できるお金に替えられる組（sendable）を先に選ぶ（前は、替えられない組が額で勝つと、送れる次点ごと捨てていた）。"""
    first, top, top_key, tried, late = None, None, None, 0, False
    for pair in pair_list(state, positions, prices, base_usd):
        first = first or pair
        late = time.time() > deadline
        if tried >= MAX_PAIRS or late:
            break
        if not routes_for(state, pair["coll"], pair["debt"], now):
            continue
        tried += 1
        b = simulate(state, user, pair, now, deadline, reverts)
        if b:
            v = (b.get("sendable", True), paid_usd(b["profit"], b, pair, prices, state["unit"], base_usd))
            if top is None or v > top_key:
                first, top, top_key = pair, b, v
    if not tried and first and not late:      # 12-27：時間切れで全部を見ていない時は「道が無い」と言わない（30 分休ませない）
        reverts.append(("sim_revert_route", "no_pool"))
    return first, top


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
            pair = next(iter(pair_list(state, positions, prices, base_usd)), None) or pick_pair(positions, prices, state["unit"], base_usd)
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
            no_pool = bool(reverts) and all(n == "no_pool" for _k, n in reverts) and bool(state.get("venues"))
            skip[user] = t0 + (SKIP_NOPOOL_SEC if no_pool else SKIP_FAIL_SEC)
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd = paid_usd(best["profit"], best, pair, prices, state["unit"], base_usd)      # 受け取る通貨（USDC）で数える
        if p_usd <= 0 < best["profit"]:      # 12-27：受け取る通貨の値段が読めない → 数えず依頼も出さず、次の回に見直す
            fail(res, "price_unreliable", "受け取る通貨の値段が取れない")
            c["result"] = "price_unreliable"
            cands.append(c)
            continue
        cost, net = net_usd(p_usd, gas, gas_price, native_usd)
        c.update({"result": "sim_ok", "src": best["src"], "hops": len(best["route"]), "paid": best["paid"], "exit_hops": len(best["exit"]), "profit_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        if not best["sendable"]:      # 利益を USDC に替える道が無い → 借入の通貨が手元に残る取引になるので、依頼を出さず数えもしない
            fail(res, "sim_revert_route")
            revert_detail["no_cash_exit"] = revert_detail.get("no_cash_exit", 0) + 1
            c["result"] = "no_cash_exit"
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        # 本番の依頼。送り先は送る係（live の固定のプログラム）がデプロイした契約に決まる。
        # minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方（それ未満なら契約が取り消す。12-18 P69）
        if ask_ok(state, eps, user, t0):
            res.setdefault("intents", []).append({
                "chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル",
                "data": "0x" + liq_data(best["src"], pair["coll"], pair["debt"], user, best["amount"], best["route"],
                                        min_profit_floor(best["profit"], p_usd, cost), best["exit"]).hex()})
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
                 "chunk": state.get("chunk", LOG_CHUNK), "back_wait": int(max(0, state.get("back_wait", 0) - time.time()))},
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
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100e5575f3560e01c8063819faf7b11610088578063d8fbc83311610063578063d8fbc833146101bd578063f04f2707146101d0578063fa461e331461013c578063fbfa77cf146101e3575f80fd5b8063819faf7b1461019857806386cbcd521461013c5780638da5cb5b146101ab575f80fd5b806331f57072116100c357806331f57072146101515780636118b15d1461013c578063785a20cf146101645780637a4e4ecf14610185575f80fd5b806316f0115b146100e95780631b11d0ff146101195780632c8958f61461013c575b5f80fd5b6001546100fc906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b61012c6101273660046119ce565b6101f6565b6040519015158152602001610110565b61014f61014a366004611a45565b6102fe565b005b61014f61015f366004611a94565b61037e565b610177610172366004611b2b565b61041b565b604051908152602001610110565b61014f610193366004611bf4565b6109b6565b6007546100fc906001600160a01b031681565b5f546100fc906001600160a01b031681565b6002546100fc906001600160a01b031681565b61014f6101de366004611d87565b6109fb565b6003546100fc906001600160a01b031681565b6001545f906001600160a01b0316331480159061021e57506007546001600160a01b03163314155b8061023257506001600160a01b0384163014155b806102405750600454600114155b1561025e57604051630d84beff60e31b815260040160405180910390fd5b5f6102a88761026d8882611e9d565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610b1692505050565b9050876001600160a01b0316816001600160a01b0316146102dc57604051630d84beff60e31b815260040160405180910390fd5b6102f088336102eb898b611e9d565b610d52565b506001979650505050505050565b6005546001600160a01b03163314158061032157506005546001600160a01b0316155b8061032f5750600454600114155b1561034d57604051630d84beff60e31b815260040160405180910390fd5b5f80851361035b578361035d565b845b600654909150610377906001600160a01b03163383610f25565b5050505050565b6002546001600160a01b03163314158061039b5750600454600114155b156103b957604051630d84beff60e31b815260040160405180910390fd5b5f6103fa848585858080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610b1692505050565b6002549091506104159082906001600160a01b031686610d52565b50505050565b5f80546001600160a01b03163314610446576040516330cd747160e01b815260040160405180910390fd5b6004541561046757604051633ef3337560e01b815260040160405180910390fd5b60038511156104895760405163c4c321d160e01b815260040160405180910390fd5b84156104dd576001600160a01b03891686866104a6600182611eb6565b8181106104b5576104b5611ec9565b90506060020160400160208101906104cd9190611edd565b6001600160a01b031614156104f4565b886001600160a01b03168a6001600160a01b031614155b156105125760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038b16906370a0823190602401602060405180830381865afa15801561055f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105839190611eff565b90505f8b8b8b8a8a60405160200161059f959493929190611f16565b60405160208183030381529060405290508c60ff165f03610649576002546001600160a01b03166105e357604051637bbdd1c960e01b815260040160405180910390fd5b60025460405163701195a160e11b81526001600160a01b039091169063e0232b4290610617908e908d908690600401611fff565b5f604051808303815f87803b15801561062e575f80fd5b505af1158015610640573d5f803e3d5ffd5b50505050610843565b8c60ff1660010361077b576003546001600160a01b031661067d57604051637bbdd1c960e01b815260040160405180910390fd5b6040805160018082528183019092525f916020808301908036833750506040805160018082528183019092529293505f929150602080830190803683370190505090508c825f815181106106d3576106d3611ec9565b60200260200101906001600160a01b031690816001600160a01b0316815250508a815f8151811061070657610706611ec9565b6020908102919091010152600354604051632e1c224f60e11b81526001600160a01b0390911690635c38449e9061074790309086908690899060040161202e565b5f604051808303815f87803b15801561075e575f80fd5b505af1158015610770573d5f803e3d5ffd5b505050505050610843565b8c60ff166002036107be576001546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c906106179030908f908e9087905f906004016120d3565b8c60ff1660030361082a576007546001600160a01b03166107f257604051637bbdd1c960e01b815260040160405180910390fd5b6007546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c906106179030908f908e9087905f906004016120d3565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038d16906370a0823190602401602060405180830381865afa158015610887573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108ab9190611eff565b90508281116108ba575f6108c4565b6108c48382611eb6565b935087156108d5576108d58d610fea565b85158015906108e357505f84115b15610904576108f28482611eb6565b90506109018c85838a8a611085565b93505b848410156109345760405163c7cdcdad60e01b815260048101859052602481018690526044015b60405180910390fd5b5f6004558015610955575f54610955908d906001600160a01b031683610f25565b604080516001600160a01b038f811682528e81166020830152918101869052908c16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a25050509a9950505050505050505050565b5f546001600160a01b031633146109e0576040516330cd747160e01b815260040160405180910390fd5b5f546109f79083906001600160a01b031683610f25565b5050565b6003546001600160a01b031633141580610a185750600454600114155b80610a2557508351600114155b15610a4357604051630d84beff60e31b815260040160405180910390fd5b5f825f81518110610a5657610a56611ec9565b6020026020010151845f81518110610a7057610a70611ec9565b6020026020010151610a829190611e9d565b90505f610aa9855f81518110610a9a57610a9a611ec9565b60200260200101518385610b16565b9050855f81518110610abd57610abd611ec9565b60200260200101516001600160a01b0316816001600160a01b031614610af657604051630d84beff60e31b815260040160405180910390fd5b600354610b0e9082906001600160a01b031684610f25565b505050505050565b5f805f606084806020019051810190610b2f919061211b565b6001549297509295509350909150610b529085906001600160a01b031689610d52565b60015460405162a718a960e01b81526001600160a01b03858116600483015286811660248301528481166044830152606482018a90525f60848301529091169062a718a99060a4015f604051808303815f87803b158015610bb1575f80fd5b505af1158015610bc3573d5f803e3d5ffd5b5050600154610bdf92508691506001600160a01b03165f610d52565b805115610cb2576040516370a0823160e01b815230600482015283905f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610c2c573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c509190611eff565b90505f5b8351811015610cae57610c81848281518110610c7257610c72611ec9565b602002602001015184846113d8565b9150838181518110610c9557610c95611ec9565b6020908102919091010151604001519250600101610c54565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610cf6573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d1a9190611eff565b905086811015610d475760405163ba0e3cc360e01b8152600481018290526024810188905260440161092b565b505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610dab9161222a565b5f604051808303815f865af19150503d805f8114610de4576040519150601f19603f3d011682016040523d82523d5f602084013e610de9565b606091505b5091509150811580610e175750805115801590610e17575080806020019051810190610e159190612245565b155b15610e3557604051631fa04fcd60e11b815260040160405180910390fd5b825f03610e43575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610e9a919061222a565b5f604051808303815f865af19150503d805f8114610ed3576040519150601f19603f3d011682016040523d82523d5f602084013e610ed8565b606091505b509092509050811580610f075750805115801590610f07575080806020019051810190610f059190612245565b155b1561037757604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610f80919061222a565b5f604051808303815f865af19150503d805f8114610fb9576040519150601f19603f3d011682016040523d82523d5f602084013e610fbe565b606091505b5091509150811580610f075750805115801590610f07575080806020019051810190610f059190612245565b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa15801561102e573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110529190611eff565b905080156109f757604051634f6f40a360e01b81526001600160a01b03831660048201526024810182905260440161092b565b5f60028211806110d957506001600160a01b03861683836110a7600182611eb6565b8181106110b6576110b6611ec9565b90506060020160400160208101906110ce9190611edd565b6001600160a01b0316145b156110f75760405163c4c321d160e01b815260040160405180910390fd5b5083855f805b848110156112b85784611111826001611e9d565b10156111ac5785858281811061112957611129611ec9565b90506060020160400160208101906111419190611edd565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015611185573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111a99190611eff565b91505b6111de8686838181106111c1576111c1611ec9565b9050606002018036038101906111d79190612264565b84866113d8565b93505f8111801561125457506040516370a0823160e01b815230600482015282906001600160a01b038516906370a0823190602401602060405180830381865afa15801561122e573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112529190611eff565b115b1561128457604051634f6f40a360e01b81526001600160a01b03841660048201526024810183905260440161092b565b85858281811061129657611296611ec9565b90506060020160400160208101906112ae9190611edd565b92506001016110fd565b506040516370a0823160e01b81523060048201525f906001600160a01b038a16906370a0823190602401602060405180830381865afa1580156112fd573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906113219190611eff565b905086811461135557604051634f6f40a360e01b81526001600160a01b038a1660048201526024810182905260440161092b565b5f546040516370a0823160e01b81523060048201526113cc9185916001600160a01b03918216918316906370a0823190602401602060405180830381865afa1580156113a3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906113c79190611eff565b610f25565b50505095945050505050565b5f8115806113fb5750826001600160a01b031684604001516001600160a01b0316145b156114195760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015611461573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906114859190611eff565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f036115c1578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb083083878161150c5773fffd8963efd1fc6a506488495d951d5263988d25611513565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af115801561157a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061159e91906122b6565b5050600580546001600160a01b03199081169091556006805490911690556118f2565b856020015160ff16600303611751575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015611611573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061163591906122f3565b50915091505f808461165a57826001600160701b0316846001600160701b031661166f565b836001600160701b0316836001600160701b03165b90925090505f611681896103e561233f565b905080611690846103e861233f565b61169a9190611e9d565b6116a4838361233f565b6116ae9190612356565b97506116be8a8c5f01518b610f25565b5f80876116cc57895f6116cf565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b15801561172f575f80fd5b505af1158015611741573d5f803e3d5ffd5b50505050505050505050506118f2565b856020015160ff166004036118d9575f865f01516001600160a01b031663fbfa77cf6040518163ffffffff1660e01b8152600401602060405180830381865afa1580156117a0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906117c49190612375565b90506117d1868287610f25565b8651604051631f2c13e160e31b81526001600160a01b03888116600483015291821660248201529082169063f9609f08906044016020604051808303815f875af1158015611821573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906118459190611eff565b508651604080516001600160a01b038981166020830152309282019290925260026060820152911690637132bb7f90608001604051602081830303815290604052305f6040518463ffffffff1660e01b81526004016118a693929190612390565b5f604051808303815f87803b1580156118bd575f80fd5b505af11580156118cf573d5f803e3d5ffd5b50505050506118f2565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa15801561193a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061195e9190611eff565b6119689190611eb6565b9695505050505050565b6001600160a01b0381168114611986575f80fd5b50565b5f8083601f840112611999575f80fd5b50813567ffffffffffffffff8111156119b0575f80fd5b6020830191508360208285010111156119c7575f80fd5b9250929050565b5f805f805f8060a087890312156119e3575f80fd5b86356119ee81611972565b955060208701359450604087013593506060870135611a0c81611972565b9250608087013567ffffffffffffffff811115611a27575f80fd5b611a3389828a01611989565b979a9699509497509295939492505050565b5f805f8060608587031215611a58575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611a7c575f80fd5b611a8887828801611989565b95989497509550505050565b5f805f60408486031215611aa6575f80fd5b83359250602084013567ffffffffffffffff811115611ac3575f80fd5b611acf86828701611989565b9497909650939450505050565b60ff81168114611986575f80fd5b5f8083601f840112611afa575f80fd5b50813567ffffffffffffffff811115611b11575f80fd5b6020830191508360206060830285010111156119c7575f80fd5b5f805f805f805f805f806101008b8d031215611b45575f80fd5b8a35611b5081611adc565b995060208b0135611b6081611972565b985060408b0135611b7081611972565b975060608b0135611b8081611972565b965060808b0135955060a08b013567ffffffffffffffff80821115611ba3575f80fd5b611baf8e838f01611aea565b909750955060c08d0135915080821115611bc7575f80fd5b50611bd48d828e01611aea565b9150809450508092505060e08b013590509295989b9194979a5092959850565b5f8060408385031215611c05575f80fd5b8235611c1081611972565b946020939093013593505050565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff81118282101715611c5557611c55611c1e565b60405290565b604051601f8201601f1916810167ffffffffffffffff81118282101715611c8457611c84611c1e565b604052919050565b5f67ffffffffffffffff821115611ca557611ca5611c1e565b5060051b60200190565b5f82601f830112611cbe575f80fd5b81356020611cd3611cce83611c8c565b611c5b565b8083825260208201915060208460051b870101935086841115611cf4575f80fd5b602086015b84811015611d105780358352918301918301611cf9565b509695505050505050565b5f82601f830112611d2a575f80fd5b813567ffffffffffffffff811115611d4457611d44611c1e565b611d57601f8201601f1916602001611c5b565b818152846020838601011115611d6b575f80fd5b816020850160208301375f918101602001919091529392505050565b5f805f8060808587031215611d9a575f80fd5b843567ffffffffffffffff80821115611db1575f80fd5b818701915087601f830112611dc4575f80fd5b81356020611dd4611cce83611c8c565b82815260059290921b8401810191818101908b841115611df2575f80fd5b948201945b83861015611e19578535611e0a81611972565b82529482019490820190611df7565b98505088013592505080821115611e2e575f80fd5b611e3a88838901611caf565b94506040870135915080821115611e4f575f80fd5b611e5b88838901611caf565b93506060870135915080821115611e70575f80fd5b50611e7d87828801611d1b565b91505092959194509250565b634e487b7160e01b5f52601160045260245ffd5b80820180821115611eb057611eb0611e89565b92915050565b81810381811115611eb057611eb0611e89565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611eed575f80fd5b8135611ef881611972565b9392505050565b5f60208284031215611f0f575f80fd5b5051919050565b5f6080820160018060a01b03808916845260208189166020860152604082891660408701526060608060608801528488865260a0880190508995505f5b89811015611fa1578635611f6681611972565b8616825286850135611f7781611adc565b60ff168286015286840135611f8b81611972565b8616828501529582019590820190600101611f53565b509c9b505050505050505050505050565b5f5b83811015611fcc578181015183820152602001611fb4565b50505f910152565b5f8151808452611feb816020860160208601611fb2565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f6120256060830184611fd4565b95945050505050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b8181101561207b57855185168352948301949183019160010161205d565b505085810360408701528751808252908201935091508087015f5b838110156120b257815185529382019390820190600101612096565b5050505082810360608401526120c88185611fd4565b979650505050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f9061210590830185611fd4565b905061ffff831660808301529695505050505050565b5f805f806080858703121561212e575f80fd5b845161213981611972565b8094505060208086015161214c81611972565b8094505060408087015161215f81611972565b8094505060608088015167ffffffffffffffff81111561217d575f80fd5b8801601f81018a1361218d575f80fd5b805161219b611cce82611c8c565b81815260609091028201850190858101908c8311156121b8575f80fd5b928601925b828410156122195784848e0312156121d3575f80fd5b6121db611c32565b84516121e681611972565b8152848801516121f581611adc565b818901528487015161220681611972565b81880152825292840192908601906121bd565b999c989b5096995050505050505050565b5f825161223b818460208701611fb2565b9190910192915050565b5f60208284031215612255575f80fd5b81518015158114611ef8575f80fd5b5f60608284031215612274575f80fd5b61227c611c32565b823561228781611972565b8152602083013561229781611adc565b602082015260408301356122aa81611972565b60408201529392505050565b5f80604083850312156122c7575f80fd5b505080516020909101519092909150565b80516001600160701b03811681146122ee575f80fd5b919050565b5f805f60608486031215612305575f80fd5b61230e846122d8565b925061231c602085016122d8565b9150604084015163ffffffff81168114612334575f80fd5b809150509250925092565b8082028115828204841417611eb057611eb0611e89565b5f8261237057634e487b7160e01b5f52601260045260245ffd5b500490565b5f60208284031215612385575f80fd5b8151611ef881611972565b608081525f6123a26080830186611fd4565b6001600160a01b03948516602084810191909152939094166040830152508083036060909101525f82520191905056fea2646970667358221220b1135b2231411b615d3614478ec0be1a4d25f226574147bf4dda136d9eaa54fe64736f6c63430008180033"

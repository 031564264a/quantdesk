"""fb_liq_aave2_avax：Avalanche の Aave v2（LendingPool 0x4F01AeD1…5A2C）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：Fable（2026-12-17 22:30 JST、定期の bot 作り）。実資金なし・送信なし・鍵なし。
まねた相手（wiki status/markets.json の aave2_avalanche。12-17 の 24 時間で清算 3 件・清算者 3 人・プラスの合計 0.47 ドル・3 件とも同じブロック。
数字はサーバーの u_liq_missed が受領書から出したもので、私はこの作業場からチェーンを読めていない）：
  1. 契約 0x988a2540c30b9ab860ee397e13ccb1976b2eb91e（送信者 0xd7cb2017e93b2fe6ce1f074c5e43b7e50c02d656、関数 0x15ca35dd）。フラッシュ無し。
     liquidationCall（担保 0xa7d7079b…c664・借入 0xd586e7f8…8d70 を 9.384982 枚、借り手 0x82f94740…11d2）→ v2 型のペア 0x63abe32d…16e6 で
     担保 9.857284 を借入の資産 9.828495 に換金。残り 0.435066 が利益。純益 +0.3983 ドル。
     証拠の取引 0xf3f690173392a18f55461f759e681519df218a98fa2140f1fdb7a469d73a162a（ブロック 103284343）。
  2. 契約 0xfa0072d7776c7d960df2f33d8eb1628aca6a2525（送信者 0x53a3c0a75428e54d09bc6d33c1f79ef7a969a26a、関数 0x00000000）。
     集中流動性のプール 0x6e3b5664…868e から借りる → 同じ組の清算（返済 2.003089 枚、借り手 0x5b3ec562…1f93）。残り 0.102532。純益 +0.0551 ドル。
     証拠の取引 0x670c818732f5578fd01ba20350cbf43a40e9e5fb74438f9d67ecee1faca2d037（ブロック 103351932）。notes/earners/avalanche-0xfa0072d7.md。
  3. 契約 0x8368a3f615c1744c43d1c3764938e6046ef35ce9（送信者 0x1d917a87f111ede27b846815ea68ec88588b600c、関数 0x7447ffa5）。
     Aave v3（Avalanche、0x794a6135…14ad）のフラッシュローン → 担保も借入も 0xd586e7f8…8d70 の清算（返済 2.747709 枚、借り手 0x6fd39763…7ad7）→
     換金なしで返す。残り 0.136012（返済の約 5%）。純益 +0.0153 ドル。
     証拠の取引 0xf86a723842c2c744efe6b833de39d6db00e48dab6f42f315556180279c71f96a（ブロック 103287638）。
     notes/earners/2026-12-17-multichain-sender-0x1d917a87.md（「avalanche の Aave v2 は無い」）。
重複なし：Avalanche の Aave v2 を試算する単位は無い（本番 liq_flash_l2 の targets と liq_paper_aave の avalanche は Aave v3 本家 0x794a61…、
  fb_liq_aave2_polygon・fb_liq_aave2_eth は別のチェーン、u_liq_missed は取られた清算を数えるだけ）。
やること（1 回 = 30 秒ごと。相手は同じブロックで取るので、遅い分は lost_race として数字に出す）：
  1. プールの getReservesList()・オラクル・各資産の aToken／借入トークンを読む（読めなければ market_config_bad で止まる）。
     オラクルに BASE_CURRENCY_UNIT() が無いときは、ステーブルの価格の桁から目盛り（8 桁のドル建てか 18 桁のネイティブ建てか）を見分ける。
  2. Avalanche で相手たちが換金に使ったプール（集中流動性 6 つ・v2 型のペア 2 つ）の factory()・token0()・token1()・fee() を読み、
     同じ取引所（工場）と同じプールをルート探しに使う（取引所のアドレスを私は確かめられないので、証拠のプールからオンチェーンで引く）。
  3. Borrow・Repay・LiquidationCall のログで借り手を集める（新しい側へ進む＋古い側へ少しずつさかのぼる。相手が清算した借り手は最初から入れておく）。
  4. getUserAccountData で healthFactor < 1 の借り手を見つけ、借入が最大の資産・担保が最大の資産を選ぶ。
  5. AaveForkLiquidator（この単位の live の Contract.sol、未デプロイ）の実行後バイトコードを state override で仮のアドレスに置き、liquidate(...) を eth_call する。
     ＝ 借りる（Balancer → 相手 3 と同じ Aave v3 の Pool の順）→ liquidationCall → （資産が違えば）プール直で換金 → 返す。
     契約は fb_liq_aavefork_arb のものに「別の Aave v3 の Pool から借りる口（src 3）」を足した版（v2 のプールには flashLoanSimple が無く、
     相手 2・3 が Balancer を使っていない＝ Balancer にこの借入の資産が無い見込みなので、相手 3 と同じ貸し手を使えるようにした）。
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

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aave2_avax"
CHAIN = "avalanche"
RELAY = "http://127.0.0.1:8545/paper/avalanche"

# ---------- 市場ごとの設定（このクラウドの作業場からはチェーンを読めないので、起動のたびにオンチェーンで確かめる） ----------
POOL = "0x4F01AeD16D97E3aB5ab2B501154DC9bb0F1A5A2C"       # Aave v2（Avalanche）の LendingPool（markets.json の addr）
EARNER = "0x988a2540c30b9ab860ee397e13ccb1976b2eb91e"     # 相手 1（自己資金・v2 型のペアで換金）
EARNER_SENDER = "0xd7cb2017e93b2fe6ce1f074c5e43b7e50c02d656"
EARNER2 = "0xfa0072d7776c7d960df2f33d8eb1628aca6a2525"    # 相手 2（集中流動性のプールから借りる）
EARNER3 = "0x8368a3f615c1744c43d1c3764938e6046ef35ce9"    # 相手 3（Aave v3 のフラッシュ・換金なし）
EARNERS = (EARNER, EARNER2, EARNER3)
EVIDENCE_TX = "0xf3f690173392a18f55461f759e681519df218a98fa2140f1fdb7a469d73a162a"
EVIDENCE_ASSETS = ("0xa7d7079b0fead91f3e65f86e8915cb59c1a4c664", "0xd586e7f844cea2f87f50152665bcbc2c279d8d70")   # 相手の例の担保・借入
SEED_USERS = ("0x82f947402fa193924af1ce7cea14fc01610511d2", "0x5b3ec5628a02d96854dc9c3c69644bc502d41f93",
              "0x6fd397633ec8d9c07422f0c70c5494fbe86e7ad7")           # 相手が清算した借り手
AAVE = "0x794a61358D6845594F94dc1DB02A252b5b4814aD"       # Aave v3（Avalanche）の Pool。相手 3 の証拠の取引の貸し手（markets.json の aave_avalanche の addr）。flashLoanSimple（src 3）
SRCS = (1, 3)                                             # 試す順（1 = Balancer・手数料なし、3 = Aave v3 の Pool・手数料あり。v2 のプール自身に flashLoanSimple は無い）
WNATIVE = "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7"    # WAVAX（markets.json の native）
USDC = "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e"       # 稼ぎ手ノート（2026-12-17-avalanche-0x2c08916e.md）の表記で USDC
USDC_E = "0xa7d7079b0fead91f3e65f86e8915cb59c1a4c664"     # Aave v2（Avalanche）の例の担保。USDC と 1 対 1 に近い比で換金されている（名前は未確認）
DAI_E = "0xd586e7f844cea2f87f50152665bcbc2c279d8d70"      # Aave v2（Avalanche）の例の借入。18 桁・ドルに近い通貨（名前は未確認）
# 相手たちが Avalanche の清算の換金に使ったプール（wiki status/markets.json の aave_avalanche・comp2_avalanche_0xbeb5d4・aave2_avalanche の証拠）。
# 取引所（工場）のアドレスは書かず、ここから factory()・token0()・token1()・fee() をオンチェーンで読む。
EVIDENCE_POOLS = ("0xff0855a9027f5f5c2bbacc4aac477afbeeefbea9", "0x2e587b9e7aa638d7eb7db5fe7447513bc4d0d28b",
                  "0xeb7e0191f4054868d97f33ca7a4176b226ccbd2f", "0xf01449c0ba930b6e2caca3def3ccbd7a3e589534",
                  "0x01c7c6066ec10b1cd4821e13b9fb063680ffa083",
                  "0x6e3b566454bcf07ccbcf6bc0b6a77f172142868e")     # 集中流動性（種類 0）
EVIDENCE_V2_POOLS = ("0x63abe32d0ee76c05a11838722a63e012008416e6", "0xed8cbd9f0ce3c6986b22002f03c6475ceb7a6256")   # v2 型のペア（種類 3）
ALL_EVIDENCE_POOLS = EVIDENCE_POOLS + EVIDENCE_V2_POOLS
ZERO = "0x" + "0" * 40
MORPHO = ZERO                                             # Avalanche に Morpho Blue があるかは確かめられない（置かない。src 0 は使わない）
VAULT = "0xBA12222222228d8Ba445958a75a0704d566BF2C8"      # Balancer v2 の Vault（src 1）。Avalanche の証拠の取引の貸し手に同じアドレスが出ている
STABLES = (USDC, USDC_E)                                  # 基準通貨の見分け用
MIDS = (WNATIVE, USDC, USDC_E)                            # 2 段のルートの中継に使う通貨
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ()                                         # 起動時に相手のプールの factory() から引く（state["venues"]）
V3_FEES = (100, 500, 2500, 3000, 10000)                   # これに相手のプールの fee() を足す
V2_FACTORIES = ()
MAX_FACTORIES = 4
NATIVE_USD_FALLBACK = 0.0    # オラクルにネイティブの価格が無いときの値（0 = 価格なしとして数えない）
NATIVE_MIN_USD = 0.2         # ネイティブ（AVAX）の価格がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.0             # Avalanche（C チェーン）は L1 に載せる分が無い
LOG_CHUNK = 2000             # 1 回の eth_getLogs の幅（断られたら半分にする）
# さかのぼる上限。12-23：8,000,000 → 99,000,000（Aave v2 の Avalanche の始まり、2021-10 ごろまで）。市場の借金 約 124.8 万ドルに対し、
# 前は約 3 か月分のログに出た 579 人しか知らず、昔に借りたままの人が見えなかった
BACK_MAX = 99_000_000

DRY_ADDR = "0x00000000000000000000000000000000000fb2ad"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 125
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 3            # 60 秒で約 75 ブロック進む（1 ブロック 0.8 秒）。1 回に最大 6,000 ブロックまで追いつく
BACK_CHUNKS = 10          # 古い側：重い回（20 秒に 1 回）に最大 20,000 ブロック。HEAVY_BUDGET_SEC で切る
FWD_START = 2000
MAX_BORROWERS = 12000     # 12-23：毎回読むのは割れそうな人だけにしたので広げた（fb_liq_aavefork_bsc_cb06 と同じ形）
PRUNE_OVER = 6000         # 一覧がこれを超えたら、借入の無い人を外す
SEEDS = {u.lower() for u in SEED_USERS}
HEAVY_SEC = 20            # さかのぼりと、順ぐりの読み直しは 20 秒に 1 回
HEAVY_BUDGET_SEC = 5      # さかのぼりに使う時間の上限（1 回）
# 前もって集めた借り手（12-23 監査：ブロック 4600000〜103871269 の Borrow のログを抜けなく読み、いま 5 ドル以上借りている 590 人。
# 市場の借金 約 1,250,311 ドルの 100.0%。頭の 0x は省く）。この範囲は読み終わっているので、さかのぼりは要らない
SEED_FROM, SEED_TO = 4600000, 103871269
SEED_HEX = """
fa36b06e5198f07fc1f57b8424273c41390628e4 f84c801ee2d802c5deef39c10b4fd6fc8ea7fc84 bca62dad863d73d99fdb3aa1256207fdc792b1b2 ffce15a71779a72b5f0512401e426d68fba37905
b58163d9148effedf4ef8517ad1d3251b1ddd837 c7ba73d86568e08a8c4f99cceefea7f9cd760732 b51a26d628892a98ad8f0033b3565863937b74bb ad0bced4330bf3632d3bdc6bba4b9d9d8b238236
b36838146153ab1cf6b99152ff442ad8e1513996 7ed018f10294eba79a47f8c65c0f6380299f40b4 38f081875a04c582880aebb3e1dddbaf55a9f35c 2fb7ca9ea70eee52650ee8dc0ff33a574d1710a0
7d53f0b0c519e21ed93dfe0e0d96e36bc35a0d0b 8442983d8d782927849252b0ec5b39c86186f6e8 44b7dfabe701be9e443af522dec6af3fd6b30a16 971a4e930b9d6423f298f82ad2e9fbe4229d888f
5e8933c7251b62d3caf9a47529301f60b76690dc cf6866f5f9614ba0ec0185707ab65da65a8d8ee4 477336e94655a1fd0b0aa3945f26236f7555fa28 ba6112d6b95e415c84c85f67eb694bcd269012ed
d8f96a1bdbc91f17586fa5f4983e4ee463c07f86 70281a6ab2548413dd936a61cf4d3d957bf73681 de421ff9a7c84419ad77317660c0e7d4655fd6ed 7d70a180bfe5576f6c914ec095f3f6ef7f8e2b8d
406577a17ba5035c62c2386d61181af393cecdc9 72d34f1418333de28d1708a2af4373c69c05dce5 857b1d5ca559201bdb13c0969ac83756360f6836 141ffdb615824343953fb01f03b2355e3a0ceb16
9de3327c7183c813f6df4fd51b09313f180e8d70 6cbfef57871ce6b544bb8ab9effff216606cfcc2 f46839e69021ac0f0bdf845078ef8c0847ed2450 2298f8ab929e11aec6b61ae28f0a99453780cef9
9969f170bf49ec2882e2f11e1b5c038bb60a048e c9a2b5b4be2bbee28f8a4bcfd5fc2ef5faedad0c 61ad1dc18522ee3d951129a9ee12790ba9e52058 db815d4071c3d8b2ebec6c003f30bfbfa6a5d8b8
57457481e05fdb110e11f3ecc209b41fdbe46208 3a71a75e89010ed934b928618d314b721f9d247e 2f182ee28bf649d0a23a30ffceb99b0501ad541a b885d91e3f8810d1e7cdd4ac453497aaeb8a401d
f248267408c8b84b7349fa3a0c316643061a8a97 7e6817650b344b385e1965a8642c582182c54ac6 426486660a8d2b6869feb02e6129aacd971f115f 685c9d78f8dd97c48fb612501eced35d6810be2c
f4011f6f6510a777a918b992a678a21329f521de b5c6f2368f1f2ce8a1bd6760e2382766fc8f0378 2cf196c45a13ba1510a819c7b879d12b2c9473f7 0135249c1897454959da69ac1481df6c1d4023a8
33938097b1d655761eab28ed7dc8bc8a657267b9 188bc9b1feaa6a0c9f9548cbc2995f8890445c1d b59e7d892cf6958266370f23b8a2bd781aa292d3 d36deaee2ef17e22e47417d126fac10843518715
905432e5780b8f6c7d047f2740fbb7bb1a0b1d40 8311b8552750457e63c8ac77251902cdb0abb82d d427da2fba8bf65619f9f444704d7074c946707a 4c064bbfe648ba041b2cafc603876b5c151a02be
e60041a6e038c14103aa58a424e9f9773f80fa44 193d043b4e8d4a9ec142f53efc40aa84f6744dbc 2f70f50cd26bb0b5fa10708521985ec54f21b80d aea6d272c021670c0cb2142d6748d24ef83f246a
6556e68adf4e718f5a080364d101a13089f5881d eb3879bc7ea5b950f5feab1dc5efd2fa86917e21 95cce383e075201d23805c29baabcf08531f8bfa 26e13100fd0c4b8bf42fd19336bfe70a0c8e0fa0
8060b747f3bceb8603bddbba44fab6912e3f7c1e 740586099cf311f2c8263b146c49186d9b90636d f7a14a7651c4743b5465cd5e0d6466d900d55705 17a3ae855bd56e09297e93a2a341245edaffdf82
14d2e18114a428cc3e66a0331fdcf8d8c876a556 86033d79078734c69e2a07553cac4d357e11767f d69bb50502ed4638541400a4397fcb52f83f98ae 764209ed4559e7d321bba1cc8356b22b1e958429
37e98ff7e0d926fc971cc7473b714d82fce293c4 d4f31d1ea9a9cf0a2c6f00ad948508d23e2e5535 35244c828f1a3dc319c5fa968c8d98f2b6ce9eee a0927d1e3637ff6e267d3ba237490762986c06ea
9d68065bdc07a19e2a07552e5735672337f7143b d16983880217bebfbe4d656cb344a975f1ba4466 ccf12e2bb7288140b3ff09a5985b4a07a61a7ab3 c79dab206eff37f5a5227dfd83bf64ba4c53b3df
29fa3eedcc03d2122e371682af878f85d0f9bc47 9bc3744bec59898bf6bf5f64f3ec71c80c3567f0 4d828d6f643308cbf16ba7a67a676a2c2938acb2 c1c3e4723e4ab91f2407216b66347911d79b8315
0b1d07c8efff4ea152749bad5f58e8a32540745a 85adb2a3f2814fd61b7d796d9ebcfa6495ca76d4 33cabcff022071cbcc7c06c12df721b6c225087c 7b6f85a14277f4d8d9275eb4ea54c21376ee2c30
748e83342eb1953f64d99b4d89e668fd7f914946 85e9f6502bd6c20cf603d59e340003972993f09c adbf2e35994b4536a2b424069517534438c70d7d 1cd2af88568833332bd829284a7fe34fd4eed87b
13e2f9087fec21df84954f398d1fe9d64fe38c63 ab4c04c7a5ca20445e416cea568fc1375f811aba 0f533386ae08a94316accf810cf5a7248d20d28b 06c15a425f90c7cdc8f697d9ff5f1117207b96b1
88ccaabe3abcc1957178faa40425119c53cbce26 a8a7cb18e1c7ebcf4acfa3f1821a1ef455c56758 c49e5949340c5cd95d883b375130f985503e102e dfe879df0aaec5b16f9feb277c33d34b9eafb72a
c2875875eeb82e58dac06bf702e1cbbd1d42fd59 6c1755a70b08ea923a4bf2ad0ba336c435eea444 81e59dac28328b6cfffa6286822e1675162cc5ae 1b0c7d8b4e0712fae4c66254654cf34c73de9bf4
f4589fa9a2251af914c6212fdfa3ffe1f5ded291 bc2af8e8f339949d774811263cf8537438c80bd6 089fed2db10b7c5b6a49b66636b5f0e15a99a80d dbe1c94c31066141649968630cedd24a615b2185
3948b72300e630f6bbaf2da9dc22e6d212b1fb8a ecdb2863d9fdba08dea8f1d227b0be163c6f8743 8a76a3b9caa19ebad290fa0213f5327c79eae5f1 86e15baba2ca5ac3d375fb4b299d3a1950547bad
3a3b0e7a69e88b4e4ee1d020339b00ff670813aa 851f3d93837a1a38a6c28bf357a747384f8a4b8f c00c267229d83164956a5aabb22b6c7692871164 4e5a0f10a3e8ec4bc9390f57f69eddfb9e42ef9a
e4d0c80ef77545d67667c9d6344042fdaaf2602c 11141bcba051e93f31c6e686f3eb91fc0e5c978a fa1726b4684416e6a2e3be0fc8aac151494f9833 4d349e3dd2fc1a62c3adca2fb409d1df48e6907c
b2e86185801cb10c72ef6f06c086307c98066257 2abca92602d912a6884b8066e3db14256d023441 c8dc4f65ae06293a55b1b1a54c94073bc3093621 875bfba4cc1a1c7c4c1b9c67385f125e420a3a56
14336b9ab0247e716803091ef7df783469913141 49746e1cd2d940c3c4e408b5f0501a8fc98f1f4c f428486e2a7468e2394fcf3fe6bcffcd4dc70ec5 8a850e972d9df48121a74dd36161c0fe4fa84062
60128f8e4a5ef914559f9b1c16c46b3f9087f3ab cf025a442b0cb4a5a52d3095762cd7b760c027a4 2e1e286cadd0181c312c5ec34841774778a02d48 3007e71ebf51cfe76600e6103baf28258db859b6
8d7dcb1f7c7244086f277aa1434bc7b8d629f222 d138da4ed1e7883683e5fe23ea9573d0b774b849 ab00ab719fdbec6150eef7b79841b3886a7a3ebc 4ea201c0d60da53412ab2754b56c1f4040441d5b
6e6f310b86fb3fc6febaaaebcf3926435d4ad979 98fc524b171c2c45b4ae9218d5897eb241a7e1a0 e5b5fe09942100315e1c93c5994bd3d7d6942cdb 13b2ece130a5a563bb4c82b84bfda9c496548725
5579d0eae1a56c9dbec7e2bf6bf2b8d546304377 8fdb0a5245b64c0c2d1bfe0d92ef3133d979b729 680aa884e1ecbe39b4f10e9e448d7d7fcd117168 bf84eb08537cb58de580f88055000c0b93fb858d
58d21bfb27015c9d38d404b5aa33caba38bd046e a25edf38ac109fb4ca198ec318eaec63fae4b30c f01cb9b22a1318daa3b5a0fccde23bb9706debf0 2cbf861d2a2f7c2486f94748190e28de6a1f19c6
edd648d786e19b6f5f1a4bdde6bec8cdb85498d0 1cfbe4043637496746fc3ce1d1689febc2e2fc5c 9c3ff64365a9fd5d164549a61f35b75b29f4de73 1e235723a24dd7e1c522b3efa13d0ff08db8b200
e74f786c7272422e9a4d6cad8e1de6c1e8bfe78e 8c1f33f783678499509f42586e6d16c6315009ae 675e81cc0668d8e89f0842ed9bbd0c329ec11670 a14df03c58c94199994275567fb0e92950a40149
778245c6477c127b3da822f1a57b0a083f5b9ec5 20f5f0b161e26b30c7133256a51a011fca26eb68 0f923f3a41023ad7ad0b660799b7d883f95883e3 12bf65191d4d8ff0cd94a87cf18bd30e964a3adc
74784a2feee9687a629fa5bccf4ab50a8347afb1 16deee3edbe8b53d0e5835b21c967e1061e24de8 e6c3b8d77af1e9687893a44e553fb2318a15dfb4 a05cb371f894ba24697cfe672f8262c3a206313f
b619279606fd1928f1075cf03f63e63697a697fa 9a26bee317318867814dc6e301001afda33f6c5b 5b90902da66ba9f90f16c899b155d9b88e8a324e f863eceb9119d5f975255cdcc2a5a1a730fbbbcd
776dd6aab2f0ca98d3d69e4396c6165de2659e80 8b1293a0651000196a5917e7440dd80bc34cf800 5ace43e41f0dac9fc32630a709e3c42d1247a031 9924b48860fab5d23efa93843d9eb04c9dc0e6f8
3aa8a595899ba00c3880956f6086a2eefe7d503c 3e6f49afb20d48cae789eac1dc8c52d68779e33b fe948d7bdae791ca7ab1d8010a3c4de65adbe413 ebaa5967a076d0b05b10f3f0d770db4f8a85a415
798ca42a0b78b62755e15d5ecefb0b844f80312a 364bfb413dbb9344a6bd157b741cf43d59b8b2c1 b0289811b020b75ff6f589c0fc5d8748735d1aa7 8414eedcb256a43445a052f49c228fc66e2c66be
2ac2cc428c85b700704ca120d20ef4b08106647d 00e25bcf4e87ab8af52fb4732df304de72b28db1 8bfcc42b67b87a67277809f48d423530cae19e57 4f2769e87c7d96ed9ca72084845ee05e7de5dda2
ab9177de5c9c643470017f5ee857d27b9d3ef3a1 25c1cc1534c7f781dc9b39d3f10752f61f67ce6c 27e10e6b7520858fe6a59d8dd1d36bfae8857148 7672d5c289e04048e5ea88c04c40ece7d0f0f31f
3478e8982228ae1b87d7e32619d0e5a91e123daf 0f7ddbf561694ea0424dbfc44f69cfae0748c966 b5a71c6d8c8ef69410d00006e497941c86b62f99 f6a1ae26aef4987e482fbdee824b25b43266c6e0
06a899d485c4cfd3fd2aff4b92303d48afc3d22f 79b1a6ee1e5949cbf5af9d0263c60f00f9e3e933 50360c2f8beeb5efbe608d47abd1d69caac57831 3129f2251e516f3399e9389eea06450c7de7b3e1
ad06f09cb460997a78634c3f4e06bfae3e178e13 bd6ae9dbe5c82ff7ba640cafbfd09d92e464402e 9326fbf40cd82f9be789f889bd38e003d1910592 56b90548134f64673002111d92a129e5a476efb4
ec950e42b3fec2528802bdc447be4041f113d50a e0723ad978325d545403b29750235b93779e47dd 7605bc14192375ecd2e7ffbe8fe10a52663ea892 1a1849a3456c18806848a12974154d3bc0dfb47c
c9b65ace1b9c62788fa047f353a4c008518ada13 021e7ac2f83144fa5fa603afb14daaf1f6ec75cf 2bb8ab3c2a9837de97a83c228a07e16928b4f07f d6ce1f837d3f0c04a669404b768c2674d0688bb2
75944e9186f9c76c878a7ad34fe2f317b8569f24 b9040fec33bdb4d7ce636d357b47a8299dc0c29e c35e7a1ade20a5d52c41df3c19fea3faefdca642 923018efc6172c0da5a2e2e8d05d724190d410f1
1c875b79e298dceba13fcb7c936f2b22dbe1ac07 c680828fa32e852b95f239554b68a0a551ab8742 e124138854e2c0c47d52f26c71ac075e1fea16c0 491a0fc848cbe87fc145a112cad4598bf23b6731
08e24ee5201c1a67f797e9934c8a9d888b349cab 89d08bdca4f9eb2472d4472230ecf1bd59ac95a1 fb2f971120843ccce44e5806dbb947a9506bccef 90b2426056a70749150a35c838a93d1ccab917be
f37a719542898dd96bc088fe56d76d0ac0815152 fb5ba494c40830e24888417575c4d58a8b334aee c0851d92abffec962a8ef912e883b474208acd37 f7009385012e3944edecf07fede46b72194f3bd9
49feca599fac4097f381ab580059963008eb229c f69beb8392e2e185237cbe39c918183b0038ac0f a41a802c1275a6a3308326e4deefce6546d6e8ed 5d1434e2e05ff07fd666917d0bd107cbcb8df7df
cc7a8d870ea1700c9404393f12c5558d4c84f52d 2c1da7303ab715a360784bcc49b01ac7c24a0593 0500b4c548eb6575965a9c282b010571dcfebece fb5acffc703e0c04274f986c986322929d787c31
edbbabfa99be046d1de39687c88aa4c7880196e3 dddd24c66171b155dcab6fe419fde1c042f460ce 43a3a190c07bed0beafb806f59d4eb3515c98861 8f6713b364818d7c8481fb9af387d53b9e9f596b
8ea200d572a04ff49749bc93992d056df25b3e6a 7c0a74b9c6e0a7aad0b8917c974ee297e88a9d72 9bf038220d831d468484bfc9b16680f2e584c23f c8883a30193ec539e2f057d4c5d2f5877a9ee956
f5ef8ff03a88e814cefb8d6a34fe13e578eeac5c 9a48803d32c645cca851906f32b5cd75d162ec35 c88844990f110a093800afa90185deb5f0ce1270 8cc42e7386b55c3e3336cba37231d7eea3bbfd1b
c15c4e626f05112d1af9f7c505554d9f8ca8b2a9 f36bd843da4fbe26c3cc73073da7b7308e063d44 654f33062233198eacebbf1a5355aca1afd30a45 eec289e74eeca2343969a6f9b1c7716b8f375da9
2ffbffdafb968aa1242aca455c163fe31674b388 761a2dfffa70a52cd029b01116b5897ff391cd9a 2eae0751b3caa38f49d3884d7139e6bbd706721f ed3ba12994ae6c90c38b17cc7e1850424ae3215c
e4509f2ce63ded82e74e9e7e648c1a69e90cd2c4 a2d45f2a09053febf3d75fce16d904c074472f70 86b17329062b711117643635d0a332b85ff830db 04c873241fe90e09ceaa93cdab3cc5c55ab863cd
b007a440e649da937e76bc689c90827f4b27ed96 c0375b0b3cb5fd51c096efb0c992a3397dd53943 d3978457d319f6ea81686cd4334f1428f833b6bf 425914eea482d3eb2ee0b68276cc62195cdf4325
375534bb58579b43ffcc976beceb85b2b51505b2 7b133fb215d6e7d34fee51055cf9878c8119e118 b887df093bb00f93b86ff3bcc061ecc7f8f5be9c 0983f7c07dfd356096ffc6bef15771dd8dff8aee
d07db0b85aff0cb1c16364eea9af5b05a8d56f42 5f3053e7141627a25fcf1e5a6e81cafd2184431d b129882183001af736f65c9de14988a409d3f312 a6226d3f264667c237ff1650a7be914d97b3cd10
1408cb88e8209fb5f09f53700192f0c0e1452b6c 8de43b4a4e1400f12e5fdeccd575e3888e95772e 6accd26626c150a4b485e6c9c541b38fe0ab5915 a953f34d5c3db87bc624cea91283caaa49569b4c
4c7bd5d3b6177d4745f3127b04fd77dc844235c4 42653f107660633e1e71839bbf639ab1e5f21076 cf0b83ff6e2ce75fdaed7a1c38dae3744211ae3e 864e241c7210aeedae1ad8e3dd9f94360f3509bd
74d6f60138ec4ad55a9726cd06a0bcb01c6912a6 147e5429ff9b5e91a700b305eed0730c54c4d007 0ec123cd9cf16deb6ef4cd2d1f7e79c8a53022ed 2889a9b1eb742b1c1db432d4e2246dd049321b1c
4fdf9486367ec8b28d6eac4a3d16f4fed70c48cb 28b872e88783940d39f2f401359ab9441ce0b5e2 5d43c9038561bb52fe89410cceecfd4a641a5bf9 c39c42e016cb9ffe07dc86a2ad7e6ec1e36ac462
5e2c427e98427f0ff4495ac4efa17fc9d903c054 26811182b682ad652abc34524974ea4393c29b5c 5b3a7d431470a9116731bb5f6182e403d44b2089 8f132b7c3ad6cc131f4fababd5052710feb7c631
be516ceaef2c79abc834332a6a72de1288eb0c13 ade641062b644c8ab9f7f76d50e34881aee58e8a 83300093d1457bd35df35b65f994a686c888e2c3 37936aa15b0a3c032a62eb761e025e6594185837
5ed1b4ac4e42f0eb687d0498ecc985be2dc27aa9 f1f03cdd7bb87e60669aca56a5b63ad986a49116 a11351ab3fc9209ebbc6bcb7bb207b65b32cd5f9 24b1895ceea002563e340503e1e054c1a32c1d26
ce1f7695cc95f745c862d74f28b04aa584bf2223 76f48fccd4d19e0e515f8e419665e06dd0367442 5d81e5a3a742b7827d37cc11836f3ffd097bfdb1 be224fb04e92949df8502a98db209f5c63340d03
005d966bab596873e766bce0d3d469f4fc4c6503 81dcd2e21100f416084f33f82f1486df420e9f23 035e99daffef4b03f6d925154959208841ac0056 b0afe4de5438e5130970ba7d527131dd02d76436
601d284afc59c121dd8e8b55f577cfa0f9501a94 36f6e889c082b3dc4d2cd199f22f29f4d655952f 5d2a42ad0c1ec1a381cfa4d63715a87e34032289 e36290969ea0a7000bf45547a347e284bbf0d41e
c66b24c3f9e4f2d08ef786b26b7a5b5baab65025 7ced446b07621bea10eae15ecf75ea00fa71d052 c15420715a3f1390286ace5b8f66154fa6611946 9723a9c75a0b05a1432ca729593013b0c762c6ba
a0662d9593b1f051ba44a211a621562ed45efa02 e6bd93875678800e78f5205983ad7bc72dc70d69 ba35bd57ca9748009db957f5337525651340b4bd 0d22e26b9b8ef3c55c11b6f6f7c789b7929927e4
ae4bdaa650edfea700938587da2b835e008aa965 3201ff2a506a2658eb72d013ee2b5f3afddb93a2 423b634bd967531be48db364f760da815d3cd98e dbedae9ca2fbc2521d2d3b12affa695b127441d3
1742e93b5889d2cf2acbbd004aa40c008575ea41 c3132258f9209302ef6dfe14c7d3446a978feda0 df4ace29970d2f2aa44de82f708755d27f5234c0 1d6eea36061565a1f6ffc470c8a28a8403291cb9
c4066aeab00ff6a0a8d124c3628330502994235e 9240cb85c87dc82d2266065a79fc5023547cbc82 b49b0ad4b7a2cfa6cf6da5590f47a2d13273bdb0 7d8c93f9ec8a7c931de239897d3533fdbb2dd4b4
82bd3beed98e40ab90255798289809fb109e88c7 7943b5f7aac30c50d084868511d7d4965e5f27ee fb8f1dc2adc38a406804d0b113dc9efc0ff893ad c7dbcc064d3284a9320f074617443508b60263cf
0113ba0fce4e33253112f5db02faa498bcfdbed8 ee531b1c94755db9d8d169036f682c4a8ad90a4e b174dd2c4ce43688ca1f84a673288b29fc811811 ee18b6152bd29239e6a5bfb5bfd10eabcf029154
4b893048912d0225d5cd16628d5793c43b6b0851 5b42aa896ec30222fa9646125fa6e68bc99480d9 eed59b5e8bd664b947604252df8b168760193be7 de37c25cfa604c6dbdcfbed2d8b42e00132119f7
e5072b3a0db4bc62fd5fb951e9b4c7effca780fd 5e8e28d67880e912166721716f360652f0853fde e3f2c7fca3438dd28a589d47ee546fa1c7f59fdf addc5e7ae59d6925e8f13a9dcf7c40d3a0a8305f
61fe9c847eedef37e2b81d5a856953eef9743389 2b49b37e6507f55ab9c10d1cb80cfe141c27d2ce 372756a81b56c0ddd0ebbe060e7835b1b3615401 5b171e37d8f2c7da196c5a9d7372d929a303fde7
4662304aae22f7c085f57a23c86fac8f40159b17 1cffd0aee8cb5baaa9df4eb0ca08f2e89be49d49 4e0f32e1f452b666e6f45a5d440fdb99a6deacf4 67f94ea07b3da1a247599e7aeed0057aea185a32
727b9af442dd91677fbcbbd9a53b641f70677177 fe5660f2e5ba3012c4e517831d23eb0f97188bb5 28ac01ebf289292783cfaad9bbf2c7fe2666dfbd 9de1faa76da230696c8981fe3abfa32d97d25e88
0004a89403e17f544bfbd25ecb1a7d9215a1d61b afc39a381601f8dc13ac9c835111f418c5625fa5 4500c6a5e5e9b1967885b0d393eb6ff570e08126 4451ab542ced8503bf7ae4108fb2e6790c346a8e
29ba637800ca9cccdd4733b2328afe9aad4d9ad3 bfe4891e8df6a676148ec550be6d72c2950b655b 7cee81694a75778b348028e47df3d41b66b10ac0 972e07928620727966340edc0f1be1e536b8aab5
1114a06e002e9a08e079fb3e7f7ffb7ebb86d6a6 c726279ac7d6f272c75fb07d795ec5f69797c520 d551db6a616471e8408de5b807287ac91f7e2d3f 2ba0da3abf083cc0e322fe56fcd0c794df39143e
d151db368bc2f168cb167385b6b6a1e4d67dce09 d403d45a86d7c3345f8946ddbc2001698e0aac69 b3eceedeec33fb5f86b3a6c5dc7e1894a2f90cf9 a66483c5ad7a816e6192c4ee67390692ceb83917
29b6ff541cce13bdd84fe45f4d4c1bbfdfa05e48 aaf123bf412ddbda2b67a0fe48fa62e7f96a6215 917a129eb29c5b4374550f0b21013fa11706a826 3fad68b417cb4d4d9643970065d7e5b5bf19910c
db16bb1e9208c46fa0cd1d64fd290d017958f476 13dd4c65252274a442428039ae815f3a13e84ff3 e7f5184fde5a0dc37ef7a51e6fd3494ed7a8c5b5 8b5257bda7e8fded699ac7227f054282ea3165c0
aebe6883ab8b5c56c14956229497b38dd1531c75 fc225039586f8d47e4f71cbf221278ea93268420 afcfca84d2db9132b30c673024270447aedc261b 516510f25d91476001fb9af48a19459e768d2076
58e942adc9ce58b3cbb368ca09d1e83ba69cdcb5 c5428c33db269b747ccd45967e354fa8ae0f2a49 9fdd645c2cc3598328d79e2896ed2f0ffc788992 3c2b56803303ad5854a5e8601f64ea0fdf111833
a1e63c0f203df1314153ad6648bd38fd99774d85 518d30ca6b3427e767aed73e6b84c9d753930d2e caab19d4d10901259cf58ac0456cf4bc77f49053 7e6e79c47ada76e8fb0ac246e3450be9844e71ff
519e11532c8cc44f03c666cf4c0acc0d10470db2 bdbc8dc9d1d9d3d2b47578ad6c2aac9f029c4ec9 9f47c3407b9c8878d32729172f1db1e227297f40 7c5cc92382b802dec8a9e607f11ce8730449921c
0ac13ef95459c95f89eb3d2b56ffa349c138c1e2 1472f7bd590cf100839de31b0c3e67acc08ceeb1 eabdec14538aa45b81cd9117f2fee086e0734f2f bfd85b5f53f0a07fbe4641f43d94d1bc6f43f489
a44a8e12e1efcf542837462b5efe0fe3bb0a2d13 3ae77e04b360092c41b751c3cc63f146757061d7 2d2b2cacafcf840b82ff0cab0d104b95b7a3f48b 123fe27c890ac971219064631565b149eb094011
34130f35ff765f22b373c8332ad7d4b9407d8fc0 a3c5ded2bf45cb5b47647b59822a06cbc29d35dc 8a2159e802b7aa345d8d317868df83465028cbba 824c4bb5f969662a8e7c00552028444fd788ace7
d172b924b6facad03a77445691ecee75bb233b5f 9c6148143f163e8236c371cddf276604d6516526 ef8befc74d0930f6fba24b9c2c6412805bc9e308 6f86b52676c76561c0d435092c817def06773856
ebb6c2370459067ec85b655056d284728f889521 4b72d69685f3de6fac37a768ad2eb7fbb45a2fa7 689a85e50fdd869b4256e3c30cbefe9d04e5887e a2987e83a0fc363804fdaf29971b32fc0fb9ed9c
cf52369439e8d262b38a1d172f9425aeeff97a81 bcfca9fd45156cbec889af7995365dccdeb74c00 5e271b87d973f22336506fa5a4f45d928c8ee426 6ddf28f41cf2a87a445a8b65697935e82d1d36bf
30e58d1ebd7208de78e384eb6f1c390be3348f34 28882e54fc5ddad6dd279e52e61d09f215259c16 2ec29191a61a11cf492b4326f220b29c4623defa e513fdb457fb7d28ffb6ab90cc0e0c4f43533342
cb0190c6ae615755c2353316399bab2e43a0a05e 32db5fa2625aa41e3ee696bcce2f987eb8edc4f5 d3ef4af5595f23c555fa7f5c79496a07ddde3f34 7547636a4d41bbf54acc54bb72c0cc5ced328307
4352a28ae95197eca24c44b7e09625c08aa81351 8f85d2853e478d2ea627c77cf88eef36e111bb56 0daeeb22f30e43a293389532a6851c45d37951f4 bc728d1d08993413c72e7dad05d41a32b2459359
c79c7f9ec101088c7975cdfc1ea3ea479d07f867 7e0708a179b9c6a7fa6720d2d936c4a0f2eeac18 97381fd5f43578526e68fb6c6908325536887089 ee0c753f1ea84b0adde35fd45d1ba3691174010b
478fa4c971a077038b4fc5c172c3af5552224ccc 2ac1411eedff88fac5e6eb70faa68aba6f9e6e90 d009f537e00388bf8f70871cf82ff71dbc1f392a a86eafbc1b1158184a412aa09f25feeab72576fb
27b998ad5abab117dd9751dfac99a5727894f9a8 ad7dc33c6f56e152329269f810e6f62892ffc8f7 ac3f7085ddbfb83d57f7c72b6ed9b35cbddac8ca f08ddf40e78defb0eb767711096c9cef5fbd90ce
483c676e1edd6f10dbe33d9911c1481222d8b070 14d853b57592ac48764faf5e1cae7a4b8beecebd 8e1f6982c02c7646326c39d28d809b468bd6ad66 4818e465f992e8d32d8eba3dd23f26c7a4072844
37f2d7b0c027fab934ad711ad7110ba6c97c0f45 0fc03d07a5d2656a003364f9e0870151415597c8 f49f74f5d3d9a4af3c1c23f4ee1b18a30e835aca ff8a088dbc75e40e1afa07db544cd96af89da6f5
5e55fe747bdeeafa66c330d0331376cede4baf25 1546d70658f34fed5f88acddc448b7fe044ceb2e f6ddef8a4bf4cfb5e4f8280883fd348554ed28d6 a34fa3df8e84643fb1ad2f0595f67d4212870d27
acebd935973966c64cc972af8d6bee2f12f85eae 34f96b38b686f7f94bb7ba89b44e79fefb7c25e0 0f0e2d2459f3164b3443f4ba9f55a0242e2b5b9e 18d9ae5ddf4da12063db19e054bd2b5a17bcdda9
7b5bf6f8159e5210d3de02dfdd49b20678081f69 d47def949138562a396a931e87d930c55dde03e3 22423ff1d12534097d75a1bc9155bac9d1bd21a4 8f9adf8ad102979181f308fdb7d6410e2ade190f
356614d974a439947d1f92b6e59a675c5028db39 9697dc489953afc14fdd05d61377191272364858 f17b37d418714c43357374c0ae8d704b2de71349 5e38dffea40b34b20eee218f84dcd358e80b8d27
84257ef16f3a074674b1e88fb6e196c2c2db5c9b 0e217ebf23b82b6ac196bf1ddbdb56a9b3722e5c 7e7d2eb1fb2df89b78b4d11898e8952621c5fd73 f296430374c2014bd8a237e7eb9a0979d5254777
352daa74dcb7dfdef30ba4cb5e2f1f5607796ee3 f2437cd0b28d67a0ac50da5f0afa77a8a5316beb ec2224e617c2597f1c4538a8c8c8a3a7cfdfbdfe 0fc8e91c2f063a2a745d2fcac9a41a2562fe2196
3b96bfd9af962fa44b8393a916631590592ac146 797e373bdad6b52fed8c56fac93f9640e744f826 2bf36a08bac0f22f8b814195a67b83062dd85f65 1ea8dab24e746f28c3350963c858f1139fb3f1b2
301a3c7a1757947ed1a2b0f1004c36a35feb082d eb6a002a33d8109542991e859f236b472be82ad3 cf0ffc6e9a6efdd1d936d3c9ca0e4d0d2f91a26b fd2ee4fd98c15b99b132654af0f12356f93496a6
9afdb1e09ef0028ef8fd4cd99bdbf3b67e9592bb f617e2a091f1c362a6cafdc836e88589031cdb63 31f779932c0016be76ba357c2d67b12f0dd5f022 834ae061bd1fb2123918802206558e60b8047980
9814e114c7a15e9f8e1f167986d817f8323b61a7 d225af29887796d9b2ed6c81627861813807af97 52131aeaf3c6f0d59d81cc00ed5436c1c686a174 82f947402fa193924af1ce7cea14fc01610511d2
fc2b991d21e27a81c8bf70bda91da5e124acec84 472e29a1d70031d4ea1e50d7d31321c8a5f186f3 11fdcbc6779ac23c9e4030451df4e5f07b840612 afb077d685a1adfb997631f0b068f143e71318a3
b30db85a67a2c2cedea06e84384a1869c54e1a62 8a6745304ccfeee6c61a5cb98ea8ee48d44075ed 99bcaf0d552ca7cd82a9689da3fe8f53ec1cc700 96e5e99c661c90625b7a5d7a76ac1a40a1daf0ed
6c7e107cca6e477d69b47242f399021897a6e8e5 a07bbfb541469f799d4217d4e9b1b304ed2bb5ae 7f0f2e005813438ac6a07ff06f98d266d0687ddd f40b4710c24c493a9bd4f31b6a1d309d80ee6ce4
09cdd6af98b3572206d5797290fb2febf1d288d0 68466a0dce41759e12fd8108ce678999da4ec019 dffeea395dcfd07ac68c07726282a59bc910e365 c89076e0af6f5b440a0dfdce8133a99f36bc6a72
73088662ae671e419375ce82788b0e5a6f55e3e6 471eb581063217dd749c7de630ded180316f1c65 25520d02fff0b4f6b429d675d74f56f3492022d6 4d3d238b269233d314be38293b52dba5a9a758da
393c653f3de2c2025f3e5686aece95d2b89fa33b dd6e1a285790d4088fd020c65c764babf44b31e8 817a33e007afb85ec23da7de231c1902cf4686c1 a2f0155c10b133c142071168b491a4b4ea83fd8f
83fe49ab9490d8242c469cb8d41e888f27c10690 0ab49fcbdcf3d8d369d0c9e7cd620e668c98c296 c4272e5c1f2d608870018416320331b15d012177 14c7119c4034c690bada780868d0d6ebb929b9f3
09e43b8071b03aa477e6d5c0777b4e07bac8f75d 109e64bad4a7d69d1d9e934554674d056e6b8b11 8bfabe73dae1456b094e040117f4f68f6515be8f 1a07212aa4b545ae5dbdfa720d281e411a451d96
150c806bd09af9d012391a212bd036b5065e61ef 89d519782b372675cd030b0f27295c678796931c 0211710b69037c58fc10a50b370a2e15d084e80f 1b8a70260a27bd83712d19513fbe3dbfff03288a
2adb8dca2291a8dd95e2a7b8458d1121eb3e7ce4 e0d9c4a86bee9150c13bbf187621ff6682cf591d 9d5112af9fcb599116c55ff438c02aabdd0de6ab c1333d464572fe3b7b0bed3c232715d3c4cb5059
61f3500800408e91c981fe3b4c40f5dc40c700f1 b5238445137987ba05f1ce88711a423610086790 13b8d1f989536d5412da840c58ec8640636a4dbb 403d66682474e3c36359ad3f806ee4ee8e4ad941
ab9df74878a83b31882e7cff57c8a9ac1838487e 94be54da6076140cad84d05ce468724c5f41e4e5 8188104f62c4b7144928e0fd0c25eaa339684558 cc9eea729110feb272104239cfebf811cb9ef36a
39e504dfe2bd91055a1ee73b64af79f8f342678b 281bef627fde64d6da25bafc5207436da6f4e4ad 31ad2ebd7987bb9cb748bc8b86f183cffed19921 5f2e79eb6483125a94e6abca52715ba659fb4c12
3a43874fb17caa6f91bd4d62d1adb76f67beee95 a36a09415e8da9373c7117e5b4e3bc15b803459c 852a783fa8f7369c956e17650fed9ff7bfc6b0f8 3a083b42b9ac971c16ed61779fc4e772fcd49cfd
781e52363de943df7cb122dace5d1a18d2138b75 c97880e6df1ce345d429729fa63050a23048c6a7 b5d41db2001c48eb39e4d7cb0624892b44344b43 99a2a53d81526b9bda9953e004ce6fffc03174db
1dd9461754536c7a8ee1a808cdad1d72bf081e5b e487ed5ec80cca6e8a44f6d6f3f712088df8ad4f 523c19501d85a8a7abbc8cf8aa6538d5ceb5b17d 9853076d04e8919c0d0dcdf61ad82cc38bc60c81
bae8cd5bdab4eb0f618a4c17bc6ed888051cd348 25ead444f43058da6f242c2ece75cfca1794df30 a6f411068b1ff814bd6daf607a5d444c2f298e07 cf9612b186f7972e6a64f806f631760268505421
66469c09080a6375460ee9d6168e0909b9f91628 ba5509472b7125ffc9c4421ff757cb013b543d5d cdff4f2d93356a58a79ab3798a01db3d4033833d 9531d594c7d7a878d56b77cf855a6acb7237d953
33c186fc373424e49020baa368227a1416656ad6 576393bc83e4c85469a1115e53072c4f86cb6148 82d9ceeb19fe22f9efb1187e6264958c5eed5513 8db0fb9aacb393403e2cc21399f56a098c021bdf
4cd6698045031bec369daf28144e2e67f76a9756 044c44f964288e9ec774a9ccad3c6876b8085f97 c598456d6101723b2f8fa5f8fd21b929ecdb5d9a aced07082fb991723ed4b8c783f46c6a5f6ae0e9
05deeedfcc2440ec32e157159577a9639e72f987 5f6b58b0c0587b0c9a231d73cc0ea50931a78464 3fa036c934e7b4d8e856cf9e60b93b73bc79e07f 4779b9d9f113c48c2effa21b249b8741265fa93c
6bf1282975b7a97c1810e6554da0da6ef5c672e4 ff09d41742bbe6ee782eca005c66f5929d3fd8ae 65ee59e9ea1955d0a9062fe8627d848956f84812 b774a177b5beffe642f3ae211fab126beb5c46b8
a0f74ea08a3134c969e76eaeab9a199947d25f58 9b0494f197bca84de1173389cdda55122137bf11 5db394684bad399c280a01be08a75759b44a24f0 53c749633427b87a316a056917e8ea13d6f428b6
12b4261cd33f70d49b3d3f3a3007fbc53935ed4d 068e8ef5f3b047332724c501a9c7681091bb4fe2 e8ef56ad54faad68f3658f53216c5756f5c593dd b4c05be62dee2b581883c880871f81c3d296b7e7
7266e5db4816b98b848e62a0234e193915658f94 483e2baf7f4e0ac7d90c2c3efc13c3af5050f3c2
"""
SWEEP_CHUNKS = 4          # 重い回に順に読む人数 ÷ MC_CHUNK
UNREAD_MAX = 1200         # まだ口座を読んでいない人がこれより多い間は、さかのぼりを待つ
HOT_HF = 1.10             # これより低い人を毎回読む
HOT_N = 450
HOT_OFTEN_USD = 20.0      # 12-24（P179）：借入がこれ未満の hot は、重い回（20 秒に 1 回）だけ読む
CHUNK_UP_OK = 40          # 続けて 40 回読めたら、縮んだ幅を倍に戻す
MC_CHUNK = 150
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 6
SIZES = ((1, 1), (1, 2), (1, 10))   # 返済額：借入の全部（上限を超えた分はプールが切り詰める）・半分・1 割
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない（相手の例は返済 2〜9.4 ドルで +0.02〜0.40 ドル）
STEP_BUDGET_SEC = 22
SKIP_DUST_SEC = 6 * 3600
PRICE_IDLE_SEC = 60       # 試す人がいない回に、値段とガス価格を読む間隔（12-24 P179）
MIN_COLL_USD = 0.01       # 12-23 17:00 paper-judge（P175）：担保がこれ未満の借り手は、清算しても受け取る物が無い（貸し倒れ）。試算しない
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
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + ([override or {}, {"time": hex(int(_AT["t"]))}] if _AT["t"] else [override] if override else []))[2:])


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
    if "beyond current head" in m:        # 範囲が広いのではなく、提供元が遅れているだけ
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
        if d[:10] == "0x08c379a0":       # 12-23 paper-judge：Error(string) の中身を残す（fb_liq_aave2_poly_3f4a と同じ）
            try:
                return "sim_revert_protocol", "Error:" + decode(["string"], bytes.fromhex(d[10:]))[0][:60]
            except Exception:  # noqa: BLE001
                pass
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


SCAN_SEC, RACE_SEC = 5, 15


def heavy_due(state):
    """重い読み取り（さかのぼり・順ぐりの読み直し）をしてよい回か。1 回の step に 1 度だけ呼ぶ。"""
    now = time.time()
    state["heavy"] = now - state.get("heavy_t", 0) >= HEAVY_SEC
    if state["heavy"]:
        state["heavy_t"] = now
    return state["heavy"]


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
        state["back_max"] = BACK_MAX
    if state.get("back_max") != BACK_MAX:      # 上限を広げたら、動いている単位の記憶の下限も下げて続きから読む
        state["back_floor"] = min(state["back_floor"], max(0, tip - BACK_MAX))
        state["back_max"] = BACK_MAX
    if tip >= SEED_TO:       # 先頭が一覧を作ったブロックより手前なら使わない（「読み終わった範囲」と言えない）
        apply_seed(state, known)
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
        if time.time() - back_t > HEAVY_BUDGET_SEC or len(known) - len(state.get("acct", {})) > UNREAD_MAX:
            break           # まだ口座を読めていない人がたまっている間は、さかのぼりを待つ（上限で古い人を落とさない）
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
        if b:               # 古い範囲で「空」しか返らなくなったら気づけるように、最後に借り手が見えたブロックを残す
            state["back_seen"] = frm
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
    n_hot = len(hot)
    if not state.get("heavy", True):
        # 12-24（P179）：重くない回は、借入が HOT_OFTEN_USD 以上の人だけ。17:01 の成績表で hot は 411 人（ほかの 3 単位は 50 ドル以上だけで 67 人）、
        # 1 回 14.8 秒かかっていた。小口（1 回の上乗せは 0.5 ドルまで）は重い回（20 秒に 1 回）に読む。もう割れている人は小口でも毎回
        often = HOT_OFTEN_USD * (state.get("unit") or 1)
        hot = [b for b in hot if seen[b][0] >= often or seen[b][1] < 10 ** 18]      # 重い回で割れていた小口は、次の回に試すので残す
    bs = list(dict.fromkeys(hot + todo))
    got = read_accounts(bs)
    seen.update(got)
    state["unread"] = [b for b in bs if b not in got]      # 12-27：この回に読めなかった人。前の健全度のまま試さない（下）・直ったとも決めない（_step）
    if len(known) > PRUNE_OVER:      # 人が増えたら、返し終わった人を外す（また借りれば新しい側のログで戻る）
        for b in [b for b, v in seen.items() if v is None and b not in SEEDS]:
            known.pop(b, None)
            seen.pop(b)
    live = [v for v in seen.values() if v]
    unit = state.get("unit") or 1
    res.update({"hot": n_hot, "hot_read": len(hot), "accounts_known": len(seen), "with_debt": len(live), "debt_total_usd": round(sum(v[0] for v in live) / unit),
                "heavy": state.get("heavy", True)})
    return sorted(((b, seen[b][0], seen[b][1]) for b in got if seen.get(b) and 0 < seen[b][1] < 10 ** 18), key=lambda x: -x[1])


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
    # 12-23（速さ）：割れた人の確認と試算を先に。ログ読みは、試すべき人が居ない回に SCAN_SEC に 1 回（ずっと居るときも RACE_SEC に 1 回）
    first, known_before = "fwd" not in state, set(state.get("borrowers", {}))
    fresh = scan(state, head, res) if first else []
    race = judge_races(state, fresh, known_before, res)
    if not first:
        state["heavy"] = False          # 全員の読み直しは、下のログ読みの後だけ
    bad = unhealthy(state, res)
    eps = state.setdefault("episodes", {})
    bad_set = {b for b, _, _ in bad} | set(state.get("unread", []))      # 読めなかった人の機会の記録と休みは残す（12-27）
    for b in [b for b in eps if first and b not in bad_set]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in bad_set}
    state["skip"] = skip
    todo = [x for x in bad if x[0] not in skip][:MAX_CANDIDATES]
    prices, base_usd, native_usd, gas_price = {}, 0.0, 0.0, 0
    # 12-24 meta（P179）：試す人がいない回（割れている人が全員 skip 中）は、値段とガス価格を PRICE_IDLE_SEC に 1 回だけ読む。試す人がいれば必ず今の値を読む
    if bad and (todo or t0 - state.get("price_t", 0) >= PRICE_IDLE_SEC):
        prices = read_prices(state)
        fix_unit(state, prices)
        base_usd, native_usd = base_and_native(prices, state["unit"])
        gas_price = int(rpc("eth_gasPrice", []), 16)
        state["price_t"], state["px_seen"] = t0, [native_usd, gas_price]
    elif bad:
        native_usd, gas_price = state.get("px_seen") or [0.0, 0]      # 表示だけ（試す人はいない）
    cands, revert_detail, positive_now = [], {}, 0
    # 12-19 23:00：試算の持ち時間は読み終わってから数える（読みが STEP_BUDGET_SEC を超えた回に、試算の前で時間切れになっていた。
    # fb_liq_aave2_poly_3f4a は 307 回で機会 0 だった。notes/fb/2026-12-19-2300-fix-sim-starved-by-reading.md）
    deadline = max(deadline, time.time() + 14)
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
        if pair["debt_usd"] < MIN_DEBT_USD or pair["coll_usd"] < MIN_COLL_USD:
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
            names = [n for _, n in reverts]     # 12-23 16:00 paper-judge：理由を回をまたいで残す（candidates は次の回で消える）
            state["misses"] = ((state.get("misses") or []) + [{**c, "reverts": {n: names.count(n) for n in sorted(set(names))[:6]}}])[-12:]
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
    waited = t0 - state.get("scan_t", 0)
    if not first and waited >= (RACE_SEC if todo else SCAN_SEC):
        state["scan_t"], known_before = t0, set(state.get("borrowers", {}))
        fresh = scan(state, head, res)
        race = judge_races(state, fresh, known_before, res)
        if state.get("heavy"):
            unhealthy(state, res)          # 順ぐりの読み直し。ここで割れていた人は、次の回（次のブロック）に試す
        for b in [b for b in eps if b not in bad_set]:
            eps.pop(b)          # 見比べ（judge_races）が使うので、消すのはその後
    by = state.get("liquidators", {})
    found = {h[0].lower() for c in state.get("routes", {}).values() for r in c["r"] for h in r}
    res.update({
        "head": head, "reserves": len(state["reserves"]), "base_unit": str(state["unit"]), "unit_src": state.get("unit_src"),
        "borrowers": len(state.get("borrowers", {})), "unhealthy_accounts": len(bad), "skipped_accounts": len(bad) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"), "back_seen": state.get("back_seen"),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "evidence_assets_listed": [a for a in EVIDENCE_ASSETS if a in state["reserves"]],
        "evidence_pools_found": [p for p in ALL_EVIDENCE_POOLS if p in found],
        "venue_factories": (state.get("venues") or {}).get("factories", []) + (state.get("venues") or {}).get("factories_v2", []),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": revert_detail, "misses": state.get("misses", []),
        "native_usd": round(native_usd, 4), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
    })


# ---------- 利息だけで割れる借り手（12-23 オーナー許可：この市場の 6 単位だけ） ----------
# 前は「割れた」のを見てから依頼を出し、必ず 1 ブロック以上遅れた（Avalanche は 10 件中 10 件を最初のブロックで取られた）。
# 利息は時刻だけで決まるので、割れる時刻と、その時刻に進めた試算で通る取引を先に作り、due_at を付けて依頼に入れる。
# 送るのは live/early.py だけ（割れる時刻を自分で確かめ直し、3 単位のうち 1 本だけを選ぶ）。ここは読み取りだけ。
# 値段が動くと割れる時刻も額も変わるので、EARLY_EVERY_SEC ごとに計算し直し、EARLY_KEEP_SEC ごとに取引を作り直す。
EARLY_HF = 1.002             # これより低い人だけ計算する（1 時間に減る健全度は、年 500% の利息でも 0.0006）
EARLY_AHEAD_SEC = 3600       # 何秒先までに割れる人を拾うか
EARLY_ARM_SEC = 900          # 割れる何秒前から、依頼に入れるか
EARLY_EVERY_SEC, EARLY_KEEP_SEC = 20, 60
EARLY_MIN_USD = 2.0          # 借金がこれ未満なら、もうけ（約 5%）がガス代に届かない
EARLY_MAX = 2                # 1 回に取引を作る人数（重い試算を増やしすぎない）
EARLY_SIM_SEC = 12
EARLY_LATE_SEC = 30          # 割れた後、この秒数までは依頼に残す
EARLY_FLOOR = 0.95           # 契約の最低利益＝試算の利益の 95%。送る係はガス代をこの額より下に抑えるので、通れば必ず黒字
_AT = {"t": None}            # eth_call を、この時刻に進めて読む（None＝今のまま）


def early_near(state):
    """健全度が 1 のすぐ上の人（近い順）。もう割れている人（不良債権など）は、いつもの道に任せる。"""
    least = EARLY_MIN_USD * (state.get("unit") or 1)
    return [b for _, b in sorted((v[1], b) for b, v in state.get("acct", {}).items() if v and v[0] >= least and 1e18 <= v[1] < EARLY_HF * 1e18)]


def early_hf(users):
    out = {}
    for b, (ok, ret) in zip(users, multicall([(POOL, S_ACCOUNT + addr_word(b)) for b in users])):
        if ok and len(ret) >= 192 and word_int(ret, 1) > 0:
            out[b] = word_int(ret, 5)
    return out


def early_best(state, user, prices, base_usd, now):
    """→ (pair, best)。通る取引が無ければ best は None。"""
    pair = pick_pair(positions_of(state, user), prices, state["unit"], base_usd)
    return pair, simulate(state, user, pair, now, time.time() + EARLY_SIM_SEC, []) if pair and pair["amount"] > 0 else None


def early_due(users, now):
    """今と EARLY_AHEAD_SEC 後の健全度 → {借り手: 割れる時刻}。間は直線とみなす（1 時間の利息は十分に直線）。もう割れている人・割れない人は入れない。"""
    t = int(now)
    try:
        _AT["t"] = t
        a = early_hf(users)
        _AT["t"] = t + EARLY_AHEAD_SEC
        b = early_hf(users)
    finally:
        _AT["t"] = None
    return {u: t + int(EARLY_AHEAD_SEC * (a[u] - 10 ** 18) / (a[u] - b[u])) for u in users if u in a and u in b and a[u] >= 10 ** 18 > b[u]}


def early_plan(state, user, due, now):
    """割れた直後の時刻に進めた試算で、いちばん良い取引を作る。→ 依頼 1 件か None"""
    prices = read_prices(state)
    base_usd, _native = base_and_native(prices, state["unit"])
    if base_usd <= 0:
        return None
    try:
        _AT["t"] = due + 30          # 見込みのずれ（12-23 の再現で最大 約 20 秒）の分だけ後ろ
        pair, best = early_best(state, user, prices, base_usd, now)
    finally:
        _AT["t"] = None
    if not best or best["profit"] <= 0:
        return None
    usd = value_usd(best["profit"], pair["debt_dec"], prices.get(pair["debt"], 0), state["unit"], base_usd)
    floor = max(1, int(best["profit"] * EARLY_FLOOR))
    return {"chain": CHAIN, "user": user, "due_at": due, "usd": round(usd, 6), "why": f"{user[:10]} 利息で割れる 試算 {usd:.4f} ドル",
            "data": "0x" + liq_data(best["src"], pair["coll"], pair["debt"], user, best["amount"], best["route"], floor).hex()}


def early(state, res):
    """もうすぐ利息だけで割れる人の依頼を足す。"""
    now, plans = time.time(), state.setdefault("early", {})
    if state.get("reserves") and now - state.get("early_t", 0) >= EARLY_EVERY_SEC:
        state["early_t"] = now
        near = early_near(state)[:MC_CHUNK]
        state["early_due"] = dict(sorted(early_due(near, now).items(), key=lambda x: x[1])[:20]) if near else {}
    due = state.get("early_due", {})
    # 12-27：割れる時刻が 10 秒より動いた人の依頼も、作り直す前に消す（前は、15 分より先に延びた人と 1 回の人数からあふれた人に、古い時刻の依頼が残った）
    for u in [u for u, p in plans.items() if (abs(p["due_at"] - due[u]) > 10 if u in due else not 0 <= now - p["due_at"] < EARLY_LATE_SEC)]:
        plans.pop(u)                 # 返した・値段が動いて遠のいた・もう過ぎた
    made = 0
    for u, at in due.items():
        p = plans.get(u)
        if at - now > EARLY_ARM_SEC or made >= EARLY_MAX or (p and now - p["t"] < EARLY_KEEP_SEC and abs(p["due_at"] - at) <= 10):
            continue
        made += 1
        it = early_plan(state, u, at, now)
        if it:
            plans[u] = {"t": now, **it}
        else:
            plans.pop(u, None)       # 今の値段では通らない：古い取引を残さない
    if due:
        res["early_due"] = [{"user": u, "due_at": at, "usd": (plans.get(u) or {}).get("usd")} for u, at in list(due.items())[:8]]
    if plans:
        res.setdefault("intents", []).extend({k: v for k, v in p.items() if k != "t"} for p in plans.values())


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        k = rpc_kind(e)
        res["fail_kind"][k] = res["fail_kind"].get(k, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    try:
        early(state, res)
    except Exception as e:  # noqa: BLE001  読めなくても、いつもの依頼は止めない
        fail(res, rpc_kind(e), "early:" + str(e)[:120])
    return res


# AaveForkLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100a6575f3560e01c80638da5cb5b1161006e5780638da5cb5b14610138578063c5f40d4d1461014a578063d8fbc8331461016b578063f04f27071461017e578063fa461e3314610191578063fbfa77cf146101a4575f80fd5b806316f0115b146100aa5780631b11d0ff146100da57806331f57072146100fd5780637a4e4ecf14610112578063819faf7b14610125575b5f80fd5b6001546100bd906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100ed6100e83660046113d9565b6101b7565b60405190151581526020016100d1565b61011061010b366004611450565b6102bf565b005b610110610120366004611498565b61035c565b6007546100bd906001600160a01b031681565b5f546100bd906001600160a01b031681565b61015d6101583660046114d0565b6103a1565b6040519081526020016100d1565b6002546100bd906001600160a01b031681565b61011061018c366004611703565b6108fc565b61011061019f366004611805565b610a17565b6003546100bd906001600160a01b031681565b6001545f906001600160a01b031633148015906101df57506007546001600160a01b03163314155b806101f357506001600160a01b0384163014155b806102015750600454600114155b1561021f57604051630d84beff60e31b815260040160405180910390fd5b5f6102698761022e8882611868565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a9792505050565b9050876001600160a01b0316816001600160a01b03161461029d57604051630d84beff60e31b815260040160405180910390fd5b6102b188336102ac898b611868565b610cd3565b506001979650505050505050565b6002546001600160a01b0316331415806102dc5750600454600114155b156102fa57604051630d84beff60e31b815260040160405180910390fd5b5f61033b848585858080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a9792505050565b6002549091506103569082906001600160a01b031686610cd3565b50505050565b5f546001600160a01b03163314610386576040516330cd747160e01b815260040160405180910390fd5b5f5461039d9083906001600160a01b031683610ea6565b5050565b5f80546001600160a01b031633146103cc576040516330cd747160e01b815260040160405180910390fd5b600454156103ed57604051633ef3337560e01b815260040160405180910390fd5b600383111561040f5760405163c4c321d160e01b815260040160405180910390fd5b8215610463576001600160a01b038716848461042c600182611881565b81811061043b5761043b611894565b905060600201604001602081019061045391906118a8565b6001600160a01b0316141561047a565b866001600160a01b0316886001600160a01b031614155b156104985760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038916906370a0823190602401602060405180830381865afa1580156104e5573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061050991906118ca565b90505f89898988886040516020016105259594939291906118e1565b60405160208183030381529060405290508a60ff165f036105cf576002546001600160a01b031661056957604051637bbdd1c960e01b815260040160405180910390fd5b60025460405163701195a160e11b81526001600160a01b039091169063e0232b429061059d908c908b9086906004016119ca565b5f604051808303815f87803b1580156105b4575f80fd5b505af11580156105c6573d5f803e3d5ffd5b505050506107c9565b8a60ff16600103610701576003546001600160a01b031661060357604051637bbdd1c960e01b815260040160405180910390fd5b6040805160018082528183019092525f916020808301908036833750506040805160018082528183019092529293505f929150602080830190803683370190505090508a825f8151811061065957610659611894565b60200260200101906001600160a01b031690816001600160a01b03168152505088815f8151811061068c5761068c611894565b6020908102919091010152600354604051632e1c224f60e11b81526001600160a01b0390911690635c38449e906106cd9030908690869089906004016119f9565b5f604051808303815f87803b1580156106e4575f80fd5b505af11580156106f6573d5f803e3d5ffd5b5050505050506107c9565b8a60ff16600203610744576001546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c9061059d9030908d908c9087905f90600401611a9e565b8a60ff166003036107b0576007546001600160a01b031661077857604051637bbdd1c960e01b815260040160405180910390fd5b6007546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c9061059d9030908d908c9087905f90600401611a9e565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038b16906370a0823190602401602060405180830381865afa15801561080d573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061083191906118ca565b9050828111610840575f61084a565b61084a8382611881565b93508484101561087c5760405163c7cdcdad60e01b815260048101859052602481018690526044015b60405180910390fd5b5f600455801561089d575f5461089d908b906001600160a01b031683610ea6565b604080516001600160a01b038d811682528c81166020830152918101869052908a16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a250505098975050505050505050565b6003546001600160a01b0316331415806109195750600454600114155b8061092657508351600114155b1561094457604051630d84beff60e31b815260040160405180910390fd5b5f825f8151811061095757610957611894565b6020026020010151845f8151811061097157610971611894565b60200260200101516109839190611868565b90505f6109aa855f8151811061099b5761099b611894565b60200260200101518385610a97565b9050855f815181106109be576109be611894565b60200260200101516001600160a01b0316816001600160a01b0316146109f757604051630d84beff60e31b815260040160405180910390fd5b600354610a0f9082906001600160a01b031684610ea6565b505050505050565b6005546001600160a01b031633141580610a3a57506005546001600160a01b0316155b80610a485750600454600114155b15610a6657604051630d84beff60e31b815260040160405180910390fd5b5f808513610a745783610a76565b845b600654909150610a90906001600160a01b03163383610ea6565b5050505050565b5f805f606084806020019051810190610ab09190611ae6565b6001549297509295509350909150610ad39085906001600160a01b031689610cd3565b60015460405162a718a960e01b81526001600160a01b03858116600483015286811660248301528481166044830152606482018a90525f60848301529091169062a718a99060a4015f604051808303815f87803b158015610b32575f80fd5b505af1158015610b44573d5f803e3d5ffd5b5050600154610b6092508691506001600160a01b03165f610cd3565b805115610c33576040516370a0823160e01b815230600482015283905f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610bad573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bd191906118ca565b90505f5b8351811015610c2f57610c02848281518110610bf357610bf3611894565b60200260200101518484610f6b565b9150838181518110610c1657610c16611894565b6020908102919091010151604001519250600101610bd5565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610c77573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c9b91906118ca565b905086811015610cc85760405163ba0e3cc360e01b81526004810182905260248101889052604401610873565b505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610d2c91611bf5565b5f604051808303815f865af19150503d805f8114610d65576040519150601f19603f3d011682016040523d82523d5f602084013e610d6a565b606091505b5091509150811580610d985750805115801590610d98575080806020019051810190610d969190611c10565b155b15610db657604051631fa04fcd60e11b815260040160405180910390fd5b825f03610dc4575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610e1b9190611bf5565b5f604051808303815f865af19150503d805f8114610e54576040519150601f19603f3d011682016040523d82523d5f602084013e610e59565b606091505b509092509050811580610e885750805115801590610e88575080806020019051810190610e869190611c10565b155b15610a9057604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610f019190611bf5565b5f604051808303815f865af19150503d805f8114610f3a576040519150601f19603f3d011682016040523d82523d5f602084013e610f3f565b606091505b5091509150811580610e885750805115801590610e88575080806020019051810190610e869190611c10565b5f811580610f8e5750826001600160a01b031684604001516001600160a01b0316145b15610fac5760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610ff4573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061101891906118ca565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03611154578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb083083878161109f5773fffd8963efd1fc6a506488495d951d5263988d256110a6565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af115801561110d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111319190611c2f565b5050600580546001600160a01b03199081169091556006805490911690556112fd565b856020015160ff166003036112e4575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa1580156111a4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111c89190611c6c565b50915091505f80846111ed57826001600160701b0316846001600160701b0316611202565b836001600160701b0316836001600160701b03165b90925090505f611214896103e5611cb8565b905080611223846103e8611cb8565b61122d9190611868565b6112378383611cb8565b6112419190611ccf565b97506112518a8c5f01518b610ea6565b5f808761125f57895f611262565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b1580156112c2575f80fd5b505af11580156112d4573d5f803e3d5ffd5b50505050505050505050506112fd565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015611345573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061136991906118ca565b6113739190611881565b9695505050505050565b6001600160a01b0381168114611391575f80fd5b50565b5f8083601f8401126113a4575f80fd5b50813567ffffffffffffffff8111156113bb575f80fd5b6020830191508360208285010111156113d2575f80fd5b9250929050565b5f805f805f8060a087890312156113ee575f80fd5b86356113f98161137d565b9550602087013594506040870135935060608701356114178161137d565b9250608087013567ffffffffffffffff811115611432575f80fd5b61143e89828a01611394565b979a9699509497509295939492505050565b5f805f60408486031215611462575f80fd5b83359250602084013567ffffffffffffffff81111561147f575f80fd5b61148b86828701611394565b9497909650939450505050565b5f80604083850312156114a9575f80fd5b82356114b48161137d565b946020939093013593505050565b60ff81168114611391575f80fd5b5f805f805f805f8060e0898b0312156114e7575f80fd5b88356114f2816114c2565b975060208901356115028161137d565b965060408901356115128161137d565b955060608901356115228161137d565b94506080890135935060a089013567ffffffffffffffff80821115611545575f80fd5b818b0191508b601f830112611558575f80fd5b813581811115611566575f80fd5b8c602060608302850101111561157a575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff811182821017156115d1576115d161159a565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156116005761160061159a565b604052919050565b5f67ffffffffffffffff8211156116215761162161159a565b5060051b60200190565b5f82601f83011261163a575f80fd5b8135602061164f61164a83611608565b6115d7565b8083825260208201915060208460051b870101935086841115611670575f80fd5b602086015b8481101561168c5780358352918301918301611675565b509695505050505050565b5f82601f8301126116a6575f80fd5b813567ffffffffffffffff8111156116c0576116c061159a565b6116d3601f8201601f19166020016115d7565b8181528460208386010111156116e7575f80fd5b816020850160208301375f918101602001919091529392505050565b5f805f8060808587031215611716575f80fd5b843567ffffffffffffffff8082111561172d575f80fd5b818701915087601f830112611740575f80fd5b8135602061175061164a83611608565b82815260059290921b8401810191818101908b84111561176e575f80fd5b948201945b838610156117955785356117868161137d565b82529482019490820190611773565b985050880135925050808211156117aa575f80fd5b6117b68883890161162b565b945060408701359150808211156117cb575f80fd5b6117d78883890161162b565b935060608701359150808211156117ec575f80fd5b506117f987828801611697565b91505092959194509250565b5f805f8060608587031215611818575f80fd5b8435935060208501359250604085013567ffffffffffffffff81111561183c575f80fd5b61184887828801611394565b95989497509550505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561187b5761187b611854565b92915050565b8181038181111561187b5761187b611854565b634e487b7160e01b5f52603260045260245ffd5b5f602082840312156118b8575f80fd5b81356118c38161137d565b9392505050565b5f602082840312156118da575f80fd5b5051919050565b5f6080820160018060a01b03808916845260208189166020860152604082891660408701526060608060608801528488865260a0880190508995505f5b8981101561196c5786356119318161137d565b8616825286850135611942816114c2565b60ff1682860152868401356119568161137d565b861682850152958201959082019060010161191e565b509c9b505050505050505050505050565b5f5b8381101561199757818101518382015260200161197f565b50505f910152565b5f81518084526119b681602086016020860161197d565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f6119f0606083018461199f565b95945050505050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b81811015611a46578551851683529483019491830191600101611a28565b505085810360408701528751808252908201935091508087015f5b83811015611a7d57815185529382019390820190600101611a61565b505050508281036060840152611a93818561199f565b979650505050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611ad09083018561199f565b905061ffff831660808301529695505050505050565b5f805f8060808587031215611af9575f80fd5b8451611b048161137d565b80945050602080860151611b178161137d565b80945050604080870151611b2a8161137d565b8094505060608088015167ffffffffffffffff811115611b48575f80fd5b8801601f81018a13611b58575f80fd5b8051611b6661164a82611608565b81815260609091028201850190858101908c831115611b83575f80fd5b928601925b82841015611be45784848e031215611b9e575f80fd5b611ba66115ae565b8451611bb18161137d565b815284880151611bc0816114c2565b8189015284870151611bd18161137d565b8188015282529284019290860190611b88565b999c989b5096995050505050505050565b5f8251611c0681846020870161197d565b9190910192915050565b5f60208284031215611c20575f80fd5b815180151581146118c3575f80fd5b5f8060408385031215611c40575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611c67575f80fd5b919050565b5f805f60608486031215611c7e575f80fd5b611c8784611c51565b9250611c9560208501611c51565b9150604084015163ffffffff81168114611cad575f80fd5b809150509250925092565b808202811582820484141761187b5761187b611854565b5f82611ce957634e487b7160e01b5f52601260045260245ffd5b50049056fea26469706673582212207748bbfa9476aa8eb71d4fe5e2d5dbd7639bb6724c83d1fcab890794ec5f49ef64736f6c63430008180033"

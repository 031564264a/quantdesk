"""fb_liq_aave3_linea：Linea の Aave v3（Pool 0xc47b8C00b0f69a36fa203Ffeac0334874574a8Ac）の清算を、本番で送るのと同じ取引の
eth_call で試算する paper の単位（bots/fb_liq_aave3_avax の写し。契約には SyncSwap のプールで売る種類 4 を足した）。

作り手：builder（Claude Opus 5.6、2026-12-23）。実資金なし・送信なし・鍵なし。
まねた相手（12-05 の値下がりの約 10 時間に 130 件・返済 約 79,298 ドル。ほとんどが USDC の借金・WETH の担保）：
  0x7eaa6066b53bfc82ac878d414379759d42853888・0x4a289f0d20c9ffa3313643045de5bf9badeaf885（取引の宛先は 0x5aec9ab7c29de6073a47a80a07144fd70c6608c7）
証拠の取引（受領書を tools/rpc_quick.py で読んだ）：
  0x0025328eb5df28224b0bf2bf448089cc1de591bf91359f3ba727c06caa4b89d2（ブロック 32796208）
    3,418.98 USDC を借りて返済 → 2.6506 WETH を受け取る → SyncSwap（プール 0x5ec5b1e9）で USDC に売る。残り 14.74 USDC、ガス 0.00021 ETH。
  0x0edff5c877ed6845f3bbb2a87e92e624573f051afd08deab4e928eb9160ad408（ブロック 32796211、残り 19.15 USDC）
1 つ前のブロックでの再現の数字：notes/fb/2026-12-23-0110-fb_liq_aave3_linea.md。
**誰にも先を越されなければの額で、勝率は入っていない。**

やること（1 回 = 30 秒ごと）：
  1. getReservesList()・オラクル・aToken／借入トークンを読む。
  2. Borrow・Repay・LiquidationCall のログで借り手を集める（新しい側へ進む＋古い側へさかのぼる）。
  3. 全員は 600 人ずつ順に、HF 1.10 未満・借金 50 ドル以上の人は毎回、getUserAccountData で読む。
  4. AaveForkLiquidator.liquidate(...) を eth_call で試算する：Pool 自身の flashLoanSimple → liquidationCall → 売る → 返す。
  5. ガス後プラスなら sim_positive_step（同じ借り手の同じ機会は 1 回だけ。依頼 intents は割れたままで試算がプラスの間、30 秒おきに 10 回まで）。
  6. 他人の清算と見比べて won_race / lost_race / unknown を数える。
他人の利益は est_net_usd に数えない。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aave3_linea"
CHAIN = "linea"
RELAY = "http://127.0.0.1:8545/paper/linea"

# ---------- 市場ごとの設定（このクラウドの作業場からはチェーンを読めないので、起動のたびにオンチェーンで確かめる） ----------
POOL = "0xc47b8C00b0f69a36fa203Ffeac0334874574a8Ac"       # Aave v3（Linea）の Pool
EARNERS = ("0x7eaa6066b53bfc82ac878d414379759d42853888", "0x4a289f0d20c9ffa3313643045de5bf9badeaf885")   # LiquidationCall の liquidator に出る番地
EVIDENCE_TX = "0x0025328eb5df28224b0bf2bf448089cc1de591bf91359f3ba727c06caa4b89d2"
WNATIVE = "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f"    # WETH（symbol() で確認）
USDC = "0x176211869ca2b568f2a7d4ee941e073a821ee1ff"       # USDC（symbol() で確認）
USDT = "0xa219439258ca9da29e9cc4ce5596924745e12b93"       # USDT（symbol() で確認）
EVIDENCE_ASSETS = (WNATIVE, USDC)                         # 相手の例の担保・借入
SEED_USERS = ()
AAVE = "0x0000000000000000000000000000000000000000"       # 別の Aave の Pool は使わない（清算するプール自身から借りる。src 2）
SRCS = (2,)                                               # 2 = 清算するプール自身の flashLoanSimple（手数料 0.05%。FLASHLOAN_PREMIUM_TOTAL = 5）
EVIDENCE_POOLS = ("0x90e8a5b881d211f418d77ba8978788b62544914b",)      # Etherex の集中流動性 WETH/USDC（種類 0）
EVIDENCE_V2_POOLS = ("0x5ec5b1e9b1bd5198343abb6e55fb695d2f7bb308",)   # 相手が使う SyncSwap の Classic の USDC/WETH（種類 4）
ALL_EVIDENCE_POOLS = EVIDENCE_POOLS + EVIDENCE_V2_POOLS
ZERO = "0x" + "0" * 40
MORPHO = ZERO                                             # 使わない（src 0）
VAULT = ZERO                                              # 使わない（src 1。Linea の 0xba122222… は Balancer と違うコード）
STABLES = (USDC, USDT)                                    # 基準通貨の見分け用
MIDS = (WNATIVE, USDC, USDT)                              # 2 段のルートの中継に使う通貨
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ("0x31fafd4889fa1269f7a13a66ee0fb458f27d72a9",)   # Uniswap v3（Linea）
V3_FEES = (100, 500, 2500, 3000, 10000)                   # これに相手のプールの fee() を足す
CL_FACTORY = "0xae334f70a7fc44fcc2df9e6a37bc032497cf80f1"  # Etherex。getPool(a,b,int24) で引く
SYNC_FACTORY = "0x37bac764494c8db4e54bde72f6965bea9fa0ac2d"  # SyncSwap の Classic の工場。getPool(WETH, USDC) が相手のプール 0x5ec5b1e9 を返す
CL_TICKS = (1, 5, 10, 50, 100, 200)
V2_FACTORIES = ()
MAX_FACTORIES = 4
NATIVE_USD_FALLBACK = 0.0    # オラクルにネイティブの価格が無いときの値（0 = 価格なしとして数えない）
NATIVE_MIN_USD = 10          # ネイティブ（ETH）の価格がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.0             # Linea は L1 の分がガス価格に入っている（受領書に別の欄が無い）
LOG_CHUNK = 2000             # 1 回の eth_getLogs の幅（断られたら半分にする）
BACK_MAX = 4_000_000         # さかのぼる上限（1 ブロック 約 5〜9 秒として 約 7 か月〜1 年）

SIM_GAS = 5_000_000          # 試算のガス上限（証拠の清算は 52 万〜87 万）
DRY_ADDR = "0x00000000000000000000000000000000000fb2ae"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 125
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 3            # 1 回に最大 6,000 ブロックまで追いつく
BACK_CHUNKS = 4           # 古い側：1 回に 8,000 ブロックずつ
FWD_START = 2000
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
# 前もって集めた借り手（12-23 監査：ブロック 12000000〜32968245 の Borrow のログを抜けなく読み、いま 5 ドル以上借りている 414 人。
# 市場の借金 約 2,701,614 ドルの 100.0%。頭の 0x は省く）。この範囲は読み終わっているので、さかのぼりは要らない
SEED_FROM, SEED_TO = 12000000, 32968245
SEED_HEX = """
744fa79bd9335c60aa67c3dc7841fe2ea0fe96ea ba482cae263659b3226c919b9229a27c76217d7d 738264d3a846d52d401dda048228d9bee0ffdbef c8caec7ae8b36676c5c60d11423c6dac8343eb19
671be92d915c712c57f122851f418f19e2fb4213 afea1b4c582cb9617e6aafdb5d99faa39c4c3723 5c4408f21d05877c240e9673d04eaa9eeb8fa5f1 207f9952bb1cc519b2709132d6d79017a06bb18a
dd9b9a7b7814b718282967dde9489e68894bdf84 1257b6871bfca1da593ff5586e73eb1731b494fc d42f1662854a20ed43913192bb3d085679545080 473668e5f99e0e0bfa66c2c979e9cd26761f2f62
94858aa4ef7e74cc872209f3b48f1449c7ff829b 2adca908d795a4e92e14bb2d646f5a4867fd9256 5d606a1e7096a4b7bb693e31e5533a4e73142c58 190f252b87a8efc1354126953178ca5bd3da100e
2dd4c68737f3a8e5af57143f3d9446a1308589f5 3912acfb549a8221772d6e68b6165acb26bcb7d6 7072836fab40e8156899ae05e23fb9ff35e3624c 64d9d8cbc9d0dfb202d2a4ac7a301b60a6e84e41
933a7c11cc5f034300370016b2ed1e83f2017b0f f622101e8f0e955ed714799ad17c21992c8f243b 8e1dfeb00c819b4d3b47ccbd97b248dc9f59ca8e 2bf34d519f96257a046ff0076675d80f91445c64
af6d03f4eb0ba021a0495cd33ab0041d843e1872 e221546221c0f58c78458b1b16014dc88417c063 eac5aab4f26ecb19a293ba16c29d1aeafd38d5a7 1fcf027ada66a3a3285f82c57c385779e6b02293
c11b66907322cb5b430e7dc9809bc0341f4219ab 86dc6ba5271bc492266db4a980fdb968d40c09d9 63750e29d8ed02716ef588e7aeb242ebaa2f82ab 4d011e725ab35a721a9ce83837e128f28eae2802
2572223f5df9b5889e99554152e91e32c8e8a03b 41c3d494f6602ccbef9f841d0c87e85cb463c16d 91f76cec7c86abd2e527aed222bf8655ffa2c419 3eb25a7f5b8b0d1d7c9730cc52a2cbf7412276c7
8181bf06c6132d67a687362f0e41de7a4046599f 1244813a56a6c86b0177e9fc233d870e33f0d408 3d2030ee90856369edf04d8feed1a9db9b91e9fd 98e12090f45d8f3ec623bbbd1287d933447c9e6e
a3f499357af08f5da6ada6ea5d7685e78aa8819b edd816f3ea4015567ee5f627d268646e5e550a2a 31631ae8ba8826a5232282cde156118769d5a154 911fc51264e6c27d4603382a9a50264fb0c373d1
1cc1eb982e192a73a9c4334b858b286511ecde7e ed1c3a1c023c2904ad5baba5a3fa9f24ef747df2 10851fe8d71c54981199454e5d2bac70180f53e3 cd53e2676b09c04ccfe229bb8900e5090f6ba425
be3c90d34b757587c62852dcd57f7c8e1bc5547c ac595f72c8fac1e2ea96bd72d1d216b98b32cba0 cccf9114f5de37fd17087d8948832320e28dc6d8 44801291f660af08653fb0970db0ba5f8e25c6ea
06e84ad48a328e2b7c4dfb172c4edfb9fba6bd9b 01087080dca984b607e1ebf263330431f979e528 6e6ba07664f146b26101e0141106b143bd38d7df cf885a9d47959e199c4dfe0e367e7dd3ba95ea6c
0442dd88a482833fe2ca98a6b66526aa640321f3 a5828aa399f166e7723081de17853c9700f63812 6a83eef32fa15e7898191ea5fb1cda880f60d17b 5111fa46b34a5a89e76d0dab7993c0c28292f3a6
cfda9c18cf52505e6e6459a0499c5d5bc31870d9 0fee699ddc689ac6d6ba3645f37bfe95c215aad7 d5f04757043c40150f79fe2dd28181c59bd4eada b67fcac06490aaa52c80148fcb89a2a5dea65b02
41b57f7e595d9619a0add110d82416b2d608d307 42fd11266e2b05e7a86576774049f6faab6582e9 ba2a6b2d3bf4258b77c41b48d1e88bf3857a2844 d80f0187efd6023c5d8c6a9624ae893b7edeb767
6dc797a1e8088a4d8ff446a01b86d3d152bf6bf6 6cfd462f305d446c223cdd5c74604862e288f410 3130d2b8cbf0798bb1cbf2a4f527dbae953ff27f 56b5401ab2d0499ea21962b2acd82c34ba828559
f7ea21788c53ddd8a610ca8d04c9d491c952f934 31678c42b8f1731dae8b07fd39644ca9c54facb8 a57fd6c106a8c401c558a593ab512e3876c3a8f9 e61d67814f7ae3aea14435c73b15cc23a5ed5e2a
2878eac0d16bdd19a1bc76b90d5a7778df36e2b9 448ab50504248bcafe587de68ea971759f783376 29f9ce9e7518b1cabb6ea4992085f55b7b9f02da 741b5647d826d65759c7dde40ef0c7371041e807
7df0173a3de45af8991b12ce04a6362e5daa777d a4eeaddb8b907486e15321713819e2897a7696c4 90386e8d8e113984005198b0f2d5fd503a19341b 57b2ec90c520ffe23656b2b347a085ce8ae3ab08
e1245879e286584bc73976d4f8c172cfa1191758 80fdd4c5c10fd30bc05359d88723b78500fcc607 d5073d898409ace6d5835828caa468f38087a546 3fae23168f8f8d79bf3d24cc64bf34f2399b8715
8dc0f89942141ad586d60a8b04c9e9a4c0b3903a 2c977d18ddb92acc9d305bec0585ea8a50b60f88 1efe088e25ad05e958cd1759b732a2e3e9b6804f d56cc607c5377ea9dfde715bc6f7e7ddc1f9d081
fc01b649eb99c24929ccd3bd63dde7af9f4bc17a 445132916d2de8ff77c05224b4c21936d1cda2f1 e1ec1121a8823d7df6514556333ffcbc620da8cb 9eae44e6f5c5eb3cf4a12d557f99dae64a0455c8
14455396f61920e0ce98210171e3b758060f6c6f 4aa6cd78ff53e9b431ebdffbbe950704f7982930 251c46c40587628c0a20179563284ced25423d11 30c2d52fef01f33b0f93f3cc08e82b5451d56674
f32937cd840184d775b68db263445814967874ec fbc628b31a34ffc7da9e42e19b16d8268a204c9a 1c604b9cc3001ac155a5da0d69ed12c589914666 26bfd9a8126047621726d818355c72e0bf6ef4f3
116960877c449f1b229afe07a3fb182a87bb3c2a 72d372869b58b2a363a7a1883e453c10fb21754a 8fafb184b068ecede28e183600db07ecacc20b81 6b17481a163df8b44bb6b89d9219c8d052b676b8
de52f6ba433eb9591672df99a13aaad2201ba427 0d46dc4f79a5b5df4175200f80125e7311d2ef99 ca6868f11a099295fe7f3bdd705d2d7a1c2214b7 0796ab516d7dc8951532f451c9986c4238195f48
51dd5c79179488b50fbf4a4a3aeb427cd3c6f204 8a5a46102524ac5c8ef68a1d8c6243e85543cd88 0008472e570a775b01620625d4104668ee582174 d9233c98d84e50f07b122ee0de0a6a50f49127e0
abab06cae56be6ebf3fd097840804c8ea51f656b 8360d4e41fc0d77e7642603275a7f2108e89313a 9452ed6da616783786c6d8aaf73047ecad126c57 48171b5d7cc16099b9173f690512aa1fc8cebb49
284d5c344f819488789ba00aeb629090852dc45e fc166dd5e7599063642b25f5c91c7366d4c90c46 523577070b3e578b998c6592ea9429687cb0f90e 91732345ddaa779f0d37fad1a9b59e0663acf8d4
d1ad3bfa2f07d3d5e4420eeafef16476d9d88d6a 15de7b6a83ee7735ea00dc4a0506059cda4bef49 61300de79422a18b69fd3afe4238ec5aa1df0635 c54a845ee7c72f8aead67e579620e702f4bedbf5
ab63aff53866f38cf7a5e00983d695caaa65902b 97ec09ce4350cc16f98271d5806f5368353baafa f65685fed1c2ca6442cce58fb9530c1f1e20674e 448e68cf3e3264687fc87a0096939d06cbbacc71
8ab4d73558415c4844c19161e39c0a3fd6b7c230 6af2970043383f68206fcf25100208718f2a02bd c359bcee0bd699e2130ae9e6abfb8f3b3b32d1ec 374a59c0956f9ca3934b1d88b1571b3701ef0470
542fc7dae42c4e7ad48adc4d373ed474048440cb a13a747859491c4b61effe72f31122b1259ee0e2 a09ee279487ff6820884165f941afe6f51d9e8c7 bd39852ba3669382f80709d72751473535893606
63c347d7e42b940e79afec3d172bfc2921b6c897 44c166a3a5d6f889e5df236e6cef97de56a1ee9b d553a4f9b3e257bc4095755e90dcdc097be413ed c5677a7493f926c232d53770580ef943be4ce8cf
b83ad7d7efe3fc000a6344c73b3e4407a734d1a8 b6b6aace2f393d9c0f62393fad2dd03580cbd29b 32a907dd14bea32aa8a99c1932229e8664c37be3 dfc772212ed7acb353842936cb2ab7a48aad8a8a
bf7a7bdf31046e11cc0eea707c632a79bfd8f4a2 461ad33c5b21e96fd59d31935242b24333920e13 13be30910561ebbfa6755f8af06a6b4c56b90fc3 176db12486a1458f6462a60c446c88e327512c15
dc9484b391ea703b60b8a14fcf4deb30a1ad37f9 e613fe1bce65f4a30c427b93f13d97d204a6119e 9bb525719082ad4ff9e8416f565c8285ffe84b05 e5d12939da8e62b56dbc8a01bcb159710be1ff1b
b85cfc1cdd03430e3018e07861ba3509cd55015a 7e94850ea092dd314c0519ad675885b50564dadb f85a7e33ea69f9ec6534121d182eb9b4f79c4ee0 2d2170d22d67d3eb3096feb73b8100ba01d76e6a
1e9afe667ec57d3f79fef73e4a324801fc5c4dfe 5d9e2ab10768ccab87f2908b106b52a0bdcb27de a8bcedd5718ae66fa9c3dc1b84b969d22d8e4eaf 462a6d69d47c6ff3e00e8756534870fc5eb590e8
b5337d64692cb0cfc85b2f5839c82fc4f28a15be d9318325e35d3e425be2322031f169e671c209be 24231797c2799ae1b0dd5651066017a7cb07d928 ab1f52f0c6ded21416cb1c5cb8e3fd19a0161e00
96169fe843a1d7a4ccb3ed9a19baff9a874923c8 4ce4fd3c5175457e2840a3c2f014c02fd4712158 b3570301d06387d475b4fe17a3785d289bfc5019 a410f2769bfbff26a3b48dbe327ff53e383a70ff
119030ad7e6fea8f694782898038da2e768cf6bf 1aba64c3535dd573ddac5b922ee61e158b99f1b8 df5e0e6aa3989c901b8ddef4c428ab827881b075 1385fd79bc9d7737c3666f8eace46602bbe0a998
be93132746fee5949753afddb78f1eded63eda33 3ef0f52176c960ea9aacd5e248a26ad0423e79a5 60e477ef98ea11f4fad2a95739413bf7a9dc430b 8f94b997067351f0dff3b2544d25df4a7493375c
7df42426722f1072f83336515a343057b30a7353 53a385d47d3a011539ec377f53acb410f53ff97d edad9aaff8932605729c0331eb3b84adcc9435b8 f4c0f007f63cebd6ad0045c2b27f6834f9fb3099
ce41185674dec86cf7d309f3f158c507ad8343c6 5b33ea56369305dea5b451c16b588e4cd6360baf fa4b1b5131d65f08e6ec23a0c96019d02f72f6b3 66d071a20d7942767739bbca130e08e4848d12bc
6cc9df02951f96107390f4327360005805ee39b6 8dfa39aed7a61ecbcd875fe18fd6a71232f6e202 ea5f293dc4b2339f9891602ff27f7c85419b63a8 f1aae1dbae759e60a18807fac23264ea0afe1e93
b2780c1df0cb75d9d2e4958ee33f8fc9943cfc1c aebb8fdbd5e52f99630cebb80d0a1c19892eb4c2 2fb3dba8c91c8665ce71fe00cd749e92f39a8c54 dca2344dfdcb319d602306348e1e4396cff37462
d4cb97da996b6a677292a91c2fdfc121b4392f55 559f340333ed8b1fbd06d67f15c4a23fe7f91c29 f7c73df984dccf3ab0075b1429a5a680b53a27b3 d962cb3509d70b6fe095d70fa532e88794815640
9480fc2a527bb0f0e5e6a3cf2922bcd123b71302 9590732402058276f6370c439ab859281d22af5f 8a9e29773b93d64ee6a3d7b72e2d42661972816b a15ba5135cd4932083b1c5c8c747c96bca325e42
ec1f3fe7b72982b1f3e7b34eeddc4a63e65dbc28 c3ab2c2eb604f159c842d9cadabba2d6254c43d5 54c844fe577bb1e69ff10f4c5cdd765b22e743c8 e519b20ee7f5812818c53cc85f68526b71e29b7d
4dfe5df3dec65b10d4af3bee2d470f08dbf5a80b 8276476b641acaf27b09f3ee721c02db3a67835b 024713784f675dd28b5ce07db91a4d47213c2394 d23737be145911829a21a3b3abc7cbd6d58d5a5e
7b9760b8b988b49ae35fa01109fe33d45419673e e325de506d5aee835242434e0947fa7623dbc46d 79614ed272ed72a0d472a25f20abcdab62c51717 ffb30c835f79835bf9c46354dbc73d8d6fce438f
d35d74f6cff66040c1c970dcb6a51b39db8460e3 f6c3645861e7e6f4ae70c00cc1361b62b7e9fa51 230d2f7d07d6d7f0326b49c6364e1174aa515015 402e9f1275afbce99e8cb589d33fa839f1dcaf3f
0b0396e86b46b02c8e4c380f327fab2b0728e52a 7a0c87f02a379cb9c663207beb5d87f7f6eddabb 3ca6dbc316b69da9864659801e881eed3c5a33cd 89e89bc52b5fd167b5e52a8e83d9f093393d742d
636c8615e5b767004d8f22aeeef68848f2fcff5d 0671aec56bc2e358448162677bd110d673cd2937 1c7411ce07ee24cca0fab2401d66ef72b81f83d0 b2ca27b4d036a8f155cdfeac3207f648763e68cd
000b5e83dd32ba4bab4b3d1744a73b36caaac715 6d7e01ca8280221a729a9671b3d303fb9553bedf 543e6235d51656d3ec205128bf6f3c77c1283079 8e1dfd53c9e2c3ac433986eff08f9c2416804190
7b3aef949776e76cb280b0534aab0471006dc9ae cbf924f74fdc53bb8524f7e834f8206eab83bccf adb35594714faf8b5b0fcdef47d82e161edf228f 87898cf5375416825a8dfe7cd767c57761752a82
82b6e01b43cdb5ac409a7bfe368ff4b3e9ff36c5 727615f4d8a6e33723bdddf601db9c1efc8c1929 87fc1313880d579039ac48db8b25428ed5f33c4a 652b1b131276ba7c5379a639f400b2662ee3d6cc
688632a00171720686a6ca15f08acab993b7371a d97eca0566381b62c3d1d7e42a49633d2bb38ad7 965f26c6aa60df638285e3a5b5d1060198aed197 e93b67f5e310ca9f34fed25d7d1fad25395c6431
e98cbc55cf63fa166b656db2d1f380510e624fdd 6002ca2e11b8e8c0f1f09c67f551b209eb51a0e4 b7ef3413ae02aa8def814cb461b5a5f53e3c8a70 beeec5c88dc36a2c7fb1eefd45986850d28686a6
6c0f2e8378c966456393fb9f6491a45e7b2fab9f fd7b7e98b86feb7e566f9b0af504ae12a0f191e7 d42cbc05975e1403f2c234821f26f54cca60740c 16272b289c6ffdcb2d6b483dece7450ebafa99f3
52b2d5aaebd2b41eb4a43b84c24bfb7b04a2cd68 0edb39ada48bdf162c09983e0005825c4ce3e5b4 24082faa40bb3103f5f93e71417869cae735eb6c 4c1ad2510337ff904a6aa535fc09708443da8ab2
e37885b5e1187f7f618407fb0c14a3383998348e e5ac618ef4bcfb17f2611169e42587346773c2f3 4f4492af7309d947e3727a7c70bccda52bfa6543 65bfd7e9820d0bbcbcdd714d872bfd8b95f22dd8
916543000cd46601ee41bdc09cba31214b5082ad 41e473155fe2080950533af78a5e2ceec17f60bb c24146ca480f7248b5da792e4abfae104ff271f4 fe64794f24715f495395be16eab36ab0cf48d663
4f352615d97cc1b539516851aeb273efa740507e db316c70219cab0533ff84d713c7d88c4dd1eab4 809505a32511e8d1a04cf40b15ca1ef86929cf4c c4dcb599efc2c923fe09773c96150f5f3e8c4b9c
42447c26b45328515fafee1e87242cdf2f3753c0 508daa7885d2c20c91de63b438450ba9660c847c 4b2498e8134ab3953f54b03034830a5e913185b4 2a588b18db498d3404c2a9f3a32edf3ae2b07584
8e8456bb3d815c1cb3422849957ba32df83ac498 32605608b17c3e6f44460e44cd75c83b646675da 796e20f7f316e36736376b7b1bf816c0954a1042 eec1f0b35f2f94cceb6d3906f571777fef71794e
2d806988c9d9e0544b254130d3f177ee2400dd49 66ae89f40599c5269930f395757d43bc688bf506 648d11ee45749530e7837ba6b089517e4bb8c902 2ea892903007db172ee1d6770eab1adfa7b145d7
fce72d041f46dc9063db8c0a9fe39c7b60634c53 e21838d11c511e6d62fbb9e89e9519473c7648f1 043759d7b333c1443b97df2fb94baf3a5b1caa69 10bf7045e9fa3f12a48987b3a7497f8bceb3dccc
fbdda7db461c23bd10bb56b2aa0bdd7fd4b5a1ef a42e1f735d6af5206fb636ad37892669fc20ac0d c1908ba097ffa22284dd84831b56f862b0053f5a 536d29da137d545c6f1caac4d91195a964ea6177
5d8102dc4b2050478286664761d3aa4f5520c49d ee182703689a1055d2db0f97d5c48bf6f14d1b4c f840c75142f81a12c5b82f9876edf5fffa34c3d1 c9a1a238e97ec615020741a0190e54cdf8bcf6bd
d72e28975e3d94ae66bf0e3a71e9844c03be34ae bff8de74238fa8460b03b08cdda6b8e5e28bde66 f9d0fb2aad8e195feedf82c102281fa308f76d39 330797ec03b4f2959f7156f7148767cbb78b4789
2e184742dad3ab06fab11f36fe68cbbc244433e2 19125e34336f85495fb968cc7b04304d2e7fd6e1 45e33e687f145bc8df74a3497cd8a31bfac30ff0 d99ab60d6d05417bc1768ea1c9635f5939c11b0a
2ecc1882246674aa76c4656cfa5e1b6bbeccaa69 f3454ce43311fb002ba107d454d8a3676ec097ce 38ece46dda42d334e67259eb0b95d48e74726535 32843a706f3bb9733913ee16e5d11e0a531eb460
3b1745629db898579390651ab9f53bef6a0ee421 23db659d3db06a429e20b01b87f2215048c5a4e3 c85ea1f84169359e33e743c7827e28eff8a8559e 156006c44ea4eaa3b91c4376632e1f135893047d
ef18cb9fedf00d3aecaa2cdc1498ced9c1a0f77a 44ebca1b69f3516f20d808d377a95207bbe14af9 df177040e14284992c76af11a11e7227806c4785 dac9b4c0a60b30c00b9ffbf846de75c3960b978c
213b90ad250c51aad6cb04132ee46319b6f70575 cce3ada5314481db76709fa69a67166e9434a3b3 97c0744207c48e5fc0c352390de7fdd1b509e2cb 6823ea25e22e9b28cb3bad04caaf210245714d6e
0ac8ba229d26d9cee6a93d74557e3502114bd6e6 ec77dac1fc619035abc807c79aea8d32cf6a36fa 69ce5874b3b7e5b6773cea31d693b439f19b87e2 3788df8f97d420a6e35f53281c169a8adf104ed7
c50a333fc82b3087c96e7849fb90958d2cc9f700 5520ac3803f08a081d6a895850c2a3e73f87ac71 d1fc48777a7a13d51e0eca886d9c03c516c15888 c39a4bdebcda7aafc63f9e49e152c62229c8208e
08074e79526f8b8dd1d5e6b8e38d0a1de8f10d03 92fa26af959ddae8c13481707bf4e2bb0cd13e2a ac61f319696b9743b0515b7864ff99a468f772ed b283444ca1b40fe6965e987606552934bcc9fc5a
a519e94d34251e76e72706b6fe7def56daf45be2 ab1300259260c0dd783d9935423393bb6b36b2f3 758170e6a90fae1b0ba6853de2325c6b8913f2c3 1de8fc67f90451f0ddd8d5fa17d67c9af31606f2
fe7cf46cd9c4100f690c0811b7c6a5333de32cac 46bf751189e8de342b74234619ac738dcd46211c 2b6d7f98716e61276afc9f4fbb89b8d0cdfcdbe2 5f999ac360607ce61cd2c4ace1a58a5430db1234
fef250fd9b93492c528834eef873e0c5915fd773 95ed1df3fded6b49e235b07df2f76344eb5bb365 904af0e5aacb38b0f7b9eebac48232aa10096e69 65a001eb147443369df974dc5e4570a5b5f12d28
2ce52f16e4d4ef418c39bab39b3ec2a1cb10ccc0 698494b25e14dd8e6c96bb43cae2b55d3084da6a f1f5edfd50d35cafad8852a100869ae2903dd127 19c523550e727eef7e41469afb10dde69ef1e9dd
3cac6893472b87b089e115bf214e9b2c47f0a6a0 1680c2f0d45845274e4518ed8924b34b72ea3084 7a8e089eaa9a635f35b0804aeec097dd6cb15260 2d067d8a9f1669fefa5d2243c6cef71ca3861e74
5295b1500e0543736e1379f107f93f72c7b83e7f f1efb5235308b6736c31532002fd36ff4ea91782 9f4f295038231130cc08c411a758fbd4d63715a3 1b91455f5a68da8c3bef45796a38b80322e61b78
d02b94ec313fe67bd20c1d7a232eff9f016802a9 1ca67859ecfe969360ec498a7f6258010e2bbe31 6d4fc71819b1e418a02c3b3dd345a57d6eaef719 49b7e64561776a1a0d44819e4cd4c14e843597a3
70fe7148f2cc0e946982e32248b1804a12fe785d 7e4bb04f32207cb4fb06a8acd97ee90d9756ff58 c8b19839ae371bd541f20b15c3a3cb82bfb6a6c6 fefdc6cad6df280b4f288200a219b5926650f404
6a93a30821f258c8a2ec0ba07a57c97bb7198aa1 c955f2c21923d0570c70bd5ae18b42ff652ecb0d a391cd2337087949ec93dd99b3c817a0c5b17a5f 6152991b7b8c24728fd8faaea4ad046f20e3db36
11cd52e4c1dee15577eccd6bad7fbbbd3482900e 0914c5151881c05c13bc90e401208661b4c585ae 55274c7a18e621bffc31bec5dcd176ebbeb85f74 4e376347a9a778c1e27c097e1b4719246d26868c
70b7c0f90c5444ee2b9548b7f40641968a46cced 0d8fadc55457614813343071a40a642a9221a13b 513358561e7ef8a5da4411a4e0d5fd8afca10314 a345ece26b2ed3a6bc40a98968e31dbb8662a7d0
5a2d7aff1d1bdde52e1922bf8de91dadbc50521f 3f6ecccb65fe9626ec8fc15646370e3774ab6b75 aad8b9dfc6227e62b1e8f6783d398dc1720ada49 5f5028e01f09537b64d48af0948bafb08a0ffb2f
dd7ba13331ca3a9d9fc612f989ea8accb2a00c97 1130c88e4c381ab2e70dd6d191ac1e3240a34dfd 7211ccf85ce966cab59d0af62b334ea39e9e71ff 9106c6a0542b7e67fb8df84a802d86c996b4cd30
0e54d2b040bc7ecabcb606e7b2fff7da3c71750f 5faa22b10b055441fdc0fe929d0b3de316a15c1e 483970af3cca462a7b43cdae93563c1736562c07 6e51d604728a6d3e752875b1e645e33a7c73b833
5957658ff8bf237565c12be948aa1787ca60b91c 8f4b3c9a7d6fabdac41ed1a0d07738ac71058d3a e830d7b8964b92703279e23203e7a0a164d0cce1 3db493eaeb9862812bce83cc71eb291662656e16
6f80de22de8085a40908d67ea622438a2dfe6e2b 7a9351c57b6e3c943acb4f38870ca273f34c4578 c9dcee478bd4e468efe4740a8e80757bfa48bd05 0379c6dd4060dd45b2098760251b0b8a23700cde
103ac82daf13da683f6251dc0c5008198fb2a402 5b0abe214ab7875562adee331deff0fe1912fe42 411ed5fbc0be25c5c03945ac4a29585cd91153b3 5ded0a69df8118fafa5af5d3648ceec68d783a87
21dc459fba0b1ea037cd221d35b928be1c26141a c11c720c554db80a89ffea960633429be61c6a10 fa46f613292093f28920a27b10fc00acb39981dd e15c06355cfd80a3773f68da66afc70eae0e82c1
c4f83b054ac69ea783f7f25c8aaab45d3eecb962 ca5abc227aa017b719927e32078aa0d89eea7365 ef618cb98e28bd3d8472210ea472489f61b2f41c 9ce546cdfee92918740f548fadd543e9b2be405a
7d9ea6549d5b86ef07b9fa2f1cbac52fc523df65 8f5b115402521ef03d5673c3842d13dd1c290cbf 9b6e5967c89d05acf5e27e6f4b480c30b7239688 c5bc115c0fad9acbe61adc89ec53a371e0ff8f5c
e162d03ebfa9a4448d67c5fdf74b39dfcff339f6 177a124cd9e3be63298b2d55513f00f60bb0f74d 2e7880e84c9f3d264a2399fef16bf74f7911e55e a054b279847052265d35fcc503d27be2c1c0ff93
2799ec8089c03b37a933b40372d0df6f974d3153 dce33cb6ad6ecd153a072d63d77b9131ec8183f3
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
    for t in CL_TICKS:
        out.append((CL_FACTORY, S_CLPOOL + ab + encode(["int24"], [t]), 0))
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
    for _ in range(BACK_CHUNKS):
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
    # まだ頼んでいない人・頼んでから長い人が先（同じなら借入の大きい順のまま）。12-27：試して駄目だった人も、最後に試した時刻で後ろへ回す（同じ 4 人が毎回の枠を埋めていた）。
    # 借入 × 健全度（取れる担保の目安）が HOT_MIN_USD 未満の人は、その後ろ
    tried = state["tried"] = {b: t for b, t in state.get("tried", {}).items() if b in bad_set}
    todo = sorted((x for x in bad if x[0] not in skip), key=lambda x: (x[1] * x[2] / 1e18 < HOT_MIN_USD, max(asked.get(x[0], [0])[0], tried.get(x[0], 0))))[:MAX_CANDIDATES]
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
            continue
        if pair is None or pair["amount"] <= 0:
            fail(res, "price_unreliable")
            skip[user], tried[user] = t0 + SKIP_FAIL_SEC, int(t0)      # 12-27：値段が一度取れないだけで 6 時間休ませない（順番は後ろへ）
            continue
        if min(pair["debt_usd"], pair["coll_usd"]) < MIN_DEBT_USD:
            blind = any(prices.get(p["asset"], 0) <= 0 for p in positions)      # 値段の無い資産がある → 小さく見えるだけかもしれない
            fail(res, "price_unreliable" if blind else "dust_skipped")
            skip[user], tried[user] = t0 + (SKIP_FAIL_SEC if blind else SKIP_DUST_SEC), int(t0)
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            pair, best = best_of(state, user, positions, prices, base_usd, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        if best or any(not k.startswith("rpc_") for k, _ in reverts):      # 通信の失敗・時間切れだけなら「試した」に数えない
            tried[user] = int(t0)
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
                 "chunk": state.get("chunk", LOG_CHUNK)},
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

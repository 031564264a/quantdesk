"""fb_liq_aave4_split_avax：fb_liq_aave4_avax（Avalanche の Aave V4 の清算）と同じ市場・同じ見張りで、担保を 2 つ以上の売り場に分けて売る形を試算する paper の単位。

作り手：Claude Opus 5.6（2026-12-25）。実資金なし・送信なし・鍵なし。**live/ は付けていない。ENABLED = False（止めて置いてある）。本番に出すかはオーナーが別に決める。**
まねた相手（受領書で確かめた、担保を分けて売った清算。同じ Spoke 0x435272ceff93a1e657e8abfdf0a13e95900a3a56）：
  0xa8fcef0f8959befccd10060df57e51fad3fb44cc（取引 0xff7d976ee6c30398f50a94d85b66e87eb58b6dbeb44de9d30f5ded0feb367db6）：BTC.b を 90%・10%、WAVAX を 80%・20% に分けた。+237.32 USDC
  0x1885c5dc0e04fa65efd4d54cfb17b044375b056a（取引 0x681f611aebce61e360a7503a3e73e69989b34fac79e0c20bf5e2016cbb00a12e）：BTC.b を 3 か所、WAVAX を 2 か所。+86.92 USDC
違い（fb_liq_aave4_avax と比べて）：売り場の一覧に、相手がいちばん使った池 0xf01449c0（前の単位は残高の順で外していた）と LFJ の Liquidity Book を入れた／分けて売る／
  自分の契約ではなく共有の実行契約（live/shared/Executor.sol。Avalanche にもう置かれているかは未確認。試算は仮の番地で行う）へ手順を渡す。見張り・数え方（「共通の直し 2026-12-25」）は 1 字も変えていない。
やること：割れた人について、(1) 清算で受け取る担保の量 (2) 池ごと・額ごとの売値 をまとめ読みで読み、(3) 1 刻みずつ高く売れる池へ配り、(4) 1 本の道と分けた道の良い方を、本番と同じ取引の eth_call で選ぶ。
使えない売り場：Uniswap v4（呼び返しの形が共有の実行契約に無い）。
期待値：清算が起きた日に、前の単位より 1 件あたりの利益が増える（数字は notes/fb/2026-12-25-aave4-split-sell.md。過去の状態での試算で、実現した額ではない）。ふだんは 0 件。
うまくいっている印：candidates の legs が 2 つ以上で result が sim_ok。
だめな印：清算が起きたのに sim_revert_swap・budget_cut が続く。
待っている出来事：値下がりの日（最後の大きい日は 12-05、12-06）。
割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import itertools
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = False             # サーバーが混んでいるので止めて置く。動かすときは True にする（実資金は動かない。live/ は無い）
NAME = "fb_liq_aave4_split_avax"
CHAIN = "avalanche"
RELAY = "http://127.0.0.1:8545/paper/avalanche"

# ---------- 市場ごとの設定（このクラウドの作業場からはチェーンを読めないので、起動のたびにオンチェーンで確かめる） ----------
SPOKE = "0x435272ceff93a1e657e8abfdf0a13e95900a3a56"      # Aave V4 の Spoke
LENDER = "0x794a61358D6845594F94dc1DB02A252b5b4814aD"     # Aave v3 の Pool（フラッシュローンを借りるだけ。手数料 0.05%）
EARNERS = ("0xa8fcef0f8959befccd10060df57e51fad3fb44cc", "0x6ebfb34731d9714afe453ff447bc9441b25e88c8",
           "0x22e8fc5c853fc2adcfcd584f432ac9ded955c7ee")
EVIDENCE_TX = "0xff7d976ee6c30398f50a94d85b66e87eb58b6dbeb44de9d30f5ded0feb367db6"
EVIDENCE_ASSETS = ("0x152b9d0fdc40c096757f570a51e494bd4b943e50", "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e")   # 相手の例の担保（BTC.b）・借入（USDC）
SEED_USERS = ()
UNIT_USD = 10 ** 8            # オラクルの目盛り（decimals() = 8、ドル建て）
DEBT_SCALE = 1e53             # getUserAccountData の借金の目盛り（担保は 1e26）
TARGET_HF = 1.24              # getLiquidationConfig の 1 つ目
BONUS, CF = 1.10, 0.83        # 取り分と担保の率のいちばん大きい値。返せる額を多めに見積もるために使う
WNATIVE = "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7"    # WAVAX（markets.json の native）
USDC = "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e"       # 稼ぎ手ノート（2026-12-17-avalanche-0x2c08916e.md）の表記で USDC
# 売り場（種類・1 つ目の通貨は、12-25 に池から読んだ）。相手が使った池と、その工場の同じ組の池のうち残高のあるもの。
# v3＝Uniswap v3 と同じ形の swap（Pharaoh・Uniswap・Algebra）、lb＝LFJ の Liquidity Book、v2＝LFJ の古い池（手数料 0.3%）
BTCB, USDT, WETHE = "0x152b9d0fdc40c096757f570a51e494bd4b943e50", "0x9702230a8ea53601f5cd2dc00fdbc13d4df4a8c7", "0x49d5c2bdffac6ce2bfdb6640f4f80f226bc10bab"
POOLS = (
    ("0x5ca009013f6b898d134b6798b336a4592f3b4af2", "v3", BTCB, WNATIVE), ("0x856b38bf1e2e367f747dd4d3951dda8a35f1bf60", "lb", WNATIVE, BTCB),
    ("0x2fd81391e30805cc7f2ec827013ce86dc591b806", "v2", BTCB, WNATIVE),
    ("0x2e587b9e7aa638d7eb7db5fe7447513bc4d0d28b", "v3", BTCB, USDC), ("0xcd4d8252854ac05d0f7c50f1b0718f5c51d189f2", "lb", BTCB, USDC),
    ("0xf01449c0ba930b6e2caca3def3ccbd7a3e589534", "v3", WNATIVE, USDC), ("0xfae3f424a0a47706811521e3ee268f00cfb5c45e", "v3", WNATIVE, USDC),
    ("0x8ac5707f8d4bde1d771d34c7afd81c3922b73379", "lb", WNATIVE, USDC), ("0xf4003f4efbe8691b60249e6afbd307abe7758adb", "v2", WNATIVE, USDC),
    ("0x41100c6d2c6920b10d12cd8d59c8a9aa2ef56fc7", "v3", WNATIVE, USDC), ("0x864d4e5ee7318e97483db7eb0912e09f161516ea", "lb", WNATIVE, USDC),
    ("0xff0855a9027f5f5c2bbacc4aac477afbeeefbea9", "v3", WETHE, WNATIVE), ("0x7b602f98d71715916e7c963f51bfebc754ade2d0", "v3", WETHE, WNATIVE),
    ("0xfe15c2695f1f920da45c30aae47d11de51007af9", "v2", WETHE, WNATIVE),
    ("0x859592a4a469610e573f96ef87a0e5565f9a94c8", "v3", USDC, USDT), ("0x804226ca4edb38e7ef56d16d16e92dc3223347a0", "v3", USDC, USDT),
    ("0x16888ee58e706c253b821eaa637ae9b2cfea255c", "lb", USDT, USDC), ("0x2823299af89285ff1a1abf58db37ce57006fef5d", "lb", USDT, USDC),
    ("0xbb4646a764358ee93c2a9c4a147d5aded527ab73", "v2", WNATIVE, USDT),
)
LEG_GAS = {"v3": 150_000, "lb": 250_000, "v2": 110_000}    # 1 か所ふえるごとのガスの見込み（道を絞るためだけ。純益は見積もり直した値で決める）
POINTS = (0.03, 0.08, 0.15, 0.25, 0.35, 0.45, 0.6, 0.75, 0.9, 1.0)    # 池ごとに売値を読む量（いちばん大きい量に対する割合）
GRID, D_STEPS, MAX_LEGS, PLANS_EACH, REFINE = 100, 40, 3, 3, 3      # 配る刻み・返す額の刻み・1 つの通貨を売る池の数の上限・確かめる候補の数・額を刻み直す回数
FLASH_FEE = 0.0005
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
ZERO = "0x" + "0" * 40
MIDS = (WNATIVE, USDC)                                    # 2 段のルートの中継に使う通貨
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
NATIVE_MIN_USD = 0.2         # ネイティブ（AVAX）の価格がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.0             # Avalanche（C チェーン）は L1 に載せる分が無い
HEAVY_SEC = 20            # 古いログのさかのぼりと全員の読み直しは 20 秒に 1 回。ほかの回は割れそうな人だけを見て速く回す（12-23：サーバーで 1 回 16〜26 秒かかっていた）
LOG_CHUNK = 5000             # 1 回の eth_getLogs の幅（断られたら半分にする）。Spoke のイベントは少ない（100 万ブロックで Borrow 200〜300 件）
FIRST_BLOCK = 89_000_000    # Spoke はこの後にできた（getReserveCount() が 89,000,000 では空、90,000,000 では 6。12-23 に公開ノードで読んだ）
BACK_LIMIT, BACK_MAX = FIRST_BLOCK, 100_000_000

DRY_ADDR = "0x00000000000000000000000000000000000fb4ad"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
HELPER = "0x00000000000000000000000000000000000fb5e1"      # 読み取り用の道具（QUOTER）を置く仮の番地

MARKET_TTL = 6 * 3600
MIN_CHUNK = 125
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 3            # 60 秒で約 75 ブロック進む（1 ブロック 0.8 秒）。1 回に最大 6,000 ブロックまで追いつく
BACK_CHUNKS = 20          # 古い側：1 回に最大 20 区間（HEAVY_BUDGET_SEC で切る）。12-23 13:35：4 区間だとサーバーで 10 回に 7.6 万ブロックしか進まず、そろうまで約 15 時間かかる見込みだった
FWD_START = 2000
MAX_BORROWERS = 12000     # 毎回読むのは割れそうな人（hot）だけ。全員は少しずつ順に読む
MC_CHUNK = 100
SWEEP_CHUNKS = 6           # 1 回に順に読む人数 ÷ MC_CHUNK（12,000 人なら約 10 分で 1 周）
HOT_HF = 1.10              # これより低い人を毎回読む
HOT_N = 400
HOT_MIN_USD = 50.0         # これより小さい借金の人は毎回の枠に入れない
MAX_CANDIDATES, MAX_PAIRS = 4, 3        # 1 回に試算する借り手の数と、1 人について試す（担保, 借入）の組の数
NO_PROFIT = 2 ** 255       # 届かない最低利益（まとめて試すとき）
PROBE_BATCH, PROBE_GAS = 8, 30_000_000       # 1 回の eth_call に入れる試算の数と、そのガスの上限
DUST_LEFT_USD = 1000.0    # 一部だけ返して残る借入がこれ未満になる額は、Spoke が断る（MustNotLeaveDust）
SIM_GAS = 8_000_000        # 試算の eth_call のガスの上限（無いと中継に断られて revert_no_data に化ける）
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない（相手の例は返済 2〜9.4 ドルで +0.02〜0.40 ドル）
HEAVY_BUDGET_SEC = 5      # さかのぼりに使う時間の上限（1 回）。越えたら残りは次の重い回に回す
# 前もって集めた借り手（2026-12-23 に公開ノードで Borrow のログの一部だけを読んだ）。範囲は抜けがあるので SEED_FROM・SEED_TO は 0 のまま＝さかのぼりは続ける
SEED_FROM, SEED_TO = 0, 0
SEED_HEX = """
0000087348027bb9826303c9519781e1affa7994 01447f3ca12bbc248e1fd35b82b6b223277390f4 03861eca21a348e6b2321784d317bb399831c5c2 03a4435cc81249e49f8e3b9488252042d89e5c83
03f937760438324e943c8a05e5bbc8f805ab4e4f 05f0447d59fe526e013fce42f51c152bb87dd835 069da71808f997816b84fed91d7b86d980f0d41a 0a4faddbe7bdcafb7a8899053d56361697999a2d
0b4ae6e962f7cfb42ca84354c1e539eead854d48 0bbad437c1a31562fbd3a598380db12a770fabbd 0c22b64fe04f3b989365f4cb1a5ab4e12ffcbfc8 0c2bc51deed8f51847309e1329ccfe6398b26656
0dd8ed25af82d012a199a7c18bd4c7d2effa5af4 0f4a26c95bf453fd2130eb566bc1349c5d81e46c 0ff7c2fdfbb0696576ff711dc61cb225428ca743 113f0d56eea6f7807d2d3470b0085b4f9828442b
122299770547e7485c2b53040f1fc3ae8295063e 13744e52648d4ac37cebc0bce4f4daf5c86ddf54 18188d40c61106153b5b2301393ef867b6404537 18cbdc2e666def38272886888f17ceb7063dc413
1c30050ecff62d56ea74574a393993b8ff2a36a5 1e53941c38bd304b88cf901c19bebaafc7b33c84 1ed0d484c0eaaf0c0030c54a4335171914d9dec2 234888e6dafdd64a3890bd2cd8e5558ce81a8e37
2384d2e8b0a1eb60359d73882a1c5bdaa921d895 26cf192e1e609f34ed6a7b9da21f4a046e088828 297ff4cd4a0c73a0a107a1dcbeb64a3dafa45173 2b0d7d2cec234b7fa1a46d2d107b56765de699b7
2c1861481a47baf9298a18a093e936d681d1af27 2c1b8264e4957856fed6400f53ca293988881621 2c38212d7c547cf1cd049607d673d26a274440f0 2df3a04b5e37867ca7e8703985186217f0067dd4
2e331a44a2777f7be7df8872dbba919cee69cf03 2e6ff37e730c004dd12b592156d9d26065a72cc4 2e729f02beb286a8e845a5abf1b59c537d72eb93 2edd4fe2f10b351ff5848a12abc7b304fb601f40
33f1bfe93b9914c79ac208f62aa1c652751d2761 34706b42127c8a1afaed140006765bf2f097904f 36dd7c6451fa62ec8705669aaa22a59a6d5fa96a 36fcacddcd9b36c30d66ecdba1624bfb92fa3c6c
37b84b579e6b2ef70f1abb87427d81ced7c87f4b 37e229da51d1c1e1bdf05e2c0d3e9493bfd33d6c 389f1bdce23fc2ea4ea627d583d72335d94836f0 3950f19a325226470844eefd90cc9497db4a84c5
39e909990ddbfd9e51637fee566f411d57148f1d 3b28975f88833469f7b4cfc334c642c6a0d9d8d6 3c42aaafe27f8fcd279a07bbaedb605ad6426c6f 4061d0f768c7ffdc8dbfd72a520861ddfdf3c106
40c31c08de8e9273c456aaef1484fbad874d0828 415b918c165e26516b0bcbed7930ac594ada0069 43fc364ac5a51ee6c8a44b6adb80606bbb7607d0 442d6a9d7b9cf3e1f756643e98e5b1ff55f378e1
46e37b4208a0cd7ea8283fa792857428a3bb17b0 476f2f863d84b861b14bdebcd143c2f5fc0e552c 47d0d279ffefac13f2f568d2fb60919326635575 4b2da9d5493eeb2ea055f16cbadf890e0f5814fb
4be03ae23675fbd324c6ac0b274d011a5905e8dc 4deb1937bd5a6be000e2c7832d525751f267b03e 4ea1a05b87d25f011585297eb85f0da6e79a43d6 4f9533c746feec11625eafa3bc3efd650254772e
501341f595ae91041a39400cbfde29fb6b744f52 514ddeb51375a30d6c85cf54724546331f8c349a 5219eff72c21c958fa52c3a3c27a064ffc7522a1 52ac47e220ff0008a4fa38bbb030a35ea2439ef6
55635736a692d234523360e4c3d0a8f19e483c20 55d50ff2be52d849aadb2f871a3e520747826cfc 578b82f428a6de4921d923055eb03eb94b5337ac 584940e4066d3bcf901461607828b84a52e931b5
58ea58212b66a33f566f2333bc5d398fa6f825d9 59ee829a9d6f3f1e3a7f63a153f9a384715c210f 5b4f246ab6cb098362f34dc50609cfb7a428d03a 5ba323cc3e4b01ded640fc78c8948dcfb8f298cd
5d978871521265975f167189a7a56a73b7143f33 5fe77169ee8a147ee63662160449c9bc84570f3b 62981107c8eea8dbf1f1f4ee9482d9453a0fb784 6449c62d5b099dfb1aa82038e841d55ff45f8676
647212cef697cb4bdb7f94c438dc4fb6ad7c015f 64ad0b57da8c2f95d874423dbbed88ab9db3cd44 65454aeca82a7d64aad2de96706490ab31009f4f 658e0f8a4644719944655b59201bc0c77af9c002
6751388518f07ad08bf70a31516954e2f4fbcc18 685f6bedd64bee8197c0d6d660611ddfa836472e 6a937e1f0c02903de88a40c848d452a9ec08c061 6adb61dd04a5473c7a940c980e513a685a4bab52
6f01231aeed1c59b730d03d5aecc8c13f30af83c 707ef25d4d67f92ac7f62804d391552370c4dd89 71b63f24b4c67471d9c212e390f1837bfb5245be 72d8b0c06aba185b6fa872fdaa1a4818629e8464
74245fbe682ef3c4470131992424b89392f7bbf7 756281ae56c3d51bcdb0f46518ba1d148282af18 76c268968c88349b9216019ee328a4b22ae28417 76d9869dbd21f1d4efb3402662c9431118080c7c
76fb90f4a63a45ae986674bfa5eebe00cddcdf92 778f09b0f5f4a2ae680c21769cb246a9c049fdd7 79633862ef50f0dd300151dee4ba1dfa8a10fae8 79fb9611a5f12e8821c958e7542ecfb2023ef1c9
7c1ff063d9b4541b230fab59d7c4ea57a5feb99d 7d0816a318d5a4a1c63b95833ddfc42a08065e0a 7d61daab40b0c265c4c8383844b57b0ca91d373c 7e33df05bb5f2ab54b4130c9e962924e4ed9f057
7ec7066364eafbd14de057e42a9691a6f16db9ab 7f9045c181b875f34e74031e6c0d25d257bdf422 807b755d5374769dd5282a05ebaca84ca70af607 80ff59441e24fe1a128322a06e9e9c731607f708
81c188d7e15faac3cfb2dec73ab5940b662f1030 81dc3f0b1ea5604a7ddb317efaa930741d703310 81e5a09fe2f97905caba72725df4d0ebfcf1d63f 82a83d3b3e89f1c626f1e105733394a6285723dc
86dd7aa83d1d1ef0a957137c6d4f5b8ada90f065 89d1eed6b3c57864258944c5c988dae10096fac0 8a5f414137587a0113c24917cd159a5bfc4193c0 8a7004172d75eeca4de644f7e212adf162cf8c03
8a8f4df5a326d68eeb5c753154b777806765387a 8b1fd2704a3356d5ec5427660faf56ab186da5b8 8d55eff552fe561bf88c15bfbdadfe059b865798 8d8bda55ed78035947597cb64f6aca72739f0580
8d9e32b22daeebc984644d11c3ce7f0d108f0d4a 8f659eae3cc7a9be678eceba6389fea9b894016d 8f9227300925d08706d4976a2130744a49ba2647 90a44827435abef40ebc041d5c91ff414a86f183
917331b3d4e9e9ccd45118afe5a994b776ca6bc5 9364c05567a7f8b61f9321312da719e7b6f2bc5a 9493627d44b0a086312047d7cf655548d96b90ec 94950be485289cba16fb372d5f49c8a9473493f1
95d78ee506c616e88adb7b6e4517f40c888d6b78 96027ffd9d3f3af8d0b0b4ecdfe3b37ccae93b6a 96737524ab3f151f3c5c963bd23441f90c5be00d 9674fc77a3f5773002877cae189a51ea89cc4316
973805c5d513822fad329d975c82934c91b15934 9ab35d86df5df2efc2fef6b49da3aac9d9f0ddfa 9ae45dadc289b25e8db6c506fe0f60e14bfb088c 9ee3871c347533d6870a6e7203890d12283760e5
9f8283e1864b13230c6638416cf6cc3e21d32245 a06d0e7219030e15a8c82db4aa569fb93a792fe0 a1636ad6427e586cf3f49a13b110fd4edf255e30 a3f632b2de17f22fbbbd004af16e3077cfff530b
a591d6d5b852d81e2ee803e7e93be2a373179ebc a75dde7d83e2f2ebc80dca175e51a8c332c1f979 a7d1303815fcffc97ec612ca06de672694cb440e a87cb885ee667466c9551deb4fbca0f0598b2fb4
a97941bd54a2c17ea1d37d06b754e05b62e1d93a a97cce04c3a2861ba8544527d385ae85d7266082 adda1d8c7dddd0939cad2225332a9daff97d7d08 ae93519e0da34603aced81fa972a2f5844cfa58e
aea8d56eaed622e77ea03890dd42933aa93f754e b1472dee0fd33adef9f8c9fc745f29521317cccb b15fda75abdc9b854f5040df042d9c4cf6cdafb9 b1cc0de56c7932fe7eb52e58ce16ebc15061d13a
b1d1c5f6f79f5df805b7ce7dc3ba15fbdc14f0cb b2eeea821e8eb68f1b461f7bb936ef9a3efce962 b4b00210dc551490b89465c00065ac932adff901 b55aeff5bf3f2476232f5800b9d2a8c79268e2e0
b6a83f27b9eca3811439c7b863321e0dad26ae58 b758ee178889307fdc2139ccae910902b4febdd0 b8d59d6ec996620a5a3008f2cf669d86721f7672 bc39333a155dca853c2bdae882112acee7ee4aaa
bccff07ab274dc2da07055ced983efd87323d30a bf2f577195eeb2f43e1031b8754616a65597a61f c014d4701b50db2c40ffd3c1c1924ee2bba5f21f c0264f33b7f2d12703fd3da1b9c2a87d922dcd08
c08dc76d06cc78caa25204baf832bfc4e10007b5 c2a11bd14bcb4ec4524576ba153248d228ad4d25 c65b76575af247457c88cb9615c4f97c2967199b c6d7f1454966ff9f113755b573999e66145c379a
c7132005148078bfae961cfc9f6d2bf79631a5c8 c782cf63c113836dc3d320b1376bfc2868376ee6 c78a7ccb4767d897c07822bf437a86005e97f13e c8a1fd741e6e63818e6d2a41dce07fa7f2cde72a
c983618c5154216370d777ed2c892bc8871256b8 cab8cbc983454d24a2f6261e09c788ca31175226 cab8f177981b674bf7557a87e9bd977f971e3695 d3d99ab6981587d5522854ca370726eef63a8e4d
d540753ad239d77a03450c01d2e5485e7161bdbe d5bb933ace175600eabb5475fa49156545f79a6e d6e4681e35d66ce0ca310e44988fc90089e80710 d7123df9b92f7dc8542fb8231d29ee052a8807d9
d720f40d0856892c66177d81c9d46d4ad8eb0006 d7ad196009fbe5c4210db626719af5439d43e5b9 d7be0f54f057e6362472c44401e97c328c86ce76 d7d005840e80926e6bfea9467ed811a56bd8a0d1
da5f0a4dfa505dfd8391bf1a5c655295930cecf4 da9484509767bacbf930d07e2741c5a65c7be3e7 db00ae79cd2c1c43a23958177f64469d23ccc79c dc038cff8e55416a5189e37f382879c19217a4cb
dc9126c0b25ed25e1f48e220f24f3d7ba743f6d7 dd0c052c75d077d25e44b6615f386b5ae1d325f1 e16609a91291dd45abfcd8555b6cb3800a86a4a8 e4963b9b590377d17673e2f45723353cec91e0b1
e5f43ba510d3ea0d7288ec9f10fce02a65eff4f7 e6afd924ce74f4a0bc71b127335c8b11fe69f494 e863f97da3601781f366711f5bbfe982f0c450da eb05e19b93df30c66481ef38b7e392dca21ba97e
ed0fec02f2eb794001fd4d84edc67b74a7b1e029 edddc164b3491d6b8b644548ec32d32319ed66bd f3a33b3d1e3d8cc6997337a38faf6e30f6f51e81 f47a93ba9d9cdc028a45840dd70eb189b0170e17
f4e5ef147d34432022734206c5bad6d61b63ecea f656be46ccbd1d99d0a44193625fdd660715b9f4 f672da8f97c1a1724903afb7f784b27930ce6098 f86913318c4e1946921d93c5a04afbd0f4453c93
fcccbd5502c8c5c7bbdddab0e7803ddbdeaa1e56 fdc1c098dda1d54648b509fe043677c72694c690 fe2e69090bcef6e115c75fc22778291cac959aa4 fe685f2aca66b745bfceea1c96437b4265d65bcf
ffbaa0de31cd06c0031682e6e991b2515e71192e ffec59f34e4d37ffad30e0d02f75725085970bfb
"""
STEP_BUDGET_SEC = 24
ASK_GAP, ASK_MAX, ONE_ASK = 60, 1000, True      # 同じ人がまだ割れていれば、この秒数ごとに依頼だけ出し直す（前の依頼が送られなかったときのため）
NEAR_HF = 1.003             # 割れる直前とみなす健全度（値段で動く市場）
GAS_FALLBACK = 1_200_000

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_LIQ = "0x" + kec(b"LiquidationCall(uint256,uint256,address,address,bool,uint256,uint256,(int256,int256,uint256),uint256,uint256,uint256)").hex()
T_BORROW = "0x" + kec(b"Borrow(uint256,address,address,uint256,uint256)").hex()      # topics = 資産の番号・呼んだ人・借り手
LOG_TOPICS = [T_BORROW, T_LIQ]
STEP = "(address,address,address,uint256,bytes)"            # 共有の実行契約の手順：呼ぶ先・呼び返してよい相手・残高を入れる通貨・入れる位置・中身
S_RUN = sel(f"run({STEP}[],address,uint256,address[])")
E_NOPROFIT, E_STEP, E_BAL = sel("NoProfit(uint256,uint256)"), sel("StepFailed(uint256,bytes)"), sel("Bal(uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_COUNT, S_RESERVE, S_ORACLE = sel("getReserveCount()"), sel("getReserve(uint256)"), sel("ORACLE()")
S_ACCOUNT, S_PRICE = sel("getUserAccountData(address)"), sel("getReservePrice(uint256)")
S_STATUS, S_SUPPLIED, S_DEBT = (sel(f + "(uint256,address)") for f in ("getUserReserveStatus", "getUserSuppliedAssets", "getUserTotalDebt"))
S_BALANCE = sel("balanceOf(address)")
# 契約のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    "0x" + sel("MustNotLeaveDust()").hex(): ("sim_revert_protocol", "MustNotLeaveDust"),
    "0x" + sel("HealthFactorNotBelowThreshold()").hex(): ("sim_revert_protocol", "HealthFactorNotBelowThreshold"),
    "0x" + E_NOPROFIT.hex(): ("sim_negative", "NoProfit"),
    "0x" + sel("TokenFailed(address)").hex(): ("sim_revert_protocol", "TokenFailed"),
    "0x" + sel("BadCaller()").hex(): ("sim_revert_protocol", "BadCaller"),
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


def call(to, data, frm=None, override=None, block="latest", gas=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if gas:
        tx["gas"] = hex(gas)
    if frm:
        tx["from"] = frm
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

def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）。12-18 P69（オーナー指示「P69 を直す」）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。
    試算の利益は超えない。前は半分だけで、通っても半分がガス代より少なければガス後マイナスになりえた。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))


def value_usd(amount, decimals, price, unit, base_usd):
    """オラクル価格（unit で割ると基準通貨）でドルにする。"""
    return amount / 10 ** decimals * price / unit * base_usd


def net_usd(profit_usd, gas, gas_price_wei, native_usd):
    """(ガス代のドル, 純益)。"""
    cost = gas * gas_price_wei / 1e18 * native_usd + L1_FEE_USD
    return cost, profit_usd - cost


def native_price(prices):
    n = prices.get(WNATIVE.lower(), 0) / UNIT_USD
    return n if NATIVE_MIN_USD < n < 100000 else 0.0


# ---------- 市場・借り手 ----------

def load_market(state, now):
    """Spoke から資産の番号・トークン・桁とオラクルを読む。読めなければ ValueError("market_config_bad")。"""
    if state.get("reserves") and now - state.get("market_t", 0) < MARKET_TTL:
        return
    head = multicall([(SPOKE, S_COUNT), (SPOKE, S_ORACLE)])
    if not all(ok and len(r) >= 32 for ok, r in head):
        raise ValueError("market_config_bad")
    n, oracle = word_int(head[0][1]), word_addr(head[1][1][:32])
    if not 0 < n <= 100 or oracle == ZERO:
        raise ValueError("market_config_bad")
    reserves = {}
    for i, (ok, r) in enumerate(multicall([(SPOKE, S_RESERVE + encode(["uint256"], [i])) for i in range(n)])):
        if ok and len(r) >= 128 and word_addr(r[:32]) != ZERO:       # (トークン, Hub, Hub の中の番号, 桁, …)
            reserves[str(i)] = {"asset": word_addr(r[:32]), "dec": word_int(r, 3)}
    if not reserves:
        raise ValueError("market_config_bad")
    state.update({"reserves": reserves, "oracle": oracle, "market_t": now})


def read_prices(state, block="latest"):
    """→ {トークン: ドルの値段（8 桁）}。Spoke のオラクルは資産の番号で聞く。"""
    ids = list(state["reserves"])
    if block != "latest" and READ.get("px"):      # 健全度と同じ呼び出しで、同じブロックの値を読んである
        return {state["reserves"][i]["asset"]: READ["px"].get(i, 0) for i in ids}
    res = multicall([(state["oracle"], S_PRICE + encode(["uint256"], [int(i)])) for i in ids], block)
    return {state["reserves"][i]["asset"]: (word_int(r) if ok and len(r) >= 32 else 0) for i, (ok, r) in zip(ids, res)}


def get_logs(frm, to):
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": SPOKE,
                                "topics": [LOG_TOPICS]}], 15) or []


def parse_logs(logs):
    """→ (借り手 {addr: block}, 清算 [{block, tx, liquidator, user, coll, debt（資産の番号）, amount}])"""
    borrowers, liqs = {}, []
    for lg in logs:
        t = lg.get("topics") or [""]
        if t[0] not in LOG_TOPICS or len(t) < 4:
            continue
        d, blk, b = bytes.fromhex((lg.get("data") or "0x")[2:]), int(lg["blockNumber"], 16), "0x" + t[3][-40:].lower()
        borrowers[b] = max(borrowers.get(b, 0), blk)
        if t[0] == T_LIQ and len(d) >= 96:
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "liquidator": word_addr(d[:32]), "user": b,
                         "coll": int(t[1], 16), "debt": int(t[2], 16), "amount": word_int(d, 2)})
    return borrowers, liqs


SCAN_SEC, RACE_SEC = 5, 15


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


def positions_of(state, user, block="latest"):
    rs, calls = state["reserves"], []
    for i in rs:
        calls += [(SPOKE, f + encode(["uint256", "address"], [int(i), user])) for f in (S_STATUS, S_SUPPLIED, S_DEBT)]
    res, out = multicall(calls, block), []
    if not all(ok and len(r) >= 32 for ok, r in res):
        raise RpcError({"message": "positions unreadable"})
    for k, (i, r) in enumerate(rs.items()):
        (_, st), (_, sup), (_, debt) = res[3 * k:3 * k + 3]
        coll = word_int(sup) if word_int(st) else 0          # 担保として使われていない預け入れは清算できない
        if coll or word_int(debt):
            out.append({"id": int(i), "asset": r["asset"], "dec": r["dec"], "coll": coll, "debt": word_int(debt)})
    return out


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


# ---------- 分けて売る試算（この単位だけ）----------
# 1) 池ごと・額ごとの売値をまとめて読む（quotes） 2) 池の組み合わせごとに「1 刻みずつ、いちばん高く売れる池へ」と配る（greedy・best_mix）
# 3) 返す額を 40 通り変えて、ガス代の見込みを引いた手残りがよい順に数通りだけ、本番と同じ取引で確かめる（probe）
# 売値は見積もりに使うだけ。利益の数字は、必ず取引ぜんぶの eth_call で読む。

def seq(sig, *args):
    ts = sig[sig.index("(") + 1:-1]
    return sel(sig) + (encode(ts.split(","), list(args)) if ts else b"")


def dry_override(owner=None):
    """共有の実行契約と、読み取り用の道具を、試算の間だけ仮の番地に置く（チェーンには何も置かない）。"""
    return {DRY_ADDR: {"code": RUNTIME.replace(DRY_OWNER[2:], (owner or DRY_OWNER)[2:].lower())}, HELPER: {"code": QUOTER}}


def executor():
    """このチェーンの共有の実行契約の番地（runner が RUNNER_CTX で渡す）。まだ分からなければ仮の番地（その依頼は送る直前の試算で落ちる）。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else DRY_ADDR


def batch(calls, reverts, block, deadline=None, size=24, owner=None):
    """state override つきのまとめ読み → [(成否, 中身)]。重すぎれば半分に割る。持ち時間を過ぎた分は (False, b"")。"""
    def part(cs):
        if deadline and time.time() > deadline:
            reverts.append(("budget_cut", "budget_cut"))
            return [(False, b"")] * len(cs)
        try:
            return list(decode(["(bool,bytes)[]"], call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, cs]), override=dry_override(owner), block=block, gas=PROBE_GAS))[0])
        except RpcError as e:
            if len(cs) > 1 and ("gas" in str(e).lower() or "timeout" in str(e).lower()):
                return part(cs[:len(cs) // 2]) + part(cs[len(cs) // 2:])
            reverts.append(classify_revert(e))
            return [(False, b"")] * len(cs)
    return [x for i in range(0, len(calls), size) for x in part(calls[i:i + size])]


def pools_between(a, b):
    return [(p, k, x) for p, k, x, y in POOLS if {x, y} == {a, b}]


def quotes(jobs, reverts, block, deadline):
    """[(池, 種類, 池の 1 つ目の通貨, 売る通貨, 買う通貨, 量)] → 受け取る量。全部は売れない池・答えない池は 0。"""
    calls = []
    for p, k, x, a, b, amt in jobs:
        calls.append((HELPER, seq("quote(address,bool,uint256)", p, a < b, amt)) if k == "v3" else
                     (HELPER, seq("quoteLB(address,bool,uint256)", p, x == a, amt)) if k == "lb" else (p, seq("getReserves()")))
    out = []
    for (p, k, x, a, b, amt), (ok, r) in zip(jobs, batch(calls, reverts, block, deadline)):
        if not ok or len(r) < 64:
            out.append(0)
        elif k == "v2":
            i, o = (word_int(r), word_int(r, 1)) if a < b else (word_int(r, 1), word_int(r))
            out.append(amt * 997 * o // (i * 1000 + amt * 997) if i else 0)
        else:                            # (売れた量, 受け取る量)。全部は売れない → 0
            out.append(word_int(r, 1) if word_int(r) == amt else 0)
    return out


def curve(outs):
    """点（POINTS）の売値 → 0〜GRID の刻みの曲線。売れない額からは 0（＝使わない）。"""
    xs, ys, c, j = [0] + [p * GRID for p in POINTS], [0] + list(outs), [], 0
    for i in range(GRID + 1):
        while j < len(xs) - 2 and xs[j + 1] < i:
            j += 1
        c.append(ys[j] + (ys[j + 1] - ys[j]) * (i - xs[j]) / (xs[j + 1] - xs[j]) if ys[j + 1] >= ys[j] else 0)
    return c


def at(c, i):
    if i <= 0:
        return 0
    k = int(i)
    return c[GRID] if i >= GRID else c[k] + (c[k + 1] - c[k]) * (i - k)


def greedy(cs):
    n, tot, al = [0] * len(cs), [0.0], [None]
    for _ in range(GRID):
        g, i = max((c[n[i] + 1] - c[n[i]], i) for i, c in enumerate(cs))
        n[i] += 1
        tot.append(tot[-1] + g)
        al.append(tuple(n))
    return tot, al


def best_mix(edges, most):
    """edges：[(名前, 曲線, 1 本ふえるときのガス代)]。most 本までの全部の組み合わせから、額ごとのいちばんよい配り方 → [(値, [(名前, 割合)])]。"""
    best = [(0, [])] * (GRID + 1)
    for k in range(1, most + 1):
        for sub in itertools.combinations(edges, k):
            if all(e[0][1:2] == ("v2",) for e in sub):      # 12-27：v2 だけでは最後の「残り全部」を売れず、spread が後で全部捨てる。ここで外して次に良い組を残す
                continue
            tot, al = greedy([e[1] for e in sub]) if k > 1 else (sub[0][1], None)
            cost = sum(e[2] for e in sub)
            for i in range(1, GRID + 1):
                a = al[i] if al else (i,)
                if tot[i] - cost > best[i][0] and min(a):
                    best[i] = (tot[i] - cost, [(e[0], x / i) for e, x in zip(sub, a)])
    return best


def sell_steps(pool, kind, first, a, b, amt, out, last, me):
    """a を amt だけ（last なら今ある全部を）1 つの池で売る手順。LB と v2 は、先に送ってから swap を呼ぶ（呼び返しは無い）。"""
    if kind == "v3":
        return [(pool, pool, a if last else ZERO, 68 if last else 0,
                 seq("swap(address,bool,int256,uint160,bytes)", me, a < b, amt, SQRT_MIN if a < b else SQRT_MAX, b""))]
    move = (a, ZERO, a if last else ZERO, 36 if last else 0, seq("transfer(address,uint256)", pool, amt))
    return [move, (pool, ZERO, ZERO, 0, seq("swap(bool,address)", first == a, me) if kind == "lb" else
                   seq("swap(uint256,uint256,address,bytes)", 0 if a < b else out, out if a < b else 0, me, b""))]


def run_data(pair, user, amount, legs, min_profit, me=None, tail=None):
    """共有の実行契約の run(...)：Aave v3 で借りる →（承認 → 清算 → 承認を 0 に → 担保を分けて売る）→ 返す → 残りを owner へ。"""
    me = me or DRY_ADDR
    inner = [(pair["debt"], ZERO, ZERO, 0, seq("approve(address,uint256)", SPOKE, amount)),
             (SPOKE, ZERO, ZERO, 0, seq("liquidationCall(uint256,uint256,address,uint256,bool)", pair["coll_id"], pair["debt_id"], user, amount, False)),
             (pair["debt"], ZERO, ZERO, 0, seq("approve(address,uint256)", SPOKE, 0))]
    for leg in legs:
        inner += sell_steps(*leg, me)
    if tail:
        inner.append(tail)
    flash = (LENDER, LENDER, ZERO, 0, seq("flashLoanSimple(address,address,uint256,bytes,uint16)", me, pair["debt"], amount, encode([STEP + "[]"], [inner]), 0))
    sweep = [t for t in dict.fromkeys(x[3] for x in legs) if t != pair["debt"]]
    return S_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [[flash], pair["debt"], min_profit, sweep])


def why_of(r):
    """手順の失敗 → 理由。StepFailed(番号, 中身) は中を見る（貸し手は中身をそのまま返す）。"""
    path = []
    while r[:4] == E_STEP and len(r) >= 100:
        i, r = decode(["uint256", "bytes"], r[4:])
        path.append(i)
    kind, name = classify_revert(RpcError({"message": "execution reverted", "data": "0x" + bytes(r).hex()}))
    if len(path) > 1 and path[1] >= 3:
        return "sim_revert_swap", f"sell{path[1]}:{name}"
    return ("sim_revert_swap", "RepayShort") if len(path) == 1 else (kind, name)


def seized_curve(pair, user, reverts, block, deadline):
    """返す額の割合 → 受け取る担保の量（清算まで動かして、契約の残高を読む）。"""
    fr = (0.05, 0.25, 0.5, 0.75, 1.0) if pair["debt_usd"] >= 2 * DUST_LEFT_USD else (1.0,)
    tail = (HELPER, ZERO, ZERO, 0, seq("balanceOut(address)", pair["coll"]))
    out = [(0.0, 0)]
    for f, (_, r) in zip(fr, batch([(DRY_ADDR, run_data(pair, user, int(pair["amount"] * f), [], 1, tail=tail)) for f in fr], reverts, block, deadline, owner=MULTICALL3)):
        i = bytes(r).find(E_BAL)
        if i >= 0 and word_int(r[i + 4:]) > 0:
            out.append((f, word_int(r[i + 4:])))
        elif r:
            reverts.append(why_of(bytes(r)))
    return out if len(out) > 1 else []


def make_plans(state, pair, seized, gas_price, native_usd, reverts, block, deadline):
    """→ ([(本数の上限, 返す額, 売り方)], 額を変えて作り直す関数)。売り方：[(池, 種類, 1 つ目の通貨, 売る, 買う, 量, 受け取る見込み, 全部か)]"""
    debt, coll, prices = pair["debt"], pair["coll"], state["prices"]
    amounts = [pair["amount"]] if len(seized) == 2 and seized[1][0] == 1.0 else [pair["amount"] * n // D_STEPS for n in range(1, D_STEPS + 1)]
    if coll == debt:
        return [(1, amounts[-1], [])], None
    dec = {r["asset"]: r["dec"] for r in state["reserves"].values()}
    usd1 = {t: prices[t] / UNIT_USD / 10 ** dec[t] for t in dec if prices.get(t)}
    nodes = [coll] + [t for t in MIDS if t not in (coll, debt) and t in usd1]
    order = nodes + [debt]
    top = max(c for _, c in seized) * usd1[coll] * 1.03
    full = {t: max(1, int(top / usd1[t])) for t in order}
    edges = [(p, k, x, a, b) for i, a in enumerate(nodes) for b in order[i + 1:] for p, k, x in pools_between(a, b)]
    got = quotes([(*e, max(1, int(full[e[3]] * f))) for e in edges for f in POINTS], reverts, block, deadline)
    n, curves = len(POINTS), {}
    for i, e in enumerate(edges):
        if any(got[i * n:(i + 1) * n]):
            curves[e] = curve(got[i * n:(i + 1) * n])
    leg_cost = {k: g * gas_price / 1e18 * native_usd / usd1[debt] for k, g in LEG_GAS.items()}
    plans, mixes = [], {}
    for most in (1, MAX_LEGS):                    # 1 本の道と、分けた道。どちらも後で本番と同じ取引で比べるので、1 本より悪くはならない
        mix, value = {}, {debt: [full[debt] * i / GRID for i in range(GRID + 1)]}
        for t in reversed(nodes):
            es = []
            for t2 in order[order.index(t) + 1:]:
                cs = [(e, c, leg_cost[e[1]]) for e, c in curves.items() if (e[3], e[4]) == (t, t2)]
                if t2 == debt:
                    es += cs
                elif cs:                          # 途中の通貨を通る道は、まとめて 1 つの売り場とみなす
                    m = best_mix([(e, c, g * full[t2] / full[debt]) for e, c, g in cs], most)
                    es.append((("via", m), [at(value[t2], v * GRID / full[t2]) for v, _ in m], 0))
            mix[t] = best_mix(es, 1 if most == 1 else 3)
            value[t] = [v for v, _ in mix[t]]
        mixes[most], rows = mix, []
        for amount in amounts:
            legs, out = spread(amount / pair["amount"], seized, nodes, mix, curves, full, debt)
            if legs:
                rows.append((out - amount * (1 + FLASH_FEE) - sum(leg_cost[x[1]] for x in legs), amount, legs))
        rows.sort(key=lambda r: -r[0])
        keep = []
        for r in rows:                            # よい額と、離れた額を合わせて数通り
            if all(abs(r[1] - k[1]) > pair["amount"] * 0.04 for k in keep):
                keep.append(r)
        plans += [(most, amount, legs) for _, amount, legs in keep[:PLANS_EACH]]
    if not plans:
        reverts.append(("sim_revert_route", "no_pool"))
    return plans, None if len(amounts) == 1 else lambda most, amount: spread(amount / pair["amount"], seized, nodes, mixes[most], curves, full, debt)[0]


def spread(f, seized, nodes, mix, curves, full, debt):
    """返す額の割合 f のときの売り方。→ (手順, 借りた通貨の見込み)"""
    for (f0, c0), (f1, c1) in zip(seized, seized[1:]):
        if f <= f1 + 1e-9:
            coll = int(c0 + (c1 - c0) * (f - f0) / (f1 - f0))
            break
    else:
        return [], 0
    have, legs = {nodes[0]: coll}, []
    for t in nodes:
        x = have.get(t, 0)
        if x <= 0:
            continue
        slot = lambda amt: min(GRID, max(1, round(amt * GRID / full[t])))  # noqa: B023,E731
        parts = []
        for name, share in mix[t][slot(x)][1]:
            parts += [(e, share * s) for e, s in name[1][slot(x * share)][1]] if name[0] == "via" else [(name, share)]
        if not parts:
            return [], 0
        parts.sort(key=lambda p: (p[0][1] != "v2", p[1]))      # v2 は受け取る量を先に決めるので最初。いちばん大きい池が最後に「残り全部」を売る
        if parts[-1][0][1] == "v2":
            return [], 0
        left = x
        for n, (e, share) in enumerate(parts):
            end = n == len(parts) - 1
            amt = left if end else int(x * share)
            left -= amt
            out = int(at(curves[e], amt * GRID / full[t]) * 0.9995)
            if amt <= 0 or out <= 0:
                return [], 0
            legs.append((*e, amt, out, end))
            have[e[4]] = have.get(e[4], 0) + out
    return legs, have.get(debt, 0)


def probe(pair, user, plans, reverts, block, deadline=None):
    """本番と同じ取引をまとめて試す（届かない最低利益を渡し、NoProfit(実際の利益, …) から読む）。→ [{route, amount, profit, data}]"""
    out = []
    for (most, amount, legs), (_, r) in zip(plans, batch([(DRY_ADDR, run_data(pair, user, x, legs, NO_PROFIT)) for _, x, legs in plans], reverts, block, deadline, PROBE_BATCH, MULTICALL3)):
        if bytes(r[:4]) == E_NOPROFIT and len(r) >= 68:
            if word_int(r[4:]) > 0:
                out.append({"most": most, "route": legs, "amount": amount, "profit": word_int(r[4:]), "data": run_data(pair, user, amount, legs, 1)})
            else:
                reverts.append(("sim_negative", "NoProfit"))
        elif r:
            reverts.append(why_of(bytes(r)))
    return out


# ---------- この入口だけの試算 ----------

def pairs_of(positions, prices):
    """借り手の建玉から（担保, 借入）の組。清算できる大きさ（小さい方のドル）の大きい順に MAX_PAIRS 組。
    positions：[{"id", "asset", "dec", "coll", "debt"}]"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), UNIT_USD, 1.0)  # noqa: E731
    out = [{"coll": c["asset"], "debt": d["asset"], "coll_id": c["id"], "debt_id": d["id"], "amount": d["debt"], "debt_dec": d["dec"],
            "debt_usd": round(val(d, "debt"), 6), "coll_usd": round(val(c, "coll"), 6)}
           for c in positions if c["coll"] > 0 and prices.get(c["asset"], 0) > 0 for d in positions if d["debt"] > 0 and prices.get(d["asset"], 0) > 0]
    return sorted(out, key=lambda p: (-min(p["debt_usd"], p["coll_usd"]), -p["debt_usd"] - p["coll_usd"]))[:MAX_PAIRS]


def cap_amount(pair, total_debt_usd, hf, target_hf=TARGET_HF, bonus=BONUS):
    """借りる額を、健全度が目標（getLiquidationConfig）に戻るのに要る額の少し上に切り詰める（全額を借りると、使わない分にも手数料がかかる）。
    残りが 1,000 ドル未満になるなら全額にする。全額は、送るまでの利息の分だけ少し多くする（Spoke は要る分しか引き取らない）。"""
    room = target_hf - bonus * CF
    need = min(total_debt_usd * (target_hf - hf) / room * 1.02 if room > 0 else pair["debt_usd"], pair["coll_usd"])     # 担保の額より多くは返せない
    full = pair["amount"] + pair["amount"] // 1000 + 1
    if need >= pair["debt_usd"] - DUST_LEFT_USD * 1.05:
        return {**pair, "amount": full}
    k = need / pair["debt_usd"]
    return {**pair, "amount": int(pair["amount"] * k), "debt_usd": round(need, 6)}


def simulate(state, user, pair, deadline, reverts, block, gas_price, native_usd):
    seized = seized_curve(pair, user, reverts, block, deadline)
    if not seized:
        return []
    plans, remake = make_plans(state, pair, seized, gas_price, native_usd, reverts, block, deadline)
    got = probe(pair, user, plans, reverts, block, deadline)
    for _ in range(REFINE if got and remake else 0):      # いちばん良かった額の前後を刻み直す（売値は点の間を線でつないだ見積もりなので、良い額が少しずれる）
        g = max(got, key=lambda x: x["profit"])
        near = [g["amount"] + pair["amount"] * k // 80 for k in (-8, -5, -2, -1, 1, 2, 5, 8)]
        more = [(g["most"], x, remake(g["most"], x)) for x in near if 0 < x <= pair["amount"]]
        got += probe(pair, user, [p for p in more if p[2]], reverts, block, deadline)
        if abs(max(got, key=lambda x: x["profit"])["amount"] - g["amount"]) < pair["amount"] * 0.05:
            break                        # 端の額が良かったときだけ、もう 1 回
    return got


def evaluate(state, user, debt_usd, hf, now, deadline, reverts, block, gas_price, native_usd):
    """（担保, 借入）の組 × 売り方 × 額から、ガス代を引いた純益がいちばん多いもの。→ (記録に残す中身, 最良)。試すものが無ければ (理由, None)。"""
    prices, t = state["prices"], state.get("terms") or {}
    pos = positions_of(state, user, block)
    blank = any(prices.get(p["asset"], 0) <= 0 for p in pos)      # 12-27：持っている資産の値段が欠けた回は「売れない」「塵」と決めず、次の回に聞き直す
    pairs, cands = pairs_of(pos, prices), []
    if not pairs:
        return "price_unreliable" if blank else "not_sellable", None
    for n, pair in enumerate(pairs):
        if min(pair["debt_usd"], pair["coll_usd"]) < MIN_DEBT_USD:
            if n == 0:
                return "price_unreliable" if blank else "dust_skipped", None
            break
        if n and time.time() > deadline:
            break
        pair = pairs[n] = cap_amount(pair, debt_usd, hf, t.get("target_hf") or TARGET_HF, bonus_of(state, pair["coll_id"], BONUS))
        cands += [{**g, "pair": pair, "usd": value_usd(g["profit"], pair["debt_dec"], prices[pair["debt"]], UNIT_USD, 1.0)}
                  for g in simulate(state, user, pair, deadline, reverts, block, gas_price, native_usd)]
    best = pick_net(cands, gas_price, native_usd, block)
    if best:                             # まとめ読みで比べた後、本番と同じ取引 1 本で確かめる（最低利益＝読んだ利益。1 でも足りなければ取り消される）
        try:
            call(DRY_ADDR, run_data(best["pair"], user, best["amount"], best["route"], best["profit"]), frm=DRY_OWNER, override=dry_override(), block=block, gas=SIM_GAS)
        except RpcError as e:
            reverts[:] = [why_of(bytes.fromhex(e.data[2:])) if e.data else classify_revert(e)]
            best = None
    p = best["pair"] if best else pairs[0]
    return {**{k: p[k] for k in ("coll", "debt", "debt_usd", "coll_usd")}, **({"legs": [[x[0], x[1], str(x[5])] for x in best["route"]]} if best else {})}, best


def ask_data(best, user, min_profit):
    return run_data(best["pair"], user, best["amount"], best["route"], min_profit, executor())


def prepare(state, block):
    """試算の前の読み取り。→ ガスの通貨の値段（ドル）"""
    state["prices"] = read_prices(state, block)
    return native_price(state["prices"])


def extras(state):
    return {"evidence_assets_listed": [a for a in EVIDENCE_ASSETS if a in {r["asset"] for r in state["reserves"].values()}], "pools": len(POOLS),
            "executor_known": executor() != DRY_ADDR}


# ===== 共通の直し 2026-12-25 ここから（fb_liq_aave4_* の 8 本に同じ文を写してある。import はしない。ずれは tests/test_fb_liq_aave4_common_1225.py が見る） =====
# 決まり：1 回の中の読み取りは全部同じブロック（head）で聞く／読めなかった人は「前と同じ」ではなく「未確認」／試算を休む長さは失敗の理由で決める
NEAR_SEC, NEAR_GAP = 20, 2.0       # もうすぐ割れる人がいる回だけ、この秒数の間、新しいブロックごとに見直す（runner が毎ブロック動かす単位では使わない）
PX_MOVE = 0.01                     # 値段がこれ以上動いたら、全員を読み直す
PROFIT_BIG = 10.0                  # 「純益 10 ドル以上」の線
MIN_RETRY_SEC = 10                 # 一時的でない失敗の後、条件が動いても最低これだけは空ける
GAS_STEPS = (0.01, 0.1, 1.0, 10.0)      # ガス代（ドル）の分け方
COVER_OK, COVER_SEC = 0.995, 3600  # 知っている借金 ÷ 入口の借金。これより少なければ、さかのぼりの下限をさらに下げる
MAX_GAS_CHECKS = 3                 # 1 人について、ガスを見積もって比べる道の数
# 失敗の理由 → (最初に休む秒数, いちばん長く休む秒数)。続けて同じ理由なら 2 倍ずつ。下の retry_ok の条件（借金・健全度・ガス代の動き）があれば待たない
RETRY = {"rpc": (0, 60), "budget_cut": (0, 30), "gas_unverified": (0, 60), "price_unreliable": (0, 60), "sim_revert_protocol": (15, 300),
         "sim_revert_swap": (30, 600), "sim_negative": (30, 600), "sim_revert_route": (600, 3600), "not_sellable": (600, 3600), "dust_skipped": (3600, 6 * 3600)}
BACK_REST_SEC, BACK_MIN_CHUNK, CHUNK_REGROW, BUSY_BACK_SEC = 150, 500, 20, 120      # 古い側が断られたら休む秒数・狭める下限・この回数読めたら幅を 2 倍に戻す・忙しい間の間隔
S_ALL_DEBT, S_LIQ_CONFIG = sel("getReserveTotalDebt(uint256)"), sel("getLiquidationConfig()")
S_BONUS, S_PREMIUM = sel("getLiquidationBonus(uint256,address,uint256)"), sel("FLASHLOAN_PREMIUM_TOTAL()")
READ = {}                          # この回に、head のブロックで読めた人（回の始めに空にする）


def rpc(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    pinned = method in ("eth_call", "eth_estimateGas") and len(params) > 1 and str(params[1]).startswith("0x")
    for n in range(2):
        try:
            r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
        except requests.exceptions.ConnectionError:
            time.sleep(0.2)          # 中継の接続切れは 1 回だけ新しい接続でやり直す
            r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
        j = r.json()
        if "error" not in j:
            return j["result"]
        e = RpcError(j["error"])
        if n or not pinned or e.data or rpc_kind(e) != "rpc_lag":
            raise e
        time.sleep(0.4)              # 答えた先がまだこのブロックを持っていない：1 回だけ待って聞き直す


def account_of(ret):
    """getUserAccountData の戻り値（7 語：危険度・担保の率の平均・健全度 1e18・担保のドル 1e26・借金のドル 1e53・担保の数・借金の数）→ (借金のドル, 健全度)。借金なしは None。"""
    debt = word_int(ret, 4)
    return (debt / 1e53, min(word_int(ret, 2) / 1e18, 1e9)) if debt > 0 else None


def read_accounts(bs, block="latest"):
    """→ {addr: (借金のドル, 健全度) か None}。読めなかった人は入らない。"""
    rows = multicall([(SPOKE, S_ACCOUNT + encode(["address"], [b])) for b in bs], block)
    return {b: account_of(ret) for b, (ok, ret) in zip(bs, rows) if ok and len(ret) >= 224}


def last_read(v):
    """借り手の控え [借金, 健全度, 読んだ時刻] の時刻。前の版の控え（時刻なし）は 0。"""
    return v[2] if v and len(v) > 2 else 0


def watch_list(state):
    """毎回読む人：割れそうな人（健全度の低い順）と、割れている小口（試算する大きさ以上）、結果を見届けていない人。"""
    seen = state.get("acct", {})
    hot = sorted((b for b, v in seen.items() if v and v[1] < HOT_HF and (v[0] >= HOT_MIN_USD or (v[1] < 1 and v[0] >= MIN_DEBT_USD))), key=lambda b: seen[b][1])
    state["hot_over"] = max(0, len(hot) - HOT_N)          # 毎回の枠に入らない人数。その人たちは順番の読み直しで読む（捨てない）
    now, moved = time.time(), state.get("px_move_t", 0)   # 1.03 以上の人が割れるには値段が 3% 動く必要がある：ふだんは 15 秒おき、値段が 1% 動いたらすぐ
    hot = [b for b in hot[:HOT_N] if seen[b][1] < 1.03 or now - last_read(seen[b]) >= 15 or last_read(seen[b]) < moved]
    return list(dict.fromkeys([b for b in list(state.get("episodes", {})) + list(state.get("watch", {})) if b in state.get("borrowers", {})] + hot))


def due_sec(v):
    """読み直すまでの秒数。割れるまで遠い人ほど長い（新しく借りた人・値段が動いた時はすぐ）。"""
    if v[0] < MIN_DEBT_USD:
        return 1800
    return 0 if v[1] < HOT_HF else 60 if v[1] < 1.25 else 180 if v[1] < 2 else 600


def due_accounts(state, now, n, hot=()):
    """順番に読み直す人（多くて n 人）：まだ読んでいない人 → 期限の来た人（健全度の低い順） → 借金の無い人を少しずつ。"""
    known, seen = state.get("borrowers", {}), state.get("acct", {})
    if n <= 0:
        return []
    out = [b for b in known if b not in seen][:n]
    moved = state.get("px_move_t", 0)
    late = [b for b, v in seen.items() if v and b not in hot and (now - last_read(v) >= due_sec(v) or last_read(v) < moved)]
    out += sorted(late, key=lambda b: seen[b][1])[:n - len(out)]
    idle = [b for b, v in seen.items() if not v]
    k = min(len(idle), n - len(out), max(1, n // 10))      # 借金の無い人は、次に借りた時に Borrow のログで分かる
    if k > 0:
        at = state.get("sweep_at", 0) % len(idle)
        state["sweep_at"] = at + k
        out += idle[at:at + k]
    return out


def note_prices(state, rows, now):
    """入口のオラクルの値段（生の値）を覚え、基準から PX_MOVE 以上動いたら全員の読み直しを始める。オラクルが答えない資産は 0（試算に使わない）。"""
    px = {i: word_int(r) if ok and len(r) >= 32 else 0 for i, (ok, r) in zip(state["reserves"], rows)}
    READ["px"], ref = px, state.get("px_ref") or {}
    moved = set(ref) != set(px) or any(p and ref[i] and abs(p / ref[i] - 1) >= PX_MOVE for i, p in px.items())
    if moved and ref:
        state["px_move_t"], state["heavy_t"] = int(now), 0
    # 12-27：欠けた資産の基準は前のまま残し、基準の無い資産は読めた値で埋める（前は 0 が基準に入り、戻った後の値動きに気づけなかった）
    state["px_ref"] = {i: (p if moved or not ref.get(i) else ref[i]) or ref.get(i, 0) for i, p in px.items()}


def unhealthy(state, res, block="latest"):
    """健全度 < 1 の借り手 [(addr, 借金のドル, 健全度)]（借金が大きい順）。**この回に block で読めた人だけ**を返す。
    読めなかった人の前の値は、割れたとも戻ったとも扱わない（READ["ok"] に入らない）。値段も同じ呼び出しで読む。"""
    known, seen, now = state.setdefault("borrowers", {}), state.setdefault("acct", {}), time.time()
    for b in [b for b in seen if b not in known]:
        seen.pop(b)
    ok_set = READ.setdefault("ok", set())
    hot = watch_list(state)
    due = due_accounts(state, now, SWEEP_CHUNKS * MC_CHUNK if state.get("heavy", True) else 0, set(hot))
    order = [b for b in dict.fromkeys(hot + due) if b not in ok_set]
    n_hot, i, tries, bad_reads = sum(1 for b in hot if b not in ok_set), 0, 0, 0
    ask_px = [] if READ.get("px") else [(state["oracle"], S_PRICE + encode(["uint256"], [int(k)])) for k in state["reserves"]]
    room = -(len(order) + len(ask_px)) % MC_CHUNK      # 最後のまとめ読みの空きには、読んだのがいちばん古い人を入れる（呼び出しの数は増えない）
    if room:
        inside = ok_set | set(order)
        order += sorted((b for b, v in seen.items() if v and b not in inside), key=lambda b: last_read(seen[b]))[:room]
    while i < len(order) or ask_px:
        if i >= n_hot and i and time.time() - now > HEAVY_BUDGET_SEC:      # 割れそうな人は必ず、残りは時間のある分だけ
            break
        part = order[i:i + max(1, MC_CHUNK - len(ask_px))]
        try:
            rows = multicall(ask_px + [(SPOKE, S_ACCOUNT + encode(["address"], [b])) for b in part], block)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "accounts:" + str(e)[:120])
            tries += 1
            if tries > 1 or i >= n_hot:
                break
            continue                     # 割れそうな人の分は 1 回だけ聞き直す
        if ask_px:
            note_prices(state, rows[:len(ask_px)], now)
            rows, ask_px = rows[len(ask_px):], []
            if state.get("px_move_t") == int(now):            # 値段が動いた：割れそうな人は次の回を待たずに読む
                inside = set(order) | ok_set
                extra = [b for b in watch_list(state) if b not in inside]
                order[i + len(part):i + len(part)] = extra
                n_hot += len(extra)
        for b, (ok, ret) in zip(part, rows):
            if ok and len(ret) >= 224:
                v = account_of(ret)
                seen[b] = [*v, int(now)] if v else None
                ok_set.add(b)
            else:
                bad_reads += 1
        i += len(part)
    live = {b: v for b, v in seen.items() if v}
    near = sorted((v[1], b) for b, v in live.items() if v[0] >= HOT_MIN_USD and v[1] >= 1)[:3]
    res.update({"hot": len(hot), "hot_over": state.get("hot_over", 0), "hot_unread": sum(1 for b in hot if b not in ok_set), "read_failed": bad_reads,
                "accounts_known": len(seen), "with_debt": len(live), "debt_total_usd": round(sum(v[0] for v in live.values())), "heavy": state.get("heavy", True),
                "nearest": [{"user": b, "hf": round(h, 5), "debt_usd": round(live[b][0], 2)} for h, b in near],
                "oldest_read_sec": int(now - min((last_read(v) for v in live.values()), default=now))})
    return sorted(((b, seen[b][0], seen[b][1]) for b in ok_set if seen.get(b) and 0 < seen[b][1] < 1), key=lambda x: -x[1])


# ---------- ログ（新しい側と、古い側のさかのぼり） ----------

def heavy_due(state):
    """重い読み取り（さかのぼり・全員の読み直し）をしてよい回か。1 回の step に 1 度だけ呼ぶ。"""
    now = time.time()
    state["heavy"] = now - state.get("heavy_t", 0) >= HEAVY_SEC
    if state["heavy"]:
        state["heavy_t"] = now
    return state["heavy"]


def scan(state, head, res, busy=False):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす）。→ 新しい側の清算の一覧。
    busy（割れた人・割れる直前の人がいる）の間は、古い側は BUSY_BACK_SEC に 1 回だけ＝過去のログ読みで見張りを止めない。"""
    known = state.setdefault("borrowers", {})
    for b in globals().get("SEED_USERS", ()):
        known.setdefault(b.lower(), 0)
    tip = max(0, head - LOG_LAG)
    if "fwd" not in state:
        state["fwd"] = max(0, tip - FWD_START)
        state["back"] = state["fwd"]
        state["back_floor"] = min(state["fwd"], max(0, tip - BACK_MAX))
    if BACK_LIMIT < state["fwd"]:
        state["back_floor"] = max(state["back_floor"], BACK_LIMIT)
    if "SEED_HEX" in globals():
        apply_seed(state, known)
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    fresh = []

    def shrink(e, where):
        k = rpc_kind(e)
        fail(res, k, where + ":" + str(e)[:120])
        state["back_ok"] = 0
        if k == "rpc_range":
            state["chunk"] = max(MIN_CHUNK, chunk // 2)
        elif where == "logs_back":
            state["back_rest"] = time.time() + BACK_REST_SEC
            state["chunk"] = max(BACK_MIN_CHUNK, chunk // 2)     # 古いログは 100 ブロックずつに割られる。幅が広いほど途中の 1 回の断りで全部やり直しになる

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
        touch(state, b)
        fresh += liqs
        state["fwd"] = to + 1
    back_t = time.time()
    heavy = heavy_due(state)          # 休んでいる間も、全員の健全度の読み直しは続ける
    go = heavy and back_t >= state.get("back_rest", 0) and (not busy or back_t - state.get("back_t", 0) >= BUSY_BACK_SEC)
    for _ in range(BACK_CHUNKS if go else 0):
        if time.time() - back_t > HEAVY_BUDGET_SEC:
            break
        to = state["back"] - 1
        frm = max(state["back_floor"], to - chunk + 1)
        if to < frm:
            break
        state["back_t"] = back_t
        try:
            b, _liqs = parse_logs(get_logs(frm, to))
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_back")
            break
        for k, v in b.items():
            known.setdefault(k, v)
        state["back"] = frm
        state["back_ok"] = state.get("back_ok", 0) + 1
        if chunk < LOG_CHUNK and state["back_ok"] >= CHUNK_REGROW:
            chunk = state["chunk"] = min(LOG_CHUNK, chunk * 2)
            state["back_ok"] = 0
    trim_borrowers(state)
    return fresh


# ---------- 失敗の後、いつ試し直すか ----------

def hold(state, user, kind, now, debt, hf, gas_price):
    """試算が通らなかった人を休ませる。理由・そのときの借金・健全度・ガス代を覚え、どれかが動けば待たずに試す（retry_ok）。"""
    old, k = state["skip"].get(user), "rpc" if kind.startswith("rpc_") else kind
    n = min(old["n"] + 1, 12) if isinstance(old, dict) and old.get("k") == k else 1
    first, top = RETRY.get(k, (30, 300))
    wait = min(top, first * 2 ** (n - 1)) if first else (0 if n <= 3 else min(top, 5 * 2 ** (n - 4)))      # 一時的な失敗は 3 回まで続けて試す
    state["skip"][user] = {"k": k, "n": n, "t": now, "until": now + wait, "debt": debt, "hf": hf, "gp": gas_price}


def retry_ok(rec, now, debt, hf, gas_price):
    """もう試してよいか。塵は借金が 1.5 倍になった時、ほかは借金 1%・健全度 0.0005 の動き、赤字だった人はガス代が 2 割下がった時も。"""
    if not isinstance(rec, dict) or now >= rec["until"]:
        return True
    if now - rec["t"] < MIN_RETRY_SEC:   # 値段が動き続ける間、毎ブロック全部の道を試し直さない
        return False
    if rec["k"] == "dust_skipped":
        return debt >= 1.5 * rec["debt"]
    return abs(debt - rec["debt"]) > 0.01 * rec["debt"] or abs(hf - rec["hf"]) >= 0.0005 or (rec["k"] == "sim_negative" and 0 < gas_price <= 0.8 * rec["gp"])


def pick_todo(state, bad, now, gas_price):
    """この回に試す人。休んでいる人を除き、いちばん長く試していない人から（同じなら借金の大きい順）＝人数の上限で後ろの人がずっと試されないことを無くす。"""
    skip = state.setdefault("skip", {})
    for b in [b for b, r in skip.items() if not isinstance(r, dict) or b not in state.get("borrowers", {}) or (b in READ["ok"] and b not in {x[0] for x in bad})]:
        skip.pop(b)                      # 前の版の控え・割れていないと確かめた人。読めなかった人の控えは残す
    tried = {b: t for b, t in state.get("tried", {}).items() if b in state.get("watch", {})}
    asked = state.get("asked", {}) if now - (state.get("ask_last") or ["", 0])[1] >= 70 else {}      # 送る係が次の 1 本を受け取れる回は、依頼が届いた数の少ない人から
    got = lambda b: asked[b][1] if isinstance(asked.get(b), (list, tuple)) else 0  # noqa: E731
    ready = sorted((x for x in bad if x[1] >= MIN_DEBT_USD and retry_ok(skip.get(x[0]), now, x[1], x[2], gas_price)), key=lambda x: (got(x[0]), tried.get(x[0], 0), -x[1]))
    state["tried"] = tried
    return ready[:MAX_CANDIDATES], len(ready)


# ---------- 割れてから終わるまでの記録（見つけた・試算が通った・実行できると確かめた・自分が取った を分けて数える） ----------

def count(state, key, n=1):
    cum = state.setdefault("stages", {})
    cum[key] = round(cum.get(key, 0) + n, 6)


def open_watch(state, bad, head, now):
    """割れているのを初めて見た人を記録する（同じ人は、割れていないと確かめるまで 1 回）。"""
    watch = state.setdefault("watch", {})
    for b, debt, _hf in bad:
        if debt < MIN_DEBT_USD:          # 塵は試算しないので、見つけた数にも入れない
            continue
        if b not in watch:
            watch[b] = {"b": head, "t": int(now), "s": []}
            count(state, "detected")
        watch[b].pop("gone", None)


def note_stage(state, user, stage, net=None, gas_usd=None):
    """1 人の 1 回の機会につき、段ごとに 1 回だけ数える。stage：negative・sim_positive・gas_unverified・executable。"""
    w = state.get("watch", {}).get(user)
    if w is None or stage in w["s"]:
        return False
    w["s"].append(stage)
    count(state, stage)
    if gas_usd is not None and stage in ("negative", "executable"):
        name = next((f"<{g:g}" for g in GAS_STEPS if gas_usd < g), f">={GAS_STEPS[-1]:g}")
        row = state.setdefault("by_gas_usd", {}).setdefault(name, {"negative": 0, "positive": 0, "net_ge10": 0})
        row["positive" if stage == "executable" else "negative"] += 1
        if stage == "executable" and net >= PROFIT_BIG:
            row["net_ge10"] += 1
            count(state, "net_ge10")
    return True


def close_watch(state, bad, head):
    """終わった機会を閉じる。閉じるのは「割れていない・借金が無い」と**読めた**人だけで、そのブロックまでのログを読んでから（他人の清算との見比べが先）。
    読めなかった人（未確認）は開いたまま＝次に読めた時に、同じ機会をもう一度プラスと数えない。→ 未確認の人数"""
    watch, eps, bad_set, unread = state.setdefault("watch", {}), state.setdefault("episodes", {}), {x[0] for x in bad}, 0
    for b in list(dict.fromkeys(list(watch) + list(eps))):
        if b in bad_set:
            continue
        if b not in state.get("borrowers", {}):
            watch.pop(b, None), eps.pop(b, None)
        elif b not in READ["ok"]:
            unread += 1
        elif state.get("fwd", 0) > watch.setdefault(b, {"b": head, "t": 0, "s": []}).setdefault("gone", head):
            watch.pop(b), eps.pop(b, None)
            count(state, "closed")
    return unread


def judge_races(state, fresh, known_before, res):
    """他人の清算と見比べる。CLAUDE.md 3 の won_race（先に出せていたか）は「実行できると確かめた試算が、相手のブロックより前にあった」数で、**取れた数ではない**。
    取れた数は landed（清算した人が自分の契約）。段ごとの数は stages：first_seen（割れたのを先に見ていた）・first_sim（先に試算が通っていた）・first_executable・landed。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps, watch, by = state.setdefault("episodes", {}), state.setdefault("watch", {}), state.setdefault("liquidators", {})
    ctx = globals().get("RUNNER_CTX") or {}
    own = {str(a).lower() for k in ("contracts", "executors") for c, a in (ctx.get(k) or {}).items() if c == CHAIN}
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep, w = eps.get(lq["user"]), watch.get(lq["user"])
        count(state, "liquidations")
        if lq["liquidator"].lower() in own:
            count(state, "landed")
            eps.pop(lq["user"], None)
            continue
        if w and lq["block"] > w["b"]:
            count(state, "first_seen")
            if "sim_positive" in w["s"] and lq["block"] > w.get("sim_b", w["b"]):      # sim_b：最初に黒字と出たブロック。12-27：前は見つけたブロックだけを比べ、清算の後に通った試算も「先」に数えた
                count(state, "first_sim")
        if ep and lq["block"] > ep["block"]:
            race["won_race"] += 1
            count(state, "first_executable")
            state.setdefault("won", []).append({"user": lq["user"], "our_block": ep["block"], "their_block": lq["block"],
                                               "their_tx": lq["tx"], "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"]})
            state["won"] = state["won"][-10:]
            eps.pop(lq["user"], None)
        elif lq["user"] in known_before:
            race["lost_race"] += 1
            fail(res, "race_lost")
        else:
            race["unknown"] += 1
        if w:                            # 清算の後もまだ割れていれば、次からは別の機会として数える
            w.update({"b": max(w["b"], lq["block"]), "s": w["s"] if w.get("sim_b", 0) > lq["block"] else []})
    if len(by) > 200:
        state["liquidators"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:100])
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race


# ---------- ガスと純益 ----------

def gas_of(data, block="latest"):
    """→ (ガス, 出所)。出所：estimate（見積もれた）・call_cap（見積もりは断られたが、このガスの上限の eth_call は通った＝多くてもこれだけ）・
    unverified（どちらも確かめられない＝実行できるか未確認。プラスに数えない・依頼も出さない）。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, block, dry_override()]), 16), "estimate"
    except Exception:  # noqa: BLE001
        pass
    for g in (GAS_FALLBACK, 2 * GAS_FALLBACK):
        try:
            call(DRY_ADDR, data, frm=DRY_OWNER, override=dry_override(), block=block, gas=g)
            return g, "call_cap"
        except RpcError as e:
            if rpc_kind(e) == "rpc_lag" or "capacity" in str(e):
                break
        except Exception:  # noqa: BLE001
            break
    return GAS_FALLBACK, "unverified"


def pick_net(cands, gas_price, native_usd, block="latest"):
    """通った試算（"usd"＝ガスの前の利益、"data"）から、**ガス代を引いた純益**がいちばん多いもの。
    ガスの前の利益が、いまの一番の純益より小さい道は、ガス代が 0 でも勝てないので見積もらない。"""
    best = None
    for g in sorted(cands, key=lambda g: -g["usd"])[:MAX_GAS_CHECKS]:
        if best and best["gas_src"] != "unverified" and g["usd"] <= best["net"]:
            break
        gas, src = gas_of(g["data"], block)
        cost, net = net_usd(g["usd"], gas, gas_price, native_usd)
        if best is None or (src != "unverified", net) > (best["gas_src"] != "unverified", best["net"]):
            best = {**g, "gas": gas, "gas_src": src, "cost": cost, "net": net}
    return best


# ---------- オンチェーンの値の確かめ・借り手の網羅率 ----------

def load_terms(state, res, now):
    """清算の目標の健全度・取り分・フラッシュローンの手数料を入口と貸し手から読む（市場の設定と同じ 6 時間ごと）。読めなければ前の値か、ファイルに書いた値を使う。"""
    if now - (state.get("terms") or {}).get("t", 0) >= MARKET_TTL:
        try:
            ids, lender = list(state["reserves"]), globals().get("LENDER") or globals().get("AAVE") or ZERO
            rows = multicall([(SPOKE, S_LIQ_CONFIG), (lender, S_PREMIUM)] + [
                (SPOKE, S_BONUS + encode(["uint256", "address", "uint256"], [int(i), ZERO, 9 * 10 ** 17])) for i in ids])
            if rows[0][0] and len(rows[0][1]) >= 96:
                state["terms"] = {"t": int(now), "target_hf": word_int(rows[0][1]) / 1e18, "max_bonus_hf": word_int(rows[0][1], 1) / 1e18,
                                  "flash_fee_bps": word_int(rows[1][1]) if rows[1][0] and len(rows[1][1]) >= 32 else None,
                                  "bonus": {i: word_int(r) / 1e4 for i, (ok, r) in zip(ids, rows[2:]) if ok and len(r) >= 32}}
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "terms:" + str(e)[:120])
    t = res["terms"] = dict(state.get("terms") or {})
    if t:                                # ファイルに書いた値とのずれ（試算は読んだ値を使う）
        top = globals().get("MAX_BONUS") or globals().get("BONUS") or 0
        t["differs"] = [k for k, bad in (("target_hf", "TARGET_HF" in globals() and abs(t["target_hf"] - TARGET_HF) > 1e-9),
                                         ("bonus", max(t["bonus"].values(), default=0) > top + 1e-9), ("flash_fee", t["flash_fee_bps"] not in (None, 5))) if bad]


def bonus_of(state, reserve_id, default):
    """この担保の取り分（健全度 0.9 のときの上限）。読めていなければファイルに書いた値。"""
    return (state.get("terms") or {}).get("bonus", {}).get(str(reserve_id)) or default


def check_coverage(state, res, now, block="latest"):
    """知っている借り手の借金の合計 ÷ 入口の借金の合計。さかのぼりが下限まで終わっても足りなければ、下限を BACK_LIMIT（入口ができる前のブロック）へ向けて下げる。"""
    c = state.get("coverage") or {}
    short = c.get("known", 1) < COVER_OK and state.get("back", 0) <= state.get("back_floor", 0) and state.get("back_floor", 0) > BACK_LIMIT
    if (short or now - c.get("t", 0) >= COVER_SEC) and READ.get("px"):
        ids = list(state["reserves"])
        try:
            rows = multicall([(SPOKE, S_ALL_DEBT + encode(["uint256"], [int(i)])) for i in ids], block)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "coverage:" + str(e)[:120])
            rows = []
        if rows and all(ok and len(r) >= 32 for ok, r in rows):
            if any(word_int(r) and not READ["px"][i] for i, (_, r) in zip(ids, rows)):      # 12-27：借金のある資産の値段が欠けた回は決めない（分母が小さくなり、足りているように見えた）。5 分後に聞き直す
                state["coverage"] = {**c, "t": int(now) - COVER_SEC + 300}
                return
            total = sum(word_int(r) / 10 ** state["reserves"][i]["dec"] * READ["px"][i] / 1e8 for i, (_, r) in zip(ids, rows))
            known = sum(v[0] for v in state.get("acct", {}).values() if v)
            c = state["coverage"] = {"t": int(now), "debt_onchain_usd": round(total), "known": round(known / total, 4) if total > 0 else 1.0}
            unread = any(b not in state["acct"] for b in state.get("borrowers", {}))
            if c["known"] < COVER_OK and not unread and state.get("back", 0) <= state.get("back_floor", 0) > BACK_LIMIT:
                state["back_floor"] = max(BACK_LIMIT, state["back_floor"] - BACK_MAX)


def trim_borrowers(state):
    """人数の上限を超えたら、借金の無いと分かっている人だけを古い順に外す（また借りればログで戻る）。借金のある人・まだ読んでいない人は外さない。"""
    known, seen = state["borrowers"], state.get("acct", {})
    over = len(known) - MAX_BORROWERS
    if over > 0:
        for b in sorted((b for b in known if b in seen and not seen[b]), key=lambda b: known[b])[:over]:
            known.pop(b)


def touch(state, users):
    """新しいログに出た人：控えの健全度は古い。すぐ読み直す。"""
    seen = state.get("acct", {})
    for b in users:
        if seen.get(b):
            seen[b] = [*seen[b][:2], 0]
        else:
            seen.pop(b, None)


def near_users(state):
    """割れる直前の人（健全度 1 以上 NEAR_HF 未満、試算する大きさ以上）。"""
    return [b for b, v in state.get("acct", {}).items() if v and v[0] >= MIN_DEBT_USD and 1 <= v[1] < NEAR_HF][:MC_CHUNK]


def follow_near(state, res, t0):
    """割れる直前の人がいる回だけ、NEAR_SEC の間、新しいブロックごとにその人だけを読む（1 ブロック 2 呼び出し）。割れたら同じ回の中ですぐ試算する。
    runner が毎ブロック動かす単位（本番に置いたもの。RUNNER_CTX がある）は、次の回がすぐ来るので使わない。"""
    again = res.pop("again", 0)
    if globals().get("RUNNER_CTX") or res.get("intents"):
        return
    if again:                            # 順番の読み直しで、割れている人が新しく見つかった：次の回（30 秒後）まで待たない
        _step(state, res)
        res.pop("again", 0)
        return
    last = res.get("head", 0)
    while time.time() - t0 < NEAR_SEC and near_users(state):
        time.sleep(NEAR_GAP)
        try:
            head = int(rpc("eth_blockNumber", []), 16)
            if head <= last:
                continue
            last, users = head, near_users(state)
            rows = read_accounts(users, hex(head))
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "near:" + str(e)[:120])
            return
        res["near_polls"] = res.get("near_polls", 0) + 1
        for b, v in rows.items():
            state["acct"][b] = [*v, int(time.time())] if v else None
        if any(v and 0 < v[1] < 1 for v in rows.values()):
            res["near_hits"] = res.get("near_hits", 0) + 1
            _step(state, res)
            res.pop("again", 0)
            return


# ---------- 1 回 ----------

def ask_ok(state, eps, user, now):
    """この借り手の依頼を（もう一度）出すか。割れたままで試算がプラスの間だけ、ASK_GAP 秒ごとに ASK_MAX 回まで（送る係が捨てた依頼を出し直すため）。
    送る直前の試算・閉じ込めの確認・間隔・金額の上限は送る係が今までどおり守る。"""
    asked = state.setdefault("asked", {})
    for u in [u for u in asked if u not in eps or not isinstance(asked[u], (list, tuple))]:      # 終わった機会（と、初めて見る機会）は数え直す
        asked.pop(u)
    t, n = asked.get(user, (0, 0))
    who, at = state.get("ask_last") or ("", 0)
    late = who == user or now - at >= 70             # 送る係は 60 秒に 1 本（10 秒は、この回の長さと受け渡しの分）。別の人の依頼の直後に出した分は捨てられるので、回数に数えない
    if len(eps) > 1 and (now - at < 70 if who == user else 55 <= now - at < 70):
        return False                                 # ほかにも待っている人がいる：同じ人の出し直しと、送る係の枠が空く境目では出さない（いつも同じ人が枠に当たるのを防ぐ）
    if n >= ASK_MAX or (now - t < ASK_GAP and (who == user or not late)):
        return False
    if late:
        state["ask_last"] = [user, int(now)]
    asked[user] = [int(now), n + (1 if late else 0)]
    return True


def _step(state, res):
    t0 = time.time()
    READ.clear()
    head = int(rpc("eth_blockNumber", []), 16)
    block = hex(head)                    # この回の健全度・値段・残高・試算・ガスの見積もりは全部このブロックで読む
    try:
        load_market(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "Spoke の番号・オラクルが読めない")
        res["errors"] += 1
        return
    first, known_before = "fwd" not in state, set(state.get("borrowers", {}))
    fresh = scan(state, head, res) if first else []
    race = judge_races(state, fresh, known_before, res)
    if not first:
        state["heavy"] = False          # 全員の読み直しは、下のログ読みの後だけ（割れた人の試算を先に）
    bad = unhealthy(state, res, block)
    open_watch(state, bad, head, t0)
    eps = state.setdefault("episodes", {})
    native_usd, gas_price = 0.0, int(rpc("eth_gasPrice", []), 16) if bad else 0
    todo, ready = pick_todo(state, bad, t0, gas_price)
    if todo:
        native_usd = prepare(state, block)
    cands, revert_detail, positive_now = [], {}, 0
    deadline = max(t0 + STEP_BUDGET_SEC, time.time() + 14)      # 試算の持ち時間は、読み終わってから 14 秒は取る
    for user, debt_usd, hf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        rest = lambda kind: hold(state, user, kind, t0, debt_usd, hf, gas_price)  # noqa: B023,E731
        state["tried"][user] = round(t0, 3)
        if native_usd < NATIVE_MIN_USD:
            fail(res, "price_unreliable", "ガスの通貨の値段が取れない")
            continue
        reverts = []
        try:
            info, best = evaluate(state, user, debt_usd, hf, t0, deadline, reverts, block, gas_price, native_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            rest(rpc_kind(e))
            continue
        if isinstance(info, str):       # 塵・売れる担保か返せる借金が無い
            fail(res, info)
            rest(info)
            continue
        res["opportunities"] += 1
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        c = {"user": user, "hf": round(hf, 5), **info, "block": head}
        cands.append(c)
        if best is None:
            kinds = [k for k, _ in reverts] or ["sim_revert_protocol"]
            c["result"] = max(set(kinds), key=kinds.count)
            fail(res, c["result"])
            rest(next((k for k in kinds if k.startswith("rpc_") or k == "budget_cut"), c["result"]))      # 最後まで試せていないなら、すぐ試し直す
            continue
        net, cost = best["net"], best["cost"]
        c.update({"result": "sim_ok", "hops": len(best["route"]), "amount": str(best["amount"]), "profit_usd": round(best["usd"], 6),
                  "gas": best["gas"], "gas_src": best["gas_src"], "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        if net <= 0:
            fail(res, "sim_negative")
            note_stage(state, user, "negative", net, cost)
            rest("sim_negative")
            continue
        if note_stage(state, user, "sim_positive"):
            state["watch"][user]["sim_b"] = head
        if best["gas_src"] == "unverified":      # 実行できるか未確認：プラスに数えない・依頼も出さない・すぐ試し直す
            c["result"] = "gas_unverified"
            fail(res, "gas_unverified")
            note_stage(state, user, "gas_unverified")
            rest("gas_unverified")
            continue
        note_stage(state, user, "executable", net, cost)
        state["skip"].pop(user, None)
        positive_now += 1
        new = user not in eps           # 同じ借り手の同じ機会は 1 回だけ数える
        if ask_ok(state, eps, user, t0):
            # 本番の依頼。送り先は送る係（live の固定のプログラム）がデプロイした契約に決まる。minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル",
                                                  "data": "0x" + ask_data(best, user, min_profit_floor(best["profit"], best["usd"], cost)).hex()})
        if new:
            eps[user] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        if ONE_ASK and res.get("intents"):
            break                       # 残りの人の試算を待たずに送る係へ渡す（残りは次の回が先に見る）
    dust = sum(1 for x in bad if x[1] < MIN_DEBT_USD)
    if dust:
        fail(res, "dust_skipped")
    if not todo:
        fail(res, "no_opportunity")
    if not first and t0 - state.get("scan_t", 0) >= (RACE_SEC if todo else SCAN_SEC):
        state["scan_t"], known_before = t0, set(state.get("borrowers", {}))
        fresh = scan(state, head, res, busy=bool(todo or near_users(state)))
        race = judge_races(state, fresh, known_before, res)
        if state.get("heavy"):
            seen_bad = {x[0] for x in bad}
            bad = unhealthy(state, res, block)          # 順番の読み直し（この回に読んだ人は聞き直さない）
            open_watch(state, bad, head, t0)
            res["again"] = sum(1 for x in bad if x[0] not in seen_bad and x[1] >= MIN_DEBT_USD)
            if "forecast" in globals():
                try:
                    forecast(state, res, time.time())
                except Exception as e:  # noqa: BLE001  見込みは記録だけ。失敗しても清算の見張りは止めない
                    res["timed_error"] = str(e)[:120]
            if not todo:
                load_terms(state, res, t0)
                check_coverage(state, res, t0, block)
    unread = close_watch(state, bad, head)
    span = max(1, state.get("fwd", 0) - BACK_LIMIT)
    by = state.get("liquidators", {})
    res.update({
        "head": head, "reserves": len(state["reserves"]), "borrowers": len(state.get("borrowers", {})),
        "unhealthy_accounts": len(bad), "dust_accounts": dust, "skipped_accounts": len(bad) - ready, "waiting_candidates": ready - len(todo), "unverified_open": unread,
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"), "chunk": state.get("chunk", LOG_CHUNK)},
        "logs_done": round(1 - min(1, max(0, state.get("back", 0) - BACK_LIMIT) / span), 4), "coverage": state.get("coverage"),
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"), "won_examples": state.get("won", [])[-3:],
        "stages": state.get("stages", {}), "by_gas_usd": state.get("by_gas_usd", {}),
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5], "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        # いまもプラスか確かめられない人がいる回は None ＝ runner が「続いた・消えた」のどちらにも数えない
        "sim_positive_now": positive_now if all(b in READ["ok"] for b in eps) else None, "open_episodes": len(eps), "candidates": cands[:5], "revert_detail": revert_detail,
        "native_usd": round(native_usd, 4), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2), **extras(state),
    })


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    t0 = time.time()
    try:
        _step(state, res)
        follow_near(state, res, t0)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        k = rpc_kind(e)
        res["fail_kind"][k] = res["fail_kind"].get(k, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res
# ===== 共通の直し 2026-12-25 ここまで =====


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）と、試算だけに使う読み取りの道具
# contracts/test/Quoter.sol のもの。tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e181565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e11614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e1906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e116146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e183610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e183610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
QUOTER = "0x608060405234801561000f575f80fd5b506004361061003f575f3560e01c80632a70132e1461007d578063343afba5146100905780634e84fe9a146100bc575b5f8061004f604460043684610371565b81019061005c9190610398565b915091505f82136100735761007181836100cf565b005b61007182826100cf565b61007161008b3660046103d3565b610100565b6100a361009e3660046103f3565b610182565b6040805192835260208301919091520160405180910390f35b6100a36100ca3660046103f3565b6102c7565b816100d982610447565b604051632851485560e21b8152600481019290925260248201526044015b60405180910390fd5b6040516370a0823160e01b81523360048201526001600160a01b038216906370a0823190602401602060405180830381865afa158015610142573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906101669190610461565b6040516304cbc68360e41b81526004016100f791815260200190565b5f80846001600160a01b031663128acb086216e360308787896101b95773fffd8963efd1fc6a506488495d951d5263988d256101c0565b6401000276a45b60405160e087901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f8887f193505050508015610246575060408051601f3d908101601f1916820190925261024391810190610478565b60015b6102bc573d808015610273576040519150601f19603f3d011682016040523d82523d5f602084013e610278565b606091505b50805160441480156102a25750632851485560e21b6102968261049a565b6001600160e01b031916145b156102b65760248101519250604481015191505b506102bf565b50505b935093915050565b604051631cee6cdf60e31b81526001600160801b038216600482015282151560248201525f9081906001600160a01b0386169063e77366f8906216e360906044016060604051808303818786fa93505050508015610342575060408051601f3d908101601f1916820190925261033f918101906104e7565b60015b156102bf5761035a6001600160801b03841687610527565b9450506001600160801b0316915050935093915050565b5f808585111561037f575f80fd5b8386111561038b575f80fd5b5050820193919092039150565b5f80604083850312156103a9575f80fd5b50508035926020909101359150565b80356001600160a01b03811681146103ce575f80fd5b919050565b5f602082840312156103e3575f80fd5b6103ec826103b8565b9392505050565b5f805f60608486031215610405575f80fd5b61040e846103b8565b925060208401358015158114610422575f80fd5b929592945050506040919091013590565b634e487b7160e01b5f52601160045260245ffd5b5f600160ff1b820161045b5761045b610433565b505f0390565b5f60208284031215610471575f80fd5b5051919050565b5f8060408385031215610489575f80fd5b505080516020909101519092909150565b805160208201516001600160e01b031980821692919060048310156104c95780818460040360031b1b83161693505b505050919050565b80516001600160801b03811681146103ce575f80fd5b5f805f606084860312156104f9575f80fd5b610502846104d1565b9250610510602085016104d1565b915061051e604085016104d1565b90509250925092565b8181038181111561053a5761053a610433565b9291505056fea26469706673582212207e8c68c5c29f5d0b487ad934d207cf00f45633796fed99be80bcf00d7bed7ca464736f6c63430008180033"

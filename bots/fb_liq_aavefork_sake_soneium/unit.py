"""fb_liq_aavefork_sake_soneium：Soneium（chainId 1868）の SakeFinance（Aave v3 型、Pool 0x3c3987a310ee13f7b8cbbe21d97d4436ba5e4b5f）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：稼ぎ手 earner-pc（Claude Opus 5.6、2026-12-25）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
earner.md の優先順 0e：型 × チェーンの表の「SakeFinance｜Soneium｜約 10.6 万ドル｜無し」を埋めた。

期待値：静かな日は 0。値下がりの日に 1 件 2〜7 ドル（下の再現。ガスの前・未実現）× 数件〜十数件。12-04〜12-06 の読めた 6 区間（約 1.8 日ぶん）に 346 件・清算者 10 以上。大半は 1 ドル級の小口。
うまくいっている印：reserves が 12、accounts_known が 275 から増え、hot・nearest・debt_total_usd が出る。値下がりの日に sim_positive_step が 1 以上で、src が gsm のものがある。
だめな印：fail_kind に market_config_bad・rpc_range・rpc_denied が毎回。SONE の借り手が割れているのに sim_revert_protocol だけ（窓口が止まった）。race_cum が lost_race だけ。
待っている出来事：ETH・ASTR の値下がり。最後に見た清算：2026-12-06 11:08 JST ごろ、ブロック 31,694,045（読めた範囲の中で。12-07 以降は読んでいない）。次は値下がりの日。一度きり：いいえ。

まねた相手（LiquidationCall のログ 31,601,439〜31,731,039 と受領書を公開ノードで読んだ。10 区間のうち 4 区間は断りで読めていない）：
  契約 0xf35833c93b5055c7ae9e46a374bd4851f4d9246d
    0xdd6dee8040d77ed07ca4c8e80c79271d6fc793593d22d12085799631a207b2aa（ブロック 31653789。SONE の借金の何人分かをまとめて返し、WETH を売って SONE を買い、残り 11.38 USDC.e、ガス 0.000045 ETH）
  契約 0xa24133160ceb6092ac40fec7a2e0fb1fd6149a50
    0x7f5a501c170e61bba11a624dd17fa2105746dff2fb7c93c8a1eb649d8d11ec47（31671526。8 人分。窓口 0x712f189f… の sellAsset で USDC.e 235.47 → SONE 235.47 を作った。残り 0.003725 WETH、ガス 0.000208 ETH）
  契約 0x9d6fcedeedc46f51c6faa07653e6d3107ee252de（31670271 の 0x62aa826435bacbcd6bf6d110bb9109e34a8c6c07b1a0af6ab7536063e5c47f8b で残り 11.11 USDC.e）
**速さを競わない分がある**：SONE（0xf24e57b1…、借金だけの通貨）の借金の大きい 6 件のうち 4 件は、取られる 900 ブロック（約 30 分）前から割れたままだった（31653789 の 1 人は 7,200 ブロック前も 0.9954）。
  SONE は Pool に残高が無く、フラッシュで借りられない。ふつうの清算人の作りでは取れないので残る〔推定〕。USDC.e・WETH の大口は、割れた次のブロックか同じブロックで取られていて、30 秒ごとの見張りでは勝てない見込み。
**再現**（この単位の simulate を 1 つ前のブロックで流した。ガスの前・未実現・取り合いは入っていない）：31653788 の 0x98788794… で +5.05 ドル、31671525 の 0xbdbc1f65… で +2.67・0x6a14417c… で +3.06（どれも SONE、窓口の手順）、31670681 の 0xa3da716e…（USDC.e 1,960 ドル）で +7.29 ドル。
12-25 00:00 に読んだ中身：借入 約 9.7 万ドル（USDC.e 4.4 万・USD₮0 1.8 万・SONE 1.4 万・ASTR 0.9 万・WETH 0.7 万）。種の 275 人の借金は合計 6,834 ドルだけ＝大半の借り手は、さかのぼりが終わるまで見えない。
  20 ドル以上でいちばん近いのは 0x37ce6d93…（2,208 ドル、健全度 1.038）。担保も借金もほとんど安定通貨なので、ETH の値動きでは割れにくい。

**手順は 3 つ**（run_data）：
  (1) ふつう：Pool から借りる → liquidationCall → 担保を売る → 返す → 残りを WETH に替える。
  (2) SONE の借金：Pool から USDC.e を借りる → 窓口（GSM。12-25 に手数料 0・上限の空き 1.6 億 SONE・止まっていないと読んだ）で SONE に替える → 清算 → 担保を USDC.e に売って返す → 残りを WETH に替える。
  (3) 窓口が断る時（12-27 からは、窓口の手順がどの額でも通らない時も）：USDC.e/SONE のプールから先に SONE を受け取り、その呼び返しの中で (2) と同じことをして USDC.e で払う。
**本番は共有の実行契約**（live/shared/Executor.sol、審査済み）を使う。自分の契約は置かない。利益が minProfit に届かなければ全部取り消し。返しすぎて SONE が余ると送る係の閉じ込めの確認で断られるので、返す額を上限（半分・担保の分）に抑える。
土台は bots/fb_liq_aave3_megaeth（借り手の読み・道探し・見比べは同じ）。割り込みはしない。未確定の取引は見ない。自己完結（他の bot を import しない）。
未確認：サーバーの中継（paper/soneium）での動作・1 回の時間・ログの幅、送る口座の Soneium の ETH（共有の契約を置くのにも要る。入金はオーナーだけ）、相手より先に出せるか。測ったものは notes/fb/2026-12-25-0010-fb_liq_aavefork_sake_soneium.md。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aavefork_sake_soneium"
CHAIN = "soneium"
RELAY = "http://127.0.0.1:8545/paper/soneium"

# ---------- 市場ごとの設定（2026-12-24 19:32〜19:50 に tools/rpc_quick.py で読んで確かめた。起動のたびにオンチェーンでも確かめる） ----------
POOL = "0x3c3987a310ee13f7b8cbbe21d97d4436ba5e4b5f"       # SakeFinance（Soneium、Aave v3 型）の Pool。getReservesList() が 12 資産、provider 0x73a35ca1…、FLASHLOAN_PREMIUM_TOTAL ＝ 5
EARNERS = ("0xf35833c93b5055c7ae9e46a374bd4851f4d9246d", "0x429b6057c76da68c7d6e6143dad7fb1dfa992ec9", "0x9d6fcedeedc46f51c6faa07653e6d3107ee252de",
           "0xa8fcef0f8959befccd10060df57e51fad3fb44cc", "0x10eba497d350c6ee8edfc55da1ecd019a37b4661", "0x461167d5ff05cb85f63d932ee984f35f1a62cd94",
           "0x29b84979fde16e74d757cba17f1d6c8b6af5e29f", "0xa24133160ceb6092ac40fec7a2e0fb1fd6149a50")   # この Pool の LiquidationCall の liquidator（12-04〜12-06 の 346 件の上位）
EVIDENCE_TX = "0xdd6dee8040d77ed07ca4c8e80c79271d6fc793593d22d12085799631a207b2aa"
WNATIVE = "0x4200000000000000000000000000000000000006"    # WETH（18 桁。ガスの通貨の ETH と同じ値段）
WETH = WNATIVE
USDC = "0xba9986d2381edf1da03b0b9c1f8b00dc4aacc369"       # USDC.e（6 桁）。この市場の中心の安定通貨
USDT = "0x102d758f688a4c1c5a80b116bd945d4455460282"       # USD₮0（6 桁）
SONE = "0xf24e57b1cb00d98c31f04f86328e22e8fca457fb"       # 借金だけの通貨（18 桁）。オラクルは 1.0 ドル固定。売り場は USDC.e との 0.05%
# Pool に残高が無くて借りられない借金の通貨 → (交換窓口, 予備のプール, そこで払う通貨, 払う通貨 1 目盛りあたりの借金の通貨の目盛り)
#   窓口（GSM。GHO と同じ形）：sellAsset(量, 受取人) に USDC.e を渡すと SONE が 1:1 で発行される（手数料 0。0x7f5a501c… の勝者もここで作った）
#   予備：プールの swap で先に受け取り、その呼び返しの中で清算して払う（12-05 の 31671525 はプールの SONE が 5.6 枚まで減っていた）
GSM = "0x712f189f251a43b2002655a4dea1bf02d77f7a14"
BUY_FIRST = {SONE: (GSM, "0x53f8ae6138b1676057d424f80836f7075bb74f3a", USDC, 10 ** 12)}
CLOSE_HF = 0.95                                           # この健全度より上は、借金の半分までしか返せない（Aave v3 の決まり）
COLL_MARGIN = 1.16                                        # 担保が足りない人は、この割り増し（上乗せの最大 15% ＋ 余裕）で返す額を抑える
EVIDENCE_ASSETS = (WETH, SONE)                            # 相手の例の担保・借入
SEED_USERS = ("0x37ce6d9390c1844e4000974f35e7f1574970e92e",)   # 12-25 00:00 にいちばん 1 に近かった 20 ドル以上の借り手（健全度 1.038、借金 2,208 ドル）。残りは SEED_HEX
ZERO = "0x" + "0" * 40
MORPHO = ZERO                                             # 使わない（Pool 自身のフラッシュが 0.05% で足りる）
EVIDENCE_POOLS = ("0x9fcca0a1af56d34c88156e8857a5f430db7a6382",      # 相手が売ったプール：WETH/USDC.e 0.3%
                  "0x53f8ae6138b1676057d424f80836f7075bb74f3a",      # USDC.e/SONE 0.05%（返す SONE を買った所）
                  "0x378fbadc44055075cc190091a9e890badf848a52",      # USD₮0/WETH（Velodrome 型の集中流動性、刻み 100）
                  "0x9f5be83e9f836cbb85ca68647fbf812211a33062",      # USD₮0/USDC.e 0.01%
                  "0x38c5ecb00b719e52bef611ed48bb2507b2c26344",      # ASTR/WETH 0.3%
                  "0x9099f8b695249baa9a7efde5d3f84197820fcdbb")      # 別の工場の WETH/USDC.e 0.01%
EVIDENCE_V2_POOLS = ()
ALL_EVIDENCE_POOLS = EVIDENCE_POOLS + EVIDENCE_V2_POOLS
CASH_OUT = WETH                                           # 利益を受け取る通貨。借入がこれ以外なら、同じ取引の中でこれに替える
CASH_DEC = 18
NO_EXIT = (WETH,)                                         # 借入がこれなら替えない
MAX_EXITS = 3
STABLES = (USDC, USDT)                                    # 基準通貨の見分け用
MIDS = (WETH, USDC, USDT)                                 # 2 段の道の中継に使う通貨
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ("0x137841043180bba8ef52828f9030d1b7fe065f95", "0x3e4ff8662820e3dec3dacdb66ef1ffad5dc5ab83")   # 上のプールの factory()（どちらも getPool(a,b,uint24)）
V3_FEES = (100, 500, 3000, 10000)
CL_FACTORY = "0x04625b046c69577efc40e6c0bb83cdbafab5a55f"   # Velodrome 型（getPool(a,b,int24)）
SYNC_FACTORY = ZERO
CL_TICKS = (1, 100, 200)
V2_FACTORIES = ()
MAX_FACTORIES = 4
NATIVE_USD_FALLBACK = 0.0
NATIVE_MIN_USD = 100         # ETH がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.002           # 相手の受領書のガス代の全部は 0.00002〜0.0003 ETH（混んだ時）。L1 の分は別に見えないので多めに引く
LOG_CHUNK = 1_000            # 12-25 に確かめた：公式ノード（rpc.soneium.org）は 1,000 なら古い所も答え、2,000 は断る。publicnode は幅は広いが約 2 万ブロックより古いログを断る（HTTP 403）
BACK_MAX = 33_000_000        # さかのぼる上限（チェーンの始まりまで）

SIM_GAS = 10_000_000         # 試算のガス上限（相手の清算は 92 万〜343 万）
DRY_ADDR = "0x00000000000000000000000000000000000fb2c5"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"   # 仮の owner（eth_call の from に使うだけ。RUNTIME の owner と同じ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 500
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで
FWD_CHUNKS = 6
BACK_CHUNKS = 30          # 古い側：1 回に最大 3 万ブロック（HEAVY_BUDGET_SEC の中で。始まりまで 1 日以上の見込み）
FWD_START = 5_000
FWD_MAX_LAG = 200_000     # 新しい側がこれより遅れたら先頭近くへ飛ばす
MAX_BORROWERS = 12000     # 毎回読むのは割れそうな人（hot）だけ。全員は少しずつ順に読む
CUT_FROM = 20_914_479      # 12-25：枠があふれる前の、最後の成績表のさかのぼりの位置
MC_CHUNK = 100
SWEEP_CHUNKS = 6           # 1 回に順に読む人数 ÷ MC_CHUNK（12,000 人なら約 10 分で 1 周）
HOT_HF = 1.10              # これより低い人を毎回読む
HOT_N = 400
HOT_MIN_USD = 50.0         # これより小さい借金の人は毎回の枠に入れない
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
ASK_GAP, ASK_MAX = 30, 10  # 割れたままの人の依頼を出し直す間隔（秒）と、同じ機会の回数の上限（空振りのガス代を抑える）
MAX_ROUTES = 8
# 返済額（借入に対する割合）。12-05 の売り場は浅く、大口は一部だけ返すのが最適なことが多い
SIZES = ((1, 1), (1, 2), (1, 5), (1, 10), (1, 20), (1, 40), (1, 80), (1, 160))
REFINE = ((3, 2), (3, 4))  # いちばん良い大きさの前後
PROBE = (1, 20)            # 道を比べるときの大きさ
PROBE2 = (1, 160)
TOP_ROUTES = 2
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない（相手の例は返済 2〜9.4 ドルで +0.02〜0.40 ドル）
HEAVY_BUDGET_SEC = 5      # さかのぼりに使う時間の上限（1 回）。越えたら残りは次の重い回に回す
# 12-04〜12-06 に清算された 311 人のうち、12-25 00:00 に借金が残る人。ほかの借り手は単位が自分でさかのぼって足す（SEED_FROM〜SEED_TO ＝ 0 は「読み終わっている範囲は無し」）
SEED_FROM, SEED_TO = 0, 0
SEED_HEX = """
fc7ba3d398766c5b3b94cb0a35149e7c50590fa6 f770815a3a42287c2e5e7cc7735233db5a05f9f5 2bbb4ef21b56b58eac9260b2c049eef161136aff
5fc1852f519b880f2307b934ce11a5a70be15e39 0d6bd5f865990b21f7ed90038e1a5c464aa74f4a a436aeeb10d0d5f45b52f1f98f15dd4342911d16
fcd7799d7fdbe11132bad72be3cad0273345bca6 830a6393d714670f53df3e5ba14ca5f92978bbdb c0a76309af8129ef7c33294fed0f4138a686b909
ebdf439046957487e515641a77c071484dad889e b4d42529579a0a80d997cf4449d9d393947ef39e 8a33eae22f94d1806a8563e5d0b3f2b8d7750df5
37ce6d9390c1844e4000974f35e7f1574970e92e 6331241381dd5805516d967ceb74d2098f318bd0 1e67420d784d1dc8a09259ccea021ba945d10518
b77bc8bf9e952ca3780bff151ff1e25887b7899f 14e106613204a93ab02e2d04bf43285e6b9ae159 e1371c427fc8d7d9a82a651d4ec4c6f0efd07a09
0c810537b3c6c52f2f8fb4f7fc72d523c164dec0 931c78a4cb43a4bd417e2c7aa9f53459ef664478 f63a5ae820a2bb3bc4aa8b60ec58adfa11a2cc36
b8920e475e32b807ce51e0ef823fe070d7d96e8c a8879c580a54f190ed53b43d30de269097ad7543 8068bd398396b060d820745fde9c545a38bb776d
8d074c2e03f537c68706d838a117e2d416dd01b4 8e85ef8b55528c1735630a6a43e665f5dce160fd 3029a06101913594fbd6198bcc51b608e0ec6146
2220d8e08069c890941c4c92d5b3f5bfe212cad5 9f25248e8465a4a5106948615c6db2ed1e1b9052 4923864f2803e92b8b34b9852eb5eba03c2e1fe2
ffce72731793bc717b2aa4a13ff00343483012e1 adb820fdae518fec6395665ff8338e4cdf0d2983 979d7f8c5f8f0f3dd5d9fc4d8d7eb3efa9b83690
61b5102b0c1e9590742400d29776e1044889a046 13da30997b2dff7d99b820e6a8fc371080577520 bcc84cb83d38b8118c73b80cdce61e5f31a626f8
5289afcecd8f234287dc118ec09e7e987975633f fb17c6f68fe4cf783d242025b85fdd11346ff00a f87c56ebe182ac6866c5168fb24e1beea1ffaa63
2627338c19e657335778d27137113689bbfa5585 d2f425a16e841f5616e9f869b4288e46ace313de 51d46d620008c7452f0cfbb6fdcd132e64c7a794
095626c8b23eac09d20b33b32a82421c1072cd32 87ad2b5091534fad74b0add5d4bdeed554d511aa 9a8f6813947df2d58cbcdb3a0dc06066e0dec31b
0527a08ed1f325b4d5b589f23f78a0c1923bb418 f360fdb41d990f2f55b008144b6bd0740abc5ec0 e3115272ddcfe726a63e2d9b963c7ea8314d0d04
7da11e9b91dccd2b18e174a4647b10e272aeab00 1ce34ffdfda1ca60e7336002e2d9cb970f10412c 15079a02867e9a0fea829ba82e48a0f45fb4f2e5
1f233153ce6e8a579edb0080cc831cc73e1d0d63 bb285ff7a55bf8e012a3ee0f8106587b414d0f00 6512fe113bbf8173628f9d9658791c5e76bb884d
bc9aae734e9cc4bc3ee2a491e8538f2548c386e0 533a4cfd185304c4c5012482ffe1b1544945e283 7a1ba1a4201f6cc768abb329ec7ea6ea754e48c5
ff48a96fad28e9cb15f1b4d27d97b1fead988534 fb0021087e48df33b4f6fc7919c4e5b769b45b54 3a835135391e51d3605863ac5dac4e274fa7bb98
d4c0f2a86bd38b9fa2a87e76e91b6650f03f29d2 84c065bb5e7274fefcc32d3c8055ee92c86a3729 b9e0a05cea0392a4775a18b6f1cc6585959e33c7
96eb43cd1dbc36419c05ecbb17a032066a7c5c6b 7b8a6e7e041df03c46c3beb254a201cc039b124b 477987fbfa174705b3a8de3b345babb0814466a7
f6054c6ccfeacbd003cb2301645fecb983bd015b dfeac4a5e78b0549ae22684c0ccec16427930122 74d7fb7342622cd348813b53211c001ced3725b3
22a441ad80db199b8d644c8cbed62dbc364ed378 6f0e9dda4a22592922f38c1d0c370f16b81af59f 1216c8c954fb5bb7c0fe73bd2c6457b1f4b9cc84
0d12699e2dbcc66d17693e765faa6ba7dd380c9a f2a1d9feb1f2988c7aa2dd4705289b4a1f9d8c7f ca8cf17da5a91cce8ca898adc5428b436ddea1dc
2ef64ed3a3bbfed7ad1aaefa199ff1940623db6b f5111c10b77eefd4089c0cde5f05b5d3a04e968d 7ade61386083ebe5f5cf563ed6ee0d10063a9de5
fd8ee539d211e47c1d9aa94e61d817be0e17a4cc 7dd0bb037b45f9c4677faa19e70d372fe6538858 8fa872f90f1d33ad958e8844cc54f68e4cb6fbcf
a53b4c5e0d413892f24ffbd676a281efc2c08afc cf9a1767bf94e1166fad7218bd14363a2f0da914 629a8ee9618ed68a0651ab1a5a413027ebc61661
beb637262a1a0c3c89510bfcc72ddea181f29fb3 6163720f272d59559f469314851e1458029d2c8a 50649a44392fc1f91210f0a27bd92005368659e7
9455672f68ca4b26c9b2c0059d331be0bbde4009 d6b78ccb82f7068238fde7e44cb6093f69dca7c6 441824ab652be142c1469d8a615652a5a26bdfd4
bffe379c52d75df7c4b29dfbe2f1cec242b207ba b33a3f4110184aab183e11ca7df91d762e95cda1 263361ced8e3f20c40864a4c682a8c947c648ebd
0f004a123f38db186b6607d6035ba4fb342008f7 454aab3e4f9f015c0f32850e8ee02ea9966579f4 3be0102ab441c01db9ab46e53d5907c10883cf07
7e3926e7afc698db4855a8c699f925ef1290eea4 db5dced2096a2d5ff4c89911220078f88899cc00 1c1b6239bb2c8949a8a1c2812937fddb1ba113e8
d078f6d9b8c4960f68e6c797cfc9b13c5c113140 f0066ad5e84c354d868d26e9e28fc62f09443ae9 87d6e2b1af7bd61e138b51a0a4fd2be3b09676a9
5d9c8556c01d0782f9aee3fa383f725f5399e254 a8c5d64b7f6ed4ef198cebe135f8f4ad24c45cef 05a2f3c2553a27f0c9f07a6e3f358f8491d08d98
e8f6226d9372cfb0635490b9bc2044e8c27fcef9 1dbac989e5dde03e944856e58473c33ae7c7cbf7 28bf2ac1c536b2c21f0a52fa2d0966b2194c8b9b
6ac359924348dd492a7751af122d781db984b70a 312784d86eebc9f785edd98728bb3713096d2e20 60dea7c5aec5de16b0dba762ed5a09ff79b96988
a46cab1ee989c608eb2074619d6447a77a8fc197 2f15b21b2b8817749648ccad53025cdddea40d1d 2c4103bf095266bfc28aeede01c5727f88e80359
a1a78c6710041554412bc1f33f43adc6e5b21e4c d3aef0a5e56718745657350520e9faa35205d460 ad45a5d42e44330a14902a9b8c65e327b03293f5
9990b6ae2391257453fb2e5ed2ac93bd3d59e714 19d5bdc5beac9f12e5950d5684ec44b316b30826 d7e9c353fc4c190b556af1b2764133ad32a44864
6842cab2dcc45365129f4717f0406da1480fac44 054d67a3d574859e5982933e1b5abc573c4d4497 62398466ba4a7421ca0dcb1c05d1cc6c140d120c
912acde89f12fb43007e848b9ae32e5eb7592710 4f08f321e6e5c2094d129118e7c3b321a1b15c42 34df0a0a054df8ab09afaa350277a450433479db
025aaad1bf8c2d0c80a5e9171430c32773a9c2b7 ec7ef2f17cd9ab46e08882a5cbab2e28388d9a47 344f2723546a489aa3c6367dd7e456096f7e1837
0c2dd939e391d356257b8f40d3a19ad4513f1664 471d3d2ff006886846ed0e92e3a3e55f7eb4dbf9 956f4c522f4b5dcba362c8f594a6b9362c646cb1
bdbc1f651c2674718b3444f377ddbbd0d334939c a48aab8b2fac9e204891ee64fa19e7d9f66f1371 051558b068fbee10211afbe9a34aa3276be0737e
811c9accb5c85d7405aea0928a7002d190042ed9 6b7a4310f32356ba48e9a41fd25de89841f748e4 0ef46af9ee80c075e325b11f77755255ed0b6395
c3a4ffacaae016e356d480b0dde6b6bca4d54f72 63575dc49d56daa76b0479948001034e05955448 6a14417c52f92af3b5ffddd3d8dd34ee7cc80314
bb0681e131d704cb86bda625a730c7866e262a3a dd150d4d2befbc891699a492cc3777bd4f99b5df d1c3d9952b7b6e322736bcb01c27209bc021ad97
d830fc4fcbe926ba996c05c62048b2f6c5151e34 f00dd49e6012eb579721821ce61dfe623dcd2f58 f0a2230f8dc38cd9bf1a0218e5ed026bfb9c4b85
fe5b8c88aecd70b72c3c565f3a388fa026523d4a 98ceff9b5d64aec307c2522a2ca73ccc33867f17 a3ea86a39bc43e218b3562fca4f5e7db4d175d7c
a8dbe7caf8a2c0ae08151b1f2f1744f7b7238302 e803f83127ca32e00d9ab97a2dd104f0302459f5 1363114a716b509d8da762f670178163f4cfafe0
89fbd2aa45093ba10aaa7a404a6635cb57c2afaf c7c1d3d65e604f972ff07bc9cd83fba124c40be3 37fe7f90f32d7377b6f6b46bab13b8c5fbe101b6
1354ac5d5989d3754fba6e5eaf994e17dd33fa6c 4405a93240aa5d60dfec5246c74146b14c64534a 04ece660164a2ef8210dfb1a67389e33d9331007
19750ea88357f02e13479b1a4b51c1cd5833ec50 5e4d4eb9f3a1400405a0ccaa918ff3d0a3005a07 793e6e8c7b45c1ad32b495ec787fc32d99028734
cae11f36afb6ef51d68917f865362623ff1231c8 feba40c875b7989910f8fea4f96e0feb0cea59f6 b4718e50ecd002570efa5d3e5522f3b47dce5d43
ff1075a7a5a66eb5f137800bee6e4b7dc6a0851e 0ec220e0f1a7f769cc3f0e8a4f414d48a931e9df 734d1ccd9e98966dac4f66d02d7859032331eea1
52e1da1765c8aa7b33486067b3dfc417514d3e13 d9a0a16e5a634bf5a02962b667f17c65bae14086 0922bc53228671642a3d115cd300b10dd9014b1c
9e66b235b70e2f046b70b14c87a7517f09a41426 f0cf5139cb7cd8f44a104696d8ee5d7d1b1d02c5 877609c8a10911543cce925c2f421054fc78b2ad
bd153b2726201f99d0a567cfeb2fcfb5245d85dd 563e8a53118d426b5d70e2042dbdd5888ac6e727 fd0be8bbe5b89d697fb50a69987787d2d4018931
755b55a5d3e6b05d380d62132e32d59b3d7dd88b c147f8242d16808402edcdb2584cbdc069f64e84 11057165a115a5ef406cd385010e7fe7fc635e89
ac11249bd183888289091e788b687fdd83ea3e6e e96241e091df5a6844a0f417ccc90d7a8cb7a4db 89066cf94814e6a17d9eb9f96f2f8896c1f98e78
6c95163c1a5fe1a7fd246eff2ed48b2bd41919cd a95e41d15a21b0659685c028ccd1784f04ef7b97 f97b954d39d8d9a2ee1b449802e8f19cb7230227
6d3d218d8a17a411b828c309c5cc1af1f3b84ed9 28fb660534c8a00e3115daa60c481b56ef2d9691 e42ace1d1e686e9245f74795da3433aec452fd75
672d76cea1e404593d65a2a32331ecf2e4b1f9cb 04a153ff0ada07e2cc5ae41357feeddc69477e31 973888c179823177babe68926977beae164cafe4
d5a9705f7750c5bf5ca18c9375f2cad427dc4ada 97e239ac4eae8dd7a330860e3ba6bfdfea1c5005 ac2df7087dae3da692f985596208dc4ae5aba10b
922e03871c8314f226d9ffa01e041cdf62fbfaa3 a2c79f1b050f40a7e0397c53ac7bc43829236e2c f1cdeef23ed057c0f56bbb922d67389611d6e55e
ada1ec001c155f9da93364fc292dffdd6dbdaf83 8fa8d52585728dd21c419edaabc2ca81aa4b8e85 b66c17228f58080e3a54d09d671d284e70c8ef4b
babbe06d9243412a83d3e2529c02f2ff77234f1c 77a862fa32996c42ec282fc413422b8a9fadcac1 51c774448e447ec6c0deac3bd9f57fcb3bdf2484
abff4c4e28b4e996d65068eb730235b3a9be57c3 83932375f2549a9d7d7f92d90b3a0f7df413318c 1caf26f03d2f8341021a290d779dbba4980cfc5c
65acc8c5f2d0c17af8f8041f271035974a29125e a794feffb7aad1179d0094daf9fa8650f9125706 b4319a1de48f227a51eff8f8ae162453bc4ee742
b35c1edba9f9da01facb28241eecc93984d75d09 57f34887a551fa5a48c7e3aa214039bbfe39cd3a 4d27740fcc02e409da0f28f9dd1c77f167032973
dd92d0eec3188b83e46a070aaca563dd0675a4a2 254cd3b16147b1d7930f7dbffb2b260b6928ed9c 00aa8ace22ecc3a522cfb57ddcc7430e414322a1
de146c5c6607f7d530e06b5c559dc8c7fb85c705 87e5219a98b64be1f6624ab81998565073d41b3b b002aa3dcb5bc92e5eadbe02810a2fc76b49659f
987887946386f446d2c07b7c1ac52a17d93d7544 f322683af982f4222f7c3f141eb25086705f6a9a ef627da31b4b588a3e1fa34a08e388ae692cf2a6
40bbf87cbc601b0870e391ce2a1d871cc62fd66e 6987ab0b149b63ae319d9a6da98c1acdfb9dd8ee 08b3a5e6ffbdcfe8ffd4bc144f9ecfd645a4013d
54d646a7045ec3297a86f155aa63273f313472cd 791c756c9e5f138f1d48a587b152dc810db758f2 2ff4e6bf5e44be06bf49abd7b01c018c54c2bf2c
51407c8fe2778bd44cc5a5661be78e71ad9496b4 cec46407cb5246925420e0eb2959c8ad2fb2b4ca 9eeac1df7de192f3d49161a0a5661450f34a967a
67ebc84e2f61d30b675bedc238b2c706a4aa7f10 bf4e827cae9c7f7b4b4a80127654b819d514223e 591e862e73b09ee692bafa0da6fe1df5c9b365ae
9ded213fed6a6cd29318720d0b19528d5ec8c458 805cb0ea4dee241d866c85956a1ab16909c1b263 07bddc7e0cdb8740a2acc77dcedadf25e556c2a4
04acfd22ef5d7fda278b50201c5b6287ddd5642b 72da13e53a55f97f1b1f138f4de8e8177af259ca d2571f73cd5f05bf08be20fcce81c4b133ccc7c0
4a12c8250c9e8c5923f73a958d98ff589c7d64c8 08a25c80f8a061c0927bad7ceeaae4284372f898 845373cec8c485b6a2e9ee5c14321eeadde517e1
6d9d9e0d23f6320901ec153b14eb8edc30510e64 aef875ad8787afdc630b18d24edcb4b385620cef 97b386bd2033c486ac60d346037c87dda9c3012a
1a710cc0fca67f75ae78246987105de389348731 aab5304ebaa6c1787ab09188fd3f5f8e667b48e0 a3da716eb16e9c1ec64fcff7f42c806ceea69d90
526e598ba2194e0a31d6068fd903ede7035223ab 2214541b2bbce7b3e2d7b6a48bcdbda914e09105 54cf78c31739b97f87381b19937d13f04dc9819f
7c08201712c6005f6f838000f97f7fd6dbc1f6db 2638ba5783392a158ec3ee5a09f4463e3ab9b080 3c0418e87c4bc7cf411e31c8e8a5be9128b39203
75ff5c683f39a8869c49e66524ba3bff06e3628a 10de93c31cd770d73b31ddb90c2dd6b0bdc22d35 b4209e865e5439f951da8527fb9511e936ba0001
ce2e4e97ded023d309258efb94a1399c51404ad8 af11b27b6bb8fe20455e878633ac23fbf5548968 586505c2567aa30ce439ca26cd69b96443a5d79e
8f9573d45dd0736a0b6580a4d9209ff65f68ca98 ee2e0d5104f61287bb60529eef21fece75e9147d 2294f84d21dec342cf59f2bc14e3f385e27b964a
c10565204b706b676ea538fc00b17ffa1df3c799 e1b09030aefe8ead4d430e6d74f3b1ff925fed84 1fabd5630b6ddaf823605a4b8a42f0d3a1513b1e
f60abbccd1f5186aed0fcada1189a2d6b0797576 83d29098ed960048152894cb00792644b25c7fff 2c8066075f7d9e4ccca6885e4cd1ee3a2569f526
7bf9a18915d1d40cfda5adaa39028f62dc7192e0 7c2f9f89b77e6b6cee93b359db6abd56ab192b82 f6eedf6c0291fb34250cebabad4fb54860b364e7
ee0e57f0f0bdc3206c6c9b9401f871a3f9e2d7a6 4c5635d3f52164dffec724c166621a3ce14aa06a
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
STEP = "(address,address,address,uint256,bytes)[]"      # 共有の実行契約の手順：(呼ぶ先, 呼び返す相手, 残高に置き換える通貨, 位置, 中身)
S_RUN = sel("run(" + STEP + ",address,uint256,address[])")
S_FLASH = sel("flashLoanSimple(address,address,uint256,bytes,uint16)")
S_MFLASH = sel("flashLoan(address,uint256,bytes)")
S_LIQCALL = sel("liquidationCall(address,address,address,uint256,bool)")
S_APPROVE = sel("approve(address,uint256)")
S_GSM_SELL = sel("sellAsset(uint256,address)")
S_SWAP = sel("swap(address,bool,int256,uint160,bytes)")
E_STEP, E_NOPROFIT = sel("StepFailed(uint256,bytes)"), sel("NoProfit(uint256,uint256)")
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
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
    """試算の取り消し → (理由コード, 細かい名前)。手順：外 0 ＝ 借りる（中 0 承認・1 清算・2 から売る）、外 1 から ＝ 利益を替える。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d:
        path, inner = unwrap(bytes.fromhex(d[2:]))
        name = "0x" + inner[:4].hex() if len(inner) >= 4 else "revert_no_data"
        if not path:
            return "sim_revert_protocol", name
        if len(path) == 1 and path[0] == 0:
            return "sim_revert_swap", "repay_short:" + name       # 売った額が返す額に足りない（貸し手が引き落とせない）
        if len(path) == 1 or path[1] >= 2:
            return "sim_revert_swap", name
        return "sim_revert_protocol", name
    if "revert" in str(e).lower():
        return "sim_revert_protocol", "revert_no_data"
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def dry_override():
    """共有の実行契約（live/shared/Executor.sol）を仮のアドレスに置く state override。"""
    return {DRY_ADDR: {"code": RUNTIME}}


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


def swap_step(me, pool, tin, tout):
    """Uniswap v3 型のプールで、契約が今持つ tin を全部 tout に替える手順（量は契約が残高に書き換える。pos 68 ＝ 3 つ目の引数）。"""
    zf = int(tin, 16) < int(tout, 16)
    return (pool, pool, tin, 68, S_SWAP + encode(["address", "bool", "int256", "uint160", "bytes"], [me, zf, 0, SQRT_MIN if zf else SQRT_MAX, b""]))


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（受け取る通貨の量。利益の道があれば USDC、無ければ借りた通貨）。12-18 P69（オーナー指示「P69 を直す」）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。
    試算の利益は超えない。前は半分だけで、通っても半分がガス代より少なければガス後マイナスになりえた。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))


def run_data(me, lender, coll, debt, user, amount, route, min_profit=1, exit=()):
    """本番で送るのと同じ calldata（共有の実行契約の run）。route は [(pool, 種類, tokenOut), ...]（担保 → 借入）、exit は利益の道（借入 → CASH_OUT）。
    借りる → 承認 → liquidationCall → 担保を全部売る → 貸し手が元本と手数料を引き落とす → 残りを CASH_OUT に替える。
    途中の通貨は全部 sweep に書く：残れば送る係の閉じ込めの確認に見える（契約の中に黙って残さない）。"""
    inner, cur, seen = [(debt, ZERO, ZERO, 0, S_APPROVE + encode(["address", "uint256"], [POOL, amount])),
                        (POOL, ZERO, ZERO, 0, S_LIQCALL + encode(["address", "address", "address", "uint256", "bool"], [coll, debt, user, amount, False]))], coll, [coll]
    for pool, _k, out in route:
        inner.append(swap_step(me, pool, cur, out))
        cur = out
        seen.append(out)
    buy = BUY_FIRST.get(debt.lower())
    pay = buy[2] if buy else debt
    if buy and lender == buy[0]:      # Pool から USDC.e を借り、窓口で借金の通貨に替えてから清算する
        n = amount // buy[3]
        inner = [(pay, ZERO, ZERO, 0, S_APPROVE + encode(["address", "uint256"], [lender, n])),
                 (lender, ZERO, ZERO, 0, S_GSM_SELL + encode(["uint256", "address"], [n, me]))] + inner
        steps = [(POOL, POOL, ZERO, 0, S_FLASH + encode(["address", "address", "uint256", "bytes", "uint16"], [me, pay, n, encode([STEP], [inner]), 0]))]
    elif buy and lender == buy[1]:      # 借金の通貨をプールから先に受け取る（量は受け取る側で決める＝負の数）。払うのは pay。route は 担保 → pay
        steps = [(lender, lender, ZERO, 0, S_SWAP + encode(["address", "bool", "int256", "uint160", "bytes"],
                 [me, int(pay, 16) < int(debt, 16), -amount, SQRT_MIN if int(pay, 16) < int(debt, 16) else SQRT_MAX, encode([STEP], [inner])]))]
    elif lender == POOL:
        steps = [(POOL, POOL, ZERO, 0, S_FLASH + encode(["address", "address", "uint256", "bytes", "uint16"], [me, debt, amount, encode([STEP], [inner]), 0]))]
    else:
        steps = [(lender, lender, ZERO, 0, S_MFLASH + encode(["address", "uint256", "bytes"], [debt, amount, encode(["address", STEP], [debt, inner])]))]
    cur = pay
    seen.append(cur)
    for pool, _k, out in exit:
        steps.append(swap_step(me, pool, cur, out))
        cur = out
        seen.append(out)
    sweep = [t for t in dict.fromkeys(x.lower() for x in seen + [debt]) if t != cur.lower()]
    return S_RUN + encode([STEP, "address", "uint256", "address[]"], [steps, cur, max(1, min_profit), sweep])


def lender_for(debt, amount, cash):
    """借り先：Morpho に足りる残高があればそちら（手数料 0）、無ければ清算するプール自身。"""
    return MORPHO if MORPHO != ZERO and cash >= amount else POOL


def exits_for(state, debt, now):
    """利益の道の候補（借入の資産 → CASH_OUT、2 段まで）。借入が NO_EXIT なら [[]]（替えない）。見つからなければ []。"""
    if debt.lower() in NO_EXIT:
        return [[]]
    return [r for r in routes_for(state, debt, CASH_OUT, now) if 1 <= len(r) <= 2][:MAX_EXITS]


def paid_usd(profit, best, pair, prices, unit, base_usd):
    """試算の利益をドルにする。CASH_OUT で受け取るときはその値段、替えないときは借入の通貨の値段。"""
    if best["paid"] == pair["debt"]:
        return value_usd(profit, pair["debt_dec"], prices.get(pair["debt"], 0), unit, base_usd)
    return value_usd(profit, CASH_DEC, prices.get(CASH_OUT, 0), unit, base_usd)      # 値段が読めなければ 0（プラスに数えない）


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
    if coll.lower() != WNATIVE and debt.lower() not in (WNATIVE, USDC):      # 3 段（担保 → WNATIVE → USDC の役 → 借入）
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


def apply_seed(state, known):
    """一覧を 1 回だけ入れ、読み終わっている範囲（SEED_TO まで）はさかのぼらない。"""
    n = len(SEED_HEX)
    if state.get("seed_n") == n:
        return
    for u in SEED_HEX.split():
        known.setdefault("0x" + u, 0)
    if 0 < SEED_FROM <= state["back_floor"] <= SEED_TO:
        state["back_floor"] = SEED_TO
    state["seed_n"] = n


def keep_rank(acct, b, blk):
    """枠（MAX_BORROWERS）があふれた時に残す順：借金のある人（HOT_MIN_USD 以上、大きい順）→ まだ読んでいない人（新しい順）→ 小口 → 借金 0 と読めた人。
    12-25 判定役：前はログの新しい順だけで、昔に借りて借金が残っている人から捨てていた。"""
    v = acct.get(b)
    if v and v[0] >= HOT_MIN_USD:
        return 0, -v[0]
    if b not in acct:
        return 1, -blk
    return (2, -v[0]) if v else (3, -blk)


def undo_cut(state):
    """1 回だけ：枠があふれて捨てた人を拾い直すため、さかのぼりを、あふれる前に読み終わっていた所へ戻す（前もって入れた借り手も入れ直す）。"""
    if state.get("cut_undone"):
        return
    state["cut_undone"] = 1
    if "back" in state and state["back"] < CUT_FROM:
        state["back"] = CUT_FROM
        state.pop("seed_n", None)


def scan(state, head, res):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす）。→ 新しい側の清算の一覧"""
    known = state.setdefault("borrowers", {})
    for u in SEED_USERS:
        known.setdefault(u.lower(), 0)
    undo_cut(state)
    tip = max(0, head - LOG_LAG)
    if "fwd" not in state:
        state["fwd"] = max(0, tip - FWD_START)
        state["back"] = state["fwd"]
        state["back_floor"] = max(0, tip - BACK_MAX)
    if tip - state["fwd"] > FWD_MAX_LAG:
        state["scan_jumped"] = state.get("scan_jumped", 0) + 1
        state["fwd"] = tip - FWD_START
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
        acct = state.get("acct", {})
        state["borrowers"] = dict(sorted(known.items(), key=lambda kv: keep_rank(acct, *kv))[:MAX_BORROWERS])
    return fresh


def read_accounts(state, bs):
    """getUserAccountData → {addr: (借金（ドル・8 桁の目盛りで割った値）, hf)}。借金が無い人は None。"""
    out = {}
    for b, (ok, ret) in zip(bs, multicall([(POOL, S_ACCOUNT + addr_word(b)) for b in bs])):
        if ok and len(ret) >= 192:
            debt, hf = word_int(ret, 1), word_int(ret, 5)
            out[b] = (debt / state["unit"], hf / 1e18) if debt > 0 else None
    return out


READ = set()      # この回に健全度を読めた人（_step が、読めなかっただけの人の機会を終わりにしないため）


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
        got = read_accounts(state, list(dict.fromkeys(hot + todo)))
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "accounts:" + str(e)[:120])
        got = read_accounts(state, hot[:MC_CHUNK])       # 重いときも、いちばん割れそうな人だけは読む
    seen.update(got)
    READ.clear()
    READ.update(got)
    live = {b: v for b, v in seen.items() if v}
    near = sorted((v[1], b) for b, v in live.items() if v[0] >= HOT_MIN_USD and v[1] >= 1)[:3]
    res.update({"hot": len(hot), "accounts_known": len(seen), "with_debt": len(live), "debt_total_usd": round(sum(v[0] for v in live.values())),
                "nearest": [{"user": b, "hf": round(h, 5), "debt_usd": round(live[b][0], 2)} for h, b in near]})
    fresh = set(hot) | set(todo)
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


def buy_first_cap(pair, user, block):
    """先に受け取った通貨が余ると契約に売れ残る（送る係の閉じ込めの確認で断られる）ので、返せる上限に合わせて額を抑える。"""
    d = decode(["uint256"] * 6, call(POOL, S_ACCOUNT + addr_word(user), block=block))
    amount = pair["amount"] if d[5] / 1e18 < CLOSE_HF else pair["amount"] // 2
    if pair["debt_usd"] > 0:
        amount = min(amount, int(pair["amount"] * (pair["coll_usd"] / COLL_MARGIN / pair["debt_usd"])))
    return max(1, amount)


def simulate(state, user, pair, now, deadline, reverts, block="latest"):
    """本番と同じ取引を eth_call。→ 最良の {src, route, amount, profit, data}（全部リバートなら None）"""
    buy = BUY_FIRST.get(pair["debt"].lower())
    src = buy[2] if buy else pair["debt"]            # 担保を売って受け取り、最後に残る通貨
    if buy:
        pair = {**pair, "amount": buy_first_cap(pair, user, block)}
    routes = routes_for(state, pair["coll"], src, now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    override = dry_override()
    exits = exits_for(state, src, now)      # 利益の道。無ければ替えずに試算する（その機会の依頼は出さない）
    if buy and not exits:
        reverts.append(("sim_revert_route", "no_exit"))
        return None
    paid = CASH_OUT if exits and exits[0] else pair["debt"]
    cash = 0
    if MORPHO != ZERO:
        (ok, r), = multicall([(pair["debt"], S_BALANCE + addr_word(MORPHO))], block)
        cash = word_int(r) if ok and len(r) >= 32 else 0

    via = None                 # 12-27：借金の通貨の受け取り方を決めたとき（下の「窓口の道が全滅」）だけ入る

    def attempt(route, num, den, ex=None):
        if via or not buy:
            return attempt_from(via, route, num, den, ex)
        k = len(reverts)
        g = attempt_from(buy[0], route, num, den, ex)      # 窓口が先。窓口の側の断り（止まっている・上限）らしいときだけ、プールから受け取る形も試す
        return g if g or not any(x == "sim_revert_protocol" for x, _ in reverts[k:]) else attempt_from(buy[1], route, num, den, ex)

    def attempt_from(source, route, num, den, ex=None):
        amount = pair["amount"] * num // den
        if source:
            amount -= amount % buy[3]            # 端数を作らない（余った借金の通貨は換金できるお金に無い）
        if amount <= 0 or time.time() > deadline:
            return None
        ex = (exits[0] if exits else []) if ex is None else ex
        lender = source or lender_for(pair["debt"], amount, cash)
        # 最低利益をわざと大きくして呼び、NoProfit に出る額を儲けとして読む（取り消しなので状態は変わらない）
        try:
            call(DRY_ADDR, run_data(DRY_ADDR, lender, pair["coll"], pair["debt"], user, amount, route, 2 ** 200, ex), frm=DRY_OWNER, override=override, block=block)
            return None
        except Exception as e:  # noqa: BLE001
            d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
            if d[:4] != E_NOPROFIT:
                reverts.append(classify_revert(e))
                return None
            profit = word_int(d[4:])
        return {"src": "gsm" if buy and lender == buy[0] else "buy_first" if buy else "morpho" if lender != POOL else "pool", "lender": lender, "route": route, "amount": amount, "profit": profit,
                "data": run_data(DRY_ADDR, lender, pair["coll"], pair["debt"], user, amount, route, 1, ex), "exit": ex, "paid": paid, "sendable": bool(exits)}

    # 先に同じ大きさで道を比べ、良い 2 本だけ大きさを変える（全部の組を試すと時間が足りない）
    got = [g for g in (attempt(rt, *PROBE) for rt in routes) if g]
    if not got:                # 値下がりの底ではプールが浅い → 小さい額でもう一度だけ比べる
        got = [g for g in (attempt(rt, *PROBE2) for rt in routes) if g]
    if not got and any("b629b0e4" in str(d) for _, d in reverts):      # 小さい借金は一部だけ返せない（残りが塵になる＝MustNotLeaveDust）→ 全部返す額で道を比べる
        got = [g for g in (attempt(rt, 1, 1) for rt in routes) if g]
    for rt in [g["route"] for g in sorted(got, key=lambda g: -g["profit"])[:TOP_ROUTES]] or routes[:1]:
        got += [g for g in (attempt(rt, *sz) for sz in SIZES if sz not in (PROBE, PROBE2)) if g]
    if not got and buy:        # 12-27：窓口の道が全滅。断りの種類では決めない（貸し手に USDC.e が残っていないときも、上の分類では「売れない」になる）→ プールから先に受け取る道を、小さい額で比べ直す
        via = buy[1]
        got = [g for g in (attempt(rt, *PROBE2) for rt in routes) if g] or [g for g in (attempt(rt, 1, 1) for rt in routes[:TOP_ROUTES]) if g]
        for rt in [g["route"] for g in sorted(got, key=lambda g: -g["profit"])[:TOP_ROUTES]]:
            got += [g for g in (attempt(rt, *sz) for sz in SIZES if sz != PROBE2) if g]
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


def ask_ok(state, eps, user, now):
    """この借り手の依頼を（もう一度）出すか。12-29：前は同じ機会に 1 回だけだった。送る係は 1 本送ると、結果待ちと 60 秒の間隔の間の依頼を捨てるので、
    同時に割れた 2 人目からは二度と送られない。割れたままで試算がプラスの間だけ、ASK_GAP 秒ごとに ASK_MAX 回まで出し直す（fb_liq_aave3_scroll などと同じ形）。
    送る直前の試算・閉じ込めの確認・間隔・金額の上限は送る係が今までどおり守る。"""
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
    # 12-29：読めて健全だった人（と名簿から外れた人）だけ「終わった機会」とする。HOT_MIN_USD 未満の人は数分に 1 回しか読まないので、前は読まない回ごとに終わりになり、同じ利益と依頼を何度も数えた
    gone = READ | (set(eps) - set(state.get("borrowers", {})))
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
    tried = {b: t for b, t in state.get("tried", {}).items() if b in bad_set}
    state["tried"] = tried
    # 12-27：前に試したのが古い人から（通らない 4 人がずっと枠を占めない）。12-29：いちばん大きい人（借入 × 健全度＝担保のおよその額）は毎回試し、残りの枠は
    # HOT_MIN_USD 以上の人を先にする（試した控えはその回に読まない人の分が消えるので、小口が「まだ試していない人」として毎回前に出て、大きい人が後回しになっていた）
    ready = sorted((x for x in bad if x[0] not in skip), key=lambda x: -x[1] * x[2])
    todo = ready[:1] + sorted(ready[1:], key=lambda x: (x[1] * x[2] / 1e18 < HOT_MIN_USD, tried.get(x[0], 0)))[:MAX_CANDIDATES - 1]
    # 12-19 23:00：試算の持ち時間は読み終わってから数える（読みが STEP_BUDGET_SEC を超えた回に、試算の前で時間切れになっていた。
    # fb_liq_aave2_poly_3f4a は 307 回で機会 0 だった。notes/fb/2026-12-19-2300-fix-sim-starved-by-reading.md）
    deadline = max(deadline, time.time() + 14)
    for user, _debt_base, hf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        if base_usd <= 0 or native_usd <= 0 or gas_price <= 0:      # 12-27：ガス単価 0（読み違い）を、ガス代 0 の黒字と数えない
            fail(res, "price_unreliable", "基準通貨かネイティブの価格かガス単価が取れない")
            continue
        try:
            positions = positions_of(state, user)
            pair = pick_pair(positions, prices, state["unit"], base_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        if pair is None or pair["amount"] <= 0:      # 割れているのに担保か借入が見えない＝値段か残高が欠けた。12-27：6 時間休ませず、次の回に読み直す
            fail(res, "price_unreliable")
            skip[user], tried[user] = t0 + SKIP_FAIL_SEC, t0
            continue
        if min(pair["debt_usd"], pair["coll_usd"]) < MIN_DEBT_USD:
            blind = any(prices.get(p["asset"], 0) <= 0 for p in positions)      # 大きい方の値段だけが欠けて、小さく見えているかもしれない
            fail(res, "price_unreliable" if blind else "dust_skipped")
            skip[user], tried[user] = t0 + (SKIP_FAIL_SEC if blind else SKIP_DUST_SEC), t0
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            pair, best = best_of(state, user, positions, prices, base_usd, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        if best or any(not k.startswith("rpc_") for k, _ in reverts):      # 通信の失敗だけの回は「試した」に数えない
            tried[user] = t0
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
        p_usd = paid_usd(best["profit"], best, pair, prices, state["unit"], base_usd)      # 受け取る通貨で数える
        cost, net = net_usd(p_usd, gas, gas_price, native_usd)
        c.update({"result": "sim_ok", "src": best["src"], "hops": len(best["route"]), "paid": best["paid"], "exit_hops": len(best["exit"]), "profit_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        if not best["sendable"]:      # 利益を CASH_OUT に替える道が無い → 借入の通貨が手元に残る取引になるので、依頼を出さず数えもしない
            fail(res, "sim_revert_route")
            revert_detail["no_cash_exit"] = revert_detail.get("no_cash_exit", 0) + 1
            c["result"] = "no_cash_exit"
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        # 本番の依頼。送り先は送る係（live の固定のプログラム）がデプロイした契約に決まる。
        # minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方（それ未満なら契約が取り消す。12-18 P69）
        me = executor()
        if me is None:           # 共有の契約がまだ無い間は、プラスを数えるだけで依頼は出さない
            res["no_executor"] = 1
        elif ask_ok(state, eps, user, t0):
            res.setdefault("intents", []).append({
                "chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル",
                "data": "0x" + run_data(me, best["lender"], pair["coll"], pair["debt"], user, best["amount"], best["route"],
                                        min_profit_floor(best["profit"], p_usd, cost), best["exit"]).hex()})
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
        "sim_positive_now": positive_now, "open_episodes": len(eps),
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


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"

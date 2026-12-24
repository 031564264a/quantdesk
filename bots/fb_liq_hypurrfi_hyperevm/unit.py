"""fb_liq_hypurrfi_hyperevm：HyperEVM（chainId 999）の HypurrFi Pooled（Aave v3 型、Pool 0xceCcE0EB9DD2Ef7996e01e25DD70e461F918A14b）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：builder-fable-pc（Claude Fable 5.2、2026-12-25）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
earner.md の優先順 0e：型 × チェーンの表の「HypurrFi Pooled｜Hyperliquid L1｜180 万ドル｜無し」を埋めた。

期待値：ほぼ 0（月に 0〜数ドル）。12-04〜12-08（ブロック 53,022,690〜53,390,042）の値下がりの 5 日で清算 136 件・清算者 12 者、返済の合計は約 3,368 ドルだけ（いまの値段で換算。100 ドル超は 7 件、最大 695 ドル）。
  借金の 87% は WHYPE（約 142 万ドル）で、担保は kHYPE・WHYPE・wstHYPE（同じ値動き）なので、値下がりでも大口は割れない。大きい件は相手が高いガス価格（約 440 gwei）で取るので、60 秒ごとの見張りでは lost_race が大半の見込み。
うまくいっている印：reserves が 19、accounts_known が増え、hot・nearest・debt_total_usd が出る。清算が出た日に sim_positive_step が 1 以上。
だめな印：fail_kind に market_config_bad・rpc_range・rpc_denied が毎回。割れた人が居るのに sim_revert_route・sim_revert_swap だけ。race_cum が lost_race だけ。
待っている出来事：UETH・UBTC・HYPE の値下がり。最後に見えた清算：2026-12-08 23:20 UTC ごろ、ブロック 53,390,042（53,500,000〜54,711,008 は未確認＝依頼 builder-fable-pc-20261225-0150-hypurrfi-liqs の答え待ち。直近 54,711,008〜54,771,008 は 0 件）。次は値下がりの日。一度きり：いいえ。
  （12-25 04:50 追記、earner-fable-pc）名指しできる出来事：借り手 0xc26b06d76bed92eedc596523bde1f85eb19d9901（E-Mode 1＝担保の割合 95%・報奨 3%。担保 71.56 WHYPE、借入 44.67 wstHYPE＋21.52 WHYPE＝4,172 ドル）の
  健全度は、wstHYPE の利回りと利息で 7 日に 1.0008433（ブロック 54,180,200）→ 1.0004789（54,782,000）とまっすぐ下がっている。このままなら 1 を割るのはブロック 約 5,557 万（2027-01-03 05 時 JST ごろ）。
  割れた時の見込み：WHYPE の借入を WHYPE の担保で清算すれば売り場を通らず、返済の 3%（半分なら 約 20 ドル、全部なら 約 40 ドル。プロトコルの取り分は未確認）。成績の nearest の cross_in_sec が残りの秒。
  12-25 04:50 の変更：best_of が 2 番目の借入（同じ資産の担保があれば売らない組）も試算する／nearest に cross_in_sec を出す。前：この借り手で試す組は wstHYPE だけ（売り場 1 段）→ 後：WHYPE どうしも試す。

まねた相手（この Pool の LiquidationCall のログ 53,000,000〜53,500,000 と受領書を 12-25 01:40 ごろ公開ノードで読んだ）：
  契約 0x680f9ff92cb601d8cfd840d0ccff5d28e492fab7（送り主 0x1fe28f35efcbd751ae6bea1e1be677eafee0f686、関数 0x56d04439。8 件・返済 約 1,531 ドル＝金額で 1 位）
    0x4aff41055f261ed28760c0a571f90c1869d773ece11b650c58474256ec2ea2c1（ブロック 53036409。695.45 USDT0 を返済 → UBTC 0.0156048 を受け取る → UBTC/WHYPE 0.3% の 0x0d6ecb91 で 11.917 WHYPE →
      Algebra 型の WHYPE/USDT0 0xaad2e0b0 で 735.02 USDT0 → 返す → 残り 39.57 USDT0。ガス 790,032・0.3454 HYPE）
    0x9fcb2ff6f165cc7d81622a249c007a71412781e04ec0cb174dd1616366e7da4e（53166715。UETH → WHYPE を 0x2091fd01 で売り、残り 0.7153 WHYPE。ガス 0.3594 HYPE）
  契約 0xbc7ac8e4bec8c15525c99aaa826738431686e82a（送り主 0x32d287c2…、関数 0xf056eaaa。29 件・約 697 ドル）
    0xd46dea528a3ff4b0b754042ce3445c0c1b63049f80d0927f4c2e0f1d61ce4438（53079678。348.74 USDT0 を返済 → kHYPE 6.2202 → kHYPE/WHYPE の 0x705d5dda で 6.3981 WHYPE → Algebra 型の 0x20e6e73c で 361.68 USDT0 → 残り 12.94 USDT0。ガス 0.0535 HYPE）
  同じチェーン・同じ型の勝者：HyperLend の清算 0x7a0ea1f770eef7e6e4d1233a76db16f797c872b5（証拠 0xf1ee11ded1ed937542b1b79e2bdb27682b5c7d8b65c5c53a7255804ebc4febd3。Morpho のフラッシュ → liquidationCall → 同じ売り場。notes/earners/hyperevm-0x7a0ea1f7.md）。
12-25 01:40 に読んだ中身：getReservesList() 19 資産、provider 0xa73ff12d…（getMarketId() ＝ "HypurrFi Mainnet"、aToken の名前は「… Hypurr」）、FLASHLOAN_PREMIUM_TOTAL ＝ 5。借入 約 162 万ドル
  （WHYPE 141.5 万・USDXL 4.8 万・wstHYPE 4.2 万・UBTC 3.1 万・USDT0 1.7 万・USDC 1.5 万・USDe 1.6 万）。凍結は WHYPE・USDT0・USDC 以外の 16 資産（清算はできる）。フラッシュは USDXL だけ止まっている。
借り先：Morpho（0x68e37de8…、手数料 0。WHYPE 41.8 万枚・USDC 466 万・USDT0 138 万・USDe 6.3 万がある）→ 足りなければ Pool 自身（0.05%）。USDXL は Morpho に 0・Pool のフラッシュも止まっている＝借りられないので試算は取り消しになる（依頼は出ない）。
売り場：Uniswap v3 型の工場 2 つ（0xff7b3e8c…・0x07e60782…）と刻み幅で引く工場 0x32b9da73…（どれも uniswapV3SwapCallback。プールのコードで確かめた）、Algebra 型の工場 2 つ（0xf77bd082…・0x5f95e92c…、algebraSwapCallback）。
  kHYPE/WHYPE は 0xa83d60b1（Algebra、約 104 万ドル）・0xbe352daf（0.01%、約 45 万ドル）。利益は WHYPE か USDC（送る係の CASH）で受け取り、ほかの借入は同じ取引で WHYPE に替える。

**本番は共有の実行契約**（live/shared/Executor.sol、審査済み）を使う。自分の契約は置かない。この単位が作るのは手順だけ（run_data）：
  借りる → liquidationCall → 担保を売る → 返す → 残り（利益）を WHYPE に替える。利益が minProfit に届かなければ全部取り消し。
やること（1 回 = 60 秒ごと）：資産・オラクルを読む → Borrow・Repay・LiquidationCall のログで借り手を集める → 全員は順に、割れそうな人は毎回 getUserAccountData で読む →
  割れていれば本番と同じ取引を eth_call（最低利益をわざと大きくし、NoProfit に出る額を読む）→ ガスを引いてプラスなら数え、依頼を出す → 他人の清算と見比べて won_race / lost_race / unknown を数える。
土台は bots/fb_liq_aave3_megaeth（借り手の読み・道探し・見比べは同じ）に、Algebra 型の工場（poolByPair）を足した。割り込みはしない。未確定の取引は見ない。自己完結（他の bot を import しない）。
未確認：借り手の一覧（さかのぼりが終わるまで見えない。前もって入れたのは 12-04〜12-08 に清算された 91 人だけ）、サーバーの中継でのログの幅、HyperEVM の共有の契約（まだ置かれていない）。測ったものは notes/fb/2026-12-25-0150-fb_liq_hypurrfi_hyperevm.md。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_hypurrfi_hyperevm"
CHAIN = "hyperevm"
RELAY = "http://127.0.0.1:8545/paper/hyperevm"

# ---------- 市場ごとの設定（2026-12-25 01:38〜01:50 に tools/rpc_quick.py で読んで確かめた。起動のたびにオンチェーンでも確かめる） ----------
POOL = "0xcecce0eb9dd2ef7996e01e25dd70e461f918a14b"       # HypurrFi Pooled の Pool。getReservesList() が 19 資産、provider 0xa73ff12d…（"HypurrFi Mainnet"）、FLASHLOAN_PREMIUM_TOTAL ＝ 5
EARNERS = ("0x680f9ff92cb601d8cfd840d0ccff5d28e492fab7", "0xbc7ac8e4bec8c15525c99aaa826738431686e82a", "0x429b6057c76da68c7d6e6143dad7fb1dfa992ec9",
           "0x86885a82046122aa8a7c43f579c3d64d559ee9a3", "0x31401a479269af3a42ec351cfebb3368944b335a", "0xa8fcef0f8959befccd10060df57e51fad3fb44cc",
           "0x7def8baa282818339edfffc28c450fd494499819", "0xbd017074387297bc1d0741aedf436f615fca050d", "0xf000042d2b48921c234f15d167e7874f594f303e",
           "0x372f85418ef5afeb82918a56ed5627c21df3c244", "0x6af220c1a698df43b0defee1dcf5964f9472c003", "0xd61d4e62dc1412d3092020abc8f6fa4f0d4a21c4")   # この Pool の LiquidationCall の liquidator（12-04〜12-08 の 136 件）
EVIDENCE_TX = "0x4aff41055f261ed28760c0a571f90c1869d773ece11b650c58474256ec2ea2c1"
WNATIVE = "0x5555555555555555555555555555555555555555"    # WHYPE（18 桁。ガスの通貨の HYPE と同じ値段）
WETH = WNATIVE                                            # 型の「WETH」の役（ラップした native）
USDC = "0xb88339cb7199b77e23db6e890353e22632ba630f"       # USDC（6 桁。symbol() で確かめた）
USDT = "0xb8ce59fc3717ada4c02eadf9682a9e934f625ebb"       # USD₮0（6 桁）
UBTC, UETH = "0x9fdbda0a5e284c32744d2f17ee5c74b284993463", "0xbe6727b535545c67d5caa73dea54865b92cf7907"
KHYPE, WSTHYPE = "0xfd739d4e423301ce9385c1fb8850539d657c296d", "0x94e8396e0869c9f2200760af0621afd240e1cf38"
EVIDENCE_ASSETS = (UBTC, USDT, KHYPE)                     # 相手の例の担保・借入
SEED_USERS = ()                                           # 前もって入れる借り手は下の SEED_HEX（清算された 91 人）
ZERO = "0x" + "0" * 40
MORPHO = "0x68e37de8d93d3496ae143f2e900490f6280c57cd"     # Morpho Blue（HyperEVM）。flashLoan は手数料なし。HyperLend の勝者の証拠の取引の貸し手
EVIDENCE_POOLS = ("0x0d6ecb912b6ee160e95bc198b618acc1bcb92525",      # 相手が売ったプール：UBTC/WHYPE 0.3%
                  "0xaad2e0b0ff0a4124f2d8e5bb9f0809a79b389bc0",      # Algebra 型の WHYPE/USDT0
                  "0x705d5dda03d170384eb43eb1aa692a6fc548306f",      # kHYPE/WHYPE（手数料 10）
                  "0x20e6e73c91a29d21bde672562a4b16649d66623e",      # Algebra 型の USDT0/WHYPE
                  "0x2091fd01b91ec5752e5a4b97be3a015e75813da0",      # UETH/WHYPE（手数料 1200）
                  "0xa83d60b1a9ca6dd1d0d2d9275c700114f2f3a8d6",      # Algebra 型の kHYPE/WHYPE（いちばん深い）
                  "0xbe352daf66af94ccf2012a154a67daef95facb91",      # kHYPE/WHYPE 0.01%
                  "0x728c8e4e89472b96bd2b830438e0cb458f141db9",      # Algebra 型の wstHYPE/WHYPE
                  "0x6c9a33e3b592c0d65b3ba59355d5be0d38259285",      # WHYPE/USDC 0.05%
                  "0xbd19e19e4b70eb7f248695a42208bc1edbbfb57d",      # WHYPE/USDT0 0.05%
                  "0xaf80230eb13222db743c21762f65a046bb5f5437",      # UETH/WHYPE 0.3%
                  "0x1adb022127b150559acd3aa8b02809cc001aae07")      # UBTC/USDT0（刻み幅で引く工場）
EVIDENCE_V2_POOLS = ()
ALL_EVIDENCE_POOLS = EVIDENCE_POOLS + EVIDENCE_V2_POOLS
CASH_OUT = WNATIVE                                        # 利益を受け取る通貨。借入がこれ以外（と USDC 以外）なら、同じ取引の中でこれに替える
CASH_DEC = 18
NO_EXIT = (WNATIVE, USDC)                                 # 借入がこれなら替えない（どちらも送る係の CASH の hyperevm にある）
MAX_EXITS = 3
STABLES = (USDC, USDT)                                    # 基準通貨の見分け用
MIDS = (WNATIVE, USDC, USDT)                              # 2 段の道の中継に使う通貨
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ("0xff7b3e8c00e57ea31477c32a5b52a58eea47b072", "0x07e60782535752be279929e2dffdd136db2e6b45")   # getPool(a,b,uint24)。プールは uniswapV3SwapCallback
V3_FEES = (10, 100, 500, 1200, 1500, 3000, 10000)         # 0x07e60782… は 10・1200・1500 のような手数料で引く
ALG_FACTORIES = ("0xf77bd082c627aa54591cf2f2eaa811fd1ab3b1f3", "0x5f95e92c338e6453111fc55ee66d4aafcce661a7")  # Algebra 型（poolByPair(a,b)。swap の形は同じ、呼び返しは algebraSwapCallback＝共有の契約にある）
CL_FACTORY = "0x32b9da73215255d50d84feb51540b75acc1324c2"  # getPool(a,b,int24 刻み幅)。プールは小さい写し（実体 0xa421f7aa… に uniswapV3SwapCallback）
SYNC_FACTORY = ZERO
CL_TICKS = (1, 10, 50, 100, 200)
V2_FACTORIES = ()
MAX_FACTORIES = 0            # 工場は上に全部書いた（相手のプールの factory() からは足さない）
NATIVE_USD_FALLBACK = 0.0
NATIVE_MIN_USD = 0.2         # HYPE がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.0             # HyperEVM は L1 に載せる分が無い
LOG_CHUNK = 20_000           # 公開ノードは 50,000 ブロックまで受けた（12-25）。中継では未確認（断られたら半分にする）
BACK_MAX = 54_800_000        # さかのぼる上限（チェーンの始まりまで）

SIM_GAS = 2_400_000          # 試算のガス上限。HyperEVM の小さいブロックは 300 万まで（相手の清算は 67 万〜125 万）
DRY_ADDR = "0x00000000000000000000000000000000000fb2b7"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"   # 仮の owner（eth_call の from に使うだけ。RUNTIME の owner と同じ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 250
CHUNK_UP_OK = 40          # 古い側がこの回数続けて読めたら、縮んだ幅を 2 倍に戻す（12-25：fb_liq_aave3_main_eth で断り 3 回のあと 2,000 → 250 に縮んだまま、さかのぼりが 8 分の 1 の速さだった。P139 の写し）
SLOW_UP_OK = 4            # 時間切れで縮んだ時は、この回数で 2 倍に戻す（12-25：混雑の時間切れでも 40 回待つと、Ethereum で 2,000 → 500 に縮んだまま戻れなかった）
BACK_TIMEOUT = 10         # さかのぼりの 1 回の待ち（30 秒の時間切れの間、割れた人を見られない。時間切れでも幅を縮める）
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで
FWD_CHUNKS = 3
BACK_CHUNKS = 8           # 古い側：1 回に最大 40 万ブロック（公開ノードなら 1 時間ほどで始まりまで読める見込み）
FWD_START = 20_000
FWD_MAX_LAG = 200_000     # 新しい側がこれより遅れたら先頭近くへ飛ばす
MAX_BORROWERS = 12000     # 毎回読むのは割れそうな人（hot）だけ。全員は少しずつ順に読む
MC_CHUNK = 100
SWEEP_CHUNKS = 6           # 1 回に順に読む人数 ÷ MC_CHUNK（12,000 人なら約 10 分で 1 周）
HOT_HF = 1.10              # これより低い人を毎回読む
HOT_N = 400
HOT_MIN_USD = 50.0         # これより小さい借金の人は毎回の枠に入れない
ASK_GAP, ASK_MAX = 60, 10  # 割れたままの人の依頼を出し直す間隔（秒）と、同じ機会の回数の上限（空振りのガス代を抑える）
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 8
# 返済額（借入に対する割合）。相手のプール（USDC 約 13 万ドル）は浅く、12-05 の最適は借金の 1〜5% が多い（小さい借金は全部）
SIZES = ((1, 1), (1, 2), (1, 5), (1, 10), (1, 20), (1, 40), (1, 80), (1, 160))
REFINE = ((3, 2), (3, 4))  # いちばん良い大きさの前後
PROBE = (1, 20)            # 道を比べるときの大きさ
PROBE2 = (1, 160)
TOP_ROUTES = 2
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない（相手の例は返済 2〜9.4 ドルで +0.02〜0.40 ドル）
SECOND_DEBT_MIN_SHARE = 0.1   # 2 番目の借入が、いちばん大きい借入の 1 割以上なら試算する（12-25）
SAME_ASSET_MIN_COVER = 0.5    # 2 番目の借入と同じ資産の担保が、その借入の半分以上あれば、売らない組を先に選ぶ（清算は 1 回に借入の半分まで）
CROSS_KEEP_SEC = 7 * 86400    # 割れる時刻の見積もり：いちばん古い読みを持っておく長さ
HEAVY_BUDGET_SEC = 5      # さかのぼりに使う時間の上限（1 回）。越えたら残りは次の重い回に回す
# 前もって入れた借り手：12-04〜12-08 に清算された 91 人（頭の 0x は省く。うち 89 人を 12-25 01:45 に読むと、借金が残っていたのは 79 人・合計 約 2,301 ドル）。ほかは単位が自分でさかのぼる。SEED_FROM〜SEED_TO は「読み終わっている範囲」で、0 は「無し」
SEED_FROM, SEED_TO = 0, 0
SEED_HEX = """
00e0d36b40a6eb5f06209fa757d8096e9b6d5160 02c2bb336e07a3357fecb3c324fe4315c8f2d66a 0ab49fcbdcf3d8d369d0c9e7cd620e668c98c296 0b941bd3d606621d952a8e47e91537414085bac2
11a92be1f16ab639c8187c4bc5f99bcc91ffe41e 1205f66f46dae68a46c2d7351e852325ba73dad5 12eb28cc77447f7b67bf7e62a24113f1410e0e35 143a7f6ecc30474622372d8136fef57cf0b711bd
1609203e0f601943a69a215a5140201ad66c2bd0 16f665da6d806760afc317ee29ef2fef2ff4976e 183a2e29b66a0b4c25538b9fce267b7c30fa073c 1ba30027ed6fa6b6354d3d7cf80f416c6ab748c6
1e07c4ce7d95d3dddc14c6536b1f1fd1a00c7c7e 20b277c9197ea3bde15932bcf89f0de3a0836135 20c0f23fb1e326801cfb177de08fcb54b7c534dd 2134531ba13e13cc17621c4ca34d6a9f9857ef54
243bcac738bfab6f9b50e19c18f77aec3e373a8b 24a7307490ec6ac0f122fa4105fbabbddafa4862 24e32bb964721dfac9dee9e9ff71ac476652e8ef 29b0de983f37da326e0756482a6e624c8a5aba41
2b848a6234023ec37b51fbd6deb193bb6d18de8c 2ea3c3ba28a0022ab30a93309cf654f4083f6f98 318b53c7ff1cffe349a000b9c560d4b55b281dfd 3561a931eb40742f60e7fee13bb4ba575329389b
389d12c65aef4eb97b23a8bb6096880e9d337508 3f3c61e7b3fda491cafecb644fd3b682b4ca8777 42f8ec52b2b78aecc6cdbbbdd086a6b15c5cdce6 47cd78b6a862a2dd91f468aa6722fead2d827b2c
47ce96e23777794066fbec779bd22c6b36ea1c08 4b35954835a7fd026b24388647418e0c864f578a 4e0c5b28d77de51291aed016c59472ce2d36447f 5235282a86344171eeca2e6e1936f7aaf22855fb
5573a7b65ac109d7d6335800154fa99b816d430a 565a0d00e406143be6c711c1aa750e76b7a3fa43 5777d24942f7044e13a8d08771112ceae1973abf 58f2b059387ca0bd613e720ab0c55c872e11e9ca
61b35e240c404399b8197468aeaecac51d4f86fe 61b83001275859a8f147adc5d989c915a2efa410 61cdf20267c144813716b8b7fc3fb876415e1a8b 6373f04fd6ae741ef1546100280a8f6476ccd316
65910c2fe5db4f036b730c0d8638f733335b53b3 67be7dd5a9a4502ab10913cf49f48f7231dec831 699562bb3b57a0b6c667bf73a0b8e402521a5533 6af762194a1e1e229e921b899e43c15f539f5d28
6d1cb6866936cb30a1557168339ed10aa7b5eb68 6e6c4e6102bf86d4c02422642542aa675f5fc9aa 70055e36798c2f94bf0913027ffc7159d5b8755c 72428d6258321937e0c5404b873275dad9502f7a
727713ddd3bf708e82edfe0ea22b398853ac1cf2 76b173f37cb39f288c2b97a8bea9bf96b643c485 79d1c388f35a39f547e39e8105c47686d6ec065a 84db8b4d990c696f05e66e5a2e89845026118a69
85b125f0fc03b6ffe6cd4c5dd0d25f6b752f172a 87fcc4fae5bd90f6b5339404a63bd4fef2e16d61 8f4cce40fad62bf40c7c595089970ac78ee8dbf1 92933db9cb6b9ec4482aba7a690d544aeb7a79e3
959b954fb7389e8728d4da966528019e02175c82 989923d33be0612680064dc7223a9f292c89a538 9c3c3aa9918a37d753f0acac7dd669eb1c802389 a1743d38b1f576b11f999ab7f413049a555fe51c
adfc30c49ff44861d4662d7b4752a0d86511d652 ba505e998e89682839dbfe30e8cb9aabc16ae4eb ba8276e44a57a5903b8ee414eaaefb981ca141ae baa13f7f6c7f7b03858c6d6360a300d4f4f18c1b
bcf31001c785ae437442c89e36cf10c58f89342b bfb34367f046e3ba03af5903b48bd612d1281d52 c499aad0de80c882093e3a580743c9608375e16c c54daec8c640418115efdea02d09417649e5e5ce
c5e3bc77fcb8dfbb9e1d7f47a86b0d6736106b01 cb67ca8eba2b3ce81ced9c4343717f4f609481b7 cc6d54f497dc40673e1d47bda78ad6499e1aec47 cd39f27ffd5dc1570ad752cfb1a448280cfdf533
cfacd8a45acaa3758de2ffad8d7a948f187479be d0cbc074a92a19503836cd7496d75c447daee362 d1408ca80efb04f45c74f9e410bf9f6bfcdf4ed1 d49757004a26b6cd3d2cca3239d6ceca79dd60df
d79606464f1f80f218cb9b3087dc1a4e783770bc e020c1746ea844a507d969bcd83ad673670ab0bf e410782e6fffe9dd001ca6c06721dc2dee0d5463 eaef5143befb48e36b409b1b37fa9d13c4c22d19
eb6ac23b5e6c6e1b0190d5b7c754ab20019a6520 ef4d60032be235d2650ca729cc262c618d5bb277 f24febc3d8bc0b9805463fc939c5648a8eb545ed f3cf7f6192fa0bf34f07b3d5f5b4fd2aada1888f
f5bc75c5ce5700a899ddc124ba6f2d13bc95362a f6072b9388de3f7dd2581a949093909f59718364 f71f0d8f599bc6fbb9e2dbf4093633d8dfe1aff3 f7d48932f456e98d2ff824e38830e8f59de13f4a
f839f36b920f3f1d33fcce2c4430f3f31b90d29a f97bd1e4b217e9834c2b361b0cb2128d2c019dc7 ff0165907b36158eb03e6e2cee02d63d64ee049a
"""
STEP_BUDGET_SEC = 40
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
S_ALGPOOL = sel("poolByPair(address,address)")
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
    if lender == POOL:
        steps = [(POOL, POOL, ZERO, 0, S_FLASH + encode(["address", "address", "uint256", "bytes", "uint16"], [me, debt, amount, encode([STEP], [inner]), 0]))]
    else:
        steps = [(lender, lender, ZERO, 0, S_MFLASH + encode(["address", "uint256", "bytes"], [debt, amount, encode(["address", STEP], [debt, inner])]))]
    cur = debt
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


def pick_pair(positions, prices, unit, base_usd, exclude=None, skip_debt=None):
    """借り手の建玉から（担保の資産, 借入の資産, 借入の量）を選ぶ。借入はドルで最大、担保はドルで最大。
    positions：[{"asset", "dec", "coll", "debt"}]
    skip_debt を渡すと、その資産を除いた借入から選ぶ（2 番目の借入）。このときは、借入と同じ資産の担保があればそれを先に選ぶ（売らずに済む）。"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), unit, base_usd)  # noqa: E731
    debts = [p for p in positions if p["debt"] > 0 and prices.get(p["asset"], 0) > 0 and p["asset"] != skip_debt]
    colls = [p for p in positions if p["coll"] > 0 and prices.get(p["asset"], 0) > 0 and p["asset"] != exclude]
    if not debts or not colls:
        return None
    d = max(debts, key=lambda p: val(p, "debt"))
    c = max(colls, key=lambda p: val(p, "coll"))
    if skip_debt is not None:
        same = [p for p in colls if p["asset"] == d["asset"] and val(p, "coll") >= val(d, "debt") * SAME_ASSET_MIN_COVER]
        c = same[0] if same else c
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
    v = {"t": now, "factories": facs[:MAX_FACTORIES], "factories_v2": facs2[:MAX_FACTORIES], "fees": list(V3_FEES), "pools": pools}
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
    for fac in ALG_FACTORIES:
        out.append((fac, S_ALGPOOL + ab, 0))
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
        seen.update(read_accounts(state, list(dict.fromkeys(hot + todo))))
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "accounts:" + str(e)[:120])
        seen.update(read_accounts(state, hot[:MC_CHUNK]))       # 重いときも、いちばん割れそうな人だけは読む
    live = {b: v for b, v in seen.items() if v}
    near = sorted((v[1], b) for b, v in live.items() if v[0] >= HOT_MIN_USD and v[1] >= 1)[:3]
    res.update({"hot": len(hot), "accounts_known": len(seen), "with_debt": len(live), "debt_total_usd": round(sum(v[0] for v in live.values())),
                "nearest": [{"user": b, "hf": round(h, 5), "debt_usd": round(live[b][0], 2), **cross_eta(state, b, h, time.time())} for h, b in near]})
    state["hf_first"] = {b: v for b, v in state.get("hf_first", {}).items() if b in {x for _, x in near}}
    fresh = set(hot) | set(todo)
    return sorted(((b, v[0], int(v[1] * 1e18)) for b, v in live.items() if b in fresh and 0 < v[1] < 1), key=lambda x: -x[1])


def cross_eta(state, user, hf, now):
    """健全度が利息や預かり証の利回りでゆっくり下がる人の、1 を割る見込みの時刻（12-25。0xc26b06d7… は 7 日で 1.00084 → 1.00048 とまっすぐ下がっていた）。
    最初に読んだ値（CROSS_KEEP_SEC より古くなったら取り直す）と今の値を結んだ線で見積もる。上がっている・読みが 10 分未満なら何も返さない。"""
    first = state.setdefault("hf_first", {})
    f = first.get(user)
    if not f or now - f[0] > CROSS_KEEP_SEC:
        first[user] = [now, hf]
        return {}
    dt, dh = now - f[0], f[1] - hf
    if dt < 600 or dh <= 0 or hf <= 1:
        return {}
    return {"cross_in_sec": int((hf - 1) / (dh / dt)), "hf_per_day": round(-dh / dt * 86400, 8)}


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
    exits = exits_for(state, pair["debt"], now)      # 利益の道。無ければ替えずに試算する（その機会の依頼は出さない）
    paid = CASH_OUT if exits and exits[0] else pair["debt"]
    cash = 0
    if MORPHO != ZERO:
        (ok, r), = multicall([(pair["debt"], S_BALANCE + addr_word(MORPHO))], block)
        cash = word_int(r) if ok and len(r) >= 32 else 0

    def attempt(route, num, den, ex=None):
        amount = pair["amount"] * num // den
        if amount <= 0 or time.time() > deadline:
            return None
        ex = (exits[0] if exits else []) if ex is None else ex
        lender = lender_for(pair["debt"], amount, cash)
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
        return {"src": "morpho" if lender != POOL else "pool", "lender": lender, "route": route, "amount": amount, "profit": profit,
                "data": run_data(DRY_ADDR, lender, pair["coll"], pair["debt"], user, amount, route, 1, ex), "exit": ex, "paid": paid, "sendable": bool(exits)}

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
            pair, best = alt, b2
    # 12-25：2 番目の借入も試す。いちばん近い借り手 0xc26b06d7…（担保 WHYPE 4,394 ドル、借入 wstHYPE 2,851 ドル＋WHYPE 1,321 ドル）は、
    # WHYPE を返して WHYPE を受け取れば売り場を通らない。借入の通貨が違うので、受け取る通貨のドルで比べる。
    second = pick_pair(positions, prices, state["unit"], base_usd, skip_debt=pair["debt"])
    if second and second["debt"] != pair["debt"] and second["debt_usd"] >= max(MIN_DEBT_USD, SECOND_DEBT_MIN_SHARE * pair["debt_usd"]):
        b3 = simulate(state, user, second, now, deadline, reverts)
        usd = lambda pr, b: paid_usd(b["profit"], b, pr, prices, state["unit"], base_usd) if b else float("-inf")  # noqa: E731
        if b3 and usd(second, b3) > usd(pair, best):
            return second, b3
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
    asked = state.get("asked", {})
    todo = sorted((x for x in bad if x[0] not in skip), key=lambda x: asked.get(x[0], [0])[0])[:MAX_CANDIDATES]      # まだ頼んでいない人・頼んでから長い人が先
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
            positions = positions_of(state, user)
            pair = pick_pair(positions, prices, state["unit"], base_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        if pair is None or pair["amount"] <= 0:
            fail(res, "price_unreliable")
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        if min(pair["debt_usd"], pair["coll_usd"]) < MIN_DEBT_USD:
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
            if user in eps:
                eps[user]["sent"] = 1
        if user not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "t": int(t0), "net_usd": round(net, 6), "sent": int(me is not None)}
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

"""fb_liq_aave3_neverland_monad：Monad（chainId 143）の Neverland（Aave v3 の分家、Pool 0x80f00661b13cc5f6ccd3885be7b4c9c67545d585）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：稼ぎ手 earner-pc（Claude Opus 5.6、2026-12-24）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
earner.md の優先順 0e：型 × チェーンの表の「Neverland｜Monad｜419 万ドル｜無し」を埋めた。

期待値：静かな日は 0。値下がりの日に 1 件 0〜数百ドル（清算の上乗せは MON 系 15%・WBTC と WETH 10%・ドル 5%）。件数は未確認（依頼 earner-pc-20261224-1943-neverland-liqs の答えで決める）。
うまくいっている印：reserves が 14、accounts_known が増え、hot・nearest・debt_total_usd が出る。清算が出た日に sim_positive_step が 1 以上。
だめな印：fail_kind に market_config_bad・rpc_range・rpc_denied が毎回。割れた人が居るのに sim_revert_route・sim_revert_swap だけ。race_cum が lost_race だけ。
待っている出来事：MON・shMON・sMON・gMON（担保 約 40 万ドル）と WETH・WBTC・cbBTC（約 61 万ドル）の値下がり。最後に起きた清算：**未確認**。一度きり：いいえ。

まねた相手：**この Pool の清算者はまだ読めていない**（ログが 100 ブロックずつしか読めない）。型の元の勝者をまねる（優先順 0b・0e）：
  X Layer の Aave v3 の契約 0xa1018068bb72f2b9f309267ed48767b8ac19be93、取引 0xb754acf5292dda1711b37d4a70d2077dd03157ce1790ad0943e3d65dae45b75c
  （7,502.36 USDG を返済 → xETH を Uniswap v3 型のプールで売り 残り 597.24 USDG。受領書は bots/fb_liq_aave3_xlayer を作った回に読んだ）。
  Monad で同じ形（元手なし・Uniswap v3 で売る）を使った取り手：Morpho の清算者 0xce6b76eb09571147bfc033ae97f895874f53f510、取引 0x1096d07374eecd705c464ad7f0bf97598e5a4aafcbe411837a1dbe0fd1e7d8ea（残り 262.92 USDC）。
12-24 19:33 に公開ノードで読んだ中身：借入 約 417 万ドル（USDC 142 万・USDT0 112 万・AUSD 108 万・WMON 46 万・WETH 3.7 万・WBTC 2.3 万・hMON 1.3 万・cbBTC 0.9 万・XAUt0 0.6 万）。
借り先：Pool 自身のフラッシュは手数料 0.5%（FLASHLOAN_PREMIUM_TOTAL ＝ 50）と高いので、残高があれば Morpho（手数料 0。USDC 746 万・AUSD 313 万・WMON 444 万・WETH 1,797）から借りる。USDT0 は Morpho に 4,777 しかなく、足りなければ Pool。
売り場（残高）：WMON/USDC 0.3%（USDC 19.5 万・WMON 3,344 万）、WMON/shMON 0.01%（298 万・205 万）、WMON/AUSD 0.05%（PancakeSwap v3、936 万・AUSD 1.3 万）、WMON/sMON 0.01%、WETH/USDC 0.3%（3.6 WETH）、USDT0/USDC 0.01%（3,364）。
  ＝ MON 系の担保は数万ドルまで売れる。WETH・WBTC・cbBTC は浅い。earnAUSD・loAZND はほぼ売れない（試算が取り消しになる）。

**本番は共有の実行契約**（live/shared/Executor.sol、審査済み）を使う。自分の契約は置かない。この単位が作るのは手順だけ（run_data）：
  借りる → liquidationCall → 担保を Uniswap v3 型のプールで売る → 返す → 残り（利益）を送る係の「換金できるお金」に替える。利益が minProfit に届かなければ全部取り消し。
やること（1 回 = 30 秒ごと）：資産・オラクルを読む → Borrow・Repay・LiquidationCall のログで借り手を集める（新しい側＋古い側へさかのぼる）→ 全員は順に、割れそうな人は毎回
  getUserAccountData で読む → 割れていれば本番と同じ取引を eth_call（最低利益をわざと大きくし、NoProfit に出る額を読む）→ ガスを引いてプラスなら数え、依頼を 1 回出す →
  他人の清算と見比べて won_race / lost_race / unknown を数える。
土台は bots/fb_liq_aave3_plasma（借り手の読み・道探し・見比べは同じ）。割り込みはしない。未確定の取引は見ない。自己完結（他の bot を import しない）。
未確認：この Pool の清算の件数と相手、サーバーの中継（paper/monad）での 1 回の時間、借り手の一覧（種なし。さかのぼりは 1 日 約 430 万ブロックで、全部で 1 か月ほどかかる見込み）、過去の清算の再現。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aave3_neverland_monad"
CHAIN = "monad"
RELAY = "http://127.0.0.1:8545/paper/monad"

# ---------- 市場ごとの設定（2026-12-24 19:32〜19:50 に tools/rpc_quick.py で読んで確かめた。起動のたびにオンチェーンでも確かめる） ----------
POOL = "0x80f00661b13cc5f6ccd3885be7b4c9c67545d585"       # Neverland の Pool。getReservesList() が 14 資産、provider 0x49d75170…、FLASHLOAN_PREMIUM_TOTAL ＝ 50
EARNERS = ("0xa1018068bb72f2b9f309267ed48767b8ac19be93",)   # 型の元の勝者（X Layer）。この Pool の清算者は読めたら足す
EVIDENCE_TX = "0xb754acf5292dda1711b37d4a70d2077dd03157ce1790ad0943e3d65dae45b75c"   # X Layer の取引（Monad の取引ではない）
WNATIVE = "0x3bd359c1119da7da1d913d1c4d2b7c461115433a"    # WMON（18 桁。Pool の資産なのでオラクルに値段がある）
USDC = "0x754704bc059f8c67012fed69bc8a327a5aafb603"       # USDC（6 桁）。借入がいちばん多い
USDT = "0xe7cd86e13ac4309349f30b3435a9d337750fc82d"       # USDT0（6 桁）
AUSD = "0x00000000efe302beaa2b3e6e1b18d08d69a9012a"       # AUSD（6 桁）
WETH = "0xee8c0e9f1bffb4eb878d8f15f368a02a35481242"       # WETH（18 桁）
SHMON = "0x1b68626dca36c7fe922fd2d55e4f631d962de19c"      # shMON（18 桁）
EVIDENCE_ASSETS = (WNATIVE, USDC)
SEED_USERS = ()
ZERO = "0x" + "0" * 40
MORPHO = "0xd5d960e8c380b724a48ac59e2dff1b2cb4a1eaee"     # Morpho（Monad）。手数料 0 で借りる（flashLoan(address,uint256,bytes)）。fb_liq_morpho_monad と同じ番地
POOL_LENDS = True         # 清算する Pool から借りられるか（Aave v3 型は flashLoanSimple がある。手数料 0.5%）
EVIDENCE_POOLS = ("0x659bd0bc4167ba25c62e05656f78043e7ed4a9da",      # WMON/USDC 0.3%（Uniswap v3）
                  "0x1f86a9f2441cac9b942cfb5445530cdbb28717ed",      # WMON/shMON 0.01%
                  "0xd5b70d70cbe6c42bcd1aaa662a21673a83f4615b")      # WMON/AUSD 0.05%（PancakeSwap v3）
EVIDENCE_V2_POOLS = ()
ALL_EVIDENCE_POOLS = EVIDENCE_POOLS + EVIDENCE_V2_POOLS
CASH_OUT = USDC                                           # 利益を受け取る通貨。借入がこれ以外なら、同じ取引の中でこれに替える
CASH_DEC = 6
NO_EXIT = (USDC, WNATIVE)                                 # 借入がこれなら替えない（送る係の CASH の monad は WMON・USDC だけ）
MAX_EXITS = 3
STABLES = (USDC, USDT)                                    # 基準通貨の見分け用
MIDS = (WNATIVE, USDC, AUSD, USDT)                        # 2 段の道の中継に使う通貨
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ("0x204faca1764b154221e35c0d20abb3c525710498", "0x0bfbcf9fa4f9c56b0f40a671ad40e0805a091865")   # Uniswap v3・PancakeSwap v3（どちらも getPool(a,b,uint24) が上のプールを返した）
V3_FEES = (100, 500, 2500, 3000, 10000)
CL_FACTORY = ZERO
SYNC_FACTORY = ZERO
CL_TICKS = ()
V2_FACTORIES = ()
MAX_FACTORIES = 4
NATIVE_USD_FALLBACK = 0.0
NATIVE_MIN_USD = 0.0005      # MON（12-24 は 0.0087 ドル）がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.0             # Monad は L1。別の欄の費用は無い
LOG_CHUNK = 100              # monad の eth_getLogs は 100 ブロックずつ
BACK_MAX = 135_000_000       # さかのぼる上限（チェーンの始まりまで）

SIM_GAS = 10_000_000         # 試算のガス上限（相手の清算は 105 万〜131 万）
DRY_ADDR = "0x00000000000000000000000000000000000fb2ae"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"   # 仮の owner（eth_call の from に使うだけ。RUNTIME の owner と同じ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 25
CHUNK_UP_OK = 40          # 古い側がこの回数続けて読めたら、縮んだ幅を 2 倍に戻す（12-25：fb_liq_aave3_main_eth で断り 3 回のあと 2,000 → 250 に縮んだまま、さかのぼりが 8 分の 1 の速さだった。P139 の写し）
SLOW_UP_OK = 4            # 時間切れで縮んだ時は、この回数で 2 倍に戻す（12-25：混雑の時間切れでも 40 回待つと、Ethereum で 2,000 → 500 に縮んだまま戻れなかった）
BACK_TIMEOUT = 10         # さかのぼりの 1 回の待ち（30 秒の時間切れの間、割れた人を見られない。時間切れでも幅を縮める）
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで
FWD_CHUNKS = 8            # 1 回に最大 800 ブロックまで追いつく（30 秒で約 100 ブロック進む）
BACK_CHUNKS = 15          # 古い側：1 回に 1,500 ブロックずつ（1 日 約 430 万ブロック ＝ 約 15 日分）
FWD_START = 300
FWD_MAX_LAG = 20_000      # 新しい側がこれより遅れたら先頭近くへ飛ばす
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
# 前もって集めた借り手は無い（0 人）。単位が自分でさかのぼる。SEED_FROM〜SEED_TO は「読み終わっている範囲」で、0 は「無し」
SEED_FROM, SEED_TO = 0, 0
# 12-25 17:55 earner-fable-pc が集め、paper-judge が確かめて入れた：Pool の Borrow のログを公開ノード rpc4.monad.xyz から 100 万ブロックずつ読んだ（ブロック 51,900,001〜133,900,000 の 75 範囲、1,520 人）。
# （上の「無い」は写し元の説明で、この単位には下の一覧がある。一覧に無い人は、今までどおり自分でさかのぼって拾う）うち今も借金のある 417 人（借金の合計 4,237,962 ドル ÷ 市場 4,247,591 ドル ＝ 99.8%。前は自分のさかのぼりで 868,703 ドル＝20.5%）
SEED_HEX = (
    "0000b06460777398083cb501793a4d6393900000 00607dc7225968f9b89e1b08f41680b4720da3c6 00d2c498fb20d91d094b49b134088ef746d09c1f 01e14ac44edd526f919df72bb2751df65c4e234b "
    "021f4cdbcfa5853f8d71b5d697b103ea5efae2e9 02737067cf12318981db09989932dd22ad55e0c9 038201e05d140124952e34e31665420489288338 04318a254e86ed94c73428b24519b253ee63d4c5 "
    "05034bd67efb1fa71adc27f70485e4fc6dd5fab9 050fb28581e116a686f4c22040c0766b50369837 05ce37ce90965c1044987affd4eba28290d48872 06c392b9f6595615ad1694d784bb3542603828c0 "
    "070dd4b23d6fad35aa8a05352cc393e1c93d7348 07145fca1e1c50a54d06351d9f8aa52cf47b63b0 0765d3b2a4d874f78322b4115c37ff37857ce984 076961d228d16baf790411d90a4f1f04702e3972 "
    "078cd0a04ba02b7f31a02641aa10c6143f526942 0822c4ace70b56977e44f9c2d159a65f010887fc 08beafb2d62e6e4e84dfb7e7d5bcf6d6cc4c59e0 09269e8aca520177c83fb9d90ff0c32bcec9eb44 "
    "0a0c7c983455f683e104c0deaa9f02016c9b006c 0bd27fac898a59680b9dc92bb7378df610825e8d 0c48fa9566d777e713d5f19cc689750d7b8ef0a2 0c6816e83db6f413acd2d4db60f0d734382bde8e "
    "0ce3af098ed047ae8524ae08cdedb03bfc4a46d4 0cfab54e458ff946009bbb4dae857e8580f2d994 0cfcc924d30f86f8d2c8222e2dafc269ee1374ed 0e02ea7d2be27012c6a712c84662943a88ab1871 "
    "0ef44e0a5b51b1ac9c367cf1abb2faed5ffa7b22 0fc391e4b07187a10d940b54ba7e38cbf13cb2e0 0fded0cbe1eb597f95eebee15d0356018d85eaf1 10543b922dfefdf43e476b23a90d9fa8fa0d5f46 "
    "1158589564962ffbd1c99eb4863f062141998b49 122299770547e7485c2b53040f1fc3ae8295063e 122f23b63270d65e7ef2f52076d80ba5e2e97f26 128cd20fed92e031c1c71bd6b866d476affea818 "
    "132d56d7ca458fb1b267f3f02697eae20bc38468 13744e52648d4ac37cebc0bce4f4daf5c86ddf54 13a9da35a503bc99dc792d7fc34705d3c2d5f90b 13e5d54e08f61c1a5c2e97a3d316460961650933 "
    "14317db38f1468bf6c4437ef5001d4168c59092c 14bf68719667e02c66cf6dc7e3e62acb6e65c02e 163c0cca6214c705889f628028387a22ac38c02a 1701435c2fc28b6ca35a715e446c46d2c7c23d5c "
    "17a3a7383672a332415dc5996ff2ae47c0514463 1c0fb0ebe9e780a20a1ade8ab3ace1e0c80ba960 1c442427eee13121bc0ed42b7d32c34843c80bd5 1cdb6f3b9c48abc1093330e7865a2ef12d040a29 "
    "1d726486814e7e67f02d5d36fb9fed928b639bae 1d7cc81fc4f62f0b900e996be2f4ea76542459c8 1e395ec849b5512069b03b0c41bda7641c3205c9 1e622a160ee0558335b9b3c4e5d3543f402e6b40 "
    "1f95ea5914743a9038ddd2e0bc479c05523ad567 20940608c976cba373c3a1dc6eb181cb2f6c2504 20b074ac97f977d56d1ee73f0ed5a6e8b4b840c2 2222a256ea3f6acb7d5e2c9b33d61f1159e0c2d2 "
    "223f0713e77858c74c5957b8162fa09ad3389ad9 240f81138efd16fbe451d88ebef05299dc0c3fa6 2469ca8dfe67a261150c7403882fdf4f249ff18b 24789288ac6d33819d90e7a74ec485e77df402a5 "
    "24e7b8872590056113107d7e23cc02cb648b48a9 275ede1c26e4d23f294b9d593c1e06a752ef234d 2803c2df4cbfb581b03f5857ebc55c47f549d65a 284fa51204f1090c48e243e30d1c593a7d6bd90d "
    "287737a0706a0c1d3284408bdb33b5468499445e 289ca92cc4aa4b3475d966a3aa6bdd383f395254 28de668a8fbb8c8921e11c2f2f4a9ebbb2a85e0e 2900e2cdb5652c0a95ad3966a80bd56e59342cb0 "
    "291bc9aaae885625605429d8ef4aa25babe3966f 29273f5c394760e3116ccbc260f805065522bb13 29ac23948df7ba0ff99c08ce29a848d019d254f9 29f82d09c2afd12f3c10ee49cd713331f4a7228e "
    "2a349ae7ce2a5e892806de6c1eee2ab18afa7b33 2adea36da9c4ab96a1038d8654b12db9efc439b9 2cd815c2d9ccf3c0636ed6f18fa2a2746bddee5f 2dae38e98b98d8cdf949dc30312d9c900cbdb755 "
    "2ec0719e26b60f28022d64c768c127f0dd02d788 2f0e9e3ae41ba3d1952b1e103f0059c3ae48f685 2f63c097dc475483d6012bc8bc94ab8b5ba605c0 2f9e65a7b318b2a15e550ba51d3d207974971d97 "
    "30a9a971483b7b32dd7265b0b8887f2bd828802e 30b42fe918362d9b8306d0f0dcd33519a34b0b31 310e989c73b58591bb61596972b5019354f8b668 31f67ec9c38d0135168f04e2b15792c8b1bde1e7 "
    "324be9c2de5e347b361a3963b684e9ad8ca70e97 33a7f808a362d2c780d1c6eea9b52179a441fdf9 33b33cf285833f0f86ca7359f66b2ea85e8f7868 343de30bd356f26aa577a3df15a6d1e0acfa086a "
    "3496a0da043108ec81022ebecced3d0cf821a58d 3518161805a9fed34cb88c4ab459e4f2a2603a0d 38bfa80de1044155c936ec2942570fe56a297c8e 3a2c50d6892f53d55372857ee9939202699de928 "
    "3a485016229bb7d75657e1e7e9a686d04ab026fa 3b57a9e9f91abd5c8b1bd7c129ba96e9abb7e54c 3be9818a0a7fe9084d73abbd20156e2173f14a13 3cc4c7e7c84fd9ae467a8834fb9c05db9558472f "
    "3cd198ab0720d8b8ffe43347a5352c5116877d2a 3d0c12451029381cc8f03930d43d7d0425798b13 3dd20f9f50b4c54c0fd328875a18e3658739b3e1 3e8c91472fc50a8528e448ff501af9bf8c00cceb "
    "40801f86dafc518f14b2e476902fb100db6ecfb1 40b8165b554952558d14f402ad9a47f80710e094 4180617f34acf1eeac5f55dd67b4d88ce585b9ec 4249fd5eaf86591cd652ad77783c4f6e3d8e2184 "
    "427d114941b3819e8f7465b95e8c03751505c9f1 428a30b5fb310bc4e2cf6cf197c58fb913d31c95 4352537fd351d38a609103f7256d220f63c41e5b 437ac1e5a5ca82cb6a9096898b8d12d448254746 "
    "43c85f64b23972cf3a5cfe32391018f0c777aea6 440f0a26cbcba53e42caad0b7280b6ef952da578 44c9994f60d4695aa6d62c55bf3887039a252d5a 45284aad96829ccd756eaec3d1a54e316ebe2bb5 "
    "45dafc7dbc13c14e81bb8fe35cf2a5a228f9f0eb 46154fd8293f9df014ff244c496c0dca771bf236 46c245197ef740352a52ac6e3b249f299d7d0570 46dca9ddf4507f8133a6b58dbb594d2533dcb719 "
    "4760a0f1bcb3c23d04d7dad23ea3082ee591447b 48afe477f4c9439a9056525083d2f251e3402e5a 48dee86790684cba330b20492486f9fe3a58be58 49843e5d580fb2a4decf9f92b6c086e0d25da937 "
    "4b1acaf94f81eb3ba74cf8897c9d8ccfff8a82ca 4b2966593051cd485106b157e4b97fffac41be8d 4bd4449ab218c06989fb6ac7830e1d551436b429 4c23f74b7da9e62ef2c2286e848b6c91f7351b07 "
    "4c3c7bba317d83317bcc861714b74dccefac0d15 4c9c4166d1a728ab4af34d994d30c8d1390f9aa7 4de54c83d2e44d27e866ad1fe0d0da75ac6cad7e 4e10aa8c2af1b25013857852730ea89828a5bc49 "
    "4e605e58736ac8db39e01cf7c99e6364f53bcd11 4ef8baa152ed38cd446249a5f75c6579972c1fec 4f85c9e91c1b657b7ee7a0f45dd2e7b74921d17a 51c22ea8c5b47bde6303df57146bfb8a70ecf8c9 "
    "5332c640c3a73f3b5b9a42638fea27e814c0ce4e 533e237b2ec7f2bf11c07f69745b1fdd15d253fc 535792fee11d00e81cbb0bde4af170bb328a9455 53ad13397105abfe7adc90124fbd9468753ee10d "
    "53b178a4c5b74936b0a77b7b186110c0204f227f 5493fc1ec575ec0a3796f313f0292abca8f4ac26 54d14b35d37c277fd78d27fc2f54158d5645ed47 557ad7110186e45b26ec6d01b03bb00428a2cf37 "
    "56251dbea6321651853454e446c3fcc93a3c61c5 562aef6cd1d1716e9363de59b6540c39d9a71a86 568d16a127265736bd1c426e2ac97db947b6279f 56e272cccf89be591f63d521200cf6f06fd8bbcf "
    "579a1e8ae681035f0d00b69bcc97a2e23718c65f 58fe501381b782e92a395ba012975039eaaae356 591b5370de3a5c5c966bd3eeb540ef9cac960aff 5964e651d8a563dea34937a7fbf4e3edf0fba4e2 "
    "5967c5080b0cea77d6bfc133f3d926753b471501 59c2b6d0971bbc0d39aef7fc512bd4c7b86ca225 5aed44c1a3d0851ba630c17cf186c36a01027a21 5b1048669cd8a5cbbcd37ebb31ed834b2bfb30bb "
    "5b1231715107c61937f7dcc595a9b63cea64a809 5b771eb0da5a5460cb6c1bc0084db0df8b789955 5be5b180c07172160ff1898dcbce37fff61017b6 5bec0de5a5517144fee98279f3517a5ec457da2a "
    "5c383a695c333106059039824933e0c4fd1daa9b 5c55ca72a22fc30768126dcf8c53c05f050a299d 5c5b625a2a18a57f5f227df4b7c8ba2198e3fac4 5c77bf7c2d17af648b30565b8542269a5d950cbc "
    "5c9dd26d8878b54a78667253530af0ba2a23e89d 5c9e4460f3d6e27db74f35afb067d14b2df46caf 5d523d4f237234bd89711e85fd9252f44c54d2dd 5ed4418d8e95590eef80eed6beb0687c5b00bfcd "
    "5f2b3267ae6e5ccb06aef382da2c57bb9d86c334 61801e950d1bc24dc79fb1d0a0922699cd79e425 6277cc43c7bc76cddd5f6d59b12d713d9e4b835d 6367fa5f45885df12bd9313a19583f15a1a4bcf0 "
    "647212cef697cb4bdb7f94c438dc4fb6ad7c015f 6474226240876703a55f91d81075c8fa01ce9368 6560e513f49ff651f65ccb0d4dfcf6d2c59123be 66b33369524586788bbac9508e6b7f6a7e960e8b "
    "681dc8c61af9b492744910812453fc47a7addcd6 68f88409d00b959a2f5c4db8833b1b2752a0e25c 69f9f5664e7fdf200464d57ef362af659e464162 6a7c374bab963d1e61a39244639a37e42674948b "
    "6bc1aae9dcdc66143f53d80b243d856bdcf4e937 6e3ff151ba3aa9d58e75a86318c39dbecd4e7f2d 6e7317fcf6209b0254ceed46358543a427770b27 6f6011e7df72736fe5b5bd61ead71a689292e595 "
    "7023be3d401c281ff89e2366d1ffe8ff64aa0295 70375c92d1ce4d6e511f139b939a7318bf156710 71ad1a2abec9f238ec04c2e7c292cd0f38191e3c 71e88a47416256d9544f801847675d15163466b8 "
    "71efc6ff9f0be237bbf4af1b4266e963049b2fec 721d3907fc9c4224c3afd344ee88aeaa940fb313 723c8d5e40d308059707f0a09f6633badc75fe6e 72f6f6237a31a335e4eb2b4f10c33229c1e6c6c2 "
    "743ddeddddaf0102a2d4c39f92b0a71708498278 749fee22929ffb4d9be21fbeef05ed076a94e68f 7621b711506ab43a2c27f3b353dc133c9db52d46 764efb58dbbe8f519b0e29f64ecdfdff6b553aec "
    "76fb8c17e7722ac5bb7404f4dda8efe85ba5c854 77c07a3e7429bda5a8ecd3e6f8e1390d2130b262 78f043bbce00d1f66451b56c441a3ceb9978f739 793891e1d89bfe9bea5273694a095f5fb92c91a1 "
    "79a221361fce0acc563b0e2e4e614e3da00f504a 7a353534c71d5ac9940f84a3e0356b421d25591d 7a608ae1d67a085f8d93b01fc32a29677639c9b1 7a7b6be7f5ac593bcb262b52ae5a731aa1690ad4 "
    "7a8d3afd3dca17a732d6c38f4f6052c1ae3411c9 7ad3486da9dc64b6e6e21f9c1fa8bd584e7d16c8 7bae6b8eece5ca158b1d84244dfbd38fe86b0773 7c515dce08b3d22118f8155ead8afab838c548ae "
    "7cf7e5d1217a06d50899932733673690f40c7eb0 7cf9d8266dfd30fb68652a048c4d9810ee71d17c 7e29a65fcb13fbeb518873bbfb9646f5f6ea8d4e 7ee9d3f8654bc12dda3c21e22c40cc522fda2cb1 "
    "80a9d4c103f9af05170a0d6ef091800b1a489169 80c74517bcc2d67ffe02d3ed886796272f647210 81c72c9a361a749ec21fb25afc617b7af70b5353 81d9070c4315d3901ce112cdaa4737ab2fc56233 "
    "8201bde1c3ae7060f8a5e0fe7e711f9b0c974a41 821d63a914267686faaf4e02e793aaba1abc6a7a 82320fe9480b0a0e5df7011a9a1cd9ceedef784e 82536dbbf0a2c0583123fe9df146aebb32afa289 "
    "830df7f34c84a06df348885d20ff621036343ec0 8387d9a00976b07ebc3d0eb029ef833a405c2ca8 83ac69eb7510d3aff317791890741cdefe7e6c0b 85ca0dff027102ea3fbf1c077524eab21d1f7927 "
    "85fb32f2bc498df7fafe1ac5fc355a24ed337191 861641d9b67046c7d6e25f5cf378077896553ffd 869ff6cb8bb7808094b2c4fee7ae9bb0d5a47770 8737b9cf333ec9f28aec414b0875b0863bdc6fad "
    "896c20da40c2a4df9b7c98b16a8d5a95129161a5 8aa8c03a1e1511bd1b303a72221e73be2b19a36b 8bb1af489d1f79af8b0fcd079213876fe806bd70 8c80f4e2e015547c9f38a63417eed981993f7ca5 "
    "8c954ac2cd700f0afd00f6febd6ab1ba762d6a7f 8d3960de40456fb9fb350e58090d91b180b414a6 8d5e99f0ff381eef5f760de6937c67983edb715a 8e3e7cfa4bd74cec9a164c21917f392c288a2455 "
    "8f08ae9cc7025343bf4e2dde620ddc56a2f504a8 906240206b1f3f202956418819107b0b38b198b5 90b6091ab0111254e7c80e0e0b9c8af44ffb0e4b 9195312b2dc49eee39c4c1bcf89c0ace287930fd "
    "91ee908ea04c20ee5a93914143df7cbbe87b3e4f 920fcd6f09e21e3a02e25086c3045833d3c042c9 937dddb347471f553aa32f99c6528222c66496b1 93a4d3d4454644a3df432d196999424283420cd0 "
    "93c19db36fa14188f153613610c2d44e6566bf35 94502c25114361e91921909f60607cc76789b3b3 946da0df56627b0288eab6384f1afdad8e8693e9 95bf9a1839f94a64aa34e446cbea94be289af152 "
    "95da7eef22f11798cd597c62610cccb37467f84e 96274837fde5b51239d3b6405bdd65864e7e1aec 96463e29607f0f400dec7905b375f07ac7e24cb7 968cd825522c50a9e1d393a546e560e49940d8e2 "
    "974c01564195ac6a02517813b8de0b047186713c 979139e0ae28049ebb83c4171ad90689da5358b5 9a21feab0f1ec17dc3bdbd5bba267d2e11d73b76 9afebdf65b8cf34d93aece7048a29c8113fa76cf "
    "9b19e2bde4bfa8d3e258ad23c04253252df8c621 9b2c8d99420cc7dcf8cf4b504388903af25a1f88 9b427a25ab777377fbb405fca8586f02d93a467c 9b8d9a24bdc2bcc04463058eb71a40c738302556 "
    "9b9f55a8dead41cead1ac3ef2b07b65023fe0453 9caf0ab94662dfea5dce6133e0c62b74c0bb4115 9cc9f23092ad98fc5eaf28b485f53a2a51a9cfed 9cdc3389678c2494bcbf6b386aa1a095b945e089 "
    "9ced82ddf3148cab92ae0ead3519693fc90e09ac 9d618e15088e39740a60ab67122c4cfd32d6479a 9e59edf20d62acbc689d5e72b8f72fedd7a3d282 9ffdfa9bba31d9d7da5c6f1dd5e1ec1844c0ec4d "
    "a0253fbe36208602d6e5a882f6662959bbbd9fe6 a0bf8747f382be69f7054d79be15bc002361a258 a1473037646bda8943b24447c26355bc8b6b90ab a1a38d65100d23ae2bec8e925605bffe282d0d09 "
    "a1fe4ac980c1fa7dafde9ef70844cf2368d9afda a34fdd61f674f3c5c1c94566a4ffb590b36b896d a3ba1698f4464e8ea33cfdef3c4f54f10ae8ae40 a57a150a2455de3f08e857884f8e8b3970036473 "
    "a58d5436868e7a06cdc49a9b93b462ff3842537c a5c60a516b192c038db45e9f3e61130b3e527dc0 a723e96c191d24c15c5ec9cdfa54adfa84ce7814 a72dff1f828f62601ea67776ea8ba1ca0006dd2c "
    "a883f0e08615ce4783c4a47779125c8a433de8a8 a94eed34fd859372372c9d3682649417f0c761fa a97ba0533539b4ebfb6ff45969821d175fd16ae1 a9871d2bb7c7c08b983dd474ff5ec629b99f8744 "
    "aa4ac0301662e914054328c7cf10f01196ccb44f aacfd199e3e5c1f750978a3b6ca4e9150571b9a2 aae96b3720d3499ca3b40c55ef16f34d7fcfa06d ab7ba98987fec6d4931fb03f51ba24ad2539f68a "
    "abb75de4ee6d2f43cdee535b4c8df775c1359787 ad0b92569012dff9a7dd8d8b96f66271d31b377c ad5aeee8654e24d1d34714fccdb832e4ce33fc42 ad743368e4495485ffde53e8f1fd719753a8670c "
    "adda1d8c7dddd0939cad2225332a9daff97d7d08 ae1bd43c828b8b2a81c7fd47e03b8104330a0636 ae636ece61eb8fe74a3ca53426c8a0112b3c6301 af556c7284150914cb4bdc0963be15bb932a5e2e "
    "afe2a62b73a8dc274aa7c705bc46222ec6bed86e b0b97be8bff3ffb249c514a4a4c3127105851f25 b0ce0e1ef709542c5ea971e7f4849aaeeb2522b5 b0f55a5fd0a8e9413e4d8659912d5a93e281ad6b "
    "b22d8e2e6762230ed6d0c26adc8a45943967881c b346541e84cf0e9e2ec31130d7cd503a947381c3 b49abef8b8153a645f21a67e59aa0cabd4672d5d b6207480571084eef514ba066dec300139b9a24a "
    "b68b8e08e93fa158cfbf5c0d68745f1d805e7ed2 b7df1cc0fb81691342b8b10795a807e4928983c8 b8715ebb7e31b3320eb03de5f44fa59861515c82 b871ee8c6b280463068627502c36b33cc79cc8d3 "
    "b881b610fcb1d2199d658f9825cfc7bde71dae4a b89af45f36f887beb198886ce40a7e41d0e62ab2 b9b94a138a4b3cf982dfbf8685b6652fda5051b4 ba2201d3af52098fba5c53ceeccc630c2010eed3 "
    "ba9c45cc80c01e184b1d1163ed75e88795bdad2c bb6ec9f4844e29bc84e663d0622e177199efda9d bdb0d02766fe9776a961f0c54240952d4f46861d befe67542bab11de3ca315163a93afb116bfb119 "
    "bfd8686e74fd6a317969c31a73f9a8dc1e1761c2 c0a0dd5de293ce2784b535c6b187a051e1608b0c c0a2fa73cd368c1bda198e1fe87b0a7a6765461f c24e589ba36a77b4327f4a5cfd36adc8d0e23fd7 "
    "c26f99f5036576f28a5117bfba39cee0e0ef5932 c35f199af755e4d789b37361bdfe9cc1ee2bd035 c3cf8f1d4864d570226205b1b5cd284963007d3f c493f2059cbe13583a97a3f1104027582071ad43 "
    "c4e23009414f298488459b14efbe69c89ea63b5e c5932967e2ada3d1abe420eec27b4e85a954a993 c73fb833ecde95395c821f9aabb5ae28344cf9ee c7bb97babb598bd74a4e28f0f9106f2efb8a857b "
    "c847490426e54f7b957ae2897407a5a49868e4be c89a761d1a596e41d8fffe2a79cda93cf6dce028 c9bc634d8e91d16915bb40c2e984d52aede3174c cab24b1eefb9d367c684f8054e263214290df2a9 "
    "cb69535abbc95a042914507f963bdd74ad0025ff cbff8f2666fc3d9c9635050a86e473329d2f1bc1 cc77ac3de5195035acdf430c7f86d8df3724063b ccdde820a142be0caccb597d40f7a7be35b04bf0 "
    "cd07799e9e01c02c3b569cd42f3729713639081c cd5880ae8dff8d827fb1de24f603f8f3eef4af18 cdf198a569fee3af4d4e2aa82f4b696c21a64396 cecc5d0a0bed99ff5bca71ef79071c02f2dc69ab "
    "ced68710a5b5c5fba81f2ed22ba7f078048ba9f9 cf093abdf3967252f39c661b9b5069611b85bddd cf145448ab3c6c026f1c99c3e397bd4673386377 cf4bba88e5103bd0cd7720ec1c04efba15eff002 "
    "d1cf0ab46b4c853f4f5317ab1c7567a16767b0f5 d1f688895f5d6cd7e7275915b5cb375f1a815fc7 d26dcddc2f5eccfa04dec59b2d1004624c5ec400 d2db44655ae01f195eb0e02e32f39afb8fc2dec0 "
    "d304ca367d17d26d21f42baa98b1f0c95f1d1ae8 d35964dfff5f9a3daf2766731b54e8580be14f94 d38cb1290b29ffe4c746bcbbfe2ea680d8902f73 d52b90413165c5fa35e33060b62509c95d56ac7b "
    "d55a1ca7d9843c6c507a1d5521cecf865ef2b02b d77a0fe72f510e56b03e86f87cd35d4d1f204abb d8c0702f865d1e17d40cd8524e97e25010547b62 dac2fd00e0ade2a7ba073d6f7e3e528a49b36d52 "
    "dac89f27574de0b27a1d40598dae0ad119bc7fdf dbc69a52278b9deeed1d6cf099a583dd9d9708fd dc7c03ccee6b098ee22b5d522ebbd78de6afa7b7 dd60b42c84ef3f82d0d92b892031a4dbfebd676f "
    "dec67c818c733fd21109dacbea491538e0225a8d dfaef37d5000d692dc618a980a25179351a1e17e e058f0f377beebd0e2243bcaaf3f69bbfbcbe0fc e19ba88200def7cb55a965a0ee80adf88441b3a3 "
    "e2699b4b94665ef5bc0bd7363c4fea91e2f8ccc2 e27ce40c0acf0a613c07593cfbe66af00259695c e2982d68a045c74f95accfa22e99868cd4d6fee4 e2ee1f443f00b3580c3d82d496b53ffc0ea71bb0 "
    "e310814b2464a47d859a3f8dace6345ef17000da e37c9055f42ecb91bef4f839e812c8e0d1f9d55b e3a1cb7abbab9df88fcf6bdb2d541e9c97e5c8d2 e3ccf7c15a7a0437d4d1baaba5f7ba335a4c7f20 "
    "e4714a9da7968cfb63a7bc32b4f64691a0863f49 e4934c23636c5af34f58118807a3e3cf7f5bec6a e50e6c9a3366b4085aa021f0f6693d1f1f306b90 e5319690d04e4afb6ec021f3f0e5213f114e25be "
    "e591744b65ec000e5b6812b6ecb417da59705970 e5b4f2034ca45390f928087ef746f72a651d1067 e5e4a7f2f4e381e57c4c91b3e1f4978029628c24 e5fa035a7fd3c4250829278179b1f8d219db8340 "
    "e66acd82b2ec224e51dc20fd805ee1ea5a651a6c e7b03b580beee0770e22181df63dc0ed72da31f1 e7be542d15a9597a1130b006981fde0b65b8e4c8 e97611463e1750830b18c89b18dbffdaa0e25c09 "
    "e9c5a7f3531197430829f1bce895840af19f6424 ea7deeb0742da50cc743828eb5ac5d7945cf21be eaaf049c385b33f20a472ad24046f4212868d055 eab5b236d05545ef7e1671902ca8fffa194c1d3a "
    "ebf65f73908021df9e9ac1fa1e0e4dc87cb273c0 edf1cd3bea06f4a658dfec4a76be74095c511f0a ee69d8f6cafbed08b2a48f945f6dd707a1c7b2ca ee949e75d822761d31abaf6c9391f5de637d98ea "
    "eeff47a33a482c1edec0d24a485b55b7083f95e7 f007442aa8605862bddda63584754f8620670705 f014822745ff979637d0772b2e0716e3b7ef4be9 f01e68fb3ecd95f744f69861a397528934afb158 "
    "f1266fc573ff9fad36a5a19e73d5055a426ffb59 f1c4b2932dda244e604890c0523ae7bc3e031e8a f302f8792f4e4271b304fbaeff31d8e94557fd9a f4766c366f15ab0f338ecc9bef49bbaac13649a6 "
    "f4db2e9d49817ee4d1b89c214a0dd76b603f9c33 f4e46ddd903f5b31fbf0bcd3377b620a3644e42e f5b4349c2a3613b7a5ef4d7c288075308932b491 f5dd58940636a092824c8dd8520f2667ac70cddf "
    "f63dedd46c9bf7e8b36344198c022c4f79eff098 f6480446fafda6d13e228cc69eb594ea3a995e74 f7789fa997beeb4fec6ba288af857a6943743ec7 f79e5fa89ef6814884135bb67a6efe889b6bdc7d "
    "f80cf64ad42dd51f7a8b5375879a0ad576ce1466 f80cfe4b1a60ea01735affc4ccabc7aa3a32c7ad f89ede4757937b26e9c83f2ed2b5a01c46a89fde f98e56b9a2ccd8e9bd3e8f7e39399e53c9c4c01c "
    "f9a470029eab553ddc2351577a7fc8ad1c3540ab f9e4aacade41f61ba204f7375ba1b89a1928b277 fac5e4b4a63636188b97b2f140fc1263841c7c42 fbefd9dd6c914b97f1025661e04374861973b54e "
    "fbf60a660fa760ec256c1b314ad6f76a6831e982 fcaabae2935bd9cdf9deecc1b08b8dddd3653df0 feecc87cf35d876c3301c8fe55e1cb88487db72c fef10a4fded2de95278f0d9df9672aa6bc2c712b "
    "ffea90d6f37277b4742b334c0e47cb594d2d1b7d "
)
STEP_BUDGET_SEC = 24
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 25         # 売り場の値段が戻った瞬間に利益が出るので、次の回にはもう一度試す
STUCK_AFTER, STUCK_SKIP_SEC, STUCK_SMALL_USD = 3, 1800, 10      # 同じ理由だけで続けて断られた回数 → 機会に数えない。借金がこの額（ドル）未満なら、この秒だけ試算も休む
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
    exits = exits_for(state, pair["debt"], now)      # 利益の道。無ければ替えずに試算する（その機会の依頼は出さない）
    paid = CASH_OUT if exits and exits[0] else pair["debt"]
    cash = 0
    if MORPHO != ZERO:
        for _ in range(2):     # 12-27：読めない回をそのまま残高 0 とみなしていた。1 回だけ聞き直す
            (ok, r), = multicall([(pair["debt"], S_BALANCE + addr_word(MORPHO))], block)
            if ok and len(r) >= 32:
                cash = word_int(r)
                break
        else:
            if not POOL_LENDS:         # ほかに借り先が無い：残高が分からないまま「貸し手なし」と決めず、この人は次の回
                raise RpcError({"message": "lender balance unreadable"})
    bad = []                   # 利益を替える所だけが落ちた道

    def attempt(route, num, den, only=None):
        amount = pair["amount"] * num // den
        if amount <= 0 or time.time() > deadline:
            return None
        ex = next((x for x in exits if x not in bad), exits[0] if exits else []) if only is None else only
        lender = lender_for(pair["debt"], amount, cash)
        if lender == POOL and MORPHO != ZERO and not POOL_LENDS:
            reverts.append(("sim_revert_route", "no_lender"))
            return None
        # 最低利益をわざと大きくして呼び、NoProfit に出る額を儲けとして読む（取り消しなので状態は変わらない）
        try:
            call(DRY_ADDR, run_data(DRY_ADDR, lender, pair["coll"], pair["debt"], user, amount, route, 2 ** 200, ex), frm=DRY_OWNER, override=override, block=block)
            return None
        except Exception as e:  # noqa: BLE001
            d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
            if d[:4] != E_NOPROFIT or len(d) < 68:       # NoProfit は引数 2 つ（12-27：途中で切れた返事を儲け 0 と読まない）
                reverts.append(("rpc_denied", "no_profit_cut") if d[:4] == E_NOPROFIT else classify_revert(e))
                if only is None and any(unwrap(d)[0][:1]) and ex not in bad:      # 12-27：清算と返済は通り、替える所だけが落ちた → 次の利益の道で同じ組をもう一度（前は 1 本目が落ちると、2 本目を試さずに終わった）
                    bad.append(ex)
                    return attempt(route, num, den) if len(bad) < len(exits) else None
                return None
            profit = word_int(d[4:])
        return {"src": "morpho" if lender != POOL else "pool", "lender": lender, "route": route, "amount": amount, "profit": profit,
                "data": run_data(DRY_ADDR, lender, pair["coll"], pair["debt"], user, amount, route, 1, ex), "exit": ex, "paid": paid, "sendable": bool(exits)}

    def compare():
        # 先に同じ大きさで道を比べ、良い 2 本だけ大きさを変える（全部の組を試すと時間が足りない）
        got = [g for g in (attempt(rt, *PROBE) for rt in routes) if g]
        if not got:                # 値下がりの底ではプールが浅い → 小さい額でもう一度だけ比べる
            got = [g for g in (attempt(rt, *PROBE2) for rt in routes) if g]
        if not got and any("b629b0e4" in str(d) for _, d in reverts):      # 小さい借金は一部だけ返せない（残りが塵になる＝MustNotLeaveDust）→ 全部返す額で道を比べる
            got = [g for g in (attempt(rt, 1, 1) for rt in routes) if g]
        for rt in [g["route"] for g in sorted(got, key=lambda g: -g["profit"])[:TOP_ROUTES]] or routes[:1]:
            got += [g for g in (attempt(rt, *sz) for sz in SIZES if sz not in (PROBE, PROBE2)) if g]
        return got

    n0, small = len(reverts), pair["amount"] * PROBE2[0] // PROBE2[1]
    got = compare()
    # 12-27：Morpho から借りた試算が全部、貸し手の所で落ちたら（残高はあるのに貸さない）、Pool から借りる形で小さい額を 2 本だけ試し、通れば比べ直す
    if not got and POOL_LENDS and lender_for(pair["debt"], small, cash) != POOL and {n.split(":")[0] for _, n in reverts[n0:]} == {"repay_short"}:
        cash = 0
        if any(attempt(rt, *PROBE2) for rt in routes[:TOP_ROUTES]):
            got = compare()
    if not got:
        return None
    top = max(got, key=lambda g: g["profit"])
    for num, den in REFINE:
        g = attempt(top["route"], num * top["amount"], den * pair["amount"]) if num * top["amount"] <= den * pair["amount"] else None
        got += [g] if g else []
    top = max(got, key=lambda g: g["profit"])
    for ex in [x for x in exits if x != top["exit"] and x not in bad]:       # ほかの利益の道も、決まった道・大きさで比べる（どれも USDC の量なのでそのまま比べられる）
        g = attempt(top["route"], top["amount"], pair["amount"], ex)
        got += [g] if g else []
    return max(got, key=lambda g: g["profit"])


def best_of(state, user, positions, prices, base_usd, now, deadline, reverts):
    """担保がいちばん大きい資産と 2 番目の担保の両方で試し、利益の大きい方を選ぶ（12-05 の 0x67ca4970… は 2 番目の WETH の方が売り場が深かった）。→ (pair, best)"""
    pair = pick_pair(positions, prices, state["unit"], base_usd)
    best = simulate(state, user, pair, now, deadline, reverts)
    alt = pick_pair(positions, prices, state["unit"], base_usd, exclude=pair["coll"])
    if alt and alt["coll_usd"] >= 0.1 * pair["coll_usd"]:
        try:
            b2 = simulate(state, user, alt, now, deadline, reverts)
        except Exception as e:  # noqa: BLE001  12-27：2 番目の担保の読み取りだけが落ちたら、1 番目の試算は捨てない
            if best is None:
                raise
            b2 = reverts.append((rpc_kind(e), "second_collateral"))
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
    for u in [u for u in asked if u not in eps]:
        asked.pop(u)        # 12-27：終わった機会の回数はここでも消す（前は次に誰かの依頼を出す時まで残り、また割れた人が後ろに回された）
    stuck = state["stuck"] = {b: k if isinstance(k, list) else [k, ""] for b, k in state.get("stuck", {}).items() if b in bad_set}      # {借り手: [続いた回数, 理由]}
    # まだ頼んでいない人・頼んでから長い人が先。取れないと分かっている人（stuck）は最後。12-27：ASK_MAX 回頼み終わった人はその手前（前は、もう頼めない人が枠と時間を使い続けた）
    todo = sorted((x for x in bad if x[0] not in skip),
                  key=lambda x: (lambda v: (stuck.get(x[0], [0])[0] >= STUCK_AFTER, v[1] >= ASK_MAX, v[0]))(asked.get(x[0], (0, 0))))[:MAX_CANDIDATES]
    # 12-19 23:00：試算の持ち時間は読み終わってから数える（読みが STEP_BUDGET_SEC を超えた回に、試算の前で時間切れになっていた。
    # fb_liq_aave2_poly_3f4a は 307 回で機会 0 だった。notes/fb/2026-12-19-2300-fix-sim-starved-by-reading.md）
    deadline = max(deadline, time.time() + 14)
    for user, _debt_base, hf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        if base_usd <= 0 or native_usd <= 0 or gas_price <= 0:      # 12-29：ガス単価 0 を、ガス代 0 の黒字と数えない
            fail(res, "price_unreliable", "基準通貨かネイティブの価格かガス単価が取れない")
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
            # 12-25 paper-judge：清算そのものが同じ理由で断られる・担保の売り場が 1 つも無い、が STUCK_AFTER 回続いた人は機会に数えない（居座りがチェーンの警報を出し続けていた。P234）。
            # 試算は今までどおり続ける（池の一時停止が解けた時に遅れないため）。休むのは借金の小さい人だけ。売り場の値段が理由の取り消し（sim_revert_swap）は対象にしない
            if len(set(reverts)) == 1 and (top == "sim_revert_protocol" or reverts[0] == ("sim_revert_route", "no_pool")):
                why = "|".join(reverts[0])      # 12-27：理由も覚え、変わったら数え直す（前は、毎回違う理由でも「同じ理由が続いた」と数えていた）
                n, was = stuck.get(user, (0, ""))
                stuck[user] = [n + 1 if was == why else 1, why]
                if stuck[user][0] >= STUCK_AFTER:
                    res["opportunities"] -= 1
                    c["stuck"] = stuck[user][0]
                    if pair["debt_usd"] < STUCK_SMALL_USD:
                        skip[user] = t0 + STUCK_SKIP_SEC
            else:
                stuck.pop(user, None)
            continue
        stuck.pop(user, None)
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


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"

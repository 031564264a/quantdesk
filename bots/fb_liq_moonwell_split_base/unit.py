"""fb_liq_moonwell_split_base：Base の Moonwell で「担保の市場に現金が無くて換金できない」借り手の清算を、
同じ取引の先頭で手数料の分配口 split() を呼んで現金を入れてから行う形で試算する paper の単位。

作り手：builder（2026-12-19 17:40）。実資金なし・送信なし・鍵なし。
12-19 22:45：本番用の契約 live/Contract.sol（CForkSplitLiquidator。fb_liq_moonwell_base の確かめ済みの契約の写しに、
  owner だけの入口 liquidateAfterSplit(分配口, …) を足したもの）と live/live.yaml を置き、依頼（intents）を出す。この単位は送らない（送るのは live/ai_live.py）。
まねた相手：Base の送り主 0x1294d0ee4a0a47b8c06e63a3aac0ce9223331376 → 契約 0xf1a0bce2e1b518a65b00371c43b90ed62061e302（関数 0x6e4ffa65）。
  notes/ledger/base-0x1294d0ee.md・notes/earners/base-0x1294d0ee.md。受領書のログ（RPC の答え scout-20261219-1340-base-0x1294-receipts）で確かめた形：
  証拠の取引 1：0x73cc1c47…（ブロック 71,761,496）＝ 分配口 0x5e868c8c の split() が金庫 0xc1256ae5 の手数料の持分を引き出して
    USDC 1.198047 を mUSDC（0xedc817a2）に準備金として足す（足す前の現金 0.010309 USDC）→ Morpho Blue の flashLoan で WETH 0.000734817 →
    借り手 0x21df358f の mWETH の借入を返す → mUSDC を換金 → プール 0xd0b53d92 で WETH に → 返す。残り WETH +0.0000488570（ガス後 +0.0000367774 ETH）。
  証拠の取引 2：0xce5a0a41…（ブロック 71,761,540）＝ 分配口 0x5994f9a4 → 金庫 0x543257ef から 1,760 sats を mcbBTC（0xf877acaf）へ。USDC +0.049898。
形の確認（RPC の答え fb-20261219-1430-moonwell-split-shape、answered_at 12-19 14:30:31 JST）：
  - 仮の送り主 0x…fb0e1 から 2 つの分配口の split() を eth_call → どちらも成功（誰でも呼べる。呼び出し元の制限なし）。
  - 証拠の取引 1 の 1 つ前のブロック（0x446fe57）で、この単位と同じ eth_call（Multicall3.tryAggregate(false,[分配口.split(),
    仮の契約.liquidate(0, mWETH, mUSDC, 0x21df358f, 0.000734817 WETH, [プール 0xd0b53d92], 0)])）→ 2 つとも成功、
    戻り値の利益 0x2c6f65f6e07c＝0.000048857… WETH（相手の受領書の残りと同じ）。
既存との違い：fb_liq_moonwell_base は担保の市場の現金までしか取らない（現金が無い市場は塵・RedeemFailed:14 で飛ばす）。
  この単位は分配口のある市場（mUSDC・mcbBTC）が担保で、split() で現金が増える分だけを扱う。今の現金だけで足りる借り手は扱わない（left_to_base）。
やること（1 回 = 60 秒ごと）：
  1. 市場と借り手は fb_liq_moonwell_base と同じ読み方（Comptroller.getAllMarkets、Borrow・LiquidateBorrow のログ）。
     shortfall の読み直しは 1 分に 1 回（SHORT_TTL）。
  2. Multicall3 の 1 回の eth_call で「getCash → split() → getCash」を測り、split() で現金が増える市場だけを対象にする（split_cash）。
  3. 対象の市場が担保の借り手に、返済額を「split() のあとの現金」までに抑えて、Multicall3.tryAggregate(false,[split(), 仮の契約.liquidate(…)])
     を eth_call する（仮の契約は fb_liq_moonwell_base と同じ CForkLiquidator の実行後バイトコード。owner は呼び出す Multicall3 に置く）。
     ＝ 現金を入れる → 借りる → liquidateBorrow → redeem → プール直で換金 → 返す、を 1 回で試算。利益は借入の資産で数える。
  4. ガス代（eth_estimateGas × gasPrice ＋ L1 の分）を引いてプラスなら sim_positive_step（同じ借り手の同じ機会は 1 回だけ）。
  5. 他人の清算と見比べて won_race / lost_race / unknown を記録する。
本番（12-19 22:45）：live/Contract.sol の liquidateAfterSplit(分配口, …)（owner だけ・split() の失敗・利益不足・換金不足は取り消し）。
  12-19 22:45 JST にサーバーの関門がコンパイル・デプロイした（Base 0x1b00e4d88b725ec0ac61e244f4d95a6b87f49366）。探す試算は今までどおり CForkLiquidator＋Multicall3、
  プラスの候補は本番の契約そのものへの eth_call（live_dry）で確かめてから依頼にする。
  送る直前に送る係が本物の契約で eth_call と閉じ込めの確認をする。1 回に取れる額は分配口にたまった手数料まで（証拠は 1.2 ドルと 1,760 sats）。
割り込み（サンドイッチ・フロントラン）はしない。split() は誰でも呼べる公開の分配の関数で、決められたとおりに手数料を準備金へ足すだけ（値段や他人の取引に触らない）。
自己完結（他の bot を import しない）。
"""
import hashlib
import json
import time
from concurrent.futures import ALL_COMPLETED, FIRST_COMPLETED, ThreadPoolExecutor, wait

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60    # 分配口に手数料がたまるのは遅い（証拠の 2 件は 44 ブロック差の 1 回きり）。借り手の読み直しを減らす
_OLD_INTERVAL = 900   # 12-16 07:35：Moonwell Lending の TVL が 412 万ドルまで縮小（DefiLlama、12-10）。借り手探しを 30 日分さかのぼり終えるまで間隔を空けて様子を見る
ENABLED = True
NAME = "fb_liq_moonwell_split_base"
CHAIN = "base"
RELAY = "http://127.0.0.1:8545/paper/base"

# Moonwell（Base）の Comptroller。このクラウドの作業場からはチェーンを読めなかったので、起動のたびにオンチェーンで確かめる
# （getAllMarkets が空・各 mToken の comptroller() が違う → fail_kind の market_config_bad で止まる）。
COMPTROLLER = "0xfBb21d0380beE3312B33c4353c8936a0F13EF26C"
# まねた相手と、その仲間のノート（notes/earners/base-0x7094b06e・base-0x075a5571）の呼び出し先。市場の一覧に入っているかを毎回出す。
EARNER = "0x1294d0ee4a0a47b8c06e63a3aac0ce9223331376"
EARNER_CONTRACT = "0xf1a0bce2e1b518a65b00371c43b90ed62061e302"
EVIDENCE_TARGETS = ("0xedc817a28e8b93b03976fbd4a3ddbc9f7d176c22", "0xf877acafa28c19b96727966690b2f44d35ad5976")
# 担保の市場（mToken）→ 手数料の分配口。分配口の mToken() がこの市場を返すことは RPC の答えで確かめた（12-19 14:30）
SPLITTERS = {
    "0xedc817a28e8b93b03976fbd4a3ddbc9f7d176c22": "0x5e868c8c6fd597f436fbe60f1ebd5a3a07b3c320",   # mUSDC ← 金庫 0xc1256ae5
    "0xf877acafa28c19b96727966690b2f44d35ad5976": "0x5994f9a49e9a5203a63dab2d4a7893f7fe9510ec",   # mcbBTC ← 金庫 0x543257ef
    # 12-19 18:55 足した 2 つ（RPC の答え fb-20261219-1825-moonwell-splitters-eth-eurc：金庫の feeRecipient() ＝ 分配口、分配口の mToken() ＝ 市場、
    # 仮の送り主からの split() が成功。mWETH は現金 0.000000324 ETH → split() のあと 0.013401 ETH）
    "0x628ff693426583d9a7fb391e54366292f509d457": "0x1f0221cf50b97e1b503fb4d616ec1d883e04a7d4",   # mWETH ← 金庫 0xa0e43087
    "0xb682c840b5f4fc58b20769e691a6fa1305a501a2": "0xc75cd0991778143089b69d0aa89e8d50763259ef",   # mEURC ← 金庫 0xf24608e0
}
SKIP_OTHER_SEC = 6 * 3600 # 分配口の市場に担保が無い借り手を次に見るまで
SEED_BORROWERS = ("0x21df358f33a331bd6a3db8c6588ee55e6a03acdc",   # 証拠の取引 1 で相手が清算した借り手（最初から見る）
                  # 12-22：mWETH の現金を待っている清算できる借り手（fb_liq_moonwell_base の成績 cash_wait_by、wiki 12-22 20:30。18 人のうち 5 人）。
                  # split() で mWETH に入る現金は 0.0319 WETH（約 47 ドル）あるのに、この単位の試算に mWETH の担保が 1 度も出ていなかった
                  "0x11111114505b8f81d7ac9061c4e7511e4609ae0b", "0xac40a89ecc4dbf20160b84d0807f0998521b269f",
                  "0xd388ae3be624b6d90cb9571f73e13458c975baa8", "0x896466a0b69cc66c43ac96f506a040053ad81a64",
                  "0x317756732004e5a6f9d476552cb8c9e556668a10",
                  # 大きな債務超過（担保 USDC・cbBTC・EURC。RPC の答え earner-20261222-2030-moonwell-old-borrowers）
                  "0xa68eef15515249e82e25abb5e09e78f4435fc1ef", "0x5c70b3f22595caf8314f77dabc628363aaee18ad",
                  "0xbf65b64721cada18d23dfc68050dcdfe91fea897")
# 12-23 監査 c：分配口のある市場（mUSDC・mcbBTC・mWETH・mEURC）に担保があり、余裕が借金の半分より小さい人の一覧（番地 40 桁）。
# 公開 RPC で Borrow のログをブロック 2,000,000〜74,100,000 まで全部読み（62,954 人）、12-23 17:00 の建玉で選んだ（借金 5 ドル以上・担保 5 ドル以上）。
# mWETH の分配口には 0.037 WETH（約 56 ドル）たまっているが、いま清算できる mWETH の担保の人は居ない。割れたときに知らないと取れないので先に足す
# 12-30：12-23 の一覧は番地が 0〜3 で始まる人が丸ごと抜けていた（notes/2026-12-30-0100-moonwell-3days-missed.md）。清算の記録から分かった人を足した
SEED_HEX = """
006ee0921c9eac91223889c3423f48bc8c3bf57b 018e31851d03667b5ce145cfb375daeb7da8c99b 03c9fcb997b27ee03c745f929ac6bb0396bcceb2 04cbb59e340e2097cf4fc4525a3e6b4b014ea842 04fee99cdf1e12c04aff781cab3d80f1894d2db5
050ab07d3f06eb2b96e0f60b7e4853f420edbf9f 067ef3c16f47cca6a3acb5942c6d4bc89ed0a8b1 081404d78bebf3c41d6393d4dd6d3509e2fd6818 09af91cc0c8cba63f5cc83e4ad006bc18efaeb0b 0a266ce9ec5013875535e5f1969d2d7c4632f99a
0a6a4ab2d3988d025e107c69e90f3b0b0c3671d2 0aba1bb7a211b6565a60a6da4f959837c68fe489 0ad47d0595e3f49490d4d06a0ad8f2ad4df3b62e 0b44120ac206d975068e519b74f63982dd1cdb32 0c4eb033202175dea4114f34f7f505fc7bfa775b
0c6bd509c105baf241ffd0f4685a6959a362dadc 0c740699fc922a72e61fef9689713e29a2b899fc 0dc1ecc10059acdf6e58addf0f0453b637fde0b7 0de71d88c12d172db1ba62cb62664f6b07c1387e 0e6f2f2745891826d5fe3aff1bdecbcbf603454d
0ec09d0600c19e10391364015cd8ffc2c62024a9 0ec73cddd492086554e579cbbdd8d672b053d312 0f797a6d39c70451985b0bad8f5c069230d44ec4 0f9b43bcd7874ebbc6ba54042dd0c63bb71af68b 10294af42baa2a03906bf60e54d9d40089f3e5f3
1031c7a6ad2d42c83ace2ac1540ce083c38e1e16 11111114505b8f81d7ac9061c4e7511e4609ae0b 1137a57d31d4d3e244bfc14254eb330c75da003a 11b1785d9ac81480c03210e89f1508c8c115888e 11dbfcf62ef46f79c3b91deb94b9b8745d444465
123d771596c12dea20743cb37224e47ddbdc7f19 125159b3b2c4e572ae6a5c6b9b71c84c01fb3592 1355d905aee0c4e906238a9fbbc60901d3b3367b 139373f9ffedcf909518096fc165f3b87fd7046c 1537eab3c5d832de98a52387c3da03f72687c261
15ef3708be7c8bfab5357be38acfb2159c625832 165b3c18eab1d24f8ba1e25027698932482b67ee 168a7ed63aa0219365b174a94ac24384c8b53416 16a991956e8e6c2a73eefdcb4646fc59bae97210 176e225f401dfa8366dd92d19e2b8b03cc323197
18bfe375e16d877918b748a38437065972b76ddf 198db9a69bb2fba295cbea57df6c3c92c5d2a6a4 1a73d5b9fe5b1937db4ebd03ba3937211786fb57 1a7c950a8fff56a7cc679b4cbd085f910c1e7234 1b96619d2ff3ba06bf20f81aa5bddd406df6410c
1bade9692f817206bd3eb2584eb569a4de7a3661 1bf5fe2b87df6b5e6c38919766dd8a24eebdc1ad 1c115557e60773a818d6ef52847f54448904cdd5 1c56f052333922e60985c09b5f7d33fef40448a4 1e1cae73c6f60e4a7e2d3e07ac85e78731f2e31a
1e448986808e672e001deb3c5936b15bba9d4f49 1feb126d96ca0c5cd35db4c13a89cba668027ef3 1ff5eda7fe6d79a4bffa6c8839f36e70bb8997c3 2103e8052eae0c6e42a6036ffd20443af064355a 21a39e645f42b889bd3e5dce760fc7bcba2f1e8c
21be777d6b6bbfbe905ff5a70cb6391b48227ded 21df358f33a331bd6a3db8c6588ee55e6a03acdc 22788bc327e4c342edb6f32765e98a3f47bcd478 2288c064ab9155c1e94187feedbf5b3519470574 230886466ee6d7e683bb79e26e7860ecbbd2708e
23ba71b6449fe8f110bd3e43d37d670c283ffd09 2426271268a486db7954510937f375de42d30a9f 24386592b26e3fc51811a1a53bae80b38b4946e0 24596c356d46fc8cb3dd119b8d1be5e98d11e45c 249ff70ddc9fc626d1188e4ad4e6387e7d97cbb2
25bc1b6373560083046067cb33cff8c1744ec61e 264a57600cd3665ad84cecb71475449e0bda9adb 269729de7195ca46224eaca316e2b6d5f89fc238 27afd152c50709dffa177e78e55e20be363ce124 28158c80a1f030ad511c103a32775b00484f2ed0
29ac1b6f213b8d0698431222aa4a4ba863dfcb29 29bd262f28191488899aef2d970e8f44d34227ba 29e04ace242e0755909e9230a446b989c0fd6064 2ac5e20ed9773a751d972deb832c8f7f490bd752 2b757c0cc47701aafd6106a6c6a16177376d6b69
2b76f844f32bb51e24cf1e0354e0efd2ba9c4979 2ca4e2eeebbd79ae44d820f7137f08db2119cde4 2caa88490d1a994dc89bcce5c248d601c63a2fc3 2dfa972aa8fcedf3079137227d7dbabec731648a 2e09f38c7d8b3b89b984d77f1a109f44afc79950
2f19458b33a04aa643572838d29ac18efc40f820 2fd7ab7bbfa927565e0147e4c434cabd43258e76 313f227b88b3dfab7c1bc84cbdb0780d9ae0c4bb 316930c1c48c9a0ea83d205ffb0c7b2764a8e7ff 319aa8dd78b9f248f24b075adce33b1c1632ae38
32ac14c4c2b0503f4e4298844b6ca4aee561d7f3 343bca8881dacfc7577791249d65a1daf21366e6 344c7095f706f20459bd6a100a674eab3a15f36d 35a1481b16f24d350a2bf1e5a973dc8fd8420c94 36015e32599a049e941abe0d86ec9f5e2588f107
360a669bc47de4852e95af92eee19c76d16a9f7e 360c4428ad383abc4c3cdb6a7ce1c1f495503013 36d144b70522db6137f58ddb8a412748486ba788 36ddc825915b3a5be9ccccf60fbe55ad639d6a5d 3772a13e719f7baf3a5793ea288627ca6aaa94e0
37af890a11cce76e64e8b7fb5445014e6ddd8a7c 37ded80a091831c4b3293add5efc8ff23a1da95a 3ba98fc4e3cabdc13f073b311af8206248c3ab90 3c7f7a8a83c4b79aab815da9f4d51f407413143c 3ce21222573f66bbd7e216fe85196a20f41546b3
3e63c76cc72fa370e97f0836b5a64435288ed2dc 3f5afe475e7025700726533b48ebcacc6ca4d11c 3f6778abe01525863fece90fe7b3dc1f3b6ad998 3f7e413e88c1d17222a2b0b570e6602af8716e12 3f97cf59a5057649cc838ed9172669c0405ed7fb
40d858cbd3dfd86397dd9478e2287044419f8926 43a8f65dc4c70705cff942f618913f626759cc2c 43fae0bf332ad851120dce4882a8c457e97ad276 44ea3e271502e33e1a4f5d68e15778695041e9d9 44f4b00a1bfe98b31df8928a3b88832aea8be6d8
4618c530e0eeef6c834260402d3d462ea270a370 462f35931adf132f202885f18ad44e98fe0d5afd 46b49851b46c44fcf40fde99019f4cc9a8988b40 46fa67772c5379b27b6c7ee6908548377809b1f1 470a2e0bf47ec4ac0700f763dab40d07d7988362
4716b627b98cd018b28542d4e419dda67ea5e8fd 471f3eeac5139fa53614e958c3676ecc51309f5c 47534c3fb88d6eea643b16b0ee738318e9630e09 4777cab4b647abd6f747dcb1ce7cfd8e355989c6 4803b1cc4d4e4920841f0e5932add62c46b8166a
4840514e51d4c4b5ba16ddc74e40082cd2ec52a5 492b8540c433a66175d5d3f16092eeca3d7b7ad1 4958eea27400cd16ac61b546cbf767050847492a 4976104ca5f8f931b2e889f23a8886ed2d7b8fb6 4a7e5f2979ee10031235463a67fb1c4353be172d
4aec8c520a4436ab7345de589480d4e2a10ae8f2 4b08c18c7fc538ec2aec9e9db3d45a6ddab0d64d 4b1a5f1f92c852dca40ab1aaa1b74e7bee7c0eef 4b654b97cfbef2f81e3c764ac5d1d46b17f4a818 4bc36a10bb05dbc450f47ff6aea7ed16b41f1e88
4bcf0e8e46a24a7ae066d671a3886376ff187963 4c47a75f607ffd6eaa6cc5e05e97b5163a8a5424 4c49b20fa9dc0f1dd69db3fad40cbf73d85d53fb 4c7065318363af3fddb202cf14cf0429bae141d3 4cea11bee4474eb2e14c7a79694be03c5088acf1
4d36ce02a8e734805f0cfaa1f0fce89eafb960ef 4ebf4337beac2b9310ea2019697f5a7f6c6f70ec 4eeac97479b04bcb33ec2957402383ee7ad7882c 4f8ec2e2115d98b39c595378400cfe3aac9ddbe9 5076addc4a348e31b7d07a21fe89bfd12f499428
50be3604a67b2a7df92b68780fd1659d8602bcca 51141cb1df4a7d6623b72d796b12c66f8f7a7aea 51b5e119e0b0f71f972dd381af8997f7ef77596f 524d9c9a201711788de80ded5e6bcc155c24be51 52b92db4d63c87cda5fc6a8d4c8933ed51707aea
530e7fbe2188865e8e31972b65808076d07ba8f4 53e99eca6fd2b7ba2bc114cefb0855ef7d147624 53e9ef5d4f7aca14cb5fe996c9e8fde0175cef78 544b0785c74eb18534334af202e06aad9567fccb 549aa2464357a025dcf6be49abe60c37eb5d1322
5537a4cd8b13a230c76e74d6063b428998c54ea9 55736c42bd87efa2064b084e3bb7056b0d88e4b3 55b1a88a2aca95c0de59b2758b13044bbb6869f3 55c618686674be06dadb5a12464923ee14da8bea 560d4ecd8b7f053705c08770e5a8122d6438a28b
5692aca867672868a02e897663e0ef27f8d5cb44 575724d667fc0b1a197d821e7a7e1f6d8684ec94 57e9fbae587197d37012af6c42104bd541863f1e 58743a67fc78c2d39e63285ce1e5b2775f7c52ef 598d26ae77ab5c367d9eaa8bd8d7cd5853bb5351
59a217f08fd90cd7d759374b252ec4d653691d62 5a0e0be81a9046abdf27ac21b0474e6dcef62cbf 5a4af81b1127c9e18f387664d2f2cac72e3968a4 5b1419e3b2ab4f55178c14b7d1d5326d9fcb5dec 5b481f6167fa6cf69e3b7df50d18ba6a4b166135
5b73986b47457cadd0e6b8a6b35912434e82ec2c 5b8e0703e94ff3f11126387836031acc5f72698c 5bbaa57b55d2b30f2f0013f31541efdcab7058a9 5c70b3f22595caf8314f77dabc628363aaee18ad 5c95f5819a0207f6ca480173cb9f5553883926e3
5e902f9a5c44a1820a4cf58d685f8e16953c71a7 5f3a90b0f98c3a0ff35656f9429cd1e264b08914 5f9d2fe42882c4fb824aaf1f4d738c58a258e1b8 609c832f0c0c222f484d367dd9d3ef1e6c3081d8 609e8b1de45cce50784d401810900d5ee3c32e54
6122b4258557a78411add75308f41d2c47895fe4 6301abad00d8cfa37ae9e18b03bfc31cb156afed 631f0b6b3648faf4d62a01b1f5ecb1156df669b4 63410f0f71c95d36fe5191b4638e8d0d71ec167e 63758b59a721fd66cf4c11e4baf87a2f7250d809
63a7ded323bb3d3c487c7638e8966967d256453a 64b452ff57bf6a5deeda5c138500ec04bed703db 652f8e2f22f701551af1d14237407f2f68d1b64f 65647a16a17bb84550877990264299e3f5ce25bc 659efcb07efb0d94cacf29f3a4cc4b14e57ee3f3
65f58d444dde2bd62d9f6627be7f57b93041f321 662dd6980f2442e1db4ba4ecc5518eed376005e4 668b3bc2948ae27203b4f253ada228cac44ac420 676cab3f5e47bee81c861fa34fe2c733d8785cc9 683544c9bbc7823173ae39684607e13536f86b9d
6877fdb56bf4b85e9e386e6eac7dd61b4c90a6a1 689e45c7e7622050b7fdeaf1a53581424bcdba20 696378e49bc7b77d046d733a466256c2b6ed0ae7 697226e2fc20f48852cc997a494d31f64349acd9 6989d6013b08b3cf3d4d2e00bb92fa2c15ead16d
698c91ceefdd79dd81acccbcbc21f19f5931ff4b 699bdf524a17399baaf5fc9d08822cdcf6ffa88c 6a93c604c2883b220dfcd1da9835148188f6bbfb 6add67e93842b3ec63cead8788612ad642c3db98 6be2fdeb238d884ee0f96f9805cde2c3a0851a4a
6d0953a0861ae355eff40f2bfa70cda0d77888fb 6d496fa76089b5f7468b3a79d428594e4f986e67 6e3d9500def14b131d7a39b20c61bd4ee323cd10 6ee7346d66edb25631578a1680501b6523167108 6f859acddd93a106777da55c98fd51f2a504fd7a
6fd879f5dfcc3852571863ee1e7d3a8001b82b10 7047d5f636ba853d985511d1d95d7cdaafcd6b16 7053c76447dca3151298861349092182d5e0676a 70901e270f05221758dfbda715c44ad61506598b 71927206576cf99d778184210d414e97b45aebbc
72603314128df9e0c6033aef1d4374895dc04ca2 72947d0137b06efc074c9a43b2e4422afafafc15 734e8674405c17960ed5b70bf617a43b0b2e8282 735793b1d0bda71986db72b9e3241aadcf8b3768 73a566a9de210174314d8b82f1f9f8b3669aaac1
73b9c9aae3804f69f1dc3bf1130aac4f09207769 73e9ea7d1a824cb468e62e7c4be9633c23313519 741003acb42a555610243decd461f92624b72da7 744ff8fa5e185d79778db4c76ab9882d8be21564 74ffdc28caf9a1aaadd984aa6d528817cb782e9b
75199f2ca01326820e600155ec0ef0f412df1190 75219e9fad972f3831d0961595c23adbe8a6a4e6 758b8b07815431b3b5685e4dab84f43ea121fc3a 75d10596f58608262ed84f66d28b43649260c469 7612dd623a2c41ab52f92374cd1616afbea7e376
764ef1cda89af77c4458ea1b70fc65c48f3f7954 767d003a3a6983bc3e5e64e8c8c4852f7d3163ec 76be77a14e8bdf7fb6dfb05bf1b8ac0b21c2f860 778a21ffaaff3b89a90a8df906e595aa9c1f81fd 77cb0aa7ef89812c1020c5db06ac5040c207e43d
77efbabced71f8e419ce9dadd26378f1f9a4fe0f 780614020c77fffe97be203ab1efcd0ec960b7e8 78fa4ce6803ed4108399f6d9397e7a5e1e63ca68 794a9ebf11230b82604857acc584fb6cd72fc2e3 79d26bbdf03dd196f70a807e0bf84c4b2f10fab1
7a11909a9a32d9804cd3bf262dd6c7ed41ed3979 7a9f08bd55d0c43941c1e71d96aaa0f333d470e6 7b4249a325f562297831bd886d358609bc4e5f76 7bab47177afd3793fb33b3dbf84fe95b2f0f7704 7c23b8fb2f8b74e48b0b5d4c283b391d1ce5b07e
7c5090b9456261840ca991a5583dd452fd3409e0 7c8c2c6c1c9c2bd930f40defa32e1222d2dc6925 7d1c097a9ee545d01a428a3cc071039cde6633c7 7d38833ade2ef667b9f46b9669cb1cf37f39d6dc 7dbd2edafbea8eb16724c589dcfd032080917242
7e6a41bf39d1e6db1f44e33113132af4b7e95a9b 7e7e382df38c18411a7a03850b7efc7e682ea921 7ea683007f61b9d741c6bc9316364d1cb67c7b79 7efedba369edcb50e28534f4ddf72b41d01a9198 7f9902f4afeda3a90ff261a12fd123b126553b87
80448f339d6723d71a4dce771bd8c0637bb9a6ea 81ba5e3ea6651c74b274de41d27a19a468a2dfc3 81ff2c90fa4e4c9e60fda3b0ae8e1e67488eedea 825e8cb8ec734e78283bca295a32ea44c53d359e 828ab7dfe99f0dd15418fb06226ed2630141f661
82f0bfcc0a25e984a903e66f79b2d98aa1e3257c 8301549723103f425797d3420ae454554f55a423 8337a45421cbcc4e0e7a95f4828756303b387a7b 83a524af3cf8eb146132a2459664f7680a5515be 83ccfc20c6065d59bbaa941e23252b55a7f494ea
841b212a78ed84700b6af059194698aeb289d3b1 84926cad812b19f8b694a42f669209dcadd0f9a2 84a9a01bf1722e74d2daf6615486a100e7c1d8a0 854821e4000d4799e6ba390c564f73bd33b017e7 858f493bdc675ee436603cbc8805de1be1308ccf
85c9c226a6287d1a62f77857b687277c9c5011d6 865752c650ff401211a4c7528f596a87ac7af4cd 86894b45fa5543eed3c57b031cac574698f358dc 8726d732634183f1c2333b38947e2c2293590917 8754a84f345d2b8e91b6e709ef2fc71f1f97aa6f
87db6a19c3b8baf8829e0fdc2bbb09cdca373e58 87ef7df144fe0f162e88e100a722a2f36ddbfa37 8864b16355c2bd5d3ced4b9b1f5f3a9a9616d863 88fa8b9b9c553e3c0a3eafdacf683ccc60973332 89407ce864e018ee0002dc3a80ec4b6c7f82e8f5
8949250820367e0801e2ba0f8fa1d062be47e586 8a2a13c14f2654b81e62489c477a1ee98d1af3d2 8a2de3a00ce3f1c43005b8248f3ac65c53659757 8b0ad581c40e2bddf2e9cbfdffeaa0b0edae0b3b 8b3d503429710767b1cb419b15290be1b0e592bb
8b4746103b653009b0f702f8d02aec32ed7b16b3 8b740fa853297e09e17099d44df8cd81d2bfa269 8b81420441ac3933c58d1190c8499c2f89eb1263 8bf70b60d378be82e7edc55d5399036e7b4a85ef 8c2362d185258c5cfef6cc2b1c44349d67c6cf61
8cad387c8140f671019366aa17045f6213e67623 8cbfdd486027aedbaaf8d8ed5433dfeb6d4a3e4d 8cd2f61bc10927db111b7b500375032a1f5eb10c 8d449ea468efd18dfed853dba0d67ed6c8597515 8d9a89a67153a64afde8117b55a0df4ad961e30a
8dc1fee454d46cd440149fb84569889d112f78c2 8df0a1fbd29a0c90e7b8629c529e8ecf03a851ae 8e11041f6f7cc4410f2a6c4a85f42ebfc62677d7 8e2625778ac3159accfd3cdd1d6a7846d7a9be4e 8f8f25872cd7ca51709c3af927888d9a6f526d1b
8fcb88e6d4158ff3601004802247eb7ba31ac398 8ff27ab4eb2eaed9a716df174bbe5bbac0e740bf 906c44637018f1e7af5743a5a4d1d32f50d943d0 91376a70557829ba5d5c85360f786452b5886329 914f1e13d88809eeb69a623948926ab0718a5dfb
915099b02894be96ef4d350efec9dd356de4e031 92340cb9a8a0005403242282048cc5d104e58ea3 9264199d2c2791ded0e904efd23b7765cfdbe671 92e2f2701250e1f31728d25810dffdb23f3a3965 93cdb0a93fc36f6a53ed21ecf6305ab80d06beca
93f8fb22c7d5a861616e34450bb1586c5a659ebc 952ae1c3a865073580f8092910736a1c288045dc 958e597493336b9b53e6b0bc3b30c4ee8381e856 974b1eb94ef504e6789a571ab2dfb30b5deea52b 9750f2c7a7d8ff76610181ae66d17b911802d49d
984898646e18b522a25fd81bc953e972eaf84fd3 98b8d0621c1a79dcfc5a65d01abf9cfdd46aeb7a 996041874ae2c19686cf8501478ca8b5f9dc483d 998689c332d14a27e3457de1518d1d83535bb3e9 999a1903481d36efaba843a8d7c0ca5adc45c480
9a69a6008a02c770f0e55ccf1671a8a687b6700a 9ab538c106c9ac3398c91c0bf72ded19791a5028 9acda0bbc8e2be53db230b1fa7e1743262842b77 9c4cb5bd492020927892f9a8e20f4775f3e9c6fb 9c78372396228326b68524f4015fa3160d1d9ac1
9c790c97ae133fa08e9eed88ab0e21690b952371 9ca3db0cb7496412e9b7733c8f5a03e252b5cdd2 9cc9aa7dfd656822a5790db2af6bae92d69d4ead 9d597ad29e67c788122775f6f8e469cb659d1e13 9e59edf20d62acbc689d5e72b8f72fedd7a3d282
9e9336c6aa5e08ce6d7cf3ac019162240a6f7897 9ea166d54db83aad1614154fc2b88c487fb37e44 9ebce64b728d1c319a62384a8740e6f2acbc79fa 9f2716405b84e5aeb04126a01caa6f7e64a61644 9fca1c0152e975675d09fe2b7ff7ceb25edd500b
a14208489e2e9ba74f08636ebc5a03fb0a4f6568 a1748da1ccd131104ce9049dbdd3c1694cd69d60 a1ebb7083a4ea6158159c2a1fe947ed31774dfa5 a34c751957fad2e11a7cf37304b835c303dfc859 a3696b22840b3593ebfff0fa8c9ebd5d667bdbed
a36afeb9d754482da681cfb86b63d34337140a61 a3b5c5cda23ad9e34c4182a27fc5aa18e31d4eb3 a49527e8f5640448a572e5b79eccbf9752d58aaf a51427dbaac0c75ca0be848f99487d39814a579a a536c276c2516a9c0efea00700a12745a748250b
a5570a4828c0311976e357e762b5be72ea4fb525 a57e6e37092062f467fef468e1b714beb2c343f7 a5cd899e5bb6caa7859e5de711902e23da06276f a5eeb09d11e8d17f825edd32d4557360e2dfd473 a73817468d20fbdc92b56f7025f8068d68045398
a760f28fedc2893bfe29b1daf17effe46dce81b9 a7942655219a85b6f697bd5db3fc19dad6172c3c a7ec151e3d02fdf4f044f37306f4d8e6747f092d a85b36954e7d694e30a1344194522b681eac39d6 a8978b314ed92bbd312e36133525bd12f103d1c2
a8c2a357dfa98659e8004d11f5f0e7ab98b81ae7 a8c7947990db50ec813ddfbebb3698a2de0e6fd3 a8cec4c7fbe059a0485dd8b6a18358adba30eb24 a8ecdf49d36e777f941c0d84f93c484475917261 a91a5f2ee90c5a92e2e0e83fbb8a13c75b886d61
a9334a34f0fe9f6adb2eb532b3fc00e464cc9132 aa25da98584a6df075b71d44be6e585bf0759605 aa4ff870fe0a9e0d84a6e954886df6da2d2e7152 aaa40020f655bd703a5ffb47a8dc1a784412b4ba aabc6f8c03b869f6779e9968256638f2ffd10730
aaec6de199f7b9ec113044d6473ed234169d699a aafe5c9ab9f87fa2c294674a910a0dc40dd5a9f7 abb4749703819b82fc72b7f926c93787559ee935 ac3fa38d7ceff9c148ba450964a17b4e15b6f3c2 ad077e8884701aa9d849636ce1a7836941b37c1d
aec1f689a4b3762a7b3fbdae4da1d7d7c202aa40 af2e09ee7f3d6279edcc165fa5f80383475e8729 af64d8852de0c840f8c88366ab55daba0766cbff b0712964ddbaa3430dc0637f1ee4dd19279829e9 b0b270b0f09befc7e7133c69393de8673bcfc2f9
b0b9baacdfbec1d97123095fa90e2603449dde02 b0c5af81d5c84907d6fc377a7127f3c21d2d9e81 b0f2ac3a0c526db4f01aa19726c1703ebf52cb0c b0ff1f8a10c59ebfd487569fe7c5a9fccc77c29d b1145c99bea1323d80f43dd9bb74ee31433f10a2
b176ec3f5d3e7ed849ce6a6e8bbf4caefb4ac511 b239d308e1e60344fb4a513fe68c273ef4f6da3b b25064eb7462cfa33032450ceaef5dc5cd016d0a b32ec80ce6b96495a823a01dd5c33a331cfd76f2 b3cd358ef74717b25ba594ab431aa44a91a1aed0
b3ed3259256cbb21701f36ac8ae44d8e0d85b31c b4df220a3f96802e382fc97e293e7fe7c5cede26 b527d922a80cfdad8724299a920680a1734d294d b58a68b92943a519dc9ba8042ce0c7e6b7a7273c b5f62d46f1c0fab4964632528ecefe34b44e48d4
b6155fafbe0d06111d539f7a9f66217a624d1c9a b61618f2ab48b391fd85780a1bc8493c7b5f30f1 b641c79ac444c68ab29ea2435f7912c289f9d5de b678a1d8c175fdd61c1b071f7824d54e33efa129 b6c9f144cb192b03df0c7903398385a65401779c
b6cfb7267c8327b011ea1e67d4eea7d44ed265f9 b814932c32838befecf874a6e58da66d5409fb1e b8674e51f0c41bc41cd908e9402d401a8b066503 b88737dc26a6abe7dac92b9ed37a8919e463c207 b9367bf71487eb10a68c3179753b9e1ba8871c8f
b95ac89688df75d06130fbd0929771eaf571231e b976050d75a838ae29b3b487318b272936176385 bb9e3a2728ac4a17432b22558f1895aac83987ff bc4333fe147e4285f8442e7844096fe214499669 bc96b05477df83f0623c5eb958c2d8696681dcf9
be003aa7a602e754fa2abc342fc467fdd678bc4e be6e14fbec6fec40f1684fc51874a624459f6d3b be886a532cb404962613a8872b1d68116eb79d31 bee2d469aacb46251ae33cca91f482e26c971dff bf65b64721cada18d23dfc68050dcdfe91fea897
c0b3352c28472cb2e7e2ae8b893475b613e9f6ad c1c25c56c379e2bc69e096823da14ba095e6c16f c25a74f2dc4f2b504867b4ee728c53a838db72bd c263b627fa76dc4eb1b054f3dadef208db395252 c27e87cfe1fd2ed6f43dfffbb9e9e46428497a24
c28d4d24a62bf12e39758a4171a9127764d6f2df c3776462fc3e78a0c03df9e07ba5ff8523e148b7 c3bd62730fdf2fe0866f9b037750c52536814ec8 c3e1f29556fcec58616b34cbad74dc85ab4b087a c3eff2da97013ebf90355535ce7441ab9f37dccf
c48b8e56d0cc0334a9a9d532b3da3471455d5b6c c4ed8df6cd011bc60d25803c119c083755e7e8bd c4f8be7143b34dcec49d8f3fcd8a90b22a6fc610 c51628d198210424248a5a32000083c2d9e84973 c568bec50f5c810c54ec13af6e8fa946b7befe80
c62ef955b330195c109fd1cb3c05043d9576b8d2 c70180289d9e396c7a100e0685a687e74d6d755e c78534160d213066a3714526070393a2655a73e2 c79cf98b8cebc7a141170e673a742d9334d5face c83a02111ae80d310e6fcb5a0af42dabf526d167
c86dba0e4180cee2036c32204ef83342966bdd80 c87f9064ba293f7dad69cc5fc0bff1badb31bb26 c974114cc515099bbbcc8c17447a223b80d4e1d5 c9d5f973c48ad7cddba60f6006260259341e9e9d ca7d5c0b35c1b7e42faa5d0dc6fdb1a985705bce
cac5338b0a6b23fa83ef0bf70e7a040d1768c37f cae08b97e837206ab12038e3097d656dd60a996e caf2e47932955fb0b3788ab5aa112be9b1a30fb4 cb6586874cc04b01cc4fdb777de502cea7b3d6c1 cb89c15887bb291c57074f56b45faadd30d1a5f1
cbf65cec512a996396be23ce78dfed2a857184a3 cc0298e7a5ba8a569ac03da1cc4169cc9011bba2 cc12b0b150bd7e9e615e8763c6b94383ab529b59 cc1c16d0c6b5583ae64ba5cf2a1568f3136328a2 cd8b5f10092a6d8c61f634b199dc101a42b43940
cdb58adf73a7f7c3a9f19c0c4300d75158863404 cdfc162132514442c4644d94c82f613f8b21bd51 ced392a0b38eedc1f127179d88e986452ace6433 ceed0bbdbb0aac969a261235428d601ace66623e ceee5638ff5af8cbb8d72af82d39e4ed275cb7ee
cfda756266703ebf5104481e98b32e149e749b24 cff89ef43572aee90a48c4d6e6fe990dfefbd1ad d01aabfeb261fc8651c2207ddbd081ca7270bcaa d1380f3c179887cc079817ada804930426b118ad d1455efe99c123288c8e1a1492e5c6301d13ffe8
d156eabd9768eb464d79ef44e7e083a0c4369d27 d23802009137269a274d72f455a89f70b247bc7a d2614e6b400ab0eeaa5721ab5c2ebba0847b157b d308b449f242ce4fe80865074c36b7c947037a75 d313a79542a74c5e66a47da72007523e467cfa34
d372fee122dbe5c191da3186ff3ec4d5a49bcac8 d38e4d58d2c70ba01eab1a720aa3229f5b47b51d d3994cce5c388f7f36b57ecadc51f20732427233 d4374b5e114318095b9ea8edc68bcf411e32a11b d463a74c32a7e56a880de4f7990389edcc39d103
d48a4dd7e258d37570e1e9628a6b5a37bd337c83 d4fd1b0f8dfcf1b99191a1c10e91986758b067e8 d508487068c2d7afd6c3ea08a06ceea8b483e78d d57ad4af34add4fb8000f994dcfad4cb0d26b48b d6474c019c95894da396fd7a89335a972e93fd3b
d6cae4cdd3d7e300c6ada33b9aa74856a9e8c400 d76bf8ca602e57ff0767341bb5528701339258cf d7bd5747a9628bcdd3270ec70fd831dc46218bb0 d7d514cda6acd2fddfcbafd0c377e48b1357dce6 d7fb4a57fcc3208678bc4b0de579d39e6f438364
d8c055bafcacd72561cd97357100c1b8888ce131 d8f99930426bfd583cb7a594ebe10d07ff8ff527 d8fea7af3db311158d1064824db2dab268d93a5d d9242cfe02e2d881afd81555bbacf2e65903d439 da0927969d7ece5035053a4d86a7f71bc32bd062
da1e9735fef071fcd1abc226c2995b872dae07af db54e4aa1bac77c472aa997062913efb37642851 db6f7b16fb78c09cd46149427d47a83ae98688f0 dbaad6c9ba84debbb5802110e3fbe218b3808751 dc11fc9c7a18c99ea3a45928f12cdf0d27d396ef
dcea6dd1d7f395e4bb10700badf43ce569385b48 dd26d359532ab57f09830ca6cb5eefcfc6157eba dd885cd67258543d231c4955796d2ef8d9f2c3d6 df095422e096f7d1dd9b05a027ddadb29b944e30 df0f8025e0c9193756c3962eb575917aa7b82d1f
dfc85951828d402c60c0efc5cbacc009d31678c2 dfd292e5601bc231a76b1d22136e503b899335fa e106c0c99ad34ef61f993103b1d64ee868929d38 e142a8836ec23054b4574a910200896cdde4e372 e18cc41edff309f305c5b898150a35abcfad2a7a
e1da0e743ba2fddb62c4de2cb96632705de0500c e30646c5ef1d6354d21afd8b3779385ddd2ab430 e3f6af347c119428594a71cd311a4fe93522333b e441518c788e700e701b6b029355007b92bcefc7 e475374196cd65a6bd5021119f2eedbc97e4b408
e48dc99aafa692e05466d66a09cf0057cf280703 e4b7112031f93f1c9782810291c3d5b75a76c0b7 e4ceb03fa5cea9eeb160f42b102005c39039c265 e56bc11e02cfb4dc91f9810e8fde75a66caf298c e5a2a449b6d46a8bd0e6e2502ce5db2f32987c68
e67a54a2b356d9e0674a982cf3b087ada9160139 e69f929f2af1cd3d460f7bfa997c6e96d50f5886 e6ad0f991ddc8630cc03c972fd5ea62db8828525 e6b22705b1c402f80b8ad30baff19f9369753352 e76921ca1b72990955fa6b4f980b026af6ac2ebc
e769e9b336a8f4ed4b38c91de83cc9569227d5a7 e7ac1581629716f508f7aca2337b344dc9e3e8fe e7af354c2d4ecf4d21ba65bacb7a17b07d48065c e8727e4089e8ea14e6924dd2672a5d90f8ab667d e882813c929c1e40e1d5db43f587c73aa8f04811
e88430cd8b1033149db9cdd587fdfb9cd682d065 e8ce20bf2149a374ad0e2b29a68623f95af14bc8 e8d81a5cedde5e406a0790a11275202bc9804339 e99b86165bcbc52cd231199e319d369d0eea318c e9a9c837b8918efa22f6e801ae8fd867ce247126
e9c054de01bbdab20dae2923b790c9ca4cbf4ab6 ea898403e6ec5aa3f155289b8aad0ee016c80266 eaed12cab918a60646a412fea79abb18987bc83a eb2b5ef9eb8d1d7c7ede7cf7d2cdad81d6d94b1d eb4b2d625d4f50f4afaf4ce4e6c5a04231f6cd44
eb64fb4718c7828b0f3340e6b760115566f6bd77 eb6e56b840335808da53b7d94d6813490ae4b7d4 eb829384b7a75625e56931afcf23b0a8c69c7675 ebbf46cbda8eeb89861e63c2c519def15d28c8ca ede89306da0f3c30d196f867d35e27dc5bcaaca2
eebec0c1102559186e1b82fb9fda6ecb3a5a2e77 eec2f35fac96d60410259a30bc0a30ca65ce45b2 eed1cef15b245d7086d5907e7395c47f4f1b2594 eee686a341f4a5431b2646145a32653f0d253080 ef2bdbe55c3a1c6990d34607f4c832751926a5c7
ef3f997f76dd076a0354b088f5c3850a949299b2 f00674d79d26f9a57009fa4c2a8dd5febf89f2c4 f03f7759df3788dd1b06da57de72e67d8aceb971 f0ec783f749c9721781615fc82a60467d7e61818 f15643cb4e91ed0647aa7eeca424f1dbbf4c7c0a
f23e40c57e3d9bc50a1f9cba6a3852e39d9944f6 f29cb9bf8d765b56779ac551a4377da8efa2a8ea f335736ca45e595eb243804bb4b0f9b9064fa942 f33d460254c119d9359bb0446322527b2ac4f019 f3526a5982be2f9eed80e4d2c803df364b68e81f
f3b362ecc4c27fc26607586d2430ef82e62c8c2a f43660a3d22b7594f93c0f2d5280b551d4eb1035 f464d3f39f9acf695c250d2fd3fd7b54060738c7 f4e41cf15021ac4eb4318dc0839f63d42c8fce84 f5232a8285e0ae83453e776966f630c5b43a55e4
f551f05fda5aabb8cedf265e5618dae3b3cd6410 f6763de08ecdd4248631a950b37f07479006af00 f7876fbefa45be5d1f591fa719cb48c3e0bd8238 f7a6c98babe46b3eec167d2b4e2c45b7b4eb4c8a f8229d6b32cc58be2ef6e8e98e8f84c499169cdc
f82ad87176f84cee5c7a6c785157e6e84aff2034 f8a7606a22f13df180348f41d5ee32a4310c8e61 f9105168f1f8fc53fe654e1d6e6e95aed17ac2b8 f93cfb992b99ee6b295da272feb2fe3bdeafae27 f95a3db407533f2fe6bf2a71c78f083b4115df17
fa0a8b5ea6c4a5efe7ae23492eec3e193f196c4e fa540836329ea4ac7ffb17e65c5a69650f8ea90d fa8e0ba2b518ed7ec4aab6538a35b0e6b4c8117d fa98c4a2c79341726a87fab833c7013f14609c20 faa13351af1c4765d8179756fbe29501c8fff1c0
faa8b09543748cd3d0824462d2b7e3440ac435ba fad46f0046b70deb8370b982c4485b474d77d765 fae3a62cd4dc6bbb3857428835f83734b238c06b fb24529eb9f8d644e75964bd3a2fcd69e04374ff fca3fe7ed66fda382d0a80bfa7d4e768193f0c4a
fd3fe13910abeb3825df8839c3d2da2017678e0a fd5be9a052b60d642a9968302be63c489f24b0c1 fd8bd978f198503a0ba9c5d7f7586e23fc4a4b40 fdee013aa43b85713130f82fd3792e91c57f9f01 fe15ec515309a4a61d54abeb5bcd3391e2485d43
fe6e5a14c0f8054040725ef0a6730f5dfe57ad42 fecc9eb00a1cf6211b7e7454c1a7fc677bc6b800
"""
SHORT_TTL = 60            # shortfall の読み直し（借り手全員）。12-23：600 → 60。割れてから最大 10 分気づかなかった

MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"      # Morpho Blue（Base）。flashLoan は手数料なし（src 0）
AAVE_POOL = "0xA238Dd80C259a72e81d7e4664a9801593F98d1c5"   # Aave v3（Base）の Pool。flashLoanSimple（src 1）
WETH = "0x4200000000000000000000000000000000000006"
USDC = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
# プールを探す工場（liq_morpho_base と同じ。種類：0=集中流動性、1=Aerodrome 旧プール、2=Aero 新プール、3=Uniswap v2）
UNI_V3_FACTORY = "0x33128a8fC17869897dcE68Ed026d694621f6FDfD"
UNI_V3_FEES = (100, 500, 3000, 10000)
CL_FACTORIES = ("0x5e7BB104d84c7CB9B682AaC2F3d509f5F406809A", "0xaDe65c38CD4849aDBA595a4323a8C7DdfE89716a",
                "0xf8f2eB4940CFE7d13603DDDD87f123820Fc061Ef", "0x9CB220581b91b0C83223012FE69688b92aD07a76")
CL_TICKS = (1, 10, 50, 100, 200, 2000)
AERO_V2_FACTORY = "0x420DD381b31aEf6683db6B902084cB0FFECe40Da"
AERO_NEW_FACTORIES = ("0x8E6a9FCd1d638CC760Ffba397605Fe3355dE76D2", "0x78589E876edcEbdce72ee3436ab3c9AD3a7cEF2D")
UNI_V2_FACTORY = "0x8909Dc15e40173Ff4699343b6eB8132c65e18eC6"

DRY_ADDR = "0x00000000000000000000000000000000000fb1a5"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（鍵は無い。eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

MARKETS_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
LOG_CHUNK = 2000
FWD_CHUNKS = 5            # 新しい側：1 回に最大 1 万ブロック
BACK_CHUNKS = 8           # 古い側：1 回に 16,000 ブロックずつ（12-19 17:55：最初の回は借り手 0 人から。60 秒おきで約 80 回＝80 分で上限まで）
BACK_MAX = 1_300_000      # さかのぼる上限（Base は 1 ブロック 0.2 秒なので約 3 日）
LOG_MIN_CHUNK = 100       # 12-19 18:10：ログの幅を断られたら半分に（ここまで）。成績表 16 回で logs の失敗 32 回・借り手 1 人のままだった
LOG_GROW_AFTER = 20       # 続けてこの回数読めたら幅を倍に戻す
SCAN_BUDGET_SEC = 15      # ログ読みがこの秒数を超えたら、古い側は次の回へ
LOG_RETRY_SEC = 3600      # 断られた幅をもう一度試すまで
LOG_LAG = 5               # 新しい側は先頭の 5 ブロック手前まで（提供元の先頭の遅れ）
FWD_START = 3000          # 初回は 3,000 ブロック前から
MAX_BORROWERS = 4000
MC_CHUNK = 150
MAX_CANDIDATES = 8        # 1 回に試算する借り手の数
MAX_ROUTES = 8
SIZES = ((1, 1), (1, 2), (1, 5), (1, 10))
SIM_GAS = 3_000_000          # 12-18：試算 1 回のガス上限（中継の既定 1,000 万で「重すぎる」と断られていた。清算＋換金は 100 万前後）
REDEEM_BLOCK_SEC = 1800      # 12-18：担保の引き出し（redeem）が失敗した市場は 30 分外し、別の担保の市場で試す   # 返済額：上限の全部・半分・2 割・1 割（12-17 小口を足す）
# これ未満の返済は塵として試算しない。12-23 監査 c：0.5 → 0.25。本番に出てから、相手 0x82732709 が mEURC の分配口を 0.31〜0.56 ドルの返済で 14 回取り、
# こちらは 0.5 ドルたまるのを待っていた。依頼を出す条件（INTENT_MARGIN）は変えていないので、合わない小口は出さない
# 12-26：0.25 → 0.2（いまのガス代で損をしない境目の近く。base の単位と同じ値にすること：違うと、間の件をどちらも取らない）
MIN_REPAY_USD = 0.2
THIN_TTL = 600            # 下の線を信じる秒数。過ぎたら 1 人だけ試算して引き直す
THIN_SLACK = 1.02         # 「プラスだが送る下限（INTENT_MARGIN）に届かない」と分かった組は、下限に届く見込みの現金（thin_need）のこの倍になるまで試算し直さない
CAND_BUDGET_SEC = 30      # 読み終わってから試算に必ず残す秒数
STEP_BUDGET_SEC = 50      # 12-19 22:45：150 → 50。成績表で 1 回 152.66 秒（間隔 60 秒・依頼の寿命 90 秒）。古い試算の依頼を出さないよう 1 回を間隔の中に収める
SKIP_DUST_SEC = 1800      # 塵の借り手を次に見るまで（分配口に手数料がたまれば取れる額が増えるので短め）
SKIP_AWAY_SEC = 60        # 担保の市場がこの回だけ対象から外れている借り手を次に見るまで
SKIP_FAIL_SEC = 1800      # 試算が全部リバートだった借り手を次に見るまで
SKIP_NEG_SEC = 600        # 試算は通ったがガス後マイナスだった借り手を次に見るまで。値段・ガス代・現金は動くので、道が無い人より早く見直す（12-27：前は同じ 30 分）
GAS_FALLBACK = 900_000    # eth_estimateGas が使えないときの見積もり
L1_FEE_USD = 0.001        # L1 に載せる分。12-22：0.02 → 0.001（自分の受領書 6 件の最大は約 0.000015 ドル）。送る下限は INTENT_MARGIN が決める
# 12-19 22:45 本番の依頼（intents）。送る係（live/ai_live.py）は「ガス上限 1.2 倍 × 手数料の上限（base の 2 倍＋tip）」のガス代を
# 受け取りが超えるときだけ送る。試算の利益が「L2 のガス代（L1 の見積もりを除く）のこの倍数」に届かない小口は、依頼を出さず intent_held に数えるだけ
# 12-25：2.5 → 1.8。2.5 は、送る係が手数料の上限（基本料金の 2 倍）で費用を数えていた時の値。12-23 から送る係は、赤字に見えるときは払う上限を下げて送る
# （下限は ガス 1.2 倍 × 基本料金 1.125 倍 ÷ 0.95 ＝ 約 1.42 倍）。契約に渡す下限（ガス代の 1.5 倍）より上に置く。notes/fb/2026-12-25-0458-moonwell-split-thin.md
# 12-26 オーナー指示「1ドル未満でも損しないなら可能な限り取るようにして」：1.8 → 1.45。1.8 倍まで待つ間に、先に取られていた
# （理由 margin_wait）。送る係が送れる境目（ガス 1.2 倍 × 基本料金 1.125 倍 ÷ 成功の見込み 約 0.95）のすぐ上。これより下げても送る係が断る
# 12-26 夜 オーナー指示「split版の1.2倍…アストラの言う通りにして」：1.45 → 1.2。送る係も、この単位だけは実際に使うガスの見込み（1.2 倍の余りを足さない量）で
# 期待純利益を数える（境目は 基本料金 1.125 倍 ÷ 成功の見込み 0.94 ＝ 約 1.19 倍）
INTENT_MARGIN = 1.2
INTENT_REPEAT_SEC = 60   # 同じ借り手・同じ形の依頼を出し直すまで（状況が変わればすぐ出す）
# 12-19 23:45：依頼は「速い回」でだけ出す。送る係は成績表の last_ok（＝回の始まりの時刻）から 90 秒を超えた依頼を黙って捨て、成績表のファイルは 60 秒に 1 回しか
# 書かれない（runner/runner.py）。1 回 68〜79 秒かかるこの単位の依頼は、見える前に必ず 90 秒を超えていた（23:02 JST 版：last_ok から書き出しまで 97 秒）。
# 遅い回で見つけたプラスは pending に置き、次の回の頭で本番の契約に確かめ直して依頼を出し、その回はそこで終える（数秒）。
# 12-25 17:00（paper-judge）：10 → 45。runner は回が終わった直後に依頼を runner/intents/ へ書き、送る係は 0.05 秒ごとに見る（上の「60 秒に 1 回」は古い）。
# 10 秒を過ぎたプラスを次の回に回すと、確かめ直しの時には担保の現金が先に取られていた（12-25 の失敗 4 回とも RedeemFailed:14。間に合って送れたのは 1 回）。古い依頼は送る係が 90 秒で捨て、送る直前にも試算する。
FRESH_SEC = 45            # 回の始めからこの秒数までなら、その回のうちに依頼を出してよい
PENDING_MAX_SEC = 240     # 置いた依頼の候補を確かめ直すまでの上限（これより古ければ捨てて、ふつうの回で探し直す）
# 12-26 オーナー許可「はい」（速さ・借り手・大口のガス代）：分配後の現金がこの額（ドル）を超えたら、回のほかの仕事より先に試算して依頼を出す。
# きっかけ：12-26 01:16 のブロック 75126223（0x00b5e99f…）。約 130 ドルの現金が出た次のブロックで取られた。こちらは 1 人 約 3 秒の試算を 8 人に順に行い、全部
# 「もう現金が無い」だった（notes/2026-12-26-0200-moonwell-big-first.md）
BIG_CASH_USD = 5.0
BIG_TRY = 12              # 同時に試す数（借り手 × 道 × 額）。12-26：6 → 12。いちばん大きい借り手は道を全部（8 本まで）試す。
# 前は深い順の上 2 本だけで、残高はあるのに今の値段では売れないプールに当たり、cbXRP・wstETH の件を落としていた（12-05 の 0x4f571999 は 7 本目だけが通る）
TRY_SHARE = (6, 2, 2, 1, 1)      # 12 本の枠を、大きい順の借り手 5 人に分ける数（余りは先頭から埋める）
BIG_GRACE = 0.01          # 見込みの半分以上の利益が出る形が 1 つ通ったら、ほかの答えを待つ秒数
SMALL_GRACE = 0.1         # 小口（利幅が薄く、道の差が効く）で、1 つ通った後にほかの道の答えを待つ秒数
QUICK_MAX = 1.5          # 同時の試算を待つ上限（秒）。12-26：前は上限が無く、1 本の答えが来ないと最長 6 秒、見張りも止まった。来ない答えは「読めなかった」
BIG_GAS = 1_100_000       # 証拠の取引の実績 1,083,272。送る係が自分で見積もり直す
BIG_KEEP = 0.9            # 大口の minProfit ＝ 試算の利益のこの割合。送る係はこの割合より少なくしかガス代を払わない（通れば必ず黒字）
READY_MAX = 60            # 用意しておく借り手の数
READY_TTL = 6 * 3600
BIG_DEAD_SEC = 30         # 全部取り消しだった市場は、現金が 2% 以上変わるか、この秒数がたつまで試し直さない
BIG_AGAIN_SEC = 3         # 依頼を出した直後は見張りを休み、ふつうの処理に 1 回分ゆずる（送る係も同じ単位は 60 秒に 1 回）
WATCH_GAP = 0.1           # 先回しの見張りの間隔（秒）。オーナー指示「試算開始は 100ms 以内にしたい」
WATCH_SEC = 2.0           # 重い処理が早く終わっても、この秒数までは見張りを続ける（回と回の間の見ていない時間の割合を減らす）
NO_COOL = True            # runner に間隔を空けさせない
PENDING_MAX = 3           # 送る係が 1 回に読む依頼は 3 本まで
# 利益が残る借入の資産がこの中（換金できるお金：WETH・USDC）のときだけ依頼を出す（12-18 16:55 閉じ込めの守り）
# 12-19 22:55 本番の契約：サーバーの送る係（live/ai_live.py）が 12-19 22:45 JST に Base にデプロイした（wiki status/ai_live.json の
# units.fb_liq_moonwell_split_base.base ＝ deployed 0x1b00e4d8…）。プラスの候補は、本番で送るのと 1 バイトも違わない取引
# （from＝契約の owner、to＝この契約、data＝依頼の calldata）を eth_call で確かめてから依頼にする（live_dry）。
LIVE_CONTRACT = "0x1b00e4d88b725ec0ac61e244f4d95a6b87f49366"
LIVE_OWNER = "0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3"   # 契約の owner（公開のアドレス。live/ai_live.py の OWNER と同じ。鍵ではない）
LIVE_CASH = ("0x4200000000000000000000000000000000000006", "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913")

SESSION = requests.Session()
WATCH_SESSION = requests.Session()      # 先回しの見張りの接続（重い処理の接続と分ける）
HEAD_SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_BORROW = "0x" + kec(b"Borrow(address,uint256,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"LiquidateBorrow(address,address,uint256,address,uint256)").hex()
HOP = "(address,uint8,address)[]"
S_LIQUIDATE = sel("liquidate(uint8,address,address,address,uint256," + HOP + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_ALL = sel("getAllMarkets()")
S_CF = sel("closeFactorMantissa()")
S_INC = sel("liquidationIncentiveMantissa()")
S_ORACLE = sel("oracle()")
S_LIQUIDITY = sel("getAccountLiquidity(address)")
S_ASSETS = sel("getAssetsIn(address)")
S_SNAP = sel("getAccountSnapshot(address)")
S_CASH = sel("getCash()")   # 12-18 07:20：担保の市場に残っている現金（引き出せる上限）
S_SPLIT = sel("split()")   # 0xf7654176。分配口の公開の関数
# 本番の入口（live/Contract.sol）：split() → 清算 を 1 取引で。引数は先頭に分配口、あとは liquidate と同じ
S_LAS = sel("liquidateAfterSplit(address,uint8,address,address,address,uint256," + HOP + ",uint256)")
S_UNDERLYING = sel("underlying()")
S_COMPTROLLER = sel("comptroller()")
S_PRICE = sel("getUnderlyingPrice(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_CLPOOL = sel("getPool(address,address,int24)")
S_AEROPOOL = sel("getPool(address,address,bool)")
S_NEWPOOL = sel("getPool(address,address)")
S_PAIR = sel("getPair(address,address)")
# 契約のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("LiquidateFailed(uint256)").hex(): ("sim_revert_protocol", "LiquidateFailed"),
    "0x" + sel("RedeemFailed(uint256)").hex(): ("sim_revert_protocol", "RedeemFailed"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("TokenCallFailed()").hex(): ("sim_revert_protocol", "TokenCallFailed"),
    "0x" + sel("split()").hex(): ("sim_revert_protocol", "SplitFailed"),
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


def rpc_now(method, params, timeout=6, head=None):
    """中継の使い回し（最長 2 秒前の答え）を使わずに、いまの答えを読む。Base は 0.2 秒ごとにブロックが進むので、先回しの道はこれだけを使う。"""
    r = WATCH_SESSION.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                           headers={"X-QD-Caller": NAME, "X-QD-Fresh": "1", **({"X-QD-Head": head} if head else {})}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def _rpc_send(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        # 12-18 05:00：中継の接続切れ（Connection reset）で借り手の読み取りが落ち、回の大半が空振りしていた（rpc_denied 153 回）。
        # 本番 bot と同じく 1 回だけ新しい接続でやり直す
        time.sleep(0.2)
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(to, data, frm=None, override=None, gas=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    if gas:
        tx["gas"] = hex(gas)
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + ([override] if override else []))[2:])


def _mc_part(part):
    """まとめ読み 1 回。12-20：中継の既定のガス上限（1,000 万）を超えると「out of gas」で回ごと落ちていた
    （成績表の last_error）。そのときは半分に割って読み直す（1 件まで割っても重いならそのまま失敗を上げる）。"""
    try:
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]))
        return decode(["(bool,bytes)[]"], ret)[0]
    except RpcError as e:
        m = str(e).lower()
        if len(part) > 1 and ("out of gas" in m or "gas required exceeds" in m):
            h = len(part) // 2
            return list(_mc_part(part[:h])) + list(_mc_part(part[h:]))
        raise


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        part = [(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]]
        out += _mc_part(part)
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
    """試算のリバート → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        kind, name = REVERT_KIND[d[:10]]
        if name in ("RedeemFailed", "LiquidateFailed") and len(d) >= 74:
            name += ":" + str(int(d[10:74], 16))       # 12-18：Compound 型の失敗コード（14＝金庫の現金不足 など）を残す
        return kind, name
    if "out of gas" in str(e).lower() or "gas required exceeds" in str(e).lower():
        return "sim_too_heavy", "out_of_gas"            # 12-18：試算が重すぎる（ガス上限 3M で打ち切る）
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def dry_override():
    """未デプロイの契約を仮のアドレスに置く state override（owner・morpho・aavePool・wnative は slot 0〜3）。
    owner は Multicall3（試算では Multicall3 が split() のあとに liquidate を呼ぶ。本番では両方を行う自分の契約になる）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(MULTICALL3), slot(1): word(MORPHO),
                                                      slot(2): word(AAVE_POOL), slot(3): word(WETH)}}}



def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）。12-18 P69（オーナー指示「P69 を直す」）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。
    試算の利益は超えない。前は半分だけで、通っても半分がガス代より少なければガス後マイナスになりえた。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))

def split_data(m_coll, data):
    """試算する取引：Multicall3.tryAggregate(false, [分配口.split(), 仮の契約.liquidate(…)])。"""
    return S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(SPLITTERS[m_coll], S_SPLIT), (DRY_ADDR, bytes(data))]])


def split_then(m_coll, data, override):
    """split() → liquidate を 1 回の eth_call で動かし、利益（借入の資産）を返す。どちらかが失敗なら RpcError（data に理由）。"""
    ret = call(MULTICALL3, split_data(m_coll, data), frm=DRY_OWNER, override=override, gas=SIM_GAS)
    (ok_s, _out_s), (ok_l, out) = decode(["(bool,bytes)[]"], ret)[0]
    if not ok_s:
        raise RpcError({"message": "execution reverted: split", "data": "0x" + S_SPLIT.hex()})
    if not ok_l or len(out) < 32:
        raise RpcError({"message": "execution reverted", "data": "0x" + bytes(out).hex()})
    return int.from_bytes(out[:32], "big")


def split_cash(state, res):
    """split() のあとに市場の現金がいくらになるかを 1 回の eth_call（getCash → split() → getCash）で測る。
    → 現金が増える市場の集合。state["split_cash"] = {市場: [今の現金, split() のあとの現金]}"""
    ms = [m for m in SPLITTERS if m in state["markets"]]
    part = []
    for m in ms:
        part += [(m, S_CASH), (SPLITTERS[m], S_SPLIT), (m, S_CASH)]
    state["split_cash"] = {}
    if not part:
        return set()
    try:
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), frm=DRY_OWNER, gas=SIM_GAS)
        rs = decode(["(bool,bytes)[]"], ret)[0]
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "split_cash:" + str(e)[:120])
        return set()
    out, failed = {}, []
    for i, m in enumerate(ms):
        (ok0, r0), (oks, _), (ok1, r1) = rs[3 * i:3 * i + 3]
        if not oks:
            failed.append(m[:10])
        if ok0 and ok1 and oks and len(r0) >= 32 and len(r1) >= 32:
            out[m] = [int.from_bytes(r0[:32], "big"), int.from_bytes(r1[:32], "big")]
    state["split_cash"] = out
    res["split_cash"] = {m[:10]: v for m, v in out.items()}
    if failed:
        res["split_failed"] = failed
    return {m for m, (a, b) in out.items() if b > a}


def liq_data(src, m_debt, m_coll, borrower, repay, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut), ...]（担保の資産 → 借入の資産）。"""
    return S_LIQUIDATE + encode(["uint8", "address", "address", "address", "uint256", HOP, "uint256"],
                                [src, m_debt, m_coll, borrower, repay, [tuple(h) for h in route], min_profit])


def las_data(splitter, src, m_debt, m_coll, borrower, repay, route, min_profit):
    """本番で送る calldata：liquidateAfterSplit(分配口, src, mDebt, mColl, borrower, repay, route, minProfit)。
    試算（split_data）と同じ順（split() → liquidate）を、自分の契約の 1 つの入口で行う。"""
    return S_LAS + encode(["address", "uint8", "address", "address", "address", "uint256", HOP, "uint256"],
                          [splitter, src, m_debt, m_coll, borrower, repay, [tuple(h) for h in route], min_profit])


def live_dry(data):
    """本番で送るのと同じ取引（owner → 本番の契約の liquidateAfterSplit）を eth_call。→ (True, 利益) か (False, 理由)。"""
    pinned, PIN["block"] = PIN["block"], None      # 12-25 17:55（paper-judge）：ここだけは最新で確かめる。回の始めのブロックのままだと、32 秒前の状態で「通る」と答えていた
    try:
        ret = call(LIVE_CONTRACT, data, frm=LIVE_OWNER, gas=SIM_GAS)
    except Exception as e:  # noqa: BLE001
        return False, classify_revert(e)[1]
    finally:
        PIN["block"] = pinned
    if len(ret) < 32:
        return False, "empty_return"      # コードが無い番地は空を返す（契約が入れ直された・番地が違う）
    return True, int.from_bytes(ret[:32], "big")


def intent_for(state, borrower, pair, best, p_usd, cost, net, now):
    """本番の依頼を出すか。→ (依頼 or None, 出さない理由 or None)。同じ借り手・同じ形は INTENT_REPEAT_SEC の間は出し直さない。"""
    if str(state["markets"][pair["m_debt"]]).lower() not in LIVE_CASH:
        return None, "debt_not_cash"
    # 12-19 23:10：送る係の勘定は L2 のガス代だけ（estimateGas × 1.2 ×（base の 2 倍＋tip）≒ この単位の L2 の分の 2.4 倍）。
    # 前は L1 の見積もり 0.02 ドルごと 2.5 倍にしていて、ガス後プラスの候補（利益 0.039・L2 のガス 0.0135 ドル）を止めていた
    if p_usd < INTENT_MARGIN * max(0.0, cost - L1_FEE_USD):
        return None, "margin"
    key = intent_key(pair["m_debt"], pair["m_coll"], best["repay"], best["src"], best["route"])
    sent = state.setdefault("intent_sent", {})
    last = sent.get(borrower)
    if last and last[0] == key and now - last[1] < INTENT_REPEAT_SEC:
        return None, "repeat"
    sent[borrower] = [key, int(now)]
    for b in [b for b, v in sent.items() if now - v[1] > 6 * 3600]:
        sent.pop(b)
    data = las_data(SPLITTERS[pair["m_coll"]], best["src"], pair["m_debt"], pair["m_coll"], borrower, best["repay"], best["route"],
                    min_profit_floor(best["profit"], p_usd, cost))
    return {"chain": CHAIN, "why": f"{borrower[:10]} 純益 {net:.4f} ドル", "data": "0x" + data.hex()}, None


def intent_key(m_debt, m_coll, repay, src, route):
    """依頼の見分け。12-26：前は道の段数だけで、別のプールを通る道も「同じ依頼」として 60 秒止めていた"""
    return "%s|%s|%s|%d|%s" % (m_debt, m_coll, repay, src, route_tag(route))


def fast_intents(state, res, t0):
    """前の回（遅い回）が置いた依頼の候補を、回の頭で本番の契約に確かめ直して出す。→ 1 本でも出したら True（その回はそこで終える）。
    確かめるのは owner → 本番の契約の eth_call 1 回（送る係が送るのと同じ取引）。ガスの数は置いたときの見積もり、ガスの値段と ETH の価格は今の値。"""
    pend = [p for p in state.pop("pending", []) if t0 - p.get("t", 0) <= PENDING_MAX_SEC]
    if not pend or not state.get("markets"):
        return False
    res["fast_path"] = len(pend)
    try:
        gas_price = int(rpc("eth_gasPrice", []), 16)
        eth_usd = eth_price(state)
    except Exception:
        state["pending"] = pend      # 12-26：値段が読めなかっただけ。候補は次の回に確かめる（前は消えていた）
        raise
    if eth_usd <= 0:                 # 12-27：例外ではなく 0 が返った時も同じ（前はここで候補が全部消えていた）
        state["pending"] = pend
        fail(res, "price_unreliable", "ETH の価格が取れない（確かめ直しの候補は次の回へ）")
        return False
    ld, held, cands = res.setdefault("live_dry", {}), res.setdefault("intent_held", {}), []
    sent = state.setdefault("intent_sent", {})
    for p in pend[:PENDING_MAX]:
        why = None
        route = [tuple(h) for h in p["route"]]
        splitter = SPLITTERS.get(p["m_coll"])
        c = {"borrower": p["borrower"], "m_debt": p["m_debt"], "m_coll": p["m_coll"], "result": "fast_recheck", "found_block": p.get("block")}
        cands.append(c)
        if not splitter or str(state["markets"].get(p["m_debt"], "")).lower() not in LIVE_CASH:
            why = "debt_not_cash"
        else:
            ok, out = live_dry(las_data(splitter, p["src"], p["m_debt"], p["m_coll"], p["borrower"], p["repay"], route, 1))
            name = "ok" if ok else str(out)
            ld[name] = ld.get(name, 0) + 1
            c["live_dry"] = name
            if not ok:
                why = "live_dry"
                if name == "rpc":            # 12-27：聞けなかっただけで、取り消しではない。期限（PENDING_MAX_SEC）までは次の回に聞き直す
                    state.setdefault("pending", []).append(p)
            else:
                p_usd, cost, net = net_usd(out, p["debt_price"], p["gas"], gas_price, eth_usd)
                c.update({"live_profit_usd": round(p_usd, 6), "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
                if net <= 0 or p_usd < INTENT_MARGIN * max(0.0, cost - L1_FEE_USD):
                    why = "margin"
                elif time.time() - t0 > FRESH_SEC:
                    why = "slow_run"          # 確かめ直しが遅れた（中継が重い）。古い依頼は出さない
                else:
                    mp = min_profit_floor(out, p_usd, cost)
                    c["min_profit"] = mp
                    data = las_data(splitter, p["src"], p["m_debt"], p["m_coll"], p["borrower"], p["repay"], route, mp)
                    res.setdefault("intents", []).append(
                        {"chain": CHAIN, "why": f"{p['borrower'][:10]} 純益 {net:.4f} ドル", "data": "0x" + data.hex()})
                    c["intent"] = 1
                    sent[p["borrower"]] = [intent_key(p["m_debt"], p["m_coll"], p["repay"], p["src"], route), int(t0)]
        if why:
            c["intent_held"] = why
            held[why] = held.get(why, 0) + 1
    if not held:
        res.pop("intent_held", None)
    if not res.get("intents"):
        res["fast_candidates"] = cands[:PENDING_MAX]
        return False
    res.update({"candidates": cands[:PENDING_MAX], "eth_usd": round(eth_usd, 2), "gas_price_gwei": round(gas_price / 1e9, 6),
                "sec": round(time.time() - t0, 2)})
    return True


def pctl(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(len(xs) * q))] if xs else None


# 工程ごとの所要（ms、最近 LAT_KEEP 件。計測だけで、送るかどうかには使わない）。gap＝見る間隔、read＝現金の読み取り、sim＝同時の試算（練習を含む）、
# hit＝現金を読み始めてから、通る形が決まるまで（本物の機会だけ）
LAT_KEEP, DRILL_SEC = 2000, 60.0
LAT_MS = {"gap": [], "read": [], "sim": [], "hit": []}
DRILL = {"t": 0.0}


def lat(kind, ms):
    xs = LAT_MS[kind]
    xs.append(round(ms))
    del xs[:-LAT_KEEP]


def lat_report():
    return {k: {"n": len(xs), "p50": pctl(xs, 0.5), "p95": pctl(xs, 0.95), "p99": pctl(xs, 0.99)} for k, xs in LAT_MS.items() if xs}


def drill(tries_of):
    """DRILL_SEC に 1 回、機会が無くても同じ本数の試算を同時に出して、掛かる時間を測る（結果は使わない）。"""
    now = time.time()
    if now - DRILL["t"] < DRILL_SEC:
        return
    DRILL["t"] = now
    try:
        calls = tries_of()
        if calls:
            t = time.time()
            with ThreadPoolExecutor(BIG_TRY) as ex:
                got = list(ex.map(lambda d: live_now(d), calls))
            if any(g is not None for g in got):
                lat("sim", (time.time() - t) * 1000)
    except Exception:  # noqa: BLE001
        pass


# 12-26：見張りと、見張りが見つけた後の試算が読む状態。前は「pending」（確定前）だったが、中身は 1 つ前のブロックの状態と同じだった
# （60 回中 60 回。番号だけが 1 つ大きく見えて、早いと読み違えていた）。pending は読める窓口が 1 つだけで、送る前の確認も 3 か所へ同時に聞けないので、最新に戻した
S_BLOCKNO = bytes.fromhex("42cbb15c")      # Multicall3 の getBlockNumber()。見張りの答えがどのブロックの状態かを見る
EYE_TAG = "latest"
HEDGE_SEC = 0.08          # 現金の読み取りがこの時間で答えなければ、同じ中身をもう 1 本聞き、先に来た答えを使う（遅い提供元 1 つで見張りが止まらないように）
HEDGE_POOL = ThreadPoolExecutor(6)
HEDGED = {"n": 0, "second": 0}


def read_first(tx):
    """最新の状態での eth_call。2 本目はガスの上限を 1 だけ変える（中継が同じ要求をまとめて、1 本目と一緒に待たせないように）。"""
    HEDGED["n"] += 1
    head = [f"-1,{HEAD['n']}"] if HEAD["n"] else []      # 最後の答え（ブロックの番号）が知らせより古ければ、中継が別の窓口に聞き直す
    a = HEDGE_POOL.submit(rpc_now, "eth_call", [tx, EYE_TAG], 3, *head)
    done, _ = wait([a], timeout=HEDGE_SEC)
    if done:
        return a.result()
    HEDGED["second"] += 1
    b = HEDGE_POOL.submit(rpc_now, "eth_call", [{**tx, "gas": hex(int(tx["gas"], 16) - 1)}, EYE_TAG], 3, *head)
    done, rest = wait([a, b], return_when=FIRST_COMPLETED)
    for f in list(done) + list(rest):
        try:
            return f.result()
        except Exception:  # noqa: BLE001
            continue
    return a.result()


def note_ready(state, borrower, positions, now):
    """現金が増えた瞬間にすぐ試せるよう、借り手ごとに（借入の市場・返せる上限・分配口のある担保の市場と量）を覚えておく。"""
    ready = state.setdefault("ready", {})
    ready.pop(borrower, None)
    debts = [p for p in positions if p["borrow"] > 0 and p["price"] > 0 and str(state["markets"].get(p["m"], "")).lower() in LIVE_CASH]
    colls = {p["m"]: [p["bal"] * p["rate"] // 10 ** 18, p["price"]] for p in positions if p["m"] in SPLITTERS and p["bal"] > 0 and p["price"] > 0}
    if not debts or not colls:
        return
    d = max(debts, key=lambda p: usd(p["borrow"], p["price"]))
    ready[borrower] = {"t": int(now), "m_debt": d["m"], "cap": d["borrow"] * state["cf"] // 10 ** 18, "price": d["price"], "colls": colls}
    for b in sorted(ready, key=lambda b: (not ready[b].get("away"), ready[b]["t"]))[:max(0, len(ready) - READY_MAX)]:
        ready.pop(b)


def mark_away(state, short):
    """用意した人のうち、いまは割れていない人に印（away）を付ける。消さないのは、すぐまた割れることがあるから。big_find は印の無い人を先に試す。
    12-27：前は、健全に戻った大きい人が最長 READY_TTL の間いちばん前に残り、現金が入った時の枠（BIG_TRY 本）を先に使っていた。"""
    now_short = {b for b, _ in short}
    for b, e in state.get("ready", {}).items():
        if b in now_short or e.get("opens"):
            e.pop("away", None)
        else:
            e["away"] = 1


def ready_repay(state, e, m_coll, cash):
    """用意した借り手の返済額：返せる上限と、取れる担保（分配後の現金と借り手の担保の小さい方）の小さい方。"""
    have, price = e["colls"][m_coll]
    inc = max(state["inc"], 10 ** 18)
    if m_coll == e["m_debt"] and inc > 10 ** 18:      # 借りと担保が同じ市場：返済したお金がその市場の現金になる。足りないのは上乗せの分だけ（12-05 の 0xedac4667 など）
        cash = cash * inc // (inc - 10 ** 18)
    cap = usd(min(have, cash), price) * 1e18 / inc
    return min(e["cap"], int(cap * 1e36 / e["price"])) * 9995 // 10000


def live_now(data, over=None, tag="latest", sec=6):
    """live_dry と同じ取引を、固定したブロックではなく最新で確かめる。同時に何本も呼べる（PIN に触らない）。→ 利益、取り消しなら -1、読めなければ None"""
    try:
        out = rpc_now("eth_call", [{"from": LIVE_OWNER, "to": LIVE_CONTRACT, "data": "0x" + data.hex(), "gas": hex(SIM_GAS)}, tag, *([over] if over else [])], sec)
        return int(out[2:66], 16) if len(out) >= 66 else None
    except RpcError as e:
        return -1 if "revert" in str(e).lower() else None
    except Exception:  # noqa: BLE001
        return None


# 残高の置き場所（balanceOf の mapping の slot）。練習の入力で、市場に現金があることにするためだけに使う
BAL_SLOT = {"0x833589fcd6edb6e08f4c7c32d4f71b54bda02913": 9, "0x4200000000000000000000000000000000000006": 3,
            "0x60a3e35cc302bfa44cb288bc5a4f316fdb1adb42": 9, "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf": 9}
PRACTICE_USD = 200


def practice_input(state):
    """送る係の練習（署名の直前までの所要の計測）に渡す形：用意済みの借り手 1 人の calldata と、その担保の市場に現金があることにする書き換え。送る依頼ではない。"""
    inc = max(state.get("inc") or 0, 10 ** 18)
    for b, e in sorted(state.get("ready", {}).items(), key=lambda x: -usd(x[1]["cap"], x[1]["price"])):
        if e.get("opens"):
            continue                              # 時刻がまだの人は、いま試すと取り消される
        for m, (have, price) in e["colls"].items():
            tok = str(state["markets"].get(m, "")).lower()
            rs = state.get("routes", {}).get((state["markets"][m] + "|" + state["markets"][e["m_debt"]]).lower(), {}).get("r") or []
            size = min(PRACTICE_USD, usd(e["cap"], e["price"]), usd(have, price) * 0.9)
            if tok not in BAL_SLOT or not rs or m == e["m_debt"] or size < PRACTICE_USD / 20:
                continue
            repay, cash = int(size * 1e36 / e["price"]), int(size * 1.3 * inc / 1e18 * 1e36 / price)
            return {"chain": CHAIN, "data": "0x" + las_data(SPLITTERS[m], 0, e["m_debt"], m, b, repay, [tuple(h) for h in rs[0]], 1).hex(),
                    "cash": {"token": tok, "holder": m, "slot": BAL_SLOT[tok], "amount": str(cash)}}
    return None


def drill_calls(state):
    """練習用の手順：用意した借り手の、返せる額が大きい順に BIG_TRY 本（現金が無いので取り消される）。"""
    out = []
    for b, e in sorted(state.get("ready", {}).items(), key=lambda x: -usd(x[1]["cap"], x[1]["price"])):
        for m in e["colls"]:
            routes = state.get("routes", {}).get((state["markets"][m] + "|" + state["markets"][e["m_debt"]]).lower(), {}).get("r") or []
            out += [las_data(SPLITTERS[m], 0, e["m_debt"], m, b, max(1, e["cap"]), [tuple(h) for h in r], 1) for r in routes[:2]]
        if len(out) >= BIG_TRY:
            break
    return out[:BIG_TRY]


def route_tag(route):
    """道の見分け（通るプールと順番で決まる。並び順や段数だけでは決めない）"""
    return hashlib.sha1(json.dumps(route, default=str).encode()).hexdigest()[:8]


def quick_best(fn, tries, good, grace=None):
    """全部を同時に試し、良い答え（good）が 1 つ出たら BIG_GRACE 秒だけ待って進む。答えの無いものは None（読めなかった扱い）。
    12-26 03:28 の実例：相手は現金が入った次のブロック（0.2 秒後）に取った。うちは全部の答えを待って 0.64 秒かかった"""
    ex = ThreadPoolExecutor(BIG_TRY)
    try:
        fs = [ex.submit(fn, x) for x in tries]
        left, end, stop = set(fs), None, time.time() + QUICK_MAX
        while left:
            done, left = wait(left, timeout=max(0, (stop if end is None else min(end, stop)) - time.time()), return_when=FIRST_COMPLETED)
            if end is None and any(not f.exception() and f.result() and f.result() > 0 and good(f.result(), x) for f, x in zip(fs, tries) if f in done):
                end = time.time() + (BIG_GRACE if grace is None else grace)
            if not done:
                break
        return [f.result() if f.done() and not f.exception() else None for f in fs]
    finally:
        ex.shutdown(wait=False, cancel_futures=True)


# ---------------- 先に試算しておく（12-26 オーナー指示「先読み済み候補を利用して、現金増加後のRPC呼び出し回数を最小化する」） ----------------
# 市場 → (原資産, その市場の残高の置き場所)。12-26 に 1 つずつ書き換えて getCash が変わることを確かめた。市場の帳簿の現金は slot 20。
# 送る取引には使わない（試算のときだけ「現金がある」ことにする）
CASH_KEY = {
    "0x628ff693426583d9a7fb391e54366292f509d457": ("0x4200000000000000000000000000000000000006", "0x278830f2e642a03244a69d5e64387702ce2bfed951f0caefa93fc4f5323cad89"),
    "0xedc817a28e8b93b03976fbd4a3ddbc9f7d176c22": ("0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", "0x9bbcc4d94f5eefaf451d554852605a29382a710d403e60f88ac5df42fb1c35b8"),
    "0xf877acafa28c19b96727966690b2f44d35ad5976": ("0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf", "0x4dc01f26d6d8e04afad1aa258e603dccdfeb07b45be266180f8af0ba0f475ed1"),
    "0xb682c840b5f4fc58b20769e691a6fa1305a501a2": ("0x60a3e35cc302bfa44cb288bc5a4f316fdb1adb42", "0xdc992dbb73365caf92f1b299928b5a45c604d35be8dc27c28b1371f591ab13a4"),
}
PLAN_TTL = 900            # 先の試算を使ってよい秒数（送る係が最新の状態で必ず確かめ直すので、古くても損にはならない）
PLAN_GAP = 3.0            # 先の試算を足す間隔。1 組ずつ・1 本ずつ：2 秒ごとに 2 組を同時に出すと、見張りの読み取りの p95 が 134 → 300 ms に悪くなった（12-26 実測）
PLAN_PAIRS = 1            # 1 回に試算する（借り手, 担保の市場）の数
PLAN_ROUTES = 4
PLAN_HAIR = 0.8           # 見込みの利益をこの割合に下げて minProfit の元にする（量が違うときのずれの分）
PLAN_RETRY = 30           # 先の試算で出した組は、この秒数はふつうの試算に戻す（送る係が断ったときに同じ依頼を繰り返さない）
PLAN, PLAN_USED, PLAN_N = {}, {}, {"t": 0.0, "fast": 0}


def cash_over(m, amount):
    tok, key = CASH_KEY[m]
    val = "0x" + int(amount).to_bytes(32, "big").hex()
    return {tok: {"stateDiff": {key: val}}, m: {"stateDiff": {"0x" + (20).to_bytes(32, "big").hex(): val}}}


def plan_gas(data, over):
    """先の試算の形のガスの量（1.2 倍）。送る係の署名の下書きに使う。読めなければ None（送る係が今までどおり自分で見積もる）。"""
    try:
        return int(int(rpc_now("eth_estimateGas", [{"from": LIVE_OWNER, "to": LIVE_CONTRACT, "data": "0x" + data.hex()}, "latest", over], 6), 16) * 1.25)
    except Exception:  # noqa: BLE001
        return None


def plan_some(state, now):
    """用意した借り手のうち、先の試算が無い・古い組を大きい順に少しずつ「その市場に現金がある」ことにして試算し、いちばん良い道を PLAN に覚える。"""
    if now - PLAN_N["t"] < PLAN_GAP:
        return 0
    PLAN_N["t"] = now
    todo = []
    for b, e in state.get("ready", {}).items():
        for m in e["colls"]:
            old = PLAN.get((b, m))
            if m in CASH_KEY and not e.get("opens") and not e.get("away") and (not old or now - old["t"] > PLAN_TTL * 2 // 3):
                amt = ready_repay(state, e, m, e["colls"][m][0])
                if usd(amt, e["price"]) >= BIG_CASH_USD / 2:
                    todo.append((bool(old), -usd(amt, e["price"]), b, m, amt))
    jobs = []
    for _, _, b, m, amt in sorted(todo)[:PLAN_PAIRS]:
        e = state["ready"][b]
        rs = state.get("routes", {}).get((state["markets"][m] + "|" + state["markets"][e["m_debt"]]).lower(), {}).get("r") or []
        old = PLAN.get((b, m))
        if old and old["g"] > 0:      # 前に良かった道があれば、次の回はその道と 1 番目だけ
            rs = [old["route"]] + [r for r in rs[:1] if [tuple(h) for h in r] != old["route"]]
        jobs += [(b, m, amt, [tuple(h) for h in r]) for r in rs[:PLAN_ROUTES]]

    def one(x):
        b, m, amt, route = x
        e = state["ready"][b]
        return live_now(las_data(SPLITTERS[m], 0, e["m_debt"], m, b, amt, route, 1), cash_over(m, e["colls"][m][0] * 2))
    got = [one(x) for x in jobs]
    for (b, m, amt, route), g in zip(jobs, got):
        if g is None:
            continue
        best = PLAN.get((b, m))
        if not best or best["t"] != now or g > best["g"]:
            PLAN[(b, m)] = {"t": now, "debt": state["ready"][b]["m_debt"], "rep": amt, "g": g, "route": route}
    for (b, m), pl in list(PLAN.items()):
        if pl["t"] == now and pl["g"] > 0:
            pl["gas"] = plan_gas(las_data(SPLITTERS[m], 0, pl["debt"], m, b, pl["rep"], pl["route"], 1), cash_over(m, state["ready"][b]["colls"][m][0] * 2))
    for k in [k for k in PLAN if now - PLAN[k]["t"] > PLAN_TTL]:
        PLAN.pop(k, None)
    return len(jobs)


def planned(state, tries, t0):
    """現金が入ったとき、いちばん大きい候補に使える先の試算があれば、ここでは試算せずにその形を返す（最新での確かめは送る係が必ず行う）。"""
    v, m, b, amt, _ = tries[0]
    e, pl = state["ready"][b], PLAN.get((b, m))
    if not pl or pl["g"] <= 0 or pl["debt"] != e["m_debt"] or t0 - pl["t"] > PLAN_TTL or e.get("opens") or t0 - PLAN_USED.get((b, m), 0) < PLAN_RETRY:
        return None
    g = int(pl["g"] * min(1.0, amt / pl["rep"]) * PLAN_HAIR)
    if usd(g, e["price"]) < BIG_CASH_USD * 0.02:
        return None
    PLAN_USED[(b, m)] = t0
    PLAN_N["fast"] += 1
    log = {"t": int(t0), "gas": pl.get("gas"), "profit": int(g / PLAN_HAIR), "before_sec": round(time.time() - t0, 2), "sim_sec": 0.0, "tries": 0, "passed": 1, "unread": 0, "plan": True, "plan_age": round(t0 - pl["t"]),
           "repay_usd": round(v, 2), "profit_usd": round(usd(g, e["price"]), 4)}
    return log, (usd(g, e["price"]), g, (v, m, b, amt, pl["route"]), e["m_debt"])


def spread(lists, n):
    """同時に試す n 本の枠を、大きい順の借り手に分ける（TRY_SHARE）。余った枠は、先頭の人から順に残りの形で埋める。
    2 人までなら前と同じ配分。3 人以上のとき、いちばん大きい人だけで枠が埋まり、ほかの人を 1 度も試さないことが無いようにする。"""
    take = [min(len(x), k) for x, k in zip(lists, TRY_SHARE)]
    for i, x in enumerate(lists[:len(take)]):
        take[i] += min(len(x) - take[i], n - sum(take))
    for x in lists[len(take):]:      # 12-27：5 人の形が少なくて枠が余れば、6 人目からも試す（前は枠を空けたまま出していた）
        take.append(min(len(x), n - sum(take)))
    return [y for x, k in zip(lists, take) for y in x[:k]]


def big_find(state, t0):
    """分配後の現金が BIG_CASH_USD を超えた市場があれば、用意した借り手で本番の契約への試算を同時に行う（state は読むだけ）。
    → (記録, いちばん利益の大きい形)。現金が無ければ None"""
    ready = {b: e for b, e in state.get("ready", {}).items() if t0 - e["t"] < READY_TTL}
    ms = [m for m in SPLITTERS if any(m in e["colls"] for e in ready.values())]
    if not ms:
        return None
    part = [x for m in ms for x in ((m, S_CASH), (SPLITTERS[m], S_SPLIT), (m, S_CASH))]
    tx = {"from": DRY_OWNER, "to": MULTICALL3, "gas": hex(SIM_GAS), "data": "0x" + (S_TRY + encode(["bool", "(address,bytes)[]"], [False, part + [(MULTICALL3, S_BLOCKNO)]])).hex()}
    rs = decode(["(bool,bytes)[]"], bytes.fromhex(read_first(tx)[2:]))[0]
    found, cashes = [], {}
    for i, m in enumerate(ms):
        (ok0, r0), (oks, _), (ok1, r1) = rs[3 * i:3 * i + 3]
        if not (ok0 and oks and ok1 and len(r0) >= 32 and len(r1) >= 32):
            continue
        cash = int.from_bytes(r1[:32], "big")
        dead = state.get("big_dead", {}).get(m)
        tried = dead[2] if dead and t0 - dead[1] < BIG_DEAD_SEC and abs(cash - dead[0]) <= dead[0] * 0.02 else []
        # さっき取り消しだった形（借り手|番号）だけ休む（0.1 秒ごとに試し直さない）。まだ試していない形と人は続けて試す。
        # 12-26：前は借り手ごとに休ませ、12 本の枠から漏れて 1 度も試していない人まで 30 秒休ませていた
        es = []
        # 12-27：いま割れている人（near=1）を先に、大きい順。健全に戻った人（away）は後ろ。5 人で BIG_TRY 本に足りなければ 6 人目からも足す
        for near, v, b in sorted(((0 if e.get("away") else 1, usd(ready_repay(state, e, m, cash), e["price"]), b) for b, e in ready.items() if m in e["colls"]), reverse=True):
            if len(es) >= len(TRY_SHARE) and sum(len(x[2]) for x in es) >= BIG_TRY:
                break
            if v < BIG_CASH_USD / 2:
                continue
            e = ready[b]
            routes = state.get("routes", {}).get((state["markets"][m] + "|" + state["markets"][e["m_debt"]]).lower(), {}).get("r") or []
            repay = ready_repay(state, e, m, cash)
            shapes = [(x, repay) for x in routes] + ([(routes[0], repay * 98 // 100), (routes[0], repay // 2)] if routes else [])
            names = [f"{b}|{route_tag(r)}|{max(0, n - len(routes) + 1)}" for n, (r, _) in enumerate(shapes)]      # 12-26：前は並びの番号。道の順が変わると、試していない形を休ませた
            left = [(v, m, b, amt, [tuple(h) for h in route], k) for k, (route, amt) in zip(names, shapes) if k not in tried]
            if left:
                es.append((near, v, left))
        if not es or max(x[1] for x in es) * max(state["inc"], 10 ** 18) / 1e18 < BIG_CASH_USD * 0.99:
            continue
        cashes[m] = [cash, dead[1] if tried else t0, list(tried)]
        found += es
    if not found:
        return None
    picked = spread([x for _, _, x in sorted(found, key=lambda y: (-y[0], -y[1]))], BIG_TRY)
    tries = [x[:5] for x in picked]
    fast = planned(state, tries, t0)
    if fast:
        return fast
    t1 = time.time()
    got = quick_best(lambda x: live_now(las_data(SPLITTERS[x[1]], 0, ready[x[2]]["m_debt"], x[1], x[2], x[3], x[4], 1), tag=EYE_TAG, sec=QUICK_MAX), tries,      # 待つのは QUICK_MAX まで。それより遅い答えは捨てるので、聞き続けない
                     lambda g, x: usd(g, ready[x[2]]["price"]) >= x[0] * max(state["inc"] - 10 ** 18, 0) / 1e18 * 0.5)
    best = max(((usd(g, ready[x[2]]["price"]), g, x) for g, x in zip(got, tries) if g and g > 0), default=None, key=lambda y: y[0])
    lat("sim", (time.time() - t1) * 1000)
    log = {"t": int(t1), "before_sec": round(t1 - t0, 2), "sim_sec": round(time.time() - t1, 2), "tries": len(tries), "passed": sum(1 for g in got if g and g > 0), "unread": sum(1 for g in got if g is None),
           "repay_usd": round(tries[0][0], 2), "profit_usd": round(best[0], 4) if best else None}
    if best and best[0] < BIG_CASH_USD * 0.02:
        best = None
    if not best:
        for g, x in zip(got, picked):
            if g is not None:      # 読めなかった形は、失敗に数えない
                cashes[x[1]][2].append(x[5])
        state.setdefault("big_dead", {}).update({m: c for m, c in cashes.items() if c[2]})
    return log, best and (best[0], best[1], best[2], ready[best[2][2]]["m_debt"])


def big_take(state, res, t0, hit):
    """見つけた形を記録し、通ったものがあれば依頼にする。→ 出したら True"""
    log, best = hit
    state["big_log"] = (state.get("big_log", []) + [log])[-20:]
    if not best:
        return False
    p_usd, profit, (_, m, b, amt, route), m_debt = best
    state["big_t"] = t0 - (BIG_AGAIN_SEC - 0.5 if log.get("plan") else 0)      # 先の試算の依頼が断られたら、すぐふつうの試算でやり直す
    res.setdefault("intents", []).append({"chain": CHAIN, "pending": EYE_TAG == "pending", "ptoken": str(state["markets"].get(m_debt, "")).lower(),
                                          **({"gas": log["gas"], "profit": str(log["profit"])} if log.get("gas") else {}), "why": f"{b[:10]} 大口 利益 {p_usd:.4f} ドル（ガス代の前）",
                                          "data": "0x" + las_data(SPLITTERS[m], 0, m_debt, m, b, amt, route, max(1, int(profit * BIG_KEEP))).hex()})
    state.setdefault("intent_sent", {})[b] = [intent_key(m_debt, m, amt, 0, route), int(t0)]
    res["opportunities"] = res.get("opportunities", 0) + 1
    return True


def big_first(state, res, t0):
    hit = big_find(state, t0)
    state["ready"] = {b: e for b, e in state.get("ready", {}).items() if t0 - e["t"] < READY_TTL}
    return bool(hit) and big_take(state, res, t0, hit)


# 12-26 オーナー指示「ブロックに入るまでを0.4にして」：新しいブロックの知らせ（中継の qd_newHead）が届いたら、次の間隔を待たずに読む。
# 知らせが来ない・切れているときは、今までどおり WATCH_GAP ごとに読む
HEAD = {"n": 0, "got": 0, "off": 0.0, "at": -9.0}
HEAD_WAIT = 0.3          # 知らせが届いている間は、次のブロックまで読まない（Base は 0.2 秒ごと）。前は 0.1 秒で時間切れになり、同じブロックを 2 回読んでいた


def wait_head(sec):
    """次のブロックの知らせが来るまで待つ（長くて sec 秒）。読んでいる間に来ていれば、すぐ戻る。聞けなければ 5 秒は聞かずに、ただ待つ。"""
    now = time.monotonic()
    end, ask = now + sec, HEAD_WAIT if now - HEAD["at"] < 1 else sec
    if ask <= 0:
        return
    if now >= HEAD["off"]:
        try:
            r = HEAD_SESSION.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": "qd_newHead", "params": [HEAD["n"], int(ask * 1000)]},
                                  headers={"X-QD-Caller": NAME}, timeout=ask + 0.2)
            n = int(r.json()["result"]["n"])
            if n != HEAD["n"]:
                HEAD["n"], HEAD["got"], HEAD["at"] = n, HEAD["got"] + 1, time.monotonic()
                return
        except Exception:  # noqa: BLE001
            HEAD["off"] = time.monotonic() + 5
    time.sleep(max(0.0, end - time.monotonic()))


def watch(snap, box, until):
    """重い処理と並んで、WATCH_GAP 秒ごとに現金を見続ける。通る形を見つけたら返す（それまで返らない）。box["on"] が False か until で終わる。"""
    while box["on"] and time.time() < until:
        t = time.time()
        try:
            hit = big_find(snap, t)
            box["n"] += 1
            box["ms"].append(round((time.time() - t) * 1000))
            box["gap"].append(round((t - box["last"]) * 1000) if box["last"] else 0)
            lat("hit" if hit else "read", (time.time() - t) * 1000)
            if box["last"]:
                lat("gap", (t - box["last"]) * 1000)
            box["last"] = t
            if hit:
                box["logs"].append(hit[0])
                if hit[1]:
                    return hit
        except Exception as e:  # noqa: BLE001
            box["err"] = (type(e).__name__ + ": " + str(e))[:160]
        wait_head(WATCH_GAP - (time.time() - t))
    return None


def big_step(state, res, t0):
    """big_first の失敗で、ふつうの回を止めない。"""
    try:
        return bool(state.get("markets")) and big_first(state, res, t0)
    except Exception as e:  # noqa: BLE001
        res["big_error"] = (type(e).__name__ + ": " + str(e))[:160]
        return False


def usd(amount, price):
    """Compound 型のオラクル価格（1e36 / 10^小数桁 の目盛り）でドルにする。"""
    return amount * price / 1e36


def net_usd(profit, debt_price, gas, gas_price_wei, eth_usd):
    """(利益のドル, ガス代のドル, 純益)。"""
    p = usd(profit, debt_price)
    cost = gas * gas_price_wei / 1e18 * eth_usd + L1_FEE_USD
    return p, cost, p - cost


def pick_pair(positions, close_factor, incentive, exclude=(), only=None):
    """借り手の建玉から（借入の市場, 担保の市場, 返済の上限）を選ぶ。
    positions：[{"m": mToken, "bal": mToken 残高, "borrow": 借入, "rate": exchangeRate, "price": オラクル価格}]
    借入はドルで最大の市場、担保はドルで最大の市場。返済は closeFactor まで、かつ取れる担保（ボーナス込み）が担保の 98% を超えない額。"""
    debts = [p for p in positions if p["borrow"] > 0 and p["price"] > 0]
    colls = [p for p in positions if p["bal"] > 0 and p["price"] > 0 and p["m"] not in exclude
             and (only is None or p["m"] in only)]   # 12-18：引き出せない担保の市場は外す
    if not debts or not colls:
        return None
    d = max(debts, key=lambda p: usd(p["borrow"], p["price"]))
    # 12-18 07:20：取れる担保は「借り手の担保」と「その市場に残っている現金」の小さい方まで。
    # 現金を超えると担保の引き出しで取り消される（RedeemFailed:14＝現金不足。Base の 4 市場で 960 回）。
    # 持ち続ける形にはしない（売れない・評価が違って損をする、を避ける）。
    def takeable(p):
        v = usd(p["bal"] * p["rate"] // 10 ** 18, p["price"])
        if "cash" not in p:
            return v
        k = incentive / (incentive - 10 ** 18) if p["m"] == d["m"] and incentive > 10 ** 18 else 1      # 同じ市場なら、返済したお金も現金になる
        return min(v, usd(p["cash"], p["price"]) * k)
    c = max(colls, key=lambda p: (takeable(p), usd(p["bal"] * p["rate"] // 10 ** 18, p["price"])))      # 現金が全部 0 なら大きい担保の市場を待つ
    coll_usd = takeable(c)
    # 12-18 16:30 profit-fix：返済が「担保の市場の現金」で抑えられたかを返す（塵の理由が借り手の小ささか、現金不足かを分ける）
    full_usd = usd(c["bal"] * c["rate"] // 10 ** 18, c["price"])
    cash_capped = "cash" in c and coll_usd < full_usd
    repay = d["borrow"] * close_factor // 10 ** 18
    cap_usd = coll_usd * 0.98 * 1e18 / max(incentive, 10 ** 18)
    if usd(repay, d["price"]) > cap_usd:
        repay = int(cap_usd * 1e36 / d["price"])
    repay = repay * 999 // 1000
    return {"m_debt": d["m"], "m_coll": c["m"], "repay": repay, "repay_usd": round(usd(repay, d["price"]), 6),
            "coll_usd": round(coll_usd, 6), "debt_price": d["price"],
            "cash_capped": cash_capped, "cash": c.get("cash", 0), "coll_price": c["price"],
            "cash_now": c.get("cash_now", c.get("cash", 0))}


# ---------- プール探し（liq_morpho_base から写した） ----------

def pool_queries(a, b):
    out = []
    ab = encode(["address", "address"], [a, b])
    for f in UNI_V3_FEES:
        out.append((UNI_V3_FACTORY, S_V3POOL + ab + encode(["uint24"], [f]), 0))
    for fac in CL_FACTORIES:
        for t in CL_TICKS:
            out.append((fac, S_CLPOOL + ab + encode(["int24"], [t]), 0))
    for st in (False, True):
        out.append((AERO_V2_FACTORY, S_AEROPOOL + ab + encode(["bool"], [st]), 1))
    for fac in AERO_NEW_FACTORIES:
        out.append((fac, S_NEWPOOL + ab, 2))
    out.append((UNI_V2_FACTORY, S_PAIR + ab, 3))
    return out


def direct_pools(a, b):
    qs = pool_queries(a, b)
    res = multicall([(f, d) for f, d, _ in qs])
    seen, out = set(), []
    for (_, _, kind), (ok, ret) in zip(qs, res):
        if not ok or len(ret) < 32:
            continue
        p = word_addr(ret[:32])
        if p == ZERO or p in seen:
            continue
        seen.add(p)
        out.append((p, kind))
    return out


S_BALANCE = sel("balanceOf(address)")
DIRECT_KEEP = 5   # 直のプールは深い順にここまで。残りの枠は 2 段の道に使う


def deep_first(pools, token):
    """プールを「受け取る通貨の残高」の多い順に並べる（読めなければ元の順のまま）。
    12-24 10:50（fb_liq_mendi_linea の同じ直しの写し）：前は工場の順（Uniswap v3 の手数料の小さい順 → Slipstream → Aerodrome）で
    先頭を取っていたので、深いプールが外れていた（cbETH → USDC：いちばん深い道 5,948 → 946,980 ドル。wstETH → USDC：20,867 → 258,859。
    cbXRP → USDC：1,732 → 100,759。notes/fb/2026-12-24-1050-moonwell-base-deep-routes.md）。"""
    if len(pools) < 2:
        return pools
    try:
        res = multicall([(token, S_BALANCE + encode(["address"], [p])) for p, _ in pools])
        bal = [int.from_bytes(bytes(ret)[:32], "big") if ok and len(ret) >= 32 else 0 for ok, ret in res]
    except Exception:
        return pools
    if len(bal) != len(pools):
        return pools
    order = sorted(range(len(pools)), key=lambda i: -bal[i])
    return [pools[i] for i in order]


def find_routes(coll, debt):
    """担保の資産 → 借入の資産のルート候補。直のプール（深い順）、そのあと WETH・USDC 経由の 2 段（深い順）。
    2 段の道は、経由する通貨ごとにいちばん深い組から 1 本ずつ順に入れる（1 つの経由だけで枠を使い切らない）。"""
    if coll.lower() == debt.lower():
        return [[]]
    direct = [[[p, k, debt]] for p, k in deep_first(direct_pools(coll, debt), debt)]
    routes = direct[:DIRECT_KEEP]
    per_mid = []
    for mid in (WETH, USDC):
        if mid.lower() in (coll.lower(), debt.lower()):
            continue
        first = deep_first(direct_pools(coll, mid), mid)
        second = deep_first(direct_pools(mid, debt), debt) if first else []
        combos = [(i + j, i, j) for i in range(len(first[:3])) for j in range(len(second[:2]))]
        per_mid.append([[[first[i][0], first[i][1], mid], [second[j][0], second[j][1], debt]] for _, i, j in sorted(combos)])
    n = 0
    while any(n < len(c) for c in per_mid):
        for c in per_mid:
            if n < len(c):
                routes.append(c[n])
        n += 1
    routes += direct[DIRECT_KEEP:]   # 2 段の道が少なくて枠が余れば、残りの直のプールも入れる（前と同じ本数を保つ）
    return routes[:MAX_ROUTES]


def routes_for(state, coll, debt, now):
    key = coll.lower() + "|" + debt.lower()
    c = state.setdefault("routes", {}).get(key)
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    r = find_routes(coll, debt)
    state["routes"][key] = {"t": now, "r": r}
    return r


# ---------- 市場・借り手 ----------

def load_markets(state, now):
    """Comptroller から市場を読む。comptroller() が一致し underlying() を持つ mToken だけ使う。"""
    if state.get("markets") and now - state.get("markets_t", 0) < MARKETS_TTL:
        return
    raw = call(COMPTROLLER, S_ALL)
    try:
        ms = [m.lower() for m in decode(["address[]"], raw)[0]]
    except Exception:  # noqa: BLE001
        raise ValueError("market_config_bad") from None
    res = multicall([(m, S_COMPTROLLER) for m in ms] + [(m, S_UNDERLYING) for m in ms]
                    + [(COMPTROLLER, S_CF), (COMPTROLLER, S_INC), (COMPTROLLER, S_ORACLE)])
    n = len(ms)
    markets, skipped = {}, 0
    for i, m in enumerate(ms):
        okc, rc = res[i]
        oku, ru = res[n + i]
        if not (okc and len(rc) >= 32 and word_addr(rc[:32]) == COMPTROLLER.lower() and oku and len(ru) >= 32):
            skipped += 1
            continue
        markets[m] = word_addr(ru[:32])
    tail = res[2 * n:]
    if not markets or not all(ok and len(r) >= 32 for ok, r in tail):
        raise ValueError("market_config_bad")
    state["markets"] = markets
    state["markets_skipped"] = skipped
    state["cf"] = int.from_bytes(tail[0][1][:32], "big")
    state["inc"] = int.from_bytes(tail[1][1][:32], "big")
    state["oracle"] = word_addr(tail[2][1][:32])
    state["markets_t"] = now


ADDR_PER_CALL = 10   # 12-16 06:59 サーバーの初回：公開ノード（allnodes）が「A maximum of 10 addresses is allowed」で断った（市場は 21）


def get_logs(markets, frm, to):
    """市場のアドレスを 10 個ずつに分けて読み、つなぐ（ブロック順）。"""
    ms, out = sorted(markets), []
    for i in range(0, len(ms), ADDR_PER_CALL):
        out += rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": ms[i:i + ADDR_PER_CALL],
                                    "topics": [[T_BORROW, T_LIQ]]}], 30) or []
    out.sort(key=lambda lg: (int(lg["blockNumber"], 16), int(lg.get("logIndex", "0x0"), 16)))
    return out


def parse_logs(logs):
    """→ (借り手 {addr: block}, 清算 [{block, tx, liquidator, borrower, m_debt, m_coll, repay}])"""
    borrowers, liqs = {}, []
    for lg in logs:
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        blk = int(lg["blockNumber"], 16)
        t0 = (lg.get("topics") or [""])[0]
        if t0 == T_BORROW and len(d) >= 32:
            b = word_addr(d[:32])
            borrowers[b] = max(borrowers.get(b, 0), blk)
        elif t0 == T_LIQ and len(d) >= 160:
            b = word_addr(d[32:64])
            borrowers[b] = max(borrowers.get(b, 0), blk)
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "liquidator": word_addr(d[:32]), "borrower": b,
                         "m_debt": (lg.get("address") or "").lower(), "m_coll": word_addr(d[96:128]),
                         "repay": int.from_bytes(d[64:96], "big")})
    return borrowers, liqs


def seed_id():
    """名簿の中身の印。12-30：文字数で見分けると、同じ長さのまま中身だけ直した時に、動いている状態へ入らない。"""
    return kec(SEED_HEX.encode()).hex()[:16]


def scan(state, head, res):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす）。→ 新しい側の清算の一覧"""
    markets = list(state["markets"])
    known = state.setdefault("borrowers", {})
    if "fwd" not in state:
        state["fwd"] = max(0, head - FWD_START)
        state["back"] = state["fwd"]
        state["back_floor"] = max(0, head - BACK_MAX)
    if any(b not in known for b in SEED_BORROWERS):      # 12-22：動いている単位の一覧にも足す（前は最初の 1 回だけ）
        for b in SEED_BORROWERS:
            known.setdefault(b, 0)
        state["short_t"] = 0          # 足した回にすぐ清算できるかを読む
    if state.get("seed_n") != seed_id():
        for x in SEED_HEX.split():
            known.setdefault("0x" + x, 0)
        state["seed_n"], state["short_t"] = seed_id(), 0
    fresh = []

    def chunk():
        return max(LOG_MIN_CHUNK, min(LOG_CHUNK, state.get("log_chunk", LOG_CHUNK)))

    def refused(e, where):
        """幅が大きすぎる・invalid_params（Base の提供元が幅で断るときの返事）なら幅を半分にして、次の回に読み直す。"""
        k = rpc_kind(e)
        if k == "rpc_range" or "invalid_params" in str(e).lower():
            k = "rpc_range"
            state["log_refused"] = [chunk(), int(time.time())]      # 断られた幅（1 時間はこの幅に戻さない）
            state["log_chunk"] = max(LOG_MIN_CHUNK, chunk() // 2)
        state["log_ok"] = 0
        fail(res, k, where + ":" + str(e)[:120])

    def read_ok():
        state["log_ok"] = state.get("log_ok", 0) + 1
        if state["log_ok"] >= LOG_GROW_AFTER and chunk() < LOG_CHUNK:
            bad, at = state.get("log_refused") or [LOG_CHUNK + 1, 0]
            if chunk() * 2 < bad or time.time() - at > LOG_RETRY_SEC:
                state["log_chunk"] = min(LOG_CHUNK, chunk() * 2)
            state["log_ok"] = 0

    tip = max(0, head - LOG_LAG)
    t_scan = time.time()
    for _ in range(FWD_CHUNKS):
        frm = state["fwd"]
        to = min(frm + chunk() - 1, tip)
        if frm > to:
            break
        try:
            b, liqs = parse_logs(get_logs(markets, frm, to))
        except Exception as e:  # noqa: BLE001
            refused(e, "logs_fwd")
            break
        read_ok()
        known.update({k: max(v, known.get(k, 0)) for k, v in b.items()})
        fresh += liqs
        state["fwd"] = to + 1
    for _ in range(BACK_CHUNKS):
        if time.time() - t_scan > SCAN_BUDGET_SEC:
            res["back_cut"] = 1      # 12-19 18:30：1 回 110.8 秒の回があった（借り手 2 人）。さかのぼりで回を長引かせない
            break
        to = state["back"] - 1
        frm = max(state["back_floor"], to - chunk() + 1)
        if to < frm:
            break
        try:
            b, _liqs = parse_logs(get_logs(markets, frm, to))
        except Exception as e:  # noqa: BLE001
            refused(e, "logs_back")
            break
        read_ok()
        for k, v in b.items():
            known.setdefault(k, v)
        state["back"] = frm
    if len(known) > MAX_BORROWERS:
        keep = sorted(known.items(), key=lambda kv: -kv[1])[:MAX_BORROWERS]
        state["borrowers"] = dict(keep)
    return fresh


def shortfalls(state):
    """getAccountLiquidity で shortfall > 0 の借り手 [(addr, shortfall)]（大きい順）。"""
    bs = list(state.get("borrowers", {}))
    out = []
    res = multicall([(COMPTROLLER, S_LIQUIDITY + addr_word(b)) for b in bs])
    for b, (ok, ret) in zip(bs, res):
        if ok and len(ret) >= 96:
            err, _liq, sf = decode(["uint256", "uint256", "uint256"], ret[:96])
            if err == 0 and sf > 0:
                out.append((b, sf))
    return sorted(out, key=lambda x: -x[1])


def positions_of(state, borrower):
    ret = call(COMPTROLLER, S_ASSETS + addr_word(borrower))
    ms = [m.lower() for m in decode(["address[]"], ret)[0] if m.lower() in state["markets"]]
    res = multicall([(m, S_SNAP + addr_word(borrower)) for m in ms]
                    + [(state["oracle"], S_PRICE + addr_word(m)) for m in ms]
                    + [(m, S_CASH) for m in ms])
    out = []
    for i, m in enumerate(ms):
        oks, rs = res[i]
        okp, rp = res[len(ms) + i]
        if not (oks and len(rs) >= 128 and okp and len(rp) >= 32):
            continue
        err, bal, borrow, rate = decode(["uint256", "uint256", "uint256", "uint256"], rs[:128])
        if err != 0:
            continue
        okc, rc = res[2 * len(ms) + i]
        p = {"m": m, "bal": bal, "borrow": borrow, "rate": rate, "price": int.from_bytes(rp[:32], "big")}
        if okc and len(rc) >= 32:
            p["cash"] = int.from_bytes(rc[:32], "big")
        if m in state.get("split_cash", {}):
            # 分配口のある市場：取れる上限は「split() のあとの現金」。今の現金は cash_now に残す
            p["cash_now"] = p.get("cash", state["split_cash"][m][0])
            p["cash"] = max(p["cash_now"], state["split_cash"][m][1])
        out.append(p)
    return out


def shortfalls_cached(state, now):
    """shortfall の借り手は SHORT_TTL ごとに読み直す（借り手全員を毎回読まない）。"""
    if now - state.get("short_t", 0) >= SHORT_TTL or "short" not in state:
        state["short"] = [[b, sf] for b, sf in shortfalls(state)]
        state["short_t"] = now
    return [(b, sf) for b, sf in state["short"]]


def eth_price(state):
    """ETH のドル価格（WETH を裏付けにする市場のオラクル価格）。取れなければ 0。"""
    for m, u in state["markets"].items():
        if u == WETH.lower():
            p = int.from_bytes(call(state["oracle"], S_PRICE + addr_word(m))[:32], "big") / 1e18
            return p if 100 < p < 100000 else 0.0
    return 0.0


def simulate(state, borrower, pair, now, deadline, reverts):
    """本番と同じ取引を eth_call。→ 最良の {src, route, repay, profit}（全部リバートなら None）"""
    coll_u, debt_u = state["markets"][pair["m_coll"]], state["markets"][pair["m_debt"]]
    routes = routes_for(state, coll_u, debt_u, now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    best = None
    override = dry_override()

    def sim(x):
        src, route, repay = x
        data = liq_data(src, pair["m_debt"], pair["m_coll"], borrower, repay, route)
        try:
            return split_then(pair["m_coll"], data, override)
        except Exception as e:  # noqa: BLE001
            reverts.append(classify_revert(e))
            return None

    # 12-26：同じ額の道を全部同時に試し、通ったら、いちばん良い道だけ小さい額も同時に比べる（1 本ずつ最大 32 回・約 2 秒 → 2 往復・11 回）。
    # 実例 0xa635be1f：見つけたのは相手の 2.2 秒前、1 本ずつの試算に 2.1 秒かかり、終わる前に取られた
    for src in (0, 1):
        for i, (num, den) in enumerate(SIZES):
            if time.time() > deadline:
                return best
            tries = [(src, r, pair["repay"] * num // den) for r in routes if pair["repay"] * num // den > 0]
            if not tries:
                continue
            for _ in range(2):
                for (_s, route, repay), profit in zip(tries, quick_best(sim, tries, lambda p, x: True, SMALL_GRACE)):
                    if profit is not None and (best is None or profit > best["profit"]):
                        data = liq_data(src, pair["m_debt"], pair["m_coll"], borrower, repay, route)
                        best = {"src": src, "route": route, "repay": repay, "profit": profit, "data": split_data(pair["m_coll"], data)}
                tries = [(src, best["route"], pair["repay"] * n // d) for n, d in SIZES[i + 1:] if pair["repay"] * n // d > 0] if best else []
                if not tries or time.time() > deadline:
                    break
            if best is not None:
                return best
    return best


def gas_of(data):
    tx = {"from": DRY_OWNER, "to": MULTICALL3, "data": "0x" + data.hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


def thin_entry(cash, p_usd, cost_usd, gas_price):
    """送る下限に届かなかった組の覚え：[下限に届く見込みの現金, その時のガスの値段]。利益は取れる現金にほぼ比例する（返済額が現金で決まるため）。"""
    need = INTENT_MARGIN * max(0.0, cost_usd - L1_FEE_USD)
    return [int(cash * need / p_usd * THIN_SLACK) if p_usd > 0 else int(cash * 2), int(gas_price), INTENT_MARGIN, int(time.time())]


def thin_need(entry, gas_price):
    """いまのガスの値段で、送る下限に届く見込みの現金。12-25：前は「その時の現金の 1.2 倍」を 1 つの数で覚えたまま消さず、
    ガスが高い時に覚えた線が、安くなった後も残っていた（取り逃し 10 件の理由 margin_wait）。前の形は捨てる。
    12-26：線は THIN_TTL 秒で捨てて測り直す。前は消えず、下限を 1.8 → 1.2 倍に下げても前の線のまま待ち、急落のときに覚えた高い線も残った
    （取り逃し 0x164d45fe…：取れる利益はガス代の 2.5 倍あったのに 1 時間以上出さなかった。原因の見込み）"""
    if not isinstance(entry, (list, tuple)) or len(entry) != 4 or entry[1] <= 0 or entry[2] != INTENT_MARGIN or time.time() - entry[3] > THIN_TTL:
        return 0
    return int(entry[0] * gas_price / entry[1])


def release_cash_wait(state, skip, res, gas_price=0):
    """現金不足で塵になった借り手は、split() のあとの現金で MIN_REPAY_USD の返済ができるようになったら、飛ばすのをやめる。
    12-23 監査 c：前は「今の現金（split() の前）が、覚えた現金（split() の後）より 0.5 ドル増えたら」で比べていて、ほぼ成り立たず 30 分の時間切れまで待っていた。"""
    cw = {b: v for b, v in state.get("cash_wait", {}).items() if b in skip}
    state["cash_wait"] = cw
    n, sc = 0, state.get("split_cash", {})
    for b, (m, floor, price, *gas0) in list(cw.items()):      # floor：分配後の現金がこれを超えるまでは待つ（最小単位）
        if gas0 and gas_price > 0:                     # 送る下限で待っている分は、いまのガスの値段で線を引き直す
            floor = thin_need([floor, *gas0], gas_price)
        cash = sc.get(m, [0, 0])[1]
        if cash > floor and usd(cash, price) * 0.98 * 0.998 * 1e18 / max(state["inc"], 10 ** 18) >= MIN_REPAY_USD:
            skip.pop(b, None)
            cw.pop(b, None)
            n += 1
    if cw or n:
        res["cash_released"], res["cash_waiting"] = n, len(cw)


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]

# ---------- 先に取られた清算の理由の記録（12-22。記録だけ：読む回数・試算・依頼の判断には使わない） ----------
SEEN_MAX = 600            # 判定を覚えておく借り手の数（不足のある借り手だけ。状態の大きさの上限）
LOST_KEYS_MAX = 40        # 理由の種類の上限（あふれた分は other）


def record_only(fn):
    """記録の失敗で回（試算・依頼）を止めない。"""
    def inner(state, *a):
        try:
            fn(state, *a)
        except Exception as e:  # noqa: BLE001
            state["note_error"] = (type(e).__name__ + ": " + str(e))[:120]
    return inner


@record_only
def note_verdict(state, borrower, reason, head, pair=None):
    """この借り手を今の回でどう判定したかを覚える：[理由, ブロック, こちらの返済の額（ドル）]。"""
    state.setdefault("seen", {})[borrower] = [str(reason)[:60], head, pair.get("repay_usd") if pair else None]


@record_only
def note_look(state, short_set, todo, head, looked, waiting):
    """不足を読み直した回のブロックを覚え、不足の無くなった借り手の判定を消す。順番が回らなかった借り手は waiting とする。"""
    if looked:
        state["look_block"] = head
    seen = {b: v for b, v in state.get("seen", {}).items() if b in short_set}
    skip, now = state.get("skip", {}), {b for b, _ in todo}
    for b in short_set:
        if b not in seen and b not in skip and b not in now:
            seen[b] = [waiting, head, None]
    if len(seen) > SEEN_MAX:
        seen = dict(sorted(seen.items(), key=lambda kv: -kv[1][1])[:SEEN_MAX])
    state["seen"] = seen


def lost_reason(state, lq):
    """他人が清算する前に、こちらが最後にどう判定していたか → (理由, 判定したブロック, こちらの返済の額)。"""
    v, look = state.get("seen", {}).get(lq["borrower"]), state.get("look_block")
    if v and v[1] < lq["block"]:
        return tuple(v)
    if not v and lq["borrower"] in state.get("skip", {}):
        return "skip_unrecorded", None, None      # 記録を始める前から飛ばしていた
    if look is None:
        return "not_recorded_yet", None, None
    if v or look >= lq["block"]:
        return "log_late", None, None             # 清算のログを読むのが遅れ、清算の後の姿しか残っていない
    return "no_shortfall", look, None


@record_only
def note_lost(state, lq, known):
    """理由ごとの数（lost_reasons）と直近 10 件（lost_examples）。知らなかった借り手（race の unknown）は数だけ。"""
    reason, judged, ours = lost_reason(state, lq) if known else ("unknown_borrower", None, None)
    n = state.setdefault("lost_reasons", {})
    if reason not in n and len(n) >= LOST_KEYS_MAX:
        reason = "other"
    n[reason] = n.get(reason, 0) + 1
    if known:
        state["lost_examples"] = (state.get("lost_examples", []) + [{
            "tx": lq["tx"], "block": lq["block"], "borrower": lq["borrower"], "liquidator": lq["liquidator"], "m_debt": lq["m_debt"],
            "m_coll": lq["m_coll"], "repay": lq["repay"], "reason": reason, "judged_block": judged, "our_repay_usd": ours,
            "look_block": state.get("look_block"), "skipping": lq["borrower"] in state.get("skip", {})}])[-10:]


def judge_races(state, fresh, known_before, res):
    """他人の清算と見比べる：先にガス後プラスの試算ができていた → won_race、借り手は知っていたが試算できていなかった → lost_race。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep = eps.get(lq["borrower"])
        if ep and lq["block"] > ep["block"]:
            race["won_race"] += 1
            state.setdefault("won", []).append({"borrower": lq["borrower"], "our_block": ep["block"], "their_block": lq["block"],
                                               "their_tx": lq["tx"], "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"],
                                               "last": (state.get("seen", {}).get(lq["borrower"]) or [None])[0]})      # 取られる前の最後の判定（出さなかった理由）
            state["won"] = state["won"][-10:]
            eps.pop(lq["borrower"], None)
        elif lq["borrower"] in known_before:
            race["lost_race"] += 1
            fail(res, "race_lost")
            note_lost(state, lq, True)
        else:
            race["unknown"] += 1
            note_lost(state, lq, False)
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
    PIN["block"] = hex(head)
    try:
        load_markets(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "Comptroller の市場が読めない・一致しない")
        res["errors"] += 1
        return
    if fast_intents(state, res, t0):
        return              # 依頼を出した回は読みに行かない（回を数秒で終えて、依頼が新しいうちに送る係に見せる）
    if big_step(state, res, t0):
        return
    known_before = set(state.get("borrowers", {}))
    fresh = scan(state, head, res)
    race = judge_races(state, fresh, known_before, res)
    short = shortfalls_cached(state, t0)
    mark_away(state, short)
    if big_step(state, res, t0):      # ログ読みの間に現金が入っていないか、もう 1 度だけ見る
        return
    eps = state.setdefault("episodes", {})
    short_set = {b for b, _ in short}
    for b in [b for b in eps if b not in short_set]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    eth_usd = eth_price(state) if short else 0.0
    gas_price = int(rpc("eth_gasPrice", []), 16) if short else 0
    cands, revert_detail, positive_now = [], {}, 0
    # 不良債権や塵の借り手が毎回の枠を埋めないよう、だめだった借り手はしばらく飛ばす
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in short_set}
    state["skip"] = skip
    split_ms = split_cash(state, res)   # split() で現金が増える市場（借り手がいない回も測る：手数料のたまる速さを成績に残す）
    release_cash_wait(state, skip, res, gas_price)
    res["left_to_base"] = 0
    todo = [(b, sf) for b, sf in short if b not in skip][:MAX_CANDIDATES] if split_ms else []
    # 12-19 23:00：試算の持ち時間は読み終わってから数える（読みが長い回に、試算の前で時間切れにしない。持ち時間を 150 → 50 に縮めた分の守り）
    res["read_sec"] = round(time.time() - t0, 2)
    deadline = max(deadline, time.time() + CAND_BUDGET_SEC)
    note_look(state, short_set, todo, head, state.get("short_t") == t0, "waiting" if split_ms else "no_split_cash")
    for borrower, sf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            for b, _ in todo[todo.index((borrower, sf)):]:
                note_verdict(state, b, "waiting", head)
            break
        blocked = {m for m, u in state.setdefault("redeem_block", {}).items() if u > t0}
        try:
            positions = positions_of(state, borrower)
            note_ready(state, borrower, positions, t0)
            pair = pick_pair(positions, state["cf"], state["inc"], exclude=blocked, only=split_ms)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            note_verdict(state, borrower, "positions:" + rpc_kind(e), head)
            continue
        if pair is None or (pair["repay"] <= 0 and not pair.get("cash_capped")):
            fail(res, "dust_skipped")        # 分配口のある市場の担保が無い（この単位の対象でない）
            # 担保の市場の顔ぶれは変わりにくい：分配口の市場に担保が 1 つも無い借り手は 6 時間、あるが今は取れない借り手は 30 分
            has = any(p["m"] in SPLITTERS and p["bal"] > 0 for p in positions)
            note_verdict(state, borrower, "split_coll_not_takeable" if has else "no_split_coll", head)
            # 12-26：この回だけ外れている市場（分配後の現金が読めない・取られた直後）の担保があるなら 1 分で見直す。前は 30 分見なかった
            out = [m for m in {p["m"] for p in positions if p["bal"] > 0} & set(SPLITTERS) if m in blocked or m not in split_ms]
            skip[borrower] = t0 + (SKIP_AWAY_SEC if out else SKIP_DUST_SEC if has else SKIP_OTHER_SEC)
            continue
        if usd(pair["cash_now"], pair["coll_price"]) * 0.98 * 1e18 / max(state["inc"], 10 ** 18) >= max(MIN_REPAY_USD, pair["repay_usd"]):
            res["left_to_base"] += 1         # 今の現金だけで足りる → fb_liq_moonwell_base の持ち場
            note_verdict(state, borrower, "left_to_base", head, pair)
            skip[borrower] = t0 + SKIP_FAIL_SEC
            continue
        if pair["repay_usd"] < MIN_REPAY_USD:
            fail(res, "dust_skipped")
            note_verdict(state, borrower, "cash_short" if pair.get("cash_capped") else "dust", head, pair)
            skip[borrower] = t0 + SKIP_DUST_SEC
            if pair.get("cash_capped"):
                # 借り手は小さくない。担保の市場の現金が戻ったら（release_cash_wait）すぐ見直す
                state.setdefault("cash_wait", {})[borrower] = [pair["m_coll"], pair["cash"], pair["coll_price"]]
            continue
        thin = state.setdefault("thin", {}).get(pair["m_coll"] + pair["m_debt"], 0)
        if pair.get("cash_capped") and pair["cash"] < thin_need(thin, gas_price):
            # 同じ組（担保・借入の市場）を別の借り手で試し、今の現金では送る下限に届かないと分かっている。取れる額は現金で決まるので同じ答えになる
            fail(res, "dust_skipped")
            note_verdict(state, borrower, "margin_wait", head, pair)
            skip[borrower] = t0 + SKIP_DUST_SEC
            state.setdefault("cash_wait", {})[borrower] = [pair["m_coll"], thin[0], pair["coll_price"], *thin[1:]]
            continue
        if eth_usd <= 0:
            fail(res, "price_unreliable", "ETH の価格が取れない")
            note_verdict(state, borrower, "eth_price", head, pair)
            continue
        res["opportunities"] += 1
        reverts, swap, sim_t = [], None, time.time()
        try:
            best = simulate(state, borrower, pair, t0, deadline, reverts)
            if best is None and any(n.startswith("RedeemFailed") for _, n in reverts):
                # 担保の引き出しで取り消された → その担保の市場を 30 分外し、同じ借り手の別の担保で 1 回だけ試す
                state["redeem_block"][pair["m_coll"]] = t0 + REDEEM_BLOCK_SEC
                alt = pick_pair(positions, state["cf"], state["inc"], exclude=blocked | {pair["m_coll"]}, only=split_ms)
                if alt and alt["repay_usd"] >= MIN_REPAY_USD:
                    swap = (pair["m_coll"], len(reverts))
                    pair = alt
                    best = simulate(state, borrower, pair, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            note_verdict(state, borrower, "simulate:" + rpc_kind(e), head, pair)
            continue
        for i, (_k, name) in enumerate(reverts):
            revert_detail[name] = revert_detail.get(name, 0) + 1
            # 12-18 05:00：担保の市場ごとの失敗の累計（どの市場で・なぜ取り消されるかを数字で見る）
            rk = (swap[0] if swap and i < swap[1] else pair["m_coll"])[:10] + ":" + name      # 12-27：別の担保に切り替える前の失敗は、前の担保の市場に数える
            rt = state.setdefault("revert_totals", {})
            rt[rk] = rt.get(rk, 0) + 1
        c = {"borrower": borrower, "shortfall_usd": round(sf / 1e18, 4), "m_debt": pair["m_debt"], "m_coll": pair["m_coll"],
             "repay_usd": pair["repay_usd"], "block": head}
        if best is None:
            kinds = [k for k, _ in reverts] or ["sim_revert_protocol"]
            top = max(set(kinds), key=kinds.count)
            fail(res, top)
            c["result"] = top
            names = [n for _, n in reverts] or ["no_time"]
            note_verdict(state, borrower, "sim_fail:" + max(sorted(set(names)), key=names.count), head, pair)
            cands.append(c)
            # 12-26：1 本も答えが出ていない（中継の失敗・時間切れ）なら休ませない。前は「取れない」と同じ 30 分の休みにしていた
            if any(not k.startswith("rpc_") for k, _ in reverts):
                skip[borrower] = t0 + SKIP_FAIL_SEC
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd, cost, net = net_usd(best["profit"], pair["debt_price"], gas, gas_price, eth_usd)
        c.update({"result": "sim_ok", "src": best["src"], "hops": len(best["route"]), "profit_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            note_verdict(state, borrower, "sim_negative", head, pair)
            skip[borrower] = t0 + SKIP_NEG_SEC
            if pair.get("cash_capped"):
                # 12-27：取れる額は現金で決まる。下限に届く見込みの現金になったら、休みの途中でも見直す（前は「下限に少し足りない」人だけがこの待ちに入り、
                # ガス後マイナスの人は、分配口に手数料がたまっても 30 分見なかった。先に取られた 72 件のうち 5 件）
                thin = state["thin"][pair["m_coll"] + pair["m_debt"]] = thin_entry(pair["cash"], p_usd, cost, gas_price)
                state.setdefault("cash_wait", {})[borrower] = [pair["m_coll"], thin[0], pair["coll_price"], *thin[1:]]
            continue
        positive_now += 1
        # プラスを見つけるまでの秒数（12-25 17:55）：回の始めから試算の前まで・試算だけ・ガスの見積もりまで
        state["found_log"] = (state.get("found_log", []) + [{"block": head, "before_sec": round(sim_t - t0, 1), "sim_sec": round(time.time() - sim_t, 1),
                                                              "net_usd": round(net, 4)}])[-20:]
        # 契約に渡す下限（ガス代の 1.5 倍以上。試算の利益は超えない）
        c["min_profit"] = min_profit_floor(best["profit"], p_usd, cost)
        # 12-19 22:45 本番の依頼。送り先は送る係（live/ai_live.py）がデプロイした契約（live/Contract.sol）に決まる
        it, held = intent_for(state, borrower, pair, best, p_usd, cost, net, t0)
        if held != "debt_not_cash":
            # 12-19 22:55：本番の契約そのもので同じ取引を確かめる（小口で依頼を出さない回も、試算との一致を成績に残す）
            ok_l, out_l = live_dry(las_data(SPLITTERS[pair["m_coll"]], best["src"], pair["m_debt"], pair["m_coll"], borrower,
                                            best["repay"], best["route"], c["min_profit"]))
            name = "ok" if ok_l else str(out_l)
            ld = res.setdefault("live_dry", {})
            ld[name] = ld.get(name, 0) + 1
            c["live_dry"] = name
            if ok_l:
                c["live_profit_usd"] = round(usd(out_l, pair["debt_price"]), 6)
            elif it:
                it, held = None, "live_dry"     # 本番の契約で通らない依頼は出さない（次の回にもう一度確かめる）
                state.get("intent_sent", {}).pop(borrower, None)
                if name == "RedeemFailed:14":
                    split_ms = split_ms - {pair["m_coll"]}      # 現金はもう取られた。同じ現金を当てにした残りの借り手は、この回では試さない
        if it and state.get("pending"):      # 同じ人の、前の回から残した候補は要らない（この回で調べ直した）
            state["pending"] = [x for x in state["pending"] if x["borrower"] != borrower]
        if it and time.time() - t0 > FRESH_SEC:
            # 遅い回の依頼は送る係に届く前に古くなる → 次の回の頭で確かめ直して出す（fast_intents）
            pend = state.setdefault("pending", [])
            if len(pend) < PENDING_MAX:
                pend.append({"t": int(time.time()), "borrower": borrower, "m_debt": pair["m_debt"], "m_coll": pair["m_coll"],
                             "repay": best["repay"], "src": best["src"], "route": [list(h) for h in best["route"]],
                             "gas": gas, "debt_price": pair["debt_price"], "block": head})
            it, held = None, "next_run"
            state.get("intent_sent", {}).pop(borrower, None)
        if it:
            res.setdefault("intents", []).append(it)
            c["intent"] = 1
            deadline = 0     # 依頼は回が終わってから書き出される。残りの借り手は次の回に回して、ここで終える
        else:
            c["intent_held"] = held
            hk = res.setdefault("intent_held", {})
            hk[held] = hk.get(held, 0) + 1
        note_verdict(state, borrower, "sim_positive:" + ("intent" if it else "held_" + str(held)), head, pair)
        if held == "debt_not_cash":        # 借りる通貨が送る係の換金できるお金に無い。待っても変わらないので、毎回試算しない
            skip[borrower] = t0 + SKIP_OTHER_SEC
        if held == "margin" and pair.get("cash_capped"):
            thin = state["thin"][pair["m_coll"] + pair["m_debt"]] = thin_entry(pair["cash"], p_usd, cost, gas_price)
            skip[borrower] = t0 + SKIP_DUST_SEC
            state.setdefault("cash_wait", {})[borrower] = [pair["m_coll"], thin[0], pair["coll_price"], *thin[1:]]
        if borrower not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[borrower] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    res.update({
        "head": head, "markets": len(state["markets"]), "markets_skipped": state.get("markets_skipped", 0),
        "evidence_markets_match": [t for t in EVIDENCE_TARGETS if t in state["markets"]],
        "borrowers": len(state.get("borrowers", {})), "shortfall_accounts": len(short), "skipped_accounts": len(short) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "log_chunk": state.get("log_chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "lost_reasons": state.get("lost_reasons", {}), "lost_examples": state.get("lost_examples", []), "note_error": state.get("note_error"),
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": by.get(EARNER, 0) + by.get(EARNER_CONTRACT, 0),
        "sim_positive_now": positive_now, "found_log": state.get("found_log", []), "big_log": state.get("big_log", [])[-6:], "ready": len(state.get("ready", {})), "open_episodes": len(eps), "split_markets": sorted(m[:10] for m in split_ms),
        "candidates": cands[:5], "revert_detail": revert_detail,
        "revert_totals": dict(sorted(state.get("revert_totals", {}).items(), key=lambda x: -x[1])[:15]),
        "eth_usd": round(eth_usd, 2), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
    })


def _quiet(fn, *a):
    try:
        return fn(*a)
    except Exception:  # noqa: BLE001  計測の用意の失敗で、見張りを止めない
        return None


LATE = {"job": None}      # 先回しで先に返した回の、まだ終わっていない重い処理（結果は捨てる）


def step(state: dict) -> dict:
    """重い処理（写しの state で動く）と先回しの見張りを並べて動かす。見張りが見つけたら、重い処理を待たずに依頼を返す。"""
    t0 = time.time()
    snap = {k: state.get(k) for k in ("markets", "routes", "inc", "cf")}
    snap["ready"], snap["big_dead"] = dict(state.get("ready", {})), dict(state.get("big_dead", {}))
    box = {"on": True, "n": 0, "ms": [], "gap": [], "last": 0, "logs": [], "err": None}
    ex = ThreadPoolExecutor(4)
    eye = ex.submit(watch, snap, box, t0 + STEP_BUDGET_SEC + PIN_GRACE_SEC) if snap["markets"] and snap["ready"] and t0 - state.get("big_t", 0) >= BIG_AGAIN_SEC else None
    if eye:
        ex.submit(drill, lambda: drill_calls(snap))
        ex.submit(_quiet, plan_some, snap, t0)
    try:
        old = LATE["job"]
        if old is not None and not old.done():      # 前の回の残りが終わるまで、重い処理は始めない（PIN を取り合わない）。見張りは動いている
            wait([x for x in (old, eye) if x], timeout=PIN_GRACE_SEC, return_when=FIRST_COMPLETED if eye else ALL_COMPLETED)
        work, job = None, None
        if old is None or old.done():
            LATE["job"] = None
            work = json.loads(json.dumps(state))
            job = ex.submit(_step_pinned, work)
            wait([x for x in (job, eye) if x], return_when=FIRST_COMPLETED if eye else ALL_COMPLETED)
        res = job.result() if job is not None and job.done() else None
        if res is not None:
            state.clear()
            state.update(work)
        if eye and res is not None and not res.get("intents") and not eye.done():
            wait([eye], timeout=max(0.0, WATCH_SEC - (time.time() - t0)))
        hit = eye.result() if eye and eye.done() else None
        if res is None:
            res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
            if job is not None:
                PIN["until"], LATE["job"] = 0, job      # 重い処理は次の読み取りで止まる
        if hit:                     # 12-26：前は、小口の依頼が同じ回にあると大口を捨てていた。大口を先に、小口は後ろに（送る係は 1 本ずつ、直前に確かめて送る）
            small = res.pop("intents", None) or []
            big_take(state, res, t0, hit)
            res["intents"] = (res.get("intents") or []) + small
        elif box["logs"]:
            state["big_log"] = (state.get("big_log", []) + box["logs"][:5])[-20:]
        state["big_dead"] = {**state.get("big_dead", {}), **dict(snap["big_dead"])}
        res["watch"] = {"n": box["n"], "gap_p50": pctl(box["gap"][1:], 0.5), "gap_p95": pctl(box["gap"][1:], 0.95),
                        "ms_p50": pctl(box["ms"], 0.5), "ms_p95": pctl(box["ms"], 0.95), "err": box["err"], "heads": HEAD["got"]}
        res["lat_ms"] = lat_report()
        res["hedged"] = dict(HEDGED)
        res["practice"] = _quiet(practice_input, snap)
        res["plan"] = {"n": len(PLAN), "ok": sum(1 for x in list(PLAN.values()) if x["g"] > 0), "fast": PLAN_N["fast"]}
        res["big_log"] = state.get("big_log", [])[-6:]
        return res
    finally:
        box["on"] = False
        ex.shutdown(wait=False)


def _step_pinned(state: dict) -> dict:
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


# CForkLiquidator の実行後バイトコード（contracts/src/CForkLiquidator.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/test_fb_liq_moonwell_base.py が forge build の結果と一致することを確かめる）。
RUNTIME = "0x608060405260043610610087575f3560e01c80638da5cb5b116100575780638da5cb5b1461013d578063a03e4bc31461015b578063c5f40d4d1461017a578063d8fbc833146101a7578063fa461e33146101c6575f80fd5b80631b11d0ff146100925780632cebdeb2146100c657806331f57072146100fd5780637a4e4ecf1461011e575f80fd5b3661008e57005b5f80fd5b34801561009d575f80fd5b506100b16100ac366004611367565b6101e5565b60405190151581526020015b60405180910390f35b3480156100d1575f80fd5b506003546100e5906001600160a01b031681565b6040516001600160a01b0390911681526020016100bd565b348015610108575f80fd5b5061011c6101173660046113de565b610258565b005b348015610129575f80fd5b5061011c610138366004611426565b6102a4565b348015610148575f80fd5b505f546100e5906001600160a01b031681565b348015610166575f80fd5b506002546100e5906001600160a01b031681565b348015610185575f80fd5b50610199610194366004611465565b6102e9565b6040519081526020016100bd565b3480156101b2575f80fd5b506001546100e5906001600160a01b031681565b3480156101d1575f80fd5b5061011c6101e036600461152d565b6106cc565b6002545f906001600160a01b03163314158061020a57506001600160a01b0384163014155b806102185750600454600114155b1561023657604051630d84beff60e31b815260040160405180910390fd5b61024b866102448782611590565b858561074c565b5060019695505050505050565b6001546001600160a01b0316331415806102755750600454600114155b1561029357604051630d84beff60e31b815260040160405180910390fd5b61029f8384848461074c565b505050565b5f546001600160a01b031633146102ce576040516330cd747160e01b815260040160405180910390fd5b5f546102e59083906001600160a01b031683610b90565b5050565b5f80546001600160a01b03163314610314576040516330cd747160e01b815260040160405180910390fd5b6004541561033557604051633ef3337560e01b815260040160405180910390fd5b60038311156103575760405163c4c321d160e01b815260040160405180910390fd5b5f886001600160a01b0316636f307dc36040518163ffffffff1660e01b8152600401602060405180830381865afa158015610394573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103b891906115a9565b9050831580159061040e57506001600160a01b03811685856103db6001826115cb565b8181106103ea576103ea6115de565b905060600201604001602081019061040291906115f2565b6001600160a01b031614155b1561042c5760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610479573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061049d919061160d565b90505f828b8b8b8a8a6040516020016104bb96959493929190611624565b60405160208183030381529060405290508b60ff165f0361053c5760015460405163701195a160e11b81526001600160a01b039091169063e0232b429061050a9086908c908690600401611714565b5f604051808303815f87803b158015610521575f80fd5b505af1158015610533573d5f803e3d5ffd5b50505050610598565b8b60ff1660010361057f576002546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c9061050a90309087908d9087905f90600401611743565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa1580156105dc573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610600919061160d565b905082811161060f575f610619565b61061983826115cb565b94508585101561064b5760405163c7cdcdad60e01b815260048101869052602481018790526044015b60405180910390fd5b5f600455801561066c575f5461066c9085906001600160a01b031683610b90565b604080516001600160a01b038e811682528d81166020830152918101879052908b16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a25050505098975050505050505050565b6005546001600160a01b0316331415806106ef57506005546001600160a01b0316155b806106fd5750600454600114155b1561071b57604051630d84beff60e31b815260040160405180910390fd5b5f808513610729578361072b565b845b600654909150610745906001600160a01b03163383610b90565b5050505050565b5f8080808061075d868801886117f9565b9450945094509450945061077285858b610c75565b604051637af1e23160e11b81526001600160a01b038381166004830152602482018b905284811660448301525f919086169063f5e3c462906064016020604051808303815f875af11580156107c9573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107ed919061160d565b9050801561081157604051631fc9a2c360e21b815260048101829052602401610642565b61081c86865f610c75565b6040516370a0823160e01b81523060048201526001600160a01b0385169063db006a759082906370a0823190602401602060405180830381865afa158015610866573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061088a919061160d565b6040518263ffffffff1660e01b81526004016108a891815260200190565b6020604051808303815f875af11580156108c4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108e8919061160d565b9050801561090c5760405163eeddaac560e01b815260048101829052602401610642565b47156109775760035f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b15801561095f575f80fd5b505af1158015610971573d5f803e3d5ffd5b50505050505b5f846001600160a01b0316636f307dc36040518163ffffffff1660e01b8152600401602060405180830381865afa1580156109b4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109d891906115a9565b905082515f1480156109fc5750866001600160a01b0316816001600160a01b031614155b15610a1a5760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610a5e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a82919061160d565b90505f5b8451811015610ae057610ab3858281518110610aa457610aa46115de565b60200260200101518484610e28565b9150848181518110610ac757610ac76115de565b6020908102919091010151604001519250600101610a86565b506040516370a0823160e01b81523060048201525f906001600160a01b038a16906370a0823190602401602060405180830381865afa158015610b25573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b49919061160d565b90508b811015610b765760405163ba0e3cc360e01b815260048101829052602481018d9052604401610642565b610b8189338e610c75565b50505050505050505050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610beb919061192b565b5f604051808303815f865af19150503d805f8114610c24576040519150601f19603f3d011682016040523d82523d5f602084013e610c29565b606091505b5091509150811580610c575750805115801590610c57575080806020019051810190610c559190611946565b155b1561074557604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610cce9161192b565b5f604051808303815f865af19150503d805f8114610d07576040519150601f19603f3d011682016040523d82523d5f602084013e610d0c565b606091505b5091509150811580610d3a5750805115801590610d3a575080806020019051810190610d389190611946565b155b15610d5857604051631fa04fcd60e11b815260040160405180910390fd5b825f03610d66575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610dbd919061192b565b5f604051808303815f865af19150503d805f8114610df6576040519150601f19603f3d011682016040523d82523d5f602084013e610dfb565b606091505b509092509050811580610c575750805115801590610c57575080806020019051810190610c559190611946565b5f811580610e4b5750826001600160a01b031684604001516001600160a01b0316145b15610e695760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610eb1573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ed5919061160d565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03611011578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb0830838781610f5c5773fffd8963efd1fc6a506488495d951d5263988d25610f63565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610fca573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610fee9190611965565b5050600580546001600160a01b031990811690915560068054909116905561128b565b856020015160ff1660010361109a5785516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a906044015b602060405180830381865afa15801561106f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611093919061160d565b92506111f3565b856020015160ff166002036110e1578551604051630ea099c160e01b8152600481018690526001600160a01b03878116602483015290911690630ea099c190604401611054565b856020015160ff166003036111da575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015611131573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611155919061199d565b50915091505f808461117a57826001600160701b0316846001600160701b031661118f565b836001600160701b0316836001600160701b03165b90925090505f6111a1896103e56119e9565b9050806111b0846103e86119e9565b6111ba9190611590565b6111c483836119e9565b6111ce9190611a00565b975050505050506111f3565b60405163c4c321d160e01b815260040160405180910390fd5b61120185875f015186610b90565b5f808261120f57845f611212565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015611272575f80fd5b505af1158015611284573d5f803e3d5ffd5b5050505050505b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa1580156112d3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112f7919061160d565b61130191906115cb565b9695505050505050565b6001600160a01b038116811461131f575f80fd5b50565b5f8083601f840112611332575f80fd5b50813567ffffffffffffffff811115611349575f80fd5b602083019150836020828501011115611360575f80fd5b9250929050565b5f805f805f8060a0878903121561137c575f80fd5b86356113878161130b565b9550602087013594506040870135935060608701356113a58161130b565b9250608087013567ffffffffffffffff8111156113c0575f80fd5b6113cc89828a01611322565b979a9699509497509295939492505050565b5f805f604084860312156113f0575f80fd5b83359250602084013567ffffffffffffffff81111561140d575f80fd5b61141986828701611322565b9497909650939450505050565b5f8060408385031215611437575f80fd5b82356114428161130b565b946020939093013593505050565b803560ff81168114611460575f80fd5b919050565b5f805f805f805f8060e0898b03121561147c575f80fd5b61148589611450565b975060208901356114958161130b565b965060408901356114a58161130b565b955060608901356114b58161130b565b94506080890135935060a089013567ffffffffffffffff808211156114d8575f80fd5b818b0191508b601f8301126114eb575f80fd5b8135818111156114f9575f80fd5b8c602060608302850101111561150d575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b5f805f8060608587031215611540575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611564575f80fd5b61157087828801611322565b95989497509550505050565b634e487b7160e01b5f52601160045260245ffd5b808201808211156115a3576115a361157c565b92915050565b5f602082840312156115b9575f80fd5b81516115c48161130b565b9392505050565b818103818111156115a3576115a361157c565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611602575f80fd5b81356115c48161130b565b5f6020828403121561161d575f80fd5b5051919050565b5f60a0820160018060a01b03808a1684526020818a1660208601526040828a1660408701526060838a16606088015260a060808801528488865260c0880190508995505f5b898110156116b557863561167c8161130b565b8616825260ff61168d888701611450565b16858301528387013561169f8161130b565b8616828501529582019590820190600101611669565b509d9c50505050505050505050505050565b5f5b838110156116e15781810151838201526020016116c9565b50505f910152565b5f81518084526117008160208601602086016116c7565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f61173a60608301846116e9565b95945050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611775908301856116e9565b905061ffff831660808301529695505050505050565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff811182821017156117c2576117c261178b565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156117f1576117f161178b565b604052919050565b5f805f805f60a0868803121561180d575f80fd5b85356118188161130b565b94506020868101356118298161130b565b945060408781013561183a8161130b565b945060608881013561184b8161130b565b9450608089013567ffffffffffffffff80821115611867575f80fd5b818b0191508b601f83011261187a575f80fd5b81358181111561188c5761188c61178b565b61189a868260051b016117c8565b8181528681019250606090910283018601908d8211156118b8575f80fd5b928601925b818410156119175784848f0312156118d3575f80fd5b6118db61179f565b84356118e68161130b565b81526118f3858901611450565b88820152868501356119048161130b565b81880152835292840192918601916118bd565b809750505050505050509295509295909350565b5f825161193c8184602087016116c7565b9190910192915050565b5f60208284031215611956575f80fd5b815180151581146115c4575f80fd5b5f8060408385031215611976575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611460575f80fd5b5f805f606084860312156119af575f80fd5b6119b884611987565b92506119c660208501611987565b9150604084015163ffffffff811681146119de575f80fd5b809150509250925092565b80820281158282048414176115a3576115a361157c565b5f82611a1a57634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220a75e360dc5225931adfb552bc825739d5d25b24b7ce49ae31758bf7bdd14456164736f6c63430008180033"

"""fb_liq_euler_eth：Ethereum の Euler v2 の清算を、元手なしの 1 取引で取る単位（担保も借入も現金に戻せる金庫だけ）。paper。

作り手：earner（Claude Opus 5.6、2026-12-25）。鍵なし・送信なし。送るのは live/ai_live.py だけ（共有の実行契約 live/shared/Executor.sol を使う）。
なぜ：Euler v2 でいちばん大きいチェーンなのに、見ている単位が 0 本だった（型 × チェーンの表は fb_liq_euler_multi の名前だけで「単位あり」と数えていた）。
まねた相手：
  Ethereum の 0x10629a41f0de953b2a71a8fabbbfcee90410039d：取引 0x04b5094d82ae2b73b004d4244fe7a0df961cac9c6ae3fe4ac01de7004a066985（ブロック 26698610、ガス 542,691・0.084 gwei、
    作り手への支払い 0）。EVC.batch で WETH の借金 0.588 を引き受け、担保 ynETHx 0.592 を受け取った（評価の差 約 99 ドル。売っていないので現金の利益ではない）。
    この借り手は、少なくとも 21,600 ブロック（約 3 日）前から健全度 0.81〜0.82 のまま残っていた＝この市場を見ている清算者は少ない。
  元手なしの手順：Base の 0xc64fd6… の型、0x184bb6e1c473c96808fce4a5754de6b8ad46edad7151c062dc44cde61b808e0d（ブロック 71602192。借りる → EVC.batch で清算と返済 → 担保を引き出して売る → 返す）
期待値：小さい。約 14 日（ブロック 26,503,001〜26,602,999）で清算 15 件・清算者 3 者。受領書を読んだ 4 件の手残り（ガスの後）は 約 +3.1・+0.0・+0.2・−0.8 ドル：
  0x76b4f715e19c4307902678888e4c402a3110354fb74c575e66bd2269c9399b19（USDT 7,451 を返済、WETH 0.0050 の利益にガス 0.0030 ETH。割れた次のブロックで取られた）、
  0x1a2d09332c6e43aa4ba8401fba001e4b11b0805501feece6696d08d9d9d8ddb7（404 USDC。25 ブロック前にはもう割れていた）、0x7fb6dfa446442813f70f5f58f71c8f1a93bbedbc9184aecac5a2a93621384ff7（209 USDC。5 ブロック以上）、
  0xecfe757fe7b22389bb3bba21d1b5c7d96d36471ac6e85d8764cd103a841f4c95（654 USDC）。割引は割れた深さと同じ率で 0% から広がるので、早く取るほど薄い。
  もっと長い期間（ブロック 25,203,182〜26,493,038 のうち読めた約半分）では 60 件で、大きいものは 120,787 USDT（0x479bb62d88626af831912a3f366bee03e081e3bbe2bd199fc957ed2cb51ab668、ブロック 26,493,038）・27,661 USDC・26,654 USDT（手残りは未確認）
うまくいっている印：nearest の先頭が 1 を割った回に opportunities が増え、sim_positive_step が出る。
だめな印：last_takes に他人の清算が出たのに opportunities が 0（借り手を知らない）。err が続く。
待っている出来事：値下がりの日。まとまった清算が最後に見えたのは 12-05 ごろ（ブロック 26,559,187〜26,564,062）。12-25 09:59 JST に見えている近い人は、
  USDC の 11,809 ドル（健全度 1.0218）・24,005 ドル（1.0296）・WETH の 5,979 ドル（1.0307）など
一度きり：いいえ（借り手が入れ替わる限り続く）。
作らない所：xUSD・xETH・xBTC・YU・RZR・HYBOND・bUSD0 の担保（凍った市場か、売り場が無い。借金 約 3,000 万ドル）、ynETHx の担保（売り場が無く、引き出しに待ちがある）。
しくみ：借り手の健全度を金庫（accountLiquidity）に聞く → 割れていたら checkLiquidation で量を聞く → 売り場ごとに本番と同じ手順を eth_call で動かし、
  ガスの後の純益がいちばん大きい形を選ぶ。最低利益に届かなければ取引の全部が取り消し（損はガス代だけ。送る係は公開の口に出さないので、先に取られた時の損は 0）。
  形は 2 つ：(1) 集中流動性のプールから借金の通貨を先に受け取り、その呼び返しの中で清算して担保で払う（貸し手いらず）、(2) 貸し手（Morpho・Aave v3）から借金の通貨を借りる。
割り込みはしない。未確定の取引は見ない。自己完結。手順のコードは bots/fb_liq_euler_multi の写し（12-25 の判定役の指摘を入れた版）。
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_euler_eth"
BASE_URL = "http://127.0.0.1:8545/paper/"
PRICE_URL = "https://coins.llama.fi/prices/current/"
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
ZERO = "0x" + "0" * 40
V3 = ("uint24", (100, 500, 3000, 10000))
PCS = ("uint24", (100, 500, 2500, 10000))
# チェーン → 設定（形は土台の fb_liq_euler_multi と同じ）。12-25 に公開ノードの eth_call で番地を確かめた：EVC は金庫の EVC()、金庫 925 個は工場 0x29a56a1b…、
# 工場 2 つは getPool がプールを返し、そのプールの残高を読んだ（WETH/USDC・WBTC/WETH・weETH/WETH・wstETH/WETH・XAUt/WETH が深い）
CHAINS = {
    "ethereum": {"evc": "0x0c9a3dd6b8f28529d72d7f9ce918d493519ee383", "native": "ethereum", "send": True,
                 "cash": {"0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2": (18, "ethereum"), "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48": (6, "usd"),
                          "0xdac17f958d2ee523a2206206994597c13d831ec7": (6, "usd"), "0x6b175474e89094c44da98b954eedeac495271d0f": (18, "usd")},
                 "mids": ("0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", "0xdac17f958d2ee523a2206206994597c13d831ec7"),
                 "lenders": [("morpho", "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"), ("aave", "0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2")],
                 "facs": {"0x1f98431c8ad98523631ae4a59f267346ea31f984": V3, "0x0bfbcf9fa4f9c56b0f40a671ad40e0805a091865": PCS},
                 "venues": []},
}
# 借り手の種 {チェーン: {借入の金庫: [口座]}}。12-25 10:20 に EVC の ControllerStatus のログ（公開ノードで直近、サーバーの答え earner-pc-20261225-0958-euler-eth-borrowers-p1・p2）から集め、
# 担保も借入も凍っていない金庫で、いま借金 50 ドル以上の人だけ（見えている借金 約 125 万ドル ÷ 市場 約 210 万ドル）。12-25 10:50 に、残りの答え p3・p4・r1・r2 から 44 人（借金 約 60 万ドル）を足した。読めなかった範囲が 207 残る。後はログで足す
SEEDS = {
    "ethereum": {
        "0xd8b27cf359b7d15710a5be299af6e7bf904984c2": (                                    # WETH
            "0x06cd8c7a8b6c15d6bad92f857d6f3e9b60c66db2", "0x071f6b47201567e6359df29e46c787d03bcc892c", "0x17c8afd739a175eacf8af5531671b222102b8082",
            "0x1d9a22572fa9626f30def1bc80c0256bd71f99b0", "0x2775e695be91352af6c066e308d52a84b694f0ec", "0x420ef173d58f9ac8bc6d37f3394056cdd6661f35",
            "0x4967d831a4feece87547d51a4628906c682b5b93", "0x49960e2e15348a2f26adba70ba01b7f119b768d8", "0x6c0057ae10d94e6be3fb6e33a8536d49daaa49f8",
            "0x6c0057ae10d94e6be3fb6e33a8536d49daaa49fb", "0x862dbd0407bbf6e9447669bc8299d51f759026a0", "0x8d41db5ae725f271730f767ac6aed0ae8da12d3a",
            "0x9286f05c159dd9fd989bd1bbb5fd7d5f38551013", "0x931d8a1907da10e7e35bc84708e0b8ddc27a8e65", "0x9760c060fa0335ff0ae8f4af417b8de2022afcf6",
            "0xa9cbc3779d9d54518c0f2b8f3bb9c838de45066b", "0xad3c447c7ca1b323f0e0bac8f9ec03f2080fd9db", "0xb15a9112143f89cd97e3a80c7fd99e121a3812a9",
            "0xb2c170ed62a66573d77073caee2b394dd9c1b8e0", "0xbd6923ad7b9b33738e8fe9d87c7fc4e7f96b75af", "0xea5f01d1cdde20cad6440bf4e9d4086480181661",
            "0xf1443b349af8d40e5c60439adf2d4bd2a2e8fa26",
            "0x0a9aca1ae6b4e60931a1a8ef034580074bff763d", "0x6edae298d23e73d64d670fb6bec4608baabc6d74", "0x899cb6db802da7e6b758841513a0c07faa406fa6",
            "0xa6b2bab8cad6fda9ef88e4db350e8d448e104fa1", "0xad3c447c7ca1b323f0e0bac8f9ec03f2080fd9da", "0xe8abb066f12c68e5cb00a56d08b20148a0139005",
            "0xfcc00a8228f9707b434fcffe80ce2f395697f7af",
        ),
        "0x797dd80692c3b2dadabce8e30c07fde5307d48a9": (                                    # USDC
            "0x0bbf7580e036ea5d69abe679cc90117eec2e3dc1", "0x23e69bf1ada63b7ef0d7f453fa64c61a257b72f0", "0x49fa31e71e4a508050fb8316b1012613803fc370",
            "0x5d81d3051ddd4e929c76bc572d4f1586c7b752ac", "0x61f3734fb5177fe61e1d0692c7519c1917b691d5", "0x639b7f9c8b447e3cb35f3bcbd74ba1e94a354da3",
            "0x931398c19a02a94a70c86596f998811d071a7e91", "0xbe19b3929a6f4388542e6a07bb3f97d1b0597d5f", "0xc018453dea0bd91f1f371e78c3b81ad69c10962f",
            "0xebdab70c35a5d7874bdd9041af263192836917a4", "0xfcae242ea28456ac1f73b234b5d8590b152ddd3e",
            "0x211215c35359c4f45997297f71179f3a793eeb45", "0x3a8306fb4fa0811a86955f4421600e3b500a9e42", "0x3da24ad3c32101333ed52f36fa9c3c0a2e03d242",
            "0x9adc736c398acc00140aeb6f2c43448a4fd00b05", "0xc91407aacd6dade1f3825beceef19f8b8c8adc9b", "0xd0cae02373c612e7fa2643f6742d5264685d2c75",
        ),
        "0x0f4e2af3042fdecc3a10707252e8d617db3b35c3": (                                    # USDrf
            "0x29ff57f9730fe51cf107fa3e6348250596100663", "0x35a690a69fd77f4fcb1cae776aec7823b3c23ae3", "0x46dca9ddf4507f8133a6b58dbb594d2533dcb718",
            "0x743d7b30661d65b41960bf6b5d1bb93cf7972a71",
        ),
        "0x9bd52f2805c6af014132874124686e7b248c2cbb": (                                    # USDC
            "0x1c26800a497e89b5d8142f20ccae79d6cef02b12", "0x1c26800a497e89b5d8142f20ccae79d6cef02b14", "0x1c26800a497e89b5d8142f20ccae79d6cef02b15",
            "0x2a6c8db19d871b037173b909dd55de8a830041f4", "0x5321d7296fe0e7cae533a090dcda6e00f0499df4", "0x58c3ac44f93513efa315fa758a1130828a0bb936",
            "0x59bed610fca1b04a9b224e837356f3a94560f47d", "0x62bf8b205853fa6473061dc93b380e51e56a969d", "0x62bf8b205853fa6473061dc93b380e51e56a969e",
            "0xa47b8a0f97f4f666a99d672b2aa2481e8d01808d", "0xb038ded384bde51019c7375555babbcaef103963", "0xbd810c549c287c759ff9044efeb1712bc1a58edc",
            "0xf2c92c0619248bd4be58fbf944cd655dc30186cb", "0xf56996fa045726564674c6ddf02e8e5e7b7af5a2",
            "0xce5a88cbd0ac3c8560c213956c55ad66c46584f7",
        ),
        "0xba98fc35c9dfd69178ad5dce9fa29c64554783b5": (                                    # PYUSD
            "0xf56996fa045726564674c6ddf02e8e5e7b7af5a6", "0xf7c40919a01780fe6f477c1535de0a969854bb4a",
        ),
        "0xab2726daf820aa9270d14db9b18c8d187cbf2f30": (                                    # USDC
            "0x2dc4c8744950a019a3e38b45b65bf46cdbdbab35", "0xf7c40919a01780fe6f477c1535de0a969854bb49",
            "0xb69a6b4102e7d8fe5b2c65cb17b0d74850ca22a6", "0xeef5d4f199af67596a702c213883ff77764942ed", "0xeef5d4f199af67596a702c213883ff77764942ee",
        ),
        "0xef240d6f1f2373be393153f3125a3b514b204775": (                                    # USDrf
            "0x06b205bc4ab036d4c1a83c51da18457a6d96fd51", "0x35a690a69fd77f4fcb1cae776aec7823b3c23ae0", "0x8f78070669a67fcab7efb2358386701584bd7ef1",
        ),
        "0x313603fa690301b0caeef8069c065862f9162162": (                                    # USDT
            "0x3a8306fb4fa0811a86955f4421600e3b500a9e44", "0x70c325255bbbb0ecdfb7266d52499d77f25e3c7c", "0x864e8b0bc85dea5c312ce7c2ce5393fd1d88d98e",
            "0xd12f341261729afbee04e89309c0accda3059099", "0xfaf6ed6aa81f6101ffdb493b24b47315a7a9f8ac", "0xffec601226f6781088e10dba10feeb0533f60ccd",
            "0x247a5c5cd6b0a7bc09850c5f5221cca9b8327ebd", "0x25420f306a203a02e33fd778fbd7867d76cfeb3f", "0x3a8306fb4fa0811a86955f4421600e3b500a9e41",
            "0x409c6c5ec5c479673f4c09fb80d0f182fcff643f", "0x7cecaf26321dc34f0fb84684c761ef6939b04e8c", "0xbf21702d7213bc7a95fc0ecb1e4a4e43c2380773",
            "0xf8e63ce2b3c53a8fe9a014e3468c89ad3c321c0b", "0xfd41dc8df72d91312ec0f982172c637ba4faf1a6",
        ),
        "0x3a8992754e2ef51d8f90620d2766278af5c59b90": (                                    # USR
            "0x87b227a1a5f31b61f4e62ba91c84dae7abcd0026", "0xc09d07ac6d6541242f2a60fbef303cac600402f1",
            "0x743d7b30661d65b41960bf6b5d1bb93cf7972a70",
        ),
        "0xe0a80d35bb6618cba260120b279d357978c42bce": (                                    # USDC
            "0x1542c2006154387b7c62abe190a880acb3ca0ec2", "0x2871daca43476365f93c2f6a0ee75e742fee118c", "0x860b0f90b281ae6a4974213ba7b7861bb3ec7f82",
            "0xac18f1ba4fd1945a760b49d488aff6466477ba1b",
            "0x15133f905696c4cadca0cd91c417df030076f97a", "0x2015744489bc9c9732c3f6f2a6a30209db25073f", "0x2f7a63db56f314bf05e37eb901e698a40d1270e3",
            "0xed0da42ef260bf6a739a7fb9dda720d5124298dc",
        ),
        "0x3c089c265a86ecfb9ba6d5a3efbe27eaba29e6c4": (                                    # USDC
            "0x8f78070669a67fcab7efb2358386701584bd7ef2",
        ),
        "0x7c280dbdef569e96c7919251bd2b0edf0734c5a8": (                                    # USDT
            "0x079dfb0a62b4723b45166abb7892fe362543ad8d", "0x079dfb0a62b4723b45166abb7892fe362543ad8e", "0x852839977253c27146168cb2df856bec78261a71",
        ),
        "0x998d761ec1badaceb064624cc3a1d37a46c88ba4": (                                    # WBTC
            "0x811001539f80e79a106dc309cefcc23bc59a8572", "0x9286f05c159dd9fd989bd1bbb5fd7d5f38551010",
        ),
        "0xed059cb7eb6251093fae10a4483519ab159e28d9": (                                    # USDC
            "0x184ae7048480b619376d180a1a38072ad773c9ab",
        ),
        "0x056f3a2e41d2778d3a0c0714439c53af2987718e": (                                    # cbBTC
            "0x91d78a84329a7e1d668919645a0b1165c18545a2",
        ),
        "0x2a356443fee07703266066c6bb1b11b82d8246ad": (                                    # USDC
            "0xad0b2f6b5ee183320176a71cc1ecc4c4870c814b",
        ),
        "0x3b028b4b6c567ef5f8ca1144da4fbaa0d973f228": (                                    # USDC
            "0x82cfdff27cec8b15951c73c35db9d4a3913c02bc",
        ),
        "0xcbc9b61177444a793b85442d3a953b90f6170b7d": (                                    # USDC
            "0x4a276ef49165fae9375e2939cbf4b690dc0b5c3d", "0x89cc5e12c6c45714b40e8ae224a417448203e3c2",
            "0x045f6dcd770b1a8ca153cf821906e008de6c74b8", "0x045f6dcd770b1a8ca153cf821906e008de6c74b9", "0x045f6dcd770b1a8ca153cf821906e008de6c74be",
            "0x50174919350fd2944439ba719488b78ec4be9356", "0x8401e07bf943087499a7c5dbae8d338452666667", "0x8b56fa892a1c6b1ce4cffd7643254ceab08a73c4",
            "0xbb13d96f722a2328420663ea845e0ef1eb3295a0",
        ),
        "0x45c3b59d53e2e148aaa6a857521059676d5c0489": (                                    # WETH
            "0x10629a41f0de953b2a71a8fabbbfcee90410039d", "0x775e16bf4d954ed1d4061aeb6cc4c78ece49b015", "0xb530fd37eb68d7961d311070a404e9587b87e4f2",
            "0x8062511602a163fe84d1d2300117ea8cc1600cbd",
        ),
        "0x2daca71cb58285212dc05d65cfd4f59a82bc4cf6": (                                    # USDe
            "0x8c2a6eb67fd291617c1ccccd2bfa5f36fd0de15f", "0xb16973d40a144728dd718dfe2456ed6d658a9729",
        ),
        "0xf9caf8dd6c8ddf8e03f6304a926a0c263374e6cc": (                                    # USDT
            "0x61e3d2919ed6ec62fcce3b61843712c4755f5d02",
        ),
        "0xf7d5113f9d04dcc1aeebc3a34aa7b523e32edb2b": (                                    # USDC
            "0x61e3d2919ed6ec62fcce3b61843712c4755f5d01",
        ),
        "0xd5b786e64eb320940eefb1570fa4c82ec54dbf72": (                                    # AUSD
            "0x0301ee35cd9b49ad5abac955aea4318b1ec3f7cc", "0x6406c2826aaa61e6f3dca0af6b026e99420ded01",
        ),
        "0x5108b9a91132a3052963271cbc5c7c1484da428e": (                                    # USDC
            "0x82cfdff27cec8b15951c73c35db9d4a3913c02ba",
            "0x570f6be69ea854f7c2fb93609a2bb4090b96719d",
        ),
        "0xbc4b4ac47582c3e38ce5940b80da65401f4628f1": (                                    # wstETH
            "0xcabe7ddb088e47bf4291b42affb8fa261b75500b",
            "0x3eea2501db7289c510d8c3c5e58a3ee78c82411e", "0x3eea2501db7289c510d8c3c5e58a3ee78c82411f", "0xc85762a27fa0bd4233639236067ce3eb726a87de",
            "0xde5319ff7aa503a412770c3d41bd27cf2afd0d6d", "0xde5319ff7aa503a412770c3d41bd27cf2afd0d6e",
        ),
    },
}

DRY_ADDR = "0x00000000000000000000000000000000000fb1e4"      # 仮の置き場所（共有の契約が未デプロイでも試せる）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"
E18, MAX = 10 ** 18, 2 ** 256 - 1
MIN_NET_USD, MIN_DEBT_USD = 0.50, 50.0       # Ethereum はガスが高い（0.08 gwei で 1 回 約 0.2 ドル）
HOT = 1.03                                # これ未満の人は毎回、ほかは FULL_EVERY_SEC ごとに読む
FULL_EVERY_SEC, INFO_TTL, PRICE_TTL, LOG_EVERY_SEC = 600, 6 * 3600, 300, 120
BACKOFF_SEC, FRESH_HF = 1800, 0.97        # 割れたまま利益の出ない人は間をあける。割れたばかり（割引が広がる途中）の人は毎回試す
UNREAD_SEC = 45                           # 12-27：通信の失敗・価格の欠測で決められなかった人は、30 分でなく 1 回だけ間をあける
MAX_CAND, MAX_POOLS, MAX_SIMS = 3, 3, 40
SIZES = (1, 2, 4, 8, 32)                  # 返す量＝上限の 1/これ（売り場が浅いと全部は売れない）
SIM_GAS, GAS_FALLBACK, L1_USD = 8_000_000, 1_400_000, 0.0
LOG_CHUNK, MIN_CHUNK, LOG_LOOPS, LOG_LAG = 5000, 100, 4, 5
MC_CHUNK = 120
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


STEP = "(address,address,address,uint256,bytes)"
S_RUN = sel(f"run({STEP}[],address,uint256,address[])")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_LIQUIDITY, S_CHECK = sel("accountLiquidity(address,bool)"), sel("checkLiquidation(address,address,address)")
S_COLLS, S_EVC, S_ASSET = sel("getCollaterals(address)"), sel("EVC()"), sel("asset()")
S_BAL, S_CONV, S_UOA = sel("balanceOf(address)"), sel("convertToAssets(uint256)"), sel("unitOfAccount()")
S_BATCH = sel("batch((address,address,uint256,bytes)[])")
S_SWAP = sel("swap(address,bool,int256,uint160,bytes)")
S_FLUID = sel("swapIn(bool,uint256,uint256,address)")
T_CTRL = "0x" + kec(b"ControllerStatus(address,address,bool)").hex()
T_LIQ = "0x" + kec(b"Liquidate(address,address,address,uint256,uint256)").hex()
E_NOPROFIT, E_STEP = sel("NoProfit(uint256,uint256)"), sel("StepFailed(uint256,bytes)")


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


def rpc(chain, method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    for i in range(2):
        try:
            r = SESSION.post(BASE_URL + chain, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
            break
        except requests.exceptions.ConnectionError:
            if i:
                raise
            time.sleep(0.2)      # 中継の接続切れは 1 回だけやり直す
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m or "capacity" in m:
        return "rpc_denied"
    if "beyond" in m or "head block" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    if "range" in m or "too many results" in m or "too large" in m or "limit" in m or "invalid_params" in m:
        return "rpc_range"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def multi(chain, calls):
    """[(番地, bytes)] → [戻り値。取り消し・空は b""]。"""
    out = []
    for k in range(0, len(calls), MC_CHUNK):
        data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls[k:k + MC_CHUNK]]])
        raw = rpc(chain, "eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"], 30)
        out += [bytes(b) if ok else b"" for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    return out


def num(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def adr(b):
    return "0x" + b[12:32].hex() if len(b) >= 32 else ZERO


def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def call(sig, types=(), vals=()):
    return sel(sig) + encode(list(types), list(vals))


# ---------- 値段・金庫 ----------

def prices(now, state):
    """{CoinGecko の名前: ドル}。5 分おき。読めなければ前の値。"""
    c = state.get("px") or {}
    if c.get("v") and now - c["t"] < PRICE_TTL:
        return c["v"]
    ids = sorted({k for x in CHAINS.values() for k in [x["native"], *(v[1] for v in x["cash"].values())]} - {"usd"})
    try:
        j = SESSION.get(PRICE_URL + ",".join("coingecko:" + i for i in ids), timeout=10).json()["coins"]
        v = {i: float(j["coingecko:" + i]["price"]) for i in ids if "coingecko:" + i in j}
        if v:
            state["px"] = {"v": {**c.get("v", {}), **v}, "t": now}
    except Exception:  # noqa: BLE001
        pass
    return (state.get("px") or {}).get("v", {})


def usd(chain, token, raw, px):
    dec, kind = CHAINS[chain]["cash"][token]
    return raw / 10 ** dec * (1.0 if kind == "usd" else px.get(kind, 0.0))


def vault_info(chain, st, vaults, now):
    """金庫 → [資産, 数える通貨, 読んだ時刻]。この EVC の金庫でなければ資産は ZERO。"""
    info = st.setdefault("vaults", {})
    todo = [v for v in dict.fromkeys(vaults) if v not in info or now - info[v][2] > INFO_TTL]
    r = multi(chain, [(v, s) for v in todo for s in (S_EVC, S_ASSET, S_UOA)]) if todo else []
    for i, v in enumerate(todo):
        e, a, u = r[3 * i:3 * i + 3]
        info[v] = [adr(a) if adr(e) == CHAINS[chain]["evc"] else ZERO, adr(u), now]
    return info


def value_usd(chain, uoa, raw, px):
    """数える通貨での値打ち → ドル。数える通貨がドル（0x…0348）でも換金できるお金でもない時は None。"""
    if int(uoa, 16) == 840:
        return raw / 1e18
    return usd(chain, uoa, raw, px) if uoa in CHAINS[chain]["cash"] else None


def read(chain, st, now, px, every):
    """借り手を読む → [{user, vault, hf, usd}]。every でなければ、前に HOT 未満だった人だけ。"""
    acc = st["acc"]
    rows = list(acc.items()) if every else [(a, acc[a]) for a in st.get("hot", []) if a in acc]
    info = vault_info(chain, st, [v for _, v in rows], now)
    rows = [(a, v) for a, v in rows if info[v][0] != ZERO]
    out = []
    for (a, v), b in zip(rows, multi(chain, [(v, S_LIQUIDITY + encode(["address", "bool"], [a, True])) for a, v in rows]) if rows else []):
        if len(b) < 64 or not num(b, 1):
            continue                                  # 借金が無い・controller が違う・値段が読めない
        d = value_usd(chain, info[v][1], num(b, 1), px)
        out.append({"user": a, "vault": v, "hf": num(b) / num(b, 1), "usd": d})
    if every:
        st["hot"] = [p["user"] for p in out if 0 < p["hf"] < HOT and (p["usd"] is None or p["usd"] >= MIN_DEBT_USD)]
    return [p for p in out if p["usd"] is None or p["usd"] >= MIN_DEBT_USD]


# ---------- 売り場 ----------

def pool_calls(chain, a, b):
    out = []
    for f, spec in CHAINS[chain]["facs"].items():
        if spec is None:
            out.append((f, call("poolByPair(address,address)", ["address", "address"], [a, b])))
        else:
            out += [(f, call(f"getPool(address,address,{spec[0]})", ["address", "address", spec[0]], [a, b, x])) for x in spec[1]]
    return out


def legs(chain, st, a, b, now):
    """a → b を 1 回で替える所。[[種類, 番地, a, b, 0→1 か]]。決めた売り場が先、あとは b の残高が多いプールの順。"""
    memo = st.setdefault("legs", {})
    c = memo.get(a + b)
    if c and now - c[0] < INFO_TTL:
        return c[1]
    out = []
    for kind, p, t0, t1 in CHAINS[chain]["venues"]:
        if {t0, t1} == {a, b}:
            out.append([kind, p, a, b, a == t0])
    ps = list(dict.fromkeys(adr(x) for x in multi(chain, pool_calls(chain, a, b))))
    ps = [p for p in ps if p != ZERO]
    bal = multi(chain, [(b, S_BAL + pad(p)) for p in ps]) if ps else []
    ranked = sorted(((num(x) if len(x) >= 32 else 0, p) for x, p in zip(bal, ps)), reverse=True)
    out += [["v3", p, a, b, int(a, 16) < int(b, 16)] for v, p in ranked if v][:MAX_POOLS]
    memo[a + b] = [now, out]
    return out


def routes(chain, st, a, b, now):
    """a → b の道（1 段か 2 段）。同じ通貨なら空の道 1 つ。"""
    if a == b:
        return [[]]
    out = [[x] for x in legs(chain, st, a, b, now)]
    for m in CHAINS[chain]["mids"]:
        if m not in (a, b):
            f = legs(chain, st, a, m, now)
            s = legs(chain, st, m, b, now) if f else []
            out += [[f[0], s[0]]] if f and s else []
    return out


# ---------- 手順（共有の実行契約に渡す形） ----------

def sell(leg, me):
    """leg[2] の残高の全部を leg[3] に替える手順。"""
    kind, p, a, b, z = leg
    if kind == "v3":
        return [(p, p, a, 68, S_SWAP + encode(["address", "bool", "int256", "uint160", "bytes"], [me, z, 1, SQRT_MIN if z else SQRT_MAX, b""]))]
    if kind == "wrap" and z:                          # 持分 → 中身
        return [(p, ZERO, a, 4, call("redeem(uint256,address,address)", ["uint256", "address", "address"], [0, me, me]))]
    ap = (a, ZERO, a, 36, call("approve(address,uint256)", ["address", "uint256"], [p, 0]))
    if kind == "wrap":                                # 中身 → 持分
        return [ap, (p, ZERO, a, 4, call("deposit(uint256,address)", ["uint256", "address"], [0, me]))]
    return [ap, (p, ZERO, a, 36, S_FLUID + encode(["bool", "uint256", "uint256", "address"], [z, 0, 0, me]))]


def core(chain, q, repay, me):
    """借金の通貨 repay を持っている所から：清算して返し、担保を引き出す。"""
    evc, dv, cv, debt = CHAINS[chain]["evc"], q["vault"], q["coll"], q["debt"]
    item = lambda d: (dv, me, 0, d)  # noqa: E731
    batch = S_BATCH + encode(["(address,address,uint256,bytes)[]"], [[
        item(call("liquidate(address,address,uint256,uint256)", ["address", "address", "uint256", "uint256"], [q["user"], cv, repay, 0])),
        item(call("repay(uint256,address)", ["uint256", "address"], [MAX, me])),
        item(sel("disableController()"))]])
    return [(debt, ZERO, ZERO, 0, call("approve(address,uint256)", ["address", "uint256"], [dv, repay])),
            (evc, ZERO, ZERO, 0, call("enableController(address,address)", ["address", "address"], [me, dv])),
            (evc, ZERO, ZERO, 0, batch),
            (cv, ZERO, cv, 4, call("redeem(uint256,address,address)", ["uint256", "address", "address"], [0, me, me]))]


def loan(kind, lender, token, amount, steps, me):
    inner = encode([STEP + "[]"], [steps])
    if kind == "aave":
        return (lender, lender, ZERO, 0, call("flashLoanSimple(address,address,uint256,bytes,uint16)", ["address", "address", "uint256", "bytes", "uint16"], [me, token, amount, inner, 0]))
    return (lender, lender, ZERO, 0, call("flashLoan(address,uint256,bytes)", ["address", "uint256", "bytes"], [token, amount, encode(["address", STEP + "[]"], [token, steps])]))


def plan(chain, q, repay, form, me):
    """form＝{"how","route","lender","out"} → (手順, 利益の通貨, 残りを掃く通貨)。out＝残った通貨を現金に替える道。"""
    how, route, out = form["how"], form["route"], form["out"]
    if how == "pool":                                 # 最後のプールから借金の通貨を先に受け取る。払いは呼び返しの中で作る
        _, p, a, _, z = route[-1]
        inner = core(chain, q, repay, me) + [s for x in route[:-1] for s in sell(x, me)]
        steps = [(p, p, ZERO, 0, S_SWAP + encode(["address", "bool", "int256", "uint160", "bytes"], [me, z, -repay, SQRT_MIN if z else SQRT_MAX, encode([STEP + "[]"], [inner])]))]
        left = a
    elif how == "loan":
        steps, left = [loan(*form["lender"], q["debt"], repay, core(chain, q, repay, me) + [s for x in route for s in sell(x, me)], me)], q["debt"]
    else:                                             # mint：担保の中身を借りて、借金の通貨（ERC-4626 の持分）をちょうど作る
        w, c = q["debt"], q["casset"]
        make = [(c, ZERO, ZERO, 0, call("approve(address,uint256)", ["address", "uint256"], [w, form["need"]])),
                (w, ZERO, ZERO, 0, call("mint(uint256,address)", ["uint256", "address"], [repay, me]))]
        steps, left = [loan(*form["lender"], c, form["need"], make + core(chain, q, repay, me), me)], c
    steps += [s for x in out for s in sell(x, me)]
    cash = out[-1][3] if out else left
    sweep = [t for t in dict.fromkeys([q["debt"], q["casset"], *(x[3] for x in route), *(x[3] for x in out)]) if t != cash]
    return steps, cash, sweep


def run_data(chain, q, repay, form, min_profit, me=DRY_ADDR, count=None):
    """本番で送るのと同じ calldata（共有の実行契約の run）。"""
    steps, cash, sweep = plan(chain, q, repay, form, me)
    return S_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [steps, count or cash, min_profit, sweep])       # count＝売れ残りを数える時だけ、その通貨


def to_cash(chain, st, token, now):
    """残った通貨を換金できるお金に替える道（もうお金なら空の道）。無ければ None。"""
    if token in CHAINS[chain]["cash"]:
        return []
    for m in (*CHAINS[chain]["mids"], *CHAINS[chain]["cash"]):
        if m in CHAINS[chain]["cash"]:
            r = legs(chain, st, token, m, now)
            if r:
                return [r[0]]
    return None


def forms(chain, st, q, now):
    """この清算の形の一覧。貸し手いらずの形が先。"""
    out, C, D = [], q["casset"], q["debt"]
    lenders = CHAINS[chain]["lenders"]
    for r in routes(chain, st, C, D, now):
        if r and r[-1][0] == "v3" and (len(r) == 1 or r[0][1] != r[1][1]):
            o = to_cash(chain, st, r[-1][2], now)
            if o is not None:
                out.append({"how": "pool", "route": r, "lender": None, "out": o})
        o = to_cash(chain, st, D, now)
        if o is not None and not any(x[0] == "wrap" and not x[4] for x in r):
            out += [{"how": "loan", "route": r, "lender": x, "out": o} for x in lenders]
    if any(k == "wrap" and t0 == D and t1 == C for k, _, t0, t1 in CHAINS[chain]["venues"]):
        o = to_cash(chain, st, C, now)
        if o is not None:
            out += [{"how": "mint", "route": [], "lender": x, "out": o} for x in lenders]
    return out


# ---------- 試算 ----------

def executor(chain):
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(chain)
    return a.lower() if a else None


def why_of(e):
    """試算の取り消し → (理由コード, 儲け。NoProfit なら額)。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    if d[:4] == E_NOPROFIT:
        return "profit", num(d[4:])
    return ("sim_revert_protocol" if d or "revert" in str(e).lower() else rpc_kind(e)), None


def revert_name(e):
    """取り消しの中身 → 「手順の番号の並び:文か 4 バイト」。StepFailed を内側までほどく（12-25 paper-judge：割れた人が居ても取り消しの理由が残らなかった）。"""
    d, path = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b"", []
    while d[:4] == E_STEP and len(path) < 6:
        try:
            i, d = decode(["uint256", "bytes"], d[4:])
        except Exception:  # noqa: BLE001
            break
        path.append(str(i))
    name = "0x" + d[:4].hex() if len(d) >= 4 else "no_data"
    if d[:4] == bytes.fromhex("08c379a0"):
        try:
            name = decode(["string"], d[4:])[0][:40]
        except Exception:  # noqa: BLE001
            pass
    return ".".join(path) + ":" + name


def simulate(chain, q, repay, form, count=None):
    """最低利益を大きくして呼び、NoProfit に出る額を儲けとして読む → (儲け, 理由)。count＝その通貨がいくら残るかを読む。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(chain, q, repay, form, 2 ** 200, count=count).hex(), "gas": hex(SIM_GAS)}
    try:
        rpc(chain, "eth_call", [tx, "latest", {DRY_ADDR: {"code": RUNTIME}}], 30)
        return None, "sim_revert_protocol"
    except RpcError as e:
        kind, got = why_of(e)
        if kind == "sim_revert_protocol":
            seen, k = q.setdefault("reverts", {}), form["how"] + " " + revert_name(e)
            seen[k] = seen.get(k, 0) + 1
        return (got, None) if kind == "profit" else (None, kind)


def best_form(chain, st, q, now, px):
    """形と大きさを選ぶ → (道の違う上位 2 案 [{form, repay, profit, cash, usd}]（受け取りの多い順）, 理由の数)。どちらにするかは evaluate がガスを引いて決める。"""
    tops, kinds, sims = [], {}, 0
    fs = forms(chain, st, q, now)
    if not fs:
        return [], {"no_route": 1}
    for f in fs:
        for n in SIZES:
            rep = q["repay"] // n
            if not rep or sims >= MAX_SIMS:
                break
            if f["how"] == "mint":
                f = {**f, "need": num(multi(chain, [(q["debt"], call("previewMint(uint256)", ["uint256"], [rep]))])[0]) * 10001 // 10000 + 2}   # 端数の切り上げの分だけ多めに借りる（余りは中身のまま残る）
            sims += 1
            got, why = simulate(chain, q, rep, f)
            if got:
                _, cash, sweep = plan(chain, q, rep, f, DRY_ADDR)
                v = usd(chain, cash, got, px)
                same = next((b for b in tops if b["form"]["how"] == f["how"] and b["form"]["route"] == f["route"]), None)
                if same and v <= same["usd"]:
                    break                             # 同じ道で小さくしても減るだけ
                rest = [b for b in tops if b is not same]
                if len(rest) < 2 or v > rest[-1]["usd"]:
                    if any(simulate(chain, q, rep, f, t)[0] != 0 for t in sweep if t not in CHAINS[chain]["cash"]):
                        kinds["unsold"] = kinds.get("unsold", 0) + 1      # 売り場が尽きて、換金できない通貨が残る（閉じ込め）。この大きさは使わない
                        continue
                    tops = sorted(rest + [{"form": f, "repay": rep, "profit": got, "cash": cash, "usd": v}], key=lambda b: -b["usd"])[:2]
            else:
                kinds[why or "sim_negative"] = kinds.get(why or "sim_negative", 0) + 1
    return tops, kinds


def min_profit_for(profit, cost_usd, unit_usd):
    """本番の最低利益：見込みの半分と、ガス代の 1.5 倍の大きい方。見込みは超えない。unit_usd＝最小単位 1 つのドル。"""
    return max(1, min(profit, max(profit // 2, int(cost_usd * 1.5 / unit_usd) + 1 if unit_usd else profit)))


# 売値が金庫の値付けと大きく離れ、清算すると赤字になる担保（機会に数えない）。{中身: 確かめた日と根拠}。12-25 earner-fable-pc の提案を paper-judge が入れた（notes/proposals/2026-12-25-euler-eth-pmusd-bad-debt.md）
BAD_COLLATERAL = {"0xc0c17dd08263c16f6b64e772fb9b723bf1344ddf": "2026-12-25 pmUSD：Curve で 371.447 枚 → 96.22 crvUSD（金庫は 約 1 ドルと値付け）"}


def quotes(chain, st, p, now):
    """割れた人の担保ごとに、返せる量と受け取る量を聞く。引き出せない担保（金庫の現金が足りない）は外す → [{…}]（返せる量の多い順）。"""
    info = st["vaults"]
    raw = multi(chain, [(CHAINS[chain]["evc"], S_COLLS + pad(p["user"]))])[0]
    cs = [c.lower() for c in decode(["address[]"], raw)[0]] if len(raw) >= 64 else []
    if not cs:
        return [], "no_collateral"
    vault_info(chain, st, cs, now)
    r = multi(chain, [(p["vault"], S_CHECK + encode(["address"] * 3, [DRY_ADDR, p["user"], c])) for c in cs])
    ok = [(c, num(b), num(b, 1)) for c, b in zip(cs, r) if len(b) >= 64 and num(b) and num(b, 1) and info[c][0] != ZERO and info[c][0] not in BAD_COLLATERAL]
    if not ok:
        return [], "collateral_unsellable" if any(info[c][0] in BAD_COLLATERAL for c in cs) else "not_liquidatable"
    r = multi(chain, [x for c, _, y in ok for x in ((c, S_CONV + encode(["uint256"], [y])), (info[c][0], S_BAL + pad(c)))])
    out = []
    for i, (c, rep, y) in enumerate(ok):
        a, cash = r[2 * i], r[2 * i + 1]
        a, cash = num(a) if len(a) >= 32 else 0, num(cash) if len(cash) >= 32 else 0
        if a and cash:                                # 現金が足りない分だけ小さくする（0 なら引き出せない）
            out.append({**p, "coll": c, "casset": info[c][0], "debt": info[p["vault"]][0], "repay": rep if cash >= a else rep * cash // a * 99 // 100, "yield": a})
    return sorted(out, key=lambda q: -q["repay"]), None if out else "collateral_not_redeemable"


def evaluate(chain, st, res, p, now, px):
    """割れた人 1 人 → True（黒字）・False（試して駄目）・None（通信の失敗・価格の欠測で決められない）。"""
    row = {"chain": chain, "user": p["user"], "vault": p["vault"][:10], "hf": round(p["hf"], 5), "debt_usd": p["usd"] and round(p["usd"], 2)}
    res["candidates"].append(row)
    qs, why = quotes(chain, st, p, now)
    if not qs or not qs[0]["repay"]:
        row["result"] = why or "collateral_not_redeemable"
        fail(res, row["result"])
        return False
    res["opportunities"] += 1
    cands, kinds = [], {}
    for x in qs[:2]:
        bs, k = best_form(chain, st, x, now, px)
        kinds.update(k)
        cands += [(b, x) for b in bs]
    if not cands:
        row["result"] = max(kinds, key=kinds.get)
        # 何を売れず・どこで取り消されたか（12-25 paper-judge）
        row["tried"] = [{"coll": x["casset"], "debt": x["debt"], "repay": x["repay"], "reverts": dict(sorted(x.get("reverts", {}).items(), key=lambda t: -t[1])[:3])} for x in qs[:2]]
        fail(res, row["result"])
        return None if all(k.startswith("rpc_") for k in kinds) else False
    me = executor(chain)
    if not px.get(CHAINS[chain]["native"]):
        row["result"] = "price_unreliable"
        fail(res, "price_unreliable")
        return None
    price, top = int(rpc(chain, "eth_gasPrice", []), 16), None
    if price <= 0:                           # 12-29：ガス単価 0 を、ガス代 0 の黒字と数えない
        row["result"] = "price_unreliable"
        fail(res, "price_unreliable")
        return None
    for b, x in sorted(cands, key=lambda c: -c[0]["usd"])[:2]:      # 12-27：受け取りの多い 2 案のガスを見積もり、ガスを引いて多く残る方にする（前は多い方だけを見積もり、それが下限を割ると黒字の次点も捨てていた）
        try:
            tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(chain, x, b["repay"], b["form"], 1).hex()}
            gas, guess = int(rpc(chain, "eth_estimateGas", [tx, "latest", {DRY_ADDR: {"code": RUNTIME}}], 30), 16), 0
        except Exception:  # noqa: BLE001
            gas, guess = GAS_FALLBACK, 1
        cost = gas * price / E18 * px[CHAINS[chain]["native"]] + L1_USD
        if top is None or b["usd"] - cost > top[0]:
            top = (b["usd"] - cost, cost, gas, guess, b, x)
    net, cost, gas, guess, best, q = top
    if guess:
        row["gas_guess"] = 1
    row.update({"result": "sim_ok", "how": best["form"]["how"], "via": [x[1][:10] for x in best["form"]["route"]], "repay": best["repay"], "of": q["repay"], "profit": best["profit"],
                "cash": best["cash"][:10], "gas": gas, "gas_usd": round(cost, 5), "net_usd": round(net, 4)})
    if net < MIN_NET_USD:
        fail(res, "sim_negative" if net <= 0 else "dust_skipped")
        return False
    sent = 0
    if p["vault"] not in SEEDS[chain]:                # ログで初めて見た金庫は番地を確かめていない（だれでも作れる）。数えるだけで、依頼は出さない（12-25 paper-judge）
        row["unchecked_vault"] = 1
    elif me and CHAINS[chain]["send"]:
        sent = 1
        mp = min_profit_for(best["profit"], cost, usd(chain, best["cash"], 1, px))
        res.setdefault("intents", []).append({"chain": chain, "why": f"{chain} の Euler の清算 {p['user'][:10]} 純益 {net:.3f} ドル",
                                              "data": "0x" + run_data(chain, q, best["repay"], best["form"], mp, me).hex()})
    eps = st.setdefault("episodes", {})
    if p["user"] not in eps:                          # 同じ機会は 1 回だけ数える
        eps[p["user"]] = {"t": int(now), "block": res["heads"].get(chain), "net_usd": round(net, 4), "sent": sent}      # sent：依頼も出せたか（12-27。judge が勝ちに数える条件）
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 4)
    elif sent and not eps[p["user"]].get("sent", 1):
        eps[p["user"]].update({"block": res["heads"].get(chain), "sent": 1})
    return True


# ---------- ログ：借り手を足す・他人の清算と見比べる ----------

def scan(chain, st, res, head):
    tip = head - LOG_LAG
    st.setdefault("fwd", tip - 2000)
    if tip - st["fwd"] > 500_000:                     # 長く止まっていた時は、飛ばした数を残して先へ
        st["skipped"] = st.get("skipped", 0) + tip - 500_000 - st["fwd"]
        st["fwd"] = tip - 500_000
    addrs = [CHAINS[chain]["evc"], *sorted({*SEEDS[chain], *st["acc"].values()})]
    for _ in range(LOG_LOOPS):
        ch = st.get("chunk", LOG_CHUNK)
        frm, to = st["fwd"], min(tip, st["fwd"] + ch - 1)
        if frm > to:
            return
        try:
            logs = rpc(chain, "eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": addrs, "topics": [[T_CTRL, T_LIQ]]}], 20) or []
        except Exception as e:  # noqa: BLE001
            k = rpc_kind(e)
            fail(res, k, f"{chain}:logs:" + str(e)[:110])
            if k != "rpc_lag":
                st["chunk"] = max(MIN_CHUNK, ch // 2)
            return
        for lg in logs:
            t, d = lg["topics"], bytes.fromhex(lg["data"][2:])
            if t[0] == T_CTRL and len(t) >= 3 and lg["address"].lower() == CHAINS[chain]["evc"]:
                a, v = "0x" + t[1][-40:].lower(), "0x" + t[2][-40:].lower()
                if num(d):
                    st["acc"][a] = v
                    if a not in st.setdefault("hot", []):
                        st["hot"].append(a)
                elif st["acc"].get(a) == v:
                    del st["acc"][a]
            elif t[0] == T_LIQ and len(t) >= 3:
                judge(chain, st, res, lg, "0x" + t[1][-40:].lower(), "0x" + t[2][-40:].lower(), num(d, 1))
        st["fwd"], st["chunk"] = to + 1, min(LOG_CHUNK, ch * 2 if to - frm + 1 == ch else ch)


def judge(chain, st, res, lg, by, user, repay):
    """先に依頼を出せる試算をしていた → won_race、見張っていたのに出せていなかった → lost_race、見張りの外 → unknown。"""
    b, e = int(lg["blockNumber"], 16), st.get("episodes", {}).get(user)
    r = "won_race" if e and e.get("sent", 1) and (e.get("block") or MAX) < b else "lost_race" if user in st["acc"] else "unknown"      # 12-27：依頼を出せない黒字（番地を確かめていない金庫）は勝ちに数えない
    cum = st.setdefault("race", {"won_race": 0, "lost_race": 0, "unknown": 0})
    cum[r] += 1
    if r == "lost_race":
        fail(res, "race_lost")
    st["takes"] = (st.get("takes") or [])[-7:] + [{"block": b, "tx": lg["transactionHash"], "by": by, "user": user, "vault": lg["address"].lower()[:10], "repay": repay, "race": r}]
    st.get("episodes", {}).pop(user, None)


def one_chain(chain, st, now, px):
    """1 つのチェーンの 1 回分。ほかのチェーンの失敗に巻き込まれないように、結果は別に持つ。"""
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, "candidates": [], "heads": {}}
    try:
        seeds = {a: v for v, us in SEEDS[chain].items() for a in us}
        if "acc" not in st or st.get("seeds_n") != len(seeds):      # 種を足した版に替わった時は、動いている単位の一覧にも足す（前は最初の 1 回だけで、足しても効かなかった）
            st["acc"], st["seeds_n"] = {**seeds, **st.get("acc", {})}, len(seeds)
        head = res["heads"][chain] = int(rpc(chain, "eth_blockNumber", []), 16)
        if now - st.get("log_t", 0) >= LOG_EVERY_SEC:
            st["log_t"] = now
            scan(chain, st, res, head)
        every = now - st.get("full_t", 0) >= FULL_EVERY_SEC
        rows = read(chain, st, now, px, every)
        if every:
            st["full_t"] = now
            st["near"] = [{"chain": chain, "user": p["user"], "vault": p["vault"][:10], "hf": round(p["hf"], 5), "debt_usd": p["usd"] and round(p["usd"], 1)}
                          for p in sorted((p for p in rows if p["hf"] >= 1), key=lambda p: p["hf"])[:3]]
            st["n"] = len(rows)
        bad, wait = [p for p in rows if p["hf"] < 1], st.setdefault("wait", {})
        for u in [u for u in wait if every and u not in {p["user"] for p in bad}]:
            del wait[u]
        for u in [u for u, e in st.get("episodes", {}).items() if now - e["t"] > 6 * 3600]:
            del st["episodes"][u]
        todo = [p for p in bad if now >= wait.get(p["user"], 0)]
        # 12-29：黒字にならなかった人は列の後ろへ（割れたばかりの人は休まないので、取れない大口が枠の数だけ居ると、小さい人に順番が来なかった）
        tried = st["tried"] = {p["user"]: st["tried"][p["user"]] for p in bad if p["user"] in st.get("tried", {})}
        for p in sorted(todo, key=lambda p: (tried.get(p["user"], 0), -(p["usd"] or 0)))[:MAX_CAND]:
            try:
                good = evaluate(chain, st, res, p, now, px)
            except Exception as e:  # noqa: BLE001
                good = None
                fail(res, rpc_kind(e), f"{chain}:eval:" + str(e)[:110])
            if good:
                tried.pop(p["user"], None)
            else:
                tried[p["user"]] = now
            if not good and p["hf"] < FRESH_HF:
                wait[p["user"]] = now + (UNREAD_SEC if good is None else BACKOFF_SEC)
        st["bad"], st["err"] = len(bad), None
    except Exception as e:  # noqa: BLE001
        st["err"] = str(e)[:120]
        fail(res, rpc_kind(e), f"{chain}:" + str(e)[:120])
    return res


def step(state: dict) -> dict:
    now = time.time()
    out = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, "candidates": [], "heads": {}}
    px = prices(now, state)
    sts = state.setdefault("chains", {})
    for c in CHAINS:
        sts.setdefault(c, {})
    with ThreadPoolExecutor(len(CHAINS)) as ex:       # 遅い 1 つのチェーンが、ほかを待たせない
        got = list(ex.map(lambda c: one_chain(c, sts[c], now, px), CHAINS))
    for r in got:
        for k in ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step"):
            out[k] = round(out[k] + r[k], 4)
        for k, v in r["fail_kind"].items():
            out["fail_kind"][k] = out["fail_kind"].get(k, 0) + v
        out["candidates"] += r["candidates"]
        out["heads"].update(r["heads"])
        out["intents"] = out.get("intents", []) + r.get("intents", [])
        out["error_detail"] = (out.get("error_detail", []) + r.get("error_detail", []))[-10:]
    if not out["candidates"]:
        fail(out, "no_opportunity")
    out["chains"] = {c: {"n": s.get("n"), "bad": s.get("bad"), "err": s.get("err"), "fwd": s.get("fwd"), "chunk": s.get("chunk"), "race": s.get("race")} for c, s in sts.items()}
    out["nearest"] = sorted((x for s in sts.values() for x in s.get("near", [])), key=lambda x: x["hf"])[:8]
    out["last_takes"] = [{"chain": c, **t} for c, s in sts.items() for t in (s.get("takes") or [])[-2:]]
    out["sec"] = round(time.time() - now, 2)
    return out


# live/shared/Executor.sol を solc 0.8.24 --optimize --optimize-runs 200 でコンパイルした実行後のコード（owner の所だけ DRY_OWNER）
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"

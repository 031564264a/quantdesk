"""fb_liq_hyperlend_hyperevm：HyperEVM の HyperLend（Aave v3 型、プール 0x00A89d7a…1A8b）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：Fable（2026-12-17、定期の bot 作り）。実資金なし・送信なし・鍵なし。
まねた相手（wiki status/markets.json の hyperlend_hyperevm。12-17 の 24 時間で清算 2 件・清算者 2 人・プラスの合計 283.12 ドル・どちらも同じブロック。
数字はサーバーの u_liq_missed が受領書から出したもので、私はこの作業場からチェーンを読めていない）：
  1. 清算人 0xe2d4f0d56a7c87f5a5d4e22195a680032d9ee07b（送信者 0x84d5e280903e639a2886efc88403c93267916071、
     呼び先の契約 0x7a0ea1f770eef7e6e4d1233a76db16f797c872b5、関数 0x9038624a）。
     Morpho（HyperEVM、0x68e37de8d93d3496ae143f2e900490f6280c57cd）のフラッシュローン → liquidationCall（担保 0x9fdbda0a…3463・借入 0xb88339cb…630f、
     返済 1573.649671（6 桁））→ 集中流動性のプール 3 つ（0x10e8c38b…81f5・0xe7aea6b7…087e・0xa4abf3ed…f24e）に分けて担保を借入の資産に換金 → 返す。
     残りを 0x6c9a33e3…9285 で WHYPE に替えている。純益 +283.11 ドル。
     証拠の取引 0xf1ee11ded1ed937542b1b79e2bdb27682b5c7d8b65c5c53a7255804ebc4febd3（ブロック 54064689）。
     notes/earners/2026-12-17-hyperevm-hyperlend-0xe2d4f0d5.md・notes/earners/hyperevm-0x7a0ea1f7.md。
  2. 清算人 0x372f85418ef5afeb82918a56ed5627c21df3c244（関数 0xe64fa80b、フラッシュ無し、プール 0x1adb0221…ae07）。+0.0033 ドル。
     証拠の取引 0xbaca83ecec816d1b831ddbdaee6977be276f586010802f360c9267ba7a923b11。
重複なし：HyperLend の清算を試算する単位は無い（ds_scout_liq_hyper_world は観察だけ、u_liq_missed は取られた清算を数えるだけ、本番の liq_flash_l2 に hyperevm は無い）。
やること（1 回 = 60 秒ごと）：
  1. プールの getReservesList()・オラクル・各資産の aToken／借入トークンを読む（読めなければ fail_kind の market_config_bad で止まる）。
  2. 相手が換金に使ったプールの factory()・token0()・token1()・fee() を読み、同じ取引所（工場）と同じプールをルート探しに使う
     （HyperEVM の取引所のアドレスを私は確かめられないので、相手の証拠のプールからオンチェーンで引く）。
  3. Borrow・Repay・LiquidationCall のログで借り手を集める（新しい側へ進む＋古い側へ少しずつさかのぼる。相手が清算した借り手は最初から入れておく）。
  4. getUserAccountData で healthFactor < 1 の借り手を見つけ、借入が最大の資産・担保が最大の資産を選ぶ。
  5. AaveForkLiquidator（この単位の live の Contract.sol、未デプロイ。fb_liq_aavefork_arb と同じ中身）の実行後バイトコードを state override で
     仮のアドレスに置き、liquidate(...) を eth_call する。＝ 借りる（Morpho → プール自身の順。Balancer は置かない）→ liquidationCall → プール直で換金 → 返す。
     戻り値（借入の資産で数えた利益）を HyperLend のオラクル価格でドルにし、ガス代（見積もり × gasPrice）を引く。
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

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_hyperlend_hyperevm"
CHAIN = "hyperevm"
RELAY = "http://127.0.0.1:8545/paper/hyperevm"

# ---------- 市場ごとの設定（このクラウドの作業場からはチェーンを読めないので、起動のたびにオンチェーンで確かめる） ----------
POOL = "0x00A89d7a5A02160f20150EbEA7a2b5E4879A1A8b"       # HyperLend の貸し出しプール（markets.json の addr）
EARNER = "0xe2d4f0d56a7c87f5a5d4e22195a680032d9ee07b"
EARNER_CONTRACT = "0x7a0ea1f770eef7e6e4d1233a76db16f797c872b5"
EARNER2 = "0x372f85418ef5afeb82918a56ed5627c21df3c244"
EARNERS = (EARNER, EARNER_CONTRACT, EARNER2)
EVIDENCE_TX = "0xf1ee11ded1ed937542b1b79e2bdb27682b5c7d8b65c5c53a7255804ebc4febd3"
EVIDENCE_COLL = "0x9fdbda0a5e284c32744d2f17ee5c74b284993463"        # 相手の例の担保（8 桁の疑い、名前は未確認）
EVIDENCE_DEBT = "0xb88339cb7199b77e23db6e890353e22632ba630f"        # 相手 1 の例の借入（6 桁、ステーブルの疑い、名前は未確認）
EVIDENCE_DEBT2 = "0xb8ce59fc3717ada4c02eadf9682a9e934f625ebb"       # 相手 2 の例の借入（名前は未確認）
EVIDENCE_ASSETS = (EVIDENCE_COLL, EVIDENCE_DEBT, EVIDENCE_DEBT2)
# 相手が換金に使った集中流動性のプール（工場・通貨・手数料をここから読む。ルート探しで見つかるかも出す）
EVIDENCE_POOLS = ("0x10e8c38bf10f80316603011444d9a1ddc45781f5", "0xe7aea6b7d997016d4fbbbae0cf0ab4d02bca087e",
                  "0xa4abf3edc4c470675c2dfd01b7e23a81a89cf24e", "0x6c9a33e3b592c0d65b3ba59355d5be0d38259285",
                  "0x1adb022127b150559acd3aa8b02809cc001aae07")
# 前もって集めた借り手（12-23 02:44。依頼 earner-20261223-0147-hyperlend-borrowers1・2 の答えのうち読めた範囲の借入のログから。5 ドルより多く借りている人だけ、
# 借金の大きい順、合計 約 2,421 万ドル。頭の 0x は省く）。ログは一部の範囲しか読めていないので、さかのぼりは続ける
SEED_HEX = """
c6877a65349b0fa45cc61a267ee682c7abf2b369 555187752ef6d73758862b5d364aab362c996d0e 29b653ad9b1be2db4b1c0fa8eb102e665478dd73 c853e78877c758cc43ad152726cb593f03d23030
8f6406fe0e880c32a0b22c29b7f053327c3d902a b5c46131b4d8d13e4c0e476b9a2ea5b43945891e d87a9fc25130c68c3ea25437c34e0b9317cd7a3d 4461d605a73f4f0ea2d52b89c8b36ec78d7f56fd
98f192449406c4552ad6342bd8abee29a4a66951 6a64167f066117eae736226b3b132fa925169a35 7334e505c60a9d411bb53f635a7253b00f373c6b d32980db665c4099701fdb66960ecbca801e97f1
2f04ed87b5ac8b703565469311341b0b44e315d7 9c7035f6c578f0d0372155d23da1c9345e8c89d9 3af22be0e13429239a2bb6c60f70ecff6ebd5af3 db93342558502d4f522e774eac55d71bff8e6130
d79ac7813cb790acc6418c1190c84ea554aa90c7 932f2a74c526b2856ef19839059a0aed9ae340b7 0ee599e42affa99b42d1ce6db00810a3868165cb 9ec41932d4555000ad92bf2391643da1325a6723
6e726745b61c9c78b6259fc550f23490ce9f3a52 969b01dc2a6bd057c049d3ae94edbbe1c029d13e 7f0759cb20de8c7a996db6f6c12b33314d0379c3 56f582bf699802276acc5fa5720f6879d185a318
ad77adb339736e72d42ec3e9684989036d655120 07114a4b8e2b8b036913b09ede519bb1484cfced 7a85c9d9ae9b66cb0a641a4ceef5b05cde5514ae fa2632a4b0a90ec5adf9f79ab8c0e43fb2febc76
6658e8e8c4d2c4f8ef181e46704dc825c60bae2d 685feceec46dd4e5c9b5b726f5d7550fd0eda526 d42cbc05975e1403f2c234821f26f54cca60740c 031f72deb03c509af42624ddcd1f63fce5ecb220
2c00a44ea32544f66d7dccc349a792cc886504ed 3e4db2489cdc102db0da07a7ced836874d5fac35 28cbed10671f4a43d7b68efd4abc9b8e375e07c2 09cb98b8bbd3ede66d4b4db535b4a01b9d5039ea
e5319690d04e4afb6ec021f3f0e5213f114e25be fe82af4569830228dce4e75788452c213afec39b 2d81c7a2ca633703c7f171c460413ee590ff33e4 112f5c25d42e508a3b3b1d97cfdbcc8cae727c77
ccbd326a9ec75476f5ab396880bf9e890d8bdc6c 819e4edaa6fa372eac53a9c369658a0aa17fb66b 53c0a6df1bef66c7e9f239ef950bba203263016a 62016b340492521827fc3837571553227d54481d
4f2ff741b9b84512c57c9c9010896ac14de98ea1 19803ca64691aa2420188f2e0d34a85698bdbe7c bc15dad6f8325701502a10ff1919cd13981098c2 4c8f853b62e42272fad428322a22a847c65e6ffe
d60b302b1483b72d0df564ea806c847eec30649c ff8e0dcc6f84fa05cf644d29664eed7ec00699bc 5e1afb66766250c8062f0014e4309c7f8a611449 9800f669f13c4957c4e11f9c4ee2678dedf7929b
017bf999c55e6a72f7bed10dbd78e3c514ea2228 185542374ce5fc8bf8f215f5fc681370704fd124 0da8af128e39776cf0a10dfdb9f70fe3490094de a2ad6ceffb4f3709305e795fa5a7eff98fcc5034
5fd92ce96edceb1b2f03c4b303b2a7534173002d 0789c0f790dfad04f2144804a1701b0336847458 3a40ff52217d32bed12b60321b4b1a7eae612dc2 870dc279570833a8c5a72fc7972681db9a96cfb7
b6290348c15f6812348e27a9c5a4d435f5fc952c 5b47465ba99cf18c5fe3174a5fedfbda0ac56a4e f4785c1ff1907740f82757c8445afb4e28650fe3 ec1de9993ab682fe77f6f09b69d15b1a00e16718
095c938780605911df64dc66342c3260989e68a9 9f25248e8465a4a5106948615c6db2ed1e1b9052 4a61e902ba4c2a2557076ad084ed2248911a45f7 ed902979f69ac1b0b9061b77db75fc5bbd0c2d65
891140a93bef082312952b48479a853e90952fc2 f1cc2f3047cd31edad0b35de19b45830d2a4e281 e50c9c15750daf945178d4ee1f27dc13ecb74f1d d278c0e97c27042ec6769f184da5cdcf9a77527f
c3d75a60bd04a6b869e0f075b2423b042ff1367f 819078464ffc4aaa2e00c729974f056469ead2ff 9654b0ec15b3ed6959d352fc2f7d724c1337d369 a0771999ab6b20f50248504f89c0cf2627a3ccb3
5c2501c336edbb2205d38b4ef1ae38815a0c997c ef87ab4c68842e48e7d7b1874d004ab33ca984ec ce5a88cbd0ac3c8560c213956c55ad66c46584f6 831e4ecf60dd9727d30c3610fa15ad52fa1ff54f
8edb74ad1d21cc5ec1390f1f35a9e89e9de3e0c9 240705c4d62cb97a511591c38e90060994707b31 3bf053ca188be60e801fd9912118fa99979e7304 f3d37d7fa66fe6c289c8f45429c5f5614400fac4
5a1f79bb9adb7ccc69fbed3534ed7f988e73a4d0 b6a9dd6f583c1a5bc9813b533087e0c7ddd6073a 5c70e5c5d26ec4d3edf7419a5211a291a175452f 11c3505723ecb4ee357a11d50381546491adc4c2
4dccb4444a0a804b778ddac22dc21b4fd0fe1a0d b2df11f2f0fc4d5953154510583d85af51d42391 b0720a40d6335df0ac90ff9e4b755217632ca78c dbf2a43a9f324f3b97d7dd1b4e57b64c9c5e41b5
6f0e13e24b982af0bb8f6716d2d46126ee668daf 0cb77fad733bf16b0396ad49b0f4923a6c62e68a b4fe92fb47ff28f84956907da9a9f7241a53eda1 cee8632651a7642a9cdc8dec2e60414c01815492
cc2cc53baa6bffbfea9012855a50b39640fac575 3af849172d1e12c3d91e70197568b929c42fc1d7 f8292271bcd97bc8c6aff146a2a93f05946e4b6d bddc58cb34b72e9c6462330a8d0d454998c68997
1b09a293810548a8c5250047f199bc3922ee3afa 30f840a8c3b87353be224dea6afecae0ae62b9ae 58d2f57b70bf39e2f30d3d313e8005eb1b72696d bcf7e5a4471dcd90268858ddb020359f06ff07b0
a567027c7a7a5f3b2e2e58de823cef0c3d5e1e1f b48e45c76e7442d9944790085399e26b7d89b1ed 49c722ae327ecd47aa96e337eedfd246540d323e b2403d903ce1284739c63547c89573985d869df0
56316006967de3024eb91ad219114c193bdb6a7b 21631f6fd0b8c3bf02d889bacea679fca93cd555 4c0d9bff934e53cca53d98c187d0f6b29eecfd64 4d096e004cc91cfea56bdd7b469a44dfbc0e125f
9730299b10a30bdbaf81815c99b4657c685314ab 45208d45aac44e209955e5aca7150602653a7d84 98b74656278967f2d668ae108e1b7d6764e4226e 24d337865e9bff6c8b65397b3c1f61fb78b1f1e3
d6fec0e2be6829a5ab47c10998fab105c4213cec b80ec0b99aa1b15682bc72f2e62a9e9732f82c60 8d0569cab4e153e7475adb8a3d5c9fa984a8b1ea fdefe01a150408504e7f3c98330c9919c6df546c
eeb2246a23f25f18ef964ef9f5ac72c9bcb061ad 04d4ffc796a9b9244ccd00459fe2785880dcf399 943fad332d266b1b8a9eb56aa62fc8ccd3a2bd19 97e51dbcd71a7389a358bebf801a154d0e21ba9b
ee6fc8b280a683b40223112a24d0974b4a28c2c2 6290c4d5124876774f6aa1339f08952d91330f3b 54fd0462b48f4758331357239546a799294f0b7c 1679b6dcdb6082e93108e134d1cda3ecdde5adf3
32ad21f5424983ae30f212bcdd7ade901ea2a7e0 78933f0a5bdea6789c0fc186262095a016d26ab7 a8935dbd78eff54d29088dc01d4b3b08cf3baeda 8db292ded6f5b07295e23c79d86e3a5a9d8cc84c
deba3b7c220a8222ec46feb23fcec3683767d62a d1f8892a2bd39093e84b443802aef8478955e623 26b4e77c4fe3477ad2d693cdfacf3407031d3177 68594e053f9d04028bae834b2c8e16688ad24ae2
1fa7fae9e5c3c60025b0f8ea3d17aed33f683614 a67a10e4233267f3dd87577662fd227e6786f7bd 4ba128ca7621c0ccad21cf806e855e3f5e6ee904 f3da4113317fef9e3eb5312c5ee271f87349b122
57483789d0ce689db6382eec0a96cb46c3b8e835 fd2ba2ebee573704253a81abf8165d98ca9ec2ba 6ed55a315dbc0005c3bdd54ccda626d380fee332 e1ef72789b3f21394d23ac459f2beecf1bafaab2
860b993b0d93da957013de7a93f1eb5467c57549 3ac4b9435372ce8ec8e8ae0d5057c9ce1956750c ff8e9a7e6e8a4991122c90d2cce3fab386d2e25b db4fdc779f08f5431ed5ee2dedf8b95928f5498f
5aae9ddccd777877babcfb435fa2dc1922069e60 0cf39eee0f2474c8df68556d74aac106f16e5560 017e663fa6990c57af5ecb268dca2beeded085be 10b7e3cf853920c2811998c7d1b007fccfc1aa72
4ac394ba7d2bf7d231be85954f2a2c72e531362b 716a136fcd52c5cd2d47291743b809b63f32ce2c
"""
SEED_USERS = ("0x483a92443e4f2d6d67e4bc1a2d91e8c9eed01c17", "0x05f86eeea03f4137338d2812062f5d96212979f0",   # 相手が清算した借り手
              *("0x" + u for u in SEED_HEX.split()))
MORPHO = "0x68e37de8d93d3496ae143f2e900490f6280c57cd"     # Morpho Blue（HyperEVM）。相手 1 の証拠の取引の貸し手から写した。flashLoan は手数料なし（src 0）
ZERO = "0x" + "0" * 40
VAULT = ZERO                                              # Balancer v2 の Vault は置かない（HyperEVM にあるか確かめられない。src 1 は使わない）
SRCS = (0, 2)                                             # 試す順（0 = Morpho、2 = プール自身の flashLoanSimple）
WNATIVE = "0x5555555555555555555555555555555555555555"    # WHYPE（markets.json の native）
STABLES = ()                                              # ステーブルのアドレスを確かめられないので置かない（基準通貨はオラクルの BASE_CURRENCY_UNIT が 8 桁ならドル）
MIDS = (WNATIVE, EVIDENCE_DEBT, EVIDENCE_DEBT2)           # 2 段のルートの中継に使う通貨
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ()                                         # 起動時に相手のプールの factory() から引く（state["venues"]）
V3_FEES = (100, 500, 3000, 10000)                         # これに相手のプールの fee() を足す
V2_FACTORIES = ()
MAX_FACTORIES = 4
NATIVE_USD_FALLBACK = 0.0    # オラクルにネイティブの価格が無いときの値（0 = 価格なしとして数えない）
NATIVE_MIN_USD = 0.2
L1_FEE_USD = 0.0             # HyperEVM は L1 に載せる分が無い
LOG_CHUNK = 1000             # 1 回の eth_getLogs の幅（断られたら半分にする）
BACK_MAX = 20_000_000        # さかのぼる上限（1 秒 1 ブロックとして約 230 日。12-23：前は 260 万＝30 日で、他人が清算した 3 件は 3 件とも知らない借り手だった）

DRY_ADDR = "0x00000000000000000000000000000000000fb2a9"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 125
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 3            # 中継の hyperevm は公開ノード 1 本（1 秒に 1 回）。読む回数を抑える
BACK_CHUNKS = 6            # HEAVY_BUDGET_SEC で切り上げる
CHUNK_UP_OK = 40          # 続けて 40 回読めたら幅を倍に戻す（前は一度縮むと 125 のまま戻らなかった。bsc_cb06 の P136 と同じ）
FWD_START = 2000
MAX_BORROWERS = 12000     # 12-23：1,500 → 12,000。毎回読むのは割れそうな人だけにした（前は全員を読んで 1 回 約 8 秒、最近の 1,500 人しか残らなかった）
HEAVY_SEC = 20            # さかのぼりと、順ぐりの読み直しは 20 秒に 1 回
HEAVY_BUDGET_SEC = 5      # さかのぼりに使う時間の上限（1 回）
SWEEP_CHUNKS = 4          # 重い回に順に読む人数 ÷ MC_CHUNK
HOT_HF = 1.10             # これより低い人を毎回読む
HOT_N = 450
MC_CHUNK = 150
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 6
SIZES = ((1, 1), (1, 2), (1, 10))   # 返済額：借入の全部（上限を超えた分はプールが切り詰める）・半分・1 割
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない（相手 2 の例は返済 5 セントで +0.003 ドル。まねる額ではない）
STEP_BUDGET_SEC = 40
SKIP_DUST_SEC = 6 * 3600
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
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + ([override] if override else []))[2:])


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
    # 12-19 18:50 paper-judge：hyperevm の提供元は重い logs を「execution aborted (timeout = 5s)」で断る。
    # rpc_denied に数えて幅を狭めず、古い側が進まなかった（fb_liq_morpho_hyperevm と同じ扱いにする）
    if "beyond current head" in m:        # 「block range extends beyond current head」。範囲が広いのではなく、提供元が遅れているだけ（12-23：幅が 125 に縮んだ原因）
        return "rpc_lag"
    if "range" in m or "execution aborted" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m) or "limit" in m:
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
    """未デプロイの契約を仮のアドレスに置く state override（owner・pool・morpho・vault は slot 0〜3）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(POOL),
                                                      slot(2): word(MORPHO), slot(3): word(VAULT)}}}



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
    """相手が換金に使ったプールから、工場（取引所）・通貨の組・手数料を読む。→ {"factories", "fees", "pools": {"a|b": [pool]}}
    読めなかったプールは飛ばす（何も読めなければルートは見つからず sim_revert_route になる）。"""
    v = state.get("venues")
    if v and now - v.get("t", 0) < VENUES_TTL:
        return v
    calls = []
    for p in EVIDENCE_POOLS:
        calls += [(p, S_FACTORY), (p, S_TOKEN0), (p, S_TOKEN1), (p, S_FEE)]
    res = multicall(calls)
    facs, fees, pools = [], list(V3_FEES), {}
    for i, p in enumerate(EVIDENCE_POOLS):
        (okf, rf), (ok0, r0), (ok1, r1), (oke, re_) = res[4 * i:4 * i + 4]
        if not (ok0 and ok1 and len(r0) >= 32 and len(r1) >= 32):
            continue
        t0, t1 = word_addr(r0[:32]), word_addr(r1[:32])
        if t0 == ZERO or t1 == ZERO or t0 == t1:
            continue
        pools.setdefault(pair_key(t0, t1), []).append(p)
        if okf and len(rf) >= 32 and word_addr(rf[:32]) != ZERO and word_addr(rf[:32]) not in facs:
            facs.append(word_addr(rf[:32]))
        if oke and len(re_) >= 32 and 0 < word_int(re_) < 1_000_000 and word_int(re_) not in fees:
            fees.append(word_int(re_))
    v = {"t": now, "factories": facs[:MAX_FACTORIES], "fees": fees[:8], "pools": pools}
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
    for fac in V2_FACTORIES:
        out.append((fac, S_PAIR + ab, 3))
    return out


def direct_pools(a, b, venues=None):
    """a と b の直のプール [(pool, kind)]。b の残高が多い順（深いプールから試す）。相手が使ったプールは必ず候補に入れる。"""
    seen, out = set(), []
    for p in (venues or {}).get("pools", {}).get(pair_key(a, b), []):
        seen.add(p)
        out.append((p, 0))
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
    r = find_routes(coll, debt, load_venues(state, now))
    state["routes"][key] = {"t": now, "r": r}
    return r


# ---------- 市場・借り手 ----------

def reserve_tokens(ret):
    """getReserveData の戻り値 → (aToken, stableDebt, variableDebt)。v3 は 8 番目の語が id（小さい数）、v2 は aToken。"""
    if len(ret) < 32 * 11:
        return None
    i = 8 if word_int(ret, 7) < 2 ** 16 else 7
    return word_addr(ret[32 * i:32 * i + 32]), word_addr(ret[32 * (i + 1):32 * (i + 2)]), word_addr(ret[32 * (i + 2):32 * (i + 3)])


def load_market(state, now):
    """プールから資産・オラクル・aToken／借入トークンを読む。読めなければ ValueError("market_config_bad")。"""
    if state.get("reserves") and now - state.get("market_t", 0) < MARKET_TTL:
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
    unit = word_int(res[0][1]) if res[0][0] and len(res[0][1]) >= 32 else 10 ** 18
    n = len(assets)
    reserves = {}
    for i, a in enumerate(assets):
        okr, rr = res[1 + i]
        okd, rd = res[1 + n + i]
        toks = reserve_tokens(rr) if okr else None
        if not toks or not okd or len(rd) < 32 or toks[0] == ZERO:
            continue
        reserves[a] = {"a": toks[0], "s": toks[1], "v": toks[2], "dec": word_int(rd)}
    if not reserves or oracle == ZERO or unit <= 0:
        raise ValueError("market_config_bad")
    state.update({"reserves": reserves, "oracle": oracle, "unit": unit, "market_t": now})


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


def heavy_due(state):
    """重い読み取り（さかのぼり・順ぐりの読み直し）をしてよい回か。1 回の step に 1 度だけ呼ぶ。"""
    now = time.time()
    state["heavy"] = now - state.get("heavy_t", 0) >= HEAVY_SEC
    if state["heavy"]:
        state["heavy_t"] = now
    return state["heavy"]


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
    if state.get("back_max") != BACK_MAX:         # 上限を広げたら、続きからさらに古い側へ
        state["back_floor"] = max(0, min(state["back_floor"], tip - BACK_MAX))
        state["back_max"] = BACK_MAX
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
    bs = list(dict.fromkeys(hot + todo))
    seen.update(read_accounts(bs))
    live = [v for v in seen.values() if v]
    unit = state.get("unit") or 1
    res.update({"hot": len(hot), "accounts_known": len(seen), "with_debt": len(live), "debt_total_usd": round(sum(v[0] for v in live) / unit),
                "heavy": state.get("heavy", True)})
    return sorted(((b, seen[b][0], seen[b][1]) for b in bs if seen.get(b) and 0 < seen[b][1] < 10 ** 18), key=lambda x: -x[1])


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
    res = multicall(calls)
    pos = {}
    for (a, k), (ok, ret) in zip(idx, res):
        v = word_int(ret) if ok and len(ret) >= 32 else 0
        p = pos.setdefault(a, {"asset": a, "dec": rs[a]["dec"], "coll": 0, "debt": 0})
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
        base_usd, native_usd = base_and_native(prices, state["unit"])
        gas_price = int(rpc("eth_gasPrice", []), 16)
    cands, revert_detail, positive_now = [], {}, 0
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in bad_set}
    state["skip"] = skip
    todo = [x for x in bad if x[0] not in skip][:MAX_CANDIDATES]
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
        if pair["debt_usd"] < MIN_DEBT_USD:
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
    by = state.get("liquidators", {})
    found = {h[0].lower() for c in state.get("routes", {}).values() for r in c["r"] for h in r}
    res.update({
        "head": head, "reserves": len(state["reserves"]), "base_unit": str(state["unit"]),
        "borrowers": len(state.get("borrowers", {})), "unhealthy_accounts": len(bad), "skipped_accounts": len(bad) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "evidence_assets_listed": [a for a in EVIDENCE_ASSETS if a in state["reserves"]],
        "evidence_pools_found": [p for p in EVIDENCE_POOLS if p in found],
        "venue_factories": (state.get("venues") or {}).get("factories", []),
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


# AaveForkLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061009b575f3560e01c8063c5f40d4d11610063578063c5f40d4d1461012c578063d8fbc8331461014d578063f04f270714610160578063fa461e3314610173578063fbfa77cf14610186575f80fd5b806316f0115b1461009f5780631b11d0ff146100cf57806331f57072146100f25780637a4e4ecf146101075780638da5cb5b1461011a575b5f80fd5b6001546100b2906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100e26100dd366004611345565b610199565b60405190151581526020016100c6565b6101056101003660046113bc565b610297565b005b610105610115366004611404565b610334565b5f546100b2906001600160a01b031681565b61013f61013a36600461143c565b610379565b6040519081526020016100c6565b6002546100b2906001600160a01b031681565b61010561016e36600461166f565b610868565b610105610181366004611771565b610983565b6003546100b2906001600160a01b031681565b6001545f906001600160a01b0316331415806101be57506001600160a01b0384163014155b806101cc5750600454600114155b156101ea57604051630d84beff60e31b815260040160405180910390fd5b5f610234876101f988826117d4565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a0392505050565b9050876001600160a01b0316816001600160a01b03161461026857604051630d84beff60e31b815260040160405180910390fd5b6001546102899089906001600160a01b0316610284898b6117d4565b610c3f565b506001979650505050505050565b6002546001600160a01b0316331415806102b45750600454600114155b156102d257604051630d84beff60e31b815260040160405180910390fd5b5f610313848585858080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a0392505050565b60025490915061032e9082906001600160a01b031686610c3f565b50505050565b5f546001600160a01b0316331461035e576040516330cd747160e01b815260040160405180910390fd5b5f546103759083906001600160a01b031683610e12565b5050565b5f80546001600160a01b031633146103a4576040516330cd747160e01b815260040160405180910390fd5b600454156103c557604051633ef3337560e01b815260040160405180910390fd5b60038311156103e75760405163c4c321d160e01b815260040160405180910390fd5b821561043b576001600160a01b03871684846104046001826117ed565b81811061041357610413611800565b905060600201604001602081019061042b9190611814565b6001600160a01b03161415610452565b866001600160a01b0316886001600160a01b031614155b156104705760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038916906370a0823190602401602060405180830381865afa1580156104bd573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104e19190611836565b90505f89898988886040516020016104fd95949392919061184d565b60405160208183030381529060405290508a60ff165f036105a7576002546001600160a01b031661054157604051637bbdd1c960e01b815260040160405180910390fd5b60025460405163701195a160e11b81526001600160a01b039091169063e0232b4290610575908c908b908690600401611936565b5f604051808303815f87803b15801561058c575f80fd5b505af115801561059e573d5f803e3d5ffd5b50505050610735565b8a60ff166001036106d9576003546001600160a01b03166105db57604051637bbdd1c960e01b815260040160405180910390fd5b6040805160018082528183019092525f916020808301908036833750506040805160018082528183019092529293505f929150602080830190803683370190505090508a825f8151811061063157610631611800565b60200260200101906001600160a01b031690816001600160a01b03168152505088815f8151811061066457610664611800565b6020908102919091010152600354604051632e1c224f60e11b81526001600160a01b0390911690635c38449e906106a5903090869086908990600401611965565b5f604051808303815f87803b1580156106bc575f80fd5b505af11580156106ce573d5f803e3d5ffd5b505050505050610735565b8a60ff1660020361071c576001546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c906105759030908d908c9087905f90600401611a0a565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038b16906370a0823190602401602060405180830381865afa158015610779573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061079d9190611836565b90508281116107ac575f6107b6565b6107b683826117ed565b9350848410156107e85760405163c7cdcdad60e01b815260048101859052602481018690526044015b60405180910390fd5b5f6004558015610809575f54610809908b906001600160a01b031683610e12565b604080516001600160a01b038d811682528c81166020830152918101869052908a16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a250505098975050505050505050565b6003546001600160a01b0316331415806108855750600454600114155b8061089257508351600114155b156108b057604051630d84beff60e31b815260040160405180910390fd5b5f825f815181106108c3576108c3611800565b6020026020010151845f815181106108dd576108dd611800565b60200260200101516108ef91906117d4565b90505f610916855f8151811061090757610907611800565b60200260200101518385610a03565b9050855f8151811061092a5761092a611800565b60200260200101516001600160a01b0316816001600160a01b03161461096357604051630d84beff60e31b815260040160405180910390fd5b60035461097b9082906001600160a01b031684610e12565b505050505050565b6005546001600160a01b0316331415806109a657506005546001600160a01b0316155b806109b45750600454600114155b156109d257604051630d84beff60e31b815260040160405180910390fd5b5f8085136109e057836109e2565b845b6006549091506109fc906001600160a01b03163383610e12565b5050505050565b5f805f606084806020019051810190610a1c9190611a52565b6001549297509295509350909150610a3f9085906001600160a01b031689610c3f565b60015460405162a718a960e01b81526001600160a01b03858116600483015286811660248301528481166044830152606482018a90525f60848301529091169062a718a99060a4015f604051808303815f87803b158015610a9e575f80fd5b505af1158015610ab0573d5f803e3d5ffd5b5050600154610acc92508691506001600160a01b03165f610c3f565b805115610b9f576040516370a0823160e01b815230600482015283905f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610b19573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b3d9190611836565b90505f5b8351811015610b9b57610b6e848281518110610b5f57610b5f611800565b60200260200101518484610ed7565b9150838181518110610b8257610b82611800565b6020908102919091010151604001519250600101610b41565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610be3573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c079190611836565b905086811015610c345760405163ba0e3cc360e01b815260048101829052602481018890526044016107df565b505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610c9891611b61565b5f604051808303815f865af19150503d805f8114610cd1576040519150601f19603f3d011682016040523d82523d5f602084013e610cd6565b606091505b5091509150811580610d045750805115801590610d04575080806020019051810190610d029190611b7c565b155b15610d2257604051631fa04fcd60e11b815260040160405180910390fd5b825f03610d30575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610d879190611b61565b5f604051808303815f865af19150503d805f8114610dc0576040519150601f19603f3d011682016040523d82523d5f602084013e610dc5565b606091505b509092509050811580610df45750805115801590610df4575080806020019051810190610df29190611b7c565b155b156109fc57604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610e6d9190611b61565b5f604051808303815f865af19150503d805f8114610ea6576040519150601f19603f3d011682016040523d82523d5f602084013e610eab565b606091505b5091509150811580610df45750805115801590610df4575080806020019051810190610df29190611b7c565b5f811580610efa5750826001600160a01b031684604001516001600160a01b0316145b15610f185760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610f60573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f849190611836565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f036110c0578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb083083878161100b5773fffd8963efd1fc6a506488495d951d5263988d25611012565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015611079573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061109d9190611b9b565b5050600580546001600160a01b0319908116909155600680549091169055611269565b856020015160ff16600303611250575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015611110573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111349190611bd8565b50915091505f808461115957826001600160701b0316846001600160701b031661116e565b836001600160701b0316836001600160701b03165b90925090505f611180896103e5611c24565b90508061118f846103e8611c24565b61119991906117d4565b6111a38383611c24565b6111ad9190611c3b565b97506111bd8a8c5f01518b610e12565b5f80876111cb57895f6111ce565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b15801561122e575f80fd5b505af1158015611240573d5f803e3d5ffd5b5050505050505050505050611269565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa1580156112b1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112d59190611836565b6112df91906117ed565b9695505050505050565b6001600160a01b03811681146112fd575f80fd5b50565b5f8083601f840112611310575f80fd5b50813567ffffffffffffffff811115611327575f80fd5b60208301915083602082850101111561133e575f80fd5b9250929050565b5f805f805f8060a0878903121561135a575f80fd5b8635611365816112e9565b955060208701359450604087013593506060870135611383816112e9565b9250608087013567ffffffffffffffff81111561139e575f80fd5b6113aa89828a01611300565b979a9699509497509295939492505050565b5f805f604084860312156113ce575f80fd5b83359250602084013567ffffffffffffffff8111156113eb575f80fd5b6113f786828701611300565b9497909650939450505050565b5f8060408385031215611415575f80fd5b8235611420816112e9565b946020939093013593505050565b60ff811681146112fd575f80fd5b5f805f805f805f8060e0898b031215611453575f80fd5b883561145e8161142e565b9750602089013561146e816112e9565b9650604089013561147e816112e9565b9550606089013561148e816112e9565b94506080890135935060a089013567ffffffffffffffff808211156114b1575f80fd5b818b0191508b601f8301126114c4575f80fd5b8135818111156114d2575f80fd5b8c60206060830285010111156114e6575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff8111828210171561153d5761153d611506565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561156c5761156c611506565b604052919050565b5f67ffffffffffffffff82111561158d5761158d611506565b5060051b60200190565b5f82601f8301126115a6575f80fd5b813560206115bb6115b683611574565b611543565b8083825260208201915060208460051b8701019350868411156115dc575f80fd5b602086015b848110156115f857803583529183019183016115e1565b509695505050505050565b5f82601f830112611612575f80fd5b813567ffffffffffffffff81111561162c5761162c611506565b61163f601f8201601f1916602001611543565b818152846020838601011115611653575f80fd5b816020850160208301375f918101602001919091529392505050565b5f805f8060808587031215611682575f80fd5b843567ffffffffffffffff80821115611699575f80fd5b818701915087601f8301126116ac575f80fd5b813560206116bc6115b683611574565b82815260059290921b8401810191818101908b8411156116da575f80fd5b948201945b838610156117015785356116f2816112e9565b825294820194908201906116df565b98505088013592505080821115611716575f80fd5b61172288838901611597565b94506040870135915080821115611737575f80fd5b61174388838901611597565b93506060870135915080821115611758575f80fd5b5061176587828801611603565b91505092959194509250565b5f805f8060608587031215611784575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156117a8575f80fd5b6117b487828801611300565b95989497509550505050565b634e487b7160e01b5f52601160045260245ffd5b808201808211156117e7576117e76117c0565b92915050565b818103818111156117e7576117e76117c0565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611824575f80fd5b813561182f816112e9565b9392505050565b5f60208284031215611846575f80fd5b5051919050565b5f6080820160018060a01b03808916845260208189166020860152604082891660408701526060608060608801528488865260a0880190508995505f5b898110156118d857863561189d816112e9565b86168252868501356118ae8161142e565b60ff1682860152868401356118c2816112e9565b861682850152958201959082019060010161188a565b509c9b505050505050505050505050565b5f5b838110156119035781810151838201526020016118eb565b50505f910152565b5f81518084526119228160208601602086016118e9565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f61195c606083018461190b565b95945050505050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b818110156119b2578551851683529483019491830191600101611994565b505085810360408701528751808252908201935091508087015f5b838110156119e9578151855293820193908201906001016119cd565b5050505082810360608401526119ff818561190b565b979650505050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611a3c9083018561190b565b905061ffff831660808301529695505050505050565b5f805f8060808587031215611a65575f80fd5b8451611a70816112e9565b80945050602080860151611a83816112e9565b80945050604080870151611a96816112e9565b8094505060608088015167ffffffffffffffff811115611ab4575f80fd5b8801601f81018a13611ac4575f80fd5b8051611ad26115b682611574565b81815260609091028201850190858101908c831115611aef575f80fd5b928601925b82841015611b505784848e031215611b0a575f80fd5b611b1261151a565b8451611b1d816112e9565b815284880151611b2c8161142e565b8189015284870151611b3d816112e9565b8188015282529284019290860190611af4565b999c989b5096995050505050505050565b5f8251611b728184602087016118e9565b9190910192915050565b5f60208284031215611b8c575f80fd5b8151801515811461182f575f80fd5b5f8060408385031215611bac575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611bd3575f80fd5b919050565b5f805f60608486031215611bea575f80fd5b611bf384611bbd565b9250611c0160208501611bbd565b9150604084015163ffffffff81168114611c19575f80fd5b809150509250925092565b80820281158282048414176117e7576117e76117c0565b5f82611c5557634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220a4c0522d5521dc1f6d77aa43300e96be7cba43b8977a40a54eedd30637d0b77264736f6c63430008180033"

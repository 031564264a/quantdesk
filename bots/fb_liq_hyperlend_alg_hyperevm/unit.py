"""fb_liq_hyperlend_alg_hyperevm：HyperEVM の HyperLend（Aave v3 型、プール 0x00A89d7a…1A8b）の清算で、Algebra 型の売り場（呼び戻しの名前が algebraSwapCallback）でも担保を売る paper の単位。

作り手：builder-pc（2026-12-23）。実資金なし・送信なし・鍵なし。fb_liq_hyperlend_hyperevm（12-23 01:30 の版）の写し。元の単位は本番で動いているので触らない。
まねた相手（どれも 12-23 に受領書を読み直した）：
  1. 清算人 0xe2d4f0d56a7c87f5a5d4e22195a680032d9ee07b（送信者 0x84d5e280903e639a2886efc88403c93267916071、呼び先の契約 0x7a0ea1f770eef7e6e4d1233a76db16f797c872b5、関数 0x9038624a）。
     Morpho（0x68e37de8d93d3496ae143f2e900490f6280c57cd）のフラッシュ → liquidationCall（担保 UBTC・借入 USDC、返済 1573.649671）→ UBTC の 2 割を Algebra 型の
     0x10e8c38b…81f5、残りを 0xe7aea6b7…087e・0xa4abf3ed…f24e で売る → 返す → 残りを WHYPE に替え、4.453634 HYPE を受け取った。
     証拠の取引 0xf1ee11ded1ed937542b1b79e2bdb27682b5c7d8b65c5c53a7255804ebc4febd3（ブロック 54064689、順番 0、ガス 1,084,816）。
  2. 同じ呼び先の契約（清算人 0x982162d8ecce06414d21c5506ae0874210dfb238・0x56d2e869386acae214939d6cef118688d07b5b3b）の 12-05 の清算。Algebra 型の売り場で換金：
     0xf5927007dfffed6d5598de498062a25ece249708d9c637f70693f13404f85cd6（UBTC → WHYPE → USDT0、0xaad2e0b0…9bc0。返済 1,641.8 ドル）、
     0xd5825953b208abb565d7521459e958f70c7a5181f4d5a13ce30d7be6bebc6b14（WHYPE → USDC、0x65818645…a5e9。返済 996 ドル）、
     0xdfa09962ebd2d9abea94b947ed9f55b3f9475d1562100a33b16615bc19b776e7（USDT0 → USDC、0x613bc619…e54b。返済 193 ドル）。
元の単位との違い（notes/fb/2026-12-23-0445-hyperlend-algebra.md に前後の数字）：
  1. 契約に algebraSwapCallback を足した（中身は uniswapV3SwapCallback と同じ）。元の契約は Algebra 型の売り場では必ず取り消しになる。
  2. Algebra の工場 2 つ（相手の売り場の factory() から引く）を poolByPair で引き、売り道に入れる。
  3. 売り道は、試算の前に Quoter（contracts/Quoter.sol、デプロイしない）で全部の道を 1 回の eth_call にまとめて見積もり、良い道だけを本番と同じ取引で試算する。
  4. 重なりを防ぐ：ONLY_BETTER の間は、Algebra の道が元の契約で使える道より MIN_GAIN_USD 以上多く残るときだけ、機会に数えて依頼を出す（元の単位に任せる分は left_to_other に数える）。
     元の単位を止めるときに ONLY_BETTER を False にすると、全部の機会を受け持つ。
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
NAME = "fb_liq_hyperlend_alg_hyperevm"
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
                  "0x1adb022127b150559acd3aa8b02809cc001aae07",
                  # 12-05 の清算 23 件（返済 100 ドル超）の受領書にあった売り場。0xaad2e0b0・0x65818645・0x613bc619 が Algebra 型
                  "0xaf80230eb13222db743c21762f65a046bb5f5437", "0x0d6ecb912b6ee160e95bc198b618acc1bcb92525",
                  "0xaad2e0b0ff0a4124f2d8e5bb9f0809a79b389bc0", "0x65818645f86f5019680ad79ba7606943d672a5e9",
                  "0x613bc619741354a6171692b04228c9640373e54b", "0xc477f349f2912e034eac45bc41ec1f643580db2e",
                  "0xbd19e19e4b70eb7f248695a42208bc1edbbfb57d", "0x94291bea4c3ac9dbe81615083bb9a028722eebec")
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
UETH, KHYPE = "0xbe6727b535545c67d5caa73dea54865b92cf7907", "0xfd739d4e423301ce9385c1fb8850539d657c296d"
USOL, WSTHYPE = "0x068f321fa8fb9f0d135f290ef6a3e2813e1c8a29", "0x94e8396e0869c9f2200760af0621afd240e1cf38"     # symbol() で確かめた（12-23）
# 12-05 の清算と、いま健全度 1.25 未満の借り手（12-23）に出てきた組
WARM_PAIRS = tuple((c, d) for d in (EVIDENCE_DEBT, WNATIVE, EVIDENCE_DEBT2) for c in (EVIDENCE_COLL, UETH, KHYPE, WNATIVE, WSTHYPE, USOL) if c != d)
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

DRY_ADDR = "0x00000000000000000000000000000000000fb2ab"    # 仮の置き場所（契約は未デプロイ）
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
MAX_ROUTES = 6            # 見積もりが読めないときに、そのまま試算する道の数
MAX_QUOTE_ROUTES = 36     # 見積もる道の数
QUOTE_ADDR = "0x00000000000000000000000000000000000fb2ac"   # 見積もりの仮の置き場所（デプロイしない）
QUOTE_CHUNK = 24          # 1 回の eth_call に入れる見積もりの数（ガスの上限で断られたら半分に割る）
QUOTE_BONUS = 1.1         # 見積もりに使う担保の量 ＝ 返済額 × これ（道を選ぶためだけ。利益は試算の値を使う）
ONLY_BETTER = False       # 12-23 07:00 判定役：元の単位（fb_liq_hyperlend_hyperevm）を止めたので、全部の機会を受け持つ（元の単位を戻すなら True）
MIN_GAIN_USD = 0.05       # 元の契約で使える道より、これ以上多く残るときだけ依頼を出す（HyperEVM のガス代は 1 回 約 0.01 ドル）
BIG_DEBT_USD = 20000      # これ以上の借入は 1/4 と 1/50 も試す（全額・半分はガスの上限に当たることがある）
SKIP_OTHER_SEC = 120      # 元の単位に任せた借り手を、次に調べるまで
SIZES = ((1, 1), (1, 2), (1, 10))   # 返済額：借入の全部（上限を超えた分はプールが切り詰める）・半分・1 割
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない（相手 2 の例は返済 5 セントで +0.003 ドル。まねる額ではない）
STEP_BUDGET_SEC = 40
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 1800
GAS_FALLBACK = 1_200_000
SIM_GAS = 2_400_000       # 試算のガスの上限。HyperEVM の小さいブロックは 300 万まで（12-23 に確かめた）で、送る係は見積もりの 1.2 倍を付ける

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
S_ALGPOOL = sel("poolByPair(address,address)")
S_GSTATE = sel("globalState()")                            # Algebra 型のプールだけが答える
S_QUOTE = sel("quote(((address,address)[],address,uint256)[])")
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


def call(to, data, frm=None, override=None, gas=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if gas:
        tx["gas"] = hex(gas)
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
            "debt_usd": round(val(d, "debt"), 6), "coll_usd": round(val(c, "coll"), 6), "coll_amount": c["coll"]}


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
        calls += [(p, S_FACTORY), (p, S_TOKEN0), (p, S_TOKEN1), (p, S_FEE), (p, S_GSTATE)]
    res = multicall(calls)
    facs, fees, pools, alg_facs, alg = [], list(V3_FEES), {}, [], []
    for i, p in enumerate(EVIDENCE_POOLS):
        (okf, rf), (ok0, r0), (ok1, r1), (oke, re_), (okg, rg) = res[5 * i:5 * i + 5]
        if not (ok0 and ok1 and len(r0) >= 32 and len(r1) >= 32):
            continue
        t0, t1 = word_addr(r0[:32]), word_addr(r1[:32])
        if t0 == ZERO or t1 == ZERO or t0 == t1:
            continue
        pools.setdefault(pair_key(t0, t1), []).append(p)
        if okg and len(rg) >= 64:            # Algebra 型：工場は poolByPair で引き、手数料の段は無い
            alg.append(p)
            if okf and len(rf) >= 32 and word_addr(rf[:32]) != ZERO and word_addr(rf[:32]) not in alg_facs:
                alg_facs.append(word_addr(rf[:32]))
            continue
        if okf and len(rf) >= 32 and word_addr(rf[:32]) != ZERO and word_addr(rf[:32]) not in facs:
            facs.append(word_addr(rf[:32]))
        if oke and len(re_) >= 32 and 0 < word_int(re_) < 1_000_000 and word_int(re_) not in fees:
            fees.append(word_int(re_))
    alg += [p for p in (v or {}).get("alg", ()) if p not in alg]      # 工場から見つけた Algebra 型のプールは、読み直しても覚えておく
    v = {"t": now, "factories": facs[:MAX_FACTORIES], "fees": fees[:8], "pools": pools, "alg_factories": alg_facs[:MAX_FACTORIES], "alg": alg}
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
    for fac in (venues or {}).get("alg_factories", ()):
        out.append((fac, S_ALGPOOL + ab, 0))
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
    for (_, d, kind), (ok, ret) in zip(qs, res):
        if not ok or len(ret) < 32:
            continue
        p = word_addr(ret[:32])
        if p == ZERO or p in seen:
            continue
        seen.add(p)
        out.append((p, kind))
        if d[:4] == S_ALGPOOL and p not in venues["alg"]:
            venues["alg"].append(p)
    if len(out) > 1:
        bal = multicall([(b, S_BALANCE + addr_word(p)) for p, _ in out])
        depth = [word_int(r) if ok and len(r) >= 32 else 0 for ok, r in bal]
        out = [pk for _, pk in sorted(zip(depth, out), key=lambda x: -x[0])]
    return out


def is_alg(route, venues):
    """Algebra 型の売り場を 1 つでも通る道か（元の単位の契約では売れない道）。"""
    alg = (venues or {}).get("alg", ())
    return any(h[0] in alg for h in route)


def find_routes(coll, debt, venues=None):
    """担保の資産 → 借入の資産のルート候補。直のプール、そのあと中継の通貨 経由の 2 段。
    段ごとに、普通の集中流動性はいちばん深い 1 本、Algebra 型は深い 2 本まで（深さと値段は別なので、選ぶのは見積もり）。"""
    if coll.lower() == debt.lower():
        return [[]]

    def split(a, b):
        ps = direct_pools(a, b, venues)
        alg = (venues or {}).get("alg", ())
        return [x for x in ps if x[0] not in alg], [x for x in ps if x[0] in alg]
    uni, alg = split(coll, debt)
    routes = [[[p, k, debt]] for p, k in uni[:4] + alg[:2]]
    for mid in (m.lower() for m in MIDS):
        if mid in (coll.lower(), debt.lower()):
            continue
        u1, a1 = split(coll, mid)
        u2, a2 = split(mid, debt) if u1 or a1 else ([], [])
        routes += [[[p, k, mid], [q, j, debt]] for p, k in u1[:1] + a1[:2] for q, j in u2[:1] + a2[:2]]
    return routes[:MAX_QUOTE_ROUTES]


def routes_for(state, coll, debt, now):
    key = coll.lower() + "|" + debt.lower()
    c = state.setdefault("routes", {}).get(key)
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    r = find_routes(coll, debt, load_venues(state, now))
    state["routes"][key] = {"t": now, "r": r}
    return r


def warm_routes(state, now):
    """手が空いた回に、よくある組の売り道を 1 組ずつ先に引いておく（割れてから引くと、その分だけ遅れる）。"""
    rs = state.get("reserves", {})
    for coll, debt in WARM_PAIRS:
        c = state.get("routes", {}).get(coll + "|" + debt)
        if coll in rs and debt in rs and not (c and now - c["t"] < ROUTES_TTL * 0.9):
            state.get("routes", {}).pop(coll + "|" + debt, None)
            routes_for(state, coll, debt, now)
            return coll + "|" + debt
    return None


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
    unit = word_int(res[0][1]) if res[0][0] and len(res[0][1]) >= 32 else 10 ** 18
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


def _read(got):
    """この回に健全度を読めた借り手を覚える（読めなかった人の古い値を、今の値として使わないため）。"""
    PIN["read"].update(got)
    return got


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
    seen.update(_read(read_accounts(bs)))
    live = [v for v in seen.values() if v]
    unit = state.get("unit") or 1
    res.update({"hot": len(hot), "accounts_known": len(seen), "with_debt": len(live), "debt_total_usd": round(sum(v[0] for v in live) / unit),
                "heavy": state.get("heavy", True)})
    return sorted(((b, seen[b][0], seen[b][1]) for b in bs if b in PIN["read"] and seen.get(b) and 0 < seen[b][1] < 10 ** 18), key=lambda x: -x[1])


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


def quote(asks):
    """[(route, 担保の資産, 量)] → [借入の資産の量]。動かない道・売り切れない道は 0。ガスの上限で断られたら半分に割る。"""
    if not asks:
        return []
    if len(asks) > QUOTE_CHUNK:
        return quote(asks[:QUOTE_CHUNK]) + quote(asks[QUOTE_CHUNK:])
    data = S_QUOTE + encode(["((address,address)[],address,uint256)[]"],
                            [[([(h[0], h[2]) for h in r], coll, amt) for r, coll, amt in asks]])
    try:
        return list(decode(["uint256[]"], call(QUOTE_ADDR, data, override={QUOTE_ADDR: {"code": QUOTER}}))[0])
    except RpcError as e:
        if len(asks) > 1 and "gas" in str(e).lower():
            n = len(asks) // 2
            return quote(asks[:n]) + quote(asks[n:])
        raise


def pick_routes(routes, pair, sizes, venues):
    """道ごとに見積もり、[Algebra を通る道, 通らない道] それぞれの、いちばん大きい額・半額・小さい額での最良（重なりを除いて 3 本まで）を返す。
    12-27：前は両端の額だけで絞り、半額でだけ勝つ道を落としていた（健全度が 0.95 より上なら返せるのは借入の半分までなので、実際に売るのは半額の方）。"""
    groups = [[r for r in routes if is_alg(r, venues)], [r for r in routes if not is_alg(r, venues)]]
    if pair["coll"].lower() == pair["debt"].lower():
        return [[], routes[:1]]
    marks = (sizes[0], (1, 2), sizes[-1])
    amts = [max(1, int(pair["coll_amount"] * min(1.0, pair["debt_usd"] * n / d * QUOTE_BONUS / max(pair["coll_usd"], 1e-9)))) for n, d in marks]
    order = groups[0] + groups[1]
    try:
        q = quote([(r, pair["coll"], a) for a in amts for r in order])
    except Exception:  # noqa: BLE001
        return [g[:MAX_ROUTES // 2] for g in groups]        # 見積もれないときは深い順にそのまま試算する
    out = []
    for g, at in ((groups[0], 0), (groups[1], len(groups[0]))):
        best = []
        for k in range(len(amts)):
            row = q[k * len(order) + at:k * len(order) + at + len(g)]
            if row and max(row) > 0 and g[row.index(max(row))] not in best:
                best.append(g[row.index(max(row))])
        out.append(best)
    return out


def simulate(state, user, pair, now, deadline, reverts):
    """本番と同じ取引を eth_call。→ 最良の {src, route, amount, profit, data, alg, other}（全部リバートなら None）。
    other は元の契約でも使える道だけでの最良の利益（無ければ 0）。"""
    routes = routes_for(state, pair["coll"], pair["debt"], now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    sizes = SIZES + (((1, 4), (1, 50)) if pair["debt_usd"] >= BIG_DEBT_USD else ())
    picked = pick_routes(routes, pair, sizes, state.get("venues"))
    if not any(picked):
        reverts.append(("sim_revert_swap", "quote_zero"))
        return None
    override = dry_override()
    # 12-27：通らない道と Algebra の道を、同じ額ずつ交互に試す（前は通らない道の全部の額が先で、返事の遅い回は Algebra の道を 1 度も比べずに時間切れになった）
    plan = [(alg, g[k], *sz) for k in range(max(map(len, picked))) for sz in sizes for alg, g in ((False, picked[1]), (True, picked[0])) if k < len(g)]
    for src in SRCS:
        best, other = None, 0
        for alg, route, num, den in plan:
            if time.time() > deadline:
                break
            amount = pair["amount"] * num // den
            if amount <= 0:
                continue
            data = liq_data(src, pair["coll"], pair["debt"], user, amount, route)
            try:
                profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override, gas=SIM_GAS))[0]
            except Exception as e:  # noqa: BLE001
                reverts.append(classify_revert(e))
                continue
            if not alg:
                other = max(other, profit)
            if best is None or profit > best["profit"]:
                best = {"src": src, "route": route, "amount": amount, "profit": profit, "data": data, "alg": alg}
        if best is not None:
            best["other"] = other
            return best
    return None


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


def _step(state, res):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    head = int(rpc("eth_blockNumber", []), 16)
    # HyperEVM は固定しない：公式ノードは番号を指定しても今の状態で答えるので、中継が 3 ブロック（約 3 秒）より前の読みを回さない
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
        base_usd, native_usd = base_and_native(prices, state["unit"])
        gas_price = int(rpc("eth_gasPrice", []), 16)
    cands, revert_detail, positive_now = [], {}, 0
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in bad_set}
    state["skip"] = skip
    # 12-27：建玉・値段・試算を「読めなかった」人は、長く休ませずに次の回の後ろへ回す（前は、建玉が読めない人が毎回先頭に戻って枠を埋め、値段が一度取れないと 6 時間、試算の通信が落ちると 30 分休んだ）
    retry = state["retry"] = {b: t for b, t in state.get("retry", {}).items() if b in bad_set}
    todo = sorted((x for x in bad if x[0] not in skip), key=lambda x: retry.get(x[0], 0))[:MAX_CANDIDATES]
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
            retry[user] = int(t0)
            continue
        if pair is None or pair["amount"] <= 0:
            fail(res, "price_unreliable")
            retry[user] = int(t0)
            continue
        if min(pair["debt_usd"], pair["coll_usd"]) < MIN_DEBT_USD:
            if any(prices.get(p["asset"], 0) <= 0 for p in positions):      # 値段の無い資産がある → 小さく見えるだけかもしれない
                fail(res, "price_unreliable")
                retry[user] = int(t0)
                continue
            fail(res, "dust_skipped")
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        retry.pop(user, None)
        res["opportunities"] += 1
        reverts = []
        try:
            best = simulate(state, user, pair, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            retry[user] = int(t0)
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
            if any(name != "rpc" for _, name in reverts):
                skip[user] = t0 + SKIP_FAIL_SEC
            else:                # 通信の失敗・時間切れだけ：「通らない」とは決めない
                retry[user] = int(t0)
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd = value_usd(best["profit"], pair["debt_dec"], prices.get(pair["debt"], 0), state["unit"], base_usd)
        cost, net = net_usd(p_usd, gas, gas_price, native_usd)
        c.update({"result": "sim_ok", "src": best["src"], "hops": len(best["route"]), "profit_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        gain = value_usd(best["profit"] - best["other"], pair["debt_dec"], prices.get(pair["debt"], 0), state["unit"], base_usd)
        c.update({"alg": best["alg"], "gain_vs_other_usd": round(gain, 6), "route": [h[0] for h in best["route"]]})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        if ONLY_BETTER and not (best["alg"] and gain >= MIN_GAIN_USD):      # 元の単位の契約で同じだけ取れる → そちらに任せる
            c["result"] = "left_to_other"
            state["left_to_other"] = state.get("left_to_other", 0) + 1
            skip[user] = t0 + SKIP_OTHER_SEC
            continue
        state["gain_cum"] = round(state.get("gain_cum", 0.0) + (gain if user not in eps else 0), 6)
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
        try:
            res["warmed"] = warm_routes(state, t0)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "warm:" + str(e)[:120])
    by = state.get("liquidators", {})
    found = {h[0].lower() for c in state.get("routes", {}).values() for r in c["r"] for h in r}
    res.update({
        "head": head, "reserves": len(state["reserves"]), "base_unit": str(state["unit"]),
        "borrowers": len(state.get("borrowers", {})), "unhealthy_accounts": len(bad), "skipped_accounts": len(bad) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "race_examples": state.get("races", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "evidence_assets_listed": [a for a in EVIDENCE_ASSETS if a in state["reserves"]],
        "evidence_pools_found": [p for p in EVIDENCE_POOLS if p in found],
        "venue_factories": (state.get("venues") or {}).get("factories", []),
        "alg_factories": (state.get("venues") or {}).get("alg_factories", []), "alg_pools": len((state.get("venues") or {}).get("alg", [])),
        "routes_ready": len(state.get("routes", {})), "left_to_other": state.get("left_to_other", 0), "gain_cum_usd": state.get("gain_cum", 0.0),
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
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100a6575f3560e01c80638da5cb5b1161006e5780638da5cb5b14610138578063c5f40d4d1461014a578063d8fbc8331461016b578063f04f27071461017e578063fa461e33146100fd578063fbfa77cf14610191575f80fd5b806316f0115b146100aa5780631b11d0ff146100da5780632c8958f6146100fd57806331f57072146101125780637a4e4ecf14610125575b5f80fd5b6001546100bd906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100ed6100e8366004611350565b6101a4565b60405190151581526020016100d1565b61011061010b3660046113c7565b6102a2565b005b610110610120366004611416565b610322565b61011061013336600461145e565b6103bf565b5f546100bd906001600160a01b031681565b61015d610158366004611496565b610404565b6040519081526020016100d1565b6002546100bd906001600160a01b031681565b61011061018c3660046116c9565b6108f3565b6003546100bd906001600160a01b031681565b6001545f906001600160a01b0316331415806101c957506001600160a01b0384163014155b806101d75750600454600114155b156101f557604051630d84beff60e31b815260040160405180910390fd5b5f61023f8761020488826117df565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a0e92505050565b9050876001600160a01b0316816001600160a01b03161461027357604051630d84beff60e31b815260040160405180910390fd5b6001546102949089906001600160a01b031661028f898b6117df565b610c4a565b506001979650505050505050565b6005546001600160a01b0316331415806102c557506005546001600160a01b0316155b806102d35750600454600114155b156102f157604051630d84beff60e31b815260040160405180910390fd5b5f8085136102ff5783610301565b845b60065490915061031b906001600160a01b03163383610e1d565b5050505050565b6002546001600160a01b03163314158061033f5750600454600114155b1561035d57604051630d84beff60e31b815260040160405180910390fd5b5f61039e848585858080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a0e92505050565b6002549091506103b99082906001600160a01b031686610c4a565b50505050565b5f546001600160a01b031633146103e9576040516330cd747160e01b815260040160405180910390fd5b5f546104009083906001600160a01b031683610e1d565b5050565b5f80546001600160a01b0316331461042f576040516330cd747160e01b815260040160405180910390fd5b6004541561045057604051633ef3337560e01b815260040160405180910390fd5b60038311156104725760405163c4c321d160e01b815260040160405180910390fd5b82156104c6576001600160a01b038716848461048f6001826117f8565b81811061049e5761049e61180b565b90506060020160400160208101906104b6919061181f565b6001600160a01b031614156104dd565b866001600160a01b0316886001600160a01b031614155b156104fb5760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038916906370a0823190602401602060405180830381865afa158015610548573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061056c9190611841565b90505f8989898888604051602001610588959493929190611858565b60405160208183030381529060405290508a60ff165f03610632576002546001600160a01b03166105cc57604051637bbdd1c960e01b815260040160405180910390fd5b60025460405163701195a160e11b81526001600160a01b039091169063e0232b4290610600908c908b908690600401611941565b5f604051808303815f87803b158015610617575f80fd5b505af1158015610629573d5f803e3d5ffd5b505050506107c0565b8a60ff16600103610764576003546001600160a01b031661066657604051637bbdd1c960e01b815260040160405180910390fd5b6040805160018082528183019092525f916020808301908036833750506040805160018082528183019092529293505f929150602080830190803683370190505090508a825f815181106106bc576106bc61180b565b60200260200101906001600160a01b031690816001600160a01b03168152505088815f815181106106ef576106ef61180b565b6020908102919091010152600354604051632e1c224f60e11b81526001600160a01b0390911690635c38449e90610730903090869086908990600401611970565b5f604051808303815f87803b158015610747575f80fd5b505af1158015610759573d5f803e3d5ffd5b5050505050506107c0565b8a60ff166002036107a7576001546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c906106009030908d908c9087905f90600401611a15565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038b16906370a0823190602401602060405180830381865afa158015610804573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108289190611841565b9050828111610837575f610841565b61084183826117f8565b9350848410156108735760405163c7cdcdad60e01b815260048101859052602481018690526044015b60405180910390fd5b5f6004558015610894575f54610894908b906001600160a01b031683610e1d565b604080516001600160a01b038d811682528c81166020830152918101869052908a16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a250505098975050505050505050565b6003546001600160a01b0316331415806109105750600454600114155b8061091d57508351600114155b1561093b57604051630d84beff60e31b815260040160405180910390fd5b5f825f8151811061094e5761094e61180b565b6020026020010151845f815181106109685761096861180b565b602002602001015161097a91906117df565b90505f6109a1855f815181106109925761099261180b565b60200260200101518385610a0e565b9050855f815181106109b5576109b561180b565b60200260200101516001600160a01b0316816001600160a01b0316146109ee57604051630d84beff60e31b815260040160405180910390fd5b600354610a069082906001600160a01b031684610e1d565b505050505050565b5f805f606084806020019051810190610a279190611a5d565b6001549297509295509350909150610a4a9085906001600160a01b031689610c4a565b60015460405162a718a960e01b81526001600160a01b03858116600483015286811660248301528481166044830152606482018a90525f60848301529091169062a718a99060a4015f604051808303815f87803b158015610aa9575f80fd5b505af1158015610abb573d5f803e3d5ffd5b5050600154610ad792508691506001600160a01b03165f610c4a565b805115610baa576040516370a0823160e01b815230600482015283905f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610b24573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b489190611841565b90505f5b8351811015610ba657610b79848281518110610b6a57610b6a61180b565b60200260200101518484610ee2565b9150838181518110610b8d57610b8d61180b565b6020908102919091010151604001519250600101610b4c565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610bee573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c129190611841565b905086811015610c3f5760405163ba0e3cc360e01b8152600481018290526024810188905260440161086a565b505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610ca391611b6c565b5f604051808303815f865af19150503d805f8114610cdc576040519150601f19603f3d011682016040523d82523d5f602084013e610ce1565b606091505b5091509150811580610d0f5750805115801590610d0f575080806020019051810190610d0d9190611b87565b155b15610d2d57604051631fa04fcd60e11b815260040160405180910390fd5b825f03610d3b575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610d929190611b6c565b5f604051808303815f865af19150503d805f8114610dcb576040519150601f19603f3d011682016040523d82523d5f602084013e610dd0565b606091505b509092509050811580610dff5750805115801590610dff575080806020019051810190610dfd9190611b87565b155b1561031b57604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610e789190611b6c565b5f604051808303815f865af19150503d805f8114610eb1576040519150601f19603f3d011682016040523d82523d5f602084013e610eb6565b606091505b5091509150811580610dff5750805115801590610dff575080806020019051810190610dfd9190611b87565b5f811580610f055750826001600160a01b031684604001516001600160a01b0316145b15610f235760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610f6b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f8f9190611841565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f036110cb578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb08308387816110165773fffd8963efd1fc6a506488495d951d5263988d2561101d565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015611084573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110a89190611ba6565b5050600580546001600160a01b0319908116909155600680549091169055611274565b856020015160ff1660030361125b575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa15801561111b573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061113f9190611be3565b50915091505f808461116457826001600160701b0316846001600160701b0316611179565b836001600160701b0316836001600160701b03165b90925090505f61118b896103e5611c2f565b90508061119a846103e8611c2f565b6111a491906117df565b6111ae8383611c2f565b6111b89190611c46565b97506111c88a8c5f01518b610e1d565b5f80876111d657895f6111d9565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015611239575f80fd5b505af115801561124b573d5f803e3d5ffd5b5050505050505050505050611274565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa1580156112bc573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112e09190611841565b6112ea91906117f8565b9695505050505050565b6001600160a01b0381168114611308575f80fd5b50565b5f8083601f84011261131b575f80fd5b50813567ffffffffffffffff811115611332575f80fd5b602083019150836020828501011115611349575f80fd5b9250929050565b5f805f805f8060a08789031215611365575f80fd5b8635611370816112f4565b95506020870135945060408701359350606087013561138e816112f4565b9250608087013567ffffffffffffffff8111156113a9575f80fd5b6113b589828a0161130b565b979a9699509497509295939492505050565b5f805f80606085870312156113da575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156113fe575f80fd5b61140a8782880161130b565b95989497509550505050565b5f805f60408486031215611428575f80fd5b83359250602084013567ffffffffffffffff811115611445575f80fd5b6114518682870161130b565b9497909650939450505050565b5f806040838503121561146f575f80fd5b823561147a816112f4565b946020939093013593505050565b60ff81168114611308575f80fd5b5f805f805f805f8060e0898b0312156114ad575f80fd5b88356114b881611488565b975060208901356114c8816112f4565b965060408901356114d8816112f4565b955060608901356114e8816112f4565b94506080890135935060a089013567ffffffffffffffff8082111561150b575f80fd5b818b0191508b601f83011261151e575f80fd5b81358181111561152c575f80fd5b8c6020606083028501011115611540575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff8111828210171561159757611597611560565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156115c6576115c6611560565b604052919050565b5f67ffffffffffffffff8211156115e7576115e7611560565b5060051b60200190565b5f82601f830112611600575f80fd5b81356020611615611610836115ce565b61159d565b8083825260208201915060208460051b870101935086841115611636575f80fd5b602086015b84811015611652578035835291830191830161163b565b509695505050505050565b5f82601f83011261166c575f80fd5b813567ffffffffffffffff81111561168657611686611560565b611699601f8201601f191660200161159d565b8181528460208386010111156116ad575f80fd5b816020850160208301375f918101602001919091529392505050565b5f805f80608085870312156116dc575f80fd5b843567ffffffffffffffff808211156116f3575f80fd5b818701915087601f830112611706575f80fd5b81356020611716611610836115ce565b82815260059290921b8401810191818101908b841115611734575f80fd5b948201945b8386101561175b57853561174c816112f4565b82529482019490820190611739565b98505088013592505080821115611770575f80fd5b61177c888389016115f1565b94506040870135915080821115611791575f80fd5b61179d888389016115f1565b935060608701359150808211156117b2575f80fd5b506117bf8782880161165d565b91505092959194509250565b634e487b7160e01b5f52601160045260245ffd5b808201808211156117f2576117f26117cb565b92915050565b818103818111156117f2576117f26117cb565b634e487b7160e01b5f52603260045260245ffd5b5f6020828403121561182f575f80fd5b813561183a816112f4565b9392505050565b5f60208284031215611851575f80fd5b5051919050565b5f6080820160018060a01b03808916845260208189166020860152604082891660408701526060608060608801528488865260a0880190508995505f5b898110156118e35786356118a8816112f4565b86168252868501356118b981611488565b60ff1682860152868401356118cd816112f4565b8616828501529582019590820190600101611895565b509c9b505050505050505050505050565b5f5b8381101561190e5781810151838201526020016118f6565b50505f910152565b5f815180845261192d8160208601602086016118f4565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f6119676060830184611916565b95945050505050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b818110156119bd57855185168352948301949183019160010161199f565b505085810360408701528751808252908201935091508087015f5b838110156119f4578151855293820193908201906001016119d8565b505050508281036060840152611a0a8185611916565b979650505050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611a4790830185611916565b905061ffff831660808301529695505050505050565b5f805f8060808587031215611a70575f80fd5b8451611a7b816112f4565b80945050602080860151611a8e816112f4565b80945050604080870151611aa1816112f4565b8094505060608088015167ffffffffffffffff811115611abf575f80fd5b8801601f81018a13611acf575f80fd5b8051611add611610826115ce565b81815260609091028201850190858101908c831115611afa575f80fd5b928601925b82841015611b5b5784848e031215611b15575f80fd5b611b1d611574565b8451611b28816112f4565b815284880151611b3781611488565b8189015284870151611b48816112f4565b8188015282529284019290860190611aff565b999c989b5096995050505050505050565b5f8251611b7d8184602087016118f4565b9190910192915050565b5f60208284031215611b97575f80fd5b8151801515811461183a575f80fd5b5f8060408385031215611bb7575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611bde575f80fd5b919050565b5f805f60608486031215611bf5575f80fd5b611bfe84611bc8565b9250611c0c60208501611bc8565b9150604084015163ffffffff81168114611c24575f80fd5b809150509250925092565b80820281158282048414176117f2576117f26117cb565b5f82611c6057634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220984c6bc9deca8bcc4538f8c4a275962006076a4c35af6698bf2b2ab043628fc564736f6c63430008180033"
# Quoter（contracts/Quoter.sol、同じ作り方）。見積もりだけに使う。デプロイしない。
QUOTER = "0x608060405234801561000f575f80fd5b506004361061003f575f3560e01c80632c8958f614610043578063f157627714610058578063fa461e3314610043575b5f80fd5b6100566100513660046103f7565b610081565b005b61006b610066366004610470565b610091565b60405161007891906104df565b60405180910390f35b61008b8484610265565b50505050565b60608167ffffffffffffffff8111156100ac576100ac610522565b6040519080825280602002602001820160405280156100d5578160200160208202803683370190505b5090505f5b8281101561025e575f8484838181106100f5576100f5610536565b9050602002810190610107919061054a565b610118906040810190602001610568565b90505f85858481811061012d5761012d610536565b905060200281019061013f919061054a565b6040013590505f5b86868581811061015957610159610536565b905060200281019061016b919061054a565b610175908061058e565b90508110801561018457505f82115b15610235573687878681811061019c5761019c610536565b90506020028101906101ae919061054a565b6101b8908061058e565b838181106101c8576101c8610536565b60400291909101915061020d90506101e36020830183610568565b6101f36040840160208501610568565b6001600160a01b0316866001600160a01b03161085610297565b925061021f6040820160208301610568565b935050808061022d906105ef565b915050610147565b508084848151811061024957610249610536565b602090810291909101015250506001016100da565b5092915050565b5f805f841361027d578261027885610607565b610287565b8361028784610607565b91509150815f528060205260405ffd5b5f836001600160a01b03163b5f036102b057505f6103f0565b836001600160a01b031663128acb08622625a0308686886102e55773fffd8963efd1fc6a506488495d951d5263988d256102ec565b6401000276a45b60405160e087901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f8887f193505050508015610372575060408051601f3d908101601f1916820190925261036f91810190610621565b60015b6103ea573d80801561039f576040519150601f19603f3d011682016040523d82523d5f602084013e6103a4565b606091505b5080516040146103b7575f9150506103f0565b5f80828060200190518101906103cd9190610621565b915091508482146103de575f6103e0565b805b93505050506103f0565b50505f90505b9392505050565b5f805f806060858703121561040a575f80fd5b8435935060208501359250604085013567ffffffffffffffff8082111561042f575f80fd5b818701915087601f830112610442575f80fd5b813581811115610450575f80fd5b886020828501011115610461575f80fd5b95989497505060200194505050565b5f8060208385031215610481575f80fd5b823567ffffffffffffffff80821115610498575f80fd5b818501915085601f8301126104ab575f80fd5b8135818111156104b9575f80fd5b8660208260051b85010111156104cd575f80fd5b60209290920196919550909350505050565b602080825282518282018190525f9190848201906040850190845b81811015610516578351835292840192918401916001016104fa565b50909695505050505050565b634e487b7160e01b5f52604160045260245ffd5b634e487b7160e01b5f52603260045260245ffd5b5f8235605e1983360301811261055e575f80fd5b9190910192915050565b5f60208284031215610578575f80fd5b81356001600160a01b03811681146103f0575f80fd5b5f808335601e198436030181126105a3575f80fd5b83018035915067ffffffffffffffff8211156105bd575f80fd5b6020019150600681901b36038213156105d4575f80fd5b9250929050565b634e487b7160e01b5f52601160045260245ffd5b5f60018201610600576106006105db565b5060010190565b5f600160ff1b820161061b5761061b6105db565b505f0390565b5f8060408385031215610632575f80fd5b50508051602090910151909290915056fea26469706673582212208dcb84223b429645c81fef09057a990c9b497956e5fe9c6ccaa9e6f935c6a65f64736f6c63430008180033"

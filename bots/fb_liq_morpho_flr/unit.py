"""fb_liq_morpho_flr：Flare の Morpho（0xf4346f51…e8b0）の清算を、元手なし・同じ取引の中で担保を分けて売って返す形で試算する paper の単位。

作り手：稼ぎ手（2026-12-22、earner-pc）。この単位は鍵を持たず送信もしない。土台は bots/fb_liq_morpho_flr（写し。import はしない）。
市場：FXRP 担保・USDT0 借入（0x2f31ab3f…、lltv 0.77）で、過去 100 日に 297 件・返済 3,647,366 ドルの清算。台帳の 7 日の件数では 3 件にしか見えなかった。
まねた相手（公開 RPC の受領書で確認。担保を 5〜7 個のプールに分けて売り、残りを USDT0 で受け取る）：
  契約 0xf3565f00cf74efdaa89d516146749df7179e4f27：0x4a83706e2545b91ae31d81ee6a36a9765aa450418d28f658d44c85245c183da7（返済 189,486・残り 8,926 USDT0・ガス 69 FLR）
  契約 0xabcacd2d…：0x308d22602c6841f75efc70cf0d9be20ccf855ec3b17e480645e53799d9c9f886（返済 121,673・残り 5,760 USDT0・ガス 43 FLR）
  契約 0x15400515…：0xe10152eea60489d1d37f3aafe4a622d7cdac5eb74fc2d24db929a87614f81643（返済 108,320・残り 3,036 USDT0。1 つ前のブロックで割れていた）
割れ方：値段（FTSO）が 1〜2 秒ごとに少しずつ動く。297 件のうち 1 つ前のブロックで割れていたのは 144 件・返済 360,857 ドル（額で約 1 割）。残りは割れたのと同じブロックで取られた。
この単位で測ること：1 つ前のブロックの状態で、自分の契約ならいくら残ったか（replay）。見えてから動く形で届く分がどれだけあるか。
12-23 21:10：FXRP 借入・stXRP 担保（0x6b8a18ea…）と WFLR 借入の 2 市場を足した。前は USDT0 借入の 3 市場だけで、借金 約 178 万ドル分を見ていなかった。
  まねた相手（notes/earners/flr-0x415da9a9.md）：契約 0x415da9a9a7573a9a3ede42b64696aed56772f125 の 0xc4e371e0d39615d9b4f5c0f33a0c02c03dd3eeba5abd29d9b57212274ab2de5d（返済 9,139 FXRP・残り 1,147.68 FXRP）ほか。
  値段でなく利息で割れるので、割れる秒は前もって分かる（stats の soon）。相手はその最初の 1 秒に入る。
健全度は、市場の前の更新からの利息を足して見る（notes/fb/2026-12-22-2345-morpho-interest.md）。
割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_morpho_flr"
CHAIN = "flr"
RELAY = "http://127.0.0.1:8545/paper/flr"

MORPHO = "0xf4346f5132e810f80a28487a79c7559d9797e8b0"
USDT0 = "0xe7cd86e13ac4309349f30b3435a9d337750fc82d"
WFLR = "0x1d80c49bbbcd1c0911346656b529df9e5c2f783d"
FXRP = "0xad552a648c74d49e10027ab8a618a3ad4901c5be"
STXRP = "0x4c18ff3c89632c3dd62e796c0afa5c07c4c1b2b3"
STFLR = "0x0988c6ba244a90c07a917ebe609eb3264be716ff"
DECIMALS = {USDT0: 6, FXRP: 6, WFLR: 18}                   # 借入の通貨
PRICE_POOL = "0x19228319d394d871e78e428286418c5df3b9d857"  # WFLR/USDT0（token0 = WFLR、Algebra 型なので globalState）。ドル換算にも使う
# 12-23：利益の USDT0 は送る係の「換金できるお金」の表に無いので、同じ取引の中で WFLR（ラップした native）に替えてから受け取る
EXIT = (PRICE_POOL, 0, WFLR)
FXRP_POOL = "0x9f6c46f190351275e47d7ad8d3f2c9487569211e"   # WFLR/FXRP（token0 = WFLR、Algebra 型）。FXRP のドル換算と、FXRP で残った利益の出口
NO_EXIT = ("0x" + "0" * 40, 0, "0x" + "0" * 40)           # 替えない（分け方を選ぶときと、他人の清算の再現は USDT0 のまま数える）
EXITS = {USDT0: EXIT, FXRP: (FXRP_POOL, 0, WFLR), WFLR: NO_EXIT}   # 借入の通貨ごとの出口。どれも最後は WFLR で受け取る（WFLR 借入はそのまま）
# 相手が売ったプール（集中流動性。払いを求める名前は 3 種類：uniswap・algebra・enosysdexV3）。(借入, 担保) ごとの売り道 [(プール, 受け取る通貨), …]
PATHS = {
    (USDT0, FXRP): (
        (("0x927485d88a66253c63af9163dca5f21c25a57393", USDT0),),
        (("0x686f53f0950ef193c887527ec027e6a574a4dbe1", USDT0),),
        (("0x88d46717b16619b37fa2dfd2f038defb4459f1f7", USDT0),),
        (("0xb4cb11a84cfbd8f6336dc9417ac45c1f8e5b59e7", WFLR), ("0x3c2a7b76795e58829faaa034486d417dd0155162", USDT0)),
        (("0x9f6c46f190351275e47d7ad8d3f2c9487569211e", WFLR), ("0x19228319d394d871e78e428286418c5df3b9d857", USDT0)),
    ),
    # stXRP 担保（lltv 0.625、上乗せ約 12.7%）：FXRP に替えてから売る。相手 0xabcacd2d の 0x5aca71afcc3440d8b04b2c028c71b75f6a363a4b5b40c2735d70a50e06f12974（返済 59,837）と同じ道
    (USDT0, STXRP): (
        (("0x2a91d9296ee2fe4139b49c7071b2f29f59a9f9ae", FXRP), ("0x927485d88a66253c63af9163dca5f21c25a57393", USDT0)),
        (("0xa4ce7dafc6fb5aceedd0070620b72ab8f09b0770", FXRP), ("0x686f53f0950ef193c887527ec027e6a574a4dbe1", USDT0)),
        (("0xffed33d28ca65e52e927849f456d8e820b324508", FXRP), ("0x88d46717b16619b37fa2dfd2f038defb4459f1f7", USDT0)),
    ),
    (USDT0, WFLR): (
        (("0x3c2a7b76795e58829faaa034486d417dd0155162", USDT0),),
        (("0x19228319d394d871e78e428286418c5df3b9d857", USDT0),),
    ),
    # 相手 0x415da9a9 の道（10,297 stXRP を 0.9990 で売った）と、相手 0xf24729a1 の道（28,612 stXRP を 0.9966）、同じ組の 3 つ目
    (FXRP, STXRP): (
        (("0xa4ce7dafc6fb5aceedd0070620b72ab8f09b0770", FXRP),),
        (("0x2a91d9296ee2fe4139b49c7071b2f29f59a9f9ae", FXRP),),
        (("0xffed33d28ca65e52e927849f456d8e820b324508", FXRP),),
    ),
    # stFLR/WFLR（Algebra 型。12-23 の残高は 3,306 万 stFLR・1.76 億 WFLR。ほかの stFLR の売り場は塵）
    (WFLR, STFLR): ((("0x54b971682f4438ebd0c3ff4dcba67fb7e16b9de4", WFLR),),),
    (WFLR, FXRP): (
        (("0xb4cb11a84cfbd8f6336dc9417ac45c1f8e5b59e7", WFLR),),
        ((FXRP_POOL, WFLR),),
    ),
}
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
SEEDS = {
    # 12-23 21:05：市場ができてからの Borrow のログ全部（ブロック 45,000,000〜77,489,000）と position() から。3 市場とも借金の持ち分の 100%
    "0x6b8a18ea4606d1acf814d6038cbbc80e828c165a436b988abe60f2e25a73386e": (
        "0x084a1f7bae6e2965464b23a25a33ac909663ca49",
        "0x0fb84d111ebb558d6c69956aa9eed6458d3b2dbc",
        "0x190be392ead324d1c0cde171e4f270a7b0869e38",
        "0x23db34af8161765072484fe27d0e5f496d3d051f",
        "0x24281fc2ac7910365a61c238e8577c5d3d729eb3",
        "0x24302468cbb8d640b705ed80342a57b237fc4356",
        "0x248813fdd7b94acd1da0d28f7ccfbf0f91f274ac",
        "0x26fb4b9893747f0a17bacb02467633c5499bca1a",
        "0x2847d1f55dafd5bbdf2bb98bc522c72e52d63989",
        "0x285b699a1fbc7f0b6a73ce83d5b1ef35fc6f7a37",
        "0x29566e4affd4403b09f43b1b38348e52612bf867",
        "0x2c7270e2bc0f9d339948e9704c000148a5f7e50d",
        "0x3297de9500d47029d661fad791915386811ff3d8",
        "0x3b7ca5fcb9c9ead3f6ee845d0a75a4e47d655d30",
        "0x3f2e4593dde481ff8e883ec03d58a2ccc43e8f6f",
        "0x426492b41b572ba6c09418170dc43067dda941eb",
        "0x42c09d7b142f6a715c15b3e02264456510862da6",
        "0x4485b10ad3ff29066938922059c5cb1e5e8ee8b6",
        "0x454a79ba28e97f6a71d933350f77fc8296d6c66c",
        "0x4e503f18b10fe8cbe2266856501af2d1d3ec8d4c",
        "0x52a53bcc9e78843c6b8ff470db29dd8f6cf2116e",
        "0x5a46184426a9219d01ca4a1df8fe51bb6d27b57c",
        "0x5d0ca3b33d0d915a0cef127442d7a0ebcc3e9151",
        "0x5db882efacfc8f3e8e2fd5801571664c44d5f013",
        "0x5ff244ac70830273d14a2a665b798214376f044f",
        "0x69df14df6c4bcc9b0055480bf6875ee9cf2c1eca",
        "0x6f07b9907cac249c19515e90edb1ccc0b97c9ea4",
        "0x724f3eefdd10ab398fccd0d45224b979c5d616ce",
        "0x8a92694ada4a39e89425ed79169de3365bfd127a",
        "0x8c6092ac322bdee7ebf9197dc4589396588ead82",
        "0x920e1f925dfd798a23bec451bea9d85011b8ee9b",
        "0x9682e3d0999a98b6f54921a63da6c911b0542fa6",
        "0xa7a6e2224b9ebff6a45b4e7eb996e13645e83a01",
        "0xa9a4825b42b2afd8c6fa62520cad2d9949267b95",
        "0xabf6e7cb3bf8f5f079256fdd21ba38bc4a4dbbfc",
        "0xad323f51ac7741dac8847762e50f4e569e1ea3a2",
        "0xae08b783e61008245945caeebf46fa949e6466c4",
        "0xb1127be05282d73a055addff6535f1717bb73eaa",
        "0xb794ff71dd5eebb60595ade7611aaa9963e36105",
        "0xb900495dc24487fa10f7be6b753f18d20ad8e3da",
        "0xbab1059a5ddaee7f716051f81795b952cb86daac",
        "0xbb5b694c2789ec888b036506a7e4dd55549f244c",
        "0xc199657314fb5ee33ea9157f0107e4b81f09328e",
        "0xc7a618ed9eeb219be5ed8a155f498f5e27225efd",
        "0xc7b6a325574f73cc057ffa3df02c079e48dd502a",
        "0xcdf837f687f07369e7d14a9b7410b799c145708d",
        "0xedb7b1e92b8d3621b46843ad024949f10438374b",
        "0xf17dcca8cf9b7d38ece03d7785e6c9130f3418d1",
        "0xfcf22a072feecd6c929136fc4002cb2caeafa152",
        "0xfd25636391e484f758c139a528be1ec1c0a6347d",
    ),
    "0x0e0a9c0b2ffc51d7c503c78a45dfa69db632d170c4e17cabc6fba42a32789121": (
        "0x084a1f7bae6e2965464b23a25a33ac909663ca49",
        "0x09ec36b6cf27285205b8f6617d59e0e9705d865a",
        "0x0c0577ab2b70cce459a1e8509e3d16986b8f6836",
        "0x0fb84d111ebb558d6c69956aa9eed6458d3b2dbc",
        "0x230e5e4f5d43ec972f892218052dc2002c68c3a6",
        "0x24281fc2ac7910365a61c238e8577c5d3d729eb3",
        "0x28bb200b4e273890d6f96da1ad6c29c31538a8ab",
        "0x29f748e18c46412fc2d839d6b5172d6f96d0e5b5",
        "0x33744add94c41ef87eadf820400a604ad13eb664",
        "0x35b275c4f8ac2240bf9c63dcd352ed0190b81f3a",
        "0x3b7ca5fcb9c9ead3f6ee845d0a75a4e47d655d30",
        "0x454a79ba28e97f6a71d933350f77fc8296d6c66c",
        "0x4a9f3be867a691362134f9476630799861d24a29",
        "0x4e503f18b10fe8cbe2266856501af2d1d3ec8d4c",
        "0x576c32aa28ece6d69550a1f57fdc6a0b2c5df773",
        "0x64e09b072e51e25d8cfc28fe142e199556dbc296",
        "0x681ad9ce67f1f19851750497f2c28c2c1067174c",
        "0x691f887455b2600bb759a8d1fa6a349ac2320786",
        "0x69df14df6c4bcc9b0055480bf6875ee9cf2c1eca",
        "0x6bb47e157c880476c9c7285b60c9ee291957bb30",
        "0x6d04683250c103f5960b5dd6972c5a8a974c430c",
        "0x724f3eefdd10ab398fccd0d45224b979c5d616ce",
        "0x7b76339eab89a39bb78dfe0db2abbf6a80e960e6",
        "0x7c5a59bc1c62599778b1554d7d3ff6385e42567e",
        "0x80e57320ee6eb682eede08f9f2d7d94dbda606cf",
        "0x94e41152905b821f0af3ad6a68dc2e0e33f78c94",
        "0x98e50a8f0f9354e9f247a7789d5ccd79b238fbab",
        "0x998b507f146ca9bfe01781607e7f2324980b64c9",
        "0xa9a4825b42b2afd8c6fa62520cad2d9949267b95",
        "0xad323f51ac7741dac8847762e50f4e569e1ea3a2",
        "0xae08b783e61008245945caeebf46fa949e6466c4",
        "0xb0364f7739a0bf119e528c1b6e3a59f8a06df11b",
        "0xb5b5ac6f6064f0de452149e9c7bac376bf71f734",
        "0xbab1059a5ddaee7f716051f81795b952cb86daac",
        "0xc049a853f360f73d11d81bfd2f8111c6d0ca0e21",
        "0xc48e307d6969ade25ea283abf64f83880667882a",
        "0xd140d7c2dc434f24046bd238518fd72612ee8165",
        "0xd901fbcc69fb2bfb316b76ff16dfa175688abcf9",
        "0xde2507fac23b70f8de57c17c738d7aac7910e218",
        "0xe82715a0fb7f67d2ec89d45535f8b0c006c6e7dd",
        "0xef623407d4ddc88f5310095c1a1b443409869252",
        "0xf1bee8834c4745726172dfbe9edc9ff08ef2245c",
        "0xfcf22a072feecd6c929136fc4002cb2caeafa152",
        "0xfd95f724c2464f23445285424ba6279a43b5655c",
    ),
    "0xf87b6fecf09dc0b726d16ac28dfcbe6a9fe9605d352cade79ca4e81fd5b19c90": (
        "0x089ff0806f469ec7264c545308c30e1858454525",
        "0x09ec36b6cf27285205b8f6617d59e0e9705d865a",
        "0x1e7c46af38620353272e3f03dc6f9cf5cf25a009",
        "0x208c63635a05a83410d00c0bf03645f9475e5a5c",
        "0x2c9297896f609718fd2feecfaca019cfd8d2d1b7",
        "0x43c75c59487a42e431794ea7ec3c9de84536fa50",
        "0x576c32aa28ece6d69550a1f57fdc6a0b2c5df773",
        "0x5a46184426a9219d01ca4a1df8fe51bb6d27b57c",
        "0x98e50a8f0f9354e9f247a7789d5ccd79b238fbab",
        "0x9a118e1580591828fc73ac3f133e4ef0f2bc7778",
        "0xae3435f5f4521e59fc25f349f548ab4194523eaa",
        "0xcb08337125e313c3987ce98509285739f6b34910",
        "0xdda2b787abc18b66bebba9090a47f38d4694c452",
        "0xde2507fac23b70f8de57c17c738d7aac7910e218",
        "0xedb7b1e92b8d3621b46843ad024949f10438374b",
        "0xf2a0c7f8ff61efaf3dad4609f81e105de2f84cc7",
        "0xf7c6617195317247ae33a4e9577f2137a8a3516b",
    ),
    "0xe2e99372706821cd408529c1cca9f33b8d2df52eaf35bc4796952f1be4b87402": (
        "0x0377e72127e5b37d116b742db3ba9c1c0411b631",
        "0x095b9cc1d4c17f23d0320e89b2670b21bdd97de1",
        "0x15f53efcd406ec4a57b1fda89136fc3b1abff33e",
        "0x1bf7342e548a9764126cd496fa12b619d3c3425f",
        "0x29566e4affd4403b09f43b1b38348e52612bf867",
        "0x29da9430e11def60e71bf9fbe3f7b83773472b03",
        "0x2c0679037f93ba963bda3b174cab79020dc16b17",
        "0x363b93f08ac91e18ebd72895e3f66c2927eb4869",
        "0x42c09d7b142f6a715c15b3e02264456510862da6",
        "0x4e5618d6a35f6b3abd0115823c6c39e2031a0d75",
        "0x5006ffaec38fbfa960eb82ff4ba4a95f98fba6aa",
        "0x558bcb8914e327917abb2f829fa9edfc86e48b0d",
        "0x560c7c92eb9e365f66d837bffce29d006d099c4b",
        "0x576c32aa28ece6d69550a1f57fdc6a0b2c5df773",
        "0x5ff244ac70830273d14a2a665b798214376f044f",
        "0x691f887455b2600bb759a8d1fa6a349ac2320786",
        "0x7d47473fed8d859891640e3646ade13b4e23d184",
        "0x7dc041e6168c4723646cd282ce01077476474d40",
        "0x86f8d65b6d00b089be64a67a1786b18dbf8d1f1f",
        "0x8c6092ac322bdee7ebf9197dc4589396588ead82",
        "0x8f1b7c0eec53c85368c86b5e188d58b6c33353c5",
        "0xa6ab6ee9921d7ccc1b5c507e209fd1280645d1c9",
        "0xb2884091f716ee89cd3b318baebd372c278cf02f",
        "0xb2fc8eee285ae888cab4f1a634872e542a88d8b8",
        "0xb3ba88ee0d7e3a368ea9614e3032201d4c30abbb",
        "0xb794ff71dd5eebb60595ade7611aaa9963e36105",
        "0xbdb3f9d1c46b565dc46e2eff5b94c50941b9d959",
        "0xc12056368831ab89083dd52b5ec4e87025efd5a1",
        "0xd265052fa6f41fed85e924a07e20a0c8c1b6731e",
        "0xd3b877c0afe99e760e5596b1520fd00cf568b4e7",
        "0xdc2da37e7b01fe04efd3560307e634e736a0d251",
        "0xe38ec53088366294962dd2d19d0a33eabc47980d",
        "0xe48972b58d8cfda731d27d948222d12edc1637f3",
        "0xf51b9eb6ea71f3d631c34e62df7fc665ec3a58e5",
        "0xf5ff8412ecda367000e51d606989aaa5531f9b2a",
        "0xfd25636391e484f758c139a528be1ec1c0a6347d",
    ),
    "0x2f31ab3fc12d6d10d1de9e5c74053126f03ac1f80a2e6d69d36a411fef7d942f": (
        "0x016760e916a6ad1f6dab22a2ebd2b8d3ad5e39cc",
        "0x019ca004688441b7b7c0c7522c3ecf1245bb9a08",
        "0x0377e72127e5b37d116b742db3ba9c1c0411b631",
        "0x03a87b0f9b8042b4408652742306570b0ce8917e",
        "0x05b698eff828aab7453ead72ef464751979599cb",
        "0x078175ec8ca82e772b2564775210f63af3432cb1",
        "0x078501e96fd2ba0df2c9427425178cff236ea427",
        "0x0a320a44647e2e92b1e03e9c1fd17f8ed01474c4",
        "0x0aaab5f4ff4ea7ce68e3c16488e71b42a5ab0311",
        "0x0ab5c768c852479eac93acd1f64601c122ffd12d",
        "0x0b40123b7ee8cf984afb3bf911a1acf6210140e4",
        "0x0d5074d361994c6ebb117f4f1ebb096eb48a0484",
        "0x11654f25a2d66081b337559ba9242c7141629801",
        "0x15dfe8049eb44c87102bf1202c9ba6ffdc65e433",
        "0x16d1ca4964adc3e272ddff5d4b915f0768bcf690",
        "0x18a84055f3f68c0fbc33cab65a4dbb42b715ba08",
        "0x190be392ead324d1c0cde171e4f270a7b0869e38",
        "0x1a4c1815bb3ad470ad5fed5885f4df4ce32224a1",
        "0x1b7db67663f6e897a0b4fc28d9de9627466099ad",
        "0x1e3f7735dd1a33e4a5ca11ab55c2ea98d3a64f76",
        "0x1ede7f1c91aa01349374b94ce253bcab7f563481",
        "0x1eeb33f734caf7b8c823760825bae2fb3acd0994",
        "0x20f0aa8087c21fe745beadef8e111dc3d57af0a4",
        "0x220d79bf51111b46554ca162ee73e576d2906075",
        "0x2566c78b10659d1de91df7855fcf59b2f1453c72",
        "0x25b960b7699327c57686f925a8dc7ce0d55ea764",
        "0x29055665e976439e5c45c27231979c78e0cb4cb4",
        "0x2ac985b50722ad4a0f9130731615badf2525c686",
        "0x2b65b0ab6c28678f3204df051334048cb12ed272",
        "0x2c9297896f609718fd2feecfaca019cfd8d2d1b7",
        "0x2cb8e1ac3a17f6950cb001b350c787bbf594d27a",
        "0x3111e379661169f66dbc73c8e7567be3e6b93e76",
        "0x31a6af679c4d1056a4a4b7e399738a647c10d223",
        "0x3211963a3cf1e69bc71a7eea426cc76d3b1985f2",
        "0x356422fe21a853951f2d57d8a824ef0fca5909f6",
        "0x3e840e853032b0ebff56f447ebfa535ad2632d5c",
        "0x3ed198551cf32f2f57fa9bc4fa317dba05571e84",
        "0x415e27543e598504537ac117a5ce809f4e6c7c51",
        "0x41a2b711d161e0aaa6f9d690187e9b2ac27bb790",
        "0x41b7294d272df06566531c715db985c2c5b5568a",
        "0x42c09d7b142f6a715c15b3e02264456510862da6",
        "0x4448829f084f23f2ec91ddfb0d6d00d9f7fded09",
        "0x4484747cebd81a2a41a3efb52694d284a138487f",
        "0x4485b10ad3ff29066938922059c5cb1e5e8ee8b6",
        "0x45cfab79553d347ee2a329b073a9d637e927a908",
        "0x46126c7a5302bc2f9d7f3b335b30fe7eda1b65dd",
        "0x462872f9f2ff8e57a76f64eb06274827fcd89bd3",
        "0x517864ca89a6de02502b45e70294dce2016a49e0",
        "0x51b07b8757de436eadf1ff0421abe41ac84be93a",
        "0x5329b63f798b84d6614f56d6855bd1e884aa3918",
        "0x550a5a036a3168376f055e4d111b19ab499d563d",
        "0x572d58364c147626c3fc4c3badac4fa61d8d5388",
        "0x58dec86a662c1eb7e1a68f77a351468d1df81c55",
        "0x5939b69cb54ca84355630f442abb248cd4901f8a",
        "0x5c762bf62db19fa498c6739d2bc2cbd4e7c59779",
        "0x5cd3940e203caeb69f14eb6b00597572b65c4d6f",
        "0x5d0ca3b33d0d915a0cef127442d7a0ebcc3e9151",
        "0x5f9127dea880adb885f0cf01632ebe6364c3984e",
        "0x6261f2547b9e077d8b1d58fd35575b8a2fbbe71c",
        "0x631e0e85ff006d89eb3fad9d9285de07a57f2712",
        "0x6422cba7ed9553dfe4b8fc20917e637173723ead",
        "0x6616fb8f87a8f46051ec0a49a67996930c0c8068",
        "0x68e2251852e5afd37573524c69f9ae9f38e70cf0",
        "0x6ca8771e7da54f961fcbe6b1df80fd063783ef8e",
        "0x6e3e3271a75a3cbcc2eccbb3424848bc4319d229",
        "0x6fa3f866c185b29901ac1eca99957866e5c67caa",
        "0x6fb7eaf821cc7653b3807e7c6b06bdfb121bb776",
        "0x71878954bcbfb2f627f55c54f9b265ab949a07aa",
        "0x7396ebd717493304f0200392b778b095bd1de3a6",
        "0x7408a2adf320ebf5a5c40b5fb2daff8955821942",
        "0x76177cc884be844e2f27ae93f51977ae36cccf9b",
        "0x77f1330a02324ebd7c63e721806fc582e505bdf4",
        "0x7864490e419dd4b81887e045faa3e785aace7ac2",
        "0x7b76339eab89a39bb78dfe0db2abbf6a80e960e6",
        "0x7b7a7e296855111208f6249cf1245f9bc06d4e6c",
        "0x7bb03f16defcbaf880e943fcc2f4b6327cf70d96",
        "0x7c4fc71fbd441a0f953c3b1fc2f14b2355d5b329",
        "0x7c2da8124d84db178d0e2d1a0867bac37dee879a",
        "0x7d999e1f695afc6f4acc54022f80d838c8c5076a",
        "0x7d9c51abf9ee88672358c654c6942d3e201b7b09",
        "0x8005380999f6024cbbae0c82d616f6a801f437fb",
        "0x822c3175b8331a4c6130307677408bb2b7f12b6d",
        "0x84718786007dc774a7ba91f402d30391a2776577",
        "0x8614c23cc4cdda62224904b7868c06629d4e8df6",
        "0x873a00afc1d83be47f3c753cb0dacdaf557abf11",
        "0x89091127c00bb42afdd70c980576072c9dc9974b",
        "0x89283108b0de7906af987474cdbe48a2d5d29fd1",
        "0x8b1c8fc76f6bd4f74204cbe6f0974303c8e3057b",
        "0x8cbb06bca53189c04c0ab830a35b4688d1fc065f",
        "0x8d015c7998c681f19d29fe68c50f56e6ce7915ce",
        "0x8ddd16541a7738f9e4cf267bb21db53d4101eeaa",
        "0x8ece973978f547f95f99d8693de7201f29434aba",
        "0x8ed6e46e0d4f9270838c32df5a4c30996aeba444",
        "0x915ac93bdd1f608178a71a868b60c11865f82de8",
        "0x920e1f925dfd798a23bec451bea9d85011b8ee9b",
        "0x92613ec8058fbf6991f176a48cba2e2e7d8ba60c",
        "0x93fe3f876ce4157bd2faa27b1b264b73dd96793c",
        "0x94743510608b2d49cf9e7509fcd4018801bb5506",
        "0x94e41152905b821f0af3ad6a68dc2e0e33f78c94",
        "0x95349a7c21b031f2cb5b902cf504ca076824ce6b",
        "0x98e47f67ca2ba21d510ca9548f2280b8e77875fb",
        "0x99273210667a93b904f74a90241c3cd9c84633db",
        "0x9f5b44e4710784c76a0f56a5d11904493ee6828f",
        "0xa0ecc7911f5344c5f7eb36830c0ece332976f358",
        "0xa0f3ddc69bd8b87585243e2cc63c3bbe761bcd5e",
        "0xa1a54fcbf316f6b6e87c571b4d1330d08b49292e",
        "0xa28569372dffd0dc44999981c9136cd3e8a8a084",
        "0xa360a4f42417b646d57e2d536d76016e75dfe5d9",
        "0xa6321946320fbb74d6d3d7faa85d7c4058123d30",
        "0xa659887d389e5242c84bf77d5673402267b55347",
        "0xa7a6e2224b9ebff6a45b4e7eb996e13645e83a01",
        "0xa7ece0230b9cdad343b4812b09d1c1a29dd68b81",
        "0xa81bd6c5d9a701b6ae781a38843819a771c7f2e9",
        "0xaa68bc4bab9a63958466f49f5a58c54a412d4906",
        "0xaa8dd5a2cb2f7352cc17e9894bc9ef998236d691",
        "0xaacd87a6cda9ffe7a4acbfda3b7141189c6e6fe5",
        "0xaad566772812a743e7693a563827856536678c7e",
        "0xacbfb27051d401ed3ad2e8bfaf1932e419157f1c",
        "0xb34051a4f58a158f735e466ed2ec0d31f363b1bc",
        "0xb4733d2081ba481875a9991d47b1cf763e7835bb",
        "0xb532db96edc5d44a59059c0db1ea1d70adb33ec8",
        "0xb794ff71dd5eebb60595ade7611aaa9963e36105",
        "0xb94deec7b91b6dcff45c731b56bcd6ffe6b40a21",
        "0xb98869b072073cd855956ecaee0cd57098bd5c18",
        "0xba15d3f14356160e072c04e5e4adf4f27b5ca00b",
        "0xbab7b06bbe719b17622606fe1ff8ca9727a41696",
        "0xbb2d188a02025c9ed5d33e338befd05729f8b2c5",
        "0xbd482552af79fe7ce532d1ed857954903942079e",
        "0xc1c52243d8f13b0cce71052f46982cf1007fe3c6",
        "0xc53e81ab20f25ae67b054245f963cef1b7f0db97",
        "0xc5bc8d0f0764aa0eb0be9279e09cf9fc716faf31",
        "0xc9f816a1d72041784f4a073aea91a928c8f34c62",
        "0xca27b3cb98dbef164eda97e23ac4b4fcb6d4ccd4",
        "0xcc61eba43aba8a530db1bfa71536aab57881f300",
        "0xcf5156c378661988bae2704aeeaf3b99e46707c8",
        "0xcf7b94c9099d46d56b1270f795109010acf8d343",
        "0xd140d7c2dc434f24046bd238518fd72612ee8165",
        "0xd1a1573fd3a22d9b37e12cd437c9c44de247f8ff",
        "0xd1a21d0487a4e24fab1faeb30c3fdb68df03a1b2",
        "0xd4014a924add7f0a77258d288bec9bc7bc80955a",
        "0xd543395fa60d344629b261d9db729c243e39721f",
        "0xd864e6c18b98d97fd4623c95d04982cc1a4dc81c",
        "0xd982b2da3dfa83ddf623d0b0944280c621f097a5",
        "0xdab54e5deb3b7fcaf58139913afe29e4c4fd89d0",
        "0xdbe036e63cbc957301bfaae164e6e0685cccea49",
        "0xdda2b787abc18b66bebba9090a47f38d4694c452",
        "0xde60129b845f4c486ff3ce65523b25b1313b1a17",
        "0xdef688a3cc66e91ccc2eb31b161d2063bd6c89ce",
        "0xdf745abbf99aa5fe00c0464088342e788e50c0f9",
        "0xe2268b9234ed1d9ce77717a5e550120cf54b8d4b",
        "0xe32f4923c05d829aed9d82e0c53426461686e54c",
        "0xe860ec09420357cd79ed0278dfbcddc72a513a67",
        "0xe9ff077980784d92327c4071392a28e826e54921",
        "0xea781172bb35598760060fc51e0f70c3652f7b83",
        "0xedb7b1e92b8d3621b46843ad024949f10438374b",
        "0xedb94a7642b6c6843f30e183bcfe336efe0e0491",
        "0xef108281ee13503cdc57d087e77a7331ed5e3974",
        "0xefaec0c720234c508222997583ee31c1c488a50f",
        "0xf13d10a8e03ce4d801672a172814428b66217c12",
        "0xf1bee8834c4745726172dfbe9edc9ff08ef2245c",
        "0xf2a0c7f8ff61efaf3dad4609f81e105de2f84cc7",
        "0xf3415822094720775313ec49f53afad97193793e",
        "0xf5be6f39178bffcb6257ee8cdf2e1203ff5f38e4",
        "0xf5ff8412ecda367000e51d606989aaa5531f9b2a",
        "0xf93cfb992b99ee6b295da272feb2fe3bdeafae27",
        "0xfa1607b139b3811b4e4d3614f5b44942da1cb791",
        "0xfaa53353e39be90ab608376bb66415a5a9ccc2b9",
        "0xfb4a654d6151340ed5a0a3260602240aa8c05c7f",
        "0xfcb74de73c87855feef6a982a7ecd0977b398534",
        "0xfcf22a072feecd6c929136fc4002cb2caeafa152",
        "0xfd25636391e484f758c139a528be1ec1c0a6347d",
        "0xff276a0198bd9d8460b2855607de35545e4aa3e4",
    ),
    "0x1f02ffda2cd240629b81d4d2547ef53f5e28231a997d643ec3db96d06b0172ef": (
        "0x02aab2480a95c0ce0f1b90cba5d8347b73a3d00f",
        "0x0377e72127e5b37d116b742db3ba9c1c0411b631",
        "0x1d70e830a2fd5f6411030dcf2e83c4790e12567c",
        "0x1eeb33f734caf7b8c823760825bae2fb3acd0994",
        "0x2c7270e2bc0f9d339948e9704c000148a5f7e50d",
        "0x35b275c4f8ac2240bf9c63dcd352ed0190b81f3a",
        "0x35d3258281762088dedf655e96444cb201237f6e",
        "0x42c09d7b142f6a715c15b3e02264456510862da6",
        "0x4d98fd06c37326fc15aad5590302856f02fef010",
        "0x5ff244ac70830273d14a2a665b798214376f044f",
        "0x76aa48e560bb0cdb21940b33974d3c3f6caaa58b",
        "0x7adbca1ab249d322ff435d8872f61dda4b645419",
        "0x822c3175b8331a4c6130307677408bb2b7f12b6d",
        "0x840854977b55b14a0674bd76a316d56fca05e4a2",
        "0x8c6092ac322bdee7ebf9197dc4589396588ead82",
        "0x8ddd16541a7738f9e4cf267bb21db53d4101eeaa",
        "0x9c2b4e7d2cb45dd155c45f5bdb48d519c7bcc902",
        "0x9e0072fe2ffc0c03569e01ef819495bfae0d32f7",
        "0xa5c3dace9af11ac1c3cf0c6528edda25bbd5f392",
        "0xaf960a5d06dba58d8675a6241884b262b5fa7b8b",
        "0xb1cca52a24a89bd9f36f8f4b75de94bef70609d6",
        "0xbdcffed9fffde1687cbe74aac4d6ff7d635bed0f",
        "0xdbe036e63cbc957301bfaae164e6e0685cccea49",
        "0xef108281ee13503cdc57d087e77a7331ed5e3974",
        "0xef623407d4ddc88f5310095c1a1b443409869252",
        "0xf5ff8412ecda367000e51d606989aaa5531f9b2a",
        "0xf7104168cc3469897153ba3720c340aaed2cf99f",
        "0xfbcde23ad1fd7428863ef0fc1bb8195bc55f41ab",
    ),
}
SEEDED_TO = 77425474        # ここまでの Borrow は全部読み、借金の残る人だけを入れてある（公開 RPC）。単位はここから先を読む

DRY_ADDR = "0x00000000000000000000000000000000000fb0e2"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40
E18, E36 = 10 ** 18, 10 ** 36
MIN_NET_USD = 0.05
MIN_DEBT_USD = 20.0            # これより小さい借金は見張らない（塵）
NEAR_HF = 1.0005               # これ未満の借り手が居る間は、1 回の中で 1 秒ごとに読み直す
NEAR_SEC, NEAR_GAP = 24, 1.0
# 12-23：Flare の FXRP・WFLR は送るだけでガスを多く使う。75020275 の再現（2 本に分けて売る）は 840 万、WFLR に替えると 959 万。前の上限 600 万では、最後の確かめが必ず取り消されていた
SIM_GAS, SEND_GAS, GAS_FALLBACK = 16_000_000, 40_000_000, 10_000_000     # まとめて試すときの 1 通り分・最後の 1 本・見積もれないとき（ブロックの上限は 7,000 万）
FXRP_MIN, FXRP_MAX = 0.05, 50.0   # FXRP の値段（12-23 は約 0.77 ドル）。外なら 0 として、FXRP 借入の市場だけ数えない
PX_MIN, PX_MAX = 0.0005, 1.0  # FLR の値段（12-22 は約 0.004 ドル）がこの外なら読み違いとして数えない
REPLAY_MAX = 3                 # 1 回に再現する他人の清算の数
SIM_BATCH = 3                  # 1 回の eth_call でまとめて試す数
BLOCK = ["latest"]             # 読むブロック。replay の間だけ過去にする
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 10_000, 100, 3, 8
SCAN_EVERY_SEC = 60
MC_CHUNK = 200
MAX_MOVES = 12
SIZE_DIVS = (2, 4, 10, 20, 40, 100, 250)         # 全部では売り切れないとき、借金のこの分の 1 だけ返す形も試す
MAX_CANDIDATES = 4

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


MP = "(address,address,address,address,uint256)"
MK = "(uint128,uint128,uint128,uint128,uint128,uint128)"
HOP = "(address,uint8,address)"
LEG = "(uint256," + HOP + "[])"
S_RUN = sel("liquidate(" + MP + ",address,uint256,uint256," + LEG + "[]," + HOP + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_PARAMS, S_MKT, S_POS = sel("idToMarketParams(bytes32)"), sel("market(bytes32)"), sel("position(bytes32,address)")
S_PRICE, S_RATE, S_TS = sel("price()"), sel("borrowRateView(" + MP + "," + MK + ")"), sel("getCurrentBlockTimestamp()")
S_STATE, S_BAL = sel("globalState()"), sel("balanceOf(address)")
T_BORROW = "0x" + kec(b"Borrow(bytes32,address,address,address,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
NOT_ENOUGH = sel("NotEnoughProfit(uint256,uint256)")
REVERTS = {"0x" + sel(s).hex(): k for s, k in (("SwapShort(uint256,uint256)", "sim_revert_swap"), ("NotEnoughProfit(uint256,uint256)", "sim_negative"),
                                               ("BadRoute()", "sim_revert_swap"), ("TokenCallFailed()", "sim_revert_swap"))}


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
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "limit" in m or "too complex" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "does not exist" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls[i:i + MC_CHUNK]]])
        raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, BLOCK[0]])
        out += [bytes(b) if ok and len(b) >= 32 else None for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    return out


def word(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


# ---------- Morpho の計算 ----------

def with_interest(total, rate, dt):
    """前の更新から dt 秒たった今の借入の合計（Morpho の _accrueInterest・wTaylorCompounded と同じ）。"""
    if rate <= 0 or dt <= 0:
        return total
    a = rate * dt
    b = a * a // (2 * E18)
    return total + total * (a + b + b * a // (3 * E18)) // E18


def debt_of(shares, total, total_shares):
    """Morpho の toAssetsUp。"""
    return (shares * (total + 1) + total_shares + 10 ** 6 - 1) // (total_shares + 10 ** 6)


def limit_of(coll, price, lltv):
    """借りてよい上限（借入の通貨）。借金がこれを超えると清算できる。"""
    return coll * price // E36 * lltv // E18


def cross_in(p, ts, horizon=90 * 86400):
    """値段が動かないとき、あと何秒で利息だけで割れるか。割れていれば 0、horizon までに割れなければ None。"""
    def over(t):
        return debt_of(p["shares"], with_interest(p["tba"], p["rate"], ts + t - p["last"]), p["tbs"]) > p["limit"]
    if over(0):
        return 0
    if not over(horizon):
        return None
    lo, hi = 0, horizon
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if over(mid) else (mid, hi)
    return hi


def min_profit_for(profit, cost_units):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, cost_units * 3 // 2)))


# ---------- 読む ----------

def seed_id():
    """名簿の中身の印。12-30：文字数で見分けると、同じ長さのまま中身だけ直した時に、動いている状態へ入らない。"""
    return kec(json.dumps({m: sorted(xs) for m, xs in sorted(SEEDS.items())}).encode()).hex()[:16]


def known(state):
    n = seed_id()
    if state.get("seed_n") != n:                            # 種を足した版が動き始めたら、前から覚えている人に足す（前は最初の 1 回しか入れなかった）
        us = state.setdefault("users", {})
        for m, xs in SEEDS.items():
            us[m] = sorted(set(us.get(m, ())) | set(xs))
        state["seed_n"] = n
    return state["users"]


def load_markets(state, now):
    """市場の中身（変わらない）を、知らない市場の分だけ読む。"""
    ps = state.setdefault("params", {})
    need = [m for m in known(state) if m not in ps]
    for m, b in zip(need, multicall([(MORPHO, S_PARAMS + bytes.fromhex(m[2:])) for m in need]) if need else []):
        if b and len(b) >= 160:
            v = decode(["address", "address", "address", "address", "uint256"], b[:160])
            ps[m] = [v[0].lower(), v[1].lower(), v[2].lower(), v[3].lower(), v[4]]
    return ps


def prices(state, now):
    """{通貨: 1 枚のドル}。FLR と FXRP はプールの値段から（ドル換算だけに使う。清算の判定は Morpho のオラクル）。FLR が読めなければ空。"""
    c = state.get("px")
    if c and now - c["t"] < 60 and "x" in c:
        return {USDT0: 1.0, WFLR: c["p"], FXRP: c["x"]}
    b, bx = multicall([(PRICE_POOL, S_STATE), (FXRP_POOL, S_STATE)])
    p = (word(b) / 2 ** 96) ** 2 * 1e12 if b else 0.0
    r = (word(bx) / 2 ** 96) ** 2 * 1e12 if bx else 0.0     # 1 WFLR が何 FXRP か
    if not PX_MIN < p < PX_MAX:
        return {}
    x = p / r if r else 0.0
    x = x if FXRP_MIN < x < FXRP_MAX else 0.0
    state["px"] = {"t": now, "p": p, "x": x}
    return {USDT0: 1.0, WFLR: p, FXRP: x}


def usd(token, amount, px):
    return amount / 10 ** DECIMALS[token] * px.get(token, 0.0)


def markets_of(state, ps):
    """値段・売り道のある市場。"""
    return [m for m in known(state) if m in ps and ps[m][0] in DECIMALS and (ps[m][0], ps[m][1]) in PATHS]


def read(state, ps, only=None):
    """見張りの借り手を全部読む。→ (ブロックの時刻, [{key, market, user, debt, limit, hf, …}])"""
    pairs = only or [(m, x) for m in markets_of(state, ps) for x in known(state)[m]]
    ms = list(dict.fromkeys(m for m, _ in pairs))
    r = multicall([(MULTICALL3, S_TS)] + [(MORPHO, S_MKT + bytes.fromhex(m[2:])) for m in ms] + [(ps[m][2], S_PRICE) for m in ms]
                  + [(MORPHO, S_POS + bytes.fromhex(m[2:]) + pad(x)) for m, x in pairs])
    ts, n = word(r[0]) if r[0] else int(time.time()), len(ms)
    mk = {m: decode(["uint256"] * 6, b[:192]) for m, b in zip(ms, r[1:1 + n]) if b and len(b) >= 192}
    px = {m: word(b) for m, b in zip(ms, r[1 + n:1 + 2 * n]) if b}
    live = [m for m in mk if mk[m][2] and ps[m][3] != ZERO]
    rate = {m: word(b) for m, b in zip(live, multicall([(ps[m][3], S_RATE + encode([MP, MK], [tuple(ps[m]), tuple(mk[m])])) for m in live]) if live else []) if b}
    out = []
    for (m, x), b in zip(pairs, r[1 + 2 * n:]):
        if not b or len(b) < 96 or m not in mk or not px.get(m):
            continue
        shares, coll = word(b, 1), word(b, 2)
        if not shares or not coll:
            continue
        p = {"key": x + m, "market": m, "user": x, "mp": ps[m], "shares": shares, "coll": coll, "tba": mk[m][2], "tbs": mk[m][3], "last": mk[m][4],
             "rate": rate.get(m, 0), "limit": limit_of(coll, px[m], ps[m][4])}
        p["debt"] = debt_of(shares, with_interest(p["tba"], p["rate"], ts - p["last"]), p["tbs"])
        p["raw_debt"] = debt_of(shares, p["tba"], p["tbs"])
        p["hf"] = p["limit"] / max(p["debt"], 1)
        out.append(p)
    return ts, out


def paths_of(loan, coll, px):
    """担保の売り道を、売り場の深さ（通るプールが持つ、受け取る通貨のいちばん小さい額。ドル）の順に。→ [(深さ, 道)]"""
    ps = PATHS.get((loan, coll), ())
    q = [(tok, S_BAL + pad(pool)) for path in ps for pool, tok in path]
    got, out = iter(multicall(q)) if q else iter(()), []
    for path in ps:
        v = []
        for _, tok in path:
            b = next(got)
            v.append(usd(tok, word(b) if b else 0, px))
        if min(v) > 0:
            out.append((min(v), path))
    return sorted(out, key=lambda x: -x[0])


def legs_of(weights, paths):
    """重み → 契約に渡す売り道。割合の合計を 10000 にそろえる。"""
    tot = sum(weights)
    bps = [int(w * 10000 / tot) for w in weights]
    bps[bps.index(max(bps))] += 10000 - sum(bps)
    return [(x, [(pool, 0, tok) for pool, tok in p]) for x, p in zip(bps, paths) if x > 0]


# ---------- 試算 ----------

def liq_data(p, seized, shares, legs, min_profit, exit_hop=NO_EXIT):
    """本番で送るのと同じ calldata（live/Contract.sol の liquidate）。"""
    return S_RUN + encode([MP, "address", "uint256", "uint256", LEG + "[]", HOP, "uint256"],
                          [tuple(p["mp"]), p["user"], seized, shares, legs, exit_hop, min_profit])


def dry_override(owner=DRY_OWNER):
    """仮のアドレスに本番用の契約のコードを置く。slot 0 = owner、slot 1 = Morpho。"""
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): "0x" + pad(owner).hex(), slot(1): "0x" + pad(MORPHO).hex()}}}


def simulate(p, seized, shares, legs, exit_hop=NO_EXIT):
    """本番と同じ形の 1 本の eth_call。→ 利益（exit_hop があればその通貨、無ければ借入の通貨）。取り消しは理由の文字列。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, seized, shares, legs, 1, exit_hop).hex(), "gas": hex(SEND_GAS)}
    try:
        return int(rpc("eth_call", [tx, BLOCK[0], dry_override()]), 16)
    except RpcError as e:
        if not (e.data or "revert" in str(e).lower()):
            raise
        return REVERTS.get(e.data[:10], "sim_revert_protocol")


def simulate_many(p, jobs):
    """[(seized, shares, legs)] をまとめて試す。最低利益をわざと届かない値にすると、契約は NotEnoughProfit(利益, 最低) で取り消し、状態は元に戻る。
    だから 1 回の eth_call（Multicall3 が仮の owner）で何通りも、互いに影響なく試せる。→ [利益 か 理由の文字列]"""
    out, size, i = [], SIM_BATCH, 0
    while i < len(jobs):
        calls = [(DRY_ADDR, liq_data(p, a, b, legs, 2 ** 255)) for a, b, legs in jobs[i:i + size]]
        tx = {"to": MULTICALL3, "data": "0x" + (S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls])).hex(), "gas": hex(SIM_GAS * len(calls) + 1_000_000)}
        try:
            raw = rpc("eth_call", [tx, BLOCK[0], dry_override(MULTICALL3)], 40)
        except Exception:  # noqa: BLE001
            if size == 1:
                raise
            size = 1                                         # 重すぎて断られたら、1 つずつに落として続ける
            continue
        i += len(calls)
        for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]:
            b = bytes(b)
            v = word(b[4:]) if not ok and b[:4] == NOT_ENOUGH and len(b) >= 68 else 0
            out.append(v or REVERTS.get("0x" + b[:4].hex(), "sim_revert_protocol"))
    return out


def best_plan(p, px):
    """借金を全部返す形を、売り道の分け方を変えて試す。売り切れなければ小さく分ける。→ ((利益, seized, shares, legs, 割合) か None, 取り消しの理由の数)"""
    ps, kinds = paths_of(p["mp"][0], p["mp"][1], px), {}
    if not ps:
        return None, {"no_route": 1}
    depth, paths = [d for d, _ in ps], [x for _, x in ps]

    def run(jobs):
        """[(割合の名前, seized, shares, 重み)] をまとめて試し、いちばん良いもの。"""
        best = None
        for (part, seized, shares, w), v in zip(jobs, simulate_many(p, [(j[1], j[2], legs_of(j[3], paths)) for j in jobs])):
            if isinstance(v, str):
                kinds[v] = kinds.get(v, 0) + 1
            elif best is None or v > best[0]:
                best = (v, seized, shares, w, part)
        return best
    n = len(ps)
    sizes = [("full", 0, p["shares"]), ("coll", p["coll"], 0)] + [("1/%d" % d, 0, p["shares"] // d) for d in SIZE_DIVS if p["shares"] // d]
    # 1 段目：深さの割合で全部の道に分け、返す額だけを変えて並べて試す（大きすぎると売り切れず、小さすぎると残りが少ない）
    best = run([(*s, depth) for s in sizes])
    if not best:
        best = run([(*s, [1] + [0] * (n - 1)) for s in sizes])                       # 浅い道が壊れているときは、いちばん深い 1 本だけで
        if not best:
            return None, kinds
    # 2 段目：その額で、使う道の数を変える。3 段目：割合を 1 割ずつ動かす（2 回まで）
    same = (best[4], best[1], best[2])
    b2 = run([(*same, [d if i < m else 0 for i, d in enumerate(depth)]) for m in range(1, n)]) if n > 1 else None
    best = b2 if b2 and b2[0] > best[0] else best
    # 移動元を 1 本ずつ替えながら並べ、良くならなければ 2 回目は残りを試す（前は先頭 12 個が 1〜3 本目からの移動だけで、浅い 4・5 本目から減らす案を試さなかった、12-27）
    moves = []
    for _ in range(2 if n > 1 else 0):
        if not moves:
            w, tot = best[3], sum(best[3])
            for k in range(1, n):
                for a in range(n):
                    if w[a] > 0:
                        m = list(w)
                        step = min(w[a], tot * 0.1)
                        m[a] -= step
                        m[(a + k) % n] += step
                        moves.append(m)
        b2, moves = run([(*same, m) for m in moves[:MAX_MOVES]]), moves[MAX_MOVES:]
        if b2 and b2[0] > best[0]:
            best, moves = b2, []
        elif not moves:
            break
    return ((best[0], best[1], best[2], legs_of(best[3], paths), best[4]) if best else None), kinds


def evaluate(state, res, p, head, now, px):
    loan, flr = p["mp"][0], px[WFLR]
    exit_hop = EXITS[loan]
    row = {"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 6), "debt_usd": round(usd(loan, p["debt"], px), 2), "by_interest": int(p["raw_debt"] <= p["limit"])}
    res["candidates"].append(row)
    res["opportunities"] += 1
    best, kinds = best_plan(p, px)
    if not best:
        k = max(kinds, key=kinds.get)
        row["result"] = k
        return fail(res, k)
    loan_profit, seized, shares, legs, part = best
    profit = simulate(p, seized, shares, legs, exit_hop)         # 選んだ形を、本番と同じ送り方（利益は WFLR）でもう 1 回確かめる
    if isinstance(profit, str):
        row["result"] = profit
        return fail(res, profit)
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, seized, shares, legs, 1, exit_hop).hex()}
    try:
        gas = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    gp = int(rpc("eth_gasPrice", []), 16)
    if not gp:                                                   # ガス単価が分からないのに費用 0 の黒字にしない（12-27）
        return fail(res, "price_unreliable")
    gas_wei = gas * gp                                       # ガスも利益も FLR なので、そのまま比べられる
    cost = gas_wei / E18 * flr
    net = profit / E18 * flr - cost
    row.update({"result": "sim_ok", "profit": profit, "loan_profit_usd": round(usd(loan, loan_profit, px), 4), "gas": gas, "gas_usd": round(cost, 5), "net_usd": round(net, 5), "part": part, "bps": [x for x, _ in legs]})
    if net < MIN_NET_USD:
        return fail(res, "sim_negative" if net <= 0 else "dust_skipped")
    res["sim_positive_now"] += 1
    res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Flare の Morpho の清算 {p['user'][:10]} 純益 {net:.3f} ドル",
                                          "data": "0x" + liq_data(p, seized, shares, legs, min_profit_for(profit, gas_wei), exit_hop).hex()})
    eps = state.setdefault("episodes", {})
    if p["key"] not in eps:                                 # 同じ機会は 1 回だけ数える
        eps[p["key"]] = {"block": head, "net_usd": round(net, 5)}
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)


def replay(state, liqs, ps, px, res):
    """他人の清算を、その 1 つ前のブロックの状態で自分の契約でも試算する。自分の利益（est_net_usd）には入れない。
    healthy_before ＝ 1 つ前ではまだ割れていない（見えてから動く形では届かない）。positive ＝ 1 つ前で割れていて、残りがプラス。
    profit_usd は今の値段での換算（目安）。profit は借入の通貨（in）のままの額（12-27）。"""
    cum, last = state.setdefault("replay_cum", {}), state.setdefault("replay", [])
    for b, tx, by, key in liqs[-REPLAY_MAX:]:
        who, m = key[:42], key[42:]
        e = {"block": b, "tx": tx, "by": by}
        if m not in ps or (ps[m][0], ps[m][1]) not in PATHS:
            continue
        BLOCK[0] = hex(b - 1)
        try:
            rows = read(state, ps, [(m, who)])[1]
            p = rows[0] if rows else None
            e["hf"] = round(p["hf"], 6) if p else None
            if not p or p["debt"] <= p["limit"]:
                e["result"] = "healthy_before" if p else "unread"
            else:
                best, kinds = best_plan(p, px)
                e.update({"debt_usd": round(usd(ps[m][0], p["debt"], px), 1), "profit_usd": round(usd(ps[m][0], best[0], px), 2) if best else None, "profit": best[0] if best else None, "in": ps[m][0][:8], "result": "positive" if best else max(kinds, key=kinds.get)})
        except Exception as ex:  # noqa: BLE001
            e["result"], e["error"] = rpc_kind(ex), str(ex)[:120]
        finally:
            BLOCK[0] = "latest"
        c = cum.setdefault(e["result"], [0, 0.0])
        c[0] += 1
        c[1] = round(c[1] + (e.get("profit_usd") or 0), 2)
        last.append(e)
    state["replay"] = last[-10:]
    res["replay_cum"], res["replay_last"] = cum, state["replay"][-5:]


# ---------- 他人の清算と新しい借り手 ----------

def scan(state, head, res):
    """新しい側の Borrow・Liquidate を読む。→ 他人の清算 [(ブロック, 取引, 清算者, 借り手 + 市場)]"""
    users, tip, liqs = known(state), head - LOG_LAG, []
    state.setdefault("fwd", SEEDED_TO)
    for _ in range(FWD_CHUNKS):
        chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
        frm, to = state["fwd"], min(state["fwd"] + chunk - 1, tip)
        if frm > to:
            break
        try:
            logs = rpc("eth_getLogs", [{"address": MORPHO, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_BORROW, T_LIQ]]}]) or []
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs:" + str(e)[:110])
            state["chunk"] = max(MIN_CHUNK, chunk // 4)
            break
        state["chunk"] = min(LOG_CHUNK, chunk * 2)
        for lg in logs:
            t, m = lg["topics"], lg["topics"][1].lower()
            who = "0x" + (t[2] if t[0] == T_BORROW else t[3])[-40:].lower()
            if who not in users.setdefault(m, []):
                users[m].append(who)
            if t[0] == T_LIQ:
                liqs.append((int(lg["blockNumber"], 16), lg["transactionHash"], "0x" + t[2][-40:].lower(), who + m))
        state["fwd"] = to + 1
    return liqs


def judge(state, liqs, res):
    """先に依頼を出せる試算をしていた → won、見張っていたのに出せていなかった → lost、見張りの外 → unknown。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    eps = state.setdefault("episodes", {})
    for b, tx, by, key in liqs:
        e = eps.get(key)
        if e and e["block"] < b:
            r = "won_race"
        elif key in state.get("watched", []) and b > state.get("first_block", b):
            r = "lost_race"
            fail(res, "race_lost")
        else:
            r = "unknown"
        cum[r] += 1
        eps.pop(key, None)
        state["takes"] = (state.get("takes") or [])[-14:] + [{"block": b, "tx": tx, "by": by, "user": key[:42], "race": r, "ours": e}]


def _step(state, res):
    now = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    res.update({"head": head, "sim_positive_now": 0, "candidates": []})
    state.setdefault("first_block", head)
    liqs = []
    if now - state.get("scan_t", 0) >= SCAN_EVERY_SEC:
        state["scan_t"] = now
        liqs = scan(state, head, res)
        judge(state, liqs, res)
    ps = load_markets(state, now)
    px = prices(state, now)
    if not px:
        return fail(res, "price_unreliable")
    looks, stuck = 0, list(state.get("stuck") or [])            # 試して利益が出なかった人（古く試した順）
    while True:
        ts, rows = read(state, ps)
        looks += 1
        rows = [p for p in rows if usd(p["mp"][0], p["debt"], px) >= MIN_DEBT_USD]
        bad = sorted((p for p in rows if p["debt"] > p["limit"]), key=lambda p: -usd(p["mp"][0], p["debt"], px))
        near = min((p["hf"] for p in rows if p["debt"] <= p["limit"]), default=9.0)
        # 割れる寸前の人が居る間は、次の回を待たずに 1 秒ごとに読み直す。前の回に試して売れなかった人（焦げ付きなど）が残っていても、見張りは続ける（12-27）
        if any(p["key"] not in stuck for p in bad) or near >= NEAR_HF or time.time() - now > NEAR_SEC:
            break
        time.sleep(NEAR_GAP)
    if looks > 1:
        head = res["head"] = int(rpc("eth_blockNumber", []), 16)
    state["watched"] = [p["key"] for p in rows]
    # 新しく割れた人が先、次に前に試したのが古い人（借金の多い 4 人が売れないままだと、5 人目からは一度も試されなかった、12-27）
    turn = {k: i for i, k in enumerate(stuck)}
    picks = sorted(bad, key=lambda p: turn.get(p["key"], -1))[:MAX_CANDIDATES]
    state["stuck"] = [k for k in stuck if k in {p["key"] for p in bad} - {p["key"] for p in picks}]
    for p in picks:
        n = res["sim_positive_now"]
        try:
            evaluate(state, res, p, head, now, px)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:110])
        if (res["candidates"] or [{}])[-1].get("result") and res["sim_positive_now"] == n:      # 通信の失敗は、試したことにしない
            state["stuck"].append(p["key"])
    if not bad:
        fail(res, "no_opportunity")
    eps, keys = state.setdefault("episodes", {}), {p["key"] for p in bad}
    for k in list(eps):
        if k in keys:
            eps[k].pop("gone_block", None)
        elif "gone_block" not in eps[k]:
            eps[k]["gone_block"] = head                     # 健全に戻った・取られた（取られた分は次のログ読みで数える）
        elif head - eps[k]["gone_block"] > 5000:
            del eps[k]
    replay(state, liqs, ps, px, res)
    close = sorted(rows, key=lambda p: p["hf"])[:5]
    res.update({"watching": len(rows), "liquidatable": len(bad), "looks": looks, "flr_usd": round(px[WFLR], 6), "fxrp_usd": round(px[FXRP], 4), "race_cum": state.get("race_cum"),
                "last_takes": (state.get("takes") or [])[-5:], "episodes": dict(list(eps.items())[-5:]), "n_known": sum(len(x) for x in known(state).values()),
                "nearest": [{"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 5), "debt_usd": round(usd(p["mp"][0], p["debt"], px), 2),
                             "next_cross_sec": cross_in(p, ts)} for p in close],
                "soon": soon(rows, ts, px), "by_market": {m[:10]: [sum(p["market"] == m for p in rows), round(sum(usd(p["mp"][0], p["debt"], px) for p in rows if p["market"] == m))] for m in markets_of(state, ps)},
                "skipped_markets": sorted(m[:10] for m in known(state) if m in ps and m not in markets_of(state, ps)),
                "scan": {"fwd": state.get("fwd"), "chunk": state.get("chunk")}, "sec": round(time.time() - now, 2)})


def soon(rows, ts, px, n=5):
    """値段が動かないとき、利息だけで先に割れる順（割れる時刻は unix 秒）。相手はこの秒のブロックの先頭に入る。"""
    v = [(cross_in(p, ts), p) for p in rows if p["hf"] < 1.03]
    v = sorted((x for x in v if x[0] is not None), key=lambda x: x[0])[:n]
    return [{"user": p["user"], "market": p["market"][:10], "at": ts + t, "days": round(t / 86400, 2), "debt_usd": round(usd(p["mp"][0], p["debt"], px), 2)} for t, p in v]


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# live/Contract.sol の実行後のコード（solc 0.8.24・optimizer 200。テストがソースと一致することを確かめる）
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610085575f3560e01c80638da5cb5b116100585780638da5cb5b146100d7578063cf7ea19614610101578063d8fbc83314610114578063fa461e3314610089575f80fd5b80632c8958f6146100895780637a4e4ecf1461009e5780638824e6ab146100b15780638ae6e75014610089575b5f80fd5b61009c610097366004611224565b610127565b005b61009c6100ac366004611289565b6101a7565b6100c46100bf3660046112c9565b6101ec565b6040519081526020015b60405180910390f35b5f546100e9906001600160a01b031681565b6040516001600160a01b0390911681526020016100ce565b61009c61010f366004611391565b610377565b6001546100e9906001600160a01b031681565b6003546001600160a01b03163314158061014a57506003546001600160a01b0316155b806101585750600254600114155b1561017657604051630d84beff60e31b815260040160405180910390fd5b5f8085136101845783610186565b845b6004549091506101a0906001600160a01b03163383610670565b5050505050565b5f546001600160a01b031633146101d1576040516330cd747160e01b815260040160405180910390fd5b5f546101e89083906001600160a01b031683610670565b5050565b5f80546001600160a01b03163314610217576040516330cd747160e01b815260040160405180910390fd5b6002541561023857604051633ef3337560e01b815260040160405180910390fd5b61024f858561024a60208d018d6113d8565b610755565b60016002555f61026260208b018b6113d8565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156102a6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102ca91906113fa565b90506102da8a8a8a8a8a8a6108cf565b6102f26102ea60208c018c6113d8565b828686610984565b5f60025591506001600160a01b0389167fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b361033060208d018d6113d8565b61034060408e0160208f016113d8565b604080516001600160a01b039384168152929091166020830152810185905260600160405180910390a25098975050505050505050565b6001546001600160a01b0316331415806103945750600254600114155b156103b257604051630d84beff60e31b815260040160405180910390fd5b5f80806103c184860186611525565b6040516370a0823160e01b815230600482015292955090935091505f906001600160a01b038516906370a0823190602401602060405180830381865afa15801561040d573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061043191906113fa565b90505f5b82518110156105b35782515f9061044d8360016116ca565b1461048c57612710848381518110610467576104676116e3565b60200260200101515f01518461047d91906116f7565b610487919061170e565b6104f2565b6040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156104ce573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104f291906113fa565b9050855f5b858481518110610509576105096116e3565b602002602001015160200151518110156105a85761055e868581518110610532576105326116e3565b602002602001015160200151828151811061054f5761054f6116e3565b60200260200101518385610b4a565b9250858481518110610572576105726116e3565b602002602001015160200151818151811061058f5761058f6116e3565b60209081029190910101516040015191506001016104f7565b505050600101610435565b506040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa1580156105f8573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061061c91906113fa565b90508781101561064e5760405163ba0e3cc360e01b815260048101829052602481018990526044015b60405180910390fd5b6001546106669085906001600160a01b03168a61102d565b5050505050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916106cb919061174f565b5f604051808303815f865af19150503d805f8114610704576040519150601f19603f3d011682016040523d82523d5f602084013e610709565b606091505b50915091508115806107375750805115801590610737575080806020019051810190610735919061176a565b155b156101a057604051631fa04fcd60e11b815260040160405180910390fd5b5f8215806107635750600883115b156107815760405163c4c321d160e01b815260040160405180910390fd5b5f5b838110156108a6575f85858381811061079e5761079e6116e3565b90506020028101906107b09190611789565b6107be90602081019061179d565b9150508015806107ce5750600381115b8061084e5750836001600160a01b03168686848181106107f0576107f06116e3565b90506020028101906108029190611789565b61081090602081019061179d565b61081b6001856117e1565b81811061082a5761082a6116e3565b905060600201604001602081019061084291906113d8565b6001600160a01b031614155b1561086c5760405163c4c321d160e01b815260040160405180910390fd5b85858381811061087e5761087e6116e3565b90506020028101906108909190611789565b61089b9035846116ca565b925050600101610783565b5080612710146108c95760405163c4c321d160e01b815260040160405180910390fd5b50505050565b6001546001600160a01b031663d8eabcb8878787876108f460408501602086016113d8565b61090160208e018e6113d8565b898960405160200161091694939291906117f4565b6040516020818303038152906040526040518663ffffffff1660e01b815260040161094595949392919061194f565b60408051808303815f875af1158015610960573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061066691906119f2565b6040516370a0823160e01b81523060048201525f9081906001600160a01b038716906370a0823190602401602060405180830381865afa1580156109ca573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109ee91906113fa565b90508481116109fd575f610a07565b610a0785826117e1565b9150855f610a1860208701876113d8565b6001600160a01b031614158015610a2e57505f83115b15610af857610a4c610a4536879003870187611a14565b8885610b4a565b9250610a5e60608601604087016113d8565b6040516370a0823160e01b81523060048201529091505f906001600160a01b038916906370a0823190602401602060405180830381865afa158015610aa5573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ac991906113fa565b905086811115610af65760405163ba0e3cc360e01b81526004810182905260248101889052604401610645565b505b83831015610b235760405163c7cdcdad60e01b81526004810184905260248101859052604401610645565b8215610b40575f54610b409082906001600160a01b031685610670565b5050949350505050565b5f811580610b6d5750826001600160a01b031684604001516001600160a01b0316145b15610b8b5760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610bd3573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bf791906113fa565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610d33578551600380546001600160a01b039283166001600160a01b0319918216811790925560048054938916939091169290921790915563128acb0830838781610c7e5773fffd8963efd1fc6a506488495d951d5263988d25610c85565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610cec573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d1091906119f2565b5050600380546001600160a01b0319908116909155600480549091169055610fad565b856020015160ff16600103610dbc5785516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a906044015b602060405180830381865afa158015610d91573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610db591906113fa565b9250610f15565b856020015160ff16600203610e03578551604051630ea099c160e01b8152600481018690526001600160a01b03878116602483015290911690630ea099c190604401610d76565b856020015160ff16600303610efc575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610e53573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e779190611a44565b50915091505f8084610e9c57826001600160701b0316846001600160701b0316610eb1565b836001600160701b0316836001600160701b03165b90925090505f610ec3896103e56116f7565b905080610ed2846103e86116f7565b610edc91906116ca565b610ee683836116f7565b610ef0919061170e565b97505050505050610f15565b60405163c4c321d160e01b815260040160405180910390fd5b610f2385875f015186610670565b5f8082610f3157845f610f34565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610f94575f80fd5b505af1158015610fa6573d5f803e3d5ffd5b5050505050505b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610ff5573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061101991906113fa565b61102391906117e1565b9695505050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b17905292518392918716916110869161174f565b5f604051808303815f865af19150503d805f81146110bf576040519150601f19603f3d011682016040523d82523d5f602084013e6110c4565b606091505b50915091508115806110f257508051158015906110f25750808060200190518101906110f0919061176a565b155b1561111057604051631fa04fcd60e11b815260040160405180910390fd5b825f0361111e575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691611175919061174f565b5f604051808303815f865af19150503d805f81146111ae576040519150601f19603f3d011682016040523d82523d5f602084013e6111b3565b606091505b5090925090508115806107375750805115801590610737575080806020019051810190610735919061176a565b5f8083601f8401126111f0575f80fd5b5081356001600160401b03811115611206575f80fd5b60208301915083602082850101111561121d575f80fd5b9250929050565b5f805f8060608587031215611237575f80fd5b843593506020850135925060408501356001600160401b0381111561125a575f80fd5b611266878288016111e0565b95989497509550505050565b6001600160a01b0381168114611286575f80fd5b50565b5f806040838503121561129a575f80fd5b82356112a581611272565b946020939093013593505050565b5f606082840312156112c3575f80fd5b50919050565b5f805f805f805f80888a036101a08112156112e2575f80fd5b60a08112156112ef575f80fd5b5088975060a089013561130181611272565b965060c0890135955060e089013594506101008901356001600160401b038082111561132b575f80fd5b818b0191508b601f83011261133e575f80fd5b81358181111561134c575f80fd5b8c60208260051b8501011115611360575f80fd5b60208301965080955050505061137a8a6101208b016112b3565b915061018089013590509295985092959890939650565b5f805f604084860312156113a3575f80fd5b8335925060208401356001600160401b038111156113bf575f80fd5b6113cb868287016111e0565b9497909650939450505050565b5f602082840312156113e8575f80fd5b81356113f381611272565b9392505050565b5f6020828403121561140a575f80fd5b5051919050565b634e487b7160e01b5f52604160045260245ffd5b604080519081016001600160401b038111828210171561144757611447611411565b60405290565b604051601f8201601f191681016001600160401b038111828210171561147557611475611411565b604052919050565b5f6001600160401b0382111561149557611495611411565b5060051b60200190565b803560ff811681146114af575f80fd5b919050565b5f606082840312156114c4575f80fd5b604051606081018181106001600160401b03821117156114e6576114e6611411565b60405290508082356114f781611272565b81526115056020840161149f565b6020820152604083013561151881611272565b6040919091015292915050565b5f805f60608486031215611537575f80fd5b6115418435611272565b833592506115526020850135611272565b602084013591506001600160401b0360408501351115611570575f80fd5b6040840135840185601f820112611585575f80fd5b611597611592823561147d565b61144d565b81358082526020808301929160051b840101888111156115b5575f80fd5b602084015b818110156116a7576001600160401b03813511156115d6575f80fd5b803585016040818c03601f190112156115ed575f80fd5b6115f5611425565b602082013581526001600160401b0360408301351115611613575f80fd5b6040820135820191508b603f83011261162a575f80fd5b61163a611592602084013561147d565b602083810135808352908201919060600284016040018e81111561165c575f80fd5b6040850194505b80851015611688576116758f866114b4565b8352602083019250606085019450611663565b50806020840152505080865250506020840193506020810190506115ba565b50508093505050509250925092565b634e487b7160e01b5f52601160045260245ffd5b808201808211156116dd576116dd6116b6565b92915050565b634e487b7160e01b5f52603260045260245ffd5b80820281158282048414176116dd576116dd6116b6565b5f8261172857634e487b7160e01b5f52601260045260245ffd5b500490565b5f5b8381101561174757818101518382015260200161172f565b50505f910152565b5f825161176081846020870161172d565b9190910192915050565b5f6020828403121561177a575f80fd5b815180151581146113f3575f80fd5b5f8235603e19833603018112611760575f80fd5b5f808335601e198436030181126117b2575f80fd5b8301803591506001600160401b038211156117cb575f80fd5b602001915060608102360382131561121d575f80fd5b818103818111156116dd576116dd6116b6565b5f606080830160018060a01b03808916855260208189168187015260408460408801528388855260808801905060808960051b8901019450895f5b8a81101561191257898703607f190183528135368d9003603e19018112611854575f80fd5b8c01803588528785018682013536839003601e19018112611873575f80fd5b9091018681019190356001600160401b0381111561188f575f80fd5b8a8102360383131561189f575f80fd5b898801879052908190525f908a8a015b818310156118fd5783356118c281611272565b8a16815260ff6118d3858b0161149f565b1689820152878401356118e581611272565b8a1681890152928b0192600192909201918b016118af565b9950505092850192509084019060010161182f565b50949c9b505050505050505050505050565b5f815180845261193b81602086016020860161172d565b601f01601f19169290920160200192915050565b5f610120873561195e81611272565b6001600160a01b03908116845260208901359061197a82611272565b908116602085015260408901359061199182611272565b90811660408501526060890135906119a882611272565b166060840152608088810135908401526001600160a01b03871660a08401528560c08401528460e0840152806101008401526119e681840185611924565b98975050505050505050565b5f8060408385031215611a03575f80fd5b505080516020909101519092909150565b5f60608284031215611a24575f80fd5b6113f383836114b4565b80516001600160701b03811681146114af575f80fd5b5f805f60608486031215611a56575f80fd5b611a5f84611a2e565b9250611a6d60208501611a2e565b9150604084015163ffffffff81168114611a85575f80fd5b80915050925092509256fea26469706673582212202c40a1a4b9430ab3bd2a5b411bdce9acf946eae2b54afb385ce1ed12fea7332564736f6c63430008180033"

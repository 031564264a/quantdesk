"""fb_liq_morpho_katana：Katana の Morpho（0xd50f2dff…8abc）の清算を、元手なし・同じ取引の中で担保を 2〜3 段で売って返す形で試算する paper の単位。

純益は paper（試算）だけ。本番の送信はまだ 1 回も無い。作り手：builder-fable-pc（2026-12-23）。この単位は鍵を持たず送信もしない。
まねた相手（稼ぎ手 earner-fable-pc が 12-23 に公開ノードの受領書で確認。どれも借入を返し、担保を Uniswap v3 型のプールで 2 段に売り、残りが契約に残る）：
  契約 0xcd57d32446afe2c735854cc9fdb15ca19e16cfec（12-05 の値下がりで 64 件）：
    0x2e8ab53b6286a80d0795fa114d42372154fa892b2e7830e2b5d5c1ac06b34b59（ブロック 49,682,783。返済 146.84 vbUSDC・担保 0.00341492 vbWBTC → vbETH → vbUSDC、残り +0.948671 vbUSDC）
    0x5ba947427fb820104685f3ccfd15ab47e265c1fc9777b330d87510c23eba1e26（49,682,313。返済 86.78 vbUSDC、残り +0.123185 vbUSDC、ガス 0.0000218 ETH）
  契約 0xa8fcef0f8959befccd10060df57e51fad3fb44cc：0x5820778acf9f978ed59c742d5818c98af158144c25e83d2e5f014c4bb89fdd84（weETH → vbETH → vbUSDC → vbUSDT、残り +0.691232 vbUSDT）
  契約 0xc08f0815e1e6e22f86573d39c0bbccdba7b969eb：0x1ca95b07a3933bd22cb46ae82940925b39f1a00da4ef18008cf5f94e04dff464（返済 895.11 vbUSDC、残り +0.009584 vbETH。この形は下の道では再現できない）
  ほかの呼び手：0xecace9cf70b7528a6fe0e48e11209ab2022a381c（68 件）・0xfa6e9cac8a8bc4c22c6fd96c1e58e2518409321f（27 件）・0xfbf7559998b9a2b3ec8621ee9e48e2a36b7ce6ba（15 件）
再現（12-23、katana.drpc.org、この契約のコードを仮の番地に置いた eth_call）：0x2e8ab53b… の 1 つ前のブロックで同じ担保の量 → +0.949099 vbUSDC（相手 +0.948671）。
  30 ブロック前は SwapShort（売って 148.33 ＜ 返済 148.58）。「清算できる」と「売って黒字」は別で、プールの値段がオラクルに追いつくまで待つ形になる。
相手は 1 回 50〜900 ドルずつ取る。この単位も返済を小さい方から刻んで試し、いちばん残る大きさを選ぶ（担保を取り切らなくてよい。残りは次の回）。
いま（12-23）いちばん近いのは vbWBTC の市場の健全度 1.25（借金 2,928 ドル）、大口は 1.50（131,124 ドル）。BTC が約 20% 下がるまで機会は 0 の見込み。
健全度は、市場の前の更新からの利息を足して見る（market() の合計は更新の時の値のまま）。借り手は健全度 1.1 未満だけ毎回、残りは 5 分に 1 回読む。
割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import re
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_morpho_katana"
CHAIN = "katana"
RELAY = "http://127.0.0.1:8545/paper/katana"

MORPHO = "0xd50f2dfffd62f94ee4aed9ca05c61d0753268abc"
VBUSDC = "0x203a662b0bd271a6ed5a60edfbd04bfce608fd36"
VBUSDT = "0x2dca96907fde857dd3d816880a0df407eeb2d2f2"
VBETH = "0xee7d8bcfb72bc1880d0cf19822eb0a2e6577ab62"
DECIMALS = {VBUSDC: 6, VBUSDT: 6}                          # 利益（借入の通貨）を残してよい通貨。どちらも 1 ドルとして数える
FACTORY = "0x203e8740894c8955cb8950759876d7e7e45e04c1"     # 相手が売ったプールの工場（Uniswap v3 型。uniswapV3SwapCallback で払いを求める）
FEES = (100, 500, 3000, 10000)
PRICE_POOL = "0x2a2c512beaa8eb15495726c235472d82effb7a6b"  # vbUSDC/vbETH 0.05%（token0 = vbUSDC）。相手が売ったプール。ガス代のドル換算にも使う
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
# 借金が残っている 294 人・21 市場（12-23 に position() で確かめた）：12-05 に清算のあった 6 市場は全期間の Borrow の印 5,597 件から 268 人、
# ほかの 15 市場（借入が vbUSDC・vbUSDT）は稼ぎ手が読んだブロック 41,282,205〜51,282,205 の Borrow から 26 人（それより古い借り手は scan_back がさかのぼって覚える）
SEEDS = {
    "0xcd2dc555dced7422a3144a4126286675449019366f83e9717be7c2deb3daae3e": (
        "0x000ddc0e1bbfd22d2f0909d4638fec62aafea106",
        "0x013d9ff1e41557c6e15b0908500fdc45759885e3",
        "0x0432337365d89c0d73f1d0cb263791f8f1b98d43",
        "0x05d1d0e0a090bac05e7959c0ab647b15e3a20484",
        "0x09ea224099aefd88543de8bf4b0ebfde262a560e",
        "0x0a61d4587a6eca3c636db4fb7b6c611ad9ea4a53",
        "0x13f210c8baf5f5dbaff3e917e2e5a49e73bbaf12",
        "0x14bcd9da052cdc6fe0b9446d5a616d5b7b4d4550",
        "0x16ef04260ca959c75bd8d4247874517c9cf74d12",
        "0x19f184b42f59ec220d11bfee1096465fd2e0c4b5",
        "0x1ab234c5365551ddfdc9fc7bba21139f4558eff6",
        "0x1b4fb79fbe9c64735644fe6ba8059fb076cdf21d",
        "0x2214ca234ae9d6efdba8812387256950e5d23e5f",
        "0x24ccc59077a80ab571bc782ed6d454593e899e5a",
        "0x24d6ece441f8abe21b78b31f5d919566aa5b0563",
        "0x25bd0b1a7ca009e8f1dd2a1870fa274414bd6d5f",
        "0x285e6e07ce1bcd84cc9b6f2ef661de222899eb23",
        "0x2f0a321aa8a7c1aadb0094e8c6b0d6665a9bd717",
        "0x2f3dd9a1de63aad24413fdb53e8743219abcacdd",
        "0x336e3d60cd414b73247e9a8448dc083bd38acd50",
        "0x354321eaa60588c148195ae26de875b82710e2e3",
        "0x3ab435d08b7278ef729eb26a4e8ccff15cd02c90",
        "0x3c1f72c28718e3e4e4fa4906aa39e05e65ddbe10",
        "0x487f09e8504f148429aa03b3a743f9bbb27df5b6",
        "0x48b63725b0111c1bd9f36d777fe5cd5c3a3e9454",
        "0x4e264ee6080bfc6ec89bca450938b42f89e2ff98",
        "0x5558d84d090cd6a6b16834d0814e67d620ed8366",
        "0x56d5c4b67966efcacf9188fe74b4399372d1499e",
        "0x5c7ddd39085db823294ec890ca8bbb63c97c5351",
        "0x5d4f2fc44c89a3faf6455cc5fa78ed89bbaa22c6",
        "0x5e73db576902084f7b7bc0c099ef6eedefa20bf6",
        "0x60bb6c88efceb08cf95a64bb51be322c57934e07",
        "0x673317d45f25b0831e7a68e3f7e4c0dd2c618890",
        "0x6f7e861b4dfc55357360ad2ada01bb8fc4eec80f",
        "0x73d2a0f9c543b6dd7066e58621c5974b872c6374",
        "0x7437b84889af87a60fe1f40d691da4becce0ae1e",
        "0x76c1e8e91dd6e9fa0328e545eab6ea774f53c157",
        "0x7eafd9e26abe81b456d7620a93d732ecd94dcee5",
        "0x86d8fe0a99c11cc7cb05c722c455101fc5d7f41f",
        "0x8a902f4216c12394499662846928fbfc1c127f4c",
        "0x8c839aefab35f90d73579bcf91c9b7b146466415",
        "0x8daf5d971c5394db1c6aeaf05e5e339b1c61b64b",
        "0x92ee32937f3a86bb897e3b15de55078f18cb7cb2",
        "0x93a5efb36c92bf6b853e469d73513050c8fe4f43",
        "0x991e61a1c2cb2062c3e7de9f3aa2e197f0519cc7",
        "0x9e33ca003fc49ed2f30f3dd04b57c906683785bd",
        "0xa0520140b8ab778d35090d2affb31e7884df0b58",
        "0xa432d59ff7f3c1ef82a10e8d3cda78b31e605f3e",
        "0xa69bfd278a9edd4750d37dd3d5648b3c2aeaa059",
        "0xaaafcc120f19f565c3d799c2e7e66a807a4d3add",
        "0xaabfb4e8e17202c8b4365524941ffc717b28f9e9",
        "0xacc91d60343e694b0480d62f75a6b2add0b7e288",
        "0xae22fb17473dbcea57b2579cda9041fadcbf78db",
        "0xb31301a26351d3c95a8e27c2ab04a45893c7eb6b",
        "0xb378207ab46aa2105eb1cb94ae8a5bab57316de1",
        "0xb4b27119ae8b4ffc65e695aec4a2593d17735818",
        "0xba9d886546b7e11a016e289a764229b4fafd66b9",
        "0xbadaaaf7f5d6cfaa1e69b87e4698442bb0689b67",
        "0xbbb76535b40d5372fc0c6f368d223b9b31cfa88d",
        "0xbd3df1969b930ac3521552af2947cef0c1638107",
        "0xbebae7cfc138be7547ff7c7eef7dbdb25c64112d",
        "0xc04bc1996320f27c0a6018cb370c9469a9dd3a4c",
        "0xc0ab1fa8e7bf423223858d6f468b61a6a026998e",
        "0xc0c3513476bcbeb06df29a5a7d9abdfdacb1183c",
        "0xc32e01b7041f7d3c45569d23998a1556c97491ea",
        "0xc6bff3a6295939c3ed0e02bb36955e14a9a552a8",
        "0xd42aa370fcd06c683b7154ffa799a8e00ac0121e",
        "0xd4fad466135253832dccf3218bec73e7b9cecc9e",
        "0xdb6c18087cb71164f9b47981d684e68c697b319e",
        "0xdb9e930f11d56ca3657910c9fc539bc5c8aaa0c3",
        "0xdba723bfb735a65fc7a5b1cc03ec4edb3514b4b7",
        "0xddcc23e114403d7af8ee517fc9b256a9ba18ba1c",
        "0xe0bb2c51a9903736a91981292821d48e1535d223",
        "0xe5c71c71694ff27d5f3b8a1b1e24a6dffa0e6b3a",
        "0xe722c3c80ede12ccbc306bded591d70ed844f291",
        "0xed92063044f9004b27f2da5c6ed5afc1cb0188f9",
        "0xedc66382f1e7fe11c259761cbddbdcb995bf472e",
        "0xf6d72651c7bb6a11103c7e9bd03a1eba4a93f367",
        "0xf71a7a036644ee7d432062acd6e1d8b5768b3aa8",
        "0xf892b2e169747c2da57fff2ed1961b885f3e03ae",
        "0xf8992a1f4e302460bd49a1646ee315d810235212",
        "0xf8e203cb912e1afe2fd026befd2896dfbfb2656e",
    ),
    "0x9f24e1fc2d1779d1e741327e109de381321e2ed862f295221043ceac2576b76e": (
        "0x75a1253432356f90611546a487b5350cef08780d",
        "0xa69bfd278a9edd4750d37dd3d5648b3c2aeaa059",
    ),
    "0xbb4fb94ca819744df6a8f3932fffad47d31e8d76d3c48216878295c4cf588caf": (
        "0x19f184b42f59ec220d11bfee1096465fd2e0c4b5",
        "0x97b418f3f1abe6810bed881cfc298491f4b93bf6",
        "0xbbff7c2df218839895695c6d13bbfd4acdf8191d",
    ),
    "0x2fb14719030835b8e0a39a1461b384ad6a9c8392550197a7c857cf9fcbd6c534": (
        "0x013d9ff1e41557c6e15b0908500fdc45759885e3",
        "0x01d92acf6ea23892b056418738f3816f5396c4eb",
        "0x032c6a9b9cc3fbf46ddf62274e6c3dd9d2627af6",
        "0x07371dfecbb2497acd5d1f960e072f0d7aa835b5",
        "0x0778808793cac1372d1e9aa6af0f6a0f5325fa11",
        "0x0792d26fe1f844ce4a4c79822a889f0e1a225c4a",
        "0x0a61d4587a6eca3c636db4fb7b6c611ad9ea4a53",
        "0x0b24dc8537340dcf4ff89f522f32ceb6395ef396",
        "0x0f476f28479a24e7a1917123be0b5434095849c6",
        "0x13cc6719ae3d8a7c951e92b0ac27d3b50ade7c2d",
        "0x1724446b57091116f677a4098f89bd17d739ef21",
        "0x175e7f51312c90d017b28308b66111041e76f358",
        "0x188129e4c5061d599b0839a0f88f01cc791f9135",
        "0x18ba195f02ebe711f423a09a2bfc2ad575576019",
        "0x1af26d91e078e1b36049a76fec2368056d101f8c",
        "0x216e7a2afc7206a560b1cff735c148aa21df7eb9",
        "0x2245c733dd052343b60f44130a25c9f574a696d4",
        "0x22b908c2fea7a1e6043ffcdbc77d660d4d326961",
        "0x233a7314333248741134ffc390f9cf4d3f0d3d4d",
        "0x24d6ece441f8abe21b78b31f5d919566aa5b0563",
        "0x2697ac9beff6c1ad974eb77255a8a420300417af",
        "0x2d9a1d2c74b20a1be24ffc4e680a716fcc068f8f",
        "0x2f083f150bdbc5ff10f424a7044762a3d5ec052d",
        "0x3021a59f56cae360183c40965d7059a4a73a7ba7",
        "0x33df574ffd6bb4e9ad9859d84446b4cefa7d5e0a",
        "0x34b494aed18d709d1f84d58682aa89fb53361842",
        "0x34ca07db523c2ea867bd1d1dccc46de3eb6daae3",
        "0x35856d76f488dde751ccc213e1c8c5b836f10d3d",
        "0x36e4272d906dc9bd50e459ab3c8d6935fa56b2a8",
        "0x3773bcf38078a2c220f7d9073a3610e13bab3f66",
        "0x37c595b0910699e6683d3f0db5f3836940ea95d7",
        "0x3957682e1f50d08a359522527ad9e708dd2d2a05",
        "0x3ab435d08b7278ef729eb26a4e8ccff15cd02c90",
        "0x3bbf020bf3b4dcf5bcf4704c71a1d9d3017142ac",
        "0x3e7e835d416a1976547e7940fd10b2239aa23548",
        "0x406149cb165db1a0c1c8aa8d9310c4f36a7d6864",
        "0x40693f5883921684d2dce68089c3dda14035e96b",
        "0x4260c0d175789017216d4d9e0f61e356c767d24d",
        "0x462bbbd98ff9bd45f1c52cb78601d50f43851bed",
        "0x46b72614c8ecce5648851a521520d388a620111a",
        "0x48126c48f9ea786e44e2da83de614f601abdac2f",
        "0x48a4efe011c8e874e3cbeac23bb6325dee29f727",
        "0x4976040086b1110040471dc1515f91b99033a805",
        "0x49b8f87dded1eb695b2edd50f545c83f61f33831",
        "0x4ab88515fd84289d8aab1464753775e90695e944",
        "0x4b711e5a2c7630f6408b0489503d0e04a4218974",
        "0x4cfe272400935a525806cfb3621819933c02df03",
        "0x4d662babceaefe2d80d82be35aef1ceffb0816f4",
        "0x4d6aea790db2a3e861029c372e6298b180d9e802",
        "0x4ef360394a033a3f88ea02b7aa9fa2dc4947c260",
        "0x4f6d85981c5ff66a807da3e6d5552b48a4140127",
        "0x5167a730621677f1945bdc6242fcf313107472dc",
        "0x529f786b6cc026ce88ee866a0de859283c216e50",
        "0x54e3c18c2367ce4fa1478645679696496426370b",
        "0x571a70b2be8643313c0fd032861a762d21ba9e90",
        "0x58fbd4eb6247564a73ca83e6a50e19efb1c0cbb1",
        "0x5a869f0acb023493e8dbe97d5a93bad891618686",
        "0x5ac77b0c05fccfde3bf4e6443ddba3346ebd12ac",
        "0x5e6e57b02fcef28607a0efca2e16c61401d49e0d",
        "0x61cfaa80817924ff93c791841a7c774d4820b999",
        "0x632e6502663511ded488b3ba4e62cea12f2ff931",
        "0x64b0aadffa69cb949480a78e917233d83f27cee3",
        "0x65a96d88811eb6aa6464be3e9522088e613bd0cc",
        "0x66d235defa48e658fa809869bc2d4ed547808b65",
        "0x66e00e8210d375abebe0a21bdad6b6f9419de3d8",
        "0x6704284221179b58aebc7ff940d876b81de094c7",
        "0x673317d45f25b0831e7a68e3f7e4c0dd2c618890",
        "0x682f49fc67784bc514791bcf075b0d7ce89da3f8",
        "0x6a725819bae3ce3da3eb7b34b9a2a85b1f37534e",
        "0x6ae9eef910a819b4d1fedb36f4701c418aeff594",
        "0x6e0a31fcfe54ae7260b429f84cca7b46b8fe166f",
        "0x722ac38b9e64e5973108eae8faf9b6f7961b74f9",
        "0x73a213df0f967dcb6b9dde0cb2462c128d3fc580",
        "0x755a883a97834007379b42c5565a41b8e267ceb0",
        "0x7841708ee45e96464bbd5ec53f2f0b5671e720c2",
        "0x78da5b62dcc8876bc97dc96dcf4d0b340ce33551",
        "0x79481b2d94cb17f3cdfd550d4981689fed25e784",
        "0x79cb07c3225422891ce81fa0d9ff42aec1f7a8aa",
        "0x7b940cc6e58b5a6faf537a04ab53e9c06ff82746",
        "0x7df953d6be5fd9532a7e829cdfb72d2a9ab27000",
        "0x7f7a8754ff6a5debb5ed7aef4aa8046ea401adcf",
        "0x815c822b202bc13380b6698c2b70340a8111392e",
        "0x828c02f2a708406e5bf9b871dedc49628f495072",
        "0x830f4ed4de433cd0420da20b8e95fa1196da59a8",
        "0x89bfc13a3d5c93809339878f21d9b4e4c252d0e9",
        "0x8a0c098e896fa309828a35ce714403d23cbbcf3a",
        "0x8d34485f90ee5ddb28d5ca9b30c9a69f15fee436",
        "0x8d789b7a8876c13e932db427cacbbc15cf9099e8",
        "0x8e975a66ece24f3805898d1755828673ba449a7e",
        "0x917d43db7e44d6be0cb26a29df14f92fd6944561",
        "0x9257c3c7139cc1fd890fc24e43a85d60e5a39d42",
        "0x92b531831354d453c37c2cdae4e93fb2d959e495",
        "0x93eed7bfd7d36d1b88ce008370631dd18d735dc5",
        "0x973d93054c5bd820c1cf4426660ed41840d5f6fe",
        "0x99f52ed2b7918c6d2051eedaa2e941c7569760d3",
        "0x9a636278919aebc8c72eefecb4335e5531e75a1d",
        "0x9a75e4b607ea0ab30f129bf8e65bc86dc171df95",
        "0x9ab05dd6a0599ebc39d803c61a6cd34c55b5c3aa",
        "0x9adfb11af29666298771fbb307123be7825ac403",
        "0x9b4fa92cc7ea17d2ccd77cb32ad3a9ea7ef5dc64",
        "0x9d8fcfe97ff0d25545c43115e8f39927dc7936c6",
        "0x9d915ceb820b5243d4a609f149799b540ecd5c67",
        "0xa2636f5e3e2f63c3ca3b50a97ac3d9aa7fce8fd0",
        "0xa432d59ff7f3c1ef82a10e8d3cda78b31e605f3e",
        "0xa43744832846fac24dbb20f09b84253720e8d6fb",
        "0xa61342a4811c140d802285c39920745c2c7aeb30",
        "0xa67a10e4233267f3dd87577662fd227e6786f7bd",
        "0xa82b1c2a033999557c38fe1cf1f9b2880b6910ad",
        "0xaad34160998f94b8f59e90e49c08aa4b880b2226",
        "0xab3b52d11b02e13f7d421d6d7ccb4d0fc7ff2515",
        "0xabb3639ac7ea3fbd7e9bfd4d8fd46cad6c3056f6",
        "0xad473047035e0aa0f3395b845fafe57b50f170ba",
        "0xae22fb17473dbcea57b2579cda9041fadcbf78db",
        "0xb2b256b1ef6bf434cf84c5886a657e653cd362b8",
        "0xb378207ab46aa2105eb1cb94ae8a5bab57316de1",
        "0xb378273190f974e017d13db074976d55f57e0d20",
        "0xb44f1ef447cfa7fc238fd68ee6b33198a056eda7",
        "0xb4b27119ae8b4ffc65e695aec4a2593d17735818",
        "0xb78a48658642e77942495f16993b94303c361661",
        "0xba15e9b644685cb845af18a738abd40c6bcd78ed",
        "0xbbc8b79ebf6bc302b41236ad5eed4c0a4a48daa4",
        "0xc169522a3f4d7ac8f864932a380cffbfd8f931fb",
        "0xcb44ccfbc39bd7e3095641d2a710501a0ed0c960",
        "0xcbe78790e211d77a71389050acd9332f12821911",
        "0xcd1b870143d63f0a7c3b577994740587bfd88033",
        "0xcd8fb84ea08c067dcf1812a4cd229f30b7244df2",
        "0xce24321d0544f2873d028342a66e9998fb487e1b",
        "0xcefc959dbb39e6aab48fa3c32c10f01dd2204baf",
        "0xd0575ae9f313bd8983ca17aa3941ff4031bce140",
        "0xd08496b29f853d0f3d85afd6c0191f1d78dd7bd8",
        "0xd10964d3f1abbcf94a58321f0743480a633ee8d2",
        "0xd1e6c567fa1cb3094ea4da79a40325552668c4e7",
        "0xd203dd67393363661735a7acbbc81d1a16f5158b",
        "0xd2330de2ccf1a5873becc22b3f7a01961596152b",
        "0xd2f3b7d73445fef32bea2e1e6311a6f7f052c718",
        "0xd8c31bfe46800dce48e0372c77a637b945060310",
        "0xd97d2cf803e5261e1dc0273fae48328be2ea1242",
        "0xd9a65720ca15ff6adc30e431a7a2c4c364a397e8",
        "0xdb57fdf5fd24a9d0e1ea94552eb2c7bdcb28fa27",
        "0xdc0fa82114c4886446d8f8f852bc07e88a15a171",
        "0xdc549aa330f9c6bfcb18fb5f8005c51dbba5680a",
        "0xddcc23e114403d7af8ee517fc9b256a9ba18ba1c",
        "0xe15380184daa87d645a723ac3eb6c0d898aba3e4",
        "0xe53103f01343c03fd972020339e49ea46dfd4f95",
        "0xe65bc9d90619e0f98fdb6bda851aaa19e054355a",
        "0xe6d3678a3706a2cd4f1c17b94422b0d735e1ff0e",
        "0xe879205fba1754e4c50e5237d5fcdd9411b3445d",
        "0xe8e182da4c2514527296b9ca1115c25058078fe0",
        "0xe910fe62727f667ae3f63ba2c9abef196f8970be",
        "0xea60ae5328f5c9250b0ecb9150eb1dbae746f409",
        "0xeab427d0530e6317c3abb2bd301fccc1cf2eb8de",
        "0xed92063044f9004b27f2da5c6ed5afc1cb0188f9",
        "0xf36eb9091898702598a8dffc7f3fe1cd46bebf93",
        "0xf4231972c482d61d9c7e2ecc2bc91f3552f27ba4",
        "0xf42b999c714044707d88da2a84d881dbf084480a",
        "0xf631f45e0786a1f3e074fa1063de48d001dbaa9a",
        "0xf66d2a66ccddc3f705d0f0a576d8c796bd74a34b",
        "0xf93024091e567b98b264e80decabcad5e8dcdf87",
        "0xf9346c2cfd24541af4c54c8ef2e5aa6f3d4834c1",
        "0xfc9e05ac17ddc6f49180529c6ba837b1f71dab32",
        "0xfd5b0928bb188f87c04d82a9cee6a9987e6252a1",
        "0xfd8164542c45a77f75908f45452a8be8f19aabd0",
    ),
    "0xbd48214a2f12e951da20ad0b8fd83b611c693b5bbaa280b68ba4075678f2a138": (
        "0x077d47b802773d171b96b976ef73e817c5dffa38",
        "0x0edc7c1f72ac9a9a30776bac5e5772a373e3bdea",
        "0x2bb639d9d44928238ff7ffffe7f809ae80ccfe4a",
        "0x30c0e6d9febe0a828b433e4c092ae35d748fe7c1",
        "0x3e68aed94c80ea7822082a0ed9201e77f006f13f",
        "0x67c912ff560951526bffdff66dfbd4df8ae23756",
        "0x9422afdd3836a598bbf720fed4db4dd27d94d4ae",
        "0x990a853fc51015d567aa1f57eb23adebf2ec2c03",
        "0xb378207ab46aa2105eb1cb94ae8a5bab57316de1",
        "0xb95940785699cec3ba3a6fe9da58f3012cbfe42b",
        "0xcb37f1fe07988e6ff6c21b28b986fed13ebfa549",
        "0xd08496b29f853d0f3d85afd6c0191f1d78dd7bd8",
        "0xdb579446097d33a809daf8acecfdd29a1c239935",
    ),
    "0x76e311d4b0e2e6ae88ad9bab18063452a6d39837d7104c430ff62457b91cb2cb": (
        "0x08fbbd722421674603f8062e6b916f65015920f5",
        "0xc51fefb9ef83f2d300448b22db6fac032f96df3f",
        "0xdd0a537ebbdc26d3312da75245d987b9f4ec0c34",
        "0xee8df38386aa85be55fdf1460a61d656c51a5e3b",
        "0xf631f45e0786a1f3e074fa1063de48d001dbaa9a",
        "0xfdf3b3b1cfe5f4967daba1719693d589ba790c1c",
    ),
    "0x08f67ef41398456dbc5ff72d43c8b6f7917abfd01498a9fc6c89dabe6eb78b8c": (
        "0x00c71444ad8d1b2ef892db3af2e3d66e3acf7341",
        "0x29dc6933ebe463c634eab9b2b9f1dc93727ecf08",
        "0x5af8e967b04ac4525677777d5856d1c6723923c0",
        "0x94902c7d22e0ba9327cedb351a429f7f09a13d46",
        "0xab53369e91dcfc275744dc0a30bd3e363b2785e0",
        "0xdb6c18087cb71164f9b47981d684e68c697b319e",
        "0xdfd870a9c8b1a619a600a1216f10a4060520608e",
        "0xef31f43e9cbe65e9f2622283cfcd663e62c35597",
    ),
    "0x0a8f3fd0965bfa6e94339cca629bec6ddac99f697ac74d808aa2d9f2c46b5f68": (
        "0x75a1253432356f90611546a487b5350cef08780d",
    ),
    "0x1bebf9f2a2bd43ebc9467c037aa9b8a3cc0804f005a37976a06f95521a4ccf68": (
        "0x2f60514b6e2477a87840d9770eb093c5736ec954",
        "0xedb7b1e92b8d3621b46843ad024949f10438374b",
    ),
    "0x1d5c1b4562d31973ace7005cda499198175ed4df590e5c30d03b22f9c2233683": (
        "0x2f60514b6e2477a87840d9770eb093c5736ec954",
        "0xedb7b1e92b8d3621b46843ad024949f10438374b",
    ),
    "0x3a22063bd258f3f75e3135cac4ec53435dfa5b47b3d5173bb8fd5278e6c1b305": (
        "0x863d22e9114d7b0fc9998fc8d3091bbac6fd4efa",
    ),
    "0x4b7a328d4c03ea974acac4a4c5f092870afe707df88aa4c5d834f93d96894050": (
        "0xf2959c4b64dc9639fd03663290190388f7727f96",
    ),
    "0x6691cdcadd5d23ac68d2c1cf54dc97ab8242d2a888230de411094480252c2ed3": (
        "0x27b1db60adfc0e2633fd0522c6208d6b0359603b",
        "0x55a6514978e8f72691454617ad187065f729d07e",
    ),
    "0x913c787d438ca1dab5f5485c2d2d6e2aa2dfee47a5f02edd11331ad25b219dcf": (
        "0x68d9ec9bc32a932500dfce0a1ee22a5116bdc76d",
    ),
    "0x95f193f8f999718f3ce043249f12bfaea07458aae5343fc8d6355792cc17fa6c": (
        "0x5321d7296fe0e7cae533a090dcda6e00f0499df0",
    ),
    "0x9e03fc0dc3110daf28bc6bd23b32cb20b150a6da151856ead9540d491069db1c": (
        "0x3ce2889656b4d3c3a540efbc2c828996357ef303",
    ),
    "0xa0cd6b9d1fcc6baded4f7f8f93697dbe7f24f6e1fc22602a625c7a80b8e8e6ef": (
        "0x68bb24241e58d4b77d2a70d8488eaf6754abefea",
        "0x7ef58f73b708d852eb461924fe3951803e03e3f0",
    ),
    "0xc715b319c48d69c9b176297a1ae175d61e4facb4e9a2c00ffd00026c5a54a5da": (
        "0x75a1253432356f90611546a487b5350cef08780d",
    ),
    "0xd4ab732112fa9087c9c3c3566cd25bc78ee7be4f1b8bdfe20d6328debb818656": (
        "0xae22fb17473dbcea57b2579cda9041fadcbf78db",
    ),
    "0xe92be41d66ac51b51d60ccf46cefb2ea3abb2c64ab4f9d5864e82a3b3d582cdd": (
        "0x75a1253432356f90611546a487b5350cef08780d",
    ),
    "0xea8f588be62079a1ad874bf7c7217166b323e0fe8ea3e59b584430ed1b859ace": (
        "0x1a90d8f5a0a09d11b651835bbb25bfed7a4e6478",
    ),
}
SEEDED_TO = 51_281_921         # ここまでの Borrow は上のとおり読んである。単位はここから先を読む（ほかの市場は、新しい Borrow が出たときに覚える）

DRY_ADDR = "0x00000000000000000000000000000000000fb0e2"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40
E18, E36 = 10 ** 18, 10 ** 36
MIN_NET_USD = 0.05
MIN_DEBT_USD = 5.0             # これより小さい借金は見張らない（塵）
NEAR_HF = 1.003                # これ未満の借り手が居る間は、1 回の中で 1 秒ごとに読み直す
NEAR_SEC, NEAR_GAP = 24, 1.0
HOT_HF, FULL_EVERY_SEC = 1.1, 300      # 健全度がこれ未満の人だけ毎回読む。全員は 5 分に 1 回
SIM_GAS, GAS_FALLBACK = 3_000_000, 700_000
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 10_000, 100, 3, 8
SCAN_EVERY_SEC, POOL_TTL = 60, 6 * 3600
BACK_CHUNK, BACK_MIN, BACK_FLOOR = 500_000, 1_000, 1     # 古い側の Borrow のさかのぼり（rpc.katana.network は 50 万ブロックを 1 回で返した）。1 回の読みで 1 区間
MC_CHUNK = 200
LADDER_USD = (50, 150, 400, 1000, 2500, 6000)   # 1 回の返済の大きさ（相手は 50〜900 ドル）。小さい方から試し、利益が増えなくなったら止める
MAX_CANDIDATES = 4
RESEND_SEC = 300               # 同じ借り手・同じ状況の依頼は、この秒数は出し直さない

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
S_RUN = sel("liquidate(" + MP + ",address,uint256,uint256," + HOP + "[],uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_PARAMS, S_MKT, S_POS = sel("idToMarketParams(bytes32)"), sel("market(bytes32)"), sel("position(bytes32,address)")
S_PRICE, S_RATE, S_TS = sel("price()"), sel("borrowRateView(" + MP + "," + MK + ")"), sel("getCurrentBlockTimestamp()")
S_POOL, S_SLOT0, S_BAL = sel("getPool(address,address,uint24)"), sel("slot0()"), sel("balanceOf(address)")
# Borrow(id, caller, onBehalf, receiver, …) は id・onBehalf・receiver が indexed、Liquidate(id, caller, borrower, …) は id・caller・borrower が indexed（12-23 に公開ノードのログで確かめた）
T_BORROW = "0x" + kec(b"Borrow(bytes32,address,address,address,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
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
        raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"])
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


def ladder(p):
    """試す大きさ（seizedAssets, repaidShares）を小さい順に。刻み（LADDER_USD）→ 借金を全部 → 担保を全部（担保が足りない人）。"""
    unit = 10 ** DECIMALS[p["mp"][0]]
    out = [(0, p["shares"] * t * unit // p["debt"]) for t in LADDER_USD if t * unit * 10 < p["debt"] * 9]
    return [s for s in out if s[1]] + [(0, p["shares"]), (p["coll"], 0)]


# ---------- 読む ----------

def known(state):
    if "users" not in state:
        state["users"] = {m: sorted(us) for m, us in SEEDS.items()}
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


def eth_usd(state, now):
    c = state.get("eth")
    if c and now - c["t"] < 60:
        return c["p"]
    b = multicall([(PRICE_POOL, S_SLOT0)])[0]
    x = (word(b) / 2 ** 96) ** 2 if b else 0.0               # vbUSDC の最小単位 1 つあたりの wei
    p = 1e12 / x if x else 0.0
    p = p if 100 < p < 100_000 else 0.0
    if p:
        state["eth"] = {"t": now, "p": p}
    return p


def usd(token, amount):
    return amount / 10 ** DECIMALS[token]


def pairs_of(state, ps, hot_only):
    """読む相手。hot_only なら、前に読んだ健全度が HOT_HF 未満の人と、まだ読んだことの無い人だけ。"""
    hf = state.setdefault("hf", {})
    return [(m, x) for m in known(state) if m in ps and ps[m][0] in DECIMALS for x in known(state)[m] if not hot_only or hf.get(x + m, 0) < HOT_HF]


def read(state, ps, pairs):
    """pairs の借り手を読む。→ (ブロックの時刻, [{key, market, user, debt, limit, hf, …}])"""
    ms = sorted({m for m, _ in pairs})
    r = multicall([(MULTICALL3, S_TS)] + [(MORPHO, S_MKT + bytes.fromhex(m[2:])) for m in ms] + [(ps[m][2], S_PRICE) for m in ms]
                  + [(MORPHO, S_POS + bytes.fromhex(m[2:]) + pad(x)) for m, x in pairs])
    ts, n = word(r[0]) if r[0] else int(time.time()), len(ms)
    mk = {m: decode(["uint256"] * 6, b[:192]) for m, b in zip(ms, r[1:1 + n]) if b and len(b) >= 192}
    px = {m: word(b) for m, b in zip(ms, r[1 + n:1 + 2 * n]) if b}
    live = [m for m in mk if mk[m][2] and ps[m][3] != ZERO]
    rate = {m: word(b) for m, b in zip(live, multicall([(ps[m][3], S_RATE + encode([MP, MK], [tuple(ps[m]), tuple(mk[m])])) for m in live]) if live else []) if b}
    kept = state.setdefault("rate", {})                      # 12-27：金利が読めない回は 0 でなく前に読めた値を使う（0 だと、利息で割れた人を見落とす）
    kept.update(rate)
    out, hf = [], state.setdefault("hf", {})
    for (m, x), b in zip(pairs, r[1 + 2 * n:]):
        if not b or len(b) < 96 or m not in mk or not px.get(m):
            continue
        shares, coll = word(b, 1), word(b, 2)
        if not shares or not coll:
            hf[x + m] = 99.0                                  # 借金なし（次に全員を読むときまで外す）
            continue
        p = {"key": x + m, "market": m, "user": x, "mp": ps[m], "shares": shares, "coll": coll, "tba": mk[m][2], "tbs": mk[m][3], "last": mk[m][4],
             "rate": kept.get(m, 0), "limit": limit_of(coll, px[m], ps[m][4])}
        p["debt"] = debt_of(shares, with_interest(p["tba"], p["rate"], ts - p["last"]), p["tbs"])
        p["raw_debt"] = debt_of(shares, p["tba"], p["tbs"])
        p["hf"] = p["limit"] / max(p["debt"], 1)
        hf[p["key"]] = round(min(p["hf"], 99.0), 4)
        out.append(p)
    return ts, out


def routes(state, now, coll, loan):
    """担保 → 借入の通貨の道（最大 3 段）。工場が返すプールだけ、区間ごとに受け取る側の残高がいちばん多いプール。
    直の道・vbETH を挟む道（相手の形）・vbUSDC を挟む道・vbETH → vbUSDC を挟む道（借入が vbUSDT のときの相手の形）。"""
    memo = state.setdefault("routes", {})
    c = memo.get(coll + loan)
    if c and now - c["t"] < POOL_TTL:
        return c["r"]
    paths = [[coll, loan], [coll, VBETH, loan], [coll, VBUSDC, loan], [coll, VBETH, VBUSDC, loan]]
    paths = [p for i, p in enumerate(paths) if len(set(p)) == len(p) and p not in paths[:i]]
    legs = sorted({(a, b) for p in paths for a, b in zip(p, p[1:])})
    q = [(a, b, f) for a, b in legs for f in FEES]
    raw = multicall([(FACTORY, S_POOL + encode(["address", "address", "uint24"], [a, b, f])) for a, b, f in q])
    got = [("0x" + x[12:32].hex()) if x else ZERO for x in raw]
    real = [(a, b, p) for (a, b, _), p in zip(q, got) if p != ZERO]
    bals = multicall([(b, S_BAL + pad(p)) for _, b, p in real]) if real else []
    bal = [word(b) if b else 0 for b in bals]
    best = {leg: [p for _, p in sorted(((v, p) for (a, b, p), v in zip(real, bal) if (a, b) == leg and v), reverse=True)] for leg in legs}
    rs = [[[best[leg][0], 0, leg[1]] for leg in zip(p, p[1:])] for p in paths if all(best[leg] for leg in zip(p, p[1:]))]
    rs += [[[x, 0, loan]] for x in best[(coll, loan)][1:2]]     # 直の道だけ 2 番目のプールも
    short = None in raw or None in bals                     # 12-27：読めなかったプールがある回の道は不完全。前の道があればそれを使い、6 時間でなく 1 分だけ覚える
    if short and c and c["r"]:
        rs = c["r"]
    memo[coll + loan] = {"t": now - POOL_TTL + 60 if short else now, "r": rs}
    return rs


# ---------- 試算 ----------

def liq_data(p, seized, shares, route, min_profit):
    """本番で送るのと同じ calldata（live/Contract.sol の liquidate）。"""
    return S_RUN + encode([MP, "address", "uint256", "uint256", HOP + "[]", "uint256"],
                          [tuple(p["mp"]), p["user"], seized, shares, [tuple(h) for h in route], min_profit])


def dry_override():
    """仮のアドレスに本番用の契約のコードを置く。slot 0 = owner、slot 1 = Morpho。"""
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): "0x" + pad(DRY_OWNER).hex(), slot(1): "0x" + pad(MORPHO).hex()}}}


def simulate(p, seized, shares, route):
    """→ 利益（借入の通貨）。取り消しは RpcError。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, seized, shares, route, 1).hex(), "gas": hex(SIM_GAS)}
    return int(rpc("eth_call", [tx, "latest", dry_override()]), 16)


def try_sim(p, seized, shares, route, kinds):
    """→ 利益。契約の取り消しは None（理由を kinds に数える）。中継の失敗はそのまま上げる。"""
    try:
        return simulate(p, seized, shares, route)
    except RpcError as e:
        if not (e.data or "revert" in str(e).lower()):
            raise
        k = REVERTS.get(e.data[:10], "sim_revert_protocol")
        kinds[k] = kinds.get(k, 0) + 1
        return None


def best_size(p, rs, kinds):
    """返済を小さい方から刻んで試す。→ (利益, seized, shares, 道, 試した回数) か None。
    いちばん小さい大きさで道を選び、その道で大きくしていく。利益が増えなくなるか取り消されたら止める（プールの深さで頭打ちになる）。最後にほかの道も同じ大きさで比べる。
    12-27：最小の大きさから増えなければ 2 番目の道で、比べて別の道が勝てばその道で、続きを大きくする（前は、浅い道が最小の大きさで首位だと、深い道を大きくせずに終わった）。"""
    sizes, best, n, first = ladder(p), None, 0, []
    seized, shares = sizes[0]
    for r in rs:
        n += 1
        profit = try_sim(p, seized, shares, r, kinds)
        first.append((profit, r))
        if profit is not None and (best is None or profit > best[0]):
            best = (profit, seized, shares, r)
    if best is None:
        # 刻みで売れないとき：担保が足りない人（借金を返す形は Morpho が断る）だけ、担保を全部取る形を試す
        for r in rs[:2]:
            n += 1
            profit = try_sim(p, p["coll"], 0, r, kinds)
            if profit is not None and (best is None or profit > best[0]):
                best = (profit, p["coll"], 0, r)
        return best + (n,) if best else None
    route = best[3]

    def grow(r, last, rest):
        nonlocal best, n
        for seized, shares in rest:
            n += 1
            profit = try_sim(p, seized, shares, r, kinds)
            if profit is None or profit <= last:
                break
            last = profit
            if profit > best[0]:
                best = (profit, seized, shares, r)
    grow(route, best[0], sizes[1:-1])
    if (best[1], best[2]) == sizes[0]:
        for profit, r in sorted((x for x in first if x[0] is not None and x[1] is not route), key=lambda x: -x[0])[:1]:
            grow(r, profit, sizes[1:-1])
        return best + (n,)
    for r in rs:
        if r is not route:
            n += 1
            profit = try_sim(p, best[1], best[2], r, kinds)
            if profit is not None and profit > best[0]:
                best = (profit, best[1], best[2], r)
    if best[3] is not route:
        grow(best[3], best[0], sizes[sizes.index((best[1], best[2])) + 1:-1])
    return best + (n,)


def evaluate(state, res, p, head, now, eth):
    loan, coll = p["mp"][0], p["mp"][1]
    row = {"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 6), "debt_usd": round(usd(loan, p["debt"]), 2), "by_interest": int(p["raw_debt"] <= p["limit"])}
    res["candidates"].append(row)
    res["opportunities"] += 1
    if not eth:                                             # ガス代をドルに直せない回は、費用 0 の黒字にしない
        row["result"] = "price_unreliable"
        return fail(res, "price_unreliable")
    rs = routes(state, now, coll, loan)
    if not rs:
        row["result"] = "no_route"
        return fail(res, "no_route")
    kinds = {}
    best = best_size(p, rs, kinds)
    if not best:
        k = max(kinds, key=kinds.get) if kinds else "sim_revert_protocol"
        row["result"] = k
        return fail(res, k)
    profit, seized, shares, r, row["sims"] = best
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, seized, shares, r, 1).hex()}
    try:
        gas = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    cost = gas * int(rpc("eth_gasPrice", []), 16) / E18 * eth
    net = usd(loan, profit) - cost
    row.update({"result": "sim_ok", "profit": profit, "in": loan[:8], "hops": len(r), "gas": gas, "gas_usd": round(cost, 5), "net_usd": round(net, 5),
                "part": round(shares / p["shares"], 3) if shares else 0})
    if net < MIN_NET_USD:
        return fail(res, "sim_negative" if net <= 0 else "dust_skipped")
    res["sim_positive_now"] += 1
    # 同じ借り手・同じ状況（持分・担保・利益がほぼ同じ）の依頼は RESEND_SEC の間は出し直さない
    sent, last = state.setdefault("sent", {}), state.setdefault("sent", {}).get(p["key"])
    same = last and last["shares"] == p["shares"] and last["coll"] == p["coll"] and abs(profit - last["profit"]) * 5 <= last["profit"] and now - last["t"] < RESEND_SEC
    if not same:
        units = int(cost * 10 ** DECIMALS[loan])
        sent[p["key"]] = {"shares": p["shares"], "coll": p["coll"], "profit": profit, "t": now}
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Katana の Morpho の清算 {p['user'][:10]} 純益 {net:.3f} ドル",
                                              "data": "0x" + liq_data(p, seized, shares, r, min_profit_for(profit, units)).hex()})
    eps = state.setdefault("episodes", {})
    if p["key"] not in eps:                                 # 同じ機会は 1 回だけ数える
        eps[p["key"]] = {"block": head, "net_usd": round(net, 5)}
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)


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


BACK_LIMIT_RE = re.compile(r"more than (\d+) chunks of (\d+)")
BACK_NO_ARCHIVE = ("Archive requests", "missing trie node", "pruned")
BACK_PAUSE_SEC = 1800


def scan_back(state, res):
    """古い側の Borrow を 1 区間だけさかのぼって、借り手を覚える（6 市場のほかは 41,282,205 より前を読んでいない）。断られたら幅を 4 分の 1 にして次の回に。"""
    top = state.setdefault("back", SEEDED_TO - 1)
    if top < BACK_FLOOR:
        return
    if time.time() < state.get("back_pause_until", 0):       # 提供元に古いログが無い間は、さかのぼりだけ休む（エラーに数えない）
        return
    cap = min(BACK_CHUNK, state.get("back_cap") or BACK_CHUNK)   # 中継が教えた 1 回の幅の上限（12-23：Katana は 100×40、Unichain は 1000×40）
    chunk = max(BACK_MIN, min(cap, state.get("back_chunk", cap)))
    frm = max(BACK_FLOOR, top - chunk + 1)
    try:
        logs = rpc("eth_getLogs", [{"address": MORPHO, "fromBlock": hex(frm), "toBlock": hex(top), "topics": [T_BORROW]}], 40) or []
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        lim = BACK_LIMIT_RE.search(msg)
        if lim:                                              # 「needs more than 40 chunks of 100」＝上限は 40×100。次からその幅で読む（広げて断られるのを繰り返さない）
            state["back_cap"] = state["back_chunk"] = max(BACK_MIN, int(lim.group(1)) * int(lim.group(2)))
            res["back_cap"] = state["back_cap"]
            return
        if any(k in msg for k in BACK_NO_ARCHIVE):           # 古いログを持たない提供元。30 分休む
            state["back_pause_until"] = time.time() + BACK_PAUSE_SEC
            res["back_paused"] = msg[:80]
            return
        fail(res, rpc_kind(e), "back:" + msg[:110])
        state["back_chunk"] = max(BACK_MIN, chunk // 4)
        return
    users = known(state)
    for lg in logs:
        m, who = lg["topics"][1].lower(), "0x" + lg["topics"][2][-40:].lower()
        if who not in users.setdefault(m, []):
            users[m].append(who)
    state["back"], state["back_chunk"] = frm - 1, min(cap, chunk * 2)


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
        state.get("sent", {}).pop(key, None)                # 状況が変わった：次に黒字なら依頼を出し直してよい
        state["takes"] = (state.get("takes") or [])[-14:] + [{"block": b, "tx": tx, "by": by, "user": key[:42], "race": r, "ours": e}]


def worth_usd(p):
    """清算で動かせる額（ドル）＝借金と担保の値段の小さい方。担保の値段は、借りてよい上限（limit）を lltv で割り戻す。
    担保がほぼ 0 の貸し倒れは、借金が大きくても取るものが無い（12-23 paper-judge。Katana で 4 人が試算の枠を毎回ふさぎ、割れる寸前の 1 秒ごとの読み直しも止めていた）。"""
    return usd(p["mp"][0], min(p["debt"], p["limit"] * E18 // max(p["mp"][4], 1)))


def _step(state, res):
    now = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    res.update({"head": head, "sim_positive_now": 0, "candidates": []})
    state.setdefault("first_block", head)
    if now - state.get("scan_t", 0) >= SCAN_EVERY_SEC:
        state["scan_t"] = now
        judge(state, scan(state, head, res), res)
        scan_back(state, res)
    ps = load_markets(state, now)
    eth = eth_usd(state, now)                                # 12-27：読めない（0）回も健全度の見張りは続け、黒字の判定だけ止める（evaluate）。前はここで回ごと終わっていた
    full = now - state.get("full_t", 0) >= FULL_EVERY_SEC
    looks, n_read = 0, 0
    while True:
        pairs = pairs_of(state, ps, not full or looks > 0)
        ts, rows = read(state, ps, pairs) if pairs else (int(now), [])
        looks += 1
        n_read = n_read or len(pairs)
        rows = [p for p in rows if worth_usd(p) >= MIN_DEBT_USD]
        if full and looks == 1:
            state["full_t"], state["watched"] = now, [p["key"] for p in rows]
        bad = sorted((p for p in rows if p["debt"] > p["limit"]), key=lambda p: -worth_usd(p))
        near = min((p["hf"] for p in rows), default=9.0)
        # 割れる寸前の人が居る間は、次の回を待たずに 1 秒ごとに読み直す
        if bad or near >= NEAR_HF or time.time() - now > NEAR_SEC:
            break
        time.sleep(NEAR_GAP)
    if looks > 1 or bad:                                     # 12-27：割れた人が居る回は試算の直前に読む（ログを読む間に進んだ分だけ、黒字を見つけた高さが早く記録されていた）
        head = res["head"] = int(rpc("eth_blockNumber", []), 16)
    for p in bad[:MAX_CANDIDATES]:
        try:
            evaluate(state, res, p, head, now, eth)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:110])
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
    for k in [k for k, v in state.get("sent", {}).items() if now - v["t"] > 6 * RESEND_SEC]:
        del state["sent"][k]
    close = sorted(rows, key=lambda p: p["hf"])[:5]
    res.update({"watching": len(state.get("watched", [])), "read": n_read, "full": int(full), "liquidatable": len(bad), "looks": looks, "eth_usd": round(eth, 2),
                "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:], "episodes": dict(list(eps.items())[-5:]),
                "n_known": sum(len(x) for x in known(state).values()), "n_markets": len([m for m in known(state) if m in ps and ps[m][0] in DECIMALS]),
                "nearest": [{"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 5), "debt_usd": round(usd(p["mp"][0], p["debt"]), 2),
                             "next_cross_sec": cross_in(p, ts)} for p in close],
                "scan": {"fwd": state.get("fwd"), "chunk": state.get("chunk"), "back": state.get("back"), "back_chunk": state.get("back_chunk")}, "sec": round(time.time() - now, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e)[:160])[:200]
    return res


# live/Contract.sol の実行後のコード（solc 0.8.24・optimizer 200。テストがソースと一致することを確かめる）
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610060575f3560e01c80637a4e4ecf146100645780638da5cb5b14610079578063b8dde51b146100a8578063cf7ea196146100c9578063d8fbc833146100dc578063fa461e33146100ef575b5f80fd5b610077610072366004610eda565b610102565b005b5f5461008b906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100bb6100b6366004610f04565b610147565b60405190815260200161009f565b6100776100d7366004611000565b6104f8565b60015461008b906001600160a01b031681565b6100776100fd366004611048565b6106c8565b5f546001600160a01b0316331461012c576040516330cd747160e01b815260040160405180910390fd5b5f546101439083906001600160a01b031683610748565b5050565b5f80546001600160a01b03163314610172576040516330cd747160e01b815260040160405180910390fd5b6002541561019357604051633ef3337560e01b815260040160405180910390fd5b60038311156101b55760405163c4c321d160e01b815260040160405180910390fd5b8215610215576101c86020890189611097565b6001600160a01b031684846101de6001826110cd565b8181106101ed576101ed6110e6565b90506060020160400160208101906102059190611097565b6001600160a01b03161415610247565b6102226020890189611097565b6001600160a01b031661023b60408a0160208b01611097565b6001600160a01b031614155b156102655760405163c4c321d160e01b815260040160405180910390fd5b60016002555f61027860208a018a611097565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156102bc573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102e091906110fa565b6001549091506001600160a01b031663d8eabcb88a8a8a8a6103086040850160208601611097565b8b8b60405160200161031c93929190611126565b6040516020818303038152906040526040518663ffffffff1660e01b815260040161034b9594939291906111f7565b60408051808303815f875af1158015610366573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061038a919061129a565b505f905061039b60208b018b611097565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156103df573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061040391906110fa565b9050818111610412575f61041c565b61041c82826110cd565b92508383101561044e5760405163c7cdcdad60e01b815260048101849052602481018590526044015b60405180910390fd5b5f60025580156104795761047961046860208c018c611097565b5f546001600160a01b031683610748565b6001600160a01b0389167fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b36104b160208d018d611097565b6104c160408e0160208f01611097565b604080516001600160a01b039384168152929091166020830152810186905260600160405180910390a25050979650505050505050565b6001546001600160a01b0316331415806105155750600254600114155b1561053357604051630d84beff60e31b815260040160405180910390fd5b5f806105418385018561132a565b6040516370a0823160e01b815230600482015291935091505f906001600160a01b038416906370a0823190602401602060405180830381865afa15801561058a573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105ae91906110fa565b9050825f5b8351811015610610576105e08482815181106105d1576105d16110e6565b6020026020010151868561082d565b92508381815181106105f4576105f46110e6565b60209081029190910101516040015194508491506001016105b3565b506040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610655573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061067991906110fa565b9050878110156106a65760405163ba0e3cc360e01b81526004810182905260248101899052604401610445565b6001546106be9083906001600160a01b03168a610d10565b5050505050505050565b6003546001600160a01b0316331415806106eb57506003546001600160a01b0316155b806106f95750600254600114155b1561071757604051630d84beff60e31b815260040160405180910390fd5b5f8085136107255783610727565b845b600454909150610741906001600160a01b03163383610748565b5050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916107a39190611425565b5f604051808303815f865af19150503d805f81146107dc576040519150601f19603f3d011682016040523d82523d5f602084013e6107e1565b606091505b509150915081158061080f575080511580159061080f57508080602001905181019061080d9190611440565b155b1561074157604051631fa04fcd60e11b815260040160405180910390fd5b5f8115806108505750826001600160a01b031684604001516001600160a01b0316145b1561086e5760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156108b6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108da91906110fa565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610a16578551600380546001600160a01b039283166001600160a01b0319918216811790925560048054938916939091169290921790915563128acb08308387816109615773fffd8963efd1fc6a506488495d951d5263988d25610968565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af11580156109cf573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109f3919061129a565b5050600380546001600160a01b0319908116909155600480549091169055610c90565b856020015160ff16600103610a9f5785516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a906044015b602060405180830381865afa158015610a74573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a9891906110fa565b9250610bf8565b856020015160ff16600203610ae6578551604051630ea099c160e01b8152600481018690526001600160a01b03878116602483015290911690630ea099c190604401610a59565b856020015160ff16600303610bdf575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610b36573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b5a9190611475565b50915091505f8084610b7f57826001600160701b0316846001600160701b0316610b94565b836001600160701b0316836001600160701b03165b90925090505f610ba6896103e56114c1565b905080610bb5846103e86114c1565b610bbf91906114d8565b610bc983836114c1565b610bd391906114eb565b97505050505050610bf8565b60405163c4c321d160e01b815260040160405180910390fd5b610c0685875f015186610748565b5f8082610c1457845f610c17565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610c77575f80fd5b505af1158015610c89573d5f803e3d5ffd5b5050505050505b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610cd8573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cfc91906110fa565b610d0691906110cd565b9695505050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610d6991611425565b5f604051808303815f865af19150503d805f8114610da2576040519150601f19603f3d011682016040523d82523d5f602084013e610da7565b606091505b5091509150811580610dd55750805115801590610dd5575080806020019051810190610dd39190611440565b155b15610df357604051631fa04fcd60e11b815260040160405180910390fd5b825f03610e01575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610e589190611425565b5f604051808303815f865af19150503d805f8114610e91576040519150601f19603f3d011682016040523d82523d5f602084013e610e96565b606091505b50909250905081158061080f575080511580159061080f57508080602001905181019061080d9190611440565b6001600160a01b0381168114610ed7575f80fd5b50565b5f8060408385031215610eeb575f80fd5b8235610ef681610ec3565b946020939093013593505050565b5f805f805f805f878903610140811215610f1c575f80fd5b60a0811215610f29575f80fd5b5087965060a0880135610f3b81610ec3565b955060c0880135945060e0880135935061010088013567ffffffffffffffff80821115610f66575f80fd5b818a0191508a601f830112610f79575f80fd5b813581811115610f87575f80fd5b8b6020606083028501011115610f9b575f80fd5b602083019550809450505050610120880135905092959891949750929550565b5f8083601f840112610fcb575f80fd5b50813567ffffffffffffffff811115610fe2575f80fd5b602083019150836020828501011115610ff9575f80fd5b9250929050565b5f805f60408486031215611012575f80fd5b83359250602084013567ffffffffffffffff81111561102f575f80fd5b61103b86828701610fbb565b9497909650939450505050565b5f805f806060858703121561105b575f80fd5b8435935060208501359250604085013567ffffffffffffffff81111561107f575f80fd5b61108b87828801610fbb565b95989497509550505050565b5f602082840312156110a7575f80fd5b81356110b281610ec3565b9392505050565b634e487b7160e01b5f52601160045260245ffd5b818103818111156110e0576110e06110b9565b92915050565b634e487b7160e01b5f52603260045260245ffd5b5f6020828403121561110a575f80fd5b5051919050565b803560ff81168114611121575f80fd5b919050565b6001600160a01b038481168252604060208084018290528382018590525f9260609182860188865b8981101561119a57813561116181610ec3565b8516835260ff611172838601611111565b16848401528682013561118481610ec3565b851683880152918501919085019060010161114e565b50909a9950505050505050505050565b5f5b838110156111c45781810151838201526020016111ac565b50505f910152565b5f81518084526111e38160208601602086016111aa565b601f01601f19169290920160200192915050565b5f610120873561120681610ec3565b6001600160a01b03908116845260208901359061122282610ec3565b908116602085015260408901359061123982610ec3565b908116604085015260608901359061125082610ec3565b166060840152608088810135908401526001600160a01b03871660a08401528560c08401528460e08401528061010084015261128e818401856111cc565b98975050505050505050565b5f80604083850312156112ab575f80fd5b505080516020909101519092909150565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff811182821017156112f3576112f36112bc565b60405290565b604051601f8201601f1916810167ffffffffffffffff81118282101715611322576113226112bc565b604052919050565b5f80604080848603121561133c575f80fd5b833561134781610ec3565b925060208481013567ffffffffffffffff80821115611364575f80fd5b818701915087601f830112611377575f80fd5b813581811115611389576113896112bc565b611397848260051b016112f9565b8181528481019250606091820284018501918a8311156113b5575f80fd5b938501935b828510156114145780858c0312156113d0575f80fd5b6113d86112d0565b85356113e381610ec3565b81526113f0868801611111565b878201528786013561140181610ec3565b81890152845293840193928501926113ba565b508096505050505050509250929050565b5f82516114368184602087016111aa565b9190910192915050565b5f60208284031215611450575f80fd5b815180151581146110b2575f80fd5b80516001600160701b0381168114611121575f80fd5b5f805f60608486031215611487575f80fd5b6114908461145f565b925061149e6020850161145f565b9150604084015163ffffffff811681146114b6575f80fd5b809150509250925092565b80820281158282048414176110e0576110e06110b9565b808201808211156110e0576110e06110b9565b5f8261150557634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220900aea9ad1a7b686b2de1b7bf6e9dcf2c67f5b38680bb0adda9f65a1a2b0b9ac64736f6c63430008180033"

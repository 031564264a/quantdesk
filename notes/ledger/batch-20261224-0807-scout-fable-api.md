# 流し見の当たりのまとめ仕分け（2026-12-23 23:08 JST、tools/scout_batch_hits.py）

当たり 2552 件（重なり除く）、送り主×呼び出し先 1201 組、チェーン 32。額はサーバーの流し見の値（受領書での確かめは別）。
続きだけ：12-24 07:48 JST より後に当たりのある組。回数・幅・純益はその前の 24 時間も入れた値（集計に使った当たり 180695 件）。

判定ごとの組数：台帳にあり 638、台帳にあり（呼び出し先） 488、公開の入口 27、小さい 27、確かめ済み（no_profit） 9、確かめ済み（one_sided） 8、確かめ済み（native_unseen） 3、確かめ済み（unverified） 1

| チェーン | 当たり | 深掘り候補の組 | 候補の純益の合計(USD) |
|---|---|---|---|
| bsc | 40101 | 0 | 0.00 |
| ethereum | 17460 | 0 | 0.00 |
| polygon | 7158 | 0 | 0.00 |
| gnosis | 7075 | 0 | 0.00 |
| optimism | 2769 | 0 | 0.00 |
| ink | 1992 | 0 | 0.00 |
| arbitrum | 1475 | 0 | 0.00 |
| celo | 1458 | 0 | 0.00 |
| hemi | 1453 | 0 | 0.00 |
| base | 1283 | 0 | 0.00 |
| morph | 1231 | 0 | 0.00 |
| manta | 1003 | 0 | 0.00 |
| berachain | 935 | 0 | 0.00 |
| sonic | 875 | 0 | 0.00 |
| unichain | 838 | 0 | 0.00 |
| plasma | 787 | 0 | 0.00 |
| xdc | 620 | 0 | 0.00 |
| robinhood | 523 | 0 | 0.00 |
| monad | 429 | 0 | 0.00 |
| linea | 386 | 0 | 0.00 |
| fantom | 285 | 0 | 0.00 |
| mantle | 251 | 0 | 0.00 |
| fraxtal | 219 | 0 | 0.00 |
| zksync | 193 | 0 | 0.00 |
| flr | 130 | 0 | 0.00 |
| avalanche | 92 | 0 | 0.00 |
| katana | 84 | 0 | 0.00 |
| kaia-mainnet | 72 | 0 | 0.00 |
| imx | 35 | 0 | 0.00 |
| scroll | 14 | 0 | 0.00 |
| cro | 1 | 0 | 0.00 |
| abstract | 1 | 0 | 0.00 |

## 上位 60 組（深掘り候補を先に、純益の大きい順。チェーンの優先なし）

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 幅(時間) | net(USD) | ガス(USD) | 純益(USD) | 1 回あたり | マイナスの回 | 主な関数(種類数) | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 台帳にあり | ethereum | 0x5b43453fce04b92e190f391a83136bfbecedefd1 | 0xe41698520e4817b55c1841859a36847d50f0c82f | 859 | 24.2 | 425738.46 | 304.32 | 425434.14 | 495.267 | 0 | 0x00000000(1) | 0x482286a76a123b6f59c35786654d533dc2bc0a4767db1c47b630a8739aaf22cc |
| 台帳にあり | bsc | 0x4a7a526b278aef9a7db86f90f4de3fb19dd16c43 | 0x5994814f2c4040b863a0125a45de152a8c2a4dec | 628 | 24.2 | 72244.29 | 7.10 | 72237.18 | 115.027 | 0 | 0xf2c42696(1) | 0x1c11abbe70232236a3f24e23776bb33db2f859a80e9d71bac813957db7afeefc |
| 台帳にあり | ethereum | 0xae2fc483527b8ef99eb5d9b44875f005ba1fae13 | 0x1f2f10d1c40777ae1da742455c65828ff36df387 | 303 | 24.0 | 61041.65 | 791.76 | 60249.89 | 198.845 | 26 | 0x5cc7bbec(152) | 0xde7ca7797b59099b9aa25e905eb94741aa0942e9dbe99313f300a31cab257e8f |
| 台帳にあり | ethereum | 0x6de947892f7726c0e241110be285e05b3b9d71cb | 0x3e8282bd1bfabd23249701e978e9db3df3d7073a | 615 | 24.2 | 56156.14 | 16.14 | 56139.99 | 91.285 | 1 | 0x00000000(3) | 0xad695c1a8dd29c99662263aad310b0113c705308d1cb814a272b5c2c9306a73e |
| 台帳にあり | ethereum | 0x5fa60dd1d2809604496d3315ab6f878bd59f64d4 | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 132 | 23.9 | 49161.53 | 8.90 | 49152.63 | 372.368 | 0 | 0x771d503f(3) | 0x77a7a639cd5629f159c36e3017e47646127563dd37299b1b5ec6d9be499db580 |
| 台帳にあり | gnosis | 0x5f886cb39071b8e28ce68440a0d309e925df6ab3 | 0x6a000f20005980200259b80c5102003040001068 | 55 | 21.4 | 48762.78 | 0.01 | 48762.77 | 886.596 | 0 | 0xe3ead59e(1) | 0xa02eece3d3861795f98b749a32fb60955ef2dcf29d6c6eaadb71162d4499629f |
| 台帳にあり | bsc | 0x52e868e60b37a637359a010977e4a86b63ab266c | 0x5994814f2c4040b863a0125a45de152a8c2a4dec | 358 | 24.2 | 46749.43 | 2.73 | 46746.70 | 130.577 | 0 | 0xf2c42696(1) | 0xd008d2bfebcb6d7d44447f06a4eb7475fbe0b8e4b89c9871fb34541490121ea9 |
| 台帳にあり | ethereum | 0x867bdc57d1b071fe5a9f670dd70b91e4269814d3 | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 127 | 21.6 | 46699.59 | 9.60 | 46689.99 | 367.638 | 0 | 0x771d503f(3) | 0x1085c73110f9933e8803f18ca11e3faa108a715589e7dc4cf75cb704d5bf1cb9 |
| 台帳にあり | ethereum | 0xff5910ab899d4d8ca4ff3b99f93a62bddbeda77e | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 149 | 24.2 | 46268.25 | 12.23 | 46256.02 | 310.443 | 0 | 0x771d503f(3) | 0x8889862f880dd38984a220bdfe5d983cc2d082c8de1355f56cafe0654c6fb2f5 |
| 台帳にあり | ethereum | 0x12dde15d3bc00d69fb6f94b5afe8cb71a364756c | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 132 | 24.2 | 42463.74 | 6.99 | 42456.75 | 321.642 | 0 | 0x771d503f(3) | 0x85bc708411cdb823388c10914872b476c91b03dfb0798a72db804835235cd531 |
| 台帳にあり | ethereum | 0x58a497019644d8c383c8d3764c32ffd43506e836 | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 142 | 24.2 | 42400.99 | 12.01 | 42388.98 | 298.514 | 0 | 0x771d503f(3) | 0x681b58bcfcd0994e9e71e98455c75dbecccb21e605fcb15a99b2aa2fa0a0f6e2 |
| 台帳にあり | bsc | 0xaab63abd1a52f9fe6a78ef0d13eb9ee599791125 | 0x1ad812a5a90eae017c6c5ff3fba55df9f3ad5f35 | 1604 | 24.2 | 42097.35 | 14.33 | 42083.02 | 26.236 | 1 | 0xf1ae9ccd(1) | 0x5dc5d19090792b1c4069e5b03df6d6a74865e37db0140acb2f931770d50193a8 |
| 台帳にあり | ethereum | 0x2c937e3b0ea4198303d85ae11e4ac5fe3181c990 | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 127 | 23.7 | 41336.88 | 8.61 | 41328.26 | 325.419 | 0 | 0x771d503f(3) | 0xe16c9f3e0cdd170d6b587ce27966088301f89daf3bbd5f69538f46c461bbb71d |
| 台帳にあり | ethereum | 0x51301f41c8f83fbdffaeee11f846e9c114fb8046 | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 159 | 24.2 | 38996.75 | 9.86 | 38986.89 | 245.201 | 0 | 0x771d503f(3) | 0x16b2d09958ca3ab42302ecff0d77da2cd6dba28b4542d6e378f91d9bf61d0a24 |
| 台帳にあり | ethereum | 0x6f0a91ef8adeb54db0e63be507747ab9a31d3926 | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 164 | 24.1 | 38901.57 | 12.63 | 38888.95 | 237.128 | 0 | 0x771d503f(3) | 0x72fdec55a93f213edd9a0841bf5c26558199cf17d7229feaa3db56304516f7d8 |
| 台帳にあり | ethereum | 0xc8df1a5953aa7f62a35ff1501e0c10eb3c33ebfe | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 165 | 23.8 | 38757.80 | 9.79 | 38748.02 | 234.836 | 1 | 0x771d503f(3) | 0xd68d7be30e60fff663cf10f549180a713769963f19e8435f4b03e1232ef55cbd |
| 台帳にあり | ethereum | 0xd6f4567bfa29bc70b26dccaeb07e5868905d667c | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 133 | 23.6 | 38728.25 | 8.86 | 38719.38 | 291.123 | 0 | 0x771d503f(3) | 0xa1d4131159dfaef4c3276f683a887cd92246ae90f9b9309ecd34c3555f515a54 |
| 台帳にあり | ethereum | 0xdca063bdd971ebda402d3f714188d20cc5f53c17 | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 118 | 23.8 | 38488.63 | 9.13 | 38479.50 | 326.097 | 0 | 0x771d503f(3) | 0x8debd633f9f04d33defe8176609671941899cb557301c6f296a2108fddb32c7b |
| 台帳にあり | ethereum | 0xd2700e7bbe0a8af6d6c5b3f61d27855daa425a53 | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 140 | 23.8 | 38037.78 | 9.86 | 38027.93 | 271.628 | 0 | 0x771d503f(3) | 0x31b46482df0f37ab3ab7c5c877591e6e7ca6d1487f5795928c9bcd48aa5fb5e0 |
| 台帳にあり | ethereum | 0x9c452fe1842126948bc2c21d7b288731efec5dcc | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 149 | 24.2 | 37792.86 | 9.88 | 37782.98 | 253.577 | 0 | 0x771d503f(3) | 0x50581a229fe310f9f63107e63d4eaf206fcf575f5424b21208a0f56c414c1ccf |
| 台帳にあり | ethereum | 0xeaa9ebddd373c4bd8bb92dfcc9c7e7fcdb268e51 | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 154 | 23.8 | 36958.05 | 11.99 | 36946.06 | 239.909 | 0 | 0x771d503f(3) | 0x6ae40f9539e828838806d56fee64b5442e7d88e688c662e2de7cb16fad11838f |
| 台帳にあり | ethereum | 0xb36ce3f521a1ff4b0cffb82ddd71f0a51fcf56ce | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 158 | 23.7 | 36188.44 | 11.44 | 36177.00 | 228.968 | 0 | 0x771d503f(3) | 0x9483f90a63ba4c98ac0b8eb31950a70ea238f855ab3328927b8f9ec843ef4532 |
| 台帳にあり | ethereum | 0xebedc8e9ff409b23dd251f87ccbffa8075f87255 | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 137 | 24.2 | 33665.83 | 8.88 | 33656.95 | 245.671 | 0 | 0x771d503f(3) | 0x890e1f148a24c8ef23fbb150c2655eea6c9b60153c549bbdd5ce372cc8849982 |
| 台帳にあり | ethereum | 0x81dc771e308c76c3e06f635abed7fb24830fb824 | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 150 | 24.2 | 32995.20 | 10.05 | 32985.14 | 219.901 | 0 | 0x771d503f(3) | 0x78d5acbe32c0eb61b0ca4d017badfbd745e29cba2d0d360f916f6c43d12ed6d4 |
| 台帳にあり | ethereum | 0x9eb9e9b2ba5c2665a16beaa8e137410358b6beaf | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 134 | 24.2 | 31555.90 | 9.93 | 31545.97 | 235.418 | 0 | 0x771d503f(3) | 0x84ee0764fb6cea28494464ec1a1bc4e96e72f8af89c767cb876f9019e8ffd9a1 |
| 台帳にあり | bsc | 0xa8ae74027aa9f73b001f7da830acf052c48d679a | 0x13b207677d77853614ce78a0dc0658e8ca9061e0 | 888 | 24.2 | 29451.91 | 4.42 | 29447.49 | 33.162 | 0 | 0x9f46d8a1(1) | 0xf93b4e27ef98f99fc3ae14d960a8ffdb9f77ac402595d7ca2f49476b31d1dc43 |
| 台帳にあり | bsc | 0x95a6cc2d7fb5cef58b073b9d3c3a5c1418a3d825 | 0x13b207677d77853614ce78a0dc0658e8ca9061e0 | 906 | 24.2 | 28746.30 | 4.58 | 28741.73 | 31.724 | 1 | 0x9f46d8a1(2) | 0x530bdfd7fc5429033467bbf88e2cf0e445034230efe3957e845516e1c69d3995 |
| 台帳にあり | ethereum | 0x8bb88a3eafd6ba0b6cce254c0c447c4cf5860afe | 0x66a9893cc07d91d95644aedd05d03f95e1dba8af | 482 | 23.8 | 27476.05 | 488.17 | 26987.87 | 55.991 | 4 | 0x3593564c(1) | 0xa7cd428ab766488ebf8951c61c064fac5fc17dd8e2f5d7af80e8f637d4823c2e |
| 台帳にあり | bsc | 0x7cd9d3fca4ef14b03a192adddeb2e625b569c811 | 0x1482dc44f80c566fcb6d0ea04be410a86b4c7f12 | 1929 | 24.2 | 22022.18 | 10.35 | 22011.83 | 11.411 | 2 | 0x8046274b(1) | 0x17f7ac6009b52a70274867fb661c900c17eeb17245541efe9b384e2af1519112 |
| 台帳にあり | ethereum | 0x5618ec2a0accfe92ea6c2b77676dee7342225797 | 0x66a9893cc07d91d95644aedd05d03f95e1dba8af | 218 | 24.2 | 22062.30 | 105.24 | 21957.06 | 100.720 | 8 | 0x3593564c(1) | 0xba2d1d3538733e46d9f91f392d448a1c3f5932af43a3738f6fccde27d23bd08c |
| 台帳にあり | ethereum | 0xa323f6472876f22d78dd5ae347fc460dc3e6d1a2 | 0x1103fc560de8b710983e7f3ec09d587f3f848566 | 87 | 23.8 | 21746.83 | 15.85 | 21730.98 | 249.781 | 0 | 0x017bfe26(77) | 0x3a98277879a08a15b0538fd2eba9174b3eaf5dd2e07818d5eb29c029c9109277 |
| 台帳にあり | ethereum | 0xaf6ecc8c312e823d9abef79f7f920a970177faff | 0x278d858f05b94576c1e6f73285886876ff6ef8d2 | 227 | 23.9 | 21445.40 | 16.74 | 21428.66 | 94.399 | 0 | 0x70521ae9(1) | 0x15bdb8c68d61c7d959f425f82af47faceff1b8387d8e20e9ebd45fa3d0701c05 |
| 台帳にあり | ethereum | 0x4682916560ff0e1759c0292f1d5fb8f3557da4e5 | 0x66a9893cc07d91d95644aedd05d03f95e1dba8af | 16 | 23.3 | 19162.87 | 0.93 | 19161.94 | 1197.621 | 0 | 0x3593564c(1) | 0xa853363258597e4a3cbc8aed190ec9cfc31a89648505648381b7f984c52c3a8f |
| 台帳にあり | bsc | 0xd0b60434144cb5528f9ec60dc4dba2a1e07fed70 | 0xe7595821a5270b93b2bc9db2f51f7333699bafd3 | 861 | 24.2 | 18640.01 | 5.44 | 18634.57 | 21.643 | 3 | 0x8f638338(3) | 0xfffe763297283837a6af6402641fb39e9aa791fb04df9b445b265992345e92b4 |
| 台帳にあり | bsc | 0x2b76d9e1f85f6663c7d5e2706bfbdb7f94cfc0b0 | 0xe7595821a5270b93b2bc9db2f51f7333699bafd3 | 863 | 24.2 | 18595.85 | 5.70 | 18590.16 | 21.541 | 0 | 0x8f638338(3) | 0x4df26782290c0d1f506c7c7d1b8dcbb83ae841c21435841844590dc389d12f52 |
| 台帳にあり | ethereum | 0xff8d04d15ef4313c63550d2156cb8326e979ed43 | 0x278d858f05b94576c1e6f73285886876ff6ef8d2 | 228 | 24.0 | 18472.65 | 101.66 | 18370.99 | 80.575 | 0 | 0x42e3dcf3(1) | 0xdb629e1e10567cffa60a56289b9bfcbb52fd30ec86a34dc23953aee4cb4d7960 |
| 台帳にあり | bsc | 0x2f6c55986fb5184cd684361738aa62ade35a1760 | 0xe7595821a5270b93b2bc9db2f51f7333699bafd3 | 836 | 24.2 | 17090.01 | 5.13 | 17084.88 | 20.436 | 0 | 0x8f638338(3) | 0xcdbb471bfa4d581edaf1121a4da0d974a838b0ecf88eb99284c9cfa062cab63b |
| 台帳にあり | bsc | 0x1b5881378a4993aba8f0facb0120f233eab2853b | 0xe7595821a5270b93b2bc9db2f51f7333699bafd3 | 865 | 24.2 | 15690.86 | 5.25 | 15685.61 | 18.134 | 1 | 0x8f638338(3) | 0xdfecf314eee75661b2191a708e268b1aade64572ddfd5f67865f165b3fcf6eac |
| 台帳にあり | bsc | 0xd4a42cde24baa559500eaeb9360e9375585b321b | 0xe7595821a5270b93b2bc9db2f51f7333699bafd3 | 846 | 24.2 | 15031.57 | 5.27 | 15026.29 | 17.762 | 0 | 0x8f638338(3) | 0x0b12f71de0aae6d2225c62734e28e6b4fe22799921b1e3af2f04b528f76afd79 |
| 台帳にあり | bsc | 0x3145f609016ad552adc93ec683b376fef35b9621 | 0x8955a9dd4a496a775ea662bdb0a43266ce1231de | 337 | 24.2 | 14748.92 | 1.60 | 14747.33 | 43.761 | 0 | 0x9f46d8a1(1) | 0x7e749ddefc4030fbfbe8dd46b78e3bb79c2bac531c42f063be47a9b437907979 |
| 台帳にあり | bsc | 0xd83bdb1b83c98edc9354f58e209f77e93dc067f9 | 0x8955a9dd4a496a775ea662bdb0a43266ce1231de | 342 | 24.1 | 14124.40 | 1.65 | 14122.75 | 41.295 | 1 | 0x9f46d8a1(1) | 0xcee9ac8b17132e8859a6a2276dfcfbda9ceb0d54148047482e8b31a67c4f7a60 |
| 台帳にあり | bsc | 0x613bf8d8af0f82526dc366787ba16475dfa091f9 | 0x6f99c5ed90083a19730fb3ba23e1e4a6e42410e1 | 783 | 24.2 | 13576.99 | 4.22 | 13572.77 | 17.334 | 2 | 0x9f46d8a1(1) | 0xca96686a0730c06a199c14003777560818533bb5395f4e64aed2305e04ebf55f |
| 台帳にあり | ethereum | 0x61a71b8e3601f260a60ce2a805de59050f7c1dde | 0xbbadbaea7ea86bb3edc3f2d3e348558ebe74c793 | 207 | 23.8 | 12838.99 | 14.43 | 12824.56 | 61.954 | 0 | 0xa9f4c050(2) | 0x2b6066e0bf607eb92d6d2882f737bfbc5c3de9adbb5a8770f34bf33b114a0038 |
| 台帳にあり | bsc | 0xa40039b5414e520729bc6d16635e5054bec28e02 | 0x6f99c5ed90083a19730fb3ba23e1e4a6e42410e1 | 723 | 24.2 | 12202.71 | 3.80 | 12198.91 | 16.873 | 0 | 0x9f46d8a1(1) | 0x5d0f845cbc306f50c2df1feb03f62f1d908cb2d994480c9d091d29db3678c139 |
| 台帳にあり | ethereum | 0xc77bec38a4b6544deafc39d0f2741e966ce1478a | 0xeff6cb8b614999d130e537751ee99724d01aa167 | 269 | 16.3 | 12073.40 | 5.52 | 12067.88 | 44.862 | 1 | 0xa90bc6eb(4) | 0x1865b2826fbe3a27d855894538973694713c4557e1d2f5bbd61dbf008021e5b2 |
| 台帳にあり | ethereum | 0xbeedd60f4ae51ddf06267da77ecd690ac5d3a001 | 0xbee3211ab312a8d065c4fef0247448e17a8da000 | 58 | 24.0 | 11624.41 | 5.75 | 11618.66 | 200.322 | 0 | 0x4cf3fe9c(1) | 0x4027d8d0ef964df766ba1298a4ecf1a3058f334ad0b6443ccc70211982d4b121 |
| 台帳にあり | bsc | 0x359a0d9637725aa81919990e06d16f6dfafd3cbf | 0x1ef25b4b44627b1bf63293034156e8ddc308c8e9 | 494 | 24.2 | 10932.38 | 2.41 | 10929.97 | 22.125 | 1 | 0x9f46d8a1(1) | 0xbf93ea2692782dbc39ed7152ac3731b7450c4fa3174f48a562696a1d34a50c87 |
| 台帳にあり | bsc | 0x80084c86db13b169f19e65c25f4bdd84fa27eae5 | 0x1ef25b4b44627b1bf63293034156e8ddc308c8e9 | 500 | 24.2 | 9329.00 | 2.46 | 9326.54 | 18.653 | 0 | 0x9f46d8a1(1) | 0x0b4d67d9d19ac7c7f4b76635b05f71e8b11cdcf5acb696a1d5b36d7a12cd7b61 |
| 台帳にあり | ethereum | 0xa009fa1ac416ec02f6f902a3a4a584b092ae6123 | 0xfbeedcfe378866dab6abbafd8b2986f5c1768737 | 51 | 23.5 | 8494.67 | 1.58 | 8493.09 | 166.531 | 0 | 0x00000011(4) | 0xe75fa82c329a93f52fd92f38028403d0b488b69cfe948a48e8c503af8de560e8 |
| 台帳にあり | ethereum | 0x532d9a1afc67fd3d72382a7e9218e89b8e55cea5 | 0x532d9a1afc67fd3d72382a7e9218e89b8e55cea5 | 70 | 23.1 | 8382.24 | 22.63 | 8359.60 | 119.423 | 1 | 0x6d79630b(1) | 0xf248408bcfc2610f16d78634abe3cc59b62cfd8adfe4cc7059bd7b5cd2b65f90 |
| 台帳にあり | avalanche | 0xf04c572e6cf90ee47e4cee2379a25d25ec508fb5 | 0xfdacc52fcc3915078cc551993259d6f886b2d1ca | 23 | 20.2 | 8255.08 | 0.41 | 8254.67 | 358.899 | 0 | 0x2bf07dff(1) | 0x1881a3d6460f4f69f87bf7843b5cc115fc1835c95c594013253a4509016c0635 |
| 台帳にあり | bsc | 0x0ceeeb9b2feca458d2a54b60b90119476eab1db5 | 0xeed871d355bba07b6c4edf4aaab780731b20af81 | 439 | 24.2 | 8200.73 | 2.66 | 8198.06 | 18.674 | 0 | 0x67656e34(1) | 0xe2afed28ec9ba5debca585f83f2c14691392bd2007d82481936bec8e7d844a20 |
| 台帳にあり | ethereum | 0x6ce67d73a4e3cee3e10f2f817d83943ee91deb30 | 0x02201e6f13c41506c7bb635d7543f98826229ab7 | 60 | 22.0 | 8131.91 | 3.33 | 8128.58 | 135.476 | 0 | 0x865f5093(1) | 0x1566c7fe1e8dc108a294dfc9684e292cd691ab89a47daa397ff6c7753b18059b |
| 台帳にあり | bsc | 0x21114b6042e59ee52cf4272e70e28e3f281e2775 | 0xeed871d355bba07b6c4edf4aaab780731b20af81 | 431 | 24.2 | 8110.70 | 2.61 | 8108.09 | 18.812 | 0 | 0x67656e34(1) | 0x552bf6836636e517dcfaaa5ef262cf0e95e664ed004b400d95ea3504fb97264c |
| 台帳にあり | ethereum | 0x00000000dfe9a4e57631ce11d7854871756b0111 | 0x0000000061b878403d27b500af1e900056707555 | 40 | 23.1 | 7775.89 | 13.05 | 7762.84 | 194.071 | 2 | 0x88000000(26) | 0xc458fc497c68d3aa0af16a721c895eaf12e25408954ef36aa9da2bdb958d2eaa |
| 台帳にあり | bsc | 0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126 | 0x278d858f05b94576c1e6f73285886876ff6ef8d2 | 259 | 23.8 | 7106.09 | 0.83 | 7105.26 | 27.433 | 0 | 0x0dac3134(2) | 0xe87f212ed5b0c23dedf0d9e26a8690c2bd99324b0c108e06d6ec3dfb15c83c47 |
| 台帳にあり | bsc | 0x2a713a11b6cbc3076857fd3dbc9229402ae0e191 | 0xeed871d355bba07b6c4edf4aaab780731b20af81 | 358 | 24.2 | 7001.64 | 2.16 | 6999.48 | 19.552 | 0 | 0x67656e34(1) | 0xf659c53f4381d25d6578f522058eeb0a158a2a2df5088b6c4457acd6b133508b |
| 台帳にあり | ethereum | 0x1f70e93e1d057428ec526f8babc8c60075b17cd4 | 0x278d858f05b94576c1e6f73285886876ff6ef8d2 | 101 | 23.4 | 6977.20 | 16.41 | 6960.79 | 68.919 | 0 | 0x42e3dcf3(1) | 0x168c6a3fbdfc458f2afc0d333595b684e4d40fdb569275cc0cb599bd1d5400b7 |
| 台帳にあり | ethereum | 0x1a72712145ff77b663835b687e83ac4a10c684ae | 0x111f686ff7e5361e87d632376a82d894a33fdcd4 | 74 | 23.8 | 6926.92 | 2.78 | 6924.13 | 93.569 | 0 | 0x5e0547e7(5) | 0xf4f3e929cf5d78e7a5dea888c957687679ee35743d0e76c268e107ba7f3d1c37 |
| 台帳にあり | ethereum | 0xbaa3ef11659d347aae75c7bb67e29f1f8bb90843 | 0x51c72848c68a965f66fa7a88855f9f7784502a7f | 62 | 24.0 | 6859.27 | 3.30 | 6855.97 | 110.580 | 0 | 0x771d503f(2) | 0x897e5f06aa5ada425fb48c534c7742b44ab8d462ac98c14125be0b5e8a3c31b7 |

## 追記 08:19：research の単位（0.5）と台帳の上位（1）の仕分け

- research: 1 の単位 132 本を見た（wiki の status/runner_ds.scoreboard.json）。latest に取引の無い単位 77 本。取引 344 件・番地 321 個のうち、notes/ledger・notes/earners・requests/rpc に無い取引は 40 件。うち 39 件を tools/rpc_quick.py で受領書まで読んだ（1 件は ds_scout_keeper_chainlink でチェーンが分からず読んでいない）。

| チェーン | 単位 | 件数 | 送り主 → 呼び出し先 | 種類 | 判定 |
|---|---|---|---|---|---|
| sonic | ds_scout_forensics_sonic・ds_scout_sonic_dex_earners | 14 | 0x86de987c → 0x9282a6c6（0xdb3e2198）、0xb333efe4・0x6be7685d → 0xe4ba0871、0x0bf708b9・0xc6d5ad3c → 0xaa52bb81 | USDC を払って wS・WETH を受け取るふつうの交換（自分の資金） | own_funds。まねない |
| ethereum | ds_scout_earners_ethereum | 3 | 0x5b43453f → 0xe4169852 | 十数種の通貨が出入りする在庫持ちの契約（台帳にあり） | 台帳にあり |
| ethereum | ds_scout_thin_backrun_ethereum | 3 | 0xe50c47f6・0x95fc4dd5 → 0x7b1d1181（0xdd9d4fa0） | 手数料を value で払う集約の交換 | own_funds。まねない |
| bsc | ds_scout_forensics_bsc | 4 | 0x0f0067cd → 0xdd34ec2a | 通貨 0x92aa03 を売って WBNB（自分の資金） | own_funds。まねない |
| linea | ds_scout_forensics_linea | 4 | 0xe359e9e0・0xd3851012 → 0x2ac721a6 | 契約が WETH を 0.000009〜0.000013 だけ受け取る。ガス 0.000006〜0.00001 ETH | 黒字だが 1 件 0.01 ドル前後。小さい |
| scroll | ds_scout_forensics_scroll | 5 | 0x8f314cf5 → 0x95e41186・0xc9c6ef79、0xdfcdc02f → 0x80e38291・0x5ef1d466 | 前の 3 件は WETH 0.0000013〜0.0000022 の受け取りだけ（ガス 0.0000007〜0.0000009）、後の 2 件は WETH を売って USDC | 小さい／own_funds |
| zksync | ds_scout_bridged_lag_zksync | 2 | 0x9452ed6d → 0xbe7d1fd1（0x38ed1739） | USDC を払って WETH（ふつうの交換） | own_funds。まねない |
| gnosis | ds_scout_leftover_fork_liquidators | 1 | 0x07bf3459 → 0x6c69c1e8（0x567b36d7） | RealT RMM の清算（earners/gnosis-0x07bf3459 にあり） | 台帳にあり |
| polygon | ds_scout_dex_swap_polygon | 1 | 0xe0ccdee0 → 0xeb1bc98b | 契約が USDT 3.03 を払う | 片側だけ。まねない |
| plasma | ds_scout_thin_backrun_plasma | 1 | 0x46565eed → 0x00000000…（0x8f5c3522） | 通貨の出入りなし | no_profit |

- 受領書で差し引きがプラスの新しい相手は 0。
- event_ledger の top 600 行のうち notes に番地の無い行は 89。うち 86 行は beefy_harvest（相手 1 人の係の harvest。Optimism・Base・Avalanche・Ethereum）。残りが Kava の 3 行で、深掘りした（ledger/kava-0x6ba86376）。
- flash_borrowers 400 行のうち notes に無いのは 4（全部 Base：0x7a7200ed 804 回・0x2978f03b 303 回・0xa51963a9 265 回・0xce41c0d8 121 回、Morpho からの借り）。下の追記で読んだ。
- DefiLlama の調査で候補のある 351 行のうち、notes/protocols に名前の無い行は 1（robinhood の StonkBrokers Smart LP。名前の大文字の違いで、robinhood-llama-20261220-2250 に判定あり：Uniswap v3 型の NFT の collect 0xfc6f7865 で自分の手数料を受け取るだけ。取れない）。新しく判定する行は無い。

## 追記 08:21：Base の Morpho から借りる 4 契約（flash_borrowers で notes に無かった分。tools/rpc_quick.py base で例の取引を 1 件ずつ）

| 借り手の契約 | 送り主 | 回数（7 日） | 例の取引 | 中身 | 残り | ガス（ETH） | 判定 |
|---|---|---|---|---|---|---|---|
| 0x7a7200edfaf66364b35197bb3697040dd87adc09 | 0x0a70b890 | 804 | 0xec06b42dc83502f94c24a431ccbe7a0e21dff453a4305fe68ae6a3e6bf0c522a | USDC／WETH の 2 つの組の間の裁定 | WETH 0.0000206（0xa2162c84 へ） | 0.0000136 | まねない（速さ勝負・1 件 数セント） |
| 0x2978f03b151bd7bec301195613f6464f2393cefa | 0x8ba0670f | 303 | 0x94ddda06516b86f9b1e2145c5ba8f0bfa76e22e42555f2505f44d05f1800fdd5 | USDC・WETH・USDT の 4 つの組を回る裁定 | USDC 0.0379（0x89f3af11 へ） | 0.0000145 | まねない（同じ） |
| 0xa51963a9da1d31218b15c71e15ae5b1e9ce94730 | 0x66fc3b64 | 265 | 0xf9442e00131ba5ee73abb68de61e72b6daee5422ebe2ca2489fa1dd5a87fcc60 | 小さい通貨 3 種を回る裁定（組 8 つ） | WETH 0.00000498 と USDC 0.003 | 0.0000049 | まねない（同じ） |
| 0xce41c0d87c68b198e5374a2e2f3181216eef747b | 0x81e1ef01 | 121 | 0xf6df8cdffb4074d014ffcb8ae09dcfcec772c9244348ca6e1858f0e151f24047 | USDT／WETH の 2 つの組の間の裁定 | WETH 0.0000047 | 0.0000029 | まねない（同じ） |

残りは受領書の値（1 件ずつ）。4 契約とも DEX の組どうしの値段の差を借りたお金で取る形で、清算やプロトコルの係の仕事ではない。

# 回数は少ないが何日も残している組・間をあけて繰り返す組・台帳に無い借り手（2026-12-25 11:05〜11:18 JST。ファイル名の 1120 は 2 分先の見込みで付けた、scout-fable-pc）

道具：tools/scout_batch_quiet.py（新しい）・tools/scout_batch_quietcheck.py（新しい）・tools/scout_batch_regular.py・tools/scout_batch_unseen.py。受領書は tools/rpc_quick.py（公開ノード）で読んだ。

## 1. 仮説
24 時間の回数で選ぶ仕分け（hits）と、5 回以上・呼ぶ人 6 人以下の仕分け（regular）の間に、「8 日で 3 回以上・合計 50 ドル以上・ガスが純益の 1 割未満」の、清算でない元手なしの相手（償還・競売・報酬の回収・定価の窓口）が落ちているのではないか。

## 2. 測定
- 流し見の当たり 12-18〜12-25 の全部：948,473 件（重なり除く）・27,815 組（チェーン・呼び出し先・関数）。条件（3 回以上・ブロックの幅 24 時間以上・合計 50 ドル以上・ガス 1 割未満・中央値 5,000 ドル以下・呼び出し先も送り主も notes の本文に無い）に合う組：**252**。
- 252 組の新しい例の取引を 1 件ずつ読んだ（252 件、読めなかった 2 件＝budget_exhausted）：swap 217、pay 20、loop_pos 7、flat 6、unread 2。
- swap（両替）217 組のうち、呼び出し先の契約そのものが在庫を出して送り主が受け取る形は 1 組（zksync 0x4e313ff3 deposit＝利用者の預け入れ）。呼ぶ人が 7 人以上の 11 組は全部、集約ルーター・発行の窓口の利用者の両替だった（base 0xb9a6ec04・0xfd765668、berachain 0x118d2cee、bsc 0xcb98c1e6・0x58783678・0x9d05a362・0x58f01a7d・0x79e02481、ethereum 0x5738c66f・0x8c8bfad6）。呼ぶ人 1 人・口座 2 つ・ログ 3〜4 本の組（約 60）は、自分の在庫で売り買いする bot。

| 種類 | チェーン | 呼び出し先 | 関数 | 回数 | 呼ぶ人 | 流し見の合計(USD) | 例の取引 | 受領書で見えたこと | 判定 |
|---|---|---|---|---|---|---|---|---|---|
| loop_pos | bsc | 0xaf7076ff9f05f2653e73aea69cf68e6ffc4ec800 | 0x0a000000 | 182 | 16 | 198.17 | 0x3df341bccb6f8b2a0267a88e3250a622a78ab9524f6cd14110e07f721397b154 | WBNB が 0.00007 ほど残る。16 の口座を持つ 1 つの裁定の bot | まねない（DEX の裁定・速さ） |
| loop_pos | bsc | 0xaf7076ff9f05f2653e73aea69cf68e6ffc4ec800 | 0x05000000 | 167 | 16 | 108.89 | 0x649bd0fbd6265295aba4dcb2f52dcec22139483a1a18135787e9b4696897c171 | WBNB が 0.00007 ほど残る。16 の口座を持つ 1 つの裁定の bot | まねない（DEX の裁定・速さ） |
| loop_pos | ink | 0xd5dbc92eadd09932921fe8bc4a813cc3d700647c | 0xd7893fbc | 21 | 17 | 86.04 | 0xb3165694fe3abafd8d814f8e7b19d6a6f09e4ac385186b01637ca4bb3271d410 | 0x49232a28 から 7 種のトークンが送り主へ。0.00001 ETH を付けて払う＝自分の報酬の受け取り | まねない（自分の分） |
| flat | ethereum | 0x306a7568a0f11406f449e310be7e5e59d2d65558 | 0x48c89491 | 16 | 16 | 288.81 | 0x4db538e97cbe062e7e30061ba5693e9152ac69e652e96287da258dac52e2099c | Uniswap v4 の unlock。WETH 0.0000329 をほどき、契約に 0.0000324 ETH 残る | まねない（DEX の裁定・1 回 0.05 ドル） |
| flat | ethereum | 0x1d352e1099b3509b10f8d9e8e0a2c01a1c3fe930 | 0x48c89491 | 6 | 5 | 347.39 | 0x71caefdd2b07cba08bbc0d6fb687b702ac602eb8988d9a80cb0d724881e51e10 | 同じ形。契約に 0.000094 ETH | まねない（DEX の裁定） |
| flat | ethereum | 0x632eec87e1a4c181a7a4aa67ca23d21af558ac60 | 0x111966f6 | 13 | 5 | 164.09 | 0x06ef42e8888d0eb307db828f9234c82c7c928217e554b92e330b153ad0808167 | WETH 0.00234 をほどき、送り主に 0.00057 ETH（残りは作り手へ） | まねない（DEX の裁定・速さ） |
| flat | ethereum | 0x533f9a5427272c5f1bb686718f2b92e255f7ccaa | 0x17b04f31 | 4 | 4 | 2476.76 | 0x7832f1f8d142072eea568c8562b0140601bcb3e0d94dabbaf9898363efb7a68c | WETH 0.1715 をほどき、契約に残ったのは 0.00171 ETH（99% を作り手へ） | まねない（速さ・作り手への払いの競り） |
| flat | ethereum | 0x785a34960def597dcf5b4cc4b8d6fc08444eb266 | 0x7c6c7d77 | 20 | 3 | 350.71 | 0x784cc14f03a44a6184672991b817cb7d3c31353f8767de334954f6787e2c7455 | WETH 0.00692 をほどき、契約の残高は増えず（全部作り手へ） | まねない（同上） |
| loop_pos | ethereum | 0x4da732a95b4842ea8ba11e80dc531f9b1ecaf1a1 | 0xa3704bff | 49 | 2 | 685.14 | 0xcfb200655e5efc593938301c726ceae6450535587001fb966913a3cbf38e06af | 0xb4b9dc1c が 0.39 と USDC 0.10 が残る（v4 の裁定） | まねない（DEX の裁定） |
| flat | ethereum | 0xbd32122bad41a09f2405bb374a83877d8245079c | 0x9481ab4b | 4 | 2 | 476.09 | 0xe8e99c8ed3e89484e2503adac2f58e2d0269bcb2b707f00b81cad19784918c6b | 新しいトークンの v4 と v3 の差。WETH 0.1115 をほどき、契約に 0.0823 ETH（約 128 ドル）残る。8 日で 4 回・呼ぶ人 2 人 | まねない（出たばかりのトークンの裁定＝速さ。清算でも窓口でもない） |
| loop_pos | ethereum | 0x34cdbadad39c598e33fd4b6cb4908bf8e2bba170 | 0x08ec2260 | 3 | 2 | 127.84 | 0x77fdeb144a49b62aa1f0572629f2c821670e891fa2d3326d61a5a1e17f5aa359 | 10 以上のプールを回る裁定。WETH 0.078 をほどき、契約には残らない（作り手へ） | まねない（速さ） |
| loop_pos | ethereum | 0x8a6df6c629cf940b0cc4a32101caa4a022e80234 | 0x0011b815 | 6 | 1 | 197.49 | 0xa5b9a39ecfba46e40775a11bb5f9b075b7bbe3586bcefb150abe525d55962e71 | 関数番号にプールの番地を入れる裁定の bot。WETH 0.057 | まねない（速さ） |
| loop_pos | ethereum | 0x8a6df6c629cf940b0cc4a32101caa4a022e80234 | 0x0088e6a0 | 14 | 1 | 56.91 | 0xc29fc65cd0e0c5ed98510ec320a2144c101a77c84e00f0bbf50008820393bc2b | 関数番号にプールの番地を入れる裁定の bot。WETH 0.057 | まねない（速さ） |

native の残りは、送り主と契約の残高を前のブロックと同じブロックで読んで出した（eth_getBalance、ethereum 16 口座）。

## 3. 間をあけて繰り返す組（regular）のうち番地がノートに無い 43 組
当たり 27,790 組 → 間をあけて繰り返す 645 → 在庫の売買を落として 201 → 番地がノートに 1 回以下 43。上位 20 組の例の取引を読んだ：全部が利用者の両替・預け入れ・自分の在庫の売り（USDC→sUSDS の預け入れ、橋、ルーター、運営者 1 人の harvest で USDC が金庫に残る形、bot の裁定）。**呼んだ人に報酬が出る形は 0。**
読んだ番地：ethereum 0xd0a61f29・0xc15f2856・0xfef58aa1・0xf708e11a・0x39ff6d21・0x7cdf9bc6・0x996114e5・0x72f83089・0x4155159d・0xa243d7d2・0x8a6df6c6・0x42e213a3・0x3a0be729・0x1d536713・0xb8506d42、base 0x807f482e・0x62daee60（運営者 1 人の harvest。USDC 18.99 が契約に残る）・0x9c29788f・0x4b7abb14、bsc 0x3dccf9d9・0xd4b17cd4、flr 0x0e3cbc76。

## 4. 台帳で番地がノートに無い行（13 行）と借り手（7 人）
| チェーン | 相手・契約 | 例の取引 | 受領書で見えたこと | 判定 |
|---|---|---|---|---|
| ethereum | 借り手 0x95c1e42a（Morpho のフラッシュ 137 回） | 0xa859058850ff2beb2efe5ab7d1376ff0f1fe381623a2685ac50f9ebfe6ead2f5 | crvUSD・cbBTC・USDC を回って WETH 0.000433 | まねない（DEX の裁定・1 回 0.7 ドル） |
| ethereum | 借り手 0xcd3b2ed2（111 回・7 日） | 0xe396530d1e03402267c39c771aafb7622f122d0cd05cf60ba7e409076518066f | WETH 0.000703 | まねない（同上） |
| ethereum | 借り手 0xca785a8d（109 回） | 0xfcd1a272d54cbef6edcdfaae011d7a99ecd36fac088376e52fb403c8c4bfd10f | 送り主・契約に残りなし（0x3211c6cb に USDC 16 を渡して STG を出す） | まねない（代行） |
| base | 借り手 0xccb31ec3（108 回） | 0xeaed7e434a47777fd1bcd9ee6032d8824d71a18e88f1bf629776c09a123a34df | WETH 0.0000119 | まねない（小さい） |
| arbitrum | 借り手 0x2b8928c0（113 回・1 日） | 0x0559308de86986a5b9fa112b795cbdec1152617849ed0a4f47eda810d6dac689 | USDC 0.487 | まねない（DEX の裁定） |
| celo | 借り手 0xaece3511（109 回） | 0xaf5e8bf9e42c85ab9d1bf5172ff3f42e67d3d5cbb6cf50325126b32cba8eb4c3 | cUSD 0.025 | まねない（小さい） |
| pls | 借り手 0x83627415（159 回） | 0xd9a79aed9c1b9c9b9533daea9dd341d8ff044114cbce7696f05513ed75e1f7bb | 20 プールの輪で 1,871 PLS（約 0.0096 ドル）、ガス 1,101 PLS | まねない（小さい） |
| pls | G-Lend（Compound v2 型の写し。Comptroller 0xf22874f4ac836f23379f5dbd08dca79afc523396、市場 0xfb0950fa＝USDT・0x6358c707＝USDC・0xadb93a04＝WBTC） | 0x7957704e3e5181ed39e64466786949b917c4be82b84c8b1bc0883d60bc4228b7（ブロック 28,390,021） | 何でも清算する 0x4e824a39 が USDT 7,374・USDC 3,357 を返し、WBTC 0.2017 を受けて 5.50M PLS で売る。付けた 1.524M PLS を引いて +2.64M PLS、ガス 0.43M PLS → 残り 約 2.2M PLS＝**約 11.4 ドル**（PLS＝0.00000515 ドル） | 取れない（残りの借金が USDT 21,788・USDC 13,915＝合わせて 約 23 ドル。eth_call の totalBorrows） |
| pls | Exactly の写し（exaUSDC 0x660e2fc185a9ffe722af253329ceaad4c9f6f928、totalAssets 494,235 USDC＝約 330 ドル） | 0x81569b2c409c4692ed11f3e00ee9fb191779018f21bafb075e110623dcaccb9d | 0xc3000e9a が 3.87 USDC 分を清算し、+471 PLS と USDC 0.2（約 0.003 ドル） | 取れない（小さい） |
| fuse・robinhood・pls | Beefy 型の harvest 9 行（7 日に 1 回ずつ） | — | 読んでいない（1 回ずつ・取り手 1 人） | 保留 |

## 5. 結論
- 「8 日で 3 回以上・合計 50 ドル以上・ガス 1 割未満・番地がノートに無い」252 組に、清算でない元手なしの相手（償還・競売・報酬の回収・定価の窓口）は **0**。残ったのは DEX の裁定の bot（作り手に 9 割以上払うもの・出たばかりのトークンの差）だけ。
- 流し見の当たりから探す道は、回数を下げても新しい型が出ない。流し見の「純益」は両替の値段の付け違いで出る（swap 217／252）。
- 取れなかった記録：ethereum 0x509b5274・0xf4e26233 の 2 件は公開ノードの予算切れで読めず＝未確認。

## 6. 追記（11:31）：Lybra V2 の金庫 2 つ（12-23 16:00 のノートで読んでいなかった wstETH・WBETH の金庫）
- 読んだもの：ethereum の 0x97de57ec（V1）・0xa980d4c0（V2 stETH）・0x5e28B5858DA2C6fb4E449D69EEb5B82e271c45Ce（V2 wstETH）・0xB72dA4A9866B0993b9a7d842E5060716F74BF262（V2 WBETH）の全部の印、ブロック 26,603,567〜26,704,367（約 14 日、11 区間・読めなかった区間 0）→ 146 本。RigidRedemption（0x1a7ab636…・0x0a839fbd…）は **0 本**。
- 清算の印（0xb59dc973…）16 本：V2 の 14 本は全部 0x4545e97854… が自分の peUSD（0xd585aaaf…）で払い、1 回 peUSD 0.78〜3.38 → wstETH／WBETH 0.00044〜0.00197（上乗せは約 1 割＝1 回 0.1〜0.35 ドル、ガス 0.000042〜0.000059 ETH＝0.07〜0.09 ドル）。例 0xedd7c0bb79ee0072edaedf66df38a75cd0b1dac39eb5c12c5843ce53376338c6。V1 の 2 本は、何でも拾う bot（0x8b81de2d・0x7a80de9e）が eUSD 45.77・15.61 を Curve で買って stETH に替え、残り WETH 0.00064＋USDC 0.91 と WETH 0.0001。
- 判定：**まねない（小さい）**。14 日の清算の上乗せは合わせて 約 4 ドル。peUSD を先に持つ必要があり、売り場も薄い。

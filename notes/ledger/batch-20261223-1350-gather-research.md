# まとめ仕分け 2026-12-23 13:50 JST（scout-pc）

- 流し見の当たり **609,550 件**（重なり除く。サーバーの過去分を含む累計。前の回 13:00 は 602,656 なので、新しい分は 6,894）、46,630 組・46 チェーン。サーバーの値だけで仕分け。
- 深掘り候補の上位 100 組を受領書と突き合わせ：両側の売買 82、答え待ち 18。残り 23 組は突き合わせていない。
- この回に頼んだ受領書 1,124 件（gather 1,118・research 6）のうち、届いた 261 件を仕分けた。ethereum 339・bsc 348・base 103 などは答え待ち（下の「依頼の詰まり」）。
- research の単位 132 本（取引の無いもの 74）、拾った取引 396 件、新しい 6 件。6 件は両側の売買 5 と、ノートにある scroll 0x8f314cf5。差し引きで新しくプラスの相手は 0。

## 依頼の詰まり（測定）
13:31 の版で待ち 75 件、その回に答えたのは 18 件。呼び出しの枠 40,000 のうち使ったのは 1,365 で、止まる理由は枠でなく時間（13 分）。前の回までの gather の ethereum・bsc・base が 05 時台から残り、受領書だけの依頼が eth_getLogs の依頼の後ろで待っている（同じ話は problems P158）。直すのは道具の持ち主。

## 深掘り候補の上位 100 組の突き合わせ

| 判定 | チェーン | 送り主 | 呼び出し先 | 流し見の回数 | 流し見の純益(USD・読んだ数字) | 受領書の数 | 種類 | 受領書の例 |
|---|---|---|---|---|---|---|---|---|
| まねない（両側の売買） | avalanche | 0xa780c467f531bce0f0470610bdbd4d236e3fd42a | 0x98068b47a7d4b19a6382622f1c488eb53cc682a5 | 22 | 3574.38 | 7 | swap 6・pay 1 | 0x78de6c662b60e0867e32492615bdd700268edd6b95ca529d737d1c72117a3e5e |
| 答え待ち | ethereum | 0x0430c0cd447397d5411aea19933165bd96c46fe3 | 0x6593768febf9c95ac857fb7ef244d5738d1c57fd | 3 | 2508.02 | 1 | swap 1 | 0x8d424818041ad55d3dd447996734c1fc85c7023790f13f328112c2ff9a2fc043 |
| 答え待ち | ethereum | 0xdea5b5d697541fa1219f3864a8b9cbe4aeafde1f | 0x96b22eb7178d116797e57197e586b70fedae8fdd | 3 | 1969.63 | 1 | swap 1 | 0x172a7783fdd1226ebed4915fd8c1e2b645e83ae5f19d26347c81aa3235ef8838 |
| 答え待ち | ethereum | 0x315d2ee4fccda0def532ef4108ff57204f8d9eba | 0x5539000cd2838f1e6d58b2cf66dc6a7194555910 | 15 | 1809.99 | 1 | swap 1 | 0x7eace0b3e9c57840fbe2f1a97201c7aa88e2e29393a2bfed59e9342108be9676 |
| まねない（両側の売買） | ethereum | 0x3528e86134291b0d7eea6b1599fa23fb2e275bf5 | 0x3de0add63e4ddd5733c67a767218e8e073ac75a5 | 4 | 1401.76 | 3 | flat 3 | 0x3d0720c7b0f71988c92059394cd88ab1923e4d3073364826bdd1c57a1fe4e562 |
| 答え待ち | ethereum | 0x9e32a2265134bc8dd72149d070fcef45a9c3f322 | 0x9e32a2265134bc8dd72149d070fcef45a9c3f322 | 4 | 745.80 | 1 | swap 1 | 0xa8c1cde6c1e368fdbdcc0af036f762b3035c5da04a8671b2cdc4345c8326ba00 |
| まねない（両側の売買） | polygon | 0x54a56f3cca8d23713fe76e9cc565817eb9815b6a | 0xe28e2c8d240dd5ebd0adcab86fbd79df7a052034 | 6 | 214.52 | 3 | swap 3 | 0x04373d4fe1fda0783dc63b77be781ffb2ad2d336e1798ecd680e5e8b59e16db6 |
| 答え待ち | ethereum | 0xf5c08d55a77063ac4e5e18f1a470804088be1ad4 | 0xddc796a66e8b83d0bccd97df33a6ccfba8fd60ea | 3 | 193.97 | 0 | - |  |
| まねない（両側の売買） | bsc | 0x187a417fc88b5bbf644e09c5fbfe3ce77b29eb50 | 0x11a8d92f431c94f68013ddd25e512b306b07aed1 | 3 | 189.03 | 3 | swap 3 | 0x490f371fcdbb5cd8655855ed40af3fc8363d76544894bc962901f9506b684372 |
| まねない（両側の売買） | robinhood | 0x8f082afe82abb8a6a4e44e19c1891d5ea86fd4fc | 0xcfbaa9cfce952ca4f4069874ff1df8c05e37a3c7 | 4 | 180.91 | 4 | swap 4 | 0x02df08dcc24f9edf6652b943b24b8357a30e06ce1b3267f8f19bb1c94bf9e294 |
| まねない（両側の売買） | base | 0x7e6a1e78c8a4f6df4dc743b5f12784b2fedeb533 | 0x637b4b3025613c40ae9ff63476410975ae66f812 | 22 | 101.45 | 10 | swap 10 | 0xf65ceb498a552fc219170f7e5ae1d7dd47cb1bfaf9c4f5990eb361a336c4e950 |
| 答え待ち | ethereum | 0x99fa40e0ae03c8202d143e6d568ddcecb036a382 | 0x3167c452fa3fa1e5c16bb83bc0fde4519c464299 | 3 | 95.68 | 0 | - |  |
| 答え待ち | mantle | 0x8c37501e1d1911441e8999aff20ab74dddf77334 | 0xb52b1f5e08c04a8c33f4c7363fa2de23b9bc169f | 4 | 78.13 | 1 | swap 1 | 0x821589ec8af090749d9d9cfa6877d5d6c99fe13d5fe059db0697de2ec22873bc |
| まねない（両側の売買） | ethereum | 0x87ade546353bf88bc84d356ef6983e06c5ccbd2e | 0x87ade546353bf88bc84d356ef6983e06c5ccbd2e | 3 | 75.98 | 2 | swap 2 | 0xa08b6d41a38ef12433f0ed41c4a02ae6cc84612277b8884cf7aba4089c0ce7c9 |
| まねない（両側の売買） | ethereum | 0x01c9d308c87137314b1f13e081009ae5827feaf8 | 0x01c9d308c87137314b1f13e081009ae5827feaf8 | 3 | 71.69 | 2 | swap 2 | 0x860699748031b03a49441fc47bbe4b6d7819613f4f796dbb0005e73dc2777781 |
| まねない（両側の売買） | base | 0x4f17b584a9957188bbdcd1fcf7beb24cda247fca | 0xdd216231a7eafac9672a0475d01a58f4809bd9a3 | 4 | 68.94 | 4 | swap 4 | 0x3d1a445e10ca355088ddb5923ec7924d80720a04ab25ba35fd694f235b341a51 |
| まねない（両側の売買） | base | 0xbb572ed594e949296850317f434ebd1a2f96ca6d | 0xb4ba212dd5f10308f81c16d231d45b5d7cb0acf0 | 20 | 65.34 | 5 | swap 5 | 0x71bff924a3f4012d09f3a189db8b948fde3c25972741fe9ad9e33074dff37474 |
| まねない（両側の売買） | base | 0x177f951fce5e5caab947c3d12a072e847cb95f2e | 0x4e38fc82eae6b342764a80da8312baed41af942d | 3 | 59.70 | 3 | swap 3 | 0xd9bada86b04b8e805d4d3dd5542de8df5bbdaa1f9964f134d5bd28e755d24dab |
| まねない（両側の売買） | hemi | 0x900bedd7043c618e82e15b56cebb9c3f4e3bc8a7 | 0x582d13bf063c69e316784503f8261546bf8eaeb5 | 4 | 57.26 | 4 | swap 4 | 0xfa935ed6aa11471246f3a6e8d5a27d9162c428d7c9e5eccebb3f7f389f64bcab |
| まねない（両側の売買） | base | 0x60da62f7009d5aed5a89adf85b460c3b0e6d841c | 0xb4ba212dd5f10308f81c16d231d45b5d7cb0acf0 | 11 | 55.87 | 5 | swap 5 | 0x681d79834165b33c095ee1d0efe2528817740adbf6a74204e82e99f51be6e6dd |
| まねない（両側の売買） | ethereum | 0x4885e698820201b5c10b9e9d14398253b4eece42 | 0x4885e698820201b5c10b9e9d14398253b4eece42 | 3 | 55.40 | 2 | swap 2 | 0x2d1b37d2f0b4be5ebd3e07cd970b0834782e312d8bee75bf79798a1d8483707a |
| まねない（両側の売買） | base | 0x75566fcfb455a05094f1e1f0cc35bfa5bdd93ae8 | 0x1a0efdf8648082ca37bfb939af7207fdfdd5cdca | 10 | 49.24 | 4 | swap 4 | 0x8424d9c3f6e4d5387b7761bf8e274d4dee309b0978938ce1f8d42c11badcabef |
| まねない（両側の売買） | ethereum | 0x70458de328ad24010d3128298221ffa7c8019679 | 0x70458de328ad24010d3128298221ffa7c8019679 | 3 | 41.16 | 3 | swap 3 | 0x6b4f499a7b8b745aece1f90698276a77ac34680f156a02ac5438da4d64f18c20 |
| まねない（両側の売買） | sonic | 0xa63c0a7007fffd9eedd28f4379b7113d916cd329 | 0x71dfbff99ea104012219d57047b30d51528df963 | 3 | 30.29 | 3 | swap 3 | 0x0bac262173b123f77821851d84e1935544573ca423225c48baa35c1667895bf1 |
| まねない（両側の売買） | optimism | 0x110e7618517b9ce8302577d79fd842a328a24826 | 0xb1bf82fc0abce3187034a1225c004f718683a0f0 | 5 | 27.34 | 7 | swap 7 | 0x4ac3a8ea72241e2f4a22c9686a1800c03b99401d17870544515e0b263e405e5f |
| まねない（両側の売買） | ethereum | 0xe6395584d6d4f2d6764557b49c4f949a4713638c | 0xe6395584d6d4f2d6764557b49c4f949a4713638c | 3 | 27.13 | 3 | swap 3 | 0x336b6c5a9597f5648f1075680d059640e6732c91119196cd53ec90af1f781807 |
| まねない（両側の売買） | base | 0xbb572ed594e949296850317f434ebd1a2f96ca6d | 0xef3592f498da92ab47c1a31252c9115c9cf2215e | 22 | 23.96 | 5 | swap 5 | 0x71bff924a3f4012d09f3a189db8b948fde3c25972741fe9ad9e33074dff37474 |
| まねない（両側の売買） | base | 0xccd0c149a6a53c2e63649b3b2e1579a83444667e | 0xc4ebc833964ff50aa70275329befa48692c1ff52 | 9 | 18.64 | 4 | swap 4 | 0xc678a4f79cb1f3435f68c1af98ff69c2a519b1ffa71f22dd95a86a9a40884a30 |
| まねない（両側の売買） | ethereum | 0xb4421830226f9c5ff32060b96a3b9f8d2e0e132d | 0xb4421830226f9c5ff32060b96a3b9f8d2e0e132d | 3 | 17.49 | 3 | swap 3 | 0x73c9ab31f416742117961e4f8c3829232e6e5782c7dc1a3d2e4b944241037308 |
| まねない（両側の売買） | bsc | 0x1c8f435a7a86a47490e9c9e15cd1af573985d94d | 0x5a8aeecacf4c16caf13259ff2e8285b34cdea16a | 3 | 16.88 | 3 | swap 3 | 0x79c21515cf23face59fc3b5254e44e2f8e42a1bfffab43ee6b75008bbc723aae |
| まねない（両側の売買） | ethereum | 0x1ba22fd1e4384e4bf9ae8fcc68087d8815c5b696 | 0x0acd6f61170b5051c6ae200de3902e2227caa3aa | 3 | 16.65 | 3 | swap 3 | 0xe6aaee989ff1e446818ad9da2f9ba951e68dd084b84cbf5c515b0759dcef65aa |
| まねない（両側の売買） | base | 0x60da62f7009d5aed5a89adf85b460c3b0e6d841c | 0xef3592f498da92ab47c1a31252c9115c9cf2215e | 13 | 15.49 | 5 | swap 5 | 0x681d79834165b33c095ee1d0efe2528817740adbf6a74204e82e99f51be6e6dd |
| 答え待ち | ethereum | 0x4fea7aa5c6d2d49c6bf372a6f6fb353ea413ba5b | 0x785a34960def597dcf5b4cc4b8d6fc08444eb266 | 4 | 15.17 | 1 | flat 1 | 0x784cc14f03a44a6184672991b817cb7d3c31353f8767de334954f6787e2c7455 |
| まねない（両側の売買） | monad | 0x6f74f6dce646c2b31cd34be292155efc242e321a | 0x9d1c7a732b0e906ef1dda79d8409579ba2d1d83d | 6 | 14.97 | 4 | swap 4 | 0xdd942609918da6c697a800b915eb02377f0041e276bef2fac463dcc523dc1a2e |
| 答え待ち | base | 0xda0d1131848113986f49d8d94584cdbd0a946863 | 0x164ae30394579f541694f79ede195e2c4684db95 | 3 | 14.64 | 0 | - |  |
| まねない（両側の売買） | base | 0x01371c30c848a1511eba55f9ebe13c1ef056ab09 | 0x9969fee951e8c7a837442206f7eee144fdb362b1 | 3 | 14.46 | 2 | swap 2 | 0xdc264c331d7cbeaf97a1cc0bbe1e35ccaf3cec2c21424783b23467728403dab1 |
| 答え待ち | ethereum | 0x869994c3174f6c7da15c375776714eb941a5e853 | 0x869994c3174f6c7da15c375776714eb941a5e853 | 3 | 13.92 | 1 | swap 1 | 0x7497a7a807c0e5384af2d10d3a64441db03cefc532308ab315d79032ac288b62 |
| 答え待ち | zksync | 0xffffffdce8f6b63ded0f56f6947503c9f22b2aae | 0xda2900ef519dd7f3b93f447b0deb5cb6ea1514e7 | 3 | 12.80 | 0 | - |  |
| 答え待ち | fraxtal | 0x0ffad609d35c4bef104ee245a9c4c891d463aa2a | 0xb3926def2e0989b0700a57034c9a211bfbcf858b | 4 | 12.53 | 1 | swap 1 | 0xc82deb75c3332fd6c23d0f001e702d7c61a50f50e8e023b3ebf3a701af5a169b |
| まねない（両側の売買） | base | 0x7e6a1e78c8a4f6df4dc743b5f12784b2fedeb533 | 0xbcca3a09e1903a022219bb5ef6fe46a22f9e5a93 | 10 | 11.58 | 10 | swap 10 | 0xf65ceb498a552fc219170f7e5ae1d7dd47cb1bfaf9c4f5990eb361a336c4e950 |
| まねない（両側の売買） | ethereum | 0xfc7a1faa7ebcc7d5a19fa495078875d0a25837ae | 0x251b6a7815b91fa09b719ed115d78cce0a5b341e | 3 | 11.30 | 3 | swap 3 | 0x015000b7dfaf8d799a08fd3a366dcac62fd5514e15376cbbaba8c49bfbdb4f89 |
| まねない（両側の売買） | bsc | 0x05a1448316c3335ce77178aabe62f1497dd84969 | 0x05a1448316c3335ce77178aabe62f1497dd84969 | 3 | 10.82 | 3 | swap 3 | 0xc78c5de9f26cee9565406e9f07ee0043a2066c056bc04b88e3df05346ffc8cec |
| まねない（両側の売買） | ethereum | 0xf74ce050269f21030a2c29ecfa7188da8871d317 | 0xfe837a3530dd566401d35befcd55582af7c4dffc | 3 | 8.96 | 2 | pay 2 | 0xc28031ada31c1852b19e7a601484c34b9723a4853a25055a3b196d98311228d2 |
| まねない（両側の売買） | base | 0xa393e65e34c17e0fdcb99e109c175e6ceeeb8399 | 0x7b5f76151a4b644080a36a952d73d3aa759d6adf | 8 | 8.10 | 4 | swap 4 | 0xdfc40d9820aa121f34437ba246aca99c914865bd58ba7d53d7b11b360aee8e3b |
| まねない（両側の売買） | bsc | 0x3fba0ad31fd46d76976ccc0b02d2e102adf4277b | 0x3fba0ad31fd46d76976ccc0b02d2e102adf4277b | 4 | 7.78 | 4 | swap 4 | 0x31b0730572056717b11301494ecdeeb9488237d54980cb8bb825b21faec9b325 |
| まねない（両側の売買） | ethereum | 0x6722b2c28d7d299b56a5febedbbe865a84ee0d7d | 0x449837ecaa5012d5ec3f11d282c899516a80b2b6 | 3 | 7.74 | 3 | swap 3 | 0x623171c857b61024d0bef7eb8420b275fa1fb0be668003a608586a12f20db90e |
| まねない（両側の売買） | unichain | 0x4b4cc6f539dd069ac8a25b584055b85e12a3412f | 0x6f16381f6b385eb91b882279bb710802dc810a83 | 3 | 7.65 | 3 | swap 3 | 0x26a014f88a7690852bd58ab0428a46d11d35a9651ecd45e21103fbb05700e42b |
| まねない（両側の売買） | ethereum | 0x6cd31d0043a4c75a1ce1669f25d35fb8ab37a97c | 0x6cd31d0043a4c75a1ce1669f25d35fb8ab37a97c | 3 | 7.56 | 2 | swap 2 | 0xa905ec975637177bda0cf1b485d31e983dda8536bf1a15068e489b6a0dbda21c |
| まねない（両側の売買） | ethereum | 0xbc2a5d4ccedd14d651f4c4a1fc3603663b2ba644 | 0xbc2a5d4ccedd14d651f4c4a1fc3603663b2ba644 | 3 | 7.46 | 3 | swap 3 | 0xf0277add7072216c328442acfb6e9db97464dc67a074cc1dd3d3d927757ba2b6 |
| まねない（両側の売買） | base | 0xddd3796df5644752dfa5b1e4fbbb237653a1c999 | 0x989707645feea411e9a4902ad9380ad20873e78f | 3 | 7.44 | 2 | swap 2 | 0xbf048107221c991eab5a8999580919575ca0431e85fdaa38a46eba873f5596f4 |
| まねない（両側の売買） | ethereum | 0x147ccda561796866c746e8303d2e2380e48aacfb | 0xf4e26233c9ef57ea7d54d6bc0db278ecae06d3c6 | 12 | 7.23 | 2 | swap 2 | 0xa3e62cc0af102dec95887f81fee765d6d7a9756c19bec44bc2e7fc4a65d0d46f |
| まねない（両側の売買） | katana | 0xbc3d6787e888e7814808d5eeddc9147b63c583ea | 0x51acfb0f4d8cd14ab6cdb084f5befcd1f91fa57d | 3 | 7.15 | 3 | swap 3 | 0x4e135f379655a393dfeda84884a8f6e302ddb864e42695ffeaca0b7d8cd08c2a |
| まねない（両側の売買） | arbitrum | 0x6421c8cc9d57f11bde82f02fcf489190d3033e2a | 0x6421c8cc9d57f11bde82f02fcf489190d3033e2a | 5 | 7.09 | 4 | swap 4 | 0x7ae88b684cd008af3a80c29252886d73bee23c3149c80ca3c0c2013ec72f92a2 |
| まねない（両側の売買） | bsc | 0xe03914e8f4e797e06ffd421d21aa6412347110ff | 0xd2b5b51574e438c56c2a8073f9dbb7f7c920ef4b | 5 | 6.87 | 4 | swap 4 | 0x475654a4cd218c634d357b2411a2e7721c6be36ff4f19595b7c3570d38f62344 |
| まねない（両側の売買） | polygon | 0x18e17537821c6dc8232524d9763b41b734a64f46 | 0x56f537ebc6dea2ee28fba6972ff36d4434cf5143 | 5 | 6.86 | 5 | swap 5 | 0xdfcb9944b2c749d096cdfa0d77d9dbfb36a54cebcb56d8559458a8e9fac1770d |
| まねない（両側の売買） | polygon | 0x0a58afbd7bd7b07b0a66f8b743e0040b52407d9b | 0x0a58afbd7bd7b07b0a66f8b743e0040b52407d9b | 3 | 6.77 | 3 | swap 3 | 0xccbfea8a95cfa777ee7b7b9015a9bfaf03cc79d67fda319697b40472410a2b7f |
| まねない（両側の売買） | ethereum | 0x989ec73ed30ea23acc186adde11459b65171b1a0 | 0x989ec73ed30ea23acc186adde11459b65171b1a0 | 3 | 5.94 | 3 | swap 3 | 0xd7bee0b5e790394d93d5941585467b4ce86e3abc85420d767d3c55821202ccc0 |
| まねない（両側の売買） | base | 0xd4049ecc92a9f02e19f80f6bfbdbf195ee888039 | 0x12d2442e036d86318dcc4c4762167b5c06649636 | 4 | 5.93 | 3 | swap 3 | 0x539c0c97740cb2c62e8deea26ca65bd44755b487962787a52b5fe1b597a437eb |
| まねない（両側の売買） | bsc | 0x9b994aa8162b132b9a0c228f8f547d37907cf5ba | 0x9b994aa8162b132b9a0c228f8f547d37907cf5ba | 4 | 5.82 | 4 | swap 4 | 0x9f439032e585dd035809d4e1396df6a62f477a77ff89e4a1f456d39847183810 |
| まねない（両側の売買） | ethereum | 0xa873ea5db09816c84b242694d08ab7edd95085e6 | 0x00ed879d559851dff732497130a7438f9946f16f | 4 | 5.79 | 2 | swap 2 | 0x27f18bc428428b1fdc0aeb9b073ead691f5815cb9ced6dd9075226935ba8fbf7 |
| まねない（両側の売買） | ethereum | 0x006d9f269695ad9eb8f727f042ee380684332916 | 0xfd2f522d8a44931e847803871b347e928efd3355 | 3 | 5.70 | 3 | swap 3 | 0xe632d9278a832d889ef0ab6b84a0d0ce37b842e230f1bc24254a41adf840f4d0 |
| まねない（両側の売買） | bsc | 0x3cbcc46eb8c6eee7e7af1118b469d41284a39f8c | 0x3cbcc46eb8c6eee7e7af1118b469d41284a39f8c | 3 | 5.63 | 3 | swap 3 | 0x0a794b2f8105a6f205f4b673967090ce637eb8d60b620dc9ebbf5f2697ec64a5 |
| まねない（両側の売買） | robinhood | 0x6421c8cc9d57f11bde82f02fcf489190d3033e2a | 0x6421c8cc9d57f11bde82f02fcf489190d3033e2a | 3 | 5.22 | 2 | swap 2 | 0x16603ee18bda2ed35af7ffbcabc1ca08c13b17abef2208d73f25099c7a2004b2 |
| まねない（両側の売買） | arbitrum | 0x51bf02e346a38c92ecf6a85fb50c9db9a325b0c0 | 0xdd1d986909f97e5e510af9216d3a95ca6ccb6f10 | 5 | 5.20 | 3 | swap 3 | 0x572ce311e174cc03376e103811381bbea4a722409d0c874b2d6aa3bafc6657fc |
| まねない（両側の売買） | base | 0xe03914e8f4e797e06ffd421d21aa6412347110ff | 0xd2b5b51574e438c56c2a8073f9dbb7f7c920ef4b | 7 | 5.16 | 3 | swap 3 | 0x0a96930812c5296d473fed32decdf3f411a79bc90e9b1feba8a08c81a93e93f8 |
| 答え待ち | celo | 0x7b684304c999a2d433c3bf6686dc4e779e8a956c | 0x3c255ded9b25f0bfb4ef1d14234bd2514d7a7a0d | 3 | 5.14 | 1 | swap 1 | 0x248b1922b3e52d0fa55021356aca6f14fb57f8b279ebfbb203c30d6ead4347c8 |
| まねない（両側の売買） | base | 0xc1230cc43b0aa16fe6ee68a0bc54b8207a0beb3f | 0xc1230cc43b0aa16fe6ee68a0bc54b8207a0beb3f | 6 | 5.02 | 4 | swap 4 | 0x46002adbd425a2a1cfcbccd60979e74142dfc0a37efc86d9fd7a8d27de587243 |
| まねない（両側の売買） | hyperevm | 0x5a69a60ca8a4d189855b33bd9f1bbe71095c1039 | 0x140a75cdc09b1a95c9f2864b31c47d6bf8d5a862 | 15 | 4.88 | 2 | swap 2 | 0xc2d870fc273560036a27bf6d4d0f7f3e280ff3e5406d237aa0502e90b494edf1 |
| まねない（両側の売買） | ethereum | 0x1c58b30549c39137b039572f19316a5cfc88dc4a | 0x92cab7407eeed80997ef7d0fdd56afb9b00b6111 | 5 | 4.87 | 3 | swap 3 | 0xd04b7f9f9e532f771d637fb4beb32e131ce799194afb0c214d5313c2f4d8513e |
| まねない（両側の売買） | base | 0x4ed7736087d78e84363d12d6d16e50d70973ed0b | 0xca9f2b2d85fad31787b577ba5a16fab1f0e2e1fb | 4 | 4.76 | 3 | swap 3 | 0x363d808a93d58efb4df0ba57c5a6a7664216813a57ec0b5b6db8aea9c149e556 |
| まねない（両側の売買） | berachain | 0x27ab28d8c2352c259f4183b893f4c6fdf2d42ef7 | 0xeae21711a26ff4b036ccad07acccdbf3154b27a3 | 15 | 4.66 | 4 | swap 4 | 0x603c4f434ce1b1e33b5d156067d97e16643a0a92d447e6c116a426e4eea1c3d1 |
| まねない（両側の売買） | monad | 0x000002abc8f53eccd78ef494727434dc762a9285 | 0xf7b18c892174197279767d0bce2037e8e22fd69e | 4 | 4.37 | 3 | swap 3 | 0x4264561bb77cd71cc4a60afb5e10cb6b28f8175956a39780543c2afdcaec665a |
| まねない（両側の売買） | base | 0x412172df5ac70a0046b9b6e0062071979d425eab | 0x56a7e031b803917e093d534bcf6d83365e5b442f | 3 | 4.32 | 2 | swap 2 | 0xd854ff646198ac494be3202c8a5287ef7f1e87a58aea1eec8f7d1cd12adf12c9 |
| まねない（両側の売買） | ethereum | 0x7349d1a81acd59d55d0d03c7c50b17b691f0a6ea | 0x0a4a5d650543430b22a68c836eb043ebff3a8336 | 5 | 3.98 | 4 | swap 4 | 0xe567ed4f6b0d75f8e60a45fe2d58f3ff6e38c5e023fca38a9eca072abec6ab4f |
| まねない（両側の売買） | monad | 0xb090c345241396cbcee3bbcadfc80539eaf0bc6f | 0x9d1c7a732b0e906ef1dda79d8409579ba2d1d83d | 29 | 3.95 | 4 | swap 4 | 0x01310fa57c57c40c066e48f8b514ab96c7ac0fcf6730b8558d0affa28d5e3e7b |
| 答え待ち | hyperevm | 0x27bb1c1a86d43fd34b8f5a64c189aab9ecd7908a | 0x324126250aae1572cb6649e3bec9142c2b7aa87b | 4 | 3.93 | 1 | swap 1 | 0xafe518a2f2624bacd5aee5de00d3fcec7957d2eabd58a43551151311f0501262 |
| 答え待ち | base | 0x323d552f1594eefcd7f19561cb95806afb0b60bb | 0x09138270cbefce33e2ed7f0374dd9cf923e8f44b | 3 | 3.86 | 0 | - |  |
| まねない（両側の売買） | polygon | 0x5ae1c770b8393d5ed89b5e2f349395c61936e1e4 | 0x8338240020dc911563e9fe601533fe13afbcfe2a | 8 | 3.76 | 5 | swap 5 | 0x0bb0183b547bd190d0964bfa8a9fbabaaa005779eb4c40afc9dfd0ada89d23e1 |
| まねない（両側の売買） | celo | 0xc408c4343cf7fe547dd3e0789047e05edc5101bb | 0x583dd0aa2fe6078662dae981a1e0c814d5d735a9 | 4 | 3.71 | 4 | swap 4 | 0x81daed8fa805946965a9251efc992c9b25d71ece619df0b8c6df9530ccbcbef4 |
| まねない（両側の売買） | polygon | 0xaf31afd814994b724f46a32e9ae815afe418faf4 | 0xaf31afd814994b724f46a32e9ae815afe418faf4 | 4 | 3.67 | 2 | swap 2 | 0x0981e4b18d6282d9bf93a1634d2ee1e4e478b3c8910d21908bb0260131ae1de4 |
| まねない（両側の売買） | robinhood | 0x5babe008a75b9f8d7c36572f82f3b4b43a30d61f | 0x1d3c55311f8bbac251014c527cff38c84f73b31a | 5 | 3.45 | 4 | swap 4 | 0x321fbf7297d04908bf4f2a44d9e247b0e0d644683360fd89ce3f596f868fadc6 |
| まねない（両側の売買） | ethereum | 0x6779639d77d1e9f2c8c13aefddc3f1d8398e52ca | 0x8b7d9ccd8224320ba1b89ef39b39c340694466a4 | 3 | 3.40 | 2 | flat 2 | 0x13e84b87ba9fd7181d4c916907270447be44cc88d977382df2b03f6a3606d4f9 |
| まねない（両側の売買） | bsc | 0xccdf07ecc6ad01a70a17813f13a3a0eb138242bb | 0xa7c25060daec7539e9f41b509fdc3194bf68e3a5 | 8 | 3.22 | 5 | swap 5 | 0x5e57258fcee99a5fd40eee44bbaef33be537c44a52c709d0db39c0bd199c7a1c |
| 答え待ち | berachain | 0x0c4a2e6c374cc4abd9e2265de93179f9d2b46dd9 | 0x3ffc2315a992b01dc4b3f79c8eea1921091ee24f | 3 | 3.22 | 0 | - |  |
| まねない（両側の売買） | hyperevm | 0x000000e28faa823d5b53ff6c2922c28335840375 | 0x5586c2c8223c73ec0b41d6352748e6c173372e11 | 4 | 3.17 | 3 | swap 3 | 0xa2db77c9943e3831c4a52163e0cfa2aeffce31b1d493cff538e628115fe5ebbb |
| 答え待ち | ethereum | 0x7a16ff8270133f063aab6c9977183d9e72835428 | 0xf5438dafc165b466f4a61ce57bd3aa59bcd5979e | 3 | 3.12 | 1 | swap 1 | 0x0323629942d0c2796b042c87b60c9b60eba09f134699e9a74a4d0c14eddde25d |
| 答え待ち | monad | 0x084e3a35b22de8d9e438a9e4bc7759ef637baf94 | 0x9d1c7a732b0e906ef1dda79d8409579ba2d1d83d | 7 | 3.08 | 0 | - |  |
| まねない（両側の売買） | flr | 0xfa712128e01cf5fcd210b0f530c216218944a83e | 0x3ab87f5adfcb8b6efe3bc6642724435582411413 | 6 | 3.05 | 3 | swap 3 | 0x1e473f43f1c9c39679581fc6b33da71460f7b2143ba22f84a2d31bb4ed5907dd |
| まねない（両側の売買） | flr | 0x8b7208d163913674802d95a59910e8f7f82ede65 | 0xbe998eee578525b2a6652bedd6c17467b7feaddb | 5 | 2.89 | 3 | swap 3 | 0x4aefa90a36f14dbb02a68ddc87879bc40b40321442f2fbfb0a5ed38860cde8e8 |
| まねない（両側の売買） | megaeth | 0xd65d32e81bf716abe8fb6492df2d847ecc8b3818 | 0xb4f68f0f0db545d0121cbeda973d312fa30e1752 | 24 | 2.65 | 21 | swap 21 | 0xf8dcd4f50701147833a78f1d51c4329b7b6a7c380af8d31cc2169e9d8231ec5c |
| まねない（両側の売買） | polygon | 0x29417d1823b63a504ce8ef05e194885d07e4fd1f | 0xa102072a4c07f06ec3b4900fdc4c7b80b6c57429 | 6 | 2.64 | 7 | swap 7 | 0x974b771956a3df8e8c0b81f9a2f412ae774fe50f12a012ca5cf283f63db5ae6c |
| まねない（両側の売買） | bsc | 0xbf278aed40bf62282c60087195f78b9beff42458 | 0xafe91d6375eeeedfe36942bbe8889665a872501c | 4 | 2.56 | 4 | swap 4 | 0xaa83c8a0f771a25040c026eeafcf435a35215d52a356571b5cff2e845799e801 |
| まねない（両側の売買） | bsc | 0xdae31c78ae1ba3b0b441fa239362270a3e5b31f2 | 0x00b22f9d45238d24015bafc4034f73d7b916589f | 36 | 2.54 | 5 | swap 5 | 0x5d1f04a1d97023d079974310e176587a122af30ec79c7f99d9794e894fe3c6f5 |
| まねない（両側の売買） | abstract | 0xfe2469eb5c37375866b497a43c76cb5e7a7a87fa | 0xf426e11f4a8921a92ddce50fda4772112652d603 | 4 | 2.45 | 3 | swap 3 | 0xc31773dd54208f4b17bed75944333e7197062b7d51bf820be5478e6fdcbee904 |
| まねない（両側の売買） | bsc | 0x038eeb5c8f3001db8da94f5b404175ae50fa89e9 | 0x0e93671a3f217198bd8cc56faaafdfd4109bec80 | 5 | 2.35 | 4 | swap 4 | 0x28d4e355146ce09cbd2f62e6bca456995dffe0dc00a04225d39317b122fd348c |
| まねない（両側の売買） | avalanche | 0x7764f275206f4075132f9ac460dfbb493f510826 | 0xc902e8ea747570124ffdcda2d6402881ff1da77f | 6 | 2.27 | 3 | swap 3 | 0x05bbf5c74780dbad9ed852b0843d20f694d42affca28ab6ad096b45a6e929db1 |
| まねない（両側の売買） | base | 0xcac34049fa47d7e2a800478974f9d78ac9caf162 | 0x40dd6ce82ab0822c62f99e6192ca4e80926ed080 | 3 | 2.26 | 2 | swap 2 | 0x1bf0c327afac84b5be08603d707f20da8b45a432b4638fc7d101760e1d0f1403 |
| まねない（両側の売買） | monad | 0x434fa57748623b9b3ec714a0dc110f11cd03f829 | 0x9d1c7a732b0e906ef1dda79d8409579ba2d1d83d | 7 | 2.05 | 4 | swap 4 | 0xbb07581949ed2f2d0e2ed2b94daed8d9f8d10f3102060344aa01aa653b324c0a |
| まねない（両側の売買） | ethereum | 0x87f7c6e78772d82fc4998ca55a90da0779594c97 | 0xc4e3e6b39d9ad41b6cd7bc38e37059140c32ae62 | 4 | 2.00 | 3 | swap 3 | 0xf197ffd5334d9454d5b6f2295dcaec6897ef51102c42bf7489f9393b7df1022a |
| まねない（両側の売買） | bsc | 0x8883be547563b8806b1148cf0e8c9ddf93152261 | 0xafe91d6375eeeedfe36942bbe8889665a872501c | 5 | 1.90 | 4 | swap 4 | 0xd36be94835e853771f78c3dac09300f94c4be9d5476361fc4f36ab9a39f4839a |

## gather の受領書

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 値段待ち（swap） | abstract | 0xf6e1ad80 | 0xa4890b89 | 1 | swap1 | - | 1.21e-05 | 0xac9650d8 | 0xa280106fb69dee73… |
| 値段待ち（未知トークンが増える） | arbitrum | 0x5f0c94eb | 0x7fa89a91 | 3 | loop_pos3 | WETH+1.577e-05 | 1.72e-05 | 0xc1c0e9c4 | 0xbd4ef699d8041613… |
| 値段待ち（swap） | arbitrum | 0x0be8b961 | 0x9ee35bf1 | 1 | swap1 | USDC-0.9144 | 5.43e-06 | 0xa026383e | 0x7e9e50b5d1b03811… |
| 値段待ち（未知トークンが増える） | arbitrum | 0x845b993e | 0xe200007f | 1 | loop_pos1 | USDC.e+7e-06 | 8.49e-06 | 0x80004f25 | 0xb19903a45971933b… |
| 値段待ち（未知トークンが増える） | arbitrum | 0xf62f2fc1 | 0xe200007f | 1 | loop_pos1 | USDC+0.01458 WETH+9.695e-12 | 7.77e-06 | 0x83006f0c | 0x474b9e7decf191c6… |
| 値段待ち（swap） | avalanche | 0x12645e24 | 0xc8b8fcbd | 4 | swap4 | - | 0.00391 | 0xa026383e | 0x51cb3df182e703ec… |
| 値段待ち（swap） | avalanche | 0x351087a7 | 0x2512902a | 4 | swap4 | - | 0.0106 | 0x05f81855 | 0x3580c7ebb9845736… |
| 値段待ち（未知トークンが増える） | avalanche | 0x58d15e7f | 0x6ebfb347 | 3 | loop_pos3 | - | 78.1 | 0x8b236425 | 0x0769b6ce53b2efc5… |
| 値段待ち（swap） | avalanche | 0xfe04bdf5 | 0x20bb82bb | 3 | swap3 | - | 0.00529 | 0x6c68385c | 0x60789aceefeb630b… |
| 値段待ち（swap） | avalanche | 0xf04c572e | 0xfdacc52f | 2 | swap2 | - | 0.00638 | 0x2bf07dff | 0xfefcdf725ae84992… |
| 値段待ち（swap） | avalanche | 0xf04c572e | 0x6131b5fa | 2 | swap2 | - | 0.00525 | 0xe21fd0e9 | 0x4de10e3e5a9600ee… |
| 値段待ち（swap） | avalanche | 0x351087a7 | 0x4fcfd0c7 | 1 | swap1 | - | 0.00466 | 0x05f81855 | 0xffb98e53dfc30766… |
| 値段待ち（未知トークンが増える） | avalanche | 0xccbaf64f | 0x0dc21ce2 | 1 | loop_pos1 | - | 27.5 | 0xbe945513 | 0x915aae4858dfe686… |
| 値段待ち（未知トークンが増える） | avalanche | 0x4efa2d99 | 0x1885c5dc | 1 | loop_pos1 | - | 0.109 | 0x399983a5 | 0xe14f49d2852a7d55… |
| 値段待ち（未知トークンが増える） | avalanche | 0x023d1cec | 0x1885c5dc | 1 | loop_pos1 | - | 0.0839 | 0x399983a5 | 0x612a38c2da5250ea… |
| 値段待ち（未知トークンが増える） | avalanche | 0x2418aab8 | 0x22e8fc5c | 1 | loop_pos1 | - | 2.23 | 0xf65463e1 | 0xd67427fd9f7024d1… |
| 値段待ち（未知トークンが増える） | avalanche | 0xee228dc5 | 0xfa0072d7 | 1 | loop_pos1 | - | 2.59 | 0x00000000 | 0x0d23180fa88b7425… |
| 値段待ち（swap） | avalanche | 0x70a833af | 0x6131b5fa | 1 | swap1 | - | 0.00173 | 0xe21fd0e9 | 0x3d4b91f96237e5f8… |
| 値段待ち（swap） | berachain | 0x581a9a11 | 0x0ac011eb | 2 | swap2 | - | 0.0175 | 0x2f139e4f | 0x3d587e8f6a865b45… |
| 値段待ち（swap） | fraxtal | 0x9008ea4c | 0x39cd4db6 | 2 | swap2 | - | 0.179 | 0x38ed1739 | 0x3ff66fbb6b4056b2… |
| 値段待ち（swap） | fraxtal | 0xb05d3bac | 0x39cd4db6 | 2 | swap2 | - | 0.0401 | 0x38ed1739 | 0x0544a2a56af0d4ad… |
| 値段待ち（swap） | fraxtal | 0x79737fc7 | 0x13d7d645 | 2 | swap2 | - | 2.82e-05 | 0x93674396 | 0xcb6dbf6976b72033… |
| 値段待ち（swap） | fraxtal | 0x14c0d4a6 | 0x39cd4db6 | 1 | swap1 | - | 0.0404 | 0x38ed1739 | 0x6ab5680d41b226e2… |
| 値段待ち（swap） | fraxtal | 0x581a9a11 | 0x0ac011eb | 1 | swap1 | - | 0.0018 | 0x2f139e4f | 0xc2441f4d46a75d1e… |
| 値段待ち（swap） | fraxtal | 0xae75b438 | 0xf613e798 | 1 | swap1 | - | 7.21e-05 | 0xf9dc9ce5 | 0x901d3e782da52f7f… |
| 値段待ち（swap） | fraxtal | 0xde588a6f | 0x2ba646b4 | 1 | swap1 | - | 0.0257 | 0x93674396 | 0xb871b97affa3a420… |
| 値段待ち（swap） | gnosis | 0xc0aa8d23 | 0x6a000f20 | 5 | swap5 | WXDAI+314.9 | 0.00167 | 0xe3ead59e | 0x80011af37ac16686… |
| 値段待ち（未知トークンが増える） | gnosis | 0x171b25bc | 0x30809644 | 1 | loop_pos1 | - | 9.94e-12 | 0x522bb704 | 0xc413085498d33faa… |
| 値段待ち（swap） | hyperevm | 0x8109ea0f | 0x76d91074 | 4 | swap4 | - | 0.000104 | 0xa026383e | 0xcf783d24619555ec… |
| 値段待ち（swap） | hyperevm | 0x1daa4f9e | 0x44b49e2e | 1 | swap1 | - | 1.9e-05 | 0xb61d27f6 | 0x9ce2c3b240ac2418… |
| 値段待ち（swap） | hyperevm | 0x17fc3813 | 0x44b49e2e | 1 | swap1 | - | 0.000116 | 0xb61d27f6 | 0xbcc6de6010196cff… |
| 値段待ち（swap） | hyperevm | 0x31b28e8a | 0x44b49e2e | 1 | swap1 | - | 9.86e-05 | 0xb61d27f6 | 0x5228cbea6d078fd3… |
| 値段待ち（swap） | hyperevm | 0x5fe5256a | 0x44b49e2e | 1 | swap1 | - | 1.92e-05 | 0xb61d27f6 | 0xb72f024e4b936ad0… |
| 値段待ち（swap） | hyperevm | 0x459308d4 | 0xafbe3a3c | 1 | swap1 | - | 0.0152 | 0x0000008f | 0x517ef47c1c92d6a3… |
| 値段待ち（swap） | ink | 0xd7a6c07b | 0x5567954c | 3 | swap3 | - | 1.06e-06 | 0xf9e4bab4 | 0x803719fb5fc5080b… |
| 値段待ち（swap） | ink | 0x19dadee1 | 0x112908da | 2 | swap2 | - | 3.12e-08 | 0x3593564c | 0xfe18b7dc48865754… |
| 値段待ち（swap） | ink | 0x072e67ec | 0x22ac05c1 | 1 | swap1 | - | 1.64e-06 | 0x7ab2e9ef | 0xbcb138c26bb288e5… |
| 値段待ち（swap） | ink | 0xd25c6e35 | 0x112908da | 1 | swap1 | - | 4.42e-07 | 0x3593564c | 0x6905a47373bcc8ca… |
| 値段待ち（swap） | ink | 0xe82ba06a | 0x112908da | 1 | swap1 | - | 1.14e-06 | 0x3593564c | 0xf0c4275e23de36c3… |
| 値段待ち（swap） | ink | 0x9e517a49 | 0x5567954c | 1 | swap1 | - | 1.4e-07 | 0xf9e4bab4 | 0x882ce4493a429d61… |
| 値段待ち（swap） | mantle | 0xd9efa24f | 0x86d61277 | 5 | swap5 | - | 0.0733 | 0x48430c16 | 0x628545348da992a6… |
| 値段待ち（swap） | mantle | 0x8a0b8392 | 0x5628a59d | 4 | swap4 | - | 0.0383 | 0x414bf389 | 0x73fcf98d2b774cf0… |
| 値段待ち（swap） | mantle | 0x65a8f07b | 0x3ffc2315 | 3 | swap3 | - | 0.0211 | 0x3f0bde25 | 0x3bba618febdad91e… |
| 値段待ち（swap） | mantle | 0x791242e8 | 0x3ffc2315 | 1 | swap1 | - | 0.00874 | 0x3f0bde25 | 0xb906b565bd2fa34a… |
| 値段待ち（swap） | mantle | 0x78126dac | 0xd87a4c48 | 1 | swap1 | - | 0.0777 | 0x2f139e4f | 0xd085fbbe6ae32dd5… |
| 値段待ち（swap） | mantle | 0x289741ff | 0x5628a59d | 1 | swap1 | - | 0.0173 | 0x414bf389 | 0x595e86f56c31befb… |
| 値段待ち（swap） | morph | 0xc683fea8 | 0xa7304d32 | 4 | swap4 | - | 7.76e-06 | 0x5ae401dc | 0xdcb517c8fa0a100b… |
| 値段待ち（swap） | morph | 0xacc18e53 | 0xa7304d32 | 3 | swap3 | - | 6.26e-06 | 0x5023b4df | 0x57e744211f203536… |
| 値段待ち（swap） | morph | 0xf9044bee | 0xa7304d32 | 1 | swap1 | - | 1.71e-06 | 0x5023b4df | 0xc221d7ff6a937fc6… |
| 値段待ち（swap） | morph | 0x58235bf9 | 0xa7304d32 | 1 | swap1 | - | 1.68e-06 | 0x5023b4df | 0x6ac83498a1f75dc5… |
| 値段待ち（swap） | morph | 0x98f0f120 | 0xa7304d32 | 1 | swap1 | - | 1.84e-06 | 0x5ae401dc | 0x16baf25636b6a948… |
| 値段待ち（swap） | optimism | 0x4cd934be | 0xb359dc03 | 5 | swap5 | USDC+18.68 USDT-25.81 WETH+0.04108 | 1.72e-07 | 0x2f139e4f | 0x1e8c52e21b995a93… |
| 値段待ち（swap） | optimism | 0x18a3dcf7 | 0x98374401 | 2 | swap2 | USDC+32.89 WETH-0.02 | 1.37e-06 | 0x49c36c07 | 0xbf2132531920fc85… |
| 値段待ち（swap） | optimism | 0x581a9a11 | 0xb359dc03 | 2 | swap2 | USDC+20.85 WETH-0.01376 | 1.08e-07 | 0x2f139e4f | 0x9b4d691b881b0943… |
| 値段待ち（swap） | optimism | 0x7c04e0b3 | 0x68b34658 | 2 | swap2 | WETH-0.0007278 | 1.63e-07 | 0x04e45aaf | 0x32b7e4bd12de8ac2… |
| 値段待ち（swap） | optimism | 0xb69645a1 | 0x68b34658 | 2 | swap2 | USDC+6.134 WETH-0.007242 | 8.04e-08 | 0x04e45aaf | 0xc8b9a2231adea1ef… |
| 値段待ち（swap） | optimism | 0x006d9f26 | 0x039136ab | 1 | swap1 | USDC+1247 | 3.31e-05 | 0xb9029768 | 0xaa0b5628cd775d02… |
| 値段待ち（swap） | optimism | 0x4a753e9c | 0x9ee35bf1 | 1 | swap1 | USDT-0.4954 WETH+0.0003311 | 4.65e-08 | 0xa026383e | 0xb2aa887440ad310c… |
| 値段待ち（swap） | polygon | 0x4fa80a4a | 0xb33bd56d | 5 | swap5 | USDC-173.6 USDC.e-133.5 USDT-282 WETH+0.4014 | 0.307 | 0x49c36c07 | 0x99391cd2edbbfee6… |
| 値段待ち（swap） | polygon | 0xa69daccd | 0x68b34658 | 3 | swap3 | USDT+363.6 | 0.205 | 0x5ae401dc | 0x1a3e1cd83fda5cc1… |
| 値段待ち（swap） | polygon | 0xb747a8d8 | 0xcea0bb7d | 3 | swap3 | USDT-23.41 WETH+0.1624 | 0.32 | 0x2f139e4f | 0xd8dc48a7bad5ba58… |
| 値段待ち（swap） | polygon | 0xf511af31 | 0xbf5abb3c | 1 | swap1 | USDT+0.03415 | 0.31 | 0x9d02b38a | 0xb0fb6041b9f8e7a7… |
| 値段待ち（未知トークンが増える） | polygon | 0x7c3dea64 | 0x2239eb30 | 1 | loop_pos1 | - | 0.123 | 0x002205ee | 0xd6bcdb764ca99ed5… |
| 値段待ち（swap） | polygon | 0x68accdcc | 0xa5e0829c | 1 | swap1 | - | 0.245 | 0x5c11d795 | 0x09a436f751b0240e… |
| 値段待ち（swap） | robinhood | 0xa9712832 | 0x30cda0ab | 3 | swap3 | - | 7.14e-06 | 0x2f0bd7d3 | 0xc0e7eaee47b4f9c0… |
| 値段待ち（swap） | robinhood | 0x0024f137 | 0xe4a42541 | 1 | swap1 | - | 3.41e-06 | 0x42377c20 | 0x165392902ca29b4e… |
| 値段待ち（swap） | robinhood | 0x0005dc97 | 0xe4a42541 | 1 | swap1 | - | 3.37e-06 | 0x42377c20 | 0x0f201449865da76e… |
| 値段待ち（swap） | robinhood | 0x447ed670 | 0xe4a42541 | 1 | swap1 | - | 3.7e-06 | 0x42377c20 | 0x3ca8eee82d1d91ac… |
| 値段待ち（swap） | robinhood | 0x0224d3c3 | 0xe4a42541 | 1 | swap1 | - | 4.06e-06 | 0x42377c20 | 0x0caca8a2ac17c93e… |
| 値段待ち（swap） | robinhood | 0x9cff2a62 | 0xa9c3c697 | 1 | swap1 | - | 3.8e-06 | 0x00000089 | 0x86404d6415cbaed0… |
| 値段待ち（swap） | robinhood | 0xaf8be3c7 | 0xa9c3c697 | 1 | swap1 | - | 1.54e-05 | 0x00000089 | 0xe484600e369f3c5f… |
| 値段待ち（swap） | scroll | 0xc5f6fe56 | 0xf952b81a | 3 | swap3 | - | 8.88e-06 | 0x2f139e4f | 0x4e547702e8b00675… |
| 値段待ち（未知トークンが増える） | scroll | 0x0372b633 | 0x376b6351 | 1 | loop_pos1 | - | 5.95e-07 | 0x0608d623 | 0xc1cbe2716eb027ee… |
| 値段待ち（未知トークンが増える） | scroll | 0x0449410e | 0x376b6351 | 1 | loop_pos1 | - | 6.29e-07 | 0x05aed8f2 | 0xca92bec7896188dc… |
| 値段待ち（未知トークンが増える） | scroll | 0x05c6516a | 0x376b6351 | 1 | loop_pos1 | - | 6.5e-07 | 0x05baddf4 | 0xb870e004ee298dfd… |
| 値段待ち（swap） | scroll | 0x4eecdb70 | 0xa81f6c97 | 1 | swap1 | - | 6.43e-07 | 0xb61d27f6 | 0x485fd843e9789c0e… |
| 値段待ち（swap） | scroll | 0x7ecae8a7 | 0xa81f6c97 | 1 | swap1 | - | 7.77e-07 | 0xb61d27f6 | 0xa88b7f2c32b0a8c5… |
| 値段待ち（未知トークンが増える） | scroll | 0x8f314cf5 | 0x95e41186 | 1 | loop_pos1 | - | 3.77e-07 | 0x03ea8000 | 0xfc83aa49d3026fc9… |
| 値段待ち（未知トークンが増える） | scroll | 0x8f314cf5 | 0xc9c6ef79 | 1 | loop_pos1 | - | 3.83e-07 | 0x00178000 | 0xa9ca9a943f849365… |
| 値段待ち（swap） | scroll | 0xacc18e53 | 0x80e38291 | 1 | swap1 | - | 2.75e-06 | 0x2cc4081e | 0x50f6652af8b18330… |
| 値段待ち（swap） | scroll | 0xae75b438 | 0xf613e798 | 1 | swap1 | - | 5.05e-07 | 0xf9dc9ce5 | 0x5fa9a101a787b9b6… |
| 値段待ち（swap） | scroll | 0xc4242174 | 0xa81f6c97 | 1 | swap1 | - | 7e-07 | 0xb61d27f6 | 0xbed1f2c4c6007a6d… |
| 値段待ち（swap） | sonic | 0x0c56d614 | 0xe4ba0871 | 5 | swap5 | - | 0.0556 | 0xf59a7099 | 0x245648156733cb34… |
| 値段待ち（swap） | sonic | 0x63b7028a | 0x5543c617 | 4 | swap4 | - | 0.0372 | 0xa026383e | 0x1feae53431ca316c… |
| 値段待ち（swap） | sonic | 0x1885d37c | 0x6131b5fa | 1 | swap1 | - | 0.083 | 0xe21fd0e9 | 0x7ae1f21f07028bd3… |
| 値段待ち（未知トークンが増える） | unichain | 0xe15aa18e | 0xa8fcef0f | 1 | loop_pos1 | - | 0.000186 | 0x9c41f288 | 0xbe779412a1c89090… |
| 値段待ち（swap） | unichain | 0x40ed2ad6 | 0x5f3cdbc7 | 1 | swap1 | - | 6.7e-05 | 0x6a761202 | 0xd1869a9ee2f5c53c… |
| まねない（公開の入口の利用者） | arbitrum | 0x8fd25623 | 0x00000000 | 2 | swap2 | USDC-128.4 USDC.e-36.07 WETH+0.09038 | 8.48e-06 | 0x00000000 | 0x33fd0a410438364a… |
| まねない（公開の入口の利用者） | arbitrum | 0x4c580945 | 0x00000000 | 2 | swap2 | USDC-681.7 USDT+73.35 WETH+0.432 | 9.26e-06 | 0x00000000 | 0x33b3c2b17b7d5ad1… |
| まねない（公開の入口の利用者） | arbitrum | 0x6c88fd5b | 0x278d858f | 1 | swap1 | WETH+0.01131 | 6.28e-06 | 0xa00597a0 | 0x33495ea604ddf7a1… |
| まねない（公開の入口の利用者） | arbitrum | 0x095daa36 | 0x278d858f | 1 | swap1 | USDC-14.57 | 3.43e-06 | 0xa00597a0 | 0xb8dab17df24bb340… |
| まねない（公開の入口の利用者） | arbitrum | 0x4b85288f | 0x278d858f | 1 | swap1 | USDC+15.09 | 3.59e-06 | 0xa00597a0 | 0xabcea67c1c50de5a… |
| まねない（公開の入口の利用者） | arbitrum | 0x2c76d8a8 | 0x278d858f | 1 | swap1 | WETH-0.03813 | 2.99e-06 | 0xa00597a0 | 0x7c74c96c64aeae64… |
| まねない（公開の入口の利用者） | arbitrum | 0x0f1ff040 | 0x278d858f | 1 | swap1 | WETH-0.1106 | 9.14e-06 | 0xa00597a0 | 0xb544abc34ba9babc… |
| まねない（公開の入口の利用者） | arbitrum | 0x335d9deb | 0x278d858f | 1 | swap1 | USDC+46.69 WETH-0.0307 | 6.98e-06 | 0xa00597a0 | 0x80288991ba724deb… |
| まねない（公開の入口の利用者） | arbitrum | 0x32122de9 | 0x278d858f | 1 | swap1 | USDC.e+53.08 WETH-0.0349 | 3.35e-06 | 0xa00597a0 | 0x2fa01ea471f44950… |
| まねない（公開の入口の利用者） | arbitrum | 0x39fa46d0 | 0x278d858f | 1 | swap1 | USDT+11.2 WETH-0.007353 | 3.38e-06 | 0xa00597a0 | 0x2b3d3ae23302d189… |
| まねない（公開の入口の利用者） | arbitrum | 0x3576835f | 0x278d858f | 1 | swap1 | USDC+86.51 WETH-0.05688 | 2.94e-06 | 0xa00597a0 | 0xde4937c28a9ef398… |
| まねない（公開の入口の利用者） | arbitrum | 0x21d4f1f9 | 0x00000000 | 1 | swap1 | USDC-78.9 | 4.38e-06 | 0x00000000 | 0x68fc849872a0d464… |
| まねない（公開の入口の利用者） | arbitrum | 0xd1d28c4d | 0x00000000 | 1 | swap1 | USDC-57.86 | 3.74e-06 | 0x00000000 | 0x3bb62e8d6afd1a0a… |
| まねない（公開の入口の利用者） | arbitrum | 0x154da24c | 0x00000000 | 1 | swap1 | USDC-311.8 WETH+0.2195 | 5.25e-06 | 0x00000000 | 0xa432032f12edb7c1… |
| まねない（増えない） | arbitrum | 0x89660c07 | 0x4112959a | 1 | flat1 | - | 2.63e-05 | 0x95fd15c8 | 0xb0a619c223919c6d… |
| まねない（公開の入口の利用者） | arbitrum | 0x6a7f9c77 | 0x278d858f | 1 | swap1 | USDC-34.38 WETH+0.02421 | 8.58e-06 | 0xa00597a0 | 0x9239338b999b0b4a… |
| まねない（公開の入口の利用者） | arbitrum | 0xd9e67df1 | 0x278d858f | 1 | swap1 | USDC-13.76 WETH+0.009696 | 3.05e-06 | 0xa00597a0 | 0xe66b3d180061b883… |
| まねない（公開の入口の利用者） | arbitrum | 0x87fb3b98 | 0x278d858f | 1 | swap1 | USDC-14.02 | 2.98e-06 | 0xa00597a0 | 0x1b83bb58767886d2… |
| まねない（公開の入口の利用者） | arbitrum | 0x5f143016 | 0x278d858f | 1 | swap1 | USDC-98.99 | 4.28e-06 | 0xa00597a0 | 0x3aa03925eaac8574… |
| まねない（公開の入口の利用者） | arbitrum | 0x81a75df0 | 0x278d858f | 1 | swap1 | WETH+0.09329 | 3.51e-06 | 0xa00597a0 | 0x1b5a35110d8c6354… |
| まねない（公開の入口の利用者） | arbitrum | 0xebd773f4 | 0x00000000 | 1 | swap1 | USDC-214.2 | 4.66e-06 | 0x00000000 | 0x3eb6bf3d86ff1e88… |
| まねない（公開の入口の利用者） | avalanche | 0x99bc4dcc | 0x278d858f | 2 | swap2 | - | 0.0109 | 0xaae42407 | 0x627378e1ca491b1e… |
| まねない（公開の入口の利用者） | avalanche | 0xc4e1fbe8 | 0x278d858f | 1 | swap1 | - | 0.00236 | 0xa00597a0 | 0x6831461913b43be8… |
| まねない（公開の入口の利用者） | avalanche | 0x3ff12473 | 0x278d858f | 1 | swap1 | - | 0.00121 | 0xa00597a0 | 0x17283292e6610878… |
| まねない（公開の入口の利用者） | avalanche | 0xbce0c746 | 0x278d858f | 1 | swap1 | - | 0.00116 | 0xa00597a0 | 0x66904da610f58528… |
| まねない（公開の入口の利用者） | avalanche | 0xfbea9ba2 | 0x278d858f | 1 | swap1 | - | 0.00129 | 0xaae42407 | 0x7b4477b21e230c9a… |
| まねない（公開の入口の利用者） | avalanche | 0x5217d906 | 0x278d858f | 1 | swap1 | - | 0.00109 | 0xaae42407 | 0x1f14bca37ca5bb32… |
| まねない（増えない） | gnosis | 0xcc2c2f68 | 0x222afaa6 | 1 | loop_pos1 | WXDAI+0.002477 | 0.00164 | 0xbcb15ec9 | 0x3c10e260fceaf19f… |
| まねない（増えない） | gnosis | 0xc5855fe4 | 0xc40ddc7a | 1 | loop_pos1 | WXDAI+0.001164 | 0.000876 | 0xbcb15ec9 | 0xcab29271954d4a4a… |
| まねない（公開の入口の利用者） | hyperevm | 0x7ad21a37 | 0x278d858f | 2 | swap2 | - | 6.46e-05 | 0xa00597a0 | 0x5d82c4b2d7725bb1… |
| まねない（公開の入口の利用者） | hyperevm | 0xf78916cf | 0x278d858f | 1 | swap1 | - | 4.25e-05 | 0xa00597a0 | 0xbe0e867b47af920a… |
| まねない（公開の入口の利用者） | hyperevm | 0x7e940199 | 0x278d858f | 1 | swap1 | - | 1.23e-05 | 0xa00597a0 | 0x6c205d97672a970e… |
| まねない（公開の入口の利用者） | hyperevm | 0x27ebabfb | 0x278d858f | 1 | swap1 | - | 2.57e-05 | 0xa00597a0 | 0x271f30aac2d947c3… |
| まねない（増えない） | optimism | 0xa6338427 | 0x551c92e9 | 1 | loop_pos1 | USDC+0.000202 | 9.65e-08 | 0x00000000 | 0xf1cf20b1aae418dc… |
| まねない（増えない） | optimism | 0x88123778 | 0xf8f14c42 | 1 | flat1 | - | 5e-08 | 0x15479b28 | 0xe89d4aefbb089b7b… |
| まねない（増えない） | optimism | 0x7e8f5c22 | 0xdcb39a67 | 1 | loop_pos1 | USDC+15.42 | 3.1e-07 | 0xb4ab7831 | 0x53d910a4d1947bcb… |
| まねない（増えない） | optimism | 0xe15aa18e | 0xa8fcef0f | 1 | loop_pos1 | USDC+291.3 | 0.0491 | 0xce530eb0 | 0x8f492590114496f8… |
| まねない（増えない） | optimism | 0xcb6e974f | 0x0ffef8e2 | 1 | flat1 | - | 2.28e-08 | 0x0dbe671f | 0x3f455d4d8131dd17… |
| まねない（公開の入口の利用者） | polygon | 0xc21ec1a6 | 0x278d858f | 3 | swap3 | - | 0.167 | 0x95435ac9 | 0xe1f89105283951fc… |
| まねない（公開の入口の利用者） | polygon | 0x4b7da534 | 0x278d858f | 2 | swap2 | USDC+36.04 | 0.14 | 0xa00597a0 | 0x52cd9f8949e394c0… |
| まねない（公開の入口の利用者） | polygon | 0x02584c3f | 0x278d858f | 2 | swap2 | - | 0.124 | 0xa00597a0 | 0xa1ca7a785c8d1044… |
| まねない（公開の入口の利用者） | polygon | 0x9e94c0fb | 0x278d858f | 2 | swap2 | USDC.e-8.44 | 0.123 | 0xa00597a0 | 0x314837832a9c69aa… |
| まねない（公開の入口の利用者） | polygon | 0xebee24bf | 0xb21e8ec8 | 2 | swap2 | USDC.e-7.858 WETH+0.04283 | 0.133 | 0x192b4f9e | 0x92e8b0bc6a019caf… |
| まねない（公開の入口の利用者） | polygon | 0x96d0e9a1 | 0xb21e8ec8 | 2 | swap2 | WETH+0.01945 | 0.0897 | 0x192b4f9e | 0xb7b22eb47007359d… |
| まねない（公開の入口の利用者） | polygon | 0xb9a7f2b5 | 0xb21e8ec8 | 2 | swap2 | WETH+0.02428 | 0.118 | 0x192b4f9e | 0xa159d5921b17fd5a… |
| まねない（公開の入口の利用者） | polygon | 0xee8411a0 | 0xb21e8ec8 | 2 | swap2 | USDC.e-1.911 WETH+0.007283 | 0.0939 | 0x192b4f9e | 0x3dfd993e7ca414e6… |
| まねない（公開の入口の利用者） | polygon | 0x41160d92 | 0x278d858f | 2 | swap2 | USDT+23.13 | 0.371 | 0xa00597a0 | 0x61cc6a0884edb509… |
| まねない（増えない） | polygon | 0xbee156a1 | 0xbee162fa | 1 | flat1 | - | 0.416 | 0x6d7b7040 | 0xf11562b3ee43822c… |
| まねない（増えない） | polygon | 0x46929ad5 | 0xf1840144 | 1 | flat1 | - | 0.478 | 0x00000000 | 0x35f6a7d6c07900b9… |
| まねない（公開の入口の利用者） | polygon | 0x889be6ef | 0xedf6066a | 1 | swap1 | USDT+18.79 | 0.0543 | 0x5c11d795 | 0x8fd6278aff3b6fd4… |
| まねない（公開の入口の利用者） | polygon | 0xd52dfcfc | 0xedf6066a | 1 | swap1 | USDT+0.5738 | 0.0911 | 0x5c11d795 | 0x7acede7ba5e0fbcc… |
| まねない（公開の入口の利用者） | polygon | 0x45888e94 | 0xedf6066a | 1 | swap1 | USDT+8.547 | 0.0627 | 0x5c11d795 | 0xb059c64666bdf12b… |
| まねない（公開の入口の利用者） | polygon | 0x8afa5eaa | 0xedf6066a | 1 | swap1 | USDT+7.318 | 0.068 | 0x5c11d795 | 0x015311f8de9f2d7a… |
| まねない（公開の入口の利用者） | polygon | 0x55496fc2 | 0x278d858f | 1 | swap1 | USDC-47.83 | 0.0527 | 0xa00597a0 | 0xa03cd493f206d07e… |
| まねない（公開の入口の利用者） | polygon | 0x4bc01897 | 0xedf6066a | 1 | swap1 | USDT+7.318 | 0.0554 | 0x5c11d795 | 0x88fecaba3e779a7f… |
| まねない（公開の入口の利用者） | polygon | 0x8a3894f1 | 0xedf6066a | 1 | swap1 | USDT+20.83 | 0.0978 | 0x5c11d795 | 0x32a4b527165a7bde… |
| まねない（公開の入口の利用者） | polygon | 0x7f5a427f | 0xedf6066a | 1 | swap1 | USDT+98.72 | 0.06 | 0x5c11d795 | 0xfab65c587bebcf52… |
| まねない（公開の入口の利用者） | polygon | 0xbd9c6c64 | 0xedf6066a | 1 | swap1 | USDT+9.261 | 0.07 | 0x5c11d795 | 0x37eb5d8fa13eec49… |
| まねない（公開の入口の利用者） | polygon | 0x16719b0f | 0xedf6066a | 1 | swap1 | USDT+3.899 | 0.0543 | 0x5c11d795 | 0x2290008c86b9c39b… |
| まねない（公開の入口の利用者） | polygon | 0x3a8f55df | 0xedf6066a | 1 | swap1 | USDT+0.6423 | 0.058 | 0x5c11d795 | 0x14793b0d2dfb6ff9… |
| まねない（公開の入口の利用者） | polygon | 0xe7d0d022 | 0xedf6066a | 1 | swap1 | USDT+30.98 | 0.0892 | 0x5c11d795 | 0x9e45554a3d05ea9b… |
| まねない（公開の入口の利用者） | polygon | 0x29632190 | 0xedf6066a | 1 | swap1 | USDT+7.591 | 0.0911 | 0x5c11d795 | 0xddcde813a579028b… |
| まねない（公開の入口の利用者） | polygon | 0x19c44fc6 | 0xedf6066a | 1 | swap1 | USDT+11.54 | 0.0543 | 0x5c11d795 | 0xc7f1dc7d9f382f8d… |
| まねない（公開の入口の利用者） | polygon | 0x27c8acd4 | 0xb21e8ec8 | 1 | swap1 | WETH+0.006316 | 0.046 | 0x192b4f9e | 0x4587527dbaab90b7… |
| まねない（公開の入口の利用者） | polygon | 0xc0cbaafd | 0xb21e8ec8 | 1 | swap1 | - | 0.0441 | 0x192b4f9e | 0x86fe152cf689ebd3… |
| まねない（公開の入口の利用者） | polygon | 0xc75ff00b | 0x278d858f | 1 | swap1 | USDT+121.2 | 0.135 | 0xa00597a0 | 0x296b171fd5057f50… |
| まねない（公開の入口の利用者） | robinhood | 0x88f14568 | 0x278d858f | 2 | swap2 | - | 7.04e-06 | 0xa00597a0 | 0xb2b94cce887ed467… |
| まねない（公開の入口の利用者） | robinhood | 0xb1310cab | 0x278d858f | 2 | swap2 | - | 9.54e-06 | 0xa00597a0 | 0x85eacf62835c4502… |
| まねない（公開の入口の利用者） | robinhood | 0xd67f494a | 0x278d858f | 1 | swap1 | - | 5.03e-06 | 0xa00597a0 | 0xc67827529a6e0ac0… |
| まねない（公開の入口の利用者） | robinhood | 0xb8281986 | 0x278d858f | 1 | swap1 | - | 7.15e-06 | 0xa00597a0 | 0x1f41ae94bd55ee07… |
| まねない（公開の入口の利用者） | robinhood | 0x35f1e28e | 0x278d858f | 1 | swap1 | - | 4.35e-06 | 0xa00597a0 | 0xaeea42166ac1df7b… |
| まねない（公開の入口の利用者） | robinhood | 0x9cf673e9 | 0x278d858f | 1 | swap1 | - | 2.82e-06 | 0x669dc5b6 | 0x007f180a7ec54802… |
| まねない（公開の入口の利用者） | robinhood | 0xa60bf090 | 0x29be31e7 | 1 | swap1 | - | 6.94e-06 | 0x00000002 | 0xcfd46a47035df89e… |
| まねない（公開の入口の利用者） | robinhood | 0xb7cb11a1 | 0x29be31e7 | 1 | swap1 | - | 2.87e-06 | 0x00000002 | 0x67c5eb801f4ef646… |
| まねない（公開の入口の利用者） | robinhood | 0x2c90ee58 | 0x29be31e7 | 1 | swap1 | - | 8.14e-06 | 0x00000002 | 0x4d7d79a7e3239c98… |
| まねない（公開の入口の利用者） | robinhood | 0xf4fdec1a | 0xc33acc93 | 1 | swap1 | - | 2.87e-06 | 0xa4000000 | 0x2d849ece297960ec… |
| まねない（公開の入口の利用者） | robinhood | 0x990ade4f | 0xc33acc93 | 1 | swap1 | - | 3.03e-06 | 0xa4000000 | 0x5fa97020b978a42d… |
| まねない（公開の入口の利用者） | robinhood | 0x86c641fc | 0xc33acc93 | 1 | swap1 | - | 3.04e-06 | 0xa4000000 | 0x615379209e0d65ad… |
| まねない（公開の入口の利用者） | robinhood | 0x50ecacd2 | 0xc33acc93 | 1 | swap1 | - | 2.85e-06 | 0xa4000000 | 0xcbfb22aad192d63a… |
| まねない（公開の入口の利用者） | robinhood | 0xded82136 | 0xc33acc93 | 1 | swap1 | - | 2.86e-06 | 0xa4000000 | 0x4f18389cc192456b… |
| まねない（公開の入口の利用者） | robinhood | 0xad630af3 | 0xc33acc93 | 1 | swap1 | - | 3.7e-06 | 0xa4000000 | 0x70faf0a0b5448ac1… |
| まねない（公開の入口の利用者） | robinhood | 0x7f3ae27b | 0x278d858f | 1 | swap1 | - | 3.36e-06 | 0xa00597a0 | 0x6cdeb8ed456fd4ed… |
| まねない（増えない） | unichain | 0x1d902208 | 0x8f5ae9cd | 1 | flat1 | - | 7.62e-08 | 0xd8eabcb8 | 0x98294b925543a9a7… |

## research の受領書

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 値段待ち（swap） | optimism | 0x4a753e9c | 0x68b34658 | 1 | swap1 | USDT+35.91 WETH-0.02358 | 1.21e-07 | 0x04e45aaf | 0x06ff2d5cecf2b74b… |
| 値段待ち（swap） | optimism | 0x4a753e9c | 0x9ee35bf1 | 1 | swap1 | USDT+1.933 WETH-0.001271 | 5.4e-08 | 0xa026383e | 0x215d878cb440a834… |
| 値段待ち（swap） | optimism | 0x7c04e0b3 | 0x68b34658 | 1 | swap1 | WETH+0.001698 | 4.24e-08 | 0x04e45aaf | 0xb5a5d284864ae214… |
| 値段待ち（未知トークンが増える） | scroll | 0x8f314cf5 | 0x95e41186 | 1 | loop_pos1 | - | 4.16e-07 | 0x03e98000 | 0x7b4fd2f5a0af2c50… |
| 値段待ち（swap） | scroll | 0xacc18e53 | 0x80e38291 | 1 | swap1 | - | 2.79e-06 | 0x2cc4081e | 0x85e8a43e57d0a3de… |
| 値段待ち（swap） | sonic | 0x0f0067cd | 0x4346f1a8 | 1 | swap1 | - | 0.0277 | 0xfd66ae06 | 0x4745ba93aa934280… |


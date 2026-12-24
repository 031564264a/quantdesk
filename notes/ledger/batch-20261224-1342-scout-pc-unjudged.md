# 番地が表に載っただけで、判定の本文が無かった呼び出し先 130 を受領書で見た（2026-12-24 13:31〜13:40 JST、scout-pc）

仮説：流し見の候補が毎回 0 組になるのは、稼ぎ手が居ないからではなく、番地が表に 1 度載ると「台帳にあり」で外れるから。載っただけで中身を読んでいない相手が残っている。
測定：12-22〜12-24 の流し見の当たり 431,640 件を呼び出し先ごとに足し、判定の本文（まとめの表と自動の行のほか）に番地が無いものを推定の額の大きい順に 130 契約（推定の合計 約 86.7 万ドル、流し見の値）。1 契約 2 取引、260 件中 250 件の受領書を公開 RPC で読んだ（読めない 10 件は robinhood・fraxtal）。道具 `tools/scout_batch_unjudged.py`。

結果：両側の売買（在庫）が 119 契約、輪が閉じたのは 6 契約（うち 1 契約は 2 件のうち片方だけ）、読めない 5 契約。**輪の 6 契約を前後のブロックの残高（送り主＋契約、ETH＋WETH）で締めると、残りは 1 件 −0.0002〜+0.00025 ETH ＝ ほぼ 0。**

| 契約（ethereum） | 当たり | 流し見の推定（ドル） | 取引 | ブロック | 残った額（ETH、前後の残高） |
|---|---|---|---|---|---|
| 0xa1bf34ef70af34a9865da1ede1b12480ecb5790a | 189 | 21472.26 | 0x667e9a674193fcc6365b938a726ba9e9ac4d09b3d5e2ba61d72f3b56f05c60cb | 26616613 | +0.000009 |
| 0xa1bf34ef70af34a9865da1ede1b12480ecb5790a | 189 | 21472.26 | 0x993e313b8d61972548d91a4067e77bc25090632ccd431b06841d9fe3e0508fe6 | 26697577 | +0.000023 |
| 0x199737907e02dda6970677eec41fedaddec3c539 | 151 | 18596.09 | 0x831e5f5919852242371fec0e580b77d736391af9005beddcdac876f1c5b62258 | 26616037 | −0.095505（在庫の売買） |
| 0x199737907e02dda6970677eec41fedaddec3c539 | 151 | 18596.09 | 0xb65b061063d85ae2552ee0215f12d75dab4cd376c7d742941e4c804c5377389e | 26597963 | −0.000123 |
| 0x3de0add63e4ddd5733c67a767218e8e073ac75a5 | 6 | 4623.82 | 0x3d0720c7b0f71988c92059394cd88ab1923e4d3073364826bdd1c57a1fe4e562 | 26611575 | −0.000024 |
| 0x3de0add63e4ddd5733c67a767218e8e073ac75a5 | 6 | 4623.82 | 0x92ff8bfe0d8dd76de0f52699a5d2195364aaf894fc26d411075280316a000d7b | 26606700 | −0.000031 |
| 0x50d3865a63d52c0a54e4679949647ea752107390 | 20 | 2310.78 | 0xa55b5e23c3bc3b8b4b3acff69d0e3711c20dae34b2381e28e2eba7e9eeecbdee | 26616043 | +0.000248 |
| 0x50d3865a63d52c0a54e4679949647ea752107390 | 20 | 2310.78 | 0xdc05b40debc742dd85301cc0a16e2320f7a4654721b4a448339126e7c1757a2a | 26599114 | +0.000138 |
| 0xd015ee97dde28f9f99517b670ba140f79b9aa1a6 | 76 | 2101.38 | 0x70934e3aef4efbff55e5d051bc6ddddfef4ee4fdb942adcacf3f3e4702e19c6f | 26613681 | +0.000002 |
| 0xd015ee97dde28f9f99517b670ba140f79b9aa1a6 | 76 | 2101.38 | 0x22ee64be00937f2b0166c86ac6211dad96ea8d51de01fe1765a019652e018f7b | 26601672 | +0.000001 |
| 0x912a549c34f445af21299ac940c9e76d03f3404c | 5 | 963.13 | 0x78645fd6530f36ce16ac3e3ba2b16852d94d44b3e9e09a15e4d3fc9300d7dd6e | 26608851 | −0.000177 |
| 0x912a549c34f445af21299ac940c9e76d03f3404c | 5 | 963.13 | 0x0e426f991f44a38d05b8be1cd4a35466e028d7b2e646d90354bee125def4bc32 | 26597993 | −0.000060 |

なぜ推定が大きく出るか：0x3d0720c7…（26,611,575）は「WETH +0.641」に見えるが、同じ取引で Uniswap v4 のプール 3 つに native の ETH を払っている。v4 の PoolManager へ払う native は ERC20 の Transfer に出ないので、流し見は受け取りだけを数える。

## ほかに中身を見た 2 つ（どちらもまねない）
- base 0x6994b96c6a21a6fed945eaa415c01973cce28169・0xcffd7df3fb05fb7a2a27b5cbfb9e2169587d851d：AERO の報酬を受け取りながら、自分の集中流動性を置き直す（0x4d77075b49179422d1558d234f82664e0920a09b6d870f90c09ca31e305b5ad3、74,479,346）。元手を持ち続ける形。
- avalanche 0x59aa177312ff6bdf39c8af6f46dae217bf76cbf6：投票の分配の受け取り（ledger/avalanche-0x9d13854f）。

結論：仮説の前半（載っただけの相手が残っている）は正しく、130 契約あった。後半（その中に、1 取引で閉じて残る稼ぎ手が居る）は、見た範囲では外れ。1 契約 2 取引しか見ていないので、ほかの取引で大きく残した回が無いとまでは言えない。在庫の 119 契約がもうけているかどうかも測っていない（1 取引で閉じないので対象外にした）。流し見の額は、ethereum では「残った額」の目安にならない。

## 130 契約の一覧

| チェーン | 呼び出し先 | 当たり | 推定（ドル） | 2 取引の種類 | 判定 |
|---|---|---|---|---|---|
| xdc | 0x01d45a5419d2c57b6bb8bf14f355e2a64c98366a | 295 | 177589.83 | swap・swap | まねない（両側の売買） |
| bsc | 0x13b207677d77853614ce78a0dc0658e8ca9061e0 | 3945 | 109975.34 | swap・swap | まねない（両側の売買） |
| ethereum | 0xbbadbaea7ea86bb3edc3f2d3e348558ebe74c793 | 375 | 21583.36 | swap・swap | まねない（両側の売買） |
| ethereum | 0xa1bf34ef70af34a9865da1ede1b12480ecb5790a | 189 | 21472.26 | loop・loop | まねない（残りほぼ 0） |
| avalanche | 0xfdacc52fcc3915078cc551993259d6f886b2d1ca | 56 | 21165.0 | swap・swap | まねない（両側の売買） |
| ethereum | 0x17eac911512106481e81f16e9f4c061af011be3f | 67 | 18614.97 | swap・swap | まねない（両側の売買） |
| ethereum | 0x199737907e02dda6970677eec41fedaddec3c539 | 151 | 18596.09 | swap・loop | まねない（残りほぼ 0） |
| ethereum | 0x3a0de5c99aebfe203c305279176a8c25dedd38a1 | 342 | 18323.79 | swap・swap | まねない（両側の売買） |
| ethereum | 0x23d7df418719db9bcb4fba6c959c278a3f8850a4 | 134 | 17973.56 | swap・swap | まねない（両側の売買） |
| ethereum | 0xfbeedcfe378866dab6abbafd8b2986f5c1768737 | 121 | 17318.33 | swap・swap | まねない（両側の売買） |
| ethereum | 0xbde459e2da59f0dd7696dff40f78da44133f1c55 | 25 | 16173.89 | swap・swap | まねない（両側の売買） |
| ethereum | 0x884b3eec9bd3abf14419e9749b907f4b4c4bebfc | 264 | 14888.04 | swap・swap | まねない（両側の売買） |
| ink | 0x22ac05c1907e9451c9e3ebb32151943634f4cecf | 335 | 14850.93 | swap・swap | まねない（両側の売買） |
| abstract | 0x508381b4ced348bf97a565693e5d6102316a8faf | 483 | 14735.87 | swap・swap | まねない（両側の売買） |
| xdc | 0xecf4ea7907e779b8a7d0f90cb95fe06f43b610fb | 783 | 14127.43 | swap・swap | まねない（両側の売買） |
| ethereum | 0x140022b7000081000001094700609300d2187dab | 103 | 12617.42 | swap・swap | まねない（両側の売買） |
| zksync | 0x0f9c0dcd7d751113b7d0a52c2360b099a8dcc251 | 707 | 11835.72 | swap・swap | まねない（両側の売買） |
| bsc | 0xba85435b435c487be4b49cbe63ab8ea12669ec75 | 233 | 10933.13 | swap・swap | まねない（両側の売買） |
| plasma | 0x5312708bb19e4d55ae1c4e8f22b91d8aef366c72 | 2411 | 10871.21 | swap・swap | まねない（両側の売買） |
| ethereum | 0xf555dab419429aa7a66065df7e8e513114c7f4af | 107 | 9838.29 | swap・swap | まねない（両側の売買） |
| mantle | 0x0c5dab72c115b063cc325121c70dbd279d85fd36 | 103 | 9457.37 | swap・swap | まねない（両側の売買） |
| ethereum | 0x0bc305e7e13113caed3f5486849e9518a1cc4173 | 55 | 8763.18 | swap・swap | まねない（両側の売買） |
| ethereum | 0x3e0954d9b32f823aff2f66173ffed5f453dedd93 | 113 | 8443.98 | swap・swap | まねない（両側の売買） |
| ethereum | 0x95a0a8d5f86412ced79015369ef00829af72080d | 66 | 8358.15 | swap・swap | まねない（両側の売買） |
| ethereum | 0x7299010d907316ddb601e5591298a95ec1497a91 | 38 | 7651.07 | swap・swap | まねない（両側の売買） |
| ethereum | 0x1042004e13a3fdcdee78ba8fc2d752f22bb716d3 | 21 | 7626.16 | swap・swap | まねない（両側の売買） |
| ethereum | 0xd2683c06cc8eb982cc6c7537d9e4b853f0156a7f | 107 | 7445.7 | swap・swap | まねない（両側の売買） |
| ethereum | 0xe56f811fb6c50180e512e4465fc1a6b18f4ee756 | 106 | 7097.54 | swap・swap | まねない（両側の売買） |
| ethereum | 0x9dba6edb38e5077653e5abcade2c55a75a2f6b0c | 29 | 7033.25 | swap・swap | まねない（両側の売買） |
| base | 0x6994b96c6a21a6fed945eaa415c01973cce28169 | 13 | 6295.83 | swap・swap | まねない（両側の売買） |
| hemi | 0xb5ce4ab8abb965e68f81dc7fd171ff26075490a6 | 875 | 6217.71 | swap・swap | まねない（両側の売買） |
| hemi | 0x4d28c01d850f6a64a2c654b015b09cc79883876f | 1039 | 5767.64 | swap・swap | まねない（両側の売買） |
| ethereum | 0xf7561990e7637c5446ed05bd2ea5ca725d208ab9 | 62 | 5553.3 | swap・swap | まねない（両側の売買） |
| morph | 0x936564245b69f5a293b42cbd752e0ee3bb68b470 | 461 | 5434.77 | swap・swap | まねない（両側の売買） |
| bsc | 0x1b91688f4b67fdd660b3a7ea95b3246548c03d55 | 283 | 4964.26 | swap・swap | まねない（両側の売買） |
| ethereum | 0x19082f25803d0da16902b7d3c0a78d1cf2bce0c3 | 354 | 4877.21 | swap・swap | まねない（両側の売買） |
| ethereum | 0x9a1de53c14215272ae4dcfe35a650fd7151dc403 | 6 | 4754.11 | swap・swap | まねない（両側の売買） |
| robinhood | 0x30cda0abbc9e71b3aff517ce6c73a84640be316c | 840 | 4743.24 | unread・unread | 未確認 |
| ethereum | 0x3de0add63e4ddd5733c67a767218e8e073ac75a5 | 6 | 4623.82 | loop・loop | まねない（残りほぼ 0） |
| ethereum | 0xee0d9424236d399bcf36788deaf9f7dfe8aac939 | 40 | 4114.27 | swap・swap | まねない（両側の売買） |
| ethereum | 0xb561a6867c5d31634237230e28468315340617c7 | 89 | 4098.48 | swap・swap | まねない（両側の売買） |
| bsc | 0xd8e3e5a5cc732453b38d66106572ab533759f23f | 161 | 3963.49 | swap・swap | まねない（両側の売買） |
| flr | 0xb7eedbe3d39af724a9a6e984bc30295354beb7d8 | 189 | 3756.2 | swap・swap | まねない（両側の売買） |
| ink | 0x1b35d13a2e2528f192637f14b05f0dc0e7deb566 | 7 | 3666.74 | swap・swap | まねない（両側の売買） |
| ethereum | 0xdc385c31c322351dac9ff4d7ded24e29b5d94768 | 11 | 3536.71 | swap・swap | まねない（両側の売買） |
| ethereum | 0xa26a5589936cbb28b95baff408a1222ff76493c0 | 17 | 3427.47 | swap・swap | まねない（両側の売買） |
| robinhood | 0x22d3c5ff1688b4ef7a21cdf811f154fd07395c23 | 18 | 3345.26 | unread・unread | 未確認 |
| bsc | 0xa216e180a08562ac35c21664127b8efb18212d2a | 345 | 3239.49 | swap・swap | まねない（両側の売買） |
| apechain | 0x50878a394bd638166717caf60b969a25a5609a21 | 8 | 3231.05 | swap・swap | まねない（両側の売買） |
| ethereum | 0x2c6b0c6469b50337069593cd585ff5413c74feef | 9 | 3047.89 | swap・swap | まねない（両側の売買） |
| ethereum | 0xec7364e2bdb3037b8108af27eb94ddadfe520df1 | 11 | 3030.82 | swap・swap | まねない（両側の売買） |
| ethereum | 0x43415eb6ff9db7e26a15b704e7a3edce97d31c4e | 10 | 3016.2 | swap・swap | まねない（両側の売買） |
| flr | 0x2dc9dd1862eba56e921c6d62d654573c4ae0cb27 | 422 | 2922.32 | swap・swap | まねない（両側の売買） |
| ethereum | 0x36b3e6d459bbaa8a1945127dcb2a14e361a48c2e | 44 | 2823.73 | swap・swap | まねない（両側の売買） |
| ethereum | 0x99e4a3d58e11e0f314bbe7d0e8edfab554c9d664 | 156 | 2820.3 | swap・swap | まねない（両側の売買） |
| ethereum | 0x5539000cd2838f1e6d58b2cf66dc6a7194555910 | 32 | 2748.2 | swap・swap | まねない（両側の売買） |
| avalanche | 0xa774f30bf4228a7de3ca4592b6032dc530d0e9e9 | 7 | 2697.59 | swap・swap | まねない（両側の売買） |
| base | 0xd5c6312ec57178277bbf8c34fb94965c6bddb014 | 11 | 2555.44 | swap・swap | まねない（両側の売買） |
| ethereum | 0x191ac16255f49f7c6cb2e3b2502064a805943849 | 7 | 2497.8 | swap・swap | まねない（両側の売買） |
| fraxtal | 0x2ba646b44b83c572a7165be0646854dcd9853729 | 151 | 2491.17 | unread・unread | 未確認 |
| ethereum | 0x7bc3485026ac48b6cf9baf0a377477fff5703af8 | 4 | 2450.35 | swap・swap | まねない（両側の売買） |
| hyperevm | 0x76d91074b46ff76e04fe59a90526a40009943fd2 | 187 | 2372.42 | swap・swap | まねない（両側の売買） |
| optimism | 0xf349c958bdaf2d2882b6bab4ecc53aaf1455040d | 36 | 2329.61 | swap・swap | まねない（両側の売買） |
| ethereum | 0x50d3865a63d52c0a54e4679949647ea752107390 | 20 | 2310.78 | loop・loop | まねない（残りほぼ 0） |
| plasma | 0x366176e7145efabd4dee918995c0495ea319fc28 | 76 | 2283.07 | swap・swap | まねない（両側の売買） |
| mantle | 0xb52b1f5e08c04a8c33f4c7363fa2de23b9bc169f | 62 | 2237.89 | swap・swap | まねない（両側の売買） |
| ethereum | 0xb6807116b3b1b321a390594e31ecd6e0076f6278 | 7 | 2210.71 | swap・swap | まねない（両側の売買） |
| bsc | 0x283ce6d862f9e96a85a057191ff41c6602b91f9c | 4 | 2175.81 | swap・swap | まねない（両側の売買） |
| ethereum | 0x5a276a47ce65be81bdd0363ad7caeb8937e9d8c9 | 13 | 2170.28 | swap・swap | まねない（両側の売買） |
| ethereum | 0xd015ee97dde28f9f99517b670ba140f79b9aa1a6 | 76 | 2101.38 | loop・loop | まねない（残りほぼ 0） |
| polygon | 0x8b844f885672f333bc0042cb669255f93a4c1e6b | 110 | 2083.52 | swap・swap | まねない（両側の売買） |
| ethereum | 0x71df57115ff9867c9683d8688da585a461395c18 | 46 | 2066.98 | swap・swap | まねない（両側の売買） |
| bsc | 0x218c18d02f0723291ce93aa5c0e5eb709903179a | 116 | 2039.29 | swap・swap | まねない（両側の売買） |
| bsc | 0xca5416364720c7324a547d39b1db496a2dcd4f0d | 6 | 2019.32 | swap・swap | まねない（両側の売買） |
| ethereum | 0xa397a8c2086c554b531c02e29f3291c9704b00c7 | 4 | 2019.17 | swap・swap | まねない（両側の売買） |
| hemi | 0x9c1a49609aec38c0ccd9e07be3ec9e11823bc855 | 349 | 2013.97 | swap・swap | まねない（両側の売買） |
| ethereum | 0xd925c84b55e4e44a53749ff5f2a5a13f63d128fd | 16 | 1980.54 | swap・swap | まねない（両側の売買） |
| bsc | 0x828444f229bc2fa813f13c2d96ae9f4dad7a4e91 | 202 | 1934.65 | swap・swap | まねない（両側の売買） |
| bsc | 0x91f8aff3738825e8eb16fc6f6b1a7a4647bdb299 | 66 | 1916.22 | swap・swap | まねない（両側の売買） |
| bsc | 0xd62e4abfffd6ad9a28eaa2144c6bac65c618f97a | 45 | 1852.56 | swap・swap | まねない（両側の売買） |
| avalanche | 0x20f6ee51340adeed01a59b0e65cb3703f3dc860c | 20 | 1796.62 | swap・swap | まねない（両側の売買） |
| hyperevm | 0x7051ec533a2ebfae59a4c14a2c07950e7ec10eb7 | 5 | 1791.27 | swap・swap | まねない（両側の売買） |
| ethereum | 0x5182dd482fa6bc4365cd61d1881cce62c75cee86 | 14 | 1766.09 | swap・swap | まねない（両側の売買） |
| optimism | 0x317ca3534f8cf92accb4b4366f48017e596bc34a | 4 | 1695.1 | swap・swap | まねない（両側の売買） |
| flr | 0x298d17c29a17e0a605738ce306bf46601c29f847 | 184 | 1656.59 | swap・swap | まねない（両側の売買） |
| avalanche | 0x98068b47a7d4b19a6382622f1c488eb53cc682a5 | 11 | 1599.38 | swap・swap | まねない（両側の売買） |
| base | 0x8b12ca0e3f55da41b11be7381d673efb96e61a8e | 4 | 1504.09 | swap・swap | まねない（両側の売買） |
| bsc | 0x54afee92a2173f9e0494794b8826f8fe6e701603 | 367 | 1461.16 | swap・swap | まねない（両側の売買） |
| ink | 0xa32b99005c135546033944e407c53b290b5e3582 | 9 | 1447.2 | swap・swap | まねない（両側の売買） |
| ethereum | 0x7efc5e7f2632dd72722cd9d752ccae78185def8f | 14 | 1435.46 | swap・swap | まねない（両側の売買） |
| ethereum | 0x43592e32ebc0882b2375625656acec2b2f164d3f | 10 | 1420.4 | swap・swap | まねない（両側の売買） |
| ethereum | 0x00019db9af5b57974cb395823cd1fa5347777777 | 110 | 1378.24 | swap・swap | まねない（両側の売買） |
| polygon | 0xfe807eb087439ec6e59ed5f93fad011223cb50f9 | 793 | 1369.84 | swap・swap | まねない（両側の売買） |
| zksync | 0x96adcfcd221fef6419ff6375b6bccad02e3bdd23 | 187 | 1348.51 | swap・swap | まねない（両側の売買） |
| base | 0xcffd7df3fb05fb7a2a27b5cbfb9e2169587d851d | 22 | 1312.03 | swap・swap | まねない（両側の売買） |
| ethereum | 0xb897969305a508d7dd00e4b8218827c6742c0635 | 26 | 1254.48 | swap・swap | まねない（両側の売買） |
| avalanche | 0xd0ed48346bb56b41fa9791961b806d30da03d643 | 37 | 1220.02 | swap・swap | まねない（両側の売買） |
| ethereum | 0x0e7ac94d9319ed310b4eca1709e1c3a5244f9a0c | 5 | 1178.17 | swap・swap | まねない（両側の売買） |
| ethereum | 0xbeef088055857739c12cd3765f20b7679def0f51 | 7 | 1171.04 | swap・swap | まねない（両側の売買） |
| fraxtal | 0x3494d4f0dfd4876501e20c57d055ef1d83537db9 | 523 | 1162.59 | unread・unread | 未確認 |
| ethereum | 0xe3cbd06d7dadb3f4e6557bab7edd924cd1489e8f | 15 | 1152.37 | swap・swap | まねない（両側の売買） |
| base | 0x4ede629216256eace56b32c620261da2360313d9 | 23 | 1150.94 | swap・swap | まねない（両側の売買） |
| bsc | 0x1b6c9c20693afde803b27f8782156c0f892abc2d | 4 | 1141.69 | swap・swap | まねない（両側の売買） |
| optimism | 0xa57971f3228188ed22563a40bd43d9d521f41fd8 | 45 | 1140.75 | swap・swap | まねない（両側の売買） |
| ethereum | 0x56c79d029a4e1b9232eb09a4cc748675df45aad3 | 109 | 1101.6 | swap・swap | まねない（両側の売買） |
| base | 0x8b03d6c35a152d6a03eccee175189790d5222425 | 206 | 1101.15 | swap・swap | まねない（両側の売買） |
| bsc | 0x6096376630f136e865d7cff87bf42c284d739a66 | 10 | 1094.95 | swap・swap | まねない（両側の売買） |
| ethereum | 0x2df453aa9ac59dc05030979ca67af4bbff424333 | 5 | 1088.64 | swap・swap | まねない（両側の売買） |
| ethereum | 0xdb4e06b5be62ad6249fb93838939cacbd4bfdaf4 | 22 | 1080.16 | swap・swap | まねない（両側の売買） |
| fraxtal | 0x13d7d6459f0e58ed2bcd89d0afc5e75a666a52c1 | 21 | 1077.83 | unread・unread | 未確認 |
| ethereum | 0xfe463b55dad2f2a145a7ec5293ba6a1e17ce24af | 5 | 1069.63 | swap・swap | まねない（両側の売買） |
| ethereum | 0x10f0e858ae491f48a378f674612b45c555615475 | 8 | 1049.41 | swap・swap | まねない（両側の売買） |
| bsc | 0xe1f7f56d942292eed2e961a809a1043a5e9ce473 | 43 | 1042.42 | swap・swap | まねない（両側の売買） |
| base | 0xf0a76e7438fd675517b2d7818ec87d82aaa89ee5 | 7 | 1035.47 | swap・swap | まねない（両側の売買） |
| kaia-mainnet | 0xe0fbb27d0e7f3a397a67a9d4864d4f4dd7cf8cb9 | 149 | 1029.81 | swap・swap | まねない（両側の売買） |
| ethereum | 0x5ac4c3f3d60d9186baf971aa1bda7c3924adec4c | 4 | 1027.94 | swap・swap | まねない（両側の売買） |
| hemi | 0x79f4061bf049c5c6cac6bfe2415c2460815f4ac7 | 37 | 991.05 | swap・swap | まねない（両側の売買） |
| ethereum | 0xfe0b1d42eb90a96b937a867abb7e75a9775ff7ab | 25 | 983.01 | swap・swap | まねない（両側の売買） |
| ethereum | 0x1fd87ede3e82a42e9c750d4a807ec8e33e3dd4e9 | 26 | 973.28 | swap・swap | まねない（両側の売買） |
| celo | 0x86a75b7a5591a0506785b6f2da35c4e1404f69e5 | 352 | 969.09 | swap・swap | まねない（両側の売買） |
| ethereum | 0x912a549c34f445af21299ac940c9e76d03f3404c | 5 | 963.13 | loop・loop | まねない（残りほぼ 0） |
| ethereum | 0xe41c726421007e133a59365432fe886a73b45126 | 5 | 934.43 | swap・swap | まねない（両側の売買） |
| ethereum | 0x1a360adbefa104f135ab3789c48d5a7d72e3a66f | 4 | 900.52 | swap・swap | まねない（両側の売買） |
| ethereum | 0xbca3039a18c0d2f2f84ba8a028c67290bc045afa | 19 | 898.01 | swap・swap | まねない（両側の売買） |
| ethereum | 0xf6afaf6afcae116dd37a779d50fe6c5fa6f8c8f5 | 4 | 895.62 | swap・swap | まねない（両側の売買） |
| katana | 0x22ea738c91c848b7476f13d316305773b942ad0d | 258 | 886.32 | swap・swap | まねない（両側の売買） |
| linea | 0xc2a1947d2336b2af74d5813dc9ca6e0c3b3e8a1e | 244 | 874.94 | swap・swap | まねない（両側の売買） |
| hemi | 0x7bbefbb6c5f15328946dabd412ed3be195705781 | 60 | 861.94 | swap・swap | まねない（両側の売買） |
| ethereum | 0xe7e68d336f90f98d22a479253eafa5f2424acad8 | 4 | 843.26 | swap・swap | まねない（両側の売買） |
| base | 0xecadccaaf621a474b179d310f1a9be84336e8834 | 13 | 813.7 | swap・swap | まねない（両側の売買） |

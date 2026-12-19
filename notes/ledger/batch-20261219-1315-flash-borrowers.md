# 偵察のまとめ 2026-12-19 13:15 JST：フラッシュローンの借り手の名簿で台帳に無い 118 件

## 仮説
フラッシュローンを何百回も借りる相手は、元手なしで 1 取引で取り消せる形（清算・裁定）で稼いでいる見込みが高い。名簿（event_ledger の flash_borrowers 上位 400）のうち台帳に無い相手を一度に並べ、見本の取引の受領書で種類を決める。

## 測定（読むだけ。RPC は呼んでいない）
- 出典：wiki status/event_ledger.json（更新 2026-12-19 12:42 JST。フラッシュローンのイベント 305,775 件・借り手 3,495・名簿は上位 400）。回数はサーバーがログから数えた値（読んだ数字）。**純益は未確認**。
- 台帳（notes/ledger のファイル名と本文）に無い借り手：**118**（ethereum 69・bsc 24・gnosis 6・base 5・sei 3・arbitrum 3・frax 2・plasma 1・megaeth 1・polygon 1・scroll 1・hyperevm 1・sonic 1）。
- 貸し手の内訳：morpho 84・balancer_v2 12・aave_v3 6・aave_v3,balancer_v2 4・morpho,balancer_v2 3・aave_v3,balancer_v2,morpho 2。
- 見本の取引（1 借り手 1 件）の受領書を `scout-20261219-1315-flashb-<chain>` に依頼した（5 件、3 チェーン）。答えは次の回に tools/scout_batch_classify.py で仕分ける。

## 目に付いたもの（回数だけ。手口は未確認）
- gnosis の 0x75a58ba0・0xa1a9cc16：2 日で 15,409 回・15,392 回、直近 24 時間 約 3,000 回（Aave v3 と Balancer v2 の両方から借りる）。開始時刻が 5 秒違いで回数もほぼ同じ＝同じ持ち主の 2 つの契約の見込み。既出の 0x78889a5d（4 日 42,943 回、直近 24 時間 0）が止まった時刻（1797585605）の 5〜10 秒後に始まっている＝入れ替えの見込み。gnosis は資金のあるチェーンではない。
- base の 0x8d942cba・0xaee4e291・0x2cb5f0b5：Morpho から 1 日で 727・626・577 回、直近 24 時間 0。同じ 4〜7 時間の間だけ動いた＝一時の機会（清算の波か裁定）の見込み。Base は資金があり、Morpho のフラッシュローンは quantdesk の本番（liq_morpho_base）と同じ貸し手なので、**答えが来たら最初に読む**。

## 結論
- 仕分けた借り手 118。判定はすべて「保留（受領書の答え待ち）」。まねる相手はまだ 0。
- 次の回：答えの種類（loop_pos・清算のイベント）で上位を選び、base の 3 件から受領書で「受け取り − 支払い − ガス」を確かめる。

| チェーン | 借り手 | 回数 | 7 日 | 24 時間 | 動いた日数 | 貸し手 | 見本の取引 | 判定 |
|---|---|---|---|---|---|---|---|---|
| gnosis | 0x75a58ba05a620f773a284d9d8b6fa9e0c3adc938 | 15409 | 15409 | 3018 | 2 | aave_v3,balancer_v2 | 0xf3a4a4af5238883a… | 保留（受領書の答え待ち・依頼済み） |
| gnosis | 0xa1a9cc16b3c215fd4c6bddfd536b9285c5f59784 | 15392 | 15392 | 3052 | 2 | aave_v3,balancer_v2 | 0xd55fd76948f17855… | 保留（受領書の答え待ち・今回依頼） |
| ethereum | 0x131cbfe00724f6754908a30f0e111f886fde9bd2 | 1349 | 910 | 0 | 8 | morpho | 0xff509077fb215378… | 保留（受領書の答え待ち・依頼済み） |
| base | 0x8d942cba818528c64adf03881586264f38124dce | 727 | 727 | 0 | 1 | morpho | 0x530d98062cdd248c… | 保留（受領書の答え待ち・依頼済み） |
| base | 0xaee4e291d690254da8d8dfde64d8ea957380cf17 | 626 | 626 | 0 | 1 | morpho | 0x1cb9c0a12465dc98… | 保留（受領書の答え待ち・依頼済み） |
| gnosis | 0xfdb94a9dfc524c9da6a686defc25dd0d26b915df | 585 | 585 | 126 | 2 | aave_v3,balancer_v2 | 0xfef090e4e40cfdaf… | 保留（受領書の答え待ち・今回依頼） |
| base | 0x2cb5f0b574fedfb8d50de67131ef37a1e145ffe5 | 577 | 577 | 0 | 1 | morpho | 0x56c2a0aa11827714… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xdecc46a4b09162f5369c5c80383aaa9159bcf192 | 1888 | 576 | 0 | 14 | aave_v3 | 0xffeb095b1e0694b1… | 保留（受領書の答え待ち・依頼済み） |
| sei | 0xff1c1531836af85a57cd6deeb56cb51fe20c0f08 | 568 | 568 | 0 | 2 | balancer_v2 | 0x8b050e94274c6176… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x9fc77f4251840037858a78fc29cd0a79d062d438 | 1257 | 523 | 23 | 15 | morpho | 0xfff38398a3ccf5da… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x062d0b26a0125090076095acc1a77c509006bc96 | 1072 | 502 | 13 | 15 | morpho,balancer_v2 | 0xff9c3041b49dca00… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x772cff0be38a6ed31aeae479cbcb26d54b8404cf | 896 | 450 | 27 | 15 | morpho | 0xffc1e51b9a9a5d91… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0xaf03ce79e4d9c6db19ba0fbb2e13ea314d5cf443 | 405 | 405 | 0 | 2 | morpho | 0xad163766b93d179a… | 保留（受領書の答え待ち・依頼済み） |
| arbitrum | 0xd6bd77e19f7ce1698efd2183243ba812ccdf2191 | 380 | 380 | 1 | 2 | morpho | 0x9129d0a0e93d35f1… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xe39031f2037c0545ec5f1ded9e3d477064500dff | 548 | 363 | 11 | 15 | morpho | 0xfff5ffbe19d0d420… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x8aefe012dff14140992239a1d8f8f02005c00849 | 343 | 343 | 21 | 7 | morpho | 0xfe3f55e5f6144736… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0xaf66a7ed4d0831aca24f810d1d8c1c1254eaec57 | 319 | 319 | 0 | 1 | morpho | 0x3e68bf7a91d49480… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x9b79e77353ed94aaad3fad1fc8b42e509f6e0437 | 401 | 292 | 1 | 15 | morpho | 0xff2e2be4e80bec98… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x9ca3983b3bd35609b78686bede00f70058f3af0b | 606 | 281 | 13 | 15 | aave_v3,balancer_v2,morpho | 0xfe8ec6558f4e5b75… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x0c8c5891a41078cef36970932d5c05dc1de7288b | 420 | 264 | 8 | 15 | morpho | 0xff3e4fbd58e17bcb… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0x04eb4982b810ae54a142dd397f47297746078b6c | 252 | 252 | 0 | 2 | morpho | 0xfc415cf0eb5e3d59… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xa74f86ce1ffd27eaf7d02805a73b4f5744d0579e | 385 | 233 | 7 | 13 | morpho | 0xfe9366bd2635bb48… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0x5c4dfd9086a7888d651b3ecab1f7754d165da89b | 226 | 226 | 0 | 2 | morpho | 0xd4e1542b4e621fa0… | 保留（受領書の答え待ち・依頼済み） |
| plasma | 0xd82743cc26cecbc08450b082bf0403ffdc9372d0 | 222 | 222 | 0 | 2 | aave_v3 | 0xa22ee926e0fe62fd… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x352423e2fa5d5c99343d371c9e3bc56c87723cc7 | 404 | 198 | 7 | 15 | aave_v3,balancer_v2,morpho | 0xfe4419992cad1fdf… | 保留（受領書の答え待ち・依頼済み） |
| sei | 0x0eef5e7ab23d32a0d285344e496d396a6d0000d6 | 164 | 164 | 0 | 2 | morpho | 0xa178cfb3de57a45f… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xd0c09895f03e1b70588334ff9b27aa7aa1dfaca9 | 287 | 154 | 1 | 15 | morpho,uniswap_v3 | 0xfe0dc7434667fc66… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0x49b23007f798a958d37acbfd96d70a6a7ce47400 | 147 | 147 | 0 | 2 | morpho | 0xd44ac6aad4a7046b… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x559cedf006cd7753bdc6fcc674611c458c92ce4a | 500 | 142 | 2 | 15 | morpho,balancer_v2 | 0xffa612a81d4a02ce… | 保留（受領書の答え待ち・依頼済み） |
| frax | 0x4278307e0492d8e93ae5824bf7bbee0bdd811a02 | 140 | 140 | 0 | 2 | balancer_v2 | 0xe3b6df59d948f6ee… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x0c6f0d008b5ee6cdfbb8bf1cfb0148052e96ac14 | 278 | 131 | 2 | 15 | aave_v3 | 0xff85ad63357a3a6e… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x31b383d7acb2cb0531c59f85af83a921e07ab8b8 | 170 | 125 | 0 | 12 | morpho | 0xfe7a8623aa4143a7… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0x46c4b905331c15fde9c8f867dcea51aeed540e18 | 119 | 119 | 0 | 2 | morpho | 0x65aaf86f1a475899… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xff49e881c15fc32ee940dd45b901aa91c541de41 | 299 | 119 | 6 | 15 | morpho | 0xff646ed2115444e7… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0x06d4ec22d2339f5d036e2318f3acde3aa4a5da41 | 118 | 118 | 0 | 2 | morpho | 0xca5a38b05454593a… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0xffcb0ff93c4cbad87b53f5116628cf6db11d9333 | 113 | 113 | 0 | 2 | morpho | 0xd39ec13f4f6adcdf… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x3ae8109188fcd6b628ab72f9df27b1288999a1b6 | 305 | 113 | 11 | 15 | morpho | 0xfefb6900d3e25838… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xa26a5589936cbb28b95baff408a1222ff76493c0 | 533 | 112 | 0 | 7 | morpho | 0xfff23fdb58763270… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x8225d3833d88bd1420e7d25e69a00f1a27ab9143 | 199 | 111 | 0 | 13 | aave_v3 | 0xfa5ad7ae5d8412a1… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xfd9ac3f3eb149d4f6b434fa90e335182736427e8 | 1648 | 100 | 0 | 2 | balancer_v2 | 0xead1f1532d79db02… | 保留（受領書の答え待ち・依頼済み） |
| gnosis | 0x3cb371af1386d120a3759aaa3f3f145c7e2ca3f3 | 100 | 100 | 32 | 2 | aave_v3,balancer_v2 | 0xbb63b312d47acaf7… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0x95c7aae3639af513ddd25a14a95432126c10adcc | 99 | 99 | 0 | 2 | morpho | 0xabde321069a18a7e… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xacdaa87388b6fc9cd8c6092dbbec9573bd6bed9c | 110 | 99 | 0 | 8 | morpho | 0xfec74fda4d9039c6… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0x538cfa3acb93ef1f241a05e85de24967dc2cabdc | 93 | 93 | 0 | 2 | morpho | 0x96a8afdd4787d692… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x0ea041260095b20feda41ef4fdbef7d801f4c438 | 180 | 93 | 3 | 15 | morpho | 0xf3bb1798262953a5… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x4a6c312ec70e8747a587ee860a0353cd42be0ae0 | 184 | 93 | 0 | 14 | morpho | 0xfe980753520e6272… | 保留（受領書の答え待ち・依頼済み） |
| arbitrum | 0x0f1fa53401c2731e33006f86903bf2066560595c | 85 | 85 | 0 | 2 | morpho | 0xf5c8c42c2f0702be… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0x328b4cf9c8808638562d910d062860f15513c8e1 | 84 | 84 | 0 | 2 | morpho | 0xd88738ab8e6e249f… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x2f64ff8c5f2d2deeaf84b0a61208eadb07c2de72 | 303 | 81 | 3 | 15 | balancer_v2 | 0xffd6316d44cde80d… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x466ab3c415d9df78c033de4c638e9ac439b4a6bc | 142 | 77 | 24 | 14 | morpho | 0xfebbd9f315c16183… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x06cff7088619c7178f5e14f0b119458d08d2f5ef | 210 | 76 | 2 | 15 | morpho | 0xfeed946755401844… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xce0559414fcc8ec41fbfa57ceb753afd2977a8f1 | 396 | 75 | 10 | 15 | balancer_v2 | 0xff233b7995cc11ab… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x61d2558faa6b81814deeadb0d390612be291b827 | 153 | 72 | 5 | 14 | morpho | 0xff61302cb34ca16e… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x38f27c4603b58ec3a73f8bb504d48326b4d63edf | 105 | 66 | 0 | 13 | morpho | 0xfb1d86f8036021fe… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x58f00e519ae998f76032e71ed1c66ac1b0b1ff0f | 64 | 64 | 11 | 2 | morpho | 0x73e0a24d779446e2… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x9feee387eaaf1b32300ef0a2ecfaa15864f53ce7 | 368 | 63 | 2 | 14 | morpho | 0xfea6ff490c8a7aac… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xb47ed46cd19905df324967f7c9f29eada97c5a33 | 181 | 63 | 3 | 15 | morpho | 0xff9affaa93460d71… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xa7b854ca99d21515e5b714966d7f8743cb90c59c | 61 | 61 | 6 | 5 | morpho | 0xf5be671d129904bc… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0x1b8e40995e5da2714b0d0241178faadc74cfa40a | 60 | 60 | 0 | 2 | morpho | 0x2ba64f13dbd23b9b… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0xe897b379686aee4e6bee4576e6f5507491f275c0 | 58 | 58 | 0 | 2 | morpho | 0xcb75ddc8d2d41423… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0xee8765d68c76ba51e5ed0826dbfc8dccbb50d46b | 58 | 58 | 0 | 2 | morpho | 0xf0dad2da68deb86e… | 保留（受領書の答え待ち・依頼済み） |
| megaeth | 0x0687498b441b854f08c21a2285cffabf335ed055 | 58 | 58 | 0 | 2 | aave_v3,morpho | 0xf3568a080c12aa0b… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xd7852e139a7097e119623de0751ae53a61efb442 | 125 | 57 | 5 | 15 | aave_v3 | 0xff81584f14ab26cd… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x3dcfb419e4f65c8e8171a2eabd95b492245d21bc | 98 | 56 | 0 | 12 | morpho | 0xfb5070c08ab32518… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xf91c53e6134f45f8b21ce442b1f1cedccefc62c4 | 56 | 56 | 18 | 3 | morpho | 0xb654f33cf4465404… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x59acb5030631643421a02dea7c8e31e092afcd60 | 55 | 55 | 0 | 1 | balancer_v2 | 0xf751e0ec6a0aeb22… | 保留（受領書の答え待ち・依頼済み） |
| base | 0x31ed808ad227b64f6013d8a73e6d1e67601fa48f | 54 | 54 | 0 | 1 | morpho | 0x2246fe4d85479cf2… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0x55bd8d9fbd1b8ef2ef4f19c4ac1c69a7df58da55 | 51 | 51 | 0 | 2 | morpho | 0xa5c0605edbca2d6b… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x0e17f15552523746f4412e7c9dd7d99de28489d9 | 51 | 51 | 0 | 4 | morpho | 0xfcc4e89da9b82ab4… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x2631618408497d27d455aba9c99a6f61ef305559 | 51 | 51 | 0 | 2 | morpho | 0xabb05b6df4a6b985… | 保留（受領書の答え待ち・依頼済み） |
| polygon | 0xdb533ec120951c98b5a9640b975bc187cf9f527b | 51 | 51 | 0 | 1 | aave_v3 | 0xd142e356d11a4069… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x33636d49fbefbe798e15e7f356e8dbef543cc708 | 113 | 47 | 0 | 13 | morpho | 0xff1d88dd951ed593… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xd51a9f9da3c5345b4ed630b1b117e9f95ce60282 | 122 | 47 | 1 | 15 | balancer_v2 | 0xfe6877c07d65aea4… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0xec5bcf2077ccb42074f5bf667acb211c9ccc60c0 | 46 | 46 | 0 | 2 | morpho | 0x59150f534495c301… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x204ef2d2fa9efcd840ff11b3ec03afd12f9fbda4 | 95 | 46 | 6 | 15 | morpho | 0xfe25f5420098cd77… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0x98c01a290e9b7e7a55b432694a413bfe17965624 | 45 | 45 | 0 | 2 | morpho | 0x8f1a57d139af7f2e… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xdf948d4a9100582498f847a25f586ad4a4c05816 | 58 | 44 | 0 | 9 | morpho | 0xff7b51778fabf096… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xfb31b167ec0be7aced63a2e77840687073b58a0f | 44 | 44 | 5 | 3 | morpho | 0x76c04bb53b023217… | 保留（受領書の答え待ち・今回依頼） |
| ethereum | 0xc5e56340595360d8fe105c52c6a2bc192e6a39d8 | 58 | 43 | 2 | 12 | balancer_v2 | 0xff76f0eb60b7ad68… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x64447751ecbdaf1349ed1297efce4752dc9e027d | 40 | 40 | 0 | 5 | morpho | 0xf26bddbb5f8f79e4… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0xed76c526893aa5dbc25b38e62ac44403c73e16c7 | 38 | 38 | 0 | 2 | uniswap_v3 | 0xe661746fe5632d1f… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x4e020180f3cff3f0ea91ab19790523180a604fa9 | 38 | 38 | 3 | 2 | morpho | 0x6e756ccf8d4b78d7… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xb8858aa23452c92353d2d6215f040f5167f4b3da | 38 | 38 | 0 | 6 | morpho | 0xf9c7b8bf38238a38… | 保留（受領書の答え待ち・依頼済み） |
| gnosis | 0x371c67028a840f1a4e76e1736c01ba0cfbb732a6 | 38 | 38 | 7 | 2 | balancer_v2 | 0xf3654e1d1377bd27… | 保留（受領書の答え待ち・依頼済み） |
| scroll | 0x6c03890d88c9f35e08db454a0131bfb0073ec250 | 38 | 38 | 2 | 3 | uniswap_v3 | 0xfffec0da095c051e… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xe7f924ec83a2eec77a6d156789dd51d5118fc369 | 134 | 35 | 0 | 14 | morpho | 0xfd73a2e639bbc93d… | 保留（受領書の答え待ち・依頼済み） |
| base | 0x44ca35cef9f77d908c01110aadb6c9521b01eeab | 34 | 34 | 0 | 1 | morpho | 0x82b7e0ddb94e3164… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xa62ffeb083b390b9e1ee1e8203f2a00556c48728 | 101 | 34 | 0 | 14 | morpho | 0xfd5cd1b45fbb0e85… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x585d2c24ba074e7817046bb14897c56cae6028d9 | 72 | 33 | 1 | 14 | balancer_v2,morpho | 0xff2a133be4274c82… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x65bc393d16381b292221a664a783812a89f11de6 | 46 | 33 | 0 | 9 | morpho | 0xfcb2f0313b9f1c9b… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xbeef02961503351625926ea9a11ae13b29f5c555 | 82 | 33 | 1 | 14 | morpho | 0xfe1437f89f2a09dd… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x5875eecd445a53a14edd73cc961ef2b69c634185 | 60 | 32 | 1 | 14 | morpho | 0xfcb3779a054db9f5… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x12abe397bbc17c9e36003c53c023c3fda45d6631 | 51 | 31 | 0 | 11 | morpho | 0xfee63c4ac1375e5d… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x4babacf0cac16610059c53206d1ffd0049f3f412 | 50 | 31 | 1 | 14 | morpho | 0xfffa33acf54bf93b… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xfd1db6f59fd1fbe0635f3df11c127b3ddc744092 | 62 | 31 | 0 | 12 | morpho | 0xff895b40a697da14… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0xbfef9096ad1474603161b3557c17a2e1464d2476 | 30 | 30 | 0 | 2 | morpho | 0xf91045695e0b33a8… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0xd79bdd278f581ec3adef0804d96027e26f6735bf | 30 | 30 | 0 | 2 | morpho | 0xac7ece5471a784ce… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x83a1a627e4202ddec4e3625f8f212c97fd931e6f | 56 | 30 | 2 | 11 | morpho | 0xfe499201788cde84… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x8732653ca5a21f4ebf2621f0bd22f5b0e1035549 | 146 | 30 | 0 | 14 | balancer_v2 | 0xfca6d6a62e58e91f… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xdc2d4c5e4db5fdfcc8b341b03bca2b2fdf6ec370 | 180 | 30 | 0 | 14 | balancer_v2,morpho | 0xff5bb787f0a53b51… | 保留（受領書の答え待ち・依頼済み） |
| gnosis | 0xccf34eae7ddb6ddcf1199c19b7ffbe14fc449be9 | 30 | 30 | 2 | 4 | balancer_v2,uniswap_v3,aave_v3 | 0xf6b20878958df534… | 保留（受領書の答え待ち・依頼済み） |
| arbitrum | 0xc3841d482c85910082295c51d425b674ff2ffc7a | 28 | 28 | 0 | 2 | morpho | 0x92e785f1cc2c9dcf… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x07fa4cca2a020fa9477ef7db5848bd976b64eebc | 37 | 28 | 2 | 11 | morpho | 0xff41045e4122aaf5… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xebaafafd7f0ba7fef04de76bd94c54ff9bce319d | 44 | 28 | 2 | 15 | morpho | 0xf694ba09139c1cba… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0x6638e5bd953a69d34e1d9dfe251b9120ed89910e | 27 | 27 | 0 | 2 | morpho | 0xcde61e12758ad1b1… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x4ce3d70505c805740db10da447e4337ae3f8979b | 27 | 27 | 0 | 5 | morpho | 0xef5781f2f55706a0… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0x0537a310a9dcceb908a7dfb43cea2242ef009d6f | 26 | 26 | 0 | 2 | morpho | 0xfa64625917a99c1b… | 保留（受領書の答え待ち・依頼済み） |
| bsc | 0x915747928bf1a3625e3c57a3c049e2e77dddf667 | 26 | 26 | 0 | 1 | morpho | 0xbdb6ec168dec0450… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x12b8a680fb34fdbc6598634f66a25d4485ed1480 | 26 | 26 | 6 | 3 | morpho | 0xd7741e2407676955… | 保留（受領書の答え待ち・依頼済み） |
| frax | 0xef396bdcc8b808703aea1719d32f2005c0d16a04 | 26 | 26 | 0 | 2 | balancer_v2 | 0xf7fb6d2e71d0da9f… | 保留（受領書の答え待ち・依頼済み） |
| sei | 0xd0f16d5c7063ed316107fdfdc5cc88e370e9e6ed | 26 | 26 | 0 | 2 | morpho | 0xf053f585d74149c8… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x16e2f45dfb32083b76aec923af32183339e1887a | 47 | 25 | 0 | 13 | morpho,balancer_v2 | 0xf301c3dca3e487a2… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x9f739139928b790dbf86c7fd5f33c83e27ed7de0 | 104 | 25 | 1 | 15 | morpho | 0xff793d4592b04644… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0xf16660da9031b44f104322b97f39457d4e67d640 | 25 | 25 | 2 | 2 | morpho | 0xc54d26799505d06c… | 保留（受領書の答え待ち・依頼済み） |
| hyperevm | 0xe7240d1da1581a49d20e0b340d27cf1bb43eb9fe | 25 | 25 | 1 | 5 | morpho | 0xf33508e2df71ec85… | 保留（受領書の答え待ち・依頼済み） |
| sonic | 0xeac0722f31c6cb501cc1ea1cc794dfa0116fdabe | 25 | 25 | 20 | 2 | balancer_v2 | 0xd036407e6fada3c1… | 保留（受領書の答え待ち・今回依頼） |
| bsc | 0xe227f0038994858187dc7bd5f299ad23dc9cfddb | 24 | 24 | 0 | 2 | morpho | 0xa5bdbd820e585528… | 保留（受領書の答え待ち・依頼済み） |
| ethereum | 0x39abc23b3fa3de69a2af734e79d6f3f40bba3dca | 24 | 24 | 4 | 3 | morpho | 0xfa517d2e5c51236f… | 保留（受領書の答え待ち・今回依頼） |

## 追記 14:40（実際は 14:12 偵察役・scout-pc）：見本の取引の受領書が届いた 23 件を仕分け
出典：wiki status/rpc_answers の全部の答え（index.json 13:46 版。サーバーが中継の research レーンで取った受領書の要約）から、上の表の見本の取引（先頭 18 文字）を探した。読むだけ・RPC は呼んでいない。種類は tools/scout_batch_classify.py の classify_tx（loop_pos＝同じトークンが出て戻る輪で差し引きプラス、flat＝送り主と呼び出し先に ERC20 の出入り無し）。値段は付けていない（WETH・WXDAI の枚数とガスの native を並べる）。
届いた 23 件（ethereum 19・gnosis 2・megaeth 1・sonic 1）：loop_pos 12・flat 9・swap 1・pay 1。**base の 5 件・arbitrum の 3 件・polygon の 1 件はまだ届いていない**（scout-20261219-1400-rq-base-01 などの答え待ち）。

| チェーン | 借り手（回数・24 時間） | 見本の取引（ブロック） | 種類 | 差し引き | ガス（native） | 判定 |
|---|---|---|---|---|---|---|
| gnosis | 0xa1a9cc16（15,392・3,052） | 0xd55fd76948f1…（49,863,011） | loop_pos | WXDAI +0.002486 | 0.000310 | まねない（1 回 0.0022 ドル × 1 日 約 3,000 回＝約 6.6 ドル／日。速さ勝負の薄い裁定。gnosis に資金なし） |
| gnosis | 0xfdb94a9d（585・126） | 0xfef090e4e40c…（49,862,837） | loop_pos | WXDAI +0.002486 | 0.000680 | まねない（同じ額＝同じ機会を取り合う相手。1 回 0.0018 ドル） |
| ethereum | 0xa74f86ce（385・7） | 0xfe9366bd2635…（26,630,852） | loop_pos | WETH +0.000151 | 0.000110 | まねない（差し引き 0.00004 ETH。Ethereum の速さ勝負・max_gas_gwei 0） |
| ethereum | 0xd0c09895（287・1） | 0xfe0dc7434667…（26,568,904） | loop_pos | WETH +0.000598 | 0.000058 | まねない（1 回 0.00054 ETH＝約 0.8 ドル。同上） |
| ethereum | 0x61d2558f（153・5） | 0xff61302cb34c…（26,641,262） | loop_pos | WETH +0.000105 | 0.000068 | まねない（同上） |
| ethereum | 0x4babacf0（50・1） | 0xfffa33acf54b…（26,620,103） | loop_pos | WETH +0.0000212 | 0.0000196 | まねない（同上） |
| ethereum | 0xfb31b167（44・5） | 0x76c04bb53b02…（26,661,717） | loop_pos | WETH +0.000675 | 0.000050 | まねない（同上） |
| ethereum | 0x4ce3d705（27・0） | 0xef5781f2f557…（26,643,607） | loop_pos | WETH +0.002041 | 0.000769 | まねない（同上） |
| ethereum | 0x39abc23b（24・4） | 0xfa517d2e5c51…（26,659,939） | loop_pos | WETH +0.000192 | 0.000171 | まねない（同上） |
| ethereum | 0x8225d383（199・0） | 0xfa5ad7ae5d84…（26,645,105） | loop_pos | 0x4d5f47fa +0.512（18 桁）・0x6df1c1e3 +693.07（6 桁） | 0.000417 | 保留（関数 0x6a761202＝Safe の execTransaction。自分の持ち高の組み替えの見込み。未確認） |
| megaeth | 0x0687498b（58・0） | 0xf3568a080c12…（34,757,163） | loop_pos | 0xfafddbb3 +0.002978（18 桁） | 0.0000008 | 小さい（megaeth に資金なし） |
| sonic | 0xeac0722f（25・20） | 0xd036407e6fad…（84,312,262） | loop_pos | 0xd3dce716 +2,298（最小単位） | 0.0226 | まねない（受け取りよりガスのほうが大きい見込み。値段は未確認） |
| ethereum | 0x131cbfe0（1,349・0） | 0xff509077fb21…（26,628,726） | swap | WETH −0.6196・USDT +897.02 | 0.000054 | 保留（片側の売買に見える。フラッシュローンで持ち高を畳む形の見込み。未確認） |
| ethereum | 0x352423e2（404・7） | 0xfe4419992cad…（26,628,489） | pay | 0x5086bf35 −145（18 桁） | 0.000143 | まねない（払っただけ＝自分の持ち高の操作） |
| ethereum | 0xfd9ac3f3・0x9ca3983b・0x9b79e773・0x0c6f0d00・0xa7b854ca・0xc5e56340・0x59acb503・0x65bc393d・0xebaafafd（9 件） | 各 1 件 | flat | 送り主・呼び出し先に ERC20 の出入り無し | 0.00009〜0.0032 | 保留（利益が別のアドレスか native で出る形。この要約では見えない＝未確認） |

結論：届いた 23 件にまねる相手は 0。輪でプラスの 12 件は、どれも 1 回の差し引きがガスと同じ桁（Ethereum で 0.00002〜0.002 ETH、gnosis で 0.002 ドル）の速さ勝負の裁定で、資金のあるチェーン（Base・Arbitrum・Polygon）のものは無い。Base の Morpho の 3 件（0x8d942cba・0xaee4e291・0x2cb5f0b5）は受領書の答え待ちのまま。
Base の借り手 14 件の FlashLoan ログの依頼（scout-20261219-1340-base-morpho-flash-borrowers）は logs_range_too_large（中継の Base の RPC は 1 回 100 ブロックまで）で 0 件（notes/problems.md の P92）。同じ依頼の eth_getCode は読めた：0xe48dab3f（10,602 バイト）と 0x1bb62fce（10,669 バイト）は先頭が同じ＝同じ作りの契約、0xc9a56bab は 2,493 バイト。

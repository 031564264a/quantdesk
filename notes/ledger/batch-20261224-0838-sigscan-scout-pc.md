# 報酬・買い取り・燃やす印 62 個（ノートに未使用）で 14 チェーンの約 1 日を読む（2026-12-24 08:38 JST、scout-pc）

道具 tools/scout_batch_sigscan.py（番地なし・公開ノード）。読めなかった区間：arbitrum 8、unichain 16、celo 10、base 1（この分は 0 件と数えない）。当たり 648 本・36 組。受領書で見たもの：

| チェーン・契約 | 何をするか | 呼んだ人に残るもの | 判定 |
|---|---|---|---|
| pls 0x8f452520969b3bb508286e8f07346fa0b240de0e（0x34e6436c） | RHINO を買って燃やす | +1,267 PLS（ガス 868 PLS を引いた後。残高の差）。8,000 ブロックに 2 回 | まねない（端数） |
| ethereum 0x4e4e53937985a5ce7d0935cf914106ca3b304726（0xc179306c） | INFERNO で別のトークンを買って燃やす | 200 万 INF（0.5%）、ガス 0.0000095 ETH。値段は未確認 | まねない見込み（TitanX の仲間は前に閉じた） |
| polygon 0xe7bd5c27d3186bf0ed885a7f04fbcee52ebf911e（0x79b583e8） | 2 つのプールの間の裁定 | 0.021 USDC、ガス 0.164 POL | まねない（端数） |
| base 0xd8413bf7e7782b536abdeebbcb9e7c4fc481e2e7（0x4716a66d） | v4 と v3 の間の循環の裁定 | 約 22 時間に 6 回・4 者。5 件の印の値は 0.000016〜0.000031 WETH と 0.28・1.51 USDC | まねない（小さい） |
| arbitrum 0x759e817f0c40b11c775d1071d466b5ff5c6ce28e・0x051afd0b39acf4cc52c76a479ad802d0b82a8249（0x91a60782） | 永久プール（1L-ETH/USD）の更新の報酬 | 1.08・0.52 USDC.e、ガス 0.000575・0.000151 ETH。呼ぶのは 0x61890986 の 1 者 | まねない（ガスのほうが大きい） |
| bsc 0xe86d4bb9ea598de12f8c617e35fe2bbe46b8a863・0x1455952d525eeac353024f15a346505bdc0753c6 | 買って燃やす | ほぼ 0・0 | まねない |

調査専用の単位（research）132 本（結果に取引なし 79）：新しい取引 85 件を受領書で読んだ。増えただけは 14 件で、値の分かるものはどれも 1 セント未満（optimism 0x9000e3e3… の harvest は 0.004 VELO、linea 0x2ac721a6… の 4 件は 0.000009〜0.000013 WETH 相当で 1〜3 セント）。まねる相手 0。
流し見の上位（flr 0x2d43e3fa の 26 ドル・base 0x54030627 の 3 口座）は片道の交換で、利益ではなかった。

## 定価で替える印 38 個（PSM・GSM・Transmuter・発行と償還）を 16 チェーンの約 1 日で読む（08:37 JST）
当たり 約 11,700 本（bsc 3,945・ethereum 5,334・base 508・optimism 553・polygon 459・arbitrum 328・celo 304・avalanche 218 ほか）。読めなかった区間は polygon の 1 つ。ノートに無かった契約のうち 24 件の受領書を 1 件ずつ見た：
- ethereum 0x12d0351f68035a41d13fc8324562e2d51b7a3b93（BuyGem）・0x882285e62656b9623af136ce3078c6bdcc33f5e3（SellAsset。担保は 0x7bc34850… で GHO を出す）：使っているのは両替の道の途中（0x5133bd0a… は 9,998.78 USDT → 9,988.78 GHO）。裁定の輪ではない。
- base 0xd1ca4dac・0x3907f660、bsc 0x7da290fd（gAGX）、bsc 0xf92d9b71（Tarot）：利用者の引き出し・報酬の受け取り。
- base 0x251cc158・0x617885d3・0xfc50428c・0x60cd5aec、ethereum 0x8d6ce71a・0x673c3359・0x6ac6a1bf、bsc 0x481aea68：在庫を持つ売買か両替の道。
- celo の Swap 74 組：地域の通貨の池（Mnarani community Pool ほか）。DEX で売れる通貨ではないので見ない。
まねる相手 0。PSM の裁定で手元に残る輪は、この 24 件には無かった（全件の受領書は読んでいない）。

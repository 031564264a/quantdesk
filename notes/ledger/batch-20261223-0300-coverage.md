# 今回の 3 枠と、見ていない清算の市場（12-23 03:00、earner-pc）
- まねできる形の相手：表に無し。
- 盲点の契約 optimism 0xf1c95dda945c7855f501bb1e9f2658e575bff1ef（harvest、7 日 24 件・1 者）：0xf56fd2d6be3692b54cf0ce3f52f76bf0d7ff8aa986a293596093ab0e686d8381 で、呼んだ人 0x8312110f に残ったのは 1,165,298,020 wei の WETH（ほぼ 0）、ガスは 1.0×10¹¹ wei。**まねない（赤字）。**
- 盲点の契約 base 0x225886c9beb5eee254f79d58bbd80cf9f200d4d0（清算、1 者）：0xe4d17e9b…の送り主に残ったのは 0.000014 WETH、ガスは 0.000012 ETH。**まねない（端数）。**
- 見ていない軸：自前のブロックの割合（notes/coverage_axes.md に記入）。

見ている単位の無い清算の市場も、証拠の取引を 1〜3 件ずつ読んだ。どれも端数：
| 市場 | 取引 | 残った額 |
|---|---|---|
| optimism Exactly 0x6926b434 | 0xadb66c82728011c2e8edb534631f58a31d31976c65dd420c11ff876d3ce28b0d | 0.011 USDC |
| ethereum cDAI 0x5d3a536e | 0x335f4e3ff1ec7f43318cdc79ddd5f88b55160c089318e98c61afc6833f084649 | 0.000146 WETH、ガス 0.000146 ETH |
| linea Euler 0xa7ada0d4 | 0x396b44fb0c70188d8ed24ddb17548713d8c2b6c54cf587899fc586344e778255 | 0.034 USDC と 0.245（0xaca92e43、名前は未確認）、ガス 0.00024 ETH |

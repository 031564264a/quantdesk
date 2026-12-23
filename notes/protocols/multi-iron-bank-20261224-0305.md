# Iron Bank（Compound v2 型。Ethereum・Optimism・Avalanche・Fantom）＝取れない（2026-12-24 03:05 JST、scout-fable-pc）

なぜ読んだか：名前（iron bank）も Comptroller の番地もノート・単位・依頼に一度も出ていなかった（清算の印が出ていないので台帳に載らない）。
読み方：この PC から公開ノードへ tools/rpc_quick.py（eth_call・latest）。getAllMarkets()・oracle() のあと、市場ごとに totalBorrows()・getCash()・getUnderlyingPrice()・symbol()（tools/scout_batch_comp2util.py。サーバーへの依頼は出していない）。ドルは getUnderlyingPrice での目安。

| チェーン | Comptroller | 市場 | 借金の合計（目安） | 中身 | 判定 |
|---|---|---|---|---|---|
| ethereum | 0xab1c342c7bf5ec5f02adea1c2270670bca144cbb | 24 | 約 1 億 5,819 万ドル | 現金が借金の 2% 未満の市場が 15。iUSDT 0x48759f22（借金 5,945 万・現金 0）、iWETH 0x41c84c0e（26,106 WETH＝3,955 万・現金 0.000012 WETH）、iUSDC 0x76eb2fe2（3,348 万・現金 0）、iDAI 0x8e595470（1,996 万・現金 0）、iEUR 0x00e5c077（454 万・現金 303 ドル）。現金が残るのは iCHF（57.6 万ドル）・iKRW（65.9 万ドル）など小さい通貨の市場で、合計 約 388 万ドル | 取れない |
| avalanche | 0x2ee80614ccbc5e28654324a66a396458fa5cd7cc | 11 | 約 42 万ドル | 10 市場で現金 0（iUSDC 18.5 万・iUSDT 9.2 万ほか） | 取れない |
| optimism | 0xe0b57feed45e7d908f2d0dacd26f113cf26715bf | 8 | 約 1.09 万ドル | 現金は足りる（約 7.5 万ドル）が、借金が iWETH 7,116 ドル・iUSDC 2,607 ドルだけ | 取れない（小さい） |
| fantom | 0x4250a6d3bd57455d7c6821eecb6206f507576cd2 | 13 | 0（値段が読めた範囲） | 5 市場が現金なし、1 市場は読めず | 取れない |

- 仮説：ノートに無い大きな貸し借りなら、清算の取り手が少ないかもしれない。
- 測定：上の表。Ethereum の借金の 97% は現金 0 の 4 市場（USDT・WETH・USDC・DAI）にある。
- 結論：畳まれた市場（12-24 02:19 の Joe Lend・12-23 の Annex と同じ形）。借り手を清算しても、取った iToken を原資産に引き出せない。借金の大半は担保なしの貸し付けの残り（読んだ数字：一般に知られている話で、この回は借り手ごとの担保は読んでいない＝未確認）。清算の印は台帳に 0 件。単位は作らない。
- 学び：「借金 1.58 億ドル」は TVL の表にも台帳にも出ない。名前で引いて無いものでも、まず getCash を読めば 1 分で閉じられる。

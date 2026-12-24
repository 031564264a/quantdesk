# 市場の表（markets.json、12-24 11:43 版）の上の 2 行を受領書で確かめた（12-24 12:00、earner-pc）：どちらもまねない

| チェーン | 契約 | 表の数字 | 実際 | 判定 |
|---|---|---|---|---|
| ethereum | Strike（Compound v2 型）0xe2e17b2cbbf48211fa7eb8a875360e5e39ba2602・sWSTETH 0x1ebfd36223079dc79fefc62260db9e25f3f5e2c7 | 1 件 +11,651 ドル | 残ったのは **0.02159 WETH（約 33 ドル）** | 取れない |
| arbitrum | Volatility Arbitrum Market（Aave v3 型）0x3ff516b89ea72585af520b64285eca5e4a0a8986 | 遅くても取れた +51.19 ドル | 残ったのは **66.75 USDC**、その後の現金は 0 | 取れない |

- Strike（0x42beaba94b56b3f4efcf2030696eeedfa1a586b66a6349ba56b1fdeb2ce5d2d6、送り主 0x08c12b20bcf67e004cb846a8d03c3b497e2cf2ba）：wstETH 担保・wstETH 借りの 0x72df8a5a を清算。市場に現金が無いので、引き出せるのは自分が返した分だけ。余った sWSTETH は別の借り手 0xaa8f2f70 の返済にしか使えず、受け取った 1,223.87 STRK を 0.02159 WETH で売った。0x72df8a5a は 45,000 ブロック前から割れていたが、担保はこの取引でほぼ使い切られた（残り 7,376 sWSTETH の最小単位）。STRK の組の WETH は 1.68 しかない。前のノート（protocols/multi-comp2-unseen-comptrollers-20261224-0310 の「触らない」）のまま。
- Volatility（0xb7ab8b57dc0e3da9341f1952cbdb18f65ab4edc534385ea7c0c99b8521e6ac31）：借り手 0x820bf935 は 120 万ブロック前（約 3.5 日）から健全度 0.98。放置の理由は現金：USDC の取り分（2.5%）は引き出せず、相手は取り分を担保に残りの USDT 39.21・WBTC 0.00058505 を借りて持ち出した。12:00 の時点で 6 つの資産の現金は 0 か塵。次に取れるのは、だれかが返すか預けた直後だけ。
- 表の見方の注意：net_usd は「返した額と受け取った持ち分の値段の差」なので、**現金の無い市場では取れない額が並ぶ**。上の行を見たら、まず担保の現金（balanceOf(aToken・cToken)）を読む。

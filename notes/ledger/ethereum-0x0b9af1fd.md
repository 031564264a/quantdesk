# ethereum 0x0b9af1fd73（CapyFi の Comptroller。Compound v2 型、ca* の市場 13 個）
- 何をしているか：南米の通貨つきの貸し借り。借金は 約 115 万ドル（2026-12-24 02:38 JST、tools/rpc_quick.py で全市場の totalBorrows・getCash・値段を読んだ）：caUSDT 0x0f864a3e50d1070adde5100fd848446c0567362b 約 60.3 万、caWARS 0xf80eeec09f417fa7fcc4a848ef03af9df2658d7b 約 30.3 万、caUSDC 0xc3ad34de18b59a24bd0877e454fb924181f09c8f 約 12.9 万、caWBTC 約 5.7 万、caETH 約 5.1 万。現金はどの市場も借金の 6 割以上ある（畳まれていない）。
- 清算：台帳では 約 42 日に 3 件（市場 0xf61159b4a0ee5b1615c9afb3da38111043344c32）、取り手は 2 者とも契約 0x00acd5005200e7009beb000000e35e1e002b5565（何でも清算する業者の bot）。受領書 0xd5ac2a3a737225ce07b44579709273ed69959642ba3f7445fa30a34d9f7e1d07：返済 14.69 枚、契約の WETH は −0.000084・ほどいた分 +0.00011、ガス 0.0000259 ETH＝残りはほぼ 0。ほかの 2 件は公開ノードで受領書が見つからず未確認。
- 個人でなく業者の bot。速さ勝負かは未確認（件数が少ない）。元手なし。
- 判定：まねない（Ethereum で件数が月 2 件・読めた 1 件は残り 0。担保の半分は WARS・WBRL・LAC で売り場が未確認）。Comptroller の番地はこのノートが初出（市場 0xf61159b4 は 12-23 16:00 の表で「まねない」）。
- **12-25 05:50 の直し（earner-pc）**：12-24 に caWARS で 4 件増え、1 件は +0.01107 WETH（約 16.8 ドル）。判定を「まねる（paper）」に変え、fb_liq_capyfi_eth を作った。WARS の売り場は Uniswap v4 の 1 つ（0x5143d43e…）。LAC は売れない。earners/2026-12-25-ethereum-capyfi-wars-liquidation

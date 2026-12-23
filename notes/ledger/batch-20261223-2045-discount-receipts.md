# 割り引きの預かり証で清算の返済を安くする形は、RMM（Gnosis）のほかにあるか（2026-12-23 20:45 JST、earner-pc）

- **仮説**：Gnosis の RMM で稼げた形（現金の尽きたプールの預かり証を安く買い、清算の返済で戻った現金を同じ取引で額面で引き出す。earners/2026-12-23-gnosis-rmm-discount-liquidation）は、現金の尽きたほかの貸し借りにもある。
- **測定**：台帳と市場の表にある Aave 型のプールを読み、(1) 現金が預かり証の 1% より少ない通貨を並べ、(2) その預かり証に売り場があるかを DEX の工場に聞いた。
  Multicall だけで読めた。fraxtal・hyperliquid・taiko は公開ノードが無く、hdx は読めなかった＝**未確認**。
  売り場を聞いたのは 7 チェーン（ethereum・avalanche・bsc・fantom・arbitrum・optimism・gnosis）の主な v2 型・v3 型・Curve だけ。板（YAM のような売り場）やほかの DEX、ほかのチェーンは見ていない。

| 現金の尽きた大きい所 | 借金（枚数） | 預かり証の売り場 | 結論 |
|---|---|---|---|
| gnosis 0xfb9b4965 USDC・WXDAI（RMM） | 893 万・599 万 | YAM の板 0.152（v2 のプールは 16 枚だけ） | fb_liq_rmm_gnosis が見ている |
| ethereum Aave v2 の AMPL | 397 万 | Uniswap v2 に 0.01 枚だけ | 買えない。現金 5,428 AMPL は残っている |
| ethereum Aave v2 の sUSD | 4.9 万 | Curve 0xeb16ae00 に aSUSD 46,526 | sUSD そのものの発行量が 0（廃止済み）＝引き出す中身が無い |
| avalanche 0xb2e7216f の 12 通貨（WAVAX 75 万枚など） | 大きい | 見つからない | 買えない |
| bsc 0xe29a55a6・fantom 0x9fad24f5 | 桁が大きい | 端数だけ | 買えない |
| optimism Aave v3 の sUSD | 4.3 万 | v3 に 19 枚、相手側 0 | 売り場が空 |

- **結論**：読めた範囲では、この形が使えるのは RMM だけ。ほかに単位は作らない。
- 学び：預かり証の割り引きは「現金が尽きた」だけでは足りず、**預かり証を売る人が集まる場所**が要る。次に見るなら、Compound v2 型の cToken と、金庫（ERC4626）の持ち分。

## 20:55 追記：Compound v2 型の cToken も見た
- 台帳と市場の表の Compound v2 型から、Comptroller ごとに全市場を読んだ：18 チェーン・594 市場。現金が額面の 1% 未満は 156（bsc 98・cro 27・base 12 など）。
  1 チェーン 260 市場まで。読めなかった市場は数に入っていない。売り場を聞いたのは上と同じ 7 チェーンの主な DEX だけ（cro・base の売り場は下の 20:52 で見た）。
- 現金の尽きた市場の預かり証：売り場があったのは bsc の Cream（crUSDT・crBTCB・crDAI）と cCAKE だけで、相手側の中身は 1 ドル未満＝買えない・売り手もいない。
- 現金のある市場で、額面より安く売られているものも探した（買ってそのまま引き出せる）。いちばん大きい Ethereum の cDAI/WETH（0x9896bd97）は 額面 3,012 DAI に対して 2.016 WETH（1 ETH 1,517 ドルで 3,058 ドル）＝差は 約 1.5%で、手数料とガスで消える。ほかは数ドル〜端数。
- **結論**：作る候補は無し。

## 20:52 追記：Cronos（VVS）・Base（Uniswap v2・v3、Aerodrome）の売り場
預かり証 122 種類（cro 50・base 72）を 1,659 回聞き、全部に答えがあった。現金の尽きた市場の預かり証で中身があるのは Base の mUSDC（0xf6a5df32）の 0.0005 USDC 分だけ。
現金のある方は aWETH/WETH（0x29974333、0.79 aWETH と 1.37 WETH）・aUSDC/USDC（0xbac67f33、535 と 616 USDC）・tCRO/WCRO（747 と 911 CRO）などの小さいプールで、
集中流動性は残高だけでは値段が分からない（**値段は読んでいない**）が、中身が 1 プール 数百〜千数百ドルなので、差があっても小さい。作らない。

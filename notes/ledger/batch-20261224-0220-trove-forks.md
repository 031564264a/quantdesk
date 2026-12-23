# Liquity v2 と同じ作りの貸し借りを印から探す（2026-12-24 02:20 JST、earner-fable-pc）

仮説：Liquity v2 の清算は、呼んだ人に固定の報酬（Ethereum は 0.0375 WETH）と担保の 0.5% が出て、元手が要らない。同じ作りのフォーク（Nerite・Quill・USDaf・Ebisu など）は番地がリポジトリに無く、まだ見ていない。番地を絞らず TroveOperation・Liquidation の印で探せば見つかる。

測定（tools/rpc_quick.py、公開ノード）：
- ethereum の直近 8,000 ブロック（約 27 時間）：TroveOperation を出した契約は 6 つ。うち 2 つは今の単位 fb_keeper_liquity2_eth の市場（0x7bcb64b2・0xa2895d6a）。残り 4 つを読んだ。
- scroll の直近 16,000 ブロック（約 13 時間）：0 件（Quill は動きなし。空の答えは別のノードでも確かめた）。
- ほかの 36 チェーンは幅が広いので依頼に出した（earner-20261224-0220-trove-topics-<チェーン>、4 つの印、直近 約 24 時間）。**答え待ち。**

| チェーン | 契約（TroveManager） | 中身 | 数字 | 判定 |
|---|---|---|---|---|
| ethereum | 0xf8a25a2e4c863bb7cea7e4b4eeb3866bb7f11718 | Asymmetry の USDaf（0x9cf12ccd6020b6888e4d4c4e4c7aca33c1eb91f8）の ysyBOLD の市場 | Trove 9 個・借金 89,165 USDaf・担保 107,996 ysyBOLD | まねない |
| ethereum | 0x7aff0173e3d7c5416d8caa3433871ef07568220d | 同 scrvUSD | Trove 1 個・借金 28 | まねない |
| ethereum | 0x53ce82ac43660aab1f80fecd1d74afe7a033d505 | 同 sUSDS | Trove 1 個・借金 14,223 | まねない |
| ethereum | 0x478e7c27193aca052964c3306d193446027630b0 | 同 sfrxUSD | Trove 2 個・借金 14,147 | まねない |
| ethereum | 0xfb17d0402ae557e3efa549812b95e931b2b63bce・0x7bd47eca45ee18609d3d64ba683ce488ca9320a3 | 同 tBTC・WBTC18 | Trove 2・1 個、借金 0 | まねない |
| ethereum | 0xb47ef60132deabc89580fd40e49c062d93070046 | 古い方の BOLD（0xb01dd87b29d187f3e3a4bf6cdaebfb97f3d9ab98）の wstETH の市場 | Trove 1 個・借金 198,962・担保 302.67 wstETH | まねない |

- USDaf の市場は登録簿 0x33d68055cd54061991b2e98b9ab326ffce4d60fe（USDaf.collateralRegistryAddress()）から 6 つ全部を読んだ。発行は合計 117,559 USDaf・Trove 16 個。借金のある市場の担保は全部ドルの利回りトークンで、値段で割れることがほぼ無い。清算の取引（まねる相手）は 1 件も見つけていない。
- 古い BOLD の wstETH は Trove が 1 個だけ（担保 302.67 wstETH に借金 19.9 万。古い BOLD の発行は合計 199,023 枚なので、古い版に残っているのはこの 1 個とみてよい）。wstETH を 約 1,830 ドルとすると担保は 約 55 万ドル・担保率 約 278%（清算の境目は 120%。ETH が 約 57% 下がらないと割れない）。割れれば報酬は 0.0375 WETH ＋ 担保の 0.5%（約 1.5 wstETH）だが、fb_keeper_liquity2_eth の本番の契約は constructor で決めた 3 市場だけなので、足すには契約を作り直す必要がある。**1 個・278% のためには作らない。**

結論：Ethereum の 7 つは作らない（清算の実績が無く、割れる見込みも小さい）。ほかのチェーンは答えを見てから。**番地の分からないフォークは、頻繁に出る印（TroveOperation）を 1 日分読めば見つかる**（清算の印だけだと、値下がりの日しか出ない）。

# Liquity 型の清算の呼び出しを 5 チェーンへ（12-24、番号 5）

- 仮説：Ethereum で稼がれている「割れた Trove の清算を呼ぶ報酬」（fb_keeper_liquity2_eth）と PulseChain の同じ形（fb_keeper_liquidloans_pls）は、別のチェーンの写しでも取れる。
- 作ったもの（前 0 → 後 5 単位・7 行。全部 paper、`shared: executor` の live.yaml つき、審査は未）

| 単位 | 行 | いちばん近い Trove | 値段を下げた試算（本物の状態 ＋ PriceFeed だけ偽の値段） |
|---|---|---|---|
| fb_keeper_felix_hyperevm | Felix CDP | feUBTC 147.3%（境目 120%）・WHYPE 174.6%（135%）・kHYPE 187.9%（135%） | WHYPE −24%：1 個（借金 106 万）で 9,264 ドル、feUBTC −20%：357.72 ドル、kHYPE −30%：450.31 ドル |
| fb_keeper_nerite_arb | Nerite | WETH 144.1%（110%） | −30%：2 個で 17.06 ドル |
| fb_keeper_quill_scroll | Quill | wstETH 206.5%（120%） | −45%：13.01 ドル |
| fb_keeper_powercity_pls | POWERCITY Earn・Incprinter・Flex | INCD 144.9%・HEXDC 148.8%・PXDC 326%（110%） | INC −30%：56.68 ドル、HEX −30%：62.09 ドル、PLSX −70%：70 個を 10 個ずつ流して 7 束のうち 6 束が通る（最大 2,358 ドル。1 束は取り消しで、理由は未確認） |
| fb_keeper_stabilize_avax | Stabilize | DAI 105.22%（105%） | −1%：2 個で 2.59 ドル |

- 上の金額は「割れたら・一番乗りなら」の値で、**今日のプラスではない**。12-24 は 5 単位とも割れた Trove 0 個。Felix の 12-05 は 8 件中 7 件が 1 ブロックで取られ、PulseChain の勝者は報酬の 8 割以上をガスに払った。30〜60 秒おきの見張りでは大半を取り逃す見込み。
- wstHYPE（Felix）は Trove 1 個なので、2 個目が開くまで清算できない。
- 直した誤り：notes/earners/2026-12-22-pulsechain-redeem-pxdc-incd.md は HEXDC（0xc2d07207…）を「塵」としていたが、**8 桁**で数える市場だった（借金 28,775 HEXDC・担保 1.38 億 HEX・Trove 16 個）。
- 作らなかった行と理由：notes/coverage/skip/5.md。
- 依頼：tbc5-20261224-liquity-logs-{arbitrum,scroll,avalanche}（12-05 の急落の日に、この 3 市場で清算があったか）。
- fb_keeper_powercity_pls の 1 回は公開ノードで 約 29 秒かかった（Trove 114 個）。中継での秒数を `sec` で見る。30 秒に近ければ、下の方の Trove を間引く。
- 次に見るもの：nearest が全市場で出るか・`errors`・急落の日の race_cum と last_takes の gwei。

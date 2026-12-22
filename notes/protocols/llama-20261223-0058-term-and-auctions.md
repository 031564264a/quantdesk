# DefiLlama の候補なし 13 プロトコルを「期限・時間の競売」の目で見直す（2026-12-23 00:58 JST、scout-pc）

- 仮説：調査の表で no_logs・adapter_unreadable になったものの中に、期限の日・競売の日だけ動くものが隠れている（数時間のログでは 0 件に見える）。
- ノートに無い earner_candidates は 0 件（351 個の候補は全部ノートに出てくる）。そこで候補の無いものから、期限つきの貸し借りと時間の競売を選んだ。TVL は DefiLlama の値（読んだ数字）。

| プロトコル | チェーン・TVL（ドル） | 調査の理由 | 誰が・何を・いくら | 判定 |
|---|---|---|---|---|
| morpho-midnight | base 801 万、robinhood・arc・arbitrum・ethereum は親の Morpho と合算で不明 | no_logs | 期限（毎月 最後の金曜 15:00 UTC）の直後に 14 者が清算。Base の 11-27 は 83,883 USDC・大きい 44 件で残り 128.88 ドル | **取り手あり・作る候補**（earners/2026-12-23-base-morpho-midnight-maturity） |
| yearn（Auction） | ethereum 1.31 億 | no_logs | 6 者以上が take。1 回 0.05〜2 ドル、ガスと同じくらい | 取り手あり・まねない |
| olympus-dao（Heart） | ethereum | no_logs | 0x2606094d が 8 時間ごと。報酬 0.3667 OHM＝ガス | 取り手あり・まねない |
| cooler-loans（MonoCooler 0xdb591ea2e5db886da872654d58f6cc584b68e7cc） | ethereum 1.59 億 | no_candidate | 借金 1.294 億 USDS・担保 42,092 gOHM（00:25 に eth_call）。利息 年 約 0.5% だけで割れる。清算の件数は**未確認**（依頼 0029-olympus-monocooler の答え待ち） | 保留 |
| reserve-protocol | ethereum 3,188 万 | no_candidate | RToken の競売の始まり（TradeStarted）は、読めた範囲（約 2.5 日の一部）で 3 件。1 回の残りは未確認 | 保留（件数が少ない） |
| lets-get-hai | optimism 65 万 | no_logs | BuyCollateral 0 件（読めた 13/31 区間、約 1.5 日分） | 取れない（小さい） |
| teller | base 36 万・ethereum 14 万・arbitrum 5 万 | no_address | LoanLiquidated・DefaultedLoanLiquidated とも 0 件（arbitrum 131/139 区間 約 2 日、base 30/31 区間 約 8 時間） | 取れない（小さい） |
| termmax | ethereum 8 万・bsc 7 万ほか 1 万以下 | no_logs | — | 取れない（小さい） |
| termfinance | avalanche 171 万・ほか 3 万以下 | no_contract_on_chain | 契約の番地が表に無く**未確認** | 保留 |
| timeswap-v2 | 6 チェーン 各 7 万以下 | no_logs | — | 取れない（小さい） |
| myso-v2・pwn | 各 1 万以下 | no_address・adapter_unreadable | — | 取れない（小さい） |
| folks-finance-xchain | avalanche 147 万・ほか 6 万以下 | no_contract_on_chain・no_logs | 未確認 | 保留 |
| fraxlend | ethereum 1.81 億 | no_logs | 清算の件数は**未確認**（依頼 0040 も公開ノードの時間切れ・古い範囲の断りで 146 区間すべて読めず） | 保留 |

- Base は 1 ブロック 0.2 秒（00:55 に 40 万ブロックの時刻の差で確認）。43,200 ブロックは 1 日ではなく 2.4 時間。
- 結論：TVL の大きい期限つきの貸し借りは Morpho Midnight だけ。ほかは額が小さい。

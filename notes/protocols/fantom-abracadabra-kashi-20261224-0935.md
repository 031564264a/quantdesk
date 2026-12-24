# fantom の Abracadabra（Cauldron）と gnosis の Kashi：借りは残っているが担保の入れ物が空＝取れない（2026-12-24 09:35 JST、scout-pc）

- 読んだもの：BentoBox（fantom 0xf5bce5077908a1b7370b9ae04adc565ebd643966、gnosis 0xe2d7f5dd869fc7c126d21b13a9080e75a4bdb324）の LogDeploy（0xd62166f3c2149208e51788b1401cc356bf5da1fc6c7886a32e18570f57d88b3b）から、作られた組を全部並べ、借金・担保・値段の係を eth_call で読んだ。
- fantom：借金の残る組 13。見かけでは大きな黒字に見えた。0x8e45af6743422e488afacdad842ce75a09eaed34（担保 WFTM、借り手の印 2,317 人）は、値段の係が動き（1 ドル＝2.007 FTM）、借金 15,586 MIM に対して担保 24,986 WFTM で全体として不足。MIM は DEX で 1 枚 0.40 WFTM（SpookySwap の MIM／WFTM）なので、式では MIM 1 枚で 2.26 WFTM が返る。
- **しかし担保は持ち分の数で、中身が無い**：BentoBox の `totals(WFTM)` は実物 1.0627 WFTM に対して持ち分 64,846.5。24,986 の持ち分を取っても 約 0.41 WFTM。`WFTM.balanceOf(BentoBox)` も 1.0627。
- ほかの組は値段の係が失敗する（updateExchangeRate が取り消し）か、借りる通貨 0x2126be94443334fd71428dba3c638fb722d1838e が DEX にほぼ無い。
- gnosis の Kashi：組 28 のうち借金の残るもの 8。大きい 2 つ（USDC 51,300・WXDAI 127,395）は担保が 0 か 2,150 STAKE だけ。残りは 1 組 数十ドルまで。
- 判定：**取れない**（両方）。ethereum・polygon・bsc の Kashi は、組の一覧の依頼 scout-20261224-0927-kashi-deploy-* の答え待ち。
- 学び：BentoBox 型は「担保の持ち分 × totals の実物 ÷ 持ち分の合計」まで読んでから黒字と書く。

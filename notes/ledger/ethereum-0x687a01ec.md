# ethereum 0x687a01ecf6d3907658f7a7c714749fac32336d1b（Venus の Core の Comptroller。2026-12-24 12:41 JST、scout-fable-pc）

判定：**まねない・後回し（取り手 6 者の速さとガスの値段の競り。大きい 5 件の手元の残りは −0.019〜+0.396 ETH。12:58 JST に答えで確かめた。下の「12:58 追記」と protocols/ethereum-venus-core）**。

（12:41 の時点の判定は「保留・答え待ち」だった。）

- 見つけ方：調査の表の番地を Compound 型として読んだ表（ledger/batch-20261224-1220-scout-fable-pc-staleoracle-comp）で、値段が全部読める Comptroller 22 個のうち、番地がノート・bots・requests に無く、借金のあるもの。行は venus-isolated-pools（TVL 1,558,268 ドル）、23 市場。
- 測ったこと（eth_call、公開ノード、12:38 JST の latest。借金・現金は totalBorrows・getCash × getUnderlyingPrice）：vWETH_Core 0x7c8ff7d2a1372433726f879bd945ffb250b94c65 借金 185,980 ドル・現金 304,496、vUSDT_Core 0x8c3e3821259b82ffb32b2450a95d2dcbf161c24e 借金 325,532・現金 266,296、vUSDC_Core 0x17c07e0c232f2f80dfdbd7a95b942d893a4c5acb 借金 39,177・現金 3,525。3 市場の借金の合計 約 55 万ドル（ほかの 20 市場は 1 つ 2,000 ドル未満）。
- 直近の動き（eth_getLogs、公開ノード、1,000 ブロック × 40 区間のうち読めた 26 区間、ブロック 26,657,501〜26,697,500 の中）：Borrow 8 件、LiquidateBorrow 0 件。読めなかった 14 区間は未確認。
- 何をしている市場か：Compound v2 型の清算（vToken の liquidateBorrow。印は 0x298637f6…）。個人の bot か係か・速さ勝負か放置か・元手・換金は、清算の取引が 1 件も手元に無いので未確認。担保が vWETH・安定通貨なら、受け取りは引き出して WETH・USDT・USDC になる見込み（現金は 3 市場ともある）。
- 次：依頼の答え（直近 約 33 日・4,000 ブロック × 60 区間）で、清算の件数・取り手・借り手の一覧を数える。0 件なら「値動きの日だけ」の市場として、値下がりの日（12-05〜06）のブロックを読み直す。
- 同じ表で外したもの：bsc の green-planet 0xf54f9e70…（借金は gUSDT 4,121 万・gBUSD 4,180 万・gDAI 5,175 万ドルと出るが現金は 0〜6,709 ドル＝畳まれた市場）、polygon の iron-finance 0xf20fcd00…（借金 78.9 万ドル・現金 12 ドル）、avalanche の benqi-lending 0xd7c4006d…（7 市場とも借金 0・現金 計 約 14.7 万ドル）、arbitrum の lodestar-v1 0xa86dd95c…（借金 3 ドル）。

## 12:58 追記（依頼の答えと受領書）
- 答え：scout-fable-pc-20261224-1240-venus-core-eth-0・-1 は 60 区間とも読めた（ブロック 約 26,439,000〜26,697,500、約 33 日）。Borrow 15 件（借り手 14 人）・LiquidateBorrow 15 件。
- 清算 15 件は 2 つの山：ブロック 26,458,195〜26,461,065 の 3 件と、26,555,413〜26,564,183 の 12 件（値下がりの約 30 時間）。返済の合計 約 11.7 万ドル（大きい順に 39,484 USDT・22,879 USDT・19,817 USDC・12,245 USDC・11,966 USDT・6,329 USDT・2,977 USDT・1,489 USDT、残り 7 件は 46〜140 ドル）。
- 取り手は 6 者：0x3bf88fcc6ef008df2b2d2bafee3a529652bf5e68（5 件）、0xfe6e8f41f37e5ae914e830637260d4f222cb91b4（3 件）、0x00acd5005200e7009beb000000e35e1e002b5565（3 件）、0x5ac9bc1437…（2 件）、0xbc034f2327b1d2fc51fe9e197dbc35c17f592672（1 件）、0x00000000 76…（1 件）。
- 詳しい数字（受領書・前後のブロックの残高・割れていた長さ）は protocols/ethereum-venus-core。

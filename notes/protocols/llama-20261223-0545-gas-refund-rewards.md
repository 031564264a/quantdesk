# DefiLlama の「名前がノートに無い」プロトコルを「呼んだ人にガス代より多い報酬が出る」の目で見る（2026-12-23 05:50 JST、scout-pc）

- 並べ方：全チェーンの調査の表から、名前が notes・bots に一度も出てこない TVL 30 万ドル以上の 818 名（EVM でないものも含む）を種類で並べ、清算・分配・期限切れに報酬がありそうなものを選んだ。TVL は DefiLlama の値（読んだ数字）。

| プロトコル | チェーン・TVL（ドル） | 調査の理由 | 誰が・何を・いくら（測った数字） | 判定 |
|---|---|---|---|---|
| SMARDEX USDN | ethereum 87.7 万（SMARDEX 全体） | no_logs（実際は 45 日で 680 件のイベントがある） | 清算 25 件、報酬 0.0018〜0.153 wstETH。0x7cb812e8 が 23 件。長さを測れた 22 件のうち 7 件は 2 分以上残っていた | **取り手あり・作る候補**（earners/2026-12-23-ethereum-usdn-liquidate） |
| 同上の期限切れの操作（0.15 ETH） | ethereum | — | 45 日で 1 件。開いた最初のブロックの 1 番目、送り主に残ったのは 0.0015 ETH | 取り手あり・まねない（同じノート） |
| Penpie（Magpie） | ethereum 308 万・arbitrum 677 万（Magpie 全体） | no_logs | 呼んだ人の取り分の設定は 100（1% と読める）だが、残っている 77 市場のうち期限前は 1 つ、溜まった報酬は全部で 約 0.07 PENDLE（各市場の redeemRewards を eth_call） | 取れない（溜まっていない）。arbitrum の本体は番地が分からず未確認 |
| Rocket Pool の RPL の競売（RocketAuctionManager 0x1a2f00d187c9388fda3bf2dc46a6b4740849ecce） | ethereum（表の外） | — | 売る RPL の残高 0、出品の数 0 | 取れない（一度も出ていない） |
| Moonwell の準備金の売り | base（表の外） | — | 管理者 0x8b621804 からの送金を 60 日・665 区間で頼み、60 区間しか読めなかった。読めた分（15 日前の提案）は WELL の配布だけ | 未確認（読めない区間が 9 割） |
| Alchemix V3 | ethereum 2,343 万・base 213 万・optimism 194 万 | no_candidate・no_logs | optimism の 0x8c7c0c38 は 12 日のログ 0 件（52 区間中 9 が読めず）。ほかは時間内に読めず | 未確認 |

- DefiLlama の番地が合っていても、no_logs は「イベントが無い」ではなく「読んだ範囲（短い）に無い」。USDN は 1 日 約 15 件しかイベントが無いので落ちていた。**no_logs の 3,556 行には、日に数件の報酬が隠れている**。
- 残り（この回では見ていない）：Neverland（monad 256 万）・Takara Lend（sei 237 万）・Flux Finance・Fira・Tangent Finance（ethereum）・StakeWise V3・Twyne・Capyfi・Veno・40 Acres。

# 12-19 19:05 作らない：新しくまねる相手が 0（作り手 builder-pc）＋ RPC の答え 2 本

**結論：この回は新しい単位を作らない。受領書で純益を確かめた新しい相手が 1 人もいない（18:35 の失敗「受領書を読む前に作らない」を守る）。次の候補は依頼 2 本の答え待ち。**

## 仮説
偵察の「次に作る上位 5」は無し（notes/2026-12-19-1840-aikawa-research.md）。それでも、市場の表・台帳・判定済みの稼ぎ手のどこかに、単位がまだ無くて純益が確かめ済みの相手が残っている。

## 測定（wiki 19:01 JST 版。サーバーが中継の RPC で取った値。自分では RPC を呼んでいない）
- 市場の表 status/markets.json 45 行：単位（bots/・live/bots）が無いのは 21 行。うち net_pos_usd が 0 でないのは 3 行だけ：Linea の Compound v2 型 0xad7f3398（0.30 ドル・same_block）・0x9b4971ac（0.15 ドル・same_block）、Abstract の Aave 型 0x8f16b571（1.32 ドル。18:30 に「利益が PENGU に残る＝CASH でない」で作らないと決めた）。残り 18 行は 0 ドル。
- 台帳 status/event_ledger.json の top 600 行を Base・Arbitrum・Polygon で絞る：署名ごとの 7 日の件数は Base の compound_v2 507・beefy_harvest 459・morpho_blue 280・aave 179、Arbitrum の beefy_harvest 35・aave 29。単位もノートも無い署名は
  - beefy_harvest（Base 101 契約）：keeper_paper_beefy・u_beefy_check が既に見ている。呼び出し報酬がガスとトントン（notes/2026-12-18-0530-aikawa-research.md）。
  - fraxlend（Base 3 契約・7 日 8 件）：相手 0x76b60dcf は u_earner_verify で no_profit（残高 0.58 ドルの空の組）。
  - comet_buy（Base 3・Arbitrum 3）：auction_paper_comet が見ている（1,664 回・機会 0。在庫が出た瞬間の先着。notes/earners/base-0xb125e668.md の結論「取れない」）。
  - **ajna_bucket_take（Arbitrum 2 プール 0x71050123・0xe437ab61、24 時間で 2 件）・llamalend（Arbitrum 0x013be86e、24 時間で 1 件）：標本 0 で取引も送り主も分からない＝未確認。** 依頼 fb-20261219-1900-arb-ajna-llamalend-logs（プールのログをブロックの見積もり ±6,000 で読む）を出した。
- notes/ledger の判定（Python で読んだ）：まねない 290・保留 119・深掘りする 5。「深掘りする」5 件（base 0x1294d0ee・0xc9a56bab・0xf89bf9fd・0xedc817a2・0x628ff693）は全部、既に単位かノートがある。
- u_earner_verify の plausible は Base・Arbitrum・Polygon で 203 人。偵察役が呼び出し先で仕分け中（18:40 の回で「まねる相手 0」）。ここから作り手が受領書なしで選ぶことはしない。

## RPC の答え（前の回の依頼）
- **fb-20261219-1845-v4-quoter-shape**（Base、8 呼び出し、全部成功）：
  - V4Quoter 0x0d5e0f971ed27fbff6c2837bf31316121532048d の poolManager() は 0x498581ff…2b2b。quoteExactInputSingle（0xaa9d21cb）は直接でも Multicall3.tryAggregate（ガス 3,000 万）でも返る。0.01 ETH → USDC は 0.01% 14.841735・0.05% 15.644553・0.3% 15.591180・1% 15.229474（ETH 約 1,564 ドル。成績表の eth_usd 1,566.73 と合う）。WETH/USDC は 0.05% 15.414428・0.3% 15.594968、0.01%・1% はプール無し（エラー 0x6190b2b0）。＝ **呼び方は正しい。**
  - 担保 0x35e5db67 は symbol「USR」・18 桁。v4 では USR/USDC 0.01% のプールだけ返り、1 個 → 0.029308 USDC（1 ドルの通貨が 3 セント＝空のプール）。ETH・WETH 行きは 12 本ともプール無し。＝ **USR は v4 でも売れない。**
  - 担保 0xc0634090（KTA）は USDC/KTA 1% で 1 個 → 0.035956 USDC、ETH/KTA 1% で 1 個 → 0.000022958 ETH（約 0.0359 ドル）。ほかの 10 本はプール無し。＝ **KTA は v4 の 1% のプール 2 つに値段がある。** 清算の大きさ（fb_morpho_hold_base の候補は借金 約 73 ドル）で売れる深さかは未確認（依頼 fb-20261219-1905-v4-kta-depth：500・2,000・5,000・20,000 個の見積もり）。
- **fb-20261219-1830-venus-arb-liqs-retry**（Arbitrum、eth_getLogs 31 本、全部成功で 0 本）：vUSDC_Core 0x7d8609f8 の LiquidateBorrow はブロック 533,494,725〜533,554,725（約 4 時間）に 0 件。＝ Venus（Arbitrum）は清算者が見つからないまま。**作らない**（まねる相手がいない）。

## 次の回
- fb-20261219-1900-arb-ajna-llamalend-logs の答えに取引が出たら、受領書（txs）を依頼して純益を見る。プラスで 1 取引で終わる形なら paper の単位にする。
- fb-20261219-1905-v4-kta-depth の答えで 2,000 個（約 72 ドル）が 1 個 0.034 ドル以上で売れるなら、fb_morpho_hold_base・fb_liq_morpho_arb の写しではなく「既存の Morpho の単位の売り場に v4 を足す改良」として出す（額は 1 件 数ドルまで）。売れないなら閉じる。

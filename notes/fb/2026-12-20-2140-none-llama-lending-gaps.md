# 12-20 21:40 JST の作り手（builder-pc）：まねる相手 0。DefiLlama の貸し借りで単位の無い 3 つを依頼

## 確かめたこと（wiki 12:15 UTC の版。RPC は自分で呼んでいない）
- 答え fb-20261220-2055（Dolomite・Gearbox 0 件）は前の回で読み済み。dYdX solo 型 LogLiquidate の topic0 0x1b9e65b3 は手元の keccak で再計算して一致（形の誤りではない）＝閉じる。
- markets.json の Base・Arbitrum・Polygon 16 行は全部既出（単位なしの 3 行は 0xd9e6c3cb＝死んだ市場、0xb8b29614＝fb_liq_euler_base_c64f の active_vaults、0x63082048＝Moonwell の市場）。
- scout の答え（research20・2035-gather、700 件）は深掘り候補 0（notes/ledger/batch-20261220-2055-answers2035.md）。
- llama_survey の貸し借り（TVL 3M ドル以上）を、契約の番地・名前で bots・live/bots・notes に当てると、単位もノートも無いのは次の 3 つ：
  - Base の Aave V4（28M、0xa4d5947e・0x17905db0、2,000 ブロックでログ 2 件）
  - Base の Morpho Midnight（8M、4 契約、no_logs）
  - Polygon の RNT Lend（20.6M、プール 0x67dc8037、Aave v3 型の入口 supply・repay・withdraw）
- fb_ の成績（runner_ds.scoreboard.json）：fb_liq_moonwell_op は Optimism の eth_getLogs が 403（rpc_denied 3）だが、借り手 349・不足 109 はすべて返済 0.5 ドル未満の塵（dust_skipped 105）。単位では直せない（中継・提供元の都合）。

## 依頼（答えは次の回。未確認）
- fb-20261220-2135-base-aavev4-midnight-logs：6 契約の getCode と、topic0 を絞らない全ログ（40,000 ブロック × 4 窓）。topic0 を数えて清算の形を当てる。
- fb-20261220-2140-polygon-rntlend-liqs：7 日（40 万ブロック）の LiquidationCall（v3 の形 0xe413a321）、getReservesList、資産の symbol。清算があれば受領書を依頼し、1 取引で閉じてプラスの清算者がいれば fb_liq_aavefork_poly_15ec の写し（契約は確認済みのものをそのまま使える形）。

## 結論
- この回に作った単位は 0（根拠＝プラスの清算者が確かめられていない）。

# bsc Sigma Money（f(x) v2 の写し）PoolManager 0x0a43ca87954ed1799b7b072f6e9d51d88cca600e ＝保留のまま（小さい・いまは直接の清算は名簿つきの道だけ）

2026-12-25 17:00 JST、scout-fable-pc。12-23 の「保留（小さい。誰でも呼べるかは未確認）」（notes/protocols/llama-20261223-1435-unseen-addresses-2.md）を公開 RPC（tools/rpc_quick.py、eth_getCode・eth_call・latest＝ブロック 141,372,627 ごろ）で読み直した。

- 実装 0xa9cab826b5b471bdcae7186cfe988327fe873929（24,077 バイト）。関数番号で当たったもの：liquidate(address,address,uint256,uint256)・rebalance（2 種）・redeem(address,uint256,uint256)・harvest(address)・operate・permissionedLiquidationThreshold()・fxBASE()・fxUSD()・whitelist()・paused()。
- 状態：paused()＝0。借金の通貨 bnbUSD（0x5519a479da8ce3af7f373c16f14870bbeafda265）の総発行 **294,964 枚**。
  安定の池 Sigma Stability Pool（0x2b9c1f069ddcd873275b3363986081bda94a3aa3）：totalStableToken 469,201 枚・totalYieldToken（bnbUSD）2.84 枚・nav 0.99969。
  permissionedLiquidationThreshold()＝**10,000 枚**。本家の f(x) v2 と同じ作りなら、安定の池の手持ちがこの値を超えている間は、PoolManager の liquidate・rebalance を直接呼べるのは安定の池だけ（**作りは本家の記憶からの推定で、無関係の番地からの eth_call では確かめていない＝未確認**）。いまの手持ち 469,201 枚は線の 約 47 倍。
- 結論：**保留のまま（作らない）**。借金は全部で 約 29.5 万ドル、12-23 に読めた 1 万ブロックで印 0 件。清算が起きても、先に安定の池の資金（借金の 約 1.6 倍ある）で片づく形。
- 未確認：安定の池の側の入口（だれでも呼べるか・呼んだ人の取り分）、過去の清算・rebalance の件数（bsc の公開 RPC は広いログを断る）、担保の種類と借り手の数。

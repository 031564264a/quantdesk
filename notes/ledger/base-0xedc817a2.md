# base 0xedc817a28e8b93b03976fbd4a3ddbc9f7d176c22（comp2_base_0xedc817）
（12-18 04:30 定期調査。台帳 event_ledger.json が wiki に未出力のため status/markets.json の 24 時間集計で代用。数字はサーバー測定の写し）

- プロトコル：Moonwell mUSDC（Compound v2 型）
- 測定：24h 136 件・清算者 10・プラス合計 12.32 ドル・最大 10.93・遅い割合 0.86・不良債権 0
- 送り主：送り主は個人 bot 多数（0x04f504f3 18 件・0x7094b06e・0xb8bca973・0xceb3fe7e ほか 10 者）。許可なし。
- 速さ：遅い割合 0.86。元手：0xb8bca973 は自己資金、他は Morpho フラッシュ。
- 換金：担保 cbBTC・WETH を v3 プールで同じ取引内に売れている（0xfbb6eed8 で実測）。
- 判定：**深掘りする（notes/earners/2026-12-18-base-moonwell-constructor-liq.md）**
- 証拠：
  - 0xfd6e96b75b0e5d658a5ec711cb20a895d5003ee1e6de5b7a4d3e38c57ec0bcf4（net 10.9326 ドル・>=60s）
  - 0xb25917e016b2cf41c69463e721f7fc1f9ba02bc1855293c48ff8c8bc6f10a6ed（net 0.2527 ドル・>300s）
  - 0x991d6928f2637a0c41df40aa2216e9aaacf4aa5c7bfa647ef716c316299a5ee4（net 0.2459 ドル・>300s）

- 同じ相手の別のノート（scout の自動記録など）：[2026-12-18-base-0xceb3fe7e.md](../earners/2026-12-18-base-0xceb3fe7e.md)（12-24 整理役が追記）

# 稼いでいる主体：HyperEVM 0x7a0ea1f770eef7e6e4d1233a76db16f797c872b5（HyperLend の清算）

出典：Dune 公開クエリ 9244865「Aave-fork liquidations (Aave Base, Spark, HyperLend, HypurrFi), Sep 4 - Dec 3 2026」の保存済み結果（2026-12-04 実行、読み取りのみ）。
0x7a0ea1f7 は清算取引の tx.to（呼び出し先コントラクト）。EOA か、清算用コントラクトか、束ね役（bundler）かは未確認。

## 手口
- 関数：HyperLend（Aave v3 フォーク）Pool の `liquidationCall`（LiquidationCall イベントで数えた値）。
- 市場全体（9/4〜12/3、90 日）：328 回、返済 169 万ドル、ボーナス合計 約 23.5 万ドル（11/1〜12/3 に 20.9 万ドル）。1 回平均 約 717 ドル。
  返済額に対するボーナス 13.9%（Aave Base の 7.5% より高い）。
- 競争：清算コントラクト 57・送信者 54。上位 1 者 25%、上位 5 者 63%、tx.to 1 位（0x7a0ea1f7）が 62%。
- ガス代と比べて：HyperEVM のガスは安い（数セント見込み、未実測）→ 1 回平均 717 ドルなら大きくプラス。ただし大半は 11 月の急落時。
- 速さ勝負か：上位 1 者 25% で、Aave Base（1 つの tx.to が 92%）ほど独占されていない。急落時の大口は速い者が取る。

## 結論：まねたい（infra不足）
- quantdesk の中継に HyperEVM の RPC が無い（status/chains_verify.txt で hyperevm・hyperliquid とも missing）。
- この回、公式の公開 RPC（https://rpc.hyperliquid.xyz/evm、毎分 100 件まで）を config/agentdesk.yaml に rps 1 で足した。
- 次の回：中継で chainId 999 を確認 → HyperLend の Pool アドレスを公式ドキュメントで確認 → `ADDRESSES_PROVIDER()`・`getPriceOracle()`・Borrow ログが取れたら liq_paper_aave の markets.json に足す。
- 公開 RPC は eth_getLogs の範囲が小さい可能性がある。足りなければ有料 RPC が必要（オーナーの判断）。

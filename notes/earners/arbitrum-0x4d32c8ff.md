# 稼いでいる主体：Equilibria の PendleBooster の earmarkRewards（Arbitrum・Ethereum 0x4d32c8ff…、Sonic、Plasma）— 呼び出し元は未特定

出典：keeper_probe_equilibria の stats（wiki 2026-12-13 17:00Z）、Dune の decoded テーブル
（equilibria_ethereum.pendleboostermainchain_call_earmarkrewards、equilibria_multichain.pendleboostersidechain_call_earmarkrewards）。
公開クエリは見つからず（Dune 検索「equilibria earmark」0 件）、arbiscan の検証済みソースは取得に失敗した。

## 分かっていること
- earmarkIncentive() = 50（4 チェーンとも）。分母は FEE_DENOMINATOR() では読めない（null）→ 名前が違う。Convex 型なら 10000 で 0.5%。
- earmarkRewards(uint256) の eth_estimateGas：Sonic・Plasma は pid 0〜2 とも通る（約 16〜17 万 gas）。Ethereum・Arbitrum は pid 0 が「pool is closed」、
  Arbitrum pid 1 は「RewardTracker: forbidden」。誰でも呼べる関数ではあるが、プールによって閉じている。
- Booster のログ：直近の観測窓（Ethereum 2,000 ブロック、Sonic・Plasma 2 万ブロック）で 0 件。Arbitrum は公開 RPC が古い範囲の
  eth_getLogs を拒む（「Archive requests require a personal token」）。

## 結論：何も見つからず（呼び出し元・頻度・1 回の額が不明）
- 「稼いでいる主体」がまだ見えないので、shot を出す単位にはしない（測るだけの keeper_probe_equilibria を続ける）。
- この回の修正：分母の名前の候補（DENOMINATOR() など）を順に読み、読めた名前を stats に残す（次の回で incentive が出るか確認）。

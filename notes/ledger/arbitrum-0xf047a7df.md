# arbitrum 0xf047a7dfc23ca0be44be7e3fd6d75efd6f3f9cc6（Sperax USDs の harvest と YieldReserve の買い取り）

2026-12-25 17:28 scout-fable-pc。判定：**まねない（額が小さい。1 回 約 0.00003 ETH、読んだ 約 21 時間に 2 回）**。

- 何をしているか：Sperax USDs（Arbitrum、TVL 約 50 万ドル）の運用先 3 つ（0xa503a325fc97310b6c2feeaadeb8816481e0bdab・0x974993ee8df7f5c4f3f9aa4eb5b4534f359f3388・0xbceb48625771e35420076f79ec6921e783a82442）の利息を集める関数（collectInterest、0x61c9d81c）を呼び、呼んだ人への取り分（印 HarvestIncentiveCollected、0xe6d6fc55…）を受け取る。同じ取引で YieldReserve（0xfd14c8ef0993fd9409f7820ba8ba80370529d861、印 Swapped 0x6782190c…）から USDs を払って USDC・USDT・USDC.e を買い、DEX で戻す。元手なし・だれでも呼べる（別の口座 0xfc5223cc… も直接呼んでいる）。
- 測った（tools/rpc_quick.py、公開 RPC、ブロック 536,027,136〜536,177,135 と 536,379,392〜536,531,355 の 2 区間＝合わせて 約 21 時間。間の 536,177,136〜536,379,391 は読んでいない＝未確認）：印は 3 取引。
  - 0x96a500c8284cd9dbd6cf1b89298831d8d4833f4516198a39ca4d72fd0c72c231（ブロック 536,400,755、送り主 0x3d5bfc85… → 契約 0xf047a7df、0x0a16272f）：呼び出しの取り分は 6 本で計 22,987（USDC など 6 桁＝約 0.023 ドル）、YieldReserve の買い取りは 3 本で計 約 30.6 USDs（差は 約 0.01 ドル）。受領書では契約に WETH +0.0000732、ガス 0.0000436 ETH ＝ **手残り +0.0000296 ETH**。
  - 0xb5eea28e4be8473567fd812219e1bb4c37a562ceb0c6fffc6967d12a41480c09（ブロック 536,161,897、同じ契約）：取り分 6 本で計 約 0.029 ドル（受領書は読んでいない＝未確認）。
  - 0x891b06e1676016a65ba233f5023bf888912a244fd27c83be96c0464096a39897（送り主 0xfc5223cc… が運用先を直接呼ぶ）：USDC +0.007318、ガス 0.00000387 ETH ＝ ガスの方が大きい。
- 結論：仕組みは「呼んだ人に取り分が出る harvest」で形はまねやすいが、TVL が小さく 1 回の取り分が 0.03 ドル前後。デプロイ代が戻らない。SPA の買い戻し（印 BoughtBack 0x245ac8ed…）は後ろの区間（約 10.6 時間）に 0 件。

# ethereum-0xdef1be4d：Beefy の BIFI 系 strategy（rBIFI 報酬、作成者 Beefy: Deployer）の harvest

（2026-12-18 05:30 JST、Opus 調査。台帳 status/event_ledger.json 05:08 版）

- 送り主：EOA 0x00ae3b7e…5d5e03 → 契約 0x00acd500…2b5565（名前の 0 が多い MEV 型の bot 契約）。24h に 8 回、全部同じ者。
- 証拠 0x7619a431（ブロック 26652306、76 番目）：呼んだ契約が受け取った WETH 0.000115742、ガス代 0.000115597 ETH、送った value 146 wei → **差し引き約 +0.00000014 ETH（ほぼ 0）**（Etherscan のページで測定）。
- 速さ勝負ではない（10 月までは数週間おきに別々の人が呼んでいた）。元手不要。報酬は WETH なので換金は不要。
- 判定：**まねない**（1 回の純益がほぼ 0、ガスが上がれば赤字）。深掘り [[2026-12-18-eth-beefy-rbifi-harvester]]。

# Ethereum Frax Finance の取り手候補 0xbe660024（輪の裁定）

（2026-12-18 14:50 JST、Opus 定期調査。入力 wiki status/llama_survey/ethereum.json の earner_candidates。RPC はプロキシで 403 のため etherscan の取引ページを web-fetch で読んだ。ドルは etherscan の価格）

- 誰が：EOA 0xbe660024667159d41a1817803523aa7758a98b71 → 契約 0x060d9f112e3006bd9f01441036ca9d24c78789cd、関数 0x3433d60e。見えた 25 件すべて同じ。
- 証拠 0xabc68e304d9a828d1ef536b731f74a320a019d3f9b457e98ec4e42bb568d5dc8（ブロック 26655139）：frxUSD から始まり Uniswap V4・V2 FRAX/FXS・Curve FRAXFPI・Frax FS-V2・WFRAX を回って frxUSD に戻る 16 本の送金。契約 +1.57 frxUSD、うち 0.0009894 ETH（1.41 ドル）を Titan Builder へ、送り主へ 0.000113 ETH（0.16 ドル）、ガス 0.10 ドル → 差し引き約 +0.06 ドル。
- 読み：Frax 系の薄いプール間の輪の裁定。利益の約 9 割を builder に払う速さ勝負（MEV の入札）。
- 判定：**取り手あり・まねない**（Ethereum は max_gas_gwei 0・資金なし。builder への入札で残りは数セント）。

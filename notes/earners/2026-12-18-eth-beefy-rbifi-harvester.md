# Ethereum の Beefy rBIFI strategy を 1 日 8 回 harvest する bot（2026-12-18 05:30 JST、Opus 調査）

- 相手：EOA 0x00ae3b7e535d6e003132bf0000000000005d5e03 → 契約 0x00acd5005200e7009beb000000e35e1e002b5565（関数 0x0101c02a）。対象 0xdef1be4d80a990847f8c7a1e15e824ff2749c0de（作成者 Beefy: Deployer、rBIFI を 50,121 保有）。
- 台帳（読んだ数字）：24h に 8 回、送り主は 1 者。Etherscan の一覧では 10 月までは数週間おきに別々の人（Beefy: Deployer 含む）が呼んでいた → 12-17 から急に毎日・多数回。
- 受領書（測った数字、証拠 0x7619a431…、ブロック 26652306・76 番目）：
  - 受け取り：WETH 0.000115742（呼んだ契約へ、harvest の呼び出し報酬）
  - 支払い：value 146 wei
  - ガス：0.000115597 ETH（701,531 ガス × 0.1648 gwei）
  - **純益 ≈ +0.00000014 ETH（約 0.0002 ドル）**。収益 0.023148 WETH（34.5 ドル）のうち呼んだ人は 0.5%。残りは同じ取引で BIFI を買って rBIFI に預け直し。
- 経路：rBIFI の報酬 WETH → Dromos/Uniswap 型のプール 2 つで BIFI へ → rBIFI に stake。同じブロック内の競争は見えない（1 者だけ）。
- 元手：不要。換金：報酬は WETH で売る必要なし。
- 結論：**まねない**。ガス 0.16 gwei の時だけトントン、上がれば赤字。bot の狙いは別（同じ取引の BIFI 買いの前後か、ただのテスト）の可能性があるが、割り込みにあたる形はまねない。Ethereum は limits.yaml の max_gas_gwei が 0。
- 出典：https://etherscan.io/tx/0x7619a431380741b3ab1934891cf483cd3b496fdf8d039d7295df6359d0c3cacc 、https://etherscan.io/address/0xdef1be4d80a990847f8c7a1e15e824ff2749c0de

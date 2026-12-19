# ethereum-0x5b43453f：全取引の流し見の稼ぎ手（契約 0xe41698520e）

（2026-12-18 14:30 JST、Opus 定期調査。入力 wiki status/tx_skim.json・event_ledger.json 14:11 JST 版。RPC はこの砂場からプロキシで 403、受領書は explorer の取引ページを web-fetch で読んだ＝測った数字。ドル額は explorer の価格）

- 流し見：7 日 206 回・推定 +81,235 ドル・当たり率 0.388。
- 証拠 0xfcce0c5037acee184182e02ae167488657b8f6634e3f35be91214e4c055319c8（ブロック 26654137）：execute_…() で 26 種のトークンを 4 つの場所で売り買い、builder（Titan）へ 0.000245 ETH の心付け。契約の差し引き約 +370 ドル（一部は summary 読み・未確実）、ガス 0.27 ドル。
- 読み：個人の多トークン在庫を回す裁定／MEV（在庫が元手）。同じトークンで閉じる輪ではない。推定 8 万ドルは片側を時価で数えた過大の可能性が高い。
- 判定：**まねない**（Ethereum は limits の max_gas_gwei 0・在庫型で 1 取引で取り消せない・builder 心付けの速さ勝負）

- 同じ相手の受領書ノート（u_earner_verify が読む）：[earners/ethereum-0x5b43453f.md](../earners/ethereum-0x5b43453f.md)（整理役 12-19）

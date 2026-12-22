# optimism 0x32636d538413c5868d8bc0653bcf58bb753ffe63（scout: ds_scout_dex_swap_optimism、2026-12-22 09:15 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：3 回、推定利益 0.1013 ドル、平均ガス代 0.001496 ドル
- 速さ勝負：unknown
- 証拠の取引：0x1617eb8949465c549d3f8de5f5fb51b62098c8e64f07dc573cfa4a481f797e18, 0x577a1ead6db2b439b2dae3e400ec62d0ffdbcd8805c59add4ef42e3e0cc746c2, 0x94482cd0dd4d2d5f7a1fd4255265b7b701bd9b71568aad46d215ed08a0b01432
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

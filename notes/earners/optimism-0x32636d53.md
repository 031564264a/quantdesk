# optimism 0x32636d538413c5868d8bc0653bcf58bb753ffe63（scout: ds_scout_dex_swap_optimism、2026-12-21 09:15 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.0492 ドル、平均ガス代 0.001742 ドル
- 速さ勝負：unknown
- 証拠の取引：0x2702092b818088c82c7316934729d0ab1c19d5d0e8485ea56925f0e0471080cf
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

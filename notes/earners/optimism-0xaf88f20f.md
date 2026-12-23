# optimism 0xaf88f20f08265eacfb8b883ac4baaa4a3ed5c1c0（scout: ds_scout_dex_swap_optimism、2026-12-24 06:34 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：1 回、推定利益 34.7165 ドル、平均ガス代 0.00049 ドル
- 速さ勝負：unknown
- 証拠の取引：0xd161e7e14e77184a7e9bedbf3fe7aefeb93712be4cb96fb60a3f2a468ff56a21
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

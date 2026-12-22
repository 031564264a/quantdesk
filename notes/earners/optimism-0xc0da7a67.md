# optimism 0xc0da7a67737fc19326c35dab20e792c75b33b2d4（scout: ds_scout_dex_swap_optimism、2026-12-22 21:15 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.3355 ドル、平均ガス代 1.9e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0xfc307b094c47213362e907f3c20b0bd826d4a680201e83573d8347a831382033
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

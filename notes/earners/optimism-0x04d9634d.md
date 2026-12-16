# optimism 0x04d9634df20aa66b23f114d37c45fa6c6ab76d56（scout: ds_scout_dex_swap_optimism、2026-12-16 14:30 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：2 回、推定利益 0.0381 ドル、平均ガス代 0.001528 ドル
- 速さ勝負：unknown
- 証拠の取引：0xc6fd1dafce9a06127c77504f37d6c6e9aaa87d9e23dc2a576feae8b65d41b9bd, 0x49272428cc648cbde11088303b02a005d5e38465963ede29e97675f7df15d01c
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

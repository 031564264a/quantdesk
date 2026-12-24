# optimism 0xedcdbc724facf39d52700873e77215c7268ad711（scout: ds_scout_dex_swap_optimism、2026-12-24 17:52 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：1 回、推定利益 6493.03 ドル、平均ガス代 3.4e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0x8b244a6351f7b48c4e01d6841ea40f97001984685e971ad723ed605fdd0f5ee6
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

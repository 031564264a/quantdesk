# optimism 0xe82343a116d2179f197111d92f9b53611b43c01c（scout: ds_scout_dex_swap_optimism、2026-12-16 14:30 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：1 回、推定利益 10618.2872 ドル、平均ガス代 4.3e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0x0436dd3fe65334d89eea8554828df65933c287b8ce142f0aa970c62dd03d9d2c
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

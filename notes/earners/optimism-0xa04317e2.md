# optimism 0xa04317e22faaff101eefe4d39786ace9a11e7535（scout: ds_scout_dex_swap_optimism、2026-12-25 02:23 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：1 回、推定利益 61.9323 ドル、平均ガス代 0.001714 ドル
- 速さ勝負：unknown
- 証拠の取引：0x458466138ee9a14411b4fcff5a524a29992d14f4e499360fcb7933c55da3cdb1
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

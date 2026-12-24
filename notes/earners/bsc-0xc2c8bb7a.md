# bsc 0xc2c8bb7a2be7a8c2e8a8e47fa65d0775ad87152e（scout: ds_scout_dex_swap_bnb、2026-12-24 11:37 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0xdc264714f68d84cf29bc605589405e78bdbe7c9f）
- 直近24時間：1 回、推定利益 298.3192 ドル、平均ガス代 0.004989 ドル
- 速さ勝負：unknown
- 証拠の取引：0x000f8a84041dc4ce7b6931ed2d02b56fe33e6b6def4e1bf1d72e4fe79576b68c
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

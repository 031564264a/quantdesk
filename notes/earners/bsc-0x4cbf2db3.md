# bsc 0x4cbf2db3838341becb185892c3af576dc04e2498（scout: ds_scout_dex_swap_bnb、2026-12-24 06:34 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x2f68417a18da681589f4ea64b9cc9839209acff7）
- 直近24時間：1 回、推定利益 2.3702 ドル、平均ガス代 0.052482 ドル
- 速さ勝負：unknown
- 証拠の取引：0x1f297d9a0512fdb64578a7521189d617063a60a6b9f6d32b39fdfa516f5b32a7
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

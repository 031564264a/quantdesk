# polygon 0xa936c0452cd3f6e711be59a894b7b878775d22f1（scout: ds_scout_dex_swap_polygon、2026-12-20 21:15 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 12.5951 ドル、平均ガス代 0.0248 ドル
- 速さ勝負：unknown
- 証拠の取引：0xf21c00a591babeac9d4eeddf319f1ca33209b8d3954616fc9950d19b5641ca41
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

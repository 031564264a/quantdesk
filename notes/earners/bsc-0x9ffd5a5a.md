# bsc 0x9ffd5a5a376d7475f6ebc031962fa78504c3c2c9（scout: ds_scout_dex_swap_bnb、2026-12-23 02:15 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x9ffd5a5a376d7475f6ebc031962fa78504c3c2c9）
- 直近24時間：1 回、推定利益 1280.1213 ドル、平均ガス代 0.00831 ドル
- 速さ勝負：unknown
- 証拠の取引：0x23c728b7269d13890dbdd8473cb8099c090f5fd4c831b2ce599b9b77bd0c2938
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

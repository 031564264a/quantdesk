# polygon 0x3c689ae19bbad2a9343c47a2e50a753ee5cf1eac（scout: ds_scout_dex_swap_polygon、2026-12-22 12:30 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.0951 ドル、平均ガス代 0.0344 ドル
- 速さ勝負：unknown
- 証拠の取引：0x228af562afa3767439260ff91d775027ca69cca4d2aa134ca7bc196cb0eb2e00
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

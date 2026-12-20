# polygon 0x52d667f0c82741552d693431e4b8381b509831db（scout: ds_scout_dex_swap_polygon、2026-12-21 08:30 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 2812.0297 ドル、平均ガス代 0.1075 ドル
- 速さ勝負：unknown
- 証拠の取引：0x380161c0b02334788d78587f6a9f06a4f721823b86529d8236f6eb3d8e827eee
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

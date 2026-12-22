# polygon 0x4b0dda283e2c68ef89f587c68a79dc1096587232（scout: ds_scout_dex_swap_polygon、2026-12-22 10:30 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 8.5611 ドル、平均ガス代 0.0123 ドル
- 速さ勝負：unknown
- 証拠の取引：0x147fdeee561fae9ee852ed825c7bc3a73290d244d1272e76ba9b4c4b94e94cfd
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

# polygon 0xcfa6eeb7ae471f10a7d3f1fbf8750a6130b999b3（scout: ds_scout_dex_swap_polygon、2026-12-20 15:00 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 1.7643 ドル、平均ガス代 0.0138 ドル
- 速さ勝負：unknown
- 証拠の取引：0x0fdc77d84496ef2590d52fa28764272e2a154509fcf62ccaf14c0e54727a0b8e
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

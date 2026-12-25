# polygon 0x5d03a3f8151d98a1bf9de604e7552caf49034ec3（scout: ds_scout_dex_swap_polygon、2026-12-25 18:42 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.0936 ドル、平均ガス代 0.0074 ドル
- 速さ勝負：unknown
- 証拠の取引：0x41e13fb160c787b2ab63ed48af10f9f5e8c1f09513933db567b62c8ff9973990
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

# polygon 0xc2da1249c0e4d14bee871d87f3698cafe840d900（scout: ds_scout_dex_swap_polygon、2026-12-24 19:07 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 463.7924 ドル、平均ガス代 0.0314 ドル
- 速さ勝負：unknown
- 証拠の取引：0x92d799cba1bdd4ef14156c7fb128b87095f9a444683a20acde1db9638efbeec7
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

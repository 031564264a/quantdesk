# polygon 0x858f2a1698409e73de3f70ce839bc7f6f2162c51（scout: ds_scout_dex_swap_polygon、2026-12-24 06:34 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 1.4383 ドル、平均ガス代 0.0125 ドル
- 速さ勝負：unknown
- 証拠の取引：0xc7de318b3d0e3ce9b35ecc4f76cf556d89c1e5cbed5e509a946bfe0daef04318
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

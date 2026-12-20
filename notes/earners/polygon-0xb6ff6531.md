# polygon 0xb6ff6531094d36c0f5b79d85836f2805993c1653（scout: ds_scout_dex_swap_polygon、2026-12-20 17:15 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 40.2975 ドル、平均ガス代 0.0173 ドル
- 速さ勝負：unknown
- 証拠の取引：0x2fbc908c1f601078ad1e632a496ec6a9437082b379f85be062e941757847e10f
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

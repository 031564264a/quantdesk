# polygon 0x932cc17aa7a5c7cd3afcf80e41c8dbfd1ccb3f86（scout: ds_scout_dex_swap_polygon、2026-12-24 20:07 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 4.4707 ドル、平均ガス代 0.0133 ドル
- 速さ勝負：unknown
- 証拠の取引：0x2538465e5f28a6016c1f4a78322f45fb1956e00474d313decf805d7b107f7502
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

# polygon 0x231494a05be9594e5292b55b9875b1acc5b5628d（scout: ds_scout_dex_swap_polygon、2026-12-24 15:07 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.1312 ドル、平均ガス代 0.0247 ドル
- 速さ勝負：unknown
- 証拠の取引：0xf05355d08a0f92b73866e3f60ecd09b8baf33c1e8103dd5be3476e799ffb8771
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

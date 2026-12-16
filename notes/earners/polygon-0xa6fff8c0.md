# polygon 0xa6fff8c0c7d719f2f65c4658bd2b4673701f6380（scout: ds_scout_dex_swap_polygon、2026-12-16 14:30 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 3.8754 ドル、平均ガス代 0.0135 ドル
- 速さ勝負：unknown
- 証拠の取引：0x55244283b2e105fedc0edb7311359d866d1f9c9ee622d42cb580678d2464b898
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

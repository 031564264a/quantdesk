# polygon 0x1b8e404c10bddbf7ef314fb934edfafbc454100c（scout: ds_scout_dex_swap_polygon、2026-12-21 10:30 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 95.6723 ドル、平均ガス代 0.0123 ドル
- 速さ勝負：unknown
- 証拠の取引：0x1b9aca677a652bff25621354d97206305e01cec18c7b50e55fbd5140fb6f9b9f
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

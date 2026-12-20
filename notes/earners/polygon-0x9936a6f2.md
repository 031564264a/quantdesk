# polygon 0x9936a6f21b3e8d0a24f4bab40c41beb1dc4ba3b1（scout: ds_scout_dex_swap_polygon、2026-12-21 04:30 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.9778 ドル、平均ガス代 0.0131 ドル
- 速さ勝負：unknown
- 証拠の取引：0x566fa817a0f826615901a37bf40467d45383d77da996611f1b555ac409e24054
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

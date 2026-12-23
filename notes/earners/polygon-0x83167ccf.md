# polygon 0x83167ccf2477fe942e2d7b1f7842bf85cef74657（scout: ds_scout_dex_swap_polygon、2026-12-24 06:34 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 35.9808 ドル、平均ガス代 0.0204 ドル
- 速さ勝負：unknown
- 証拠の取引：0xcd69a3b26ba8dd8f186ff9ba3b7c42dd3c22a9e62a6fbc6f089a39f63e195b98
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

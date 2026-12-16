# polygon 0x6e2e7a61656961653defecb5f191e90eeac28256（scout: ds_scout_dex_swap_polygon、2026-12-16 14:30 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 23.8972 ドル、平均ガス代 0.0461 ドル
- 速さ勝負：unknown
- 証拠の取引：0x0956385148f1fd0198fc2d1922cc05c98488aa5a767746e8aaea34267b6e3c35
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

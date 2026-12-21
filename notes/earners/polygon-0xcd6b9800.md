# polygon 0xcd6b980029e6e6e0733ac8ec3e02be9410d09799（scout: ds_scout_dex_swap_polygon、2026-12-21 16:30 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 20.8049 ドル、平均ガス代 0.0283 ドル
- 速さ勝負：unknown
- 証拠の取引：0x1b15ad83d10bf4d93e5015a411d0955b1b23474ebc92e87edc2ab2259c5ba449
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

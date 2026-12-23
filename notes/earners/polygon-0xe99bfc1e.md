# polygon 0xe99bfc1e9f62fbd734d5a67c700c44ca2d1d4e04（scout: ds_scout_dex_swap_polygon、2026-12-24 06:19 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 15.8349 ドル、平均ガス代 0.0112 ドル
- 速さ勝負：unknown
- 証拠の取引：0x3fc3a67f54e5e26ed28fc1ffc12866dce02fff91fd4e7971aa8d0dd112795cbb
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

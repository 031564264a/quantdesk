# polygon 0x7d92d065a6111119e2f00e033daeb49482eb596b（scout: ds_scout_dex_swap_polygon、2026-12-24 19:07 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 10.3818 ドル、平均ガス代 0.0253 ドル
- 速さ勝負：unknown
- 証拠の取引：0x8b71ef8d46ef6bb13e505eac685c1696e2be724a3d3a73fa28a89bd680995735
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

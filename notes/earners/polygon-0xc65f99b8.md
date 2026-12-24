# polygon 0xc65f99b85f702a89736ad0f8b4fce2382ad69a18（scout: ds_scout_dex_swap_polygon、2026-12-25 01:37 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 2.8733 ドル、平均ガス代 0.0127 ドル
- 速さ勝負：unknown
- 証拠の取引：0x79bae008418d0f07154ba6ef9fffc319deddb804707720e20643cefc4640497e
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

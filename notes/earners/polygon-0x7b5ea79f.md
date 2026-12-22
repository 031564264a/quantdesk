# polygon 0x7b5ea79f6639ef1f1454a5a773802a259ab3660f（scout: ds_scout_dex_swap_polygon、2026-12-22 10:30 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 54.4871 ドル、平均ガス代 0.0177 ドル
- 速さ勝負：unknown
- 証拠の取引：0xe988a6a83666290548dc0d16cd0fc7942d18c175e6bf48bc2e0345b9ce9e7be9
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

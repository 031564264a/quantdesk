# polygon 0x7161236cdb0db0da072bf54501e72d4dcf8cdf7f（scout: ds_scout_dex_swap_polygon、2026-12-21 12:30 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 1.7962 ドル、平均ガス代 0.0128 ドル
- 速さ勝負：unknown
- 証拠の取引：0x76b161f5371c1516bbd074b737536a8cd0e51bf1736d360d04f8207ef4714529
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

# polygon 0xeda515612e098aab772eaac6d17e6a3f50ea53a9（scout: ds_scout_dex_swap_polygon、2026-12-24 17:07 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 14.7164 ドル、平均ガス代 0.0332 ドル
- 速さ勝負：unknown
- 証拠の取引：0xc8d1a247ede6ca839d2696b76eee1988d01b9a4f3771bd9c317cfffe90c5d1d5
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

# polygon 0x3be0d6a01a6ba1725863c355b3888406a44d9262（scout: ds_scout_dex_swap_polygon、2026-12-22 04:30 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 8.9715 ドル、平均ガス代 0.0267 ドル
- 速さ勝負：unknown
- 証拠の取引：0x1fc383b6240e917b53fd740e7306bca5d19ba7b276867a6fb92f68c6c7dbbc9c
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

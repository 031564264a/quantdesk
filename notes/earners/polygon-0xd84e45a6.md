# polygon 0xd84e45a6bfdf21be446501fa0493a17c18c32102（scout: ds_scout_dex_swap_polygon、2026-12-24 17:07 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.6708 ドル、平均ガス代 0.0342 ドル
- 速さ勝負：unknown
- 証拠の取引：0x52333d41f1d17f8e4cef837cb0b1abb890da6fc5eaf8b8fc4c44b481b153afa8
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

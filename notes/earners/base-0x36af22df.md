# base 0x36af22df5fd3cc170a80fbd7d4f33ecfb74b211d（scout: ds_scout_dex_swap_base、2026-12-25 02:52 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で3回以上スワップし、tx 前後の WETH+USDC 純増（実測ガス差引後）がプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.01 ドル、平均ガス代 0.0047 ドル
- 速さ勝負：unknown
- 証拠の取引：0xbd0cac0936c0759578ac98b527c3f51f52d974020a89b0fa57ae7333c4ce5c4c
- 出典：scout 単位 ds_scout_dex_swap_base の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

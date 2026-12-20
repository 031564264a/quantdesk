# base 0x90dc5fd4ba0ee975a2f521204a6a57d6a93419ce（scout: ds_scout_dex_swap_base、2026-12-21 05:45 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で3回以上スワップし、tx 前後の WETH+USDC 純増（実測ガス差引後）がプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 277.48 ドル、平均ガス代 0.0647 ドル
- 速さ勝負：unknown
- 証拠の取引：0xc32504369e7f30db1263d5cccea073d966148812144e0055b2810ca227f0f3b1
- 出典：scout 単位 ds_scout_dex_swap_base の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

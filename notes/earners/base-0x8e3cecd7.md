# base 0x8e3cecd7d219cfb5ed77f53bccfe2343b9e32bd3（scout: ds_scout_dex_swap_base、2026-12-16 14:30 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で3回以上スワップし、tx 前後の WETH+USDC 純増（実測ガス差引後）がプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 23.49 ドル、平均ガス代 0.006 ドル
- 速さ勝負：unknown
- 証拠の取引：0xc69d2a2dc33c51e875ce260a69b3360cdb2659aef66e35c7e5df661f3a237a4a
- 出典：scout 単位 ds_scout_dex_swap_base の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

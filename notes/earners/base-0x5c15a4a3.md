# base 0x5c15a4a3e3c700f1d96f03246a0003eafa8cfe57（scout: ds_scout_dex_swap_base、2026-12-24 06:34 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で3回以上スワップし、tx 前後の WETH+USDC 純増（実測ガス差引後）がプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 570.58 ドル、平均ガス代 0.0212 ドル
- 速さ勝負：unknown
- 証拠の取引：0xc28f41dee9a9e47ad026cca6fa0988f31fd79146c695894fb8b5456191bbe17e
- 出典：scout 単位 ds_scout_dex_swap_base の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

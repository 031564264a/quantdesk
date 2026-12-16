# optimism 0x0b0a950eb891906c733918f556597c2eb8ed28be（scout: ds_scout_dex_swap_optimism、2026-12-16 14:30 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：2 回、推定利益 0.0492 ドル、平均ガス代 0.001324 ドル
- 速さ勝負：unknown
- 証拠の取引：0x404ae60aa40dbb3318f66fd71a871915a008402587f591fd6e0dfd19795f8842, 0xb075c79d6cb486f4e6fd67af7c6d99ca0997d6f6f84dd7c60c349a9f4ba60fec
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

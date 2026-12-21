# bsc 0x0ba050d72fd1f7c773afd595b189a2f510bc4780（scout: ds_scout_dex_swap_bnb、2026-12-22 00:15 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0xdc264714f68d84cf29bc605589405e78bdbe7c9f）
- 直近24時間：1 回、推定利益 10.1651 ドル、平均ガス代 0.006829 ドル
- 速さ勝負：unknown
- 証拠の取引：0x71fc77152c48a1c7dea0d12240823f7da575857df2dd9505972e0dc2836f9a12
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

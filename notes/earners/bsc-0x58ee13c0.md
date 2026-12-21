# bsc 0x58ee13c09c2bb6d8d446b37c75f25b0d117a53ac（scout: ds_scout_dex_swap_bnb、2026-12-21 14:15 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x58ee13c09c2bb6d8d446b37c75f25b0d117a53ac）
- 直近24時間：1 回、推定利益 0.6211 ドル、平均ガス代 0.042469 ドル
- 速さ勝負：unknown
- 証拠の取引：0xb5fcdde5d13b9fcf2a2bb2be83109fceb9fd7e02c18a9088dbe24e912537e69a
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

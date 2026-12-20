# bsc 0xcb3a627bd2e3e93f5ad02c07634ab1b685b28807（scout: ds_scout_dex_swap_bnb、2026-12-21 00:15 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x5994814f2c4040b863a0125a45de152a8c2a4dec）
- 直近24時間：2 回、推定利益 643.491 ドル、平均ガス代 0.050715 ドル
- 速さ勝負：unknown
- 証拠の取引：0x7e5f3cb7045d21d119d1a4dfe6231791a1cb0191002468b4fcad7dc2b34c33b9, 0x8b43f1ee96699f88ee0f946883da4b85277553949118272a76f67bce4fa4e0f0
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

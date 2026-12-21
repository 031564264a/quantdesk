# bsc 0x97a4a40ce736bb45bddfe7456285a1800bc95121（scout: ds_scout_dex_swap_bnb、2026-12-21 10:15 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x2f68417a18da681589f4ea64b9cc9839209acff7）
- 直近24時間：1 回、推定利益 1.3306 ドル、平均ガス代 0.081345 ドル
- 速さ勝負：unknown
- 証拠の取引：0xc6ffab8246f463afad7e5f291442bbd34aee7e60a8d1ae1541fd49cb82c1361e
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

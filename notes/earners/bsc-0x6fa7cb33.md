# bsc 0x6fa7cb3361785e2c361c103d5f56b3513bf4ad34（scout: ds_scout_dex_swap_bnb、2026-12-24 21:52 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0xb5970a93ae4211466e17b81c56c6bb7c1c39098c）
- 直近24時間：1 回、推定利益 118.4181 ドル、平均ガス代 0.093082 ドル
- 速さ勝負：unknown
- 証拠の取引：0x53464f0f3c991f1b52e4dc304d8ba98753726ff20ed3d05dc45c0d476096cbd0
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

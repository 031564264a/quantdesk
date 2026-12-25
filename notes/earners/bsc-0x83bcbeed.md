# bsc 0x83bcbeed0a8dec8e06c6ae1fdb816f23d60e2c8d（scout: ds_scout_dex_swap_bnb、2026-12-25 09:04 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x6131b5fae19ea4f9d964eac0408e4408b66337b5）
- 直近24時間：1 回、推定利益 895.0171 ドル、平均ガス代 0.059027 ドル
- 速さ勝負：unknown
- 証拠の取引：0xd0e1340bf44630d911010b49d4e027226c129e6baa43a62a79e0bf67345029c9
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

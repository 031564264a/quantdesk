# bsc 0x6cd157d84f82005e1e3d458fcd9e07a13694eadc（scout: ds_scout_dex_swap_bnb、2026-12-25 08:08 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0xb300000b72deaeb607a12d5f54773d1c19c7028d）
- 直近24時間：1 回、推定利益 6.4213 ドル、平均ガス代 0.036972 ドル
- 速さ勝負：unknown
- 証拠の取引：0xba9b88dddc072cf2c3fd255711718f091a8465d7fe0cc6f7a1e750f4953769f9
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

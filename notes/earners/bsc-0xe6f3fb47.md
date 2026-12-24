# bsc 0xe6f3fb47918da3f5909e82e0e185827da34e9f7f（scout: ds_scout_dex_swap_bnb、2026-12-25 06:22 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0xb300000b72deaeb607a12d5f54773d1c19c7028d）
- 直近24時間：1 回、推定利益 2.9108 ドル、平均ガス代 0.018275 ドル
- 速さ勝負：unknown
- 証拠の取引：0x8bb23a04ec8707a6149f74784718630c5935b28724817e86f18c45222303eecb
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

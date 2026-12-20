# bsc 0x50bcc9ece2143c11f2fb4add963b624c94b4ab8b（scout: ds_scout_dex_swap_bnb、2026-12-20 12:45 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x07964f135f276412b3182a3b2407b8dd45000000）
- 直近24時間：1 回、推定利益 2.9204 ドル、平均ガス代 0.013166 ドル
- 速さ勝負：unknown
- 証拠の取引：0x2c74661f0d454200d54a22d8d115a8fc730a0c5ab5d759996865c0e5c420dd86
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

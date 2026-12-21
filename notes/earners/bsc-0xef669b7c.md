# bsc 0xef669b7c021853c091b5ef77068594ff081f987e（scout: ds_scout_dex_swap_bnb、2026-12-22 08:15 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x6a000f20005980200259b80c5102003040001068）
- 直近24時間：1 回、推定利益 5.0552 ドル、平均ガス代 0.019271 ドル
- 速さ勝負：unknown
- 証拠の取引：0xfaac7c28efabeb560f1a19a9a222630f964ad45bde248964184b7f6243c5d89c
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

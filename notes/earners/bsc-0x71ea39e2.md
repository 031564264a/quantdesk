# bsc 0x71ea39e2097c05a5e47986008ee163d221611760（scout: ds_scout_dex_swap_bnb、2026-12-23 19:34 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x1a1ec25dc08e98e5e93f1104b5e5cdd298707d31）
- 直近24時間：1 回、推定利益 8.4093 ドル、平均ガス代 0.014369 ドル
- 速さ勝負：unknown
- 証拠の取引：0xb2ff9c4f8da96ba69ce0164ce04ad55b4118b33e3b440a2b635ab94f3341e7f8
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

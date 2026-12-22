# bsc 0x1aba705781da26d8a96034ec200dda7321b4155d（scout: ds_scout_dex_swap_bnb、2026-12-22 10:15 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x02e5be68d46dac0b524905bff209cf47ee6db2a9）
- 直近24時間：1 回、推定利益 33.1074 ドル、平均ガス代 0.005385 ドル
- 速さ勝負：unknown
- 証拠の取引：0xc7124697245ad83a310de812a17474949b5103785de21a1d3b0d3984d7a270c7
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

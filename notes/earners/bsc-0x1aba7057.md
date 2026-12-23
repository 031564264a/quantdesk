# bsc 0x1aba705781da26d8a96034ec200dda7321b4155d（scout: ds_scout_dex_swap_bnb、2026-12-24 06:19 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x02e5be68d46dac0b524905bff209cf47ee6db2a9）
- 直近24時間：1 回、推定利益 23.0414 ドル、平均ガス代 0.006712 ドル
- 速さ勝負：unknown
- 証拠の取引：0xf6239d82328a0a857cdb51b1d23075c48806ea157708641ee920921447b89872
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

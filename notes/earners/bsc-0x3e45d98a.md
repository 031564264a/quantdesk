# bsc 0x3e45d98a73ec8d792d8aeb9fa2f107264dc617de（scout: ds_scout_dex_swap_bnb、2026-12-23 13:19 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0xc93e5fa97d12fe9c9abe78c968bb9cf52ae868d4）
- 直近24時間：1 回、推定利益 0.007 ドル、平均ガス代 0.012905 ドル
- 速さ勝負：unknown
- 証拠の取引：0xcf42be4dcb0729d0a320c5e5a21d5270b3b02ae9499e30feb968eaf2ea683dde
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

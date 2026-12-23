# bsc 0xdd997f92aa4820399e483dee34ad6f537c6df401（scout: ds_scout_dex_swap_bnb、2026-12-23 15:34 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x5994814f2c4040b863a0125a45de152a8c2a4dec）
- 直近24時間：3 回、推定利益 88.1145 ドル、平均ガス代 0.020319 ドル
- 速さ勝負：unknown
- 証拠の取引：0x89aa9719893b98cef00fda68f3c36dda0b882d3833783f7e4db81db8f7a349f5, 0x8dee827cbdeb59e8c272868734f05e102e5c221a2dd770e48d65896316c48e5b, 0x7e584d06bea3756b95d75944ebe5d5a9d3b30d8c59b18d163712e04cc33e5903
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

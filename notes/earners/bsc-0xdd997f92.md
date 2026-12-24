# bsc 0xdd997f92aa4820399e483dee34ad6f537c6df401（scout: ds_scout_dex_swap_bnb、2026-12-24 16:52 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x5994814f2c4040b863a0125a45de152a8c2a4dec）
- 直近24時間：1 回、推定利益 118.9326 ドル、平均ガス代 0.01236 ドル
- 速さ勝負：unknown
- 証拠の取引：0x56eff7f463fec42156a5d61bc64032b71e303f711cc3a184d7561a58d658af94
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

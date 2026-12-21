# bsc 0x8f683fec8ef3f371005e12f7a5d18be69f65273f（scout: ds_scout_dex_swap_bnb、2026-12-21 22:15 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x5994814f2c4040b863a0125a45de152a8c2a4dec）
- 直近24時間：1 回、推定利益 100.713 ドル、平均ガス代 0.016159 ドル
- 速さ勝負：unknown
- 証拠の取引：0xe7b11606b99fde57becf4363a1913b1cddd1aff063a84378fdd0b2eb5b9790ee
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

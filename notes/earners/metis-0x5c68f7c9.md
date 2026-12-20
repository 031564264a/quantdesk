# metis 0x5c68f7c92fc19d328b2a0fd7e8ae25e3924660d4（scout: ds_scout_liq_aave_alt、2026-12-20 12:30 JST 更新）

- 手口：清算(LiquidationCall)を繰り返す liquidator。利益＝担保受取量×llama 実価格−債務返済量×同実価格−実測ガス（receipt の gasUsed×effectiveGasPrice）（呼び出し先 0x5c68f7c92fc19d328b2a0fd7e8ae25e3924660d4）
- 直近24時間：2 回、推定利益 -0.059 ドル、平均ガス代 0.057111 ドル
- 速さ勝負：unknown
- 証拠の取引：0x07b8e3276378154f382d240e628da22babb53ac5e955d01ec128e41a49daf212, 0x3adff868db8c9e33f64728d64a8712b99601e82266a54094faa063da8d7c2375
- 出典：scout 単位 ds_scout_liq_aave_alt の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

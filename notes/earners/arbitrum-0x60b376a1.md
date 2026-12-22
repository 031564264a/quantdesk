# arbitrum 0x60b376a1b0bad9183d5f35940fd524e386bc5200（scout: ds_scout_liq_aave_alt、2026-12-23 06:31 JST 更新）

- 手口：清算(LiquidationCall)を繰り返す liquidator。利益＝担保受取量×llama 実価格−債務返済量×同実価格−実測ガス（receipt の gasUsed×effectiveGasPrice）（呼び出し先 0x8ad1ae9d97c79aa68a0a151e83ff3942f68f86c1）
- 直近24時間：2 回、推定利益 310.2994 ドル、平均ガス代 0.058697 ドル
- 速さ勝負：unknown
- 証拠の取引：0x5d1b085d63127f6e33d18e7aa02535f4e3cf7ce668b0a8d4903ea816ee801b79, 0xa3582d6c2c1a8489cc6562c9891190340f72bf994d46106a254fab2d15e36d83
- 出典：scout 単位 ds_scout_liq_aave_alt の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

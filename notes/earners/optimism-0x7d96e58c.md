# optimism 0x7d96e58cef2cf359f8ed9bb4a650a5df0fee0df2（scout: ds_scout_liq_aave_alt、2026-12-22 23:45 JST 更新）

- 手口：清算(LiquidationCall)を繰り返す liquidator。利益＝担保受取量×llama 実価格−債務返済量×同実価格−実測ガス（receipt の gasUsed×effectiveGasPrice）（呼び出し先 0x7d96e58cef2cf359f8ed9bb4a650a5df0fee0df2）
- 直近24時間：4 回、推定利益 0.0 ドル、平均ガス代 1e-06 ドル
- 速さ勝負：unknown
- 証拠の取引：0x0af49ef58d5eade4c267197ed7bd754713fd739b2d1a3a0eacaf4e485ffec461, 0xfb1620d387f00e5db13d98ffbeca6e8a6922b135faddb134cb2c8b1484c97d42
- 出典：scout 単位 ds_scout_liq_aave_alt の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

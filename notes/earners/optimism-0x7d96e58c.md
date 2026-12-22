# optimism 0x7d96e58cef2cf359f8ed9bb4a650a5df0fee0df2（scout: ds_scout_liq_aave_alt、2026-12-23 03:45 JST 更新）

- 手口：清算(LiquidationCall)を繰り返す liquidator。利益＝担保受取量×llama 実価格−債務返済量×同実価格−実測ガス（receipt の gasUsed×effectiveGasPrice）（呼び出し先 0x7d96e58cef2cf359f8ed9bb4a650a5df0fee0df2）
- 直近24時間：2 回、推定利益 0.0 ドル、平均ガス代 2e-06 ドル
- 速さ勝負：unknown
- 証拠の取引：0xf4d02508d1fa3e403d5bdcfebcff9af895448cee10a384adcef4b817188c22d0, 0x9817af237720e385868844ed3dae5fc536d3b89bbb5d0d174e56e0e9774daf9c
- 出典：scout 単位 ds_scout_liq_aave_alt の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

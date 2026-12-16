# arbitrum 0x09a99a9d1951f0cfa59567be047f9bca6489297e（scout: ds_scout_liq_aave_alt、2026-12-16 14:30 JST 更新）

- 手口：清算(LiquidationCall)を繰り返す liquidator。利益＝担保受取量×llama 実価格−債務返済量×同実価格−実測ガス（receipt の gasUsed×effectiveGasPrice）（呼び出し先 0x6f8322544c2552afe561a3a6b80a2e5cfb5ff47a）
- 直近24時間：1 回、推定利益 1.0014 ドル、平均ガス代 0.086183 ドル
- 速さ勝負：unknown
- 証拠の取引：0xc61c0e6954f4f4fbf638a0ca962117fc3c07215ddadb5618cba3587fe56b570b
- 出典：scout 単位 ds_scout_liq_aave_alt の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

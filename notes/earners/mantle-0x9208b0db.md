# mantle 0x9208b0dba0d1658c1aaa0ca88df8e7183ed5473d（scout: ds_scout_liq_aave_alt、2026-12-21 17:45 JST 更新）

- 手口：清算(LiquidationCall)を繰り返す liquidator。利益＝担保受取量×llama 実価格−債務返済量×同実価格−実測ガス（receipt の gasUsed×effectiveGasPrice）（呼び出し先 0x9208b0dba0d1658c1aaa0ca88df8e7183ed5473d）
- 直近24時間：30 回、推定利益 -0.9147 ドル、平均ガス代 0.037179 ドル
- 速さ勝負：unknown
- 証拠の取引：0x0da5d6827cfe8875582d242f80ad505a5ef7eea08b54c25d6eb84b8236d961e9, 0x1578c19c74219808674c56a6ca6b75fbcc069e6064dfb5993706e01b383ef397
- 出典：scout 単位 ds_scout_liq_aave_alt の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

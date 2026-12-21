# mantle 0x5d521b4fdaf119fecfdf5b89cdff04c471b5fd88（scout: ds_scout_liq_aave_alt、2026-12-21 21:45 JST 更新）

- 手口：清算(LiquidationCall)を繰り返す liquidator。利益＝担保受取量×llama 実価格−債務返済量×同実価格−実測ガス（receipt の gasUsed×effectiveGasPrice）（呼び出し先 0x5d521b4fdaf119fecfdf5b89cdff04c471b5fd88）
- 直近24時間：2 回、推定利益 -0.0284 ドル、平均ガス代 0.02229 ドル
- 速さ勝負：unknown
- 証拠の取引：0xc7a061c21eda1830d195e4ef9de1147c6f00fc7a68ba4d24a987ac2a9240a891, 0x7c11ee9ebc5dfa292fd4576488d07c98394d18c5f2824be69ea856347f180284
- 出典：scout 単位 ds_scout_liq_aave_alt の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

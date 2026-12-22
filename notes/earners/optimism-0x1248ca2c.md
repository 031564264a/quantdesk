# optimism 0x1248ca2c6a447ecd451088177038e92d54cf5cc6（scout: ds_scout_leftover_liq、2026-12-22 09:45 JST 更新）

- 手口：Compound 互換の清算（LiquidateBorrow）。利益＝担保受取量（seizeTokens×exchangeRateStored）×llama 実価格−債務返済量×同実価格−実測ガス（呼び出し先 0x5d05c14d71909f4fe03e13d486cca2011148fc44）
- 直近24時間：2 回、推定利益 0.004 ドル、平均ガス代 0.000781 ドル
- 速さ勝負：unknown
- 証拠の取引：0xa70ecfb7c5656dbfbae45979369d6081110c46a2f06c5997ad849e8cf8d1d474, 0x86efb5adbdbbf8af5e0720b4842078c1b0b303cb1be67f60f4c91b7f615301e7
- 出典：scout 単位 ds_scout_leftover_liq の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

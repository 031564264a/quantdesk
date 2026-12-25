# mantle 0xd8e0c21c085e08c2debd27c6011d70aad16a9a47（scout: ds_scout_liq_minor_l2、2026-12-26 02:54 JST 更新）

- 手口：清算(LiquidationCall/LiquidateBorrow)を繰り返す清算人。利益＝清算人宛 ERC20 純増（llama 実価格・小数桁）−実測ガス。価格/ガス欠損は評価不能に分離。（呼び出し先 0xda4533bd9a9bea5fb689b2a4d70e40e56eb792c4）
- 直近24時間：1 回、推定利益 -0.0131 ドル、平均ガス代 0.017816 ドル
- 速さ勝負：unknown
- 証拠の取引：0x131c8f2cd853aaa8526089a2b0334deed42b5556c29bc747f44c6800abfe5505
- 出典：scout 単位 ds_scout_liq_minor_l2 の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

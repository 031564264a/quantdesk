# mantle 0x4dde0002ec71e8c7d0cbc51b5e8c1adcaedfbe2a（scout: ds_scout_liq_minor_l2、2026-12-25 09:04 JST 更新）

- 手口：清算(LiquidationCall/LiquidateBorrow)を繰り返す清算人。利益＝清算人宛 ERC20 純増（llama 実価格・小数桁）−実測ガス。価格/ガス欠損は評価不能に分離。（呼び出し先 0x4783a04044ac62cfce6605e6ad4a791fdcd964fd）
- 直近24時間：1 回、推定利益 0.006 ドル、平均ガス代 0.013887 ドル
- 速さ勝負：unknown
- 証拠の取引：0x5539880f968caf234160d537cf54a84a43eeadaf2630398b2ee9146661760127
- 出典：scout 単位 ds_scout_liq_minor_l2 の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

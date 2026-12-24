# mode 0xac775f18329fbd3cb1424aa5ea615120b6caa288（scout: ds_scout_liq_minor_l2、2026-12-24 11:52 JST 更新）

- 手口：清算(LiquidationCall/LiquidateBorrow)を繰り返す清算人。利益＝清算人宛 ERC20 純増（llama 実価格・小数桁）−実測ガス。価格/ガス欠損は評価不能に分離。（呼び出し先 0xe4089b64ca15075781e8a73368d5326406204a69）
- 直近24時間：5 回、推定利益 0.0037 ドル、平均ガス代 2e-06 ドル
- 速さ勝負：unknown
- 証拠の取引：0x28e8c27556f986931d4e0bce0b7afcf91eedcb282fc6683f36b37d2919a19151, 0x6f70c8f1da38ee959fe7fdc617da7964f4838d0333ee7161b1fe4dca4e905d2d, 0xceceb6b2c481efbfbdd20adc19bc554c768808c43a6e11ecc439938f69b9742b
- 出典：scout 単位 ds_scout_liq_minor_l2 の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

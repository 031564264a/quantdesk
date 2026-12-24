# mode 0xac775f18329fbd3cb1424aa5ea615120b6caa288（scout: ds_scout_liq_minor_l2、2026-12-24 15:07 JST 更新）

- 手口：清算(LiquidationCall/LiquidateBorrow)を繰り返す清算人。利益＝清算人宛 ERC20 純増（llama 実価格・小数桁）−実測ガス。価格/ガス欠損は評価不能に分離。（呼び出し先 0xe4089b64ca15075781e8a73368d5326406204a69）
- 直近24時間：2 回、推定利益 0.0004 ドル、平均ガス代 1e-06 ドル
- 速さ勝負：unknown
- 証拠の取引：0x8b9d61c2de608796be87c90db5753f92ca24f55e45a2a9ebaa884b08c3190db4, 0x201c4ad52889a1dbd3493455f66cbee771735963a99687806b3b87754504f2af
- 出典：scout 単位 ds_scout_liq_minor_l2 の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

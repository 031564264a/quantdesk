# zksync 0x3835f15d3139ad43456c663f7caac6e8ffe4e22e（scout: ds_scout_liq_minor_l2、2026-12-24 06:04 JST 更新）

- 手口：清算(LiquidationCall/LiquidateBorrow)を繰り返す清算人。利益＝清算人宛 ERC20 純増（llama 実価格・小数桁）−実測ガス。価格/ガス欠損は評価不能に分離。（呼び出し先 0xdb17a3d58bef41783a1fb885be65f324d263bcc2）
- 直近24時間：3 回、推定利益 -0.2964 ドル、平均ガス代 0.049374 ドル
- 速さ勝負：unknown
- 証拠の取引：0xd9ececfea1da2808911201e80a34c036dee41b4dad07b8a7362379b0764c6cf1, 0xe1fbbb10a9690555f6ac58ae430b91bced47fec7c391a666299d1e0c1cd01fe0, 0xcee13c7641316cbed61f106561f7733d00716e49b542a2196c9612c9b9371873
- 出典：scout 単位 ds_scout_liq_minor_l2 の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

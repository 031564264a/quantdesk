# mantle 0x4dde0002ec71e8c7d0cbc51b5e8c1adcaedfbe2a（scout: ds_scout_liq_aave_wide、2026-12-25 13:14 JST 更新）

- 手口：Aave v3 互換の清算（LiquidationCall）を実行。利益＝receipt の送信者宛 ERC20 純増×実価格−実測ガス（呼び出し先 0x4783a04044ac62cfce6605e6ad4a791fdcd964fd）
- 直近24時間：86 回、推定利益 -2.86968 ドル、平均ガス代 0.033214 ドル
- 速さ勝負：unknown
- 証拠の取引：0x63b9d7f98d507ada1e36b9888b189329f659997b46a88c36291053a7c4ac93d2, 0x87329a9abcadff15bca60bc533095e36804c429d0f11b19997ef16b32fe148b6
- 出典：scout 単位 ds_scout_liq_aave_wide の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

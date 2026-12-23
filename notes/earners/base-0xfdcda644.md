# base 0xfdcda644b074f656be68567ebf4100c6b3aac0de（scout: ds_scout_liq_topic_base、2026-12-24 06:19 JST 更新）

- 手口：清算(Compound系LiquidateBorrow)を繰り返す清算者。利益＝Aave 型はliquidatedCollateralAmount×llama 価格−debtToCover×同価格、それ以外は receipt のERC20 実 Transfer 純増×価格。いずれも実測ガス(USD)を控除（呼び出し先 0xb03db89c78a724f131b4e412bf32b21a1826d4e9）
- 直近24時間：50 回、推定利益 -0.5776 ドル、平均ガス代 0.011552 ドル
- 速さ勝負：unknown
- 証拠の取引：0x1df94032083b9752bc9db1c47d87088a29319d3e95625cae866334f9dd3bf71e
- 出典：scout 単位 ds_scout_liq_topic_base の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

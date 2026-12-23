# base 0xe4506a5cd0c63f4ca5549dfcf9b63a27a79d0d12（scout: ds_scout_liq_topic_base、2026-12-23 20:34 JST 更新）

- 手口：清算(Compound系LiquidateBorrow)を繰り返す清算者。利益＝Aave 型はliquidatedCollateralAmount×llama 価格−debtToCover×同価格、それ以外は receipt のERC20 実 Transfer 純増×価格。いずれも実測ガス(USD)を控除（呼び出し先 0xc1a7804726bcf18faa4ee05aed45762a3d992176）
- 直近24時間：50 回、推定利益 -0.9719 ドル、平均ガス代 0.019439 ドル
- 速さ勝負：unknown
- 証拠の取引：0x608a802c8437fe0da71101f00298e375241bb71ed936ed0632aedeea9e345418
- 出典：scout 単位 ds_scout_liq_topic_base の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

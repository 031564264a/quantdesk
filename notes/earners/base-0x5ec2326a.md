# base 0x5ec2326a249e712af02752fd8206c4c6ae097981（scout: ds_scout_liq_topic_base、2026-12-23 12:04 JST 更新）

- 手口：清算(MorphoLiquidate)を繰り返す清算者。利益＝Aave 型はliquidatedCollateralAmount×llama 価格−debtToCover×同価格、それ以外は receipt のERC20 実 Transfer 純増×価格。いずれも実測ガス(USD)を控除（呼び出し先 0x5dca64f3495cf6ba7742ef972615f9a506eac8ac）
- 直近24時間：50 回、推定利益 536.7213 ドル、平均ガス代 2.800578 ドル
- 速さ勝負：unknown
- 証拠の取引：0x4a571ce40df5c526fa0538ff239b261923015c0c3e29cc07a25c8478e18af753
- 出典：scout 単位 ds_scout_liq_topic_base の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

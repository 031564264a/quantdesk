# optimism 0x1e6e53480c5e850ab78d349e5adfc4928ea3e2a1（scout: ds_scout_leftover_cfork、2026-12-23 14:49 JST 更新）

- 手口：LiquidateBorrow（Compound v2 フォーク）を繰り返す清算人。利益=清算人宛 ERC20 純増×llama 実価格−実測ガス（receipt の gasUsed×effectiveGasPrice）（呼び出し先 0x8e1e582879cb8bac6283368e8ede458b63f499a5）
- 直近24時間：22 回、推定利益 -0.9371 ドル、平均ガス代 0.04215 ドル
- 速さ勝負：unknown
- 証拠の取引：0x5744e3a9c844056d4cd26d9c3389c0c571c7f056d73e2aae9b7b6fe89bba5615
- 出典：scout 単位 ds_scout_leftover_cfork の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

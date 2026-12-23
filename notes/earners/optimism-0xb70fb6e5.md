# optimism 0xb70fb6e5002cec11062042376a67cbf213aec1c4（scout: ds_scout_leftover_cfork、2026-12-23 14:49 JST 更新）

- 手口：LiquidateBorrow（Compound v2 フォーク）を繰り返す清算人。利益=清算人宛 ERC20 純増×llama 実価格−実測ガス（receipt の gasUsed×effectiveGasPrice）（呼び出し先 0x811cd5cb4cc43f44600cfa5ee3f37a402c82aec2）
- 直近24時間：22 回、推定利益 -0.03 ドル、平均ガス代 0.001363 ドル
- 速さ勝負：unknown
- 証拠の取引：0x6277bc4d6b36b007e3489e82476d6e6b2a88d7cfbc6487d05b674f49149b1efc
- 出典：scout 単位 ds_scout_leftover_cfork の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

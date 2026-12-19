# optimism 0x551c92e9ffc4f3120f139533a8dcadd05fa8cb7d（scout: ds_scout_leftover_cfork、2026-12-20 00:05 JST 更新）

- 手口：LiquidateBorrow（Compound v2 フォーク）を繰り返す清算人。利益=清算人宛 ERC20 純増×llama 実価格−実測ガス（receipt の gasUsed×effectiveGasPrice）（呼び出し先 0x8e08617b0d66359d73aa11e11017834c29155525）
- 直近24時間：324 回、推定利益 0.0012 ドル、平均ガス代 3e-06 ドル
- 速さ勝負：unknown
- 証拠の取引：0x4c22cde042e884e716dac038d0fc49a3d1bc751d18e0d9c91b8ba2c0297cfcaf, 0x42087668eb1068435295a5acf57631f19ce55853937470ade604216c6eae4bcf, 0xcac177b3334be52476094b63015cab72e6c42ea22243bedf0a90227bc23f7a5b
- 出典：scout 単位 ds_scout_leftover_cfork の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

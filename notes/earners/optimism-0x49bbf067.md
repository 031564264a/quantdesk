# optimism 0x49bbf06779fa1f45575b32703450043284755d26（scout: ds_scout_leftover_cfork、2026-12-26 03:39 JST 更新）

- 手口：LiquidateBorrow（Compound v2 フォーク）を繰り返す清算人。利益=清算人宛 ERC20 純増×llama 実価格−実測ガス（receipt の gasUsed×effectiveGasPrice）（呼び出し先 0x8e08617b0d66359d73aa11e11017834c29155525）
- 直近24時間：43 回、推定利益 -0.0205 ドル、平均ガス代 0.000476 ドル
- 速さ勝負：unknown
- 証拠の取引：0x69f9b5d7d3fb134ea78627e37717a667c370ba58c7189485198bf5ad58d279f0, 0x9f8ccc6d9f629816277dd70e781887cddcbb7163ed1e22804aa245e7d79c4375
- 出典：scout 単位 ds_scout_leftover_cfork の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

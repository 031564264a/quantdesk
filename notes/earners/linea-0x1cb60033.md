# linea 0x1cb60033f61e4fc171c963f0d2d3f63ece24319c（scout: ds_scout_forensics_linea、2026-12-23 05:01 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0xac9650d8 → 呼び出し先 0x1cb60033f61e4fc171c963f0d2d3f63ece24319c。実測 5 件・窓 60 ブロック（約 7.7 分）の標本（呼び出し先 0x1cb60033f61e4fc171c963f0d2d3f63ece24319c）
- 直近24時間：938 回、推定利益 301.8131 ドル、平均ガス代 0.020278 ドル
- 速さ勝負：unknown
- 証拠の取引：0x89c963d2940d0840047d4a6a5a982a763afac0dec33f909ae9fd9bfc7523fedf, 0xaccc2db4e373afce8b0cd30c108d08a6b7417fa5c91bea908271162edd2f8094, 0x5d4cb3d54f71bf947dac0a5fe9ff88dce231bbc80fb88f87663f39005851674c, 0x58b9b78c6237de6b37025be368fd3c338c95eacf26531e346ed7471c54be2ba4, 0x427c3ff2428e28514b6270eec20ca9cfaa4844a1f51575b987234af0c14fb55c
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

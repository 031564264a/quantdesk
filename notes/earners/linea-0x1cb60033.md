# linea 0x1cb60033f61e4fc171c963f0d2d3f63ece24319c（scout: ds_scout_forensics_linea、2026-12-23 00:18 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0xac9650d8 → 呼び出し先 0x1cb60033f61e4fc171c963f0d2d3f63ece24319c。実測 4 件・窓 60 ブロック（約 10.5 分）の標本（呼び出し先 0x1cb60033f61e4fc171c963f0d2d3f63ece24319c）
- 直近24時間：549 回、推定利益 208.3799 ドル、平均ガス代 0.051313 ドル
- 速さ勝負：unknown
- 証拠の取引：0x3890b5dced8839091aa933d1fab19c99aa6788b403b83ed881ed2bccdd6e4081, 0x0f006f00cc193eff2aa5ac3f50383b2f3a05f0080657e3822cbe75fac9772041, 0x6331b90325fcd8703e626ee34c9a1aaf6b3ca2e0c0c79db36f7febf748422ad6, 0xd2c7fe50f2a8e2262e2e91598efc1d8b1f19f2ef15d3f0306376feaee64663fb
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

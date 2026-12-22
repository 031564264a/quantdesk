# linea 0x1cb60033f61e4fc171c963f0d2d3f63ece24319c（scout: ds_scout_forensics_linea、2026-12-22 18:30 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0xac9650d8 → 呼び出し先 0x1cb60033f61e4fc171c963f0d2d3f63ece24319c。実測 2 件・窓 25 ブロック（約 2.5 分）の標本（呼び出し先 0x1cb60033f61e4fc171c963f0d2d3f63ece24319c）
- 直近24時間：1144 回、推定利益 429.0247 ドル、平均ガス代 0.020397 ドル
- 速さ勝負：unknown
- 証拠の取引：0x0c7fe311520433fbc400b4ecbdcd207871f85637ccb15c16e16159972dd362f7, 0x6f9a70c08c46e278a86c0add0bb561af852502c6f40cc9fa8d8c3186b7530ba9
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

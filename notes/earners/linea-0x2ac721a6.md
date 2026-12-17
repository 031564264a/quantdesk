# linea 0x2ac721a69082d753db54e3229d82df7619fd1a03（scout: ds_scout_forensics_linea、2026-12-17 11:30 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x00000000 → 呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03。実測 2 件・窓 57 ブロック（約 9.4 分）の標本（呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03）
- 直近24時間：308 回、推定利益 6.4799 ドル、平均ガス代 0.017612 ドル
- 速さ勝負：unknown
- 証拠の取引：0x70ca9952269fa32b044f3b1e14051af6d2c3d4c8a04808383ff11010bfe99e30, 0x510e6592a1e23969e15dc2ef69501fd04eb7d9a5312280a2297cfb87487e40a6
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

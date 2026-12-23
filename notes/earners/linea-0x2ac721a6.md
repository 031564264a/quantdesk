# linea 0x2ac721a69082d753db54e3229d82df7619fd1a03（scout: ds_scout_forensics_linea、2026-12-23 09:04 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x00000000 → 呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03。実測 2 件・窓 60 ブロック（約 12.3 分）の標本（呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03）
- 直近24時間：235 回、推定利益 3.8316 ドル、平均ガス代 0.013622 ドル
- 速さ勝負：unknown
- 証拠の取引：0x786d79dfe6c37984b44233c556a07f9e49eea85273ddc87b261510ce39b4615e, 0xb1cee5286b50ab1483cb8cbd7b583e4c7dd2b7c152c6f46b88e54bdc76e14dd1
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

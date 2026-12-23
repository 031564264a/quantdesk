# linea 0xc29ec2ba2a18d7e3a88574864be3af0cacf92614（scout: ds_scout_forensics_linea、2026-12-24 06:34 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x2f139e4f → 呼び出し先 0xc29ec2ba2a18d7e3a88574864be3af0cacf92614。実測 3 件・窓 60 ブロック（約 8.2 分）の標本（呼び出し先 0xc29ec2ba2a18d7e3a88574864be3af0cacf92614）
- 直近24時間：524 回、推定利益 21.2919 ドル、平均ガス代 0.047921 ドル
- 速さ勝負：unknown
- 証拠の取引：0x679a429f17bfa0df7d17d440548df99a442d0775aeb395e60b0477db3819a5f9, 0x6577a6ba650173c90940ec30cde2cee5c88d8073fd1c45cc46619e965edfdc60, 0xc4fc6e709f22190ad88c5a571144b2e843b1bea8e5ba7194cb9d83834060802b
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

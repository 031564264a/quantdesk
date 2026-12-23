# linea 0x2ac721a69082d753db54e3229d82df7619fd1a03（scout: ds_scout_forensics_linea、2026-12-23 11:04 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x00000000 → 呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03。実測 2 件・窓 60 ブロック（約 16.2 分）の標本（呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03）
- 直近24時間：178 回、推定利益 425.828 ドル、平均ガス代 0.01656 ドル
- 速さ勝負：unknown
- 証拠の取引：0xcaf31b7ad9fff2566523d8a5d48cb54bb1b668ca40b28900d3954096248c8604, 0x8ccfff032776c2141d3ca5957272716a0df8c9f9561c8dd6524f740173805460
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

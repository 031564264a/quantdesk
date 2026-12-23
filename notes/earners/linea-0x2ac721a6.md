# linea 0x2ac721a69082d753db54e3229d82df7619fd1a03（scout: ds_scout_forensics_linea、2026-12-24 06:49 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x00000000 → 呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03。実測 3 件・窓 60 ブロック（約 8.2 分）の標本（呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03）
- 直近24時間：524 回、推定利益 6.7513 ドル、平均ガス代 0.010836 ドル
- 速さ勝負：unknown
- 証拠の取引：0x66e11732929b3a54b51c82856e4dee8ae0b766f9331ecc81107cf061a5290bcd, 0xdeff0a35d534da98fa9b3d75fb61e0be6e95f05837aacf36bd2b450151a594d1, 0x9effc36a5f9646022c2600f64ac4708aa3129f43aa7b691ee1e8e048f8a1093a
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

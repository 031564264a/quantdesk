# linea 0x84ec4edffc95f29f493d0a091d1b167806f53c0c（scout: ds_scout_forensics_linea、2026-12-20 09:15 JST 更新）

- 手口：swap/arb 系 tx の送信者トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x69328dec → 呼び出し先 0xc47b8c00b0f69a36fa203ffeac0334874574a8ac。実測 2 件・窓 41 ブロック（約 8.3 分）の標本（呼び出し先 0xc47b8c00b0f69a36fa203ffeac0334874574a8ac）
- 直近24時間：348 回、推定利益 4.4051 ドル、平均ガス代 0.010655 ドル
- 速さ勝負：unknown
- 証拠の取引：0x8743198eb94e304f69d59bfc78d7bb2c82e35f0330016295dda9e7d283c1830c, 0x15475f8ddd6d05e5fb3b9fee98175ea2231293c2737a46cdac11f31ac49b64d7
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

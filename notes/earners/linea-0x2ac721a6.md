# linea 0x2ac721a69082d753db54e3229d82df7619fd1a03（scout: ds_scout_forensics_linea、2026-12-21 08:30 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x00000000 → 呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03。実測 2 件・窓 43 ブロック（約 9.6 分）の標本（呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03）
- 直近24時間：300 回、推定利益 35.7825 ドル、平均ガス代 0.049595 ドル
- 速さ勝負：unknown
- 証拠の取引：0x61a55674f531ec10c55fadefb45acd8253a277592be32b8df3a2f74c475d1561, 0x8b3f9c9c9dca3c7274cc1513807323158b96c18151afbb581ff6873d814a7cc2
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

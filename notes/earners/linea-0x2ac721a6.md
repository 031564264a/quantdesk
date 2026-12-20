# linea 0x2ac721a69082d753db54e3229d82df7619fd1a03（scout: ds_scout_forensics_linea、2026-12-20 13:15 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x00000000 → 呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03。実測 2 件・窓 60 ブロック（約 16.4 分）の標本（呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03）
- 直近24時間：176 回、推定利益 3.4674 ドル、平均ガス代 0.017439 ドル
- 速さ勝負：unknown
- 証拠の取引：0xf9feb271fb375e0e866103bc770f7fe441358d8098e258ef45508e30e3fdb322, 0x6d1c3b50d9a1d9ab4478ad60cacf440effddb5287a25586a43667c3e4108a11d
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

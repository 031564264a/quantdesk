# linea 0x2ac721a69082d753db54e3229d82df7619fd1a03（scout: ds_scout_forensics_linea、2026-12-23 05:01 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x00000000 → 呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03。実測 5 件・窓 60 ブロック（約 7.7 分）の標本（呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03）
- 直近24時間：938 回、推定利益 20.4601 ドル、平均ガス代 0.015571 ドル
- 速さ勝負：unknown
- 証拠の取引：0xd1baebaf5641f427ad62cc0260eac8255a922c15ffc65a93aadcd76f1812a470, 0x62480bae25bc1f274407a5aabf22561af20e7de954e4445718c65b77a5ba2d8c, 0x3aa27ada17c6aec7a4f2577adb2537a1d765eadd1f9ec21598eb6b622012db5a, 0xdbb17a6b9e781120bd232628d2ebc544810cd7a9797b6b5f7b2ac2a15ce7a138, 0x37f683621dc91d2bbd86f21f98cf50f2ddf0cfe30fa019739f82fb108bee93a4
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

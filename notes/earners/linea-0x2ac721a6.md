# linea 0x2ac721a69082d753db54e3229d82df7619fd1a03（scout: ds_scout_forensics_linea、2026-12-15 20:10 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x00000000 → 呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03。実測 3 件・窓 60 ブロック（約 8.5 分）の標本（呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03）
- 直近24時間：511 回、推定利益 8.5657 ドル、平均ガス代 0.013628 ドル
- 速さ勝負：unknown
- 証拠の取引：0xef884798030c02839ac98e6496524cdbcc3be5b2452f187be9c42185f86890ae, 0x227b39bce29eb2cff73319356a8790f050123b6cb3088babc4ac122a4288f3d2, 0x7e61f63f8e21bfc5671eda93eb21b4d66b0e82e704a1fa7ce2e90bd205f9dbae
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証する）

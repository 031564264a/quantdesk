# linea 0x2ac721a69082d753db54e3229d82df7619fd1a03（scout: ds_scout_forensics_linea、2026-12-23 23:49 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x00000000 → 呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03。実測 3 件・窓 60 ブロック（約 3.9 分）の標本（呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03）
- 直近24時間：1103 回、推定利益 22.3779 ドル、平均ガス代 0.015366 ドル
- 速さ勝負：unknown
- 証拠の取引：0xfb7a43b5e08d060995380670c9f86523b03a6e9202f0a6b6335fc9788920e0f7, 0xb83dc24c4352bbde6f76ef044d79c766c9d451a03da1fb42166ddb3ebee10a37, 0xa9529cf3e26cbe782322135857ebb6f89a07e18fb4172ef93eb5492906053f4b
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

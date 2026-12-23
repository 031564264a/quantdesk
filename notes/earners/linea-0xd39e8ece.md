# linea 0xd39e8ecec5b529574bd8b6762064415f89d27c6e（scout: ds_scout_forensics_linea、2026-12-23 11:04 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x8360c185 → 呼び出し先 0xd39e8ecec5b529574bd8b6762064415f89d27c6e。実測 3 件・窓 60 ブロック（約 16.2 分）の標本（呼び出し先 0xd39e8ecec5b529574bd8b6762064415f89d27c6e）
- 直近24時間：266 回、推定利益 4.1746 ドル、平均ガス代 0.011764 ドル
- 速さ勝負：unknown
- 証拠の取引：0x152dbb00a7495fe1b3f201e9e30b5a0f0110cdadd18e3fc557a5548f11ec7478, 0x40add9d68d4751f783880b2ca81c560d45833f71a92923cc757f032be76261a2, 0xc395531b5677f9f7a0a77a1bd72a01d630e4af942e0a15fb9d348743dca14a10
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

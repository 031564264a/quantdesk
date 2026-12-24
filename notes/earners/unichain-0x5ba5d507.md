# unichain 0x5ba5d50744459386cff9a0b951c6ad78b32e9f29（scout: ds_scout_forensics_unichain、2026-12-25 05:37 JST 更新）

- 手口：Swap tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x0000003f → 呼び出し先 0x5ba5d50744459386cff9a0b951c6ad78b32e9f29。実測 2 件・窓 40 ブロック（約 0.7 分）の標本（呼び出し先 0x5ba5d50744459386cff9a0b951c6ad78b32e9f29）
- 直近24時間：8614 回、推定利益 1062.3948 ドル、平均ガス代 0.000169 ドル
- 速さ勝負：unknown
- 証拠の取引：0xa634e83d22c5b5359625a562821907e873a1bd52416974d793329e14fb9ddad6, 0x07905009e354c806bc5ea54aa80c23adb1cf90341abfc1356eb8826ecf8394aa
- 出典：scout 単位 ds_scout_forensics_unichain の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

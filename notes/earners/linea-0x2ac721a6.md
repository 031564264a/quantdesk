# linea 0x2ac721a69082d753db54e3229d82df7619fd1a03（scout: ds_scout_forensics_linea、2026-12-24 08:19 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x00000000 → 呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03。実測 4 件・窓 60 ブロック（約 9.1 分）の標本（呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03）
- 直近24時間：635 回、推定利益 9.4833 ドル、平均ガス代 0.011865 ドル
- 速さ勝負：unknown
- 証拠の取引：0x32bee46f917fef6f9962f447428adce7c66c0f55ca5041c1bf934dfabb46d12f, 0xadaa0ef121371f5e88c385b2cc796dd826928b9ff4e8d372ce0b9d8d2d419999, 0xc74c2e4c3302ec6b6a54aec1f555128d01d1e1e7be15f6635b219265e7dadd62, 0xce01905fa4cc68c0e51b60b2eb4b777e7e76f7f778c27b5137684aaea4fd7540
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

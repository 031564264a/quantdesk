# linea 0x2ac721a69082d753db54e3229d82df7619fd1a03（scout: ds_scout_forensics_linea、2026-12-15 21:10 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x00000000 → 呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03。実測 4 件・窓 60 ブロック（約 9.2 分）の標本（呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03）
- 直近24時間：628 回、推定利益 9.5818 ドル、平均ガス代 0.013915 ドル
- 速さ勝負：unknown
- 証拠の取引：0x8afb88ef32a724c30cb1e81604a1eebf2f57a471f15c9988731c8884a26d2a78, 0x64446624ac53957c4b0ad58e4c3612e615f2bca38bdf418ff39b517b22b3924c, 0x1ca35f722bcc5248edd96a0b66eaa0cf8d3e44f52fb27a09c96a0c2e3e0d9786, 0x193a33aaaae1612b0e8f8a8d4ee5f0841675b014f9b1f46238ca5bd179484e76
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証する）

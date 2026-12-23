# linea 0xad3b67bca8935cb510c8d18bd45f0b94f54a968f（scout: ds_scout_forensics_linea、2026-12-23 15:49 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x146ee74d → 呼び出し先 0xad3b67bca8935cb510c8d18bd45f0b94f54a968f。実測 2 件・窓 60 ブロック（約 13.9 分）の標本（呼び出し先 0xad3b67bca8935cb510c8d18bd45f0b94f54a968f）
- 直近24時間：206 回、推定利益 14.0157 ドル、平均ガス代 0.056111 ドル
- 速さ勝負：unknown
- 証拠の取引：0x350fdd8d65705c90daf1b3aded51045d530fefa917a5c5e76881942d767370dc, 0x8dac2590d81faf88afa7eab53c4b0ad74e45a6dab3d5e691ce6019ba1086dd89
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

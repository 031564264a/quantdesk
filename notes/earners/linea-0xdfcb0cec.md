# linea 0xdfcb0cecc10e78f3f3749f3f3d3ee4047b2c9829（scout: ds_scout_forensics_linea、2026-12-21 16:30 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0xf2c42696 → 呼び出し先 0xdfcb0cecc10e78f3f3749f3f3d3ee4047b2c9829。実測 2 件・窓 43 ブロック（約 15.1 分）の標本（呼び出し先 0xdfcb0cecc10e78f3f3749f3f3d3ee4047b2c9829）
- 直近24時間：190 回、推定利益 24.7155 ドル、平均ガス代 0.351457 ドル
- 速さ勝負：unknown
- 証拠の取引：0x318868f76378de1e7eb2e2fa632d73aeef08e41a2230e88dce90feacd8748e75, 0x4f120db28dd37be05f83ccc90efc5170d4d3a7ad0b77552c1c9145a06b468096
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

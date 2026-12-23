# linea 0x2ac721a69082d753db54e3229d82df7619fd1a03（scout: ds_scout_forensics_linea、2026-12-24 04:04 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x00000000 → 呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03。実測 4 件・窓 60 ブロック（約 6.5 分）の標本（呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03）
- 直近24時間：892 回、推定利益 31.3124 ドル、平均ガス代 0.015897 ドル
- 速さ勝負：unknown
- 証拠の取引：0x97d5bec89698f114f02bb87fd8b5cbf0bd3b6f4331fa204dc94f2efe22b3de59, 0x843ef01c1de7e1c61463f3b9fd07118f7326b16c68122e84ac2bdb68c0549e86, 0xb5ce9e15e8ee876c377b928e54795c87dfe50e89a74057e601899c6d60d28245, 0x93e9a11375835b961d31639876e071b36463e7ecc4af513d694315dd68b0571d
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

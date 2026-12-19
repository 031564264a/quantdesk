# linea 0x2ac721a69082d753db54e3229d82df7619fd1a03（scout: ds_scout_forensics_linea、2026-12-20 05:15 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x00000000 → 呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03。実測 6 件・窓 60 ブロック（約 11.0 分）の標本（呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03）
- 直近24時間：783 回、推定利益 24.5056 ドル、平均ガス代 0.019959 ドル
- 速さ勝負：unknown
- 証拠の取引：0x3cd73f48ec510ff17a505ae6e8a8aeebfff0ad20a91a178459073962ae4f2da4, 0x29317cf4adde34f7aeae781414fa1f2481898e3c01d70a32b791de9727d6f7f4, 0xecb980c8f1d31147fc3d5187b0f992e9facc32cc4bce1612e17f8a2f25e0373d, 0xd79cfbae1301908896a90a3a57ce419a3f8af57918862a1043a07f16d1c10181, 0xc806a0716d300400c245bdc34c806e176a38ded51d886886d68f852dfa25f15d
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

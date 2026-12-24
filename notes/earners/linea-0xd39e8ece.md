# linea 0xd39e8ecec5b529574bd8b6762064415f89d27c6e（scout: ds_scout_forensics_linea、2026-12-24 15:07 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x8360c185 → 呼び出し先 0xd39e8ecec5b529574bd8b6762064415f89d27c6e。実測 2 件・窓 60 ブロック（約 9.3 分）の標本（呼び出し先 0xd39e8ecec5b529574bd8b6762064415f89d27c6e）
- 直近24時間：308 回、推定利益 4.2281 ドル、平均ガス代 0.009964 ドル
- 速さ勝負：unknown
- 証拠の取引：0x863b7836dab7d0360b1a4b0ae747025a9466104c5d864a00ea0adfb398c009f9, 0x3ac15f959b5b6cdb70896f68d67299442f30c47107c7685f4081188a86ca26b1
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
